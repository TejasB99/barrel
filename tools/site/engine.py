"""Write the engine of the public site: Python for the browser, BARREL's calculations and the public data.

    BARREL_DATA_DIR=output/public-data BARREL_EDITION=public ./.venv/Scripts/python.exe -X utf8 tools/site/engine.py --out output/site

The result is the folder ``engine/`` in the site. ``frontend/src/engine`` loads it in the reader's browser, and
``backend/barrel/web.py`` answers there.

    manifest.json               what there is, which parcel holds it and what the first question needs. Always read fresh
    pyodide-<fingerprint>/      Python itself, as its makers built it (three files)
    <parcel>.<fingerprint>.*    everything else. A name with a fingerprint never changes its content, so a browser may keep it

**Parcels.** ``python``, ``packages``, ``barrel`` and ``data`` load at the start. Every other file of the data folder has a parcel of
its own, and so do SciPy and Shapely: they load when a calculation opens them. ``first_files`` finds out what belongs to the start: it
asks the application the first questions of a reader and looks which files it opens.

**Python.** Pyodide and its packages come from the addresses in ``pyodide.json``, and each download is checked against its
fingerprint. They are compiled once, by Pyodide itself in Node, and kept in ``data/work/engine``.

**Data.** The tables become frames (``barrel/store/frames.py``), because a browser has no pyarrow. Each one is read back and must equal
the table, bit for bit.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import email.parser
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
import zipfile
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).parent
sys.path.insert(0, str(ROOT / "backend"))

import barrel  # noqa: E402, F401  First: it limits the memory that numpy and pyarrow reserve
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from barrel import web  # noqa: E402
from barrel.config import APP_VERSION, Settings, get_settings  # noqa: E402
from barrel.store import frames  # noqa: E402
from barrel.store.curated import REPEATED, CuratedStore  # noqa: E402

KEPT = ROOT / "data" / "work" / "engine"        # downloads, and what takes long to make. Never in Git
KEEP_DAYS = 14                                   # after the last build that used it
FORMAT = 1                                       # of manifest.json. The interface refuses another one
#: Where things stand in the browser's file system.
HOME, PACKAGES = "/barrel", "/lib/python3.14/site-packages"
LARGEST_FILE = 25 * 1024 * 1024                  # Cloudflare's limit
BUDGET = 30_000_000                              # bytes before the first result

#: Never run in a browser: tests, type hints, headers for C, tools for developers.
UNUSED = re.compile(
    r"(^|/)(tests?|_pyinstaller)/|\.(pyi|pyx|pxd|pxi|h|hpp|c|cpp|a|toml|typed|txt\.in)$|/py\.typed$|\.dist-info/((RECORD|WHEEL|INSTALLER|REQUESTED|direct_url\.json|top_level\.txt|entry_points\.txt)$|sboms/)"
    r"|^pydantic/mypy\.py$|^scipy/(datasets|io|misc|ndimage|odr|signal|stats|cluster)/")
#: The words of a licence inside a wheel.
LICENCE = re.compile(r"(^|/)(LICEN[CS]E|COPYING|NOTICE)[^/]*$|\.dist-info/licenses/[^/]+$", re.IGNORECASE)
#: numpy looks into its own descriptions while it loads.
NEEDS_TEXTS = r"^numpy/"
#: Of the time zones, those that BARREL's sources use. Each zone is a file, and a browser would have to make 600.
ZONES = re.compile(r"^tzdata/zoneinfo/(?!(America/New_York|US/Eastern|UTC|Etc/UTC|GMT|Etc/GMT|__init__\.py|tzdata\.zi|zone.*|iso3166\.tab)$)")
#: Parts of Python's library that need a window or a terminal. Packages import many of the others, some of them only when they are used.
LIBRARY_UNUSED = re.compile(r"^(idlelib|ensurepip|turtledemo|lib2to3|pydoc_data|tkinter|venv|curses|__phello__|test)/|^(turtle|antigravity|this|__hello__)\.py$|\.(bat|ini)$")
#: Files of the data folder that no calculation opens.
DATA_UNUSED = re.compile(r"(^|/)(\.[^/]+)$|^geo/(hex|terrain)/|^geo/water/waterways\.geojson$|^geo/build_state\.json$|^reference/(eia_series_map|refinery_locations|refinery_parents)\.csv$|^reference/fallback_observations\.json$|^public\.json$")
#: A folder with one version of a dataset or a model.
VERSION = re.compile(r"v\d{8}T\d{6}Z|[a-z_]+-\d{8}T\d{6}Z")
#: Smaller files than this, in bytes, load at the start: a journey over the network would take longer than they do.
SMALL = 2_000
#: Files that are always read together share a parcel.
TOGETHER = (
    ("trade", re.compile(r"/trade_(obs|series)\.frame$")), ("outlook", re.compile(r"/steo_(obs|series)\.frame$")), ("gasoline-rules", re.compile(r"^reference/gasoline_")),
    ("shapes", re.compile(r"^geo/base/us_(states|counties)\.geojson$")), ("places-on-the-map", re.compile(r"^geo/(infra/|manifest\.json$)")), ("saved-weeks", re.compile(r"^vintages/")), ("ledger", re.compile(r"^ledger/")), ("downloads", re.compile(r"^raw/")),
)


class NoEngine(RuntimeError):
    """The engine cannot be built. The message says what to do."""


# ---------------------------------------------------------------------------
# Python and its packages
# ---------------------------------------------------------------------------
def _pins() -> dict[str, Any]:
    return json.loads((HERE / "pyodide.json").read_text(encoding="utf-8"))


def _fetch(url: str, name: str, right: Callable[[bytes], bool]) -> Path:
    """A download that is kept, and checked each time it is used."""
    path = KEPT / "downloads" / name
    if not (path.exists() and right(path.read_bytes())):
        request = urllib.request.Request(url, headers={"User-Agent": "barrel-site-builder"})
        with urllib.request.urlopen(request, timeout=300) as reply:  # noqa: S310 - the addresses stand in pyodide.json
            data = reply.read()
        if not right(data):
            raise NoEngine(f"{url} is not the file that pyodide.json expects. Do not use it. Compare the version and the fingerprint there with the makers' page.")
        _keep(path, data)
    return path


def _keep(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_name(f".{path.name}.{os.getpid()}")
    draft.write_bytes(data)
    os.replace(draft, path)


def _made(kind: str, key: bytes, make: Callable[[], bytes]) -> bytes:
    """The result of long work, from an earlier build if ``key``, everything that goes into it, is the same."""
    path = KEPT / kind / hashlib.sha256(key).hexdigest()[:24]
    if not path.exists():
        _keep(path, make())
    os.utime(path)
    return path.read_bytes()


def _tidy() -> None:
    """Remove what no build used for a while. Each day brings new data, so the folder would grow for ever."""
    for path in (p for kind in ("compiled", "frames", "parcels") for p in (KEPT / kind).glob("*")):
        if path.stat().st_mtime < time.time() - KEEP_DAYS * 86_400:
            path.unlink(missing_ok=True)


def _pyodide() -> Path:
    """The folder with Pyodide as npm gives it."""
    pins = _pins()
    package = _fetch(pins["npm"], pins["npm"].rsplit("/", 1)[1], lambda b: "sha512-" + base64.b64encode(hashlib.sha512(b).digest()).decode() == pins["integrity"])
    folder = KEPT / f"pyodide-{pins['version']}"
    if not (folder / "pyodide-lock.json").exists():
        draft = Path(tempfile.mkdtemp(dir=KEPT))
        with tarfile.open(package) as t:
            t.extractall(draft, filter="data")
        shutil.rmtree(folder, ignore_errors=True)
        os.replace(draft / "package", folder)
        draft.rmdir()
    return folder


def _wheels(names: Iterable[str]) -> dict[str, Path]:
    """The packages as Pyodide's makers built them, each checked against Pyodide's own list."""
    listed, base = json.loads((_pyodide() / "pyodide-lock.json").read_text(encoding="utf-8"))["packages"], _pins()["wheels"]
    return {n: _fetch(base + listed[n]["file_name"], listed[n]["file_name"], lambda b, n=n: hashlib.sha256(b).hexdigest() == listed[n]["sha256"]) for n in names}


def packages() -> list[dict[str, str]]:
    """Everything in the engine that others wrote, with ``name``, ``version``, ``licence``, ``url`` and ``text``: the words of the licence, which must go along with each copy."""
    pins, out = _pins(), []
    for x in pins["without_a_wheel"]:
        text = _fetch(x["text"], f"licence-{x['sha256'][:16]}.txt", lambda b, x=x: hashlib.sha256(b).hexdigest() == x["sha256"])
        out.append({**{k: x[k] for k in ("name", "version", "licence", "url")}, "text": text.read_text(encoding="utf-8")})
    for wheel in _wheels([*pins["start"], *(n for names in pins["later"].values() for n in names)]).values():
        with zipfile.ZipFile(wheel) as z:
            about = email.parser.BytesParser().parsebytes(z.read(next(n for n in z.namelist() if n.endswith(".dist-info/METADATA"))))
            texts = sorted(n for n in z.namelist() if LICENCE.search(n))
        kinds = [c.rsplit(" :: ", 1)[1].removesuffix(" License") for c in about.get_all("Classifier", []) if c.startswith("License :: OSI Approved ::")]
        pages = dict(x.split(", ", 1) for x in about.get_all("Project-URL", []))
        short = (about["License"] or "").strip().splitlines()
        out.append({
            "name": about["Name"], "version": about["Version"], "licence": about["License-Expression"] or " or ".join(kinds) or (short[0] if short else ""),
            "url": about["Home-page"] or next((v for k in ("repository", "source", "homepage") for name, v in pages.items() if name.lower().startswith(k)), ""),
            "text": "\n\n".join(_licence_text(wheel, n) for n in texts),
        })
    return out


def _licence_text(wheel: Path, name: str) -> str:
    with zipfile.ZipFile(wheel) as z:
        return z.read(name).decode("utf-8", errors="replace").strip()


def _zip(files: Iterable[tuple[str, bytes]]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        for name, data in files:
            z.writestr(zipfile.ZipInfo(name), data)
    return out.getvalue()


def _from_wheels(wheels: Iterable[Path]) -> Iterator[tuple[str, bytes]]:
    for wheel in wheels:
        with zipfile.ZipFile(wheel) as z:
            for info in z.infolist():
                if not info.is_dir() and not UNUSED.search(info.filename) and not ZONES.search(info.filename):
                    yield info.filename, z.read(info)


@dataclass(frozen=True)
class Job:
    files: list[tuple[str, bytes]]
    texts: str                      # the files that keep the descriptions of their functions, as a regular expression


def _compiled(jobs: list[Job]) -> list[list[tuple[str, bytes]]]:
    """The files with their Python sources compiled. Sources that were compiled before come from the kept copy."""
    recipe = b"".join((HERE / n).read_bytes() for n in ("engine_compile.py", "engine_compile.mjs", "pyodide.json"))
    out: dict[int, list[tuple[str, bytes]]] = {}
    with tempfile.TemporaryDirectory() as folder:
        work, wanted = Path(folder), []
        for i, job in enumerate(jobs):
            packed = _zip(job.files)
            key = recipe + job.texts.encode() + packed
            if (KEPT / "compiled" / hashlib.sha256(key).hexdigest()[:24]).exists():
                out[i] = opened(_made("compiled", key, lambda: b""))
                continue
            (work / f"{i}.zip").write_bytes(packed)
            wanted.append((i, key, {"take": f"{i}.zip", "give": f"{i}.out", "texts": job.texts}))
        if wanted:
            (work / "jobs.json").write_text(json.dumps([w[2] for w in wanted]), encoding="utf-8")
            node = shutil.which("node")
            if not node:
                raise NoEngine("Node is missing. It compiles Python for the browser. Install Node 22 or newer.")
            done = subprocess.run([node, str(HERE / "engine_compile.mjs"), str(_pyodide()), str(work), str(HERE / "engine_compile.py")], capture_output=True, text=True, encoding="utf-8")
            if done.returncode:
                raise NoEngine(f"Python for the browser did not compile the sources:\n{(done.stderr or done.stdout)[-3000:]}")
            for i, key, job in wanted:
                out[i] = opened(_made("compiled", key, (work / job["give"]).read_bytes))
    return [out[i] for i in range(len(jobs))]


# ---------------------------------------------------------------------------
# Parcels
# ---------------------------------------------------------------------------
def joined(files: Iterable[tuple[str, bytes]]) -> bytes:
    """Several files as one: the length of a list, the list of names and sizes as JSON, and the contents one after the other."""
    files = list(files)
    head = json.dumps([[n, len(b)] for n, b in files], separators=(",", ":"), ensure_ascii=False).encode()
    return b"".join([len(head).to_bytes(4, "little"), head, *(b for _, b in files)])


def opened(data: bytes) -> list[tuple[str, bytes]]:
    """The files in ``joined``."""
    at = 4 + int.from_bytes(data[:4], "little")
    out = []
    for name, size in json.loads(data[4:at]):
        out.append((name, data[at:at + size]))
        at += size
    return out


def contents(parcel: bytes) -> Iterator[tuple[str, bytes]]:
    """The files in a finished parcel, for a search through the site. A table comes as Parquet, which other tools can read.

    A name says ``public data`` where the browser has ``/barrel/data``. On a computer, that folder holds things that stay at home.
    """
    for name, data in opened(frames.unsqueeze(parcel)):
        name = name.replace(f"{HOME}/data/", "public data/")
        if name.endswith(frames.SUFFIX):
            out = io.BytesIO()
            frames.read_frame(data).to_parquet(out)
            name, data = name.removesuffix(frames.SUFFIX) + ".parquet", out.getvalue()
        yield name, data


def _fingerprint(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


class Folder:
    """The folder ``engine/`` that is being written."""

    def __init__(self, out: Path):
        self.out, self.parcels = out, {}

    def write(self, name: str, data: bytes) -> str:
        path = self.out / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        if len(data) > LARGEST_FILE:
            raise NoEngine(f"engine/{name} has {len(data):,} bytes. Cloudflare takes files of up to {LARGEST_FILE:,}. Split the parcel.")
        return name

    def parcel(self, name: str, files: Iterable[tuple[str, bytes]], what: str) -> None:
        """Pack files with zstd. Python opens it in the browser, because browsers themselves do not all know zstd, and gzip is a third larger."""
        data = joined(files)
        packed = _made("parcels", b"%d" % frames.LEVEL + data, lambda: frames.squeeze(data))
        self.parcels[name] = {"file": self.write(f"{name}.{_fingerprint(packed)}.zst", packed), "bytes": len(packed), "sha256": hashlib.sha256(packed).hexdigest(), "what": what}


# ---------------------------------------------------------------------------
# BARREL and its data
# ---------------------------------------------------------------------------
def _program() -> list[tuple[str, bytes]]:
    """BARREL's own code and the files beside it."""
    folder = ROOT / "backend" / "barrel"
    return [(f"backend/{p.relative_to(folder.parent).as_posix()}", p.read_bytes().replace(b"\r\n", b"\n")) for p in sorted(folder.rglob("*"))
            if p.is_file() and p.suffix in {".py", ".json", ".csv", ".html", ".css", ".txt"} and "__pycache__" not in p.parts]


