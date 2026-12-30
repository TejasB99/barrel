"""The update of the public site, step by step.

    python tools/site/update.py COMMAND [--help]

    home       which address the site has, and which release it shows
    check      is there anything new at EIA? It downloads as little as possible
    fetch      put the data of the last good release in place. A refresh starts from it
    refresh    download, check and build the new dataset
    forecast   bring the models up to date, and write the estimate of the next report into the ledger
    validate   make the public data, and compare them with the last good ones
    reuse      instead of the three steps before: the same figures for a new program
    visit      go through the finished site in a browser, as a reader does
    pack       put the finished site, its data and the new records together, for the computer that publishes them
    restore    instead of all of that: go back to an earlier release
    record     add the new records to the repository, and make the release
    take       get the finished site of this run, or of the newest release
    status     change the dates on a finished site, and nothing else
    live       look at the published address: does it show this site?
    run        run another program as a step, so that a failure is explained in the same way
    why        say what failed, for the next job
    train      fit all models again and compare them with the ones in use
    propose    open a pull request with the new models
    rehearse   the whole update on this computer, with a folder instead of GitHub

GitHub Actions calls these commands, and they do the same on a laptop. ``docs/OPERATIONS.md`` explains the whole. A step leaves
its notes for the next one in ``output/update``. The commands home, record, take, status, live and why need nothing but Python
itself, so the jobs that hold a key install no packages.

Three rules hold everywhere:

* Publication comes last. A step that fails ends the run, and the site stays as it is.
* Nothing that a run prints may hold a key, or a price that BARREL may not pass on: the logs of a public repository are public.
* The calendar decides when a report is due, not the day of the week.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
import zlib
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from importlib.util import find_spec
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(Path(__file__).resolve().parent), str(ROOT / "backend")]

import notes  # noqa: E402
import releases as R  # noqa: E402
from look import HEADLINES, LOOK, differences, figures, look, public_series, series_map, trained  # noqa: E402
from notes import Failed, day, month, note, noted, on_github, redact, run_address, summary, tell, utc  # noqa: E402

if TYPE_CHECKING:
    import pandas as pd

    from barrel.config import Settings

PUBLIC, SITE = ROOT / "output" / "public-data", ROOT / "output" / "site"
PARCEL = "parcel"
#: Folders of the data that Git keeps and a run changes. The first two hold records that nobody can make again.
RECORDS, MODELS = ("ledger", "vintages"), "models"
#: What a parcel may bring into the repository. The computer that packs it runs programs of many others, so the one that may write looks at each name.
RECORD = re.compile(rf"records/(?:{'|'.join(RECORDS)})/\w[\w.-]*")
AGENT = "barrel-update/1.0"

#: Names of the steps, as the owner reads them in a message and the visitor on the page.
DOWNLOAD, CHECKS, FORECASTS, COMPARE, PUBLISH = "Download from EIA", "Check the new data", "Update the forecasts", "Compare with the last good data", "Publish"


def store_for(place: Path | None) -> R.Store:
    """GitHub, or a folder that stands in for it."""
    if place:
        return R.FolderStore(place)
    repository = os.environ.get("GITHUB_REPOSITORY")
    if not repository:
        raise SystemExit("This command reads the releases of a repository. For a trial on this computer, add --store FOLDER.")
    return R.GitHubStore(repository)


def data_settings() -> Settings:
    """The data folder that a run may change. On a laptop that is never BARREL's own."""
    from barrel.config import PROJECT_ROOT, get_settings

    settings = get_settings()
    if not on_github() and settings.data_dir.resolve() == (PROJECT_ROOT / "data").resolve():
        raise SystemExit("This command changes the data, and this computer keeps its own data in the folder data. Name another folder in BARREL_DATA_DIR, "
                         "or use: python tools/site/update.py rehearse")
    return settings


# ---------------------------------------------------------------------------
# home: where the site lives
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Home:
    name: str                               # cloudflare, github or none
    base: str                               # the folder of the address
    address: str                            # empty if only the publication will tell
    why: str


def find_home(github: R.GitHubStore, cloudflare: bool, known: str = "") -> Home:
    """Cloudflare if both of its secrets are there, otherwise GitHub Pages if it is switched on, otherwise nowhere yet. ``known`` is an address that the owner wrote down."""
    if cloudflare:
        return Home("cloudflare", "/", known, "The secrets for Cloudflare are there, so the site goes to Cloudflare.")
    repository = github.api("")
    owner, name = repository["full_name"].split("/")
    folder = f"/{name}/"
    if not repository.get("has_pages"):
        how = ("GitHub Pages needs a public repository on the free plan, and this one is private." if repository.get("private") else
               "GitHub Pages is not switched on yet: open Settings, then Pages, and choose \"GitHub Actions\" under Source.")
        return Home("none", folder, "", f"The site has no address yet, so nothing is published. {how} The other way is Cloudflare: add its two secrets. docs/OPERATIONS.md shows both.")
    pages = github.api("/pages")
    if pages.get("build_type") != "workflow":
        return Home("none", folder, "", "GitHub Pages publishes from a branch, so nothing is published. Open Settings, then Pages, and choose \"GitHub Actions\" under Source.")
    address = pages.get("html_url") or f"https://{owner.lower()}.github.io{folder}"
    return Home("github", urlsplit(address).path or "/", address, "There are no secrets for Cloudflare, so the site goes to GitHub Pages.")


def do_home(args: argparse.Namespace) -> None:
    store = store_for(args.store)
    here = find_home(store, os.environ.get("HAS_CLOUDFLARE") == "true", os.environ.get("SITE_ADDRESS", "")) if isinstance(store, R.GitHubStore) else Home("none", args.base, "", "This is a trial on one computer.")
    tags = store.tags()
    why = here.why if tags else f"{here.why} There is no release yet: the workflow \"Update data\" makes the first."
    print(why)
    summary(why)
    tell(home=here.name, base=here.base, address=here.address, release=tags[0] if tags else "")


# ---------------------------------------------------------------------------
# check: is there anything new?
# ---------------------------------------------------------------------------
def do_check(args: argparse.Namespace) -> None:
    from barrel.config import get_settings
    from barrel.store.raw import RawStore

    settings, now = get_settings(), args.now or datetime.now(timezone.utc)
    last = R.readable(store_for(args.store), notes.WORK / "newest")
    found = look(last, settings, RawStore(settings), now, force=args.force, base=args.base)
    for line in [*found.news, *found.notes, *found.warnings]:
        print(line)
    if not found.news:
        print("Nothing new.")
    summary("**" + (" ".join(found.news) or "EIA has nothing new.") + "** " + " ".join([*found.notes, *found.warnings]))
    tell(news=bool(found.news), why=" ".join(found.news), checked=utc(now), show=args.daily or found.waiting, warnings=" ".join(found.warnings))


