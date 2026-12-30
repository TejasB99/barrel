"""Do the forecast models still work as well as they did in the test?

    python -m barrel.forecasting.monitoring

Run it from the ``backend`` folder after a refresh or after training. It takes under a minute
and saves the result in ``data/models/monitoring.json``.

What it checks
--------------
* **Recent misses.** The average miss over the last 26 reports, against the average from 2022
  until then. A rise counts as unusual if it is at least 15% and larger than in 95% of the
  earlier stretches of 26 reports.
* **Bands.** The share of the last 52 outcomes inside the 80% band, with the range that luck
  alone would explain.
* **Inputs.** The population stability index (PSI) of every input: how far its last 52 weeks
  differ from the years used for training. A year of weekly data is a small sample, so the
  usual limits (0.10 and 0.25) raise false alarms: since 2010, 44% of all readings were above
  0.25. An input counts as unusual if its PSI is above 0.25 and above 95% of its own values
  since 2010.
* **Retraining.** Models need retraining when their misses are unusual, when they are more than
  a year old, when their inputs or the release times have changed, or when EIA has revised many past
  figures. The test never used a model that was more than a year old, so nobody knows how an
  older one behaves. Unusual inputs alone are not a reason. If only the code or a package has
  changed since the training, the check says so, because a new training could then give other
  figures. The stored models still work. Misses count for all series of a
  kind together: that alarm was up in 1% of the weeks since 2024. For a single series it is up
  in about 9% of weeks, so one alone means little.

Which past forecasts it uses
----------------------------
Up to the training date: the stored walk-forward forecasts. After it: what the models in use
say about each later report, with the data of that time. Both are backtests. The ledger holds
the estimates that were really made before a report, and only the ledger does.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import Settings, get_settings
from ..core import provenance
from ..store.raw import atomic_write_json
from ..store.repo import Repo, get_repo
from . import forward as F
from . import models as M
from . import nowcast as N
from . import validation as V
from . import weekly as W
from .features import FEATURES, GRID_START, WEATHER_NORMAL, WEEK, FeatureBuilder, _release_times, release_fingerprint
from .registry import Bundle, Registry, utc_now
from .targets import MEASURES, TARGETS

RECENT, YEAR = 26, 52
LARGER, RARE = 1.15, 0.95                       # a miss this much larger, and rarer than this, is unusual
BINS, DRIFTED = 5, 0.25
DRIFT_START = pd.Timestamp("2010-01-01")
#: Inputs that only depend on the calendar cannot drift.
_CALENDAR = {"holidays", "holiday_last_week", *(f for f in FEATURES if f.startswith("season_"))}
GOOD, WATCH, RETRAIN = "good", "watch", "retrain"
#: What the screen offers to copy. They work in BARREL's folder, without knowing where its Python is.
COMMANDS = {"weekly": r".\train.ps1 -Only forecasts", "forward": r".\train.ps1 -Only forecasts", "nowcast": r".\train.ps1 -Only nowcast"}


# ---------------------------------------------------------------------------
# Past forecasts by the method in use now
# ---------------------------------------------------------------------------
@dataclass
class Past:
    """Every past forecast of one series at one horizon. Rows are origin weeks."""

    entry: dict
    weeks: pd.DatetimeIndex
    actual: np.ndarray                          # NaN until published
    value: np.ndarray
    against: str                                # the simple rule that was hardest to beat since 2022
    rule: np.ndarray                            # what that rule said
    radius: np.ndarray                          # half of the 80% band

    @cached_property
    def scored(self) -> np.ndarray:
        """Test weeks with a forecast and an outcome."""
        later = np.asarray(self.weeks + self.entry["horizon"] * WEEK >= V.TEST_START)
        return later & np.isfinite(self.actual) & np.isfinite(self.value)

    @property
    def miss(self) -> pd.Series:
        return pd.Series(np.abs(self.value - self.actual)[self.scored], index=self.weeks[self.scored])


def best_rule(entry: dict, kind: str) -> str:
    """The best simple rule since 2022. The card's own ``rule`` looked best from 2015 to 2021, and another one can have done better since."""
    return N.hardest_rule(entry) if kind == N.KIND else W.hardest_rule(entry).rule


