"""Every registered source, joined to its copy on this computer: what it is for, and when BARREL last got it.

A source reaches the screen in one of four ways. Its figures are in the dataset, it draws part
of the map, the server asks for it while BARREL runs, or somebody read values in it and wrote
them into a reference file. Each way leaves its date in another place, so this module looks in
all of them: the manifests of the downloaded files, the manifest of the map, and the register.
"""

from __future__ import annotations

import json
from datetime import timezone
from email.utils import parsedate_to_datetime
from fnmatch import fnmatchcase
from functools import lru_cache
from pathlib import Path

import pandas as pd

from ..config import Settings
from ..store.frames import has_table, largest, read_table
from ..store.raw import read_when_free

LIVE = {"nws_alerts", "nhc_live"}       # folders that connectors/hazards.py fills while somebody looks at the map

STATUS = {
    "dataset": "current", "live": "live request", "map": "part of the map", "reference": "reference file",
    "optional": "optional", "planned": "not used yet", "withheld": "not shown here",
}
NOT_ASKED = "not shown here"            # a live source in the public edition, because no server stands behind it
#: Sources whose figures belong to somebody else, and what the public edition still uses them for.
WITHHELD = {"eia_spot_and_futures_prices": ["Some forecasts. BARREL works them out beforehand with these prices.", "This public edition does not show the prices themselves."]}


def catalogue(settings: Settings, folder: Path, report: dict) -> dict:
    """All sources in the order of the register, the rejected ones, and files that the register does not explain.

    ``folder`` and ``report`` belong to the live dataset.
    """
    registry = _read(settings.reference_dir / "dataset_registry.json")
    entries = registry.get("datasets", [])
    files = _files(entries, report, settings.raw_dir)
    mine, layers, newest = _owners(entries, files), _layers(settings.geo_dir), _newest(folder, report.get("latest_week"))
    rows = [_describe(e, mine[e["id"]], _drawn(e, mine[e["id"]], layers), newest.get(e["id"]), report) for e in entries]
    claimed = {f["name"] for fs in mine.values() for f in fs}
    return {"sources": rows, "note": registry.get("note", ""), "rejected": registry.get("considered_and_rejected", []),
            "unregistered": [f for n, f in files.items() if f["in_dataset"] and n not in claimed]}


def missed(settings: Settings, report: dict) -> dict[str, dict]:
    """The files of the dataset that the last refresh could not check, by name."""
    mine = _files([{"raw_source": list(report.get("sources", {}))}], report, settings.raw_dir)
    return {n: f for n, f in mine.items() if f["in_dataset"] and f.get("stale")}


def unchecked(settings: Settings, report: dict) -> list[str]:
    """One sentence for each source of the dataset that the last refresh could not check, with the age of the copy in use."""
    return [x["text"] for x in out_of_date(settings, report)]


def out_of_date(settings: Settings, report: dict) -> list[dict]:
    """The sources of the dataset that the last refresh could not check: name, id in the register, the last day on which the copy in use was the newest, and a sentence."""
    entries, old = _read(settings.reference_dir / "dataset_registry.json").get("datasets", []), missed(settings, report)
    mine, groups, named = _owners(entries, old), [], set()
    for e in entries:                               # a file with the data of two owners is named once
        files = [f for f in mine[e["id"]] if f["name"] not in named]
        if files:
            groups.append((e["name"], e["id"], files))
            named |= {f["name"] for f in files}
    return [{"name": title, "source": id, "since": _iso(min((t for f in files if (t := f.get("checked_at") or f.get("retrieved_at"))), default=None)), "text": _in_use(title, files)}
            for title, id, files in [*groups, *((n, None, [f]) for n, f in old.items() if n not in named)]]


def _in_use(title: str, files: list[dict]) -> str:
    copied, confirmed = (min((f[k] for f in files if f.get(k)), default=None) for k in ("retrieved_at", "checked_at"))
    text = f"{title}: the last refresh could not check this source. BARREL uses " + (f"the copy from {_day(copied)}" if copied else "an older copy")
    return text + (f", which was still the newest on {_day(confirmed)}." if copied and confirmed and _day(confirmed) != _day(copied) else ".")


def _read(path: Path) -> dict:
    """A JSON file, or nothing if it is missing. It is read again only after it has changed."""
    return _load(path, path.stat().st_mtime_ns) if path.exists() else {}