# ---------------------------------------------------------------------------
# fetch: start from the last good data
# ---------------------------------------------------------------------------
def _files(folder: Path) -> dict[str, str]:
    return {p.relative_to(folder).as_posix(): R.fingerprint(p)["sha256"] for p in sorted(folder.rglob("*")) if p.is_file() and p.name != ".lock"} if folder.exists() else {}


def fetch(store: R.Store, settings: Settings) -> R.Release | None:
    """Put the data of the last good release where a refresh looks for the dataset before it. Returns that release.

    A release that turns out to be damaged is passed over, and the one before it takes its place.
    """
    note("before", {part: _files(settings.data_dir / part) for part in (*RECORDS, MODELS)})         # how Git has them, before anything changes
    note("follows", next(iter(store.tags()), None))                                                # the site as it is now, even if its data turn out to be damaged
    try:
        found = R.last_good(store, notes.WORK / "last")
    except R.Damaged as e:
        raise Failed("Get the last good data", str(e)) from e
    note("last", dataclasses.asdict(found[0]) if found else None)
    note("passed-over", found[2] if found else [])
    if found is None:
        return None
    release, archive, problems = found
    for line in problems:
        print(f"  {line}")
    R.unpack(archive, notes.WORK / "last-data")
    for part in ("curated", MODELS):
        shutil.copytree(notes.WORK / "last-data" / part, settings.data_dir / part, dirs_exist_ok=True) if (notes.WORK / "last-data" / part).exists() else None
    return release


def last_release() -> R.Release | None:
    """The release that this run started from."""
    known = noted("last")
    return R.Release.read(json.dumps(known)) if known else None


def do_fetch(args: argparse.Namespace) -> None:
    release = fetch(store_for(args.store), data_settings())
    print(f"Starts from {release.tag}: dataset {release.dataset}, with the week ending {day(release.covers['week'])}." if release else "There is no release yet, so everything is made from the start.")
    tell(release=release.tag if release else "")


# ---------------------------------------------------------------------------
# refresh: the new dataset
# ---------------------------------------------------------------------------
def explain(e: Exception) -> Exception:
    """What went wrong in the refresh, as a step and a reason that the owner can act on."""
    from barrel.store.curated import BuildRejected
    from barrel.store.raw import SourceUnavailable

    if isinstance(e, BuildRejected):
        return Failed(CHECKS, f"The new figures did not pass BARREL's checks. {str(e).removeprefix('New dataset not published. ')}")
    if isinstance(e, SourceUnavailable):
        return Failed(DOWNLOAD, f"EIA did not answer, or did not send a usable file: {e}")
    if isinstance(e, (zipfile.BadZipFile, zlib.error, EOFError, UnicodeDecodeError, json.JSONDecodeError)):
        return Failed(DOWNLOAD, f"EIA's file arrived damaged: {e}")
    if isinstance(e, TimeoutError):
        return R.Superseded("Another refresh is still running in this folder.")
    return Failed(CHECKS, f"The new dataset could not be built: {type(e).__name__}: {e}")


def refresh(settings: Settings, last: R.Release | None, now: datetime, why: str = "") -> dict[str, Any]:
    """Download every source, check the figures and build the dataset. Returns what the later steps need to know. ``why`` counts if no figure is new."""
    from barrel.analytics import sources
    from barrel.connectors import eia_bulk
    from barrel.ingest import build
    from barrel.store.curated import CuratedStore
    from barrel.store.raw import RawStore

    try:
        version = build.run(settings)
    except Exception as e:
        raise explain(e) from e
    report, held = CuratedStore(settings).report(version), RawStore(settings).manifest(eia_bulk.SOURCE)
    if held["PET.zip"].get("stale"):
        raise Failed(DOWNLOAD, "EIA did not answer, so there is no new petroleum file.")
    warnings = [*report["warnings"], *sources.unchecked(settings, report)]
    if last is None and warnings:
        raise Failed(DOWNLOAD, f"The first release needs every source, because there is no earlier copy to fall back on. {' '.join(warnings)}")
    reached = figures(settings.raw_dir / eia_bulk.SOURCE / "PET.zip", public_series(settings))
    news = differences(reached, last) if last else ["These are the first public data."]
    if last and report["latest_week"] > max(last.covers["week"], reached["weekly"]["to"]):
        news.insert(0, f"The weekly report for the week ending {day(report['latest_week'])} is out.")
    marks = {name: {k: held.get(name, {}).get(k) for k in ("etag", "last_modified")} for name in eia_bulk.FILES.values()}
    if last and marks["STEO.zip"] != last.marks.get("STEO.zip"):
        news.append("EIA's monthly outlook has a new edition.")
    return {
        "dataset": version, "refreshed_at": utc(now), "covers": {"week": report["latest_week"], "month": reached["monthly"]["to"]}, "figures": reached, "marks": marks, "news": news or [why or "The figures are the same."], "warnings": warnings,
        "series_map": series_map(settings), "tables": sorted(build._renewed(report, None)), "checks": [{k: c.get(k) for k in ("name", "ok", "critical", "detail", "stage")} for c in report["checks"]],
    }


def do_refresh(args: argparse.Namespace) -> None:
    import logging

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)            # its lines would hold the address with the key
    settings, last = data_settings(), last_release()
    result = refresh(settings, last, args.now or datetime.now(timezone.utc), args.why)
    note("refresh", result)
    good = sum(bool(c["ok"]) for c in result["checks"])
    print(f"Dataset {result['dataset']}: {good} of {len(result['checks'])} checks passed. {' '.join(result['news'])}")
    for line in result["warnings"]:
        print(f"  WARNING {line}")
    tell(warnings=" ".join(result["warnings"]))


# ---------------------------------------------------------------------------
# forecast: models and ledger
# ---------------------------------------------------------------------------
def forecast(settings: Settings, last: R.Release | None, tables: Iterable[str], now: datetime) -> dict[str, Any]:
    """Run every step that follows new figures. A step that fails is a warning: the new figures are good, and its earlier result stays.

    What a step prints goes to a file and not to the log. Some of them name spreads of spot prices, and the log is public.
    """
    from barrel import training
    from barrel.forecasting.ledger import PROSPECTIVE, Ledger

    tables, warnings = set(tables), []
    for stage in [s for s in (*training.STAGES, *training.CHECKS) if s.rests_on(tables)]:
        if words := _quietly(stage.name, stage.what, training.command(stage), good=(0, training.NOT_TRAINED) if stage in training.CHECKS else (0,)):
            warnings.append(f"A step after the refresh failed: {stage.what}. The new figures are published without it. It said: {words}")

    ledger = Ledger(settings.ledger_dir)
    found = ledger.verify(last.ledger if last else None)
    if not found.ok:
        raise Failed(FORECASTS, f"The ledger is not the one that BARREL wrote, so nothing may be added to it. {' '.join(found.problems[:2])}")
    made = [r.line for r in ledger.records() if r.line["kind"] == PROSPECTIVE and datetime.fromisoformat(r.line["release_at"]) > now]
    newest = made[-1] if made else None
    return {"warnings": warnings, "ledger": found.fingerprint,
            "estimate": {"week": newest["week"], "release_at": newest["release_at"], "weather_to": newest["inputs"].get("weather_to")} if newest else None}