def past(repo: Repo, fb: FeatureBuilder, bundle: Bundle, kind: str) -> list[Past]:
    """Stored walk-forward forecasts, continued after the training date with the models in use."""
    table, out = bundle.table("backtest"), []
    if "horizon" not in table:
        table["horizon"] = 1
    groups = dict(list(table.groupby(["key", "horizon"], observed=True, sort=False)))
    made = pd.Series(fb.eve() if kind == N.KIND else fb.releases, index=fb.weeks)
    rows = np.flatnonzero(fb.weeks > pd.Timestamp(bundle.card["trained_through"]))
    after = _after_training(bundle, fb, kind, rows) if len(rows) else {}
    for entry in bundle.card["models"]:
        key, h, against = entry["key"], entry["horizon"], best_rule(entry, kind)
        t = groups[key, h].sort_values("week")
        columns = {"value": "in_use" if kind == N.KIND else entry["model"], "rule": against, "scale": "scale"}
        frame = pd.DataFrame({name: t[column].to_numpy(dtype=float) for name, column in columns.items()}, index=pd.DatetimeIndex(t["week"]))
        never = frame.index[t["actual"].isna().to_numpy() & (t["week"] + h * WEEK <= t["week"].max()).to_numpy()]      # published together with its origin
        if len(rows):
            frame = pd.concat([frame[frame.index < fb.weeks[rows[0]]], after[key, h]])
        actual = pd.Series(frame.index + h * WEEK, index=frame.index).map(repo.get(key)).where(~frame.index.isin(never)).to_numpy(dtype=float)
        misses = (frame["value"].to_numpy() - actual) / frame["scale"].to_numpy()
        radii = V.walk_forward_radii(misses, pd.DatetimeIndex(made.loc[frame.index]), _release_times("W", frame.index + h * WEEK))
        out.append(Past(entry, frame.index, actual, frame["value"].to_numpy(), against, frame["rule"].to_numpy(), radii[0.80] * frame["scale"].to_numpy()))
    return out


def _after_training(bundle: Bundle, fb: FeatureBuilder, kind: str, rows: np.ndarray) -> dict[tuple[str, int], pd.DataFrame]:
    """What the models in use say about the reports after their training date."""
    out, weeks = {}, fb.weeks[rows]
    if kind == N.KIND:
        table = N.since_training(bundle, fb).set_index("week")
        for entry in bundle.card["models"]:
            t = table[table["key"] == entry["key"]]
            out[entry["key"], 1] = pd.DataFrame({"value": t["estimate"], "rule": t[best_rule(entry, kind)], "scale": t["scale"]})
        return out
    for entry in bundle.card["models"]:
        key, h = entry["key"], entry["horizon"]
        d = fb.build(TARGETS[key], h)
        rules = M.baseline_moves(d, fb.grid(key))
        move = lambda m: rules[m][rows] if m in rules else N.model_moves(bundle, m, d, rows)
        value = V.blend({m: move(m) for m in entry["members"]}, entry["members"]) if entry["model"] == "blend" else move(entry["model"])
        anchor, scale = d.anchor.to_numpy()[rows], d.scale.to_numpy()[rows]
        out[key, h] = pd.DataFrame({"value": np.maximum(anchor + scale * value, 0.0), "rule": anchor + scale * move(best_rule(entry, kind)), "scale": scale}, index=weeks)
    return out


# ---------------------------------------------------------------------------
# Misses and bands
# ---------------------------------------------------------------------------
def stretch(values: np.ndarray) -> dict:
    """The last 26 values against the ones before them, and how rare such an average is among earlier stretches."""
    if len(values) < 3 * RECENT:
        return {"n": len(values), "recent": None, "before": None, "ratio": None, "percentile": None, "unusual": False}
    runs = np.convolve(values, np.full(RECENT, 1 / RECENT), mode="valid")
    recent, before = float(runs[-1]), float(np.mean(values[:-RECENT]))
    percentile = float(np.mean(runs[:-RECENT] < recent))
    ratio = recent / before if before > 0 else None
    return {"n": RECENT, "recent": recent, "before": before, "ratio": ratio, "percentile": percentile, "unusual": bool(ratio and ratio >= LARGER and percentile >= RARE)}


def luck(horizon: int, n: int = YEAR, level: float = 0.80) -> tuple[float, float]:
    """The share of outcomes inside a sound 80% band, in 95 cases out of 100. Longer forecasts overlap, so they hold less information."""
    half = 1.96 * np.sqrt(level * (1 - level) * horizon / n)
    return max(level - half, 0.0), min(level + half, 1.0)


def _name(model: str) -> str:
    """The method in words. The nowcast and the weekly forecasts have different names for their methods."""
    return "Weighted average of models" if model == N.AVERAGE else N.RULES[model].name if model in N.RULES else M.MODELS[model].name


