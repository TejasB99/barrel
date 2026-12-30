"""Refresh pipeline.

    python -m barrel.ingest.build            download what changed, rebuild, validate, publish
    python -m barrel.ingest.build --offline  rebuild from the files already on disk, without a download
    python -m barrel.ingest.build --force    rebuild even if nothing changed
    python -m barrel.ingest.build --fallback publish the small reference set, when nothing can be downloaded

Each source is a stage. EIA petroleum data is required. If an optional stage fails,
its tables are carried forward from the last valid dataset and marked stale, so one
broken source never blocks the rest.

Exit codes: 0, all done. 1, no new dataset: the earlier one stays in use. 2, the dataset is
live, but something failed: a source, a model that follows the data, or a step of the ledger.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import importlib
import logging
import os
import shutil
import sys
import time
import traceback
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterator

import pandas as pd

from ..analytics import sources
from ..config import Settings, get_settings
from ..connectors import eia_api, eia_bulk
from ..core.calendar import release_for
from ..store.curated import BuildRejected, CuratedStore, DatasetBuild, NoCuratedData, in_words
from ..store.journal import Journal
from ..store.raw import RawFile, RawStore, replace_when_free, utc_now
from ..training import after_refresh
from . import checks, unusual
from .normalize import TRADE, MapRow, build_tables, load_map

log = logging.getLogger("barrel.ingest")
DONE, NO_NEW_DATASET, PARTLY = 0, 1, 2      # exit codes


@dataclass
class IngestContext:
    settings: Settings
    raw: RawStore
    build: DatasetBuild
    store: CuratedStore
    files: list[RawFile] = field(default_factory=list)
    stage: str = ""
    when_live: list[Callable[[], None]] = field(default_factory=list)       # steps that must wait until the dataset is published

    def used(self, *files: RawFile) -> None:
        """Record source files so the build report can show provenance and freshness."""
        for f in files:
            self.files.append(f)
            self.build.report["sources"][f"{f.source}/{f.name}"] = {
                "url": f.url, "sha256": f.sha256, "bytes": f.bytes, "retrieved_at": f.retrieved_at,
                "checked_at": f.checked_at, "last_modified": f.last_modified, "stale": f.stale, "error": f.error,
                "stage": self.stage,
            }

    def note(self, message: str) -> None:
        """Normal news about a source, such as "not published yet". A warning is for something that failed."""
        self.build.report["notes"].append(message)

    def previous(self, table: str) -> pd.DataFrame | None:
        """The same table from the last valid dataset, if there is one."""
        try:
            return self.store.read(table) if self.store.has(table) else None
        except NoCuratedData:
            return None


@dataclass(frozen=True)
class Stage:
    """A source. ``target`` is ``module:function`` and receives an IngestContext.

    ``max_age_hours`` is for sources that change daily: they are refreshed when older, even if EIA has nothing new.
    """

    id: str
    target: str
    tables: tuple[str, ...]
    required: bool = False
    max_age_hours: float | None = None

    def run(self, ctx: IngestContext) -> None:
        module, _, name = self.target.partition(":")
        getattr(importlib.import_module(module), name)(ctx)


def ingest_eia_petroleum(ctx: IngestContext) -> None:
    """Every mapped petroleum series from EIA's bulk file."""
    pet = eia_bulk.download(ctx.raw, "PET")
    ctx.used(pet)
    rows = load_map(ctx.settings.reference_dir / "eia_series_map.csv")
    obs, meta = eia_bulk.read_series(pet.path, {r.series_id for r in rows})
    obs = eia_api.add_newest_weeks(ctx, obs, rows)
    core: list[MapRow] = [r for r in rows if r.component not in TRADE]
    trade: list[MapRow] = [r for r in rows if r.component in TRADE]
    series, table, drift = build_tables(core, obs, meta)
    checks.run(ctx.build, series, table, drift, ctx.store, ctx.settings.reference_dir)
    _look_again(ctx, series, table)
    ctx.build.write("series", series)
    ctx.build.write("obs", table)
    trade_series, trade_table, trade_drift = build_tables(trade, obs, meta)
    checks.published(ctx.build, "imports and exports by country still published", trade_series, trade_drift)
    if (last := ctx.previous("trade_series")) is not None:
        checks.reach(ctx.build, "trade series end as late as before", trade_series, last, limit=checks.LOSS_LIMIT)
    ctx.build.write("trade_series", trade_series)
    ctx.build.write("trade_obs", trade_table)
    ctx.build.report["trade_schema_drift"] = len(trade_drift)
    map_file = ctx.settings.reference_dir / "eia_series_map.csv"
    ctx.build.report["series_map_sha256"] = hashlib.sha256(map_file.read_bytes()).hexdigest()
    ctx.build.report["latest_week"] = f"{_latest_week(series):%Y-%m-%d}"
    ctx.when_live.append(_vintage(ctx, series, table, pet))


