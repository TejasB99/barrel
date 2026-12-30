"""Build the map files in ``data/geo`` and the manifest that describes them.

    python tools/build_geo.py                   build whatever is missing or out of date
    python tools/build_geo.py --only base water build these steps only
    python tools/build_geo.py --refresh         ask every source for a newer copy, then rebuild
    python tools/build_geo.py --force           rebuild even if nothing has changed
    python tools/build_geo.py --check           compare every file with the manifest and stop

A step is skipped when its code, its reference files and its downloads are the same as last
time and its files are still in place. Downloads go through RawStore, so a second run needs no
network. Run the steps one at a time on a small computer: each needs under 600 MB of memory.

The manifest also lists the files of two other tools, ``tools/hexworld/build.py`` and
``tools/build_storms.py``. Both write it again when they finish.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import logging
import re
import sys
import time
from pathlib import Path

from geo_common import GEO_DIR, Context, Layer, RawStore, atomic_write_bytes, atomic_write_json, utc_now, write_layer

from barrel.core.taxonomy import REGIONS, STATE_TO_PADD, STATE_TO_SUBPADD

log = logging.getLogger("barrel.geo")
TOOLS = Path(__file__).resolve().parent
REFERENCE = GEO_DIR / "reference"
MANIFEST = GEO_DIR / "manifest.json"
STATE = GEO_DIR / "build_state.json"        # what each step was built from; the browser does not need it
STEPS = {                                   # step: (module, reference files it reads)
    "base": ("geo_base", []),
    "world": ("geo_world", []),
    "cities": ("geo_cities", []),
    "infra": ("geo_infra", ["biofuel_plant_sites.json", "position_fixes.json", "spr_sites.json"]),
    "water": ("geo_water", []),
    # Fine shores: cut from the same counties, along the borders of us_states, with the water around petroleum docks.
    "shores": ("geo_shores", ["../base/us_states.geojson", "../base/neighbors.geojson", "../base/lakes.geojson", "../base/rivers.geojson", "../water/petroleum_docks.geojson", "../../../tools/hexworld/geo.py"]),
    "terrain": ("geo_terrain", ["../base/lakes.geojson"]),        # lakes are left blank, so the world step comes first
}


def read_json(path: Path, default: object) -> object:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def code_files(module: str, found: set[str] | None = None) -> set[str]:
    """The module and every geo_ helper it imports, directly or not."""
    found = set() if found is None else found
    if module not in found:
        found.add(module)
        for helper in re.findall(r"^(?:from|import) (geo_\w+)", (TOOLS / f"{module}.py").read_text(encoding="utf-8"), re.M):
            code_files(helper, found)
    return found


def recipe(step: str) -> str:
    """A hash of everything on this computer that shapes the step's output, apart from its downloads."""
    module, references = STEPS[step]
    h = hashlib.sha256()
    for path in [*(TOOLS / f"{m}.py" for m in sorted(code_files(module))), *(REFERENCE / r for r in references)]:
        h.update(path.read_bytes().replace(b"\r\n", b"\n"))
    h.update(json.dumps([STATE_TO_PADD, STATE_TO_SUBPADD, sorted((r.id, r.name) for r in REGIONS.values())], sort_keys=True).encode())
    return h.hexdigest()


def reason_to_build(step: str, state: dict, layers: dict[str, dict], raw: RawStore) -> str | None:
    """Why the step must run, or None when its files are up to date."""
    last = state.get(step)
    if not last:
        return "not built yet"
    if last["recipe"] != recipe(step):
        return "its code or reference data changed"
    for layer_id in last["layers"]:
        entry = layers.get(layer_id)
        if entry is None or problem_with(entry, quick=True):
            return f"{layer_id} is missing or damaged"
    manifests: dict[str, dict] = {}
    for key, sha in last["downloads"].items():
        source, _, name = key.rpartition("/")
        now = manifests.setdefault(source, raw.manifest(source)).get(name)
        if now is None or not now["sha256"].startswith(sha):
            return f"the download {key} changed"
    return None


