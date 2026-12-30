"""Make the data of the public edition: the full data folder without what may not be passed on.

    ./.venv/Scripts/python.exe -X utf8 tools/site/public_data.py --out output/public-data

``data/reference/redistribution.json`` decides about every series, table and file. The result has the layout of ``data/``, so
the normal server can run on it:

    BARREL_DATA_DIR=output/public-data BARREL_EDITION=public ./.venv/Scripts/python.exe -m barrel.api.main --port 8790

A file that no rule names stops the build. So nothing new can slip into the public edition before somebody has decided
about it. ``public.json`` in the new folder says what was left out and why, and holds the fingerprint of every file.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import barrel  # noqa: E402, F401  First: it limits the memory that numpy and pyarrow reserve
import pandas as pd  # noqa: E402

from barrel.config import Settings, get_settings  # noqa: E402
from barrel.store import edition  # noqa: E402
from barrel.store.curated import CuratedStore  # noqa: E402
from barrel.store.raw import atomic_write_json  # noqa: E402

REPORT = "public.json"
#: The parts of the data folder that the server reads. ``raw``, ``user`` and ``work`` stay at home.
FOLDERS = ("reference", "geo", "models", "ledger", "vintages")
#: Locks, and folders that a refresh or a training run is still filling. Their names start with a dot.
SCRAP = re.compile(r"(^|/)\.")
#: Tables that hold one row for each figure of a series, and the table that describes the series.
FIGURES = {"obs": "series", "trade_obs": "trade_series"}


class Undecided(RuntimeError):
    """No rule says whether these items may be passed on."""


@dataclass
class Tally:
    """What went into the public edition and what stayed out, by rule."""

    kept: Counter = field(default_factory=Counter)
    left: Counter = field(default_factory=Counter)
    undecided: list[str] = field(default_factory=list)

    def decide(self, item: str) -> str:
        """The verdict for one item. Without a rule it stays out, and the build ends with a list of such items."""
        rule = edition.rule_for(item)
        if rule is None:
            self.undecided.append(item)
            return edition.NO
        (self.left if rule.public == edition.NO else self.kept)[rule.id] += 1
        return rule.public


def make(out: Path) -> None:
    """Write the data folder of the public edition to ``out``. What stood there before goes.

    The source is the data folder of the settings. It can be a public one already, such as the last release: then nothing is left to
    take out, and the stored forecasts go along as they are.
    """
    settings, tally = get_settings(), Tally()
    if settings.data_dir.resolve() in (out.resolve(), *out.resolve().parents):
        raise SystemExit(f"{out} lies inside the full data folder. Choose another place.")
    draft = out.with_name(f".{out.name}-draft")
    for old in (draft,):
        shutil.rmtree(old, ignore_errors=True)
    draft.mkdir(parents=True)
    version = dataset(settings, draft, tally)
    for folder in FOLDERS:
        files(settings.data_dir, draft, folder, tally)
    tally.undecided += unknown_maps(settings.data_dir / "geo")
    if tally.undecided:
        raise Undecided("No rule in data/reference/redistribution.json says who may have these. Find out who owns them and add a rule:\n  " + "\n  ".join(sorted(set(tally.undecided))[:40]))
    forecasts(draft)
    atomic_write_json(draft / REPORT, report(draft, version, tally))
    shutil.rmtree(out, ignore_errors=True)
    os.replace(draft, out)


# ---------------------------------------------------------------------------
# The dataset
# ---------------------------------------------------------------------------
def dataset(settings: Settings, out: Path, tally: Tally) -> str:
    """The tables of the live dataset, without the rows of what may not be passed on. Returns the version, which stays the same."""
    store = CuratedStore(settings)
    version = store.current_version()
    source, target = store.folder(version), out / "curated" / version
    target.mkdir(parents=True)
    kept: dict[str, set[str]] = {}
    for table in ("series", "trade_series"):
        rows = pd.read_parquet(source / f"{table}.parquet")
        keep = [tally.decide(edition.series_item(k, kind)) == edition.YES for k, kind in zip(rows["key"], rows["kind"])]
        kept[table] = set(rows["key"][keep])
        write(rows[keep], target / f"{table}.parquet")
    for table, names in FIGURES.items():
        rows = pd.read_parquet(source / f"{table}.parquet")
        write(rows[rows["key"].isin(kept[names])], target / f"{table}.parquet")
    outlook(source, target, tally)
    for path in sorted(source.glob("*.parquet")):
        if not (target / path.name).exists() and not path.stem.startswith("steo_") and tally.decide(f"table/{path.stem}") == edition.YES:
            shutil.copy2(path, target / path.name)
    atomic_write_json(target / "build_report.json", build_report(store.report(version), target))
    (out / "curated" / "CURRENT").write_bytes(version.encode("utf-8"))
    return version


def write(rows: pd.DataFrame, path: Path) -> None:
    rows.reset_index(drop=True).to_parquet(path, index=False, compression="zstd")


def outlook(source: Path, target: Path, tally: Tally) -> None:
    """EIA's outlook: only the series that BARREL reads, and of market prices only the months that EIA forecasts."""
    if not (source / "steo_series.parquet").exists():
        return
    series, obs = pd.read_parquet(source / "steo_series.parquet"), pd.read_parquet(source / "steo_obs.parquet")
    verdict = {i: tally.decide(f"outlook/{i}") for i in series["series_id"] if i in outlook_codes()}
    issued = pd.to_datetime(series.set_index("series_id")["last_updated"], utc=True).dt.tz_convert("US/Eastern").dt.tz_localize(None)
    first = {i: issued[i].to_period("M").start_time for i in verdict}               # the month of the issue is the first that EIA forecasts
    ids, verdicts = obs["source_series_id"].astype(str), obs["source_series_id"].astype(str).map(verdict)
    keep = (verdicts == edition.YES) | (verdicts == edition.FORECAST) & (obs["period"] >= ids.map(first))
    write(series[series["series_id"].map(verdict).isin([edition.YES, edition.FORECAST])], target / "steo_series.parquet")
    rows = obs[keep]
    write(rows.assign(source_series_id=rows["source_series_id"].astype(str).astype("category")), target / "steo_obs.parquet")