def _quietly(name: str, what: str, command: list[str], good: tuple[int, ...] = (0,)) -> str | None:
    """Run a step of the models with its output in a file. Returns None, or the last words of a step that failed."""
    start = time.monotonic()
    done = subprocess.run(command, cwd=ROOT / "backend", capture_output=True, text=True, encoding="utf-8", errors="replace")
    notes.WORK.mkdir(parents=True, exist_ok=True)
    (notes.WORK / f"model-{name}.log").write_text(done.stdout + done.stderr, encoding="utf-8")
    ok = done.returncode in good
    print(f"  {'ok    ' if ok else 'FAILED'} {what}, {time.monotonic() - start:.0f} s", flush=True)
    return None if ok else next((x.strip()[:200] for x in reversed(done.stderr.splitlines()) if x.strip()), f"exit code {done.returncode}")


def do_forecast(args: argparse.Namespace) -> None:
    result = forecast(data_settings(), last_release(), noted("refresh")["tables"], args.now or datetime.now(timezone.utc))
    note("forecast", result)
    made = result["estimate"]
    print(f"The ledger holds an estimate for the week ending {day(made['week'])}, written before the report." if made else "There is no estimate for the next report.")
    tell(warnings=" ".join(result["warnings"]))


# ---------------------------------------------------------------------------
# validate: the public data against the last good ones
# ---------------------------------------------------------------------------
OLD_YEARS, FAR, MANY = 3, 0.10, 0.02        # figures older than three years: at most 2% of them may move by more than 10%


@dataclass
class Findings:
    """Checks on the public data, and what EIA revised."""

    checks: list[dict[str, Any]] = field(default_factory=list)
    revised: str = ""

    def add(self, name: str, ok: bool, detail: str, critical: bool = True) -> None:
        self.checks.append({"name": name, "ok": bool(ok), "critical": critical, "detail": detail, "stage": "public"})

    @property
    def failures(self) -> list[dict[str, Any]]:
        return [c for c in self.checks if c["critical"] and not c["ok"]]


def compare(new: Path, old: Path | None, settings: Settings, last: R.Release | None, estimate: dict[str, str] | None, accept: bool = False) -> Findings:
    """Is the new public dataset whole, and does it still agree with the last good one? Both are folders with tables."""
    import pandas as pd

    found, report = Findings(), json.loads((new / "build_report.json").read_text(encoding="utf-8"))
    tables, broken = {}, []
    for name, stated in report["tables"].items():
        try:
            tables[name] = pd.read_parquet(new / f"{name}.parquet")
            if len(tables[name]) != stated["rows"]:
                broken.append(f"{name} has {len(tables[name]):,} rows instead of {stated['rows']:,}")
        except Exception as e:  # noqa: BLE001 - any reason makes the table useless
            broken.append(f"{name} cannot be read ({type(e).__name__})")
    found.add("every public table can be read", not broken, "; ".join(broken) or f"{len(tables)} tables")
    if broken:
        return found

    series, obs = tables["series"], tables["obs"]
    from barrel.store import edition

    private = [k for k, kind in zip(series["key"], series["kind"]) if (rule := edition.rule_for(edition.series_item(k, kind), settings)) is None or rule.public == edition.NO]
    found.add("no series that may not be passed on", not private, f"{len(series):,} series" if not private else f"{len(private)} series, such as {private[0]}")

    week = pd.Timestamp(report["latest_week"])
    known = set(series["key"])
    here = set(obs.loc[(obs["period"] == week) & obs["value"].notna() & obs["key"].isin(HEADLINES), "key"])
    absent = [k for k in HEADLINES if k in known and k not in here]
    found.add("the newest week is whole", not absent and bool(here), f"week ending {day(report['latest_week'])}, {len(here)} main figures" + (f", without {', '.join(absent[:4])}" if absent else ""))
    kept = list(settings.vintages_dir.glob(f"weekly_{week:%Y%m%d}_*.parquet"))
    found.add("a copy of the newest week is kept", bool(kept), f"{len(kept)} in data/vintages")
    following = (date.fromisoformat(report["latest_week"]) + timedelta(days=7)).isoformat()
    found.add("the next report has an estimate in the ledger", bool(estimate) and estimate["week"] == following, f"for the week ending {day(estimate['week'])}" if estimate else "none", critical=False)
    if old is None or last is None:
        return found

    before = {name: pd.read_parquet(old / f"{name}.parquet") for name in ("series", "obs")}
    gone = [p.stem for p in old.glob("*.parquet") if p.stem not in tables]
    lost = before["series"][~before["series"]["key"].isin(known)]["key"].tolist()
    found.add("nothing that the site shows is gone", not gone and len(lost) <= 0.02 * len(before["series"]), f"{len(lost)} of {len(before['series']):,} series" + (f", and the tables {', '.join(gone)}" if gone else "") + (f". Gone: {', '.join(lost[:4])}" if lost else ""))
    reach = {f: (series[series["freq"] == f]["end"].max(), part["end"].max()) for f, part in before["series"].groupby("freq")}
    back = [f for f, (now, then) in reach.items() if not now >= then]
    found.add("no figures went back in time", not back, ", ".join(f"{f} to {now:%Y-%m-%d}" for f, (now, _) in sorted(reach.items())))
    _revisions(found, before["obs"], obs, week, accept)
    return found