def series_check(p: Past, trained_through: str) -> dict:
    entry, miss = p.entry, p.miss
    s = stretch(miss.to_numpy())
    known = p.scored & np.isfinite(p.radius)
    inside = (np.abs(p.value - p.actual) <= p.radius)[known][-YEAR:]
    low, high = luck(entry["horizon"], max(len(inside), 1))
    cover = float(inside.mean()) if len(inside) >= RECENT else None
    newest = np.flatnonzero(p.scored)[-1] if p.scored.any() else None
    # The nowcast changes with every new price, so its latest estimate comes from the nowcast itself.
    latest = None if entry["model"] == N.AVERAGE or "latest" not in entry else entry["latest"] if f"{p.weeks[-1]:%Y-%m-%d}" == trained_through else float(p.value[-1])
    return {
        "key": entry["key"], "name": entry["name"], "product": entry["product"], "region": entry["region"], "unit": entry["unit"], "horizon": entry["horizon"], "model": _name(entry["model"]), "rule": _name(p.against),
        "reports": s["n"], "recent_miss": s["recent"], "test_miss": s["before"], "ratio": s["ratio"], "percentile": s["percentile"], "unusual": s["unusual"],
        "rule_miss": float(np.abs(p.rule - p.actual)[p.scored][-RECENT:].mean()) if s["recent"] is not None else None,
        "cover80": cover, "cover_reports": len(inside), "cover_low": low, "cover_high": high, "cover_unusual": cover is not None and not low <= cover <= high,
        "latest_week": None if latest is None else f"{p.weeks[-1] + entry['horizon'] * WEEK:%Y-%m-%d}", "latest": latest,
        "last_week": None if newest is None else f"{p.weeks[newest] + entry['horizon'] * WEEK:%Y-%m-%d}", "last_estimate": None if newest is None else float(p.value[newest]), "last_actual": None if newest is None else float(p.actual[newest]),
    }


def horizon_check(ps: list[Past], rows: list[dict], horizon: int) -> dict:
    """All series together: each miss is divided by the usual miss of its series, then averaged for each report."""
    relative = {p.entry["key"]: p.miss / r["test_miss"] for p, r in zip(ps, rows) if r["test_miss"]}
    s = stretch(pd.DataFrame(relative).mean(axis=1).to_numpy()) if relative else stretch(np.array([]))
    covers = [r["cover80"] for r in rows if r["cover80"] is not None]
    ahead = [r["recent_miss"] / r["rule_miss"] for r in rows if r["recent_miss"] is not None and r["rule_miss"]]
    return {"horizon": horizon, "series": len(rows), "ratio": s["ratio"], "percentile": s["percentile"], "unusual": s["unusual"], "series_unusual": sum(r["unusual"] for r in rows),
            "against_rule": float(np.mean(ahead)) if ahead else None, "cover80": float(np.mean(covers)) if covers else None, "cover_unusual": sum(r["cover_unusual"] for r in rows)}


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------
def psi_history(values: np.ndarray, first: int) -> np.ndarray:
    """PSI of the last 52 rows against every earlier known row, for each row from ``first`` on.

    The bins hold a fifth of all rows before the last 52. Half a row is added to each bin, so
    that an empty one does not give an infinite result.
    """
    out, known = np.full(len(values), np.nan), np.isfinite(values)
    before = values[:-YEAR][known[:-YEAR]]
    if len(before) < 5 * YEAR:
        return out
    edges = np.unique(np.quantile(before, np.linspace(0, 1, BINS + 1)[1:-1]))
    hot = np.zeros((len(values) + 1, len(edges) + 1))
    hot[1:][np.flatnonzero(known), np.searchsorted(edges, values[known], side="right")] = 1.0
    run = hot.cumsum(axis=0)
    at = np.arange(max(first, YEAR), len(values))
    now, then = run[at + 1] - run[at + 1 - YEAR], run[at + 1 - YEAR]
    share = lambda c: (c + 0.5) / (c.sum(axis=1, keepdims=True) + 0.5 * c.shape[1])
    enough = (now.sum(axis=1) >= YEAR / 2) & (then.sum(axis=1) >= 3 * YEAR)
    a, b = share(now), share(then)
    out[at] = np.where(enough, np.sum((a - b) * np.log(a / b), axis=1), np.nan)
    return out


