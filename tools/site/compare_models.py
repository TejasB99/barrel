"""Compare newly trained models with the ones in use before, on the same past reports.

    python tools/site/compare_models.py --old FOLDER --new FOLDER --out report.md

Both folders have the layout of ``data/models``. The text goes into the pull request of ``.github/workflows/train.yml``, where a
person decides.

Each model stores what it would have said before every report since 2015, always from data that were public by then. So old and
new models can be held against each other on exactly the same reports, from 2022 on: the years that no choice was made on. The new
ones have seen one more year in training, but not the report that they estimate.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

#: Beyond this, a change of the average miss is worth a closer look.
WORSE = 1.03
NAMES = {"weekly": "Weekly forecasts", "nowcast": "Estimate of the next report", "forward": "Monthly balance"}


@dataclass(frozen=True)
class Group:
    """One model with all its series."""

    name: str
    label: str
    reports: int                            # how many reports both have estimated
    lines: pd.DataFrame                     # a row for each series and horizon: old and new average miss, and that of the best simple rule

    @property
    def change(self) -> float:
        """New miss against old, over all series. Below 1 is better."""
        return float((self.lines["new"] / self.lines["old"]).median())


def live(root: Path) -> dict[str, Path]:
    """The version in use of every model, by its folder name."""
    return {p.parent.relative_to(root).as_posix(): p.parent / p.read_text(encoding="utf-8").strip() for p in sorted(root.rglob("CURRENT"))}


def misses(folder: Path) -> tuple[dict, pd.DataFrame]:
    """The model card, and the miss of the model in use for every series, horizon and report."""
    card = json.loads((folder / "card.json").read_text(encoding="utf-8"))
    table = pd.read_parquet(folder / "backtest.parquet")
    table["key"] = table["key"].astype(str)
    if "horizon" not in table:
        table["horizon"] = 1
    parts = []
    for entry in card["models"]:
        rows = table[(table["key"] == entry["key"]) & (table["horizon"] == entry["horizon"])]
        used = "in_use" if "in_use" in rows else entry["model"]
        parts.append(pd.DataFrame({"key": entry["key"], "name": entry["name"], "horizon": entry["horizon"], "week": rows["week"], "miss": (rows[used] - rows["actual"]).abs(), "rule": (rows[entry["rule"]] - rows["actual"]).abs()}))
    return card, pd.concat(parts, ignore_index=True)


def compare(name: str, old: Path, new: Path) -> Group:
    """Both versions of one model on the reports that both have estimated."""
    (_, before), (card, after) = misses(old), misses(new)
    both = after.merge(before, on=["key", "horizon", "week"], suffixes=("", "_old")).dropna(subset=["miss", "miss_old"])
    both = both[both["week"] >= pd.Timestamp(card["test_start"])]
    lines = both.groupby(["key", "name", "horizon"], as_index=False).agg(old=("miss_old", "mean"), new=("miss", "mean"), rule=("rule", "mean"))
    return Group(name, card["label"], int(both["week"].nunique()), lines)


def balance(old: Path, new: Path) -> tuple[float, float]:
    """The monthly balance has no stored row for each month, so its miss is given against that of the simple rule: old, new."""
    def share(folder: Path) -> float:
        m = pd.read_parquet(folder / "metrics.parquet")
        m = m[m["period"] == "test"]
        return float((m["mae"] / m["mae_rule"]).median())

    return share(old), share(new)


def report(old: Path, new: Path) -> str:
    """The comparison as text for a pull request."""
    before, after = live(old), live(new)
    groups = [compare(n, before[n], after[n]) for n in after if n in before and before[n].name != after[n].name and (after[n] / "backtest.parquet").exists()]
    worse = [g for g in groups if g.change > WORSE]
    out = [f"**Look closely: {', '.join(g.label for g in worse)} {'misses' if len(worse) == 1 else 'miss'} by more than before.**" if worse else "**No model misses by clearly more than before.**" if groups else "**No model was trained again.**", ""]
    if groups:
        out += ["| Model | Reports compared | Average miss, new against old | Better | Worse | New miss against the best simple rule |", "|---|---|---|---|---|---|"]
        for g in groups:
            better, more = int((g.lines["new"] < g.lines["old"]).sum()), int((g.lines["new"] > g.lines["old"]).sum())
            out.append(f"| {NAMES.get(g.name.split('/')[0], g.name.split('/')[0])}: {g.label} | {g.reports} | {100 * (g.change - 1):+.1f}% | {better} | {more} | {100 * (float((g.lines['new'] / g.lines['rule']).median()) - 1):+.1f}% |")
        far = pd.concat([g.lines.assign(model=g.label) for g in groups]).assign(ratio=lambda t: t["new"] / t["old"]).sort_values("ratio", ascending=False).head(5)
        out += ["", "Largest steps back:", "", *(f"* {r.name}, {r.horizon} {'week' if r.horizon == 1 else 'weeks'} ahead: {100 * (r.ratio - 1):+.1f}% ({r.old:,.2f} before, {r.new:,.2f} now)" for r in far.drop(columns=["key"]).itertuples(index=False))]
    for name in sorted(n for n in after if n.startswith("forward/") and n in before and before[n].name != after[n].name):
        was, now = balance(before[name], after[name])
        out += ["", f"Monthly balance: the average miss is {100 * now:.0f}% of that of the simple rule. It was {100 * was:.0f}%."]
    kept = [n for n in after if n in before and before[n].name == after[n].name]
    out += ["", f"Not trained again: {', '.join(kept)}."] if kept else []
    out += ["", "How to read this: every estimate counts as it would have been made before its report, from 2022 on. A minus is an improvement. A change of one or two percent is noise.",
            "The models of market signals and refining have no such figure. MODEL_VALIDATION.md describes how they were tested."]
    return "\n".join(out) + "\n"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--old", type=Path, required=True, help="the models in use before")
    p.add_argument("--new", type=Path, required=True, help="the models that were just trained")
    p.add_argument("--out", type=Path, help="where the text goes. It is printed as well")
    args = p.parse_args()
    text = report(args.old, args.new)
    print(text)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