def _revisions(found: Findings, old: pd.DataFrame, new: pd.DataFrame, week: pd.Timestamp, accept: bool) -> None:
    """EIA corrects its history. That is wanted, but old figures seldom move far, so a jump there points to a fault."""
    import pandas as pd

    both = old[["key", "period", "native"]].merge(new[["key", "period", "native"]], on=["key", "period"], suffixes=("_old", "_new"))
    then, now = both["native_old"], both["native_new"]
    changed = ~((then == now) | (then.isna() & now.isna()))
    freq = both["key"].astype(str).str[0].map({"W": "weekly", "M": "monthly", "A": "yearly"})
    counts = freq[changed].value_counts()
    first = both.loc[changed, "period"].min()
    found.revised = f"EIA revised {', '.join(f'{n:,} {f}' for f, n in counts.items())} figures, back to {first:%B %Y}." if len(counts) else "EIA revised no earlier figure."
    ancient = both["period"] < week - pd.DateOffset(years=OLD_YEARS)
    far = ancient & changed & ((now - then).abs() > FAR * then.abs().clip(lower=1.0)) | ancient & then.notna() & now.isna()
    share = float(far.sum() / max(int(ancient.sum()), 1))
    found.add("old figures hold", share <= MANY or accept, f"{share:.2%} of the figures older than {OLD_YEARS} years moved by more than {FAR:.0%} or went away" + (". Accepted by hand" if accept and share > MANY else ""))


def make_public(settings: Settings, out: Path) -> Path:
    """The public data folder. Returns the folder of its tables."""
    import public_data

    try:
        public_data.make(out)
    except public_data.Undecided as e:
        raise Failed(COMPARE, str(e)) from e
    return out / "curated" / (out / "curated" / "CURRENT").read_text(encoding="utf-8").strip()


def do_validate(args: argparse.Namespace) -> None:
    settings, last, made = data_settings(), last_release(), noted("forecast")
    old = notes.WORK / "last-data" / "curated" / last.dataset if last else None
    found = compare(make_public(settings, args.out), old, settings, last, made["estimate"], args.accept)
    note("validate", {"checks": found.checks, "revised": found.revised})
    for c in found.checks:
        print(f"  {'PASS' if c['ok'] else 'FAIL' if c['critical'] else 'WARN'}  {c['name']}: {c['detail']}")
    print(found.revised)
    if found.failures:
        raise Failed(COMPARE, "The new public data did not pass: " + "; ".join(f"{c['name']} ({c['detail']})" for c in found.failures) + "."
                     + (" If EIA really changed its old figures, start the workflow by hand and tick the box that accepts it." if any(c["name"] == "old figures hold" for c in found.failures) else ""))
    note("status", {"refreshed_at": noted("refresh")["refreshed_at"], "checked_at": utc(args.now or datetime.now(timezone.utc)), "failed": None})


def do_reuse(args: argparse.Namespace) -> None:
    """The same figures for a new program. The page keeps the dates and the note about a failure that it shows now, if it can be asked."""
    settings, last = data_settings(), last_release()
    if last is None:
        raise Failed(COMPARE, "There are no public data yet. Start the workflow \"Update data\" first.")
    make_public(settings, args.out)
    seen: dict[str, Any] = {}
    if args.address:
        try:
            seen = json.loads(_get(f"{args.address.rstrip('/')}/snapshot/status.json?at={time.time_ns()}"))
        except (urllib.error.URLError, OSError, ValueError) as e:
            print(f"The site does not say when EIA was asked last ({type(e).__name__}), so the page shows the time of the last refresh until the next check.")
    seen = seen if seen.get("dataset") == last.dataset else {}
    note("status", {"refreshed_at": last.refreshed_at, "checked_at": seen.get("checked_at") or last.refreshed_at, "failed": seen.get("failed")})
    print(f"Uses the figures of {last.tag}, with the week ending {day(last.covers['week'])}.")


# ---------------------------------------------------------------------------
# visit: the finished site as a reader sees it
# ---------------------------------------------------------------------------
#: What new figures can break, and what only a new program can break. The trip "speed" of visit.py needs a calm computer with a graphics chip.
DATA_TRIPS, PROGRAM_TRIPS = ("screens", "map", "engine"), ("markets", "clicks", "phone", "offline", "news")


def program_mark() -> str:
    """A fingerprint of all files in Git that shape the site, except models and records. Empty where Git cannot say."""
    parts = ("backend/barrel", "frontend", "tools/site", "data/geo", "data/reference", "requirements.lock.txt")
    try:
        done = subprocess.run(["git", "ls-files", "--stage", "--", *parts], cwd=ROOT, capture_output=True)
    except OSError:
        return ""
    return hashlib.sha256(done.stdout).hexdigest() if done.returncode == 0 and done.stdout else ""


def trips(last: R.Release | None) -> tuple[str, ...]:
    """A program that has never been published makes every trip. One that has made them all before spares the long ones, which saves up to half an hour."""
    mark = program_mark()
    return DATA_TRIPS if mark and last and last.program == mark else (*DATA_TRIPS, *PROGRAM_TRIPS)


def do_visit(args: argparse.Namespace) -> None:
    chosen = trips(last_release())
    print("This program has passed every trip before, so only those follow that new figures can break." if chosen == DATA_TRIPS else "This program is new, so it makes every trip.", flush=True)
    # Without a graphics chip, one picture of the map takes more than half a minute, and nobody would look at it.
    run_program(args.step_name, [_with_playwright(), str(ROOT / "tools" / "site" / "visit.py"), str(args.site), "--base", args.base, "--host", args.host, "--no-pictures", *(x for t in chosen for x in ("--trip", t))])


def _with_playwright() -> str:
    """This Python, or the one of the computer: Playwright is seldom in the folder .venv, and the browser tests find BARREL's packages by themselves."""
    return sys.executable if find_spec("playwright") else shutil.which("python") or sys.executable


# ---------------------------------------------------------------------------
# pack: everything that the next computer needs
# ---------------------------------------------------------------------------
def pack(settings: Settings, public: Path, site: Path, out: Path, base: str, now: datetime, last: R.Release | None) -> R.Release:
    """Write the parcel: site, data, new records and ``release.json``. Without a refresh in this run, the data and dates are those of the last release."""
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    before, done, made, valid = noted("before"), noted("refresh"), noted("forecast"), noted("validate", {"checks": []})
    if done is None and last is None:
        raise Failed(PUBLISH, "There are no public data yet. Start the workflow \"Update data\" first.")
    # Results that a refresh makes again and Git does not hold: the checks of the models, and forecasts that were worked out with prices.
    changed = [f"{MODELS}/{name}" for name, mark in _files(public / MODELS).items() if before[MODELS].get(name) != mark]
    files = {R.DATA: R.pack(public, out / R.DATA, ["curated", *changed]), R.SITE: R.pack(site, out / R.SITE)}
    for name, data in new_records(settings, before).items():
        (out / "records" / name).parent.mkdir(parents=True, exist_ok=True)
        (out / "records" / name).write_bytes(data)
        files[f"records/{name}"] = R.fingerprint(out / "records" / name)
    places = {"commit": os.environ.get("GITHUB_SHA"), "run": run_address(), "program": program_mark()}
    fresh = {k: done[k] for k in ("dataset", "refreshed_at", "covers", "figures", "marks", "series_map", "news")} | {
        "models": trained(settings), "estimate": made["estimate"], "ledger": made["ledger"], "checks": [*done["checks"], *valid["checks"]],
        "warnings": [*done["warnings"], *made["warnings"], *noted("passed-over", [])]} if done else {}
    same = {f.name: getattr(last, f.name) for f in dataclasses.fields(R.Release)} | {"news": ["The program changed. The figures are the same."], "warnings": []} if not done else {}
    follows = noted("follows")
    release = R.Release(**{**same, **fresh, "tag": _next_tag(now, follows), "follows": follows, "base": base, "files": files, **places})
    (out / R.ABOUT).write_text(release.text(), encoding="utf-8")
    return release