def _frame(path: Path) -> bytes:
    """A table without pyarrow. Kept from the last time if the table is the same."""
    plain = REPEATED.get(path.stem, []) if path.parent.parent.name == "curated" else []

    def make() -> bytes:
        table = pd.read_parquet(path, read_dictionary=plain or None)
        blob = frames.frame_bytes(table, plain)
        pd.testing.assert_frame_equal(table, frames.read_frame(blob, None, plain), check_exact=True, check_freq=False)
        return blob

    return _made("frames", Path(frames.__file__).read_bytes() + " ".join(plain).encode() + path.read_bytes(), make)


def _numbers(path: Path) -> bytes:
    """Stored numbers without a packing of their own. The parcel packs them better, and the browser opens them once instead of twice."""
    with np.load(path, allow_pickle=False) as stored:
        out = io.BytesIO()
        np.savez(out, **{k: stored[k] for k in stored.files})
    return out.getvalue()


def _in_use(pointer: Path) -> set[str]:
    """The live version, and the one before it while that one still answers: a new nowcast model starts with a later report (``Registry.serving``)."""
    live = pointer.read_text(encoding="utf-8").strip()
    file = pointer.parent / live / "card.json"
    card = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
    before, first = card.get("before"), card.get("first_report")
    return {live, before} if before and first and date.fromisoformat(first[:10]) >= date.today() - timedelta(days=14) else {live}