@lru_cache(maxsize=64)
def _load(path: Path, changed: int) -> dict:
    try:
        return json.loads(read_when_free(path).decode("utf-8"))
    except json.JSONDecodeError:
        return {}


def places(entry: dict) -> list[str]:
    """Where the copy lies under ``data/raw``: folders, or files such as ``eia_bulk/PET.zip`` and ``geo_usace/docks_*``."""
    raw = entry.get("raw_source")
    return list(raw) if isinstance(raw, list) else [raw] if raw else []


def _files(entries: list[dict], report: dict, raw: Path) -> dict[str, dict]:
    """Every downloaded file by name. For a file in the dataset, the copy that the dataset was built from."""
    found: dict[str, dict] = {}
    for folder in sorted({p.split("/")[0] for e in entries for p in places(e)}):
        found |= {f"{folder}/{n}": {**row, "name": f"{folder}/{n}", "in_dataset": False, "newer_copy": False} for n, row in _read(raw / folder / "_manifest.json").items()}
    for name, used in report.get("sources", {}).items():
        on_disk = found.get(name)
        same = on_disk is not None and on_disk.get("sha256") == used.get("sha256")
        # The manifest knows of later checks. It is the wrong one to ask if those brought other bytes than the dataset holds.
        found[name] = {**(on_disk if same else used), "name": name, "stage": used.get("stage"), "in_dataset": True, "newer_copy": on_disk is not None and not same}
    return found


def _owners(entries: list[dict], files: dict[str, dict]) -> dict[str, list[dict]]:
    """Which files belong to each source. A named file beats a named folder, and it can hold the data of two owners. Where sources share a folder the address decides."""
    out: dict[str, list[dict]] = {e["id"]: [] for e in entries}
    by_folder: dict[str, list[tuple[dict, list[str]]]] = {}
    for e in entries:
        for folder in {p.split("/")[0] for p in places(e)}:
            by_folder.setdefault(folder, []).append((e, places(e)))
    for name, f in files.items():
        folder = name.split("/")[0]
        where = by_folder.get(folder, [])
        named = [e for e, at in where if any(name == p or "*" in p and fnmatchcase(name, p) for p in at)]
        shared = [e for e, at in where if folder in at]
        for e in named or (shared if len(shared) == 1 else [e for e in shared if (f.get("url") or "").startswith(e["url"])]):
            out[e["id"]].append(f)
    return out


def _layers(geo: Path) -> list[dict]:
    """What the map draws, with the addresses and the edition behind each part. The manifest lists every map file."""
    return [{"title": x["title"], "retrieved": x.get("retrieved"), "url": url, "edition": s.get("vintage")}
            for x in _read(geo / "manifest.json").get("layers", []) for s in x.get("sources", []) for url in (s.get("url"), *s.get("download", [])) if url]


def _drawn(entry: dict, files: list[dict], layers: list[dict]) -> list[dict]:
    """The parts of the map that rest on this source, each once."""
    addresses = {f["url"] for f in files if f.get("url")}
    folders = {a[:a.rfind("/") + 1] for a in addresses}         # hundreds of files can come from one folder
    hits = [p for p in layers if p["url"] == entry["url"] or p["url"] in addresses or any(a.startswith(p["url"]) for a in folders)]
    return list({p["title"]: p for p in reversed(hits)}.values())[::-1]


def _role(entry: dict, files: list[dict], layers: list[dict], public: bool = False) -> str:
    if public and entry["id"] in WITHHELD:
        return "withheld"
    if entry.get("status") == "planned":
        return "planned"
    if any(f["in_dataset"] for f in files):
        return "dataset"
    if entry.get("status") == "optional":
        return "optional"
    if LIVE & {p.split("/")[0] for p in places(entry)}:
        return "live"
    words = " ".join(entry.get("used_for") or []).lower()
    return "map" if layers or "map" in words or "data/geo" in words else "reference"