def new_records(settings: Settings, before: dict[str, dict[str, str]]) -> dict[str, bytes]:
    """Files of the ledger and the weekly copies that this run added or made longer. Any other change stops the run: these records only grow."""
    out: dict[str, bytes] = {}
    for part in RECORDS:
        folder, known = settings.data_dir / part, before[part]
        now = _files(folder)
        gone = known.keys() - now.keys()
        if gone:
            raise Failed(PUBLISH, f"data/{part} has lost {', '.join(sorted(gone)[:3])}. Its files may only grow.")
        for name, mark in now.items():
            if known.get(name) == mark:
                continue
            data = (folder / name).read_bytes()
            if name in known and not _grew_from(data, known[name]):
                raise Failed(PUBLISH, f"data/{part}/{name} was changed and not only added to.")
            out[f"{part}/{name}"] = data
    return out


def _grew_from(data: bytes, mark: str) -> bool:
    """Do these bytes begin with the whole file that had this fingerprint? The ledger ends each write with a line break."""
    digest = hashlib.sha256()
    for line in data.splitlines(keepends=True):
        digest.update(line)
        if digest.hexdigest() == mark:
            return True
    return hashlib.sha256(b"").hexdigest() == mark


def restore(store: R.Store, tag: str, base: str, out: Path, now: datetime) -> R.Release:
    """A parcel that brings back an earlier release. It becomes the newest one, so that the next check does not undo it."""
    tags = store.tags()
    if tag not in tags:
        raise Failed(PUBLISH, f"There is no release {tag}. There are: {', '.join(tags[:10]) or 'none'}.")
    shutil.rmtree(out, ignore_errors=True)
    old = R.describe(store, tag, out)
    if old.base != base:
        raise Failed(PUBLISH, f"{tag} was built for an address with the folder {old.base}, and the site is at {base} now. Choose a later release.")
    for name in (R.DATA, R.SITE):
        store.take(tag, name, out)
    release = dataclasses.replace(old, tag=_next_tag(now, tags[0]), follows=tags[0], news=[f"The owner went back to {tag}."], files={n: old.files[n] for n in (R.DATA, R.SITE)}, run=run_address())
    R.check(out, release, release.files)
    (out / R.ABOUT).write_text(release.text(), encoding="utf-8")
    return release