def _live(folder: Path) -> Iterator[Path]:
    """Every file, but of versioned things only the version in use."""
    old = {v for pointer in folder.rglob("CURRENT") for v in pointer.parent.iterdir() if v.is_dir() and v.name not in _in_use(pointer)}
    for path in sorted(folder.rglob("*")):
        if path.is_file() and not any(o in path.parents for o in old):
            yield path


def _data(settings: Settings) -> dict[str, bytes]:
    """The data folder as the browser gets it: name below ``data/`` and content."""
    out = {}
    for part in ("curated", "reference", "models", "ledger", "vintages", "geo"):
        for path in _live(settings.data_dir / part) if (settings.data_dir / part).exists() else ():
            name = path.relative_to(settings.data_dir).as_posix()
            if DATA_UNUSED.search(name) or path.suffix not in {".parquet", ".npz", ".json", ".geojson", ".csv", ".jsonl", ""}:
                continue
            if path.suffix == ".parquet":
                out[name.removesuffix(".parquet") + frames.SUFFIX] = _frame(path)
            elif path.suffix == ".npz":
                out[name] = _numbers(path)
            elif path.suffix in {".json", ".geojson"}:
                out[name] = json.dumps(json.loads(path.read_text(encoding="utf-8")), separators=(",", ":"), ensure_ascii=False).encode()
            else:
                out[name] = path.read_bytes()
    for path in sorted((settings.data_dir / "raw").glob("*/_manifest.json")) if (settings.data_dir / "raw").exists() else ():
        out[path.relative_to(settings.data_dir).as_posix()] = path.read_bytes()
    return out