def inputs_check(fb: FeatureBuilder, keys: list[str]) -> list[dict]:
    """Drift of each input, averaged over the series that use it. The inputs are those of a one-week forecast."""
    rows = fb.weeks >= V.TRAIN_START
    columns: dict[str, list[np.ndarray]] = {}
    for key in keys:
        X = fb.build(TARGETS[key], 1).X.to_numpy(dtype=float)[rows]
        for i, name in enumerate(FEATURES):
            if name not in _CALENDAR and np.isfinite(X[:, i]).mean() >= 0.25:           # otherwise the input does not apply to this series
                columns.setdefault(name, []).append(X[:, i])
    return drift(columns, int(np.searchsorted(fb.weeks[rows], DRIFT_START)), FEATURES)


def drift(columns: dict[str, list[np.ndarray]], first: int, words: dict[str, tuple]) -> list[dict]:
    """How far the last year of each input is from the years before. Each input has one array of weeks for every series that uses it.

    ``first`` is the position of the first week to read, and ``words`` gives the name and the group of each input.
    """
    out = []
    for name, series in columns.items():
        shift, absent = [], []
        for x in series:
            before, now = x[:-YEAR][np.isfinite(x[:-YEAR])], x[-YEAR:][np.isfinite(x[-YEAR:])]
            shift.append((now.mean() - before.mean()) / before.std() if len(now) and len(before) and before.std() > 0 else np.nan)
            absent.append(not np.isfinite(x[-1]))
        stack = np.array([psi_history(x, first) for x in series])
        seen = np.isfinite(stack)
        psi = np.where(seen.any(axis=0), np.nansum(stack, axis=0) / np.maximum(seen.sum(axis=0), 1), np.nan)
        now, earlier = psi[-1], psi[:-YEAR][np.isfinite(psi[:-YEAR])]
        if not np.isfinite(now):
            continue
        percentile = float(np.mean(earlier < now)) if len(earlier) >= YEAR else None
        moved = np.array(shift)[np.isfinite(shift)]
        out.append({"id": name, "name": words[name][0], "group": words[name][1], "psi": float(now), "usual": float(np.median(earlier)) if len(earlier) else None, "percentile": percentile,
                    "above_limit": float(np.mean(earlier > DRIFTED)) if len(earlier) else None, "shift": float(moved.mean()) if len(moved) else None, "missing": float(np.mean(absent)), "unusual": bool(now >= DRIFTED and percentile is not None and percentile >= RARE)})
    return sorted(out, key=lambda r: -r["psi"])


# ---------------------------------------------------------------------------
# Retraining
# ---------------------------------------------------------------------------
def revised_share(repo: Repo, bundle: Bundle) -> float:
    """Share of past figures since 2015 that EIA has changed by more than a tenth of a typical weekly surprise since training."""
    table = bundle.table("backtest", columns=["key", "week", "last", "scale"]).drop_duplicates(["key", "week"])
    now = pd.concat([repo.get(k).rename("now").reset_index().assign(key=k) for k in table["key"].astype(str).unique()])
    both = table.astype({"key": str}).merge(now, left_on=["key", "week"], right_on=["key", "period"])
    return float(np.mean(np.abs(both["now"] - both["last"]) > 0.1 * both["scale"])) if len(both) else 0.0


def retraining(repo: Repo, bundle: Bundle, horizons: list[dict]) -> tuple[str, list[str]]:
    """The state of one set of models, and why."""
    card, newest = bundle.card, repo.latest_period("W")
    age, reasons = (newest - pd.Timestamp(card["trained_through"])).days // 7, []
    if card["features"] != list(FEATURES) or card.get("weather_normal") != WEATHER_NORMAL:          # cards from before 30 December 2026 do not name one, and their models learned with another
        reasons.append("The inputs have changed in the code since training, so these models no longer fit them.")
    seen = pd.date_range(GRID_START, card["trained_through"], freq="W-FRI")
    if card.get("release_times", (now := release_fingerprint(seen))) != now:
        reasons.append("BARREL now knows other release times for past reports than at training. So the models learned from slightly different inputs.")
    if age > YEAR:
        reasons.append(f"The models are {age} weeks old. The test never used one that was more than a year old.")
    bad = [h for h in horizons if h["unusual"]]
    if bad:
        when = " and ".join(f"{h['horizon']} {'week' if h['horizon'] == 1 else 'weeks'} ahead" for h in bad)
        reasons.append(f"Recent misses {when} are {100 * (max(h['ratio'] for h in bad) - 1):.0f}% larger than before, which is unusual for these models.")
    revised = revised_share(repo, bundle)
    if revised > 0.05:
        reasons.append(f"EIA has changed {100 * revised:.0f}% of the past figures since training.")
    if reasons:
        return RETRAIN, reasons
    if age > YEAR - 8:
        return WATCH, [f"The models will be a year old in {YEAR - age} weeks. Retrain them before then."]
    return GOOD, []