def _next_tag(now: datetime, follows: str | None) -> str:
    """The name of a new release. A clock that is wrong must not hide it behind an older one."""
    tag = R.new_tag(now)
    return tag if follows is None or tag > follows else R.new_tag(datetime.strptime(follows, "site-%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc) + timedelta(seconds=1))


def do_restore(args: argparse.Namespace) -> None:
    release = restore(store_for(args.store), args.tag, args.base, notes.WORK / PARCEL, args.now or datetime.now(timezone.utc))
    print(f"{release.tag} will show the site of {args.tag}: dataset {release.dataset}, with the week ending {day(release.covers['week'])}.")


def do_pack(args: argparse.Namespace) -> None:
    release = pack(data_settings(), args.data, args.site, notes.WORK / PARCEL, args.base, args.now or datetime.now(timezone.utc), last_release())
    for name, f in release.files.items():
        print(f"  {name}: {f['bytes'] / 1e6:.1f} MB")
    tell(release=release.tag, warnings=" ".join(release.warnings))


# ---------------------------------------------------------------------------
# record: into the repository, and onto the shelf
# ---------------------------------------------------------------------------
def notes_for(release: R.Release) -> str:
    """The text of a release, for people."""
    good, failed = sum(bool(c["ok"]) for c in release.checks), [c for c in release.checks if not c["ok"]]
    lines = [f"Data to the week ending {day(release.covers['week'])} and to {month(release.covers['month'])}. Dataset `{release.dataset}`.", "", *(f"* {x}" for x in release.news), "",
             f"{good} of {len(release.checks)} checks passed." + "".join(f"\n* Not passed: {c['name']}. {c['detail']}" for c in failed)]
    if release.estimate:
        lines += ["", f"The ledger holds BARREL's estimate for the week ending {day(release.estimate['week'])}. Its fingerprint is `{release.ledger}`."]
    lines += [f"* Warning: {x}" for x in release.warnings]
    return "\n".join([*lines, "", f"`{R.DATA}` holds the public data, `{R.SITE}` the site, and `{R.ABOUT}` every check and fingerprint. docs/OPERATIONS.md explains how to go back to this release.", ""])


def record(store: R.Store, parcel: Path, now: datetime) -> tuple[R.Release, list[str]]:
    """Add the new records to the main branch, make the release, and drop old ones. Returns the release and the dropped tags.

    Everything is looked at before anything is changed. Raises ``Superseded`` if another run published in the meantime, or if the
    report that the new estimates are for is already out: a commit after the report would prove nothing.
    """
    release = R.Release.read((parcel / R.ABOUT).read_text(encoding="utf-8"))
    R.check(parcel, release, release.files)
    strange = [name for name in release.files if name not in (R.DATA, R.SITE) and not RECORD.fullmatch(name)]
    if strange:
        raise Failed(PUBLISH, f"The parcel holds {strange[0]}, and only the ledger and the weekly copies may go into the repository.")
    tags = store.tags()
    if (tags[0] if tags else None) not in (release.follows, release.tag):
        raise R.Superseded(f"Another run published {tags[0]} in the meantime, so this one stops.")
    records = {f"data/{name.removeprefix('records/')}": (parcel / name).read_bytes() for name in release.files if name.startswith("records/")}
    if release.tag not in tags:
        _commit(store, release, records, now)
        store.put(release.tag, f"Site of {day(utc(now))}: data to the week ending {day(release.covers['week'])}", notes_for(release), [parcel / name for name in (R.ABOUT, R.DATA, R.SITE)])
    return release, R.prune(store, notes.WORK / "old")


def _commit(store: R.Store, release: R.Release, records: dict[str, bytes], now: datetime, tries: int = 4) -> None:
    """Add the records that the main branch does not have yet. If somebody else commits at the same moment, look again and repeat."""
    for _ in range(tries):
        parent = store.head()
        there = {f"{folder}/{name}": mark for folder in sorted({p.rsplit("/", 1)[0] for p in records}) for name, mark in store.held(folder).items()}
        missing = {path: data for path, data in records.items() if there.get(path) != R.git_fingerprint(data)}
        if not missing:
            return
        if any("ledger" in path for path in missing) and release.estimate and datetime.fromisoformat(release.estimate["release_at"]) <= now:
            raise R.Superseded("The next report came out while this run was working, so its estimate would prove nothing. The next check starts again.")
        for path, data in missing.items():
            if path in there and not _grew_from_git(data, there[path]):
                raise Failed(PUBLISH, f"{path} in the repository was changed by somebody else during this run. The next run starts from the new state.")
        try:
            store.commit(f"Data: week ending {day(release.covers['week'])}" + (f", estimate for the week ending {day(release.estimate['week'])}" if release.estimate else ""), missing, parent)
            return
        except R.Moved:
            continue
    raise Failed(PUBLISH, "The main branch kept changing, so the records could not be added. The next run tries again.")


def _grew_from_git(data: bytes, mark: str) -> bool:
    """The same question as ``_grew_from``, for Git's fingerprint of the earlier file. Git puts the length first, so each line end is a candidate."""
    ends = [i + 1 for i, b in enumerate(data) if b == 10]
    return any(R.git_fingerprint(data[:end]) == mark for end in reversed(ends[:-1]))


def do_record(args: argparse.Namespace) -> None:
    release, dropped = record(store_for(args.store), args.parcel, args.now or datetime.now(timezone.utc))
    print(f"Release {release.tag} is there." + (f" Dropped: {', '.join(dropped)}." if dropped else ""))
    summary(f"Release `{release.tag}`. {' '.join(release.news)}")
    tell(go=True, release=release.tag)


# ---------------------------------------------------------------------------
# take, status, live: the site itself
# ---------------------------------------------------------------------------
def take(store: R.Store, out: Path, base: str | None = None) -> R.Release:
    """The finished site of the newest release. If it is damaged, an older one does not take its place: the site must not go back in time unasked."""
    release = R.newest(store, notes.WORK / "take")
    if release is None:
        raise Failed(PUBLISH, "There is no release yet. Start the workflow \"Update data\" first.")
    if base and base != release.base:
        raise Failed(PUBLISH, f"The stored site was built for the folder {release.base}, and the address has {base} now, so nothing is published. The next refresh that succeeds builds the site for the new address.")
    try:
        archive = store.take(release.tag, R.SITE, notes.WORK / "take")
        R.check(notes.WORK / "take", release, [R.SITE])
        R.unpack(archive, out)
    except R.Damaged as e:
        raise Failed(PUBLISH, f"The stored site is damaged, so the published one stays as it is. {e}") from e
    return release


def do_take(args: argparse.Namespace) -> None:
    if args.parcel:
        release = R.Release.read((args.parcel / R.ABOUT).read_text(encoding="utf-8"))
        R.check(args.parcel, release, [R.SITE])
        R.unpack(args.parcel / R.SITE, args.out)
    else:
        release = take(store_for(args.store), args.out, args.base)
    print(f"{args.out} holds the site of {release.tag}.")
    tell(release=release.tag, base=release.base)


def do_status(args: argparse.Namespace) -> None:
    from build_site import write_status

    changes: dict[str, Any] = {"checked_at": args.checked} if args.checked else {}
    changes["failed"] = {"at": args.checked or utc(datetime.now(timezone.utc)), "step": args.failed_step, "reason": redact(args.failed_reason or "The log of the run says more.")} if args.failed_step else None
    now = write_status(args.site, **changes)
    print(f"Checked at {now['checked_at']}, figures from {now['refreshed_at']}. " + (f"The last refresh failed: {now['failed']['step']}." if now["failed"] else "No failure."))


def do_live(args: argparse.Namespace) -> None:
    wanted = json.loads((args.site / "snapshot" / "status.json").read_text(encoding="utf-8"))
    address = args.address or deployed_at(args.deployed)
    if not address:
        raise Failed(args.step_name, "The site is published, but BARREL does not know its address. Add it as the repository variable SITE_ADDRESS. docs/OPERATIONS.md shows how.")
    problem = live(address, wanted, args.minutes * 60)
    if problem:
        raise Failed(args.step_name, problem)
    print(f"{address} shows the site of {wanted['built_at']}, checked at {wanted['checked_at']}.")
    summary(f"The site is at {address}.")


def deployed_at(results: Path | None) -> str:
    """The address in the file of results that Cloudflare's program writes, with one event on each line. Empty if it names none."""
    events = [json.loads(line) for line in results.read_text(encoding="utf-8").splitlines() if line.strip()] if results and results.exists() else []
    return next((t for e in reversed(events) if e.get("type") == "deploy" for t in e.get("targets") or [] if t.startswith("https://")), "")


def live(address: str, wanted: dict[str, Any], seconds: float, pause: float = 10) -> str | None:
    """Wait until an address shows this site. Returns None, or what is wrong. A host needs up to some minutes until every place has a new version."""
    address = address.rstrip("/") + "/"
    end, problem = time.monotonic() + seconds, "It was never asked."
    while True:
        try:
            seen = json.loads(_get(f"{address}snapshot/status.json?at={time.time_ns()}"))
            wrong = [k for k in ("saved", "checked_at", "failed") if seen.get(k) != wanted.get(k)]
            if not wrong:
                page = _get(address).decode("utf-8", "replace")
                scripts = [s for s in re.findall(r'<script[^>]+src="([^"]+)"', page) if s.startswith("/")]
                if '<div id="root">' in page and scripts and len(_get(f"{address.split('/', 3)[0]}//{urlsplit(address).netloc}{scripts[0]}")) > 1000:
                    return None
                problem = f"{address} answers, but its page is not BARREL's, or its program is missing."
            else:
                problem = f"{address} still shows the site before this one ({', '.join(wrong)} differ)."
        except (urllib.error.URLError, OSError, ValueError) as e:
            problem = f"{address} does not answer as it should: {type(e).__name__}: {e}"
        if time.monotonic() > end:
            return problem
        time.sleep(pause)


def _get(url: str) -> bytes:
    """Cloudflare turns away programs that do not say who they are, so this one does."""
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENT, "Cache-Control": "no-cache"}), timeout=30) as r:  # noqa: S310 - the address of our own site
        return r.read()


# ---------------------------------------------------------------------------
# run and why: failures in plain words
# ---------------------------------------------------------------------------
def do_run(args: argparse.Namespace) -> None:
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        raise SystemExit("Name the program after --.")
    if command[0] == "python":
        command[0] = sys.executable
    run_program(args.step, command, args.folder)