def outlook_codes() -> frozenset[str]:
    """Every series of the outlook that a screen or a calculation reads."""
    from barrel.analytics import outlook_prices
    from barrel.analytics.map_data import BASINS
    from barrel.forecasting import steo
    from barrel.refining.economics import GAS, POWER

    return frozenset({f"STEO.{c}.M" for c in steo.CODES | outlook_prices.CODES} | {f"STEO.{code}.M" for _, code in BASINS.values()} | {GAS, POWER})


def build_report(full: dict, target: Path) -> dict:
    """The record of the build, without figures of series that are not here."""
    here = set(pd.read_parquet(target / "series.parquet", columns=["key"])["key"])
    out = {**full, "edition": "public", "tables": {p.stem: _shape(p) for p in sorted(target.glob("*.parquet"))}}
    if out.get("unusual_figures"):
        out["unusual_figures"] = [f for f in out["unusual_figures"] if f["key"] in here]
    return out


def _shape(path: Path) -> dict:
    import pyarrow.parquet as pq

    meta = pq.ParquetFile(path)
    return {"rows": meta.metadata.num_rows, "columns": meta.schema_arrow.names}


# ---------------------------------------------------------------------------
# Forecasts that rest on prices
# ---------------------------------------------------------------------------
def forecasts(out: Path) -> None:
    """Let the models that read spot prices run on the full data, and store what they say. See ``barrel/forecasting/worked_out.py``."""
    from barrel.forecasting import worked_out
    from barrel.store.repo import get_repo

    repo, folder = get_repo(), out / "models" / worked_out.FOLDER
    if repo.edition == "public":                # ``files`` has copied the results that came with it
        return
    folder.mkdir(parents=True, exist_ok=True)
    for name, table in worked_out.collect(repo).items():
        write(table, folder / name)


# ---------------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------------
def files(data: Path, out: Path, folder: str, tally: Tally) -> None:
    """Copy the files of one folder that may be passed on. Of the trained models only the live version goes along."""
    old = _replaced(data / folder)
    for path in sorted((data / folder).rglob("*")):
        name = path.relative_to(data).as_posix()
        if not path.is_file() or SCRAP.search(name) or any(o in path.parents for o in old):
            continue
        if name.endswith(".public.json") and Path(str(path).replace(".public.json", ".json")).exists():
            continue                            # the full file is here, and its public version is made below
        verdict = tally.decide(name)
        if verdict == edition.NO:
            continue
        target = out / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if verdict == edition.WITHOUT_PRICES:
            atomic_write_json(target, without_prices(name, json.loads(path.read_text(encoding="utf-8"))))
        else:
            shutil.copy2(path, target)