#: What a reader asks first on the scenario screen. The files behind these answers load at the start.
FIRST = (("GET", "/api/scenario/options", None), ("GET", "/api/scenario/templates", None), ("GET", "/api/scenario/saved", None))


def first_files() -> set[str]:
    """The files that the first questions open, below BARREL's folder in the browser: parts of the program, and of ``data/``.

    A new process asks them, so nothing is loaded already. It runs the same engine as the browser.
    """
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "first.json"
        done = subprocess.run([sys.executable, "-X", "utf8", str(Path(__file__)), "--first", str(out)], capture_output=True, text=True, encoding="utf-8")
        if done.returncode:
            raise NoEngine(f"The first questions of a reader fail on this data:\n{(done.stderr or done.stdout)[-3000:]}")
        return set(json.loads(out.read_text(encoding="utf-8")))


def _ask_first(out: Path) -> None:
    """Ask the first questions in this process, and write down which files that took."""
    data, code, seen = get_settings().data_dir.resolve(), (ROOT / "backend" / "barrel").resolve(), set()

    def look(event: str, args: tuple) -> None:
        if event != "open" or not isinstance(args[0], (str, os.PathLike)):
            return
        for home, name in ((data, "data"), (code, "backend/barrel")):
            if (path := Path(args[0])).is_absolute() and path.is_relative_to(home) and "__pycache__" not in path.parts:
                seen.add(f"{name}/{path.relative_to(home).as_posix()}")

    async def ask(engine: web.Engine) -> None:
        questions = list(FIRST)
        while questions:
            method, path, body = questions.pop(0)
            reply = await engine.ask(method, path, "", body)
            if reply.status != 200:
                raise NoEngine(f"{method} {path} gave {reply.status}: {reply.body[:300].decode(errors='replace')}")
            if path.endswith("/templates"):
                questions += [("POST", "/api/scenario/run", json.dumps(x)) for t in json.loads(reply.body)["templates"] if t["available"] for x in t["scenarios"]]

    sys.addaudithook(look)              # Python calls this before it opens a file
    asyncio.run(ask(web.start({"routes": {"scenarios": ["/scenario/options", "/scenario/templates", "/scenario/saved", "/scenario/run"]}})))
    loaded = {Path(m.__file__).resolve() for n, m in list(sys.modules.items()) if n.split(".")[0] == "barrel" and getattr(m, "__file__", None)}
    seen |= {f"backend/barrel/{p.relative_to(code).as_posix()}c" for p in loaded}
    out.write_text(json.dumps(sorted(n.removesuffix(".parquet") + frames.SUFFIX if n.endswith(".parquet") else n for n in seen)), encoding="utf-8")