def run_program(step: str, command: list[str], folder: Path = ROOT) -> None:
    """Another program as a step. Its output goes to the log as usual, and its last words become the reason if it fails."""
    words: list[str] = []
    program = subprocess.Popen(command, cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", shell=os.name == "nt" and command[0] in {"npm", "npx"},
                               env={**os.environ, "PYTHONUNBUFFERED": "1"})            # otherwise Python's messages arrive after its errors
    for line in program.stdout:
        print(line, end="", flush=True)
        words = [*words[-40:], line.strip()] if line.strip() else words
    if program.wait():
        raise Failed(step, last_words(words) or f"The program ended with exit code {program.returncode}.")


def last_words(lines: list[str]) -> str:
    """The end of an output that says most: the last line, and the line above it if the last one only points there."""
    lines = [re.sub(r"\x1b\[[0-9;]*m", "", x) for x in lines]
    told = [x for x in lines if not re.match(r"(npm (error|ERR!)|at |File \"|\^+$|Node\.js v)", x)]
    text = " ".join(told[-2:]) if told else ""
    return text if len(text) <= 400 else f"… {text[-400:]}"


def do_why(args: argparse.Namespace) -> None:
    failure = noted("failure") or {}
    tell(step=failure.get("step", ""), reason=failure.get("reason", ""))


# ---------------------------------------------------------------------------
# train and propose: new models, once a year
# ---------------------------------------------------------------------------
TRAINED = "models"                          # folder in notes.WORK: "files" with their paths in the repository, "gone.json" and "report.md"


def train(settings: Settings, out: Path) -> None:
    """Fit every model again, compare with the ones in use, and collect what the repository should hold afterwards."""
    from barrel import training
    from barrel.store import edition

    import compare_models

    old = notes.WORK / "models-before"
    shutil.rmtree(old, ignore_errors=True)
    shutil.copytree(settings.models_dir, old)
    before = noted("before")[MODELS]
    for stage in training.STAGES:
        if words := _quietly(stage.name, stage.what, training.command(stage)):
            raise Failed("Train the models", f"This part failed: {stage.what}. The models in use stay. It said: {words}")
    if words := _quietly("document", "the document about the tests", [sys.executable, "-X", "utf8", str(ROOT / "tools" / "build_validation_doc.py")]):
        raise Failed("Train the models", f"MODEL_VALIDATION.md could not be written again. It said: {words}")

    shutil.rmtree(out, ignore_errors=True)
    now, known = _files(settings.models_dir), {name.split("/")[0] for name in before if "/" in name}
    # Only what the repository holds already. Some models are made again at each refresh, and the one of a price spread must stay out.
    kept = {name for name in now if name.split("/")[0] in known and (rule := edition.rule_for(f"{MODELS}/{name}", settings)) and rule.public == edition.YES}
    for name in sorted(n for n in kept if before.get(n) != now[n]):
        _put(out / "files" / "data" / MODELS / name, settings.models_dir / name)
    for path in ("data/reference/release_calendar.json", "MODEL_VALIDATION.md"):
        _put(out / "files" / path, settings.reference_dir / "release_calendar.json" if path.endswith(".json") else ROOT / path)
    (out / "gone.json").write_text(json.dumps(sorted(f"data/{MODELS}/{n}" for n in before if n not in now)), encoding="utf-8")
    (out / "report.md").write_text(compare_models.report(old, settings.models_dir), encoding="utf-8", newline="\n")