def _describe(entry: dict, files: list[dict], layers: list[dict], newest: str | None, report: dict) -> dict:
    role = _role(entry, files, layers, report.get("edition") == "public")
    if role == "withheld":
        entry = {**entry, "used_for": WITHHELD[entry["id"]]}
    status = NOT_ASKED if role == "live" and report.get("edition") == "public" else STATUS[role]
    failed = [f for f in files if f.get("stale")]
    stages = {f.get("stage"): report.get("stages", {}).get(f.get("stage"), {}) for f in files if f["in_dataset"]}
    broken = [s.get("error") or "the last refresh failed" for s in stages.values() if s and not s.get("ok")]
    problem = next((f.get("error") or "the source did not answer" for f in failed), None) or next(iter(broken), None)
    at, how = _retrieved(entry, files, layers) if role != "planned" else (None, None)
    published = max(filter(None, map(_published, files)), default=None)
    return {
        "entry": entry, "role": role, "status": "older copy" if problem else status, "problem": problem,
        "newest": newest or (f"Edition of {_day(published)}" if role == "dataset" and published else None),
        "last_retrieved": at, "retrieved_from": how, "published": published, "credit": _credit(entry.get("attribution_text"), published, at),
        "layers": layers, "files": sorted(files, key=lambda f: (f.get("checked_at") or "", f["name"]), reverse=True),
    }


def _credit(words: str | None, published: str | None, at: str | None) -> str | None:
    """The credit that the publisher asks for, word for word, with the dates that it leaves to the user filled in."""
    if words and published:
        words = words.replace("(month and year of publication)", f"({pd.Timestamp(published):%B %Y})")
    return words.replace("[access date]", f"(accessed {_day(at)})") if words and at else words


def _retrieved(entry: dict, files: list[dict], layers: list[dict]) -> tuple[str | None, str | None]:
    """The last time BARREL got this source or was told that nothing had changed, and what that rests on."""
    times = [t for f in files if (t := f.get("checked_at") or f.get("retrieved_at"))]
    if times:
        return max(times), "download"
    days = [p["retrieved"] for p in layers if p["retrieved"]]
    return (max(days), "map") if days else (entry.get("checked_on"), "read")


def _published(file: dict) -> str | None:
    """When the publisher last changed the file, as the server said when it sent the file."""
    return _moment(file.get("last_modified"))


@lru_cache(maxsize=2048)
def _moment(header: str | None) -> str | None:
    try:
        return parsedate_to_datetime(header).astimezone(timezone.utc).isoformat()
    except (TypeError, ValueError):
        return None


# --- how far the figures reach --------------------------------------------------------

def reach(folder: Path, report: dict) -> str | None:
    """The newest week and month of EIA's petroleum data in this dataset, in words."""
    return _newest(folder, report.get("latest_week")).get("eia_pet")


@lru_cache(maxsize=2)
def _newest(folder: Path, week: str | None) -> dict[str, str]:
    """The newest figure of each source in the dataset. File statistics answer this without loading a table."""
    out: dict[str, str] = {}
    month = largest(folder / "balance_residuals.parquet", "period")
    parts = [f"week to {_day(week)}" if week else "", f"month of {pd.Timestamp(month):%b %Y}" if month is not None else ""]
    if any(parts):
        text = ", ".join(filter(None, parts))
        out["eia_pet"] = text[0].upper() + text[1:]
    for source, table, column, say in (
        ("eia_steo", "steo_series", "last_updated", lambda x: f"Edition of {_day(x)}"), ("eia_seds", "state_demand", "year", lambda x: str(int(x))),
        ("eia_refinery_capacity", "refineries", "capacity_date", _day), ("us_treasury_bill_rates", "rates", "date", _day),
    ):
        last = largest(folder / f"{table}.parquet", column)
        if last is not None:
            out[source] = say(last)
    series = folder / "series.parquet"
    if has_table(series):
        spot = read_table(series, columns=["end"], filters=[("freq", "==", "D"), ("component", "==", "price_spot")]).end
        if len(spot):
            out["eia_spot_and_futures_prices"] = f"Spot prices of {_day(spot.max())}"
    weather = folder / "degree_days.parquet"
    if has_table(weather):
        observed = read_table(weather, columns=["period"], filters=[("freq", "==", "D"), ("basis", "==", "observed")]).period
        if len(observed):
            out["noaa_cpc_degree_days"] = _day(observed.max())
    return out


def _iso(x) -> str | None:
    return x and f"{pd.Timestamp(x):%Y-%m-%d}"


def _day(x) -> str:
    d = pd.Timestamp(x)
    return f"{d.day} {d:%b %Y}"