def _replaced(folder: Path) -> list[Path]:
    """Earlier versions of trained models, which only stay on disk in case the newest one has to go. One that still serves is not among them."""
    out = []
    for pointer in folder.rglob("CURRENT"):
        live = pointer.read_text(encoding="utf-8").strip()
        card = pointer.parent / live / "card.json"
        about = json.loads(card.read_text(encoding="utf-8")) if card.exists() else {}
        # New nowcast models can start with a later report. Until then the ones before them make the estimate, see ``barrel/forecasting/registry.py``.
        serves = about.get("before") if f"{date.today():%Y-%m-%d}" < (about.get("first_report") or "") else None
        out += [v for v in pointer.parent.iterdir() if v.is_dir() and v.name not in (live, serves)]
    return out


def unknown_maps(geo: Path) -> list[str]:
    """Map files without a source, or with one that is not in the public domain. One rule covers the whole map, so this looks at each layer."""
    if not (geo / "manifest.json").exists():
        return []
    about = json.loads((geo / "manifest.json").read_text(encoding="utf-8"))
    free = [x for x in about["layers"] if x["sources"] and all(s["licence"].startswith("Public domain") for s in x["sources"])]
    known = {"manifest.json", *about["not_listed"], *(f for x in free for f in (x["path"], *x.get("files", {})))}
    folders = tuple(k for k in known if k.endswith("/"))
    names = [p.relative_to(geo).as_posix() for p in sorted(geo.rglob("*")) if p.is_file()]
    goes_along = lambda n: not SCRAP.search(n) and (rule := edition.rule_for(f"geo/{n}")) is not None and rule.public != edition.NO
    return [f"geo/{n} (data/geo/manifest.json names no source in the public domain)" for n in names if n not in known and not n.startswith(folders) and goes_along(n)]


def without_prices(name: str, content: dict) -> dict:
    """The same file without its price figures."""
    if name == "models/monitoring.json":
        return {**content, "groups": [g for g in content["groups"] if not str(g.get("id")).startswith("fairvalue/")]}
    return events_without_prices(content)


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------
WORDS = Path(__file__).with_name("event_words.json")
#: An amount of money for a barrel or a gallon, or a bare amount in dollars or cents that a sentence calls a price.
MONEY = re.compile(r"-?\$\s?-?\d[\d,.]*(?:\s?(?:/|a |per )\s?(?:bbl|b\b|barrel|gal\b|gallon))?|\d[\d.]*[ -]cents?(?:/gal| a gallon| per gallon)", re.IGNORECASE)
PRICED = re.compile(r"price|premium|spread|barrel|gallon|/b\b|/gal|brent|wti|gasoline|diesel|cents?\b", re.IGNORECASE)
#: Prices that EIA collects itself: at the pump, and heating fuel for homes.
OWN_SURVEY = re.compile(r"retail|residential|pump price|average price of regular gasoline|average gasoline price|Colorado's average", re.IGNORECASE)
PER_VOLUME = re.compile(r"^(?:\$|c|cents)/(?:bbl|b|gal|barrel|gallon)$")
#: Money for something else than a barrel or a gallon: damage, the price of a refinery, a fine.
OTHER_MONEY = re.compile(r"million|billion|damage|fined|dividend", re.IGNORECASE)