def _parcel_of(name: str) -> str:
    """The parcel for a file that does not load at the start. The files of one trained model go together, except its long list of past forecasts."""
    for parcel, pattern in TOGETHER:
        if pattern.search(name):
            return parcel
    parts = name.rsplit(".", 1)[0].split("/")[1:]
    if any(VERSION.fullmatch(p) for p in parts[:-1]):
        parts = [p for p in parts if not VERSION.fullmatch(p)]
        if name.startswith("models/") and parts[-1] != "backtest":
            parts.pop()
    return re.sub(r"[^a-z0-9]+", "-", "-".join(parts).lower()).strip("-")


def _words(files: list[str]) -> str:
    """What a parcel holds, for the line that the reader sees while it loads."""
    known = (("trade_", "imports and exports by country"), ("steo_", "EIA's outlook"), ("degree_days", "the weather"), ("gasoline_", "gasoline rules"), ("backtest", "past forecasts"), ("models/", "forecast models"),
             ("geo/", "the map"), ("vintages/", "earlier copies of the weekly data"), ("events", "events"), ("ledger/", "the forecast ledger"), ("state_demand", "demand by state"), ("rates", "interest rates"), ("raw/", "the dates of the sources"))
    return next((text for part, text in known if any(part in f for f in files)), "reference tables")