def _put(target: Path, source: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def do_train(args: argparse.Namespace) -> None:
    train(data_settings(), notes.WORK / TRAINED)
    text = (notes.WORK / TRAINED / "report.md").read_text(encoding="utf-8")
    print(text)
    summary(text)


def do_propose(args: argparse.Namespace) -> None:
    """Open the pull request with the new models. Nothing changes until a person merges it."""
    folder = notes.WORK / TRAINED
    files = {p.relative_to(folder / "files").as_posix(): p.read_bytes() for p in (folder / "files").rglob("*") if p.is_file()}
    text = (folder / "report.md").read_text(encoding="utf-8")
    today = datetime.now(timezone.utc)
    advice = ("\n\nMerge this if the comparison looks right. The daily update then makes every forecast again with the new models. If not, close it: the models in use stay.\n\n"
              "The tests start only after a click on \"Approve workflows to run\", because a program opened this pull request.")
    try:
        address = store_for(None).propose(f"models-{today:%Y%m%d-%H%M}", f"Models trained again in {today:%B %Y}", text + advice, files, json.loads((folder / "gone.json").read_text(encoding="utf-8")))
    except R.Refused as e:
        if "not permitted to create" in str(e):
            raise Failed("Open the pull request", "GitHub does not allow it. Open Settings, Actions, General, and tick \"Allow GitHub Actions to create and approve pull requests\". Then start this workflow again.") from e
        raise
    print(f"The pull request is open: {address}")
    summary(f"The pull request is open: {address}")


# ---------------------------------------------------------------------------
# rehearse: the whole update on one computer
# ---------------------------------------------------------------------------
def do_rehearse(args: argparse.Namespace) -> None:
    """Every step of the workflow in its order, on a copy of the data. GitHub is a folder, and nothing is published."""
    from barrel.config import PROJECT_ROOT

    home, me = args.folder.resolve(), [sys.executable, "-X", "utf8", str(Path(__file__).resolve())]
    data, store, public, site = home / "data", home / "store", str(home / "public-data"), home / "site"
    if not data.exists():
        print(f"Copies the data to {data}", flush=True)
        for part in ("reference", "geo", MODELS, *RECORDS, *(["raw"] if args.offline else [])):
            shutil.copytree(PROJECT_ROOT / "data" / part, data / part, ignore=shutil.ignore_patterns(".lock", "terrain", "geo_*", "hexworld", "aws_terrain"))
        for part in RECORDS:                                                        # what the repository has
            shutil.copytree(data / part, store / "main" / "data" / part)
    shutil.rmtree(data / "curated", ignore_errors=True)
    env = {**os.environ, "BARREL_DATA_DIR": str(data), "BARREL_RECORDS_DIR": "", "BARREL_OFFLINE": "1" if args.offline else "0", "PYTHONUTF8": "1", "GITHUB_OUTPUT": "", "GITHUB_STEP_SUMMARY": ""}

    def step(*command: str) -> None:
        print(f"\n== {' '.join(command[:2])}", flush=True)
        if subprocess.run([*me, *command], env=env).returncode:
            raise SystemExit(f"The rehearsal ended here. What a workflow would report stands in {notes.WORK / 'failure.json'}.")

    now = ["--now", args.now.isoformat()] if args.now else []
    step("fetch", "--store", str(store))
    step("refresh", *now)
    step("forecast", *now)
    step("validate", "--out", public, *now)
    if args.site:
        host = "cloudflare" if args.base == "/" else "github"
        step("run", "Build the site", "--", "python", "tools/site/build_site.py", "--out", str(site), "--data", public, "--base", args.base, "--status", str(notes.WORK / "status.json"))
        step("run", "Compare the engine with the server", "--", _with_playwright(), "tools/site/engine_test.py", str(site), "--data", public, "--base", args.base, "--host", host)
        step("visit", "--site", str(site), "--base", args.base, "--host", host)
    else:
        (site / "snapshot").mkdir(parents=True, exist_ok=True)
        (site / "index.html").write_text("<p>No site was built in this rehearsal. Add --site for that.</p>", encoding="utf-8")
        (site / "snapshot" / "status.json").write_text((notes.WORK / "status.json").read_text(encoding="utf-8"), encoding="utf-8")
    step("pack", "--data", public, "--site", str(site), "--base", args.base, *now)
    step("record", "--store", str(store), "--parcel", str(notes.WORK / PARCEL), *now)
    step("take", "--store", str(store), "--out", str(home / "published"))
    print(f"\nThe rehearsal is complete. The releases are in {store / 'releases'}, the site is in {home / 'published'}.")


# ---------------------------------------------------------------------------
# The command line
# ---------------------------------------------------------------------------
def _yes(text: str) -> bool:
    """An option such as --force stands alone on the command line. A workflow gives it a value: true or false."""
    return text.strip().lower() in ("true", "yes", "1")


def _moment(text: str) -> datetime:
    at = datetime.fromisoformat(text)
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = p.add_subparsers(dest="name", required=True, metavar="COMMAND")
    choice: dict[str, Any] = {"type": _yes, "nargs": "?", "const": True, "default": False}

    def command(name: str, do: Callable[[argparse.Namespace], None], step: str, *shared: str) -> argparse.ArgumentParser:
        c = commands.add_parser(name)
        c.set_defaults(do=do, step_name=step, now=None)
        if "store" in shared:
            c.add_argument("--store", type=Path, metavar="FOLDER", help="a folder that stands in for GitHub")
        if "base" in shared:
            c.add_argument("--base", default="/barrel/", help="the folder of the address, such as /barrel/")
        if "now" in shared:
            c.add_argument("--now", type=_moment, metavar="TIME", help="pretend that it is this time, for a trial")
        return c

    command("home", do_home, "Find the address of the site", "store", "base")
    c = command("check", do_check, LOOK, "store", "now")
    c.add_argument("--base", help="the folder that the address has now")
    c.add_argument("--force", **choice, help="refresh even if nothing is new")
    c.add_argument("--daily", **choice, help="show the time of this check on the site, even if no report is due")
    command("fetch", do_fetch, "Get the last good data", "store")
    c = command("refresh", do_refresh, CHECKS, "now")
    c.add_argument("--why", default="", help="the reason that the look at EIA gave")
    command("forecast", do_forecast, FORECASTS, "now")
    c = command("validate", do_validate, COMPARE, "now")
    c.add_argument("--out", type=Path, default=PUBLIC, help="where the public data go")
    c.add_argument("--accept", **choice, help="accept a large change of old figures")
    c = command("reuse", do_reuse, COMPARE)
    c.add_argument("--out", type=Path, default=PUBLIC, help="where the public data go")
    c.add_argument("--address", default="", help="the address of the site")
    c = command("restore", do_restore, PUBLISH, "store", "base", "now")
    c.add_argument("--tag", required=True, help="the release to go back to")
    c = command("pack", do_pack, "Put the release together", "base", "now")
    c.add_argument("--data", type=Path, default=PUBLIC)
    c.add_argument("--site", type=Path, default=SITE)
    c = command("record", do_record, PUBLISH, "store", "now")
    c.add_argument("--parcel", type=Path, default=notes.WORK / PARCEL)
    c = command("take", do_take, PUBLISH, "store")
    c.add_argument("--out", type=Path, default=SITE)
    c.add_argument("--parcel", type=Path, help="take the site from the parcel of this run")
    c.add_argument("--base", help="the folder that the address has now. A site that was built for another one is refused")
    c = command("status", do_status, PUBLISH)
    c.add_argument("--site", type=Path, default=SITE)
    c.add_argument("--checked", metavar="TIME", type=lambda t: utc(datetime.now(timezone.utc) if t == "now" else _moment(t)) if t else None, help='when somebody last asked EIA and got an answer, or "now"')
    c.add_argument("--failed-step", default="")
    c.add_argument("--failed-reason", default="")
    c = command("visit", do_visit, "Visit the site as a reader", "base")
    c.add_argument("--site", type=Path, default=SITE)
    c.add_argument("--host", choices=("cloudflare", "github"), default="github")
    c = command("live", do_live, "Look at the published site")
    c.add_argument("--address", default="")
    c.add_argument("--deployed", type=Path, metavar="FILE", help="the results of Cloudflare's program. They name the address, if --address does not")
    c.add_argument("--site", type=Path, default=SITE)
    c.add_argument("--minutes", type=float, default=10)
    c = command("run", do_run, "Run a program")
    c.add_argument("step", help="the name of the step, as the owner reads it")
    c.add_argument("--folder", type=Path, default=ROOT)
    c.add_argument("command", nargs=argparse.REMAINDER)
    command("why", do_why, "Explain the failure")
    command("train", do_train, "Train the models")
    command("propose", do_propose, "Open the pull request")
    c = command("rehearse", do_rehearse, "Rehearse", "base", "now")
    c.add_argument("--folder", type=Path, default=ROOT / "output" / "rehearsal")
    c.add_argument("--offline", action="store_true", help="use the files that this computer has downloaded already")
    c.add_argument("--site", action="store_true", help="also build the site and test it in a browser")
    return p


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.name != "why":
        (notes.WORK / "failure.json").unlink(missing_ok=True)
    try:
        args.do(args)
        return 0
    except R.Superseded as e:
        print(e)
        summary(str(e))
        tell(go=False)
        return 0
    except Failed as e:
        step, reason = e.step, e.reason
    except (R.Damaged, R.Refused, urllib.error.URLError, OSError) as e:
        step, reason = args.step_name, f"{e}" if isinstance(e, (R.Damaged, R.Refused)) else f"{type(e).__name__}: {e}"
    reason = redact(" ".join(reason.split()))[:900]
    note("failure", {"at": utc(datetime.now(timezone.utc)), "step": step, "reason": reason})
    print(f"\nFAILED: {step}. {reason}", file=sys.stderr)
    summary(f"**{step} failed.** {reason}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