def events_without_prices(library: dict) -> dict:
    """The event library without market prices: their facts and the series to watch go, and a few sentences get other words.

    A sentence with a price that ``event_words.json`` does not know stops the build.
    """
    words = json.loads(WORDS.read_text(encoding="utf-8"))
    unknown: list[str] = []

    def text(x: str, where: str) -> str:
        for old, new in words["replace"].items():
            x = x.replace(old, new)
        for old in words["drop"]:
            x = x.replace(old, "")
        rest = x
        for known in words["keep"]:
            rest = rest.replace(known, "")
        unknown.extend(f"{where}: {s.strip()}" for s in re.split(r"(?<=[.!?]) ", rest) if quotes_a_price(s))
        return x.strip()

    def fact_is_free(f: dict) -> bool:
        return not PER_VOLUME.match(f.get("unit") or "") or bool(OWN_SURVEY.search(f["statement"]))

    def event(e: dict) -> dict:
        out = {**e, "summary": text(e["summary"], e["id"]), "facts": [f for f in e.get("facts", []) if fact_is_free(f)]}
        for f in out["facts"]:
            text(f["statement"], e["id"])
        if "causal_evidence" in e:
            out["causal_evidence"] = [{**c, "statement": said} for c in e["causal_evidence"] if (said := text(c["statement"], e["id"]))]
        if "caveats" in e:
            out["caveats"] = [said for c in e["caveats"] if (said := text(c, e["id"]))]
        if "watch_series" in e:
            out["watch_series"] = [k for k in e["watch_series"] if ".price_" not in k or (rule := edition.rule_for(edition.series_item(k, "price"))) is not None and rule.public == edition.YES]
        return out

    def source(id: str, s: dict) -> dict:
        text(s.get("title") or "", id)
        return {**s, "quote": None if s.get("quote") and quotes_a_price(s["quote"]) else s.get("quote")}

    out = {**library, "sources": {i: source(i, s) for i, s in library["sources"].items()}, "events": [event(e) for e in library["events"]]}
    if unknown:
        raise Undecided("These sentences quote a price. Reword each one in tools/site/event_words.json, or say there why it may stay:\n  " + "\n  ".join(unknown))
    return out


def quotes_a_price(sentence: str) -> bool:
    """Whether a sentence names a market price in dollars or cents. Pump prices are EIA's own."""
    return bool(MONEY.search(sentence) and PRICED.search(sentence)) and not OWN_SURVEY.search(sentence) and not OTHER_MONEY.search(sentence)


#: Files that the repository cannot carry whole. It carries these copies, and ``analytics/events.py`` reads them where the full file is missing.
COPIES = ("events.json", "refinery_events.json")


def write_copies(reference: Path) -> list[Path]:
    """Write ``events.public.json`` and ``refinery_events.public.json`` beside the full files, for the repository."""
    out = []
    for name in COPIES:
        if (reference / name).exists():
            target = (reference / name).with_suffix(".public.json")
            atomic_write_json(target, without_prices(f"reference/{name}", json.loads((reference / name).read_text(encoding="utf-8"))))
            out.append(target)
    return out


def report(out: Path, version: str, tally: Tally) -> dict[str, Any]:
    """What this folder holds, what is missing and why."""
    listed = {r.id: r for r in edition.rules()}
    return {
        "edition": "public", "dataset": version, "rule_file": edition.FILE,
        "left_out": [{"rule": i, "items": n, "name": listed[i].name, "owner": listed[i].owner, "reason": listed[i].reason} for i, n in sorted(tally.left.items())],
        "changed": [{"rule": i, "items": tally.kept[i], "name": listed[i].name, "reason": listed[i].reason} for i in listed if i in tally.kept and listed[i].public in (edition.FORECAST, edition.WITHOUT_PRICES)],
        "files": {p.relative_to(out).as_posix(): {"bytes": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in _files(out)},
    }


def _files(folder: Path) -> Iterator[Path]:
    return (p for p in sorted(folder.rglob("*")) if p.is_file())


def main(argv: Iterable[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, default=ROOT / "output" / "public-data")
    p.add_argument("--copies", action="store_true", help="only write events.public.json and refinery_events.public.json into data/reference, for the repository")
    args = p.parse_args(None if argv is None else list(argv))
    try:
        if args.copies:
            print("\n".join(str(x) for x in write_copies(get_settings().reference_dir)))
            return 0
        make(args.out)
    except Undecided as e:
        print(e, file=sys.stderr)
        return 1
    done = json.loads((args.out / REPORT).read_text(encoding="utf-8"))
    print(f"{args.out}: {len(done['files']):,} files, {sum(f['bytes'] for f in done['files'].values()) / 1e6:.0f} MB")
    for x in done["left_out"]:
        print(f"   left out: {x['name']} ({x['items']:,}). {x['reason']}")
    for x in done["changed"]:
        print(f"   changed:  {x['name']} ({x['items']:,}). {x['reason']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