def collect(out: Path, trial: bool = False) -> None:
    """Write ``<out>/engine/`` from the data that ``BARREL_DATA_DIR`` names. ``trial`` allows the full data, for a test on this computer."""
    settings = get_settings()
    if not settings.public and not trial:
        raise NoEngine("These are the full data, and some of them may not be passed on. Make the public data first (tools/site/public_data.py), then set BARREL_DATA_DIR to them and BARREL_EDITION to public.")
    pins, started = _pins(), time.perf_counter()
    draft = out / f".engine-{os.getpid()}"
    shutil.rmtree(draft, ignore_errors=True)
    folder = Folder(draft)
    try:
        packages, library, program, *later = _compiled([
            Job(sorted(_from_wheels(_wheels(pins["start"]).values())), texts=NEEDS_TEXTS), Job(sorted(_library()), texts=NEEDS_TEXTS), Job(_program(), texts="."),
            *(Job(sorted(_from_wheels(_wheels(names).values())), texts=NEEDS_TEXTS) for names in pins["later"].values())])
        python = _core(folder, library)
        folder.parcel("packages", [(f"{PACKAGES}/{n}", b) for n, b in packages], "numpy and pandas")
        for name, files in zip(pins["later"], later):
            folder.parcel(name, [(f"{PACKAGES}/{n}", b) for n, b in files], "the solver" if name == "scipy" else "geometry for the map")
        data, first = _data(settings), first_files()
        first |= {f"data/{n}" for n, b in data.items() if len(b) < SMALL}
        folder.parcel("barrel", [(f"{HOME}/{n}", b) for n, b in program if n in first], "BARREL's calculations")
        rest = [(f"{HOME}/{n}", b) for n, b in program if n not in first]
        folder.parcel("barrel-other", rest, "BARREL's other calculations")
        folder.parcel("data", [(f"{HOME}/data/{n}", b) for n, b in data.items() if f"data/{n}" in first], "the market data")
        parcels: dict[str, list[str]] = {}
        for n in data:
            if f"data/{n}" not in first:
                parcels.setdefault(_parcel_of(n), []).append(n)
        for name, files in parcels.items():
            folder.parcel(name, [(f"{HOME}/data/{n}", data[n]) for n in files], _words(files))
        _manifest(folder, settings, python, {**{n: "barrel-other" for n, _ in rest}, **{f"{HOME}/data/{n}": p for p, files in parcels.items() for n in files}})
        done = report(draft)
        shutil.rmtree(out / "engine", ignore_errors=True)
        os.replace(draft, out / "engine")
    finally:
        shutil.rmtree(draft, ignore_errors=True)
    _tidy()
    print(f"{done} ({time.perf_counter() - started:.0f} s)")