def _look_again(ctx: IngestContext, series: pd.DataFrame, obs: pd.DataFrame) -> None:
    """List the new figures that moved far more than usual. A real shock does that too, so nothing here stops a refresh, not even a fault in the search."""
    try:
        ctx.build.report["unusual_figures"] = unusual.find(series, obs, checks.NEEDED)
    except Exception as exc:
        log.exception("the search for unusual figures failed")
        ctx.note(f"BARREL could not look for unusual new figures: {type(exc).__name__}.")


def _latest_week(series: pd.DataFrame) -> pd.Timestamp:
    """Latest week ending of the weekly report. Retail prices are dated Monday, so they do not count."""
    return series[(series.freq == "W") & ~series.component.str.startswith("price")].end.max()


def _vintage(ctx: IngestContext, series: pd.DataFrame, obs: pd.DataFrame, source: RawFile) -> Callable[[], None]:
    """Copy what the recent weekly data looks like at this moment. Returns the step that saves the copy.

    EIA does not offer past vintages for download, so BARREL builds its own from the
    first refresh onward. One small file is stored for each source file and latest week.
    The forecast ledger takes the earliest copy as EIA's first figure, for good. So the copy
    is saved only after the checks have passed and the dataset is live.
    """
    out = ctx.settings.vintages_dir / f"weekly_{_latest_week(series):%Y%m%d}_{source.sha256[:12]}.parquet"
    weekly = series[(series.freq == "W") & ~series.component.str.startswith("price")].key
    recent = obs[obs.key.isin(weekly) & (obs.period >= obs.period.max() - pd.Timedelta(weeks=70))].copy()
    recent["seen_at"] = max(source.retrieved_at, ctx.build.report.get("api_weeks", {}).get("retrieved_at", ""))
    return lambda: _save_new(recent[["key", "period", "native", "seen_at"]], out)


def _save_new(table: pd.DataFrame, path: Path) -> None:
    """Write a table once. An existing file is never replaced, and a reader never meets a half-written one."""
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    unfinished = path.with_suffix(".part")
    table.to_parquet(unfinished, index=False, compression="zstd")
    replace_when_free(unfinished, path)


def ingest_steo(ctx: IngestContext) -> None:
    """EIA's Short-Term Energy Outlook: official history and forecast, used as a benchmark."""
    f = eia_bulk.download(ctx.raw, "STEO")
    ctx.used(f)
    obs, meta = eia_bulk.read_series(f.path, {m.series_id for m in eia_bulk.iter_meta(f.path) if m.freq == "M"})
    checks.outlook(ctx.build, obs, ctx.previous("steo_obs"))
    ctx.build.write("steo_series", pd.DataFrame([dataclasses.asdict(m) for m in meta.values()]))
    ctx.build.write("steo_obs", obs.assign(source_series_id=obs.source_series_id.astype("category")))


STAGES: list[Stage] = [
    Stage("eia_petroleum", "barrel.ingest.build:ingest_eia_petroleum",
          ("series", "obs", "trade_series", "trade_obs", "balance_residuals"), required=True),
    Stage("eia_steo", "barrel.ingest.build:ingest_steo", ("steo_series", "steo_obs")),
    Stage("refineries", "barrel.connectors.refineries:ingest", ("refineries", "refinery_units")),
    Stage("weather", "barrel.connectors.weather:ingest", ("degree_days",), max_age_hours=20),
    Stage("state_demand", "barrel.connectors.eia_seds:ingest", ("state_demand",)),
    Stage("rates", "barrel.connectors.treasury:ingest", ("rates",), max_age_hours=20),
]