def forward_check(repo: Repo, registry: Registry, weekly: Registry, fb: FeatureBuilder | None = None) -> dict | None:
    """The monthly balance has too few outcomes for the checks above.

    It starts from the newest reports by itself, so a new month is no reason to train again. Only its
    ranges and the choice of patterns stay as they were at training.
    """
    if "balance" not in registry.names():
        return None
    bundle = registry.current("balance")
    card, reasons = bundle.card, []
    age, tested = (repo.latest_period("W") - pd.Timestamp(card["trained_through"])).days // 7, f"{pd.Timestamp(card['last_month']):%B %Y}"
    if age > YEAR:
        reasons.append(f"The test behind the balance is {age} weeks old. Its ranges know no misses after {tested}.")
    if "stocks" in weekly.names() and card["weekly_models"] != weekly.current("stocks").version:
        reasons.append("The weekly models have been replaced since training, and the balance was tested with the old ones.")
    revised, lines = F.revised_lines(repo, card, fb)
    said = f"EIA has changed figures behind the test in {revised} of {lines} lines since training."
    if revised > 0.05 * lines:
        reasons.append(said)
    state = RETRAIN if reasons else WATCH if age > YEAR - 8 else GOOD
    if state == WATCH:
        reasons.append(f"The test behind the balance will be a year old in {YEAR - age} weeks. Retrain it before then.")
    fine = f"The balance starts from the newest reports by itself. Its ranges rest on outcomes up to {tested}. Monthly outcomes are too few to check recent misses." + (f" {said}" if revised else "")
    return _group("forward", bundle, state, reasons, [], [], [], " ".join(reasons) or fine, card["leads"][-1:], None)


def forward_horizons(bundle: Bundle) -> list[dict]:
    """The test of the monthly balance since 2022 for each month ahead, all lines together.

    Each line is held against the rule that was hardest to beat in those years. Lines that have been
    zero ever since are left out: a rule never misses there, so there is nothing to compare.
    """
    tested = bundle.table("metrics", filters=[("period", "==", "test"), ("lead", "in", list(range(1, F.AHEAD + 1)))])
    tested = tested.assign(best=[F.hardest_rule(line)[1] for line in tested.itertuples()])
    return [{"horizon": int(lead), "series": len(t), "ratio": None, "percentile": None, "unusual": False, "series_unusual": 0, "against_rule": float(np.exp(np.log(t["mae"] / t["best"]).mean())),
             "cover80": float(t["cover80"].mean()), "cover_unusual": 0} for lead, t in tested[tested["mae"].gt(0) & tested["best"].gt(0)].groupby("lead")]


def _group(kind: str, bundle: Bundle, state: str, reasons: list[str], horizons: list[dict], rows: list[dict], inputs: list[dict], text: str, reach: list[int], series: int | None) -> dict:
    card = bundle.card
    text = " ".join(filter(None, [text, provenance.other_code(card), provenance.other_packages(card)]))          # worth knowing, and no reason to train
    return {"id": f"{kind}/{bundle.card['name']}", "kind": kind, "name": card["label"], "version": bundle.version, "trained_from": card.get("train_start"), "trained_through": card["trained_through"], "trained_at": card["created_at"],
            "test_start": card["test_start"], "reach": reach, "series": series, "state": state, "text": text, "reasons": reasons, "command": COMMANDS[kind], "horizons": horizons, "rows": rows, "inputs": inputs,
            "target": MEASURES.get(card.get("measure"), card["label"]), "horizon": "The next weekly report" if kind == N.KIND else _weeks(reach), "uses": ["report", "prices", "weather"]}


def _weeks(reach: list[int]) -> str:
    return f"{', '.join(map(str, reach[:-1]))} and {reach[-1]} weeks" if len(reach) > 1 else ""


def starts_later(card: dict, newest: pd.Timestamp) -> str:
    """One sentence if these models of the nowcast do not estimate the next report yet."""
    first = pd.Timestamp(card["first_report"]) if card.get("before") else newest
    return f" They start with the report for the week ending {first.day} {first:%B %Y}: the estimates for the one before it are already in the ledger, so the earlier models serve until then." if first > newest + WEEK else ""