def _library() -> Iterator[tuple[str, bytes]]:
    with zipfile.ZipFile(_pyodide() / "python_stdlib.zip") as z:
        for info in z.infolist():
            if not info.is_dir() and not LIBRARY_UNUSED.search(info.filename):
                yield info.filename, z.read(info)


def _core(folder: Folder, library: list[tuple[str, bytes]]) -> dict[str, Any]:
    """Pyodide's own files and Python's library. The names inside the folder must stay, because Pyodide looks for them."""
    source = _pyodide()
    # A host may not pack these by itself. The library is a zip that packs nothing, inside one gzip: smaller, and Python opens it faster.
    files = {"pyodide.mjs": (source / "pyodide.mjs").read_bytes(), "pyodide.asm.mjs": (source / "pyodide.asm.mjs").read_bytes(),
             "pyodide.asm.wasm.gz": gzip.compress((source / "pyodide.asm.wasm").read_bytes(), 9, mtime=0), "python_stdlib.zip.gz": gzip.compress(_zip(library), 9, mtime=0)}
    name = f"pyodide-{_fingerprint(b''.join(files.values()))}"
    for file, data in files.items():
        folder.write(f"{name}/{file}", data)
    # Pyodide loads its two scripts by itself. The worker brings the other two, checks them and counts their bytes.
    checked = {f: {"bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()} for f, b in files.items() if not f.endswith(".mjs")}
    return {"folder": name, "version": _pins()["version"], "info": json.loads((source / "pyodide-lock.json").read_text(encoding="utf-8"))["info"], "files": checked}


def _manifest(folder: Folder, settings: Settings, python: dict[str, Any], waiting: dict[str, str]) -> None:
    listing = {"files": waiting, "packages": {n: n for n in _pins()["later"]}, "routes": web.routes()}
    text = json.dumps({
        "format": FORMAT, "edition": settings.edition, "version": APP_VERSION, "dataset": CuratedStore(settings).current_version(), "home": HOME, "python": python,
        "parcels": folder.parcels, "start": ["packages", "barrel", "data"], "listing": listing}, separators=(",", ":"), ensure_ascii=False)
    folder.write("manifest.json", text.encode())


def report(engine: Path) -> str:
    """What the engine weighs, in a few lines."""
    m = json.loads((engine / "manifest.json").read_text(encoding="utf-8"))
    scripts = sum(len(gzip.compress(p.read_bytes(), 6)) for p in (engine / m["python"]["folder"]).glob("*.mjs"))
    first = {"Python": scripts + sum(f["bytes"] for f in m["python"]["files"].values()), **{p: m["parcels"][p]["bytes"] for p in m["start"]}}
    later = {p: x["bytes"] for p, x in m["parcels"].items() if p not in m["start"]}
    files = [p for p in engine.rglob("*") if p.is_file()]
    total = sum(first.values())
    if total > BUDGET:
        raise NoEngine(f"The engine loads {total / 1e6:.1f} MB before the first result. The limit is {BUDGET / 1e6:.0f} MB.")
    return "\n".join([f"The engine: {len(files)} files, {sum(p.stat().st_size for p in files) / 1e6:.1f} MB, data of {m['dataset']}.",
                      f"   at the start {total / 1e6:.1f} MB: " + ", ".join(f"{n} {b / 1e6:.2f}" for n, b in first.items()),
                      f"   later, when needed: " + ", ".join(f"{n} {b / 1e6:.2f}" for n, b in sorted(later.items(), key=lambda x: -x[1])[:12]) + f" and {max(len(later) - 12, 0)} smaller parcels"])


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, default=ROOT / "output" / "site")
    p.add_argument("--trial", action="store_true", help="allow the full data, for a test on this computer. Never publish the result")
    p.add_argument("--first", type=Path, help=argparse.SUPPRESS)
    args = p.parse_args()
    if args.first:
        _ask_first(args.first)
        return 0
    try:
        collect(args.out, args.trial)
    except NoEngine as e:
        print(e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