def problem_with(entry: dict, quick: bool = False) -> str | None:
    """What is wrong with a published layer, or None. A quick look compares sizes only."""
    if "files" in entry:
        changed = [name for name, sha in entry["files"].items() if not (GEO_DIR / name).exists() or hashlib.sha256((GEO_DIR / name).read_bytes()).hexdigest() != sha]
        return f"{', '.join(changed)}: missing, or the content differs from the manifest" if changed else None
    if entry["format"] != "geojson":
        folder = GEO_DIR / entry["path"].split("/{")[0]
        tiles = list(folder.rglob("*.webp"))
        size = sum(t.stat().st_size for t in tiles)
        return None if (len(tiles), size) == (entry["feature_count"], entry["bytes"]) else f"{len(tiles)} tiles and {size:,} bytes, expected {entry['feature_count']} and {entry['bytes']:,}"
    path = GEO_DIR / entry["path"]
    if not path.exists() or path.stat().st_size != entry["bytes"]:
        return "missing, or not the expected size"
    if quick:
        return None
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != entry["sha256"]:
        return "content differs from the manifest"
    features = json.loads(data)["features"]
    ids = [f["id"] for f in features]
    if len(features) != entry["feature_count"] or len(set(ids)) != len(ids):
        return "wrong number of features, or an id is used twice"
    return None


def other_entry(id: str, title: str, names: list[str], sources: list[dict], *, count: int, shape: str, notes: str, fields: dict) -> dict:
    """An entry for files that another tool wrote. ``sources`` is the list which those files hold themselves."""
    data = {name: (GEO_DIR / name).read_bytes() for name in names}
    joined = lambda words: "; ".join(dict.fromkeys(filter(None, words)))
    return {
        "id": id, "title": title, "path": names[0] if len(names) == 1 else f"{names[0].split('/')[0]}/", "format": "geojson" if len(names) == 1 else "hexagons", "geometry_type": shape,
        "feature_count": count, "bytes": sum(map(len, data.values())), "source": joined(f"{s['publisher']}, {s['name']}".replace("U.S.", "US") for s in sources), "source_url": sources[0]["url"],
        "licence": joined(s["licence"] for s in sources), "attribution": joined(s.get("attribution") or s["publisher"].replace("U.S.", "US") for s in sources),
        "vintage": joined(s.get("vintage") for s in sources), "retrieved": max(s["retrieved"] for s in sources), "notes": notes, "fields": fields, "checks": {},
        "sources": [{"source": f"{s['publisher']}, {s['name']}".replace("U.S.", "US"), "url": s["url"], "licence": s["licence"], "vintage": s.get("vintage", ""), **({"citation": s["citation"]} if s.get("citation") else {}),
                     **({"download": [s["download"]] if isinstance(s["download"], str) else s["download"]} if s.get("download") else {})} for s in sources],
        "files": {name: hashlib.sha256(content).hexdigest() for name, content in data.items()},
    }


def other_files() -> list[dict]:
    """The files of the two other tools: Hex World with its platforms and oil fields, and the storms."""
    found = []
    if world := read_json(GEO_DIR / "hex" / "manifest.json", {}):
        drawn = [f"hex/{part['file']}" for part in (*world["levels"], world["shade"], world["heights"])]
        found.append(other_entry("hex", "Hex World", drawn, [s for s in world["sources"] if "file" not in s], count=sum(level["count"] for level in world["levels"]), shape="Hexagon",
                                 notes="The ground of the hexagon map: height, land cover, relief and region of every hexagon. hex/manifest.json gives the rules.", fields=world["about"]["fields"]))
    for name in ("infra/offshore_platforms.geojson", "infra/oil_fields.geojson"):
        if own := read_json(GEO_DIR / name, {}):
            found.append(other_entry(Path(name).stem, own["title"], [name], own["sources"], count=len(own["features"]), shape="Point" if "platforms" in name else "Polygon", notes=" ".join(own["notes"]), fields=own["fields"]))
    if own := read_json(GEO_DIR / "storms.json", {}).get("metadata"):
        history = {"name": "Atlantic hurricane database (HURDAT2)", "publisher": own["attribution"], "url": own["source_url"], "licence": own["licence"],
                   "vintage": f"Seasons {own['first_season']} to {own['last_season']}", "retrieved": own["retrieved_at"][:10]}
        land = {"name": own["land"].partition(", ")[2], "publisher": "US Census Bureau", "url": own["land_url"], "licence": own["licence"], "vintage": "Boundaries as of 1 January 2021", "retrieved": history["retrieved"]}
        found.append(other_entry("storms", own["title"], ["storms.json"], [history, land], count=own["storms"], shape="LineString", notes=" ".join([own["included_if"], *own["notes"]]), fields=own["fields"]))
    return found