#: What messages and screens call each source.
NAMES = {
    "eia_petroleum": "EIA petroleum data", "eia_steo": "EIA Short-Term Energy Outlook", "refineries": "Refinery capacity", "weather": "Degree days",
    "state_demand": "Demand by state", "rates": "Treasury bill rates",
}
FIRST_STAGE = "eia_petroleum"   # datasets built before stages were labelled hold only its checks
PETROLEUM_KEYS = ("api_weeks", "latest_week", "reconciliation", "schema_drift", "trade_schema_drift", "flagged_observations", "series_map_sha256", "unusual_figures")


def _keep_previous(ctx: IngestContext, stage: Stage) -> list[str]:
    """Publish a stage exactly as it is in the live dataset, and return the tables kept.

    Tables, checks and source records move together. A stage that fails half-way
    therefore never leaves new tables beside old ones.
    """
    report = ctx.build.report
    for table in stage.tables:
        (ctx.build.folder / f"{table}.parquet").unlink(missing_ok=True)
        report["tables"].pop(table, None)
    report["checks"] = [c for c in report["checks"] if c.get("stage") != stage.id]
    report["sources"] = {k: v for k, v in report["sources"].items() if v.get("stage") != stage.id}
    try:
        old = ctx.store.report()
    except (NoCuratedData, FileNotFoundError):
        return []
    kept = [t for t in stage.tables if ctx.store.has(t)]
    for table in kept:
        shutil.copy2(ctx.store.folder() / f"{table}.parquet", ctx.build.folder / f"{table}.parquet")
        report["tables"][table] = old["tables"].get(table, {})
    report["checks"] += [c for c in old.get("checks", []) if c.get("stage", FIRST_STAGE) == stage.id]
    for name, info in old.get("sources", {}).items():
        if info.get("stage", stage.id) == stage.id:
            report["sources"].setdefault(name, info)
    if stage.id == FIRST_STAGE:
        report.update({k: old[k] for k in PETROLEUM_KEYS if k in old})
    return kept


def run(settings: Settings | None = None, *, only: list[str] | None = None, stages: list[Stage] | None = None) -> str:
    """Refresh and publish. Returns the live dataset version.

    ``only`` limits the refresh to some stages. The other tables are copied unchanged
    from the live dataset. Builds take turns, so parallel callers cannot overwrite
    each other's work.
    """
    settings = settings or get_settings()
    stages = stages or STAGES
    unknown = set(only or []) - {s.id for s in stages}
    if unknown:
        raise ValueError(f"Unknown stage: {', '.join(sorted(unknown))}. Choose from {', '.join(s.id for s in stages)}.")
    raw, store = RawStore(settings), CuratedStore(settings)
    started = time.monotonic()
    with build_lock(settings):
        store.clear_leftovers()
        with store.build() as build:
            ctx = IngestContext(settings, raw, build, store)
            _run_stages(ctx, stages, only)
        for step in ctx.when_live:      # reached only if the dataset was published
            try:
                step()
            except OSError as exc:
                message = f"The dataset is live, but its copy of the weekly data was not saved: {settings.redact(str(exc))}. Refresh again with --force."
                log.warning(message)
                store.add_warning(message)
    log.info("done in %.1fs", time.monotonic() - started)
    return store.current_version()


def _run_stages(ctx: IngestContext, stages: list[Stage], only: list[str] | None) -> None:
    """Run each source in turn. A failed optional source keeps its previous tables; a failed required one stops the build."""
    report, journal = ctx.build.report, Journal(ctx.settings.logs_dir / "refresh.jsonl")
    report["stages"] = {}
    for stage in stages:
        if only and stage.id not in only:
            report["stages"][stage.id] = _unchanged(ctx, stage)
            continue
        t = time.monotonic()
        try:
            _run_stage(ctx, stage)
            status = {"ok": True, "refreshed_at": utc_now()}
        except Exception as exc:
            message = ctx.settings.redact(f"{type(exc).__name__}: {exc}")
            if stage.required:
                journal.write(f"refresh {stage.id}", time.monotonic() - t, "failed", error=message[:300])
                raise
            log.debug("%s", traceback.format_exc())
            status = {"ok": False, "error": message, "kept_previous": _keep_previous(ctx, stage)}
            report["warnings"].append(_failure(stage, status))
        status["seconds"] = round(time.monotonic() - t, 1)
        report["stages"][stage.id] = status
        journal.write(f"refresh {stage.id}", time.monotonic() - t, "ok" if status["ok"] else "failed", **({} if status["ok"] else {"error": status["error"][:300]}))
        log.info("stage %-14s %s in %.1fs", stage.id, "ok" if status["ok"] else f"FAILED ({status['error']})", status["seconds"])