def words(state: str, reasons: list[str], horizons: list[dict], inputs: list[dict]) -> str:
    """One set of models in one or two sentences."""
    if state != GOOD:
        return " ".join(reasons)
    change = np.mean([h["ratio"] for h in horizons if h["ratio"]]) - 1 if any(h["ratio"] for h in horizons) else None
    text = "The models work as they did in the test."
    if change is not None:
        text += f" Recent misses are {'about the same as' if abs(change) < 0.02 else f'{100 * abs(change):.0f}% ' + ('larger' if change > 0 else 'smaller') + ' than'} before."
    drifted = [r["name"].split(",")[0].lower() for r in inputs if r["unusual"]]
    return text + (f" {len(drifted)} of {len(inputs)} inputs {'is at an unusual level: ' if len(drifted) == 1 else 'are at unusual levels, such as '}{drifted[0]}." if drifted else "")


# ---------------------------------------------------------------------------
# The whole check
# ---------------------------------------------------------------------------
def stamp(settings: Settings | None = None) -> list[str]:
    """Changes when any model is replaced."""
    from . import monitoring_market                 # it uses the measures in this module
    return [f"{kind}/{s}" for kind in COMMANDS for s in Registry(kind, settings).stamp()] + monitoring_market.stamp(settings)


def check(repo: Repo, settings: Settings | None = None) -> dict:
    """Check every trained model against this dataset."""
    from . import monitoring_market
    fb, groups, inputs = FeatureBuilder(repo), [], {}
    registries = {kind: Registry(kind, settings) for kind in COMMANDS}
    for kind in (N.KIND, "weekly"):
        registry = registries[kind]
        for measure in [m for m in MEASURES if m in registry.names()]:
            bundle = registry.current(measure)
            if bundle.card["features"] != list(FEATURES):
                state, reasons = retraining(repo, bundle, [])
                groups.append(_group(kind, bundle, state, reasons, [], [], [], " ".join(reasons), bundle.card["horizons"], len({e["key"] for e in bundle.card["models"]})))
                continue
            every = past(repo, fb, bundle, kind)
            rows, horizons = [series_check(p, bundle.card["trained_through"]) for p in every], []
            for h in bundle.card["horizons"]:
                chosen = [i for i, p in enumerate(every) if p.entry["horizon"] == h]
                horizons.append(horizon_check([every[i] for i in chosen], [rows[i] for i in chosen], h))
            keys = list(dict.fromkeys(e["key"] for e in bundle.card["models"]))
            inputs[measure] = inputs.get(measure) or inputs_check(fb, keys)             # the nowcast and the weekly forecasts share their inputs
            state, reasons = retraining(repo, bundle, horizons)
            text = words(state, reasons, horizons, inputs[measure]) + starts_later(bundle.card, repo.latest_period("W"))
            groups.append(_group(kind, bundle, state, reasons, horizons, rows, inputs[measure], text, bundle.card["horizons"], len(keys)))
    forward = forward_check(repo, registries["forward"], registries["weekly"], fb)
    if forward:
        groups.append(monitoring_market.forward_details(repo, forward, registries["forward"].current("balance")))
    return {"made_at": utc_now().isoformat(), "dataset_version": repo.version, "latest_week": f"{repo.latest_period('W'):%Y-%m-%d}", "models": stamp(settings), "groups": groups + monitoring_market.check(repo, settings)}


def save(result: dict, settings: Settings | None = None) -> None:
    atomic_write_json(saved_at(settings), _short(result))


def _short(x):
    """Six digits are plenty, and they halve the size of the file."""
    if isinstance(x, dict):
        return {k: _short(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_short(v) for v in x]
    return float(f"{x:.6g}") if isinstance(x, float) else x


def load(settings: Settings | None = None) -> dict | None:
    """The last saved check, or None."""
    path = saved_at(settings)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def saved_at(settings: Settings | None = None) -> Path:
    return (settings or get_settings()).models_dir / "monitoring.json"


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(description="Check whether the forecast models still work as they did in the test.").parse_args(argv)
    result = check(get_repo())
    save(result)
    for g in result["groups"]:
        print(f"{g['id']:26} {g['state']:8} {g['text']}")
    due = sorted({g["command"] for g in result["groups"] if g["state"] == RETRAIN})
    print(f"Retraining is due. Run: {' and '.join(due)}" if due else "No model needs retraining.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