def write_manifest(layers: dict[str, dict] | None = None, state: dict | None = None) -> None:
    """Write the list of every map file. Without arguments it takes the layers of this tool as they stand in the last list."""
    layers = {e["id"]: e for e in read_json(MANIFEST, {"layers": []})["layers"]} if layers is None else layers
    state = read_json(STATE, {}) if state is None else state
    order = [layer_id for step in STEPS for layer_id in state.get(step, {}).get("layers", [])]
    entries = [*(layers[i] for i in order if i in layers), *other_files()]
    payload = {
        "about": "Every map file BARREL serves, with its source, licence, date and accuracy. Paths are relative to /geo/. Built by tools/build_geo.py, tools/hexworld/build.py and tools/build_storms.py.",
        "coordinates": "WGS 84 longitude and latitude, rounded to 4 decimals (about 11 metres)",
        "total_bytes": sum(e["bytes"] for e in entries),
        "attribution": sorted({a for e in entries for a in ([e["attribution"]] if e["format"] == "raster_tiles" else e["attribution"].split("; ")) if a}),
        "layers": entries,
        "unavailable": read_json(REFERENCE / "not_available.json", []),
        "not_listed": {"reference/": "Facts that the tools read. Each file names its sources.", "hex/manifest.json": "Describes the files of Hex World.",
                       "build_state.json": "What each step was built from."},
    }
    before = read_json(MANIFEST, {})
    if {k: v for k, v in before.items() if k != "generated"} != payload:
        atomic_write_json(MANIFEST, {"generated": utc_now(), **payload})


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", nargs="+", choices=list(STEPS), default=list(STEPS), metavar="STEP", help=f"steps to run: {', '.join(STEPS)}")
    parser.add_argument("--refresh", action="store_true", help="ask every source for a newer copy")
    parser.add_argument("--force", action="store_true", help="rebuild even if nothing has changed")
    parser.add_argument("--check", action="store_true", help="check the files and stop")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    logging.getLogger("httpx").setLevel(logging.WARNING)

    manifest, state = read_json(MANIFEST, {"layers": []}), read_json(STATE, {})
    layers = {e["id"]: e for e in manifest["layers"]}
    if args.check:
        bad = {i: p for i, e in layers.items() if (p := problem_with(e))}
        for i, e in layers.items():
            log.info("%-24s %7s features %11s bytes  %s", i, f"{e['feature_count']:,}", f"{e['bytes']:,}", bad.get(i, "ok"))
        return 1 if bad or not layers else 0

    raw = RawStore()
    for step in args.only:
        reason = "asked to" if args.force or args.refresh else reason_to_build(step, state, layers, raw)
        if reason is None:
            log.info("%s: up to date", step)
            continue
        log.info("%s: building, %s", step, reason)
        started, ctx, made_from = time.monotonic(), Context(raw, args.refresh), recipe(step)
        built = importlib.import_module(STEPS[step][0]).build(ctx)
        entries = [write_layer(b) if isinstance(b, Layer) else b for b in built]
        for old in set(state.get(step, {}).get("layers", [])) - {e["id"] for e in entries}:       # a layer this step no longer makes
            if layers.get(old, {}).get("format") == "geojson":
                (GEO_DIR / layers[old]["path"]).unlink(missing_ok=True)
            layers.pop(old, None)
        layers.update({e["id"]: e for e in entries})
        state[step] = {"recipe": made_from, "built_at": utc_now(), "layers": [e["id"] for e in entries],
                       "downloads": {k: sha[:16] for k, sha in sorted(ctx.used.items())}}
        write_manifest(layers, state)
        atomic_write_bytes(STATE, json.dumps(state).encode())
        log.info("%s: %d layers, %s bytes, %.0f seconds", step, len(entries), f"{sum(e['bytes'] for e in entries):,}", time.monotonic() - started)
    write_manifest(layers, state)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