def _failure(stage: Stage, status: dict) -> str:
    kept, why = status.get("kept_previous"), status["error"].removeprefix("BuildRejected: ")
    return f"{NAMES.get(stage.id, stage.id)}: {why}. " + (f"Kept the previous {', '.join(kept)}." if kept else "No earlier copy exists.")


def _run_stage(ctx: IngestContext, stage: Stage) -> None:
    """Run one source and label its checks. An optional source with a failed critical check counts as failed."""
    ctx.stage, before = stage.id, len(ctx.build.report["checks"])
    try:
        stage.run(ctx)
    finally:
        mine = ctx.build.report["checks"][before:]
        for check in mine:
            check["stage"] = stage.id
        ctx.stage = ""
    failed = [c for c in mine if c["critical"] and not c["ok"]]
    if failed and not stage.required:
        raise BuildRejected(f"failed checks: {in_words(failed)}")


def _unchanged(ctx: IngestContext, stage: Stage) -> dict:
    """Copy a stage that this partial refresh does not touch. Returns its earlier status. A failure of that time still counts."""
    if not _keep_previous(ctx, stage) and stage.required:
        raise NoCuratedData(f"{stage.id} has never been built. Run a full refresh first.")
    status = {"ok": False, "error": "never run"}
    with suppress(NoCuratedData, FileNotFoundError):
        status = ctx.store.report().get("stages", {}).get(stage.id, status)
    if not status["ok"]:
        ctx.build.report["warnings"].append(_failure(stage, status))
    return status


@contextmanager
def build_lock(settings: Settings, wait: float = 600) -> Iterator[None]:
    """Let one build run at a time. The lock file is released even if a build crashes."""
    settings.curated_dir.mkdir(parents=True, exist_ok=True)
    handle = open(settings.curated_dir / ".build.lock", "a+")
    deadline = time.monotonic() + wait
    while True:
        try:
            handle.seek(0)
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except OSError:
            if time.monotonic() > deadline:
                handle.close()
                raise TimeoutError("Another refresh is still running.") from None
            time.sleep(0.5)
    try:
        yield
    finally:
        handle.close()


def is_current(settings: Settings) -> bool:
    """True when no source file has changed since the live dataset was built, as far as the sources can be reached.

    A file that cannot be checked counts as unchanged. ``sources.unchecked`` names it afterwards.
    """
    raw, store = RawStore(settings), CuratedStore(settings)
    try:
        report = store.report()
    except (NoCuratedData, FileNotFoundError):
        return False
    if not all(s.get("ok") for s in report.get("stages", {}).values()):
        return False
    fingerprint = hashlib.sha256((settings.reference_dir / "eia_series_map.csv").read_bytes()).hexdigest()
    if report.get("series_map_sha256") != fingerprint:
        return False
    if settings.eia_api_key and not settings.offline:
        # The API has a new week a day before the bulk file does.
        due = release_for("W", (pd.Timestamp(report.get("latest_week", "2000-01-01")) + pd.Timedelta(days=7)).date()).at
        if due <= datetime.now(timezone.utc):
            return False
    for which in ("PET", "STEO"):
        f = eia_bulk.download(raw, which)
        if report["sources"].get(f"{f.source}/{f.name}", {}).get("sha256") != f.sha256:
            return False
    return True


