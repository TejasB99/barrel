"""Train every model that BARREL uses, one stage after another.

    python -m barrel.training                       all stages
    python -m barrel.training --only forecasts      one or more stages
    python -m barrel.training --quick               smaller forecast models, for a fast check
    python -m barrel.training --check               no training: record the next estimate and check the models

Each stage runs in its own process, so its memory is free again before the next one starts.
A stage publishes its models only when it finishes. If it fails, the earlier models stay in use.
The last step writes MODEL_VALIDATION.md again, so that the document describes the models in use. A quick run leaves it alone.

A data refresh calls `after_refresh()`, because some results rest on the newest figures and age with them. A step that
fails then is noted in ``data/work/failed_steps.json``, and the next refresh runs it again, even if that one brings nothing new.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from collections.abc import Collection
from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path

from .config import PROJECT_ROOT, get_settings
from .store.curated import CuratedStore, NoCuratedData
from .store.raw import atomic_write_json

NOT_TRAINED = 3     # exit code of a step that found no trained models to work with, which is normal on a new computer


@dataclass(frozen=True)
class Stage:
    name: str
    module: str             # or a script, with its path in the project folder
    what: str
    quick: tuple[str, ...] = ()
    #: Tables of the dataset. The stage runs again after a refresh that renewed one of them. Only for quick stages.
    follows: tuple[str, ...] = ()
    arguments: tuple[str, ...] = ()

    def rests_on(self, tables: Collection[str]) -> bool:
        return any(t in tables for t in self.follows)


STAGES = (
    Stage("forecasts", "barrel.forecasting.train", "monthly and weekly forecasts with ranges", ("--quick",)),
    Stage("nowcast", "barrel.forecasting.nowcast_train", "nowcast of the next weekly report"),
    Stage("fairvalue", "barrel.analytics.train_fairvalue", "fair-value models", follows=("series", "obs", "degree_days")),
    Stage("signals", "barrel.analytics.train_signals", "anomaly, regime and analog models"),
)
NAMES = tuple(s.name for s in STAGES)

#: These use the models without fitting them. They follow a refresh of the tables they read and every full training. The first writes
#: BARREL's estimate of the next report to the ledger while nobody can know the answer; if there are several, the last one counts.
CHECKS = (
    Stage("ledger", "barrel.forecasting.nowcast", "estimate of the next weekly report in the ledger", follows=("series", "obs", "degree_days"), arguments=("--record",)),
    Stage("monitoring", "barrel.forecasting.monitoring", "check of the forecast models", follows=("series", "obs", "degree_days")),
)


#: The last step of a training. It reads the stored test results and trains nothing.
DOCUMENT = Stage("document", "tools/build_validation_doc.py", "document about the tests, MODEL_VALIDATION.md")


def command(stage: Stage, quick: bool = False) -> list[str]:
    """How to run one stage from the ``backend`` folder."""
    program = [str(PROJECT_ROOT / stage.module)] if stage.module.endswith(".py") else ["-m", stage.module]
    return [sys.executable, "-X", "utf8", *program, *stage.arguments, *(stage.quick if quick else ())]


def run(stage: Stage, quick: bool = False) -> int:
    """Run one stage. Its messages go straight to the screen."""
    return subprocess.run(command(stage, quick), check=False).returncode


def after_refresh(tables: Collection[str]) -> bool:
    """Bring the results that rest on these new tables up to date, and those that an earlier refresh left behind. A failure here never undoes the refresh."""
    ok = True
    for stage in STAGES:
        if stage.rests_on(tables) or stage.name in _failed_before():
            print(f"\nUpdating the {stage.what}...", flush=True)
            ok = _note(stage, run(stage) == 0) and ok
    return run_checks(tables) and ok


def run_checks(tables: Collection[str] | None = None) -> bool:
    """Record the next estimate and look at the newest misses. False if a step failed. Without trained models both say so and change nothing.

    ``tables`` are the ones that a refresh renewed. Without them, both steps run.
    """
    ok = True
    for step in CHECKS:
        if tables is None or step.rests_on(tables) or step.name in _failed_before():
            print(f"\nUpdating the {step.what}...", flush=True)
            ok = _note(step, run(step) in (0, NOT_TRAINED)) and ok
    return ok


def unfinished() -> list[str]:
    """One sentence for each step that failed after a refresh and has not succeeded since."""
    failed = _failed_before()
    return [_left_behind(s) for s in (*STAGES, *CHECKS) if s.name in failed]


def _left_behind(stage: Stage) -> str:
    return f"BARREL could not update the {stage.what}, so the earlier result stays in use. The next refresh tries again."


def _failed_file() -> Path:
    return get_settings().data_dir / "work" / "failed_steps.json"


def _failed_before() -> set[str]:
    """The steps that failed after a refresh and have not succeeded since."""
    path = _failed_file()
    return set(json.loads(path.read_text(encoding="utf-8"))) if path.exists() else set()


def _note(stage: Stage, ok: bool) -> bool:
    """Remember a step that failed until it succeeds, and say so. Returns ``ok``."""
    if not ok:
        print(f"  FAILED {_left_behind(stage)}", flush=True)
    before = _failed_before()
    now = before - {stage.name} if ok else before | {stage.name}
    if now != before:
        atomic_write_json(_failed_file(), sorted(now))
    return ok


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Train BARREL's models.")
    p.add_argument("--only", nargs="+", choices=NAMES, metavar="STAGE", help="stages to run: " + ", ".join(NAMES))
    p.add_argument("--quick", action="store_true", help="use smaller forecast models, for a fast check")
    p.add_argument("--check", action="store_true", help="train nothing: record the estimate of the next report and check the models that are there")
    args = p.parse_args(argv)
    if _reference_set():
        print("BARREL shows its small reference set. Models need the full data, so run refresh.ps1 first.")
        return 1

    if args.check:
        return 0 if run_checks() else 1

    chosen = [s for s in STAGES if not args.only or s.name in args.only]
    summary: list[tuple[str, bool, float]] = []
    for i, stage in enumerate(chosen, 1):
        print(f"\n[{i}/{len(chosen)}] {stage.name}: {stage.what}", flush=True)
        if find_spec(stage.module) is None:
            print(f"  {stage.module} is not installed.", flush=True)
            summary.append((stage.name, False, 0.0))
            continue
        start = time.perf_counter()
        code = run(stage, args.quick)
        if code == 0:
            _note(stage, True)
        summary.append((stage.name, code == 0, time.perf_counter() - start))

    # An estimate from the small models of a quick run must never become part of the track record.
    checked = args.quick or not any(ok for name, ok, _ in summary if name in {"forecasts", "nowcast"}) or run_checks()
    # After the checks, because the document quotes their result.
    written = args.quick or not any(ok for _, ok, _ in summary) or _write_document()

    print("\nSummary")
    for name, ok, seconds in summary:
        state = "trained" if ok else "FAILED. The earlier models stay in use."
        print(f"  {name:<10} {seconds:>6.0f} s  {state}")
    if not checked:
        print("  The step after the training failed. See the messages above.")
    if not written:
        print("  MODEL_VALIDATION.md could not be written again, so it still describes the earlier models. See the messages above.")
    return 0 if checked and written and all(ok for _, ok, _ in summary) else 1


def _write_document() -> bool:
    if not (PROJECT_ROOT / DOCUMENT.module).exists():               # a copy of BARREL without the tools for developers
        return True
    print(f"\nUpdating the {DOCUMENT.what}...", flush=True)
    return run(DOCUMENT) == 0


def _reference_set() -> bool:
    try:
        return bool(CuratedStore().report().get("reference_set"))
    except (NoCuratedData, FileNotFoundError):
        return False


if __name__ == "__main__":
    raise SystemExit(main())