def due_stages(settings: Settings, stages: list[Stage] | None = None) -> list[str]:
    """Sources to run although EIA has nothing new: daily ones whose table is older than they allow, such as weather, and those that the last refresh could not check.

    ``is_current`` has just asked for EIA's petroleum file and outlook, so a mark on these two is no reason.
    """
    if settings.offline:
        return []
    report = CuratedStore(settings).report()
    asked = {f"{eia_bulk.SOURCE}/{name}" for name in eia_bulk.FILES.values()}
    done, missed = report.get("stages", {}), {f.get("stage") for name, f in sources.missed(settings, report).items() if name not in asked}
    now, due = datetime.now(timezone.utc), []
    for stage in stages or STAGES:
        at = done.get(stage.id, {}).get("refreshed_at")
        old = stage.max_age_hours is not None and (at is None or (now - datetime.fromisoformat(at)).total_seconds() > stage.max_age_hours * 3600)
        if old or stage.id in missed:
            due.append(stage.id)
    return due


def _renewed(report: dict, only: list[str] | None) -> set[str]:
    """The tables that a refresh brought. A source that failed kept its earlier ones."""
    return {t for s in STAGES if (not only or s.id in only) and report["stages"].get(s.id, {}).get("ok") for t in s.tables}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Refresh BARREL's data.", epilog="Exit codes: 0, all done. 1, no new dataset: the earlier one stays in use. "
                                "2, the dataset is live, but something failed: a source, a model that follows the data, or a step of the ledger.")
    p.add_argument("--offline", action="store_true", help="rebuild from the files already on disk, without a download")
    p.add_argument("--force", action="store_true", help="rebuild even if no source changed")
    p.add_argument("--only", nargs="+", metavar="STAGE", help="refresh only these stages; other tables are copied unchanged")
    p.add_argument("--no-models", action="store_true", help="do not update the models that rest on the new data")
    p.add_argument("--fallback", action="store_true", help="publish the small set of reference figures, without a download. It never replaces downloaded data")
    try:
        args = p.parse_args(argv)
    except SystemExit as exc:       # argparse ends with 2 for a wrong argument, but here 2 says that a dataset is live
        return NO_NEW_DATASET if exc.code else DONE
    logging.basicConfig(level=logging.INFO, format="%(levelname)-7s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings = get_settings()
    if args.offline:
        settings = dataclasses.replace(settings, offline=True)
    store, only, unchanged = CuratedStore(settings), args.only, False
    if args.fallback:
        return _fallback(settings)
    try:
        if not (args.force or args.offline or only) and is_current(settings):
            only = due_stages(settings)
            unchanged = not only
        report = store.report() if unchanged else store.report(run(settings, only=only))
    except Exception as exc:
        kept = "The previous dataset is still in use." if store.pointer.exists() else "There is no dataset yet."
        print(f"\nRefresh {'rejected' if isinstance(exc, BuildRejected) else 'failed'}. {kept}\n{settings.redact(str(exc))}", file=sys.stderr)
        return NO_NEW_DATASET
    if unchanged:
        print(f"\nNo newer data found. The live dataset stays {report['version']}.")
    else:
        failed = [c for c in report["checks"] if not c["ok"]]
        print(f"\nLive dataset: {report['version']}  ({len(report['checks']) - len(failed)} of {len(report['checks'])} checks passed)")
        for c in report["checks"]:
            print(f"  {'PASS' if c['ok'] else 'WARN'}  {c['name']}: {c['detail']}")
        for figure in report.get("unusual_figures", []):
            print("  LOOK ", unusual.in_words(figure))
    problems = [*report["warnings"], *([] if settings.offline else sources.unchecked(settings, report))]
    for note in [*report.get("notes", []), *(["Offline, so BARREL did not look for newer data."] if settings.offline else [])]:
        print("  note:", note)
    for problem in problems:
        print("  FAILED", problem)
    models_follow = args.no_models or after_refresh(set() if unchanged else _renewed(report, only))      # without a new table it repeats what failed last time
    if problems or not models_follow:
        print("\nThe dataset is live, but something failed. See the messages above.", file=sys.stderr)
        return PARTLY
    return DONE


def _fallback(settings: Settings) -> int:
    from .fallback import build_reference_set

    try:
        report = CuratedStore(settings).report(build_reference_set(settings))
    except Exception as exc:
        print(f"\nThe reference set was not built.\n{exc}", file=sys.stderr)
        return NO_NEW_DATASET
    print(f"\nLive dataset: {report['version']}. It is the small reference set, {report['reference_set']}. It is not current, and the models are off.")
    return DONE


if __name__ == "__main__":
    raise SystemExit(main())
