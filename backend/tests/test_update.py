"""The daily update of the public site: whatever goes wrong, readers keep the last good figures, and the owner hears why.

``World`` plays the workflow ``update-data.yml`` with BARREL's own pipeline and a small EIA (``fake_eia.py``). Each job starts on
an empty computer that knows only the repository and the releases, as at GitHub.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import shutil
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "site"))

import look  # noqa: E402
import notes  # noqa: E402
import public_data  # noqa: E402
import releases as R  # noqa: E402
import update as U  # noqa: E402
from fake_eia import FakeEia, write_map  # noqa: E402

import barrel.config  # noqa: E402
import barrel.store.raw as raw_module  # noqa: E402
from barrel import training  # noqa: E402
from barrel.config import Settings  # noqa: E402
from barrel.connectors import eia_api  # noqa: E402
from barrel.forecasting.ledger import Ledger  # noqa: E402
from barrel.ingest import build  # noqa: E402
from barrel.ingest.build import Stage  # noqa: E402
from barrel.store.raw import RawStore, SourceUnavailable  # noqa: E402

KEY = "not-a-real-key-123"
REAL = barrel.config.get_settings()
STATE: dict = {}

#: Moments of the winter of 2026. The calendar of these tests is the real one.
TUESDAY, WEDNESDAY, THURSDAY = "2026-12-29T17:41-05:00", "2026-12-30T10:47-05:00", "2026-12-31T10:47-05:00"


def rates_stage(ctx):
    """A small source that can fail without stopping the rest."""
    if STATE["rates"] == "down":
        raise SourceUnavailable("the Treasury does not answer")
    ctx.build.write("rates", pd.DataFrame({"date": [pd.Timestamp("2026-12-28")], "rate": [STATE["rates"]]}))


class World:
    def __init__(self, folder: Path, monkeypatch, start: Path | None = None):
        """An empty repository without a release, or a copy of the world in the folder ``start``."""
        self.folder, self.patch = folder, monkeypatch
        self.store = R.FolderStore(folder / "github")
        self.live = folder / "live"                                 # what readers see
        self.key: str | None = None
        self.reasons: list[str] = []
        self.models: dict[str, int] = {}                            # exit codes of steps that fail
        self.program = "one"
        self.now = datetime.now(timezone.utc)
        repository = self.store.main / "data"
        if start:
            for part in ("github", "live"):
                shutil.copytree(start / part, folder / part)
        else:
            (repository / "reference").mkdir(parents=True)
            shutil.copy2(REAL.reference_dir / "redistribution.json", repository / "reference")
            write_map(REAL.reference_dir / "eia_series_map.csv", repository / "reference" / "eia_series_map.csv")
            (repository / "models" / "nowcast" / "stocks" / "stocks-1").mkdir(parents=True)
            (repository / "models" / "nowcast" / "stocks" / "CURRENT").write_text("stocks-1", encoding="utf-8")
            (repository / "models" / "nowcast" / "stocks" / "stocks-1" / "card.json").write_text("{}", encoding="utf-8")
        self.eia = FakeEia(repository / "reference" / "eia_series_map.csv")
        STATE["rates"] = 4.1
        stages = [Stage("eia_petroleum", "barrel.ingest.build:ingest_eia_petroleum", ("series", "obs", "trade_series", "trade_obs", "balance_residuals"), required=True),
                  Stage("eia_steo", "barrel.ingest.build:ingest_steo", ("steo_series", "steo_obs")), Stage("rates", f"{__name__}:rates_stage", ("rates",))]
        monkeypatch.setattr(build, "STAGES", stages)
        for module in (build, raw_module):
            monkeypatch.setattr(module, "RawStore", lambda settings: RawStore(settings, self.eia.client()))
        monkeypatch.setattr(look, "TRIES", (0,))
        monkeypatch.setattr(U, "data_settings", lambda: self.settings)
        monkeypatch.setattr(barrel.config, "get_settings", lambda: self.settings)
        monkeypatch.setattr(public_data, "get_settings", lambda: self.settings)
        monkeypatch.setattr(public_data, "forecasts", lambda out: None)             # it needs trained models. test_worked_out.py looks at it
        monkeypatch.setattr(U, "program_mark", lambda: self.program)
        monkeypatch.setattr(U.subprocess, "run", self._model)
        monkeypatch.setattr(eia_api, "datetime", type("Clock", (datetime,), {"now": classmethod(lambda _, zone=None: self.now.astimezone(zone))}))
        for name in ("GITHUB_REPOSITORY", "GITHUB_RUN_ID", "GITHUB_SHA", "GITHUB_STEP_SUMMARY"):
            monkeypatch.delenv(name, raising=False)
        self.computer()

    # -- one job ---------------------------------------------------------------
    def computer(self) -> None:
        """A new computer: the repository, and nothing else."""
        self.home = self.folder / f"computer-{len(list(self.folder.glob('computer-*')))}"
        shutil.copytree(self.store.main, self.home)
        self.settings = Settings(data_dir=self.home / "data", host="", port=0, eia_api_key=self.key, offline=False)
        self.patch.setattr(notes, "WORK", self.home / "work")
        self.patch.setenv("GITHUB_OUTPUT", str(self.home / "outputs"))

    def call(self, *command: str) -> dict[str, str] | None:
        """One step. Returns its answers for the next job, or None if it failed."""
        (self.home / "outputs").unlink(missing_ok=True)
        if U.main(list(command)):
            self.reasons.append("{step}. {reason}".format(**U.noted("failure")))
            return None
        text, answers = (self.home / "outputs").read_text(encoding="utf-8") if (self.home / "outputs").exists() else "", {}
        while text:
            name, _, rest = text.partition("<<")
            end, _, rest = rest.partition("\n")
            answers[name], _, text = rest.partition(f"\n{end}\n")
        return answers

    def _model(self, command: list[str], **_) -> subprocess.CompletedProcess:
        """Stands in for the steps that follow a refresh. The one for the ledger writes an estimate, as the real one does."""
        stage = next(s for s in (*training.STAGES, *training.CHECKS) if training.command(s) == command)
        if stage.name == "monitoring":
            (self.settings.models_dir / "monitoring.json").write_text(json.dumps({"made": f"{self.now}", "groups": [{"id": "weekly"}, {"id": "fairvalue/ulsd_nyh_usgc", "miss": 12.34}]}), encoding="utf-8")
        if stage.name == "ledger" and stage.name not in self.models:
            week = date.fromisoformat(U.noted("refresh")["covers"]["week"]) + timedelta(days=7)
            from barrel.core.calendar import wpsr_release

            line = dict.fromkeys(("name", "previous", "unit", "low80", "high80", "low95", "high95", "rules", "model", "dataset"))
            if self.now < wpsr_release(week).at:                    # afterwards the real step says that it is too late, and adds nothing
                Ledger(self.settings.ledger_dir, clock=lambda: self.now).add([{**line, "target": "W.stocks_end.DISTILLATE.US", "week": week.isoformat(), "release_at": wpsr_release(week).at.isoformat(),
                                                                               "estimate": float(len(self.store.tags())), "inputs": {"weather_to": (self.now.date() - timedelta(days=2)).isoformat()}}])
        return subprocess.CompletedProcess(command, self.models.get(stage.name, 0), "the spread is 12.34 c/gal", "Traceback\nValueError: no such model")

    # -- the workflow ------------------------------------------------------------
    def run(self, at: str, *options: str, accept: bool = False) -> str:
        """One run of the workflow. Returns "failed", "nothing new", "stopped" or "published"."""
        self.now = datetime.fromisoformat(at)
        self.computer()
        self.seen = self.call("check", "--store", str(self.store.root), "--base", "/barrel/", "--now", at, *options)
        if self.seen is None:
            return "failed"                                         # nobody could ask EIA, so there is nothing new to say on the site
        if self.seen["news"] == "false":
            self.again() if self.seen["show"] == "true" else None
            return "nothing new"
        self.computer()
        parcel = self.build(at, accept)
        if parcel is None:
            self.again(*self.why())
            return "failed"
        return self.publish(at, parcel)

    def build(self, at: str, accept: bool = False, why: str = "") -> Path | None:
        """The job with the refresh. Returns the parcel for the next job, or None if a step failed."""
        public = str(self.home / "public-data")
        steps = [("fetch", "--store", str(self.store.root)), ("refresh", "--now", at, "--why", why or getattr(self, "seen", {}).get("why", "")), ("forecast", "--now", at),
                 ("validate", "--out", public, "--now", at, *(["--accept"] if accept else []))]
        return self.pack(at) if all(self.call(*step) is not None for step in steps) else None

    def pack(self, at: str, program: str = "1") -> Path | None:
        site = self.home / "site"
        self._site(site, program)
        done = self.call("pack", "--data", str(self.home / "public-data"), "--site", str(site), "--base", "/barrel/", "--now", at)
        return None if done is None else self.home / "work" / U.PARCEL

    def _site(self, site: Path, program: str) -> None:
        """Stands in for build_site.py."""
        status, tables = U.noted("status"), self.home / "public-data" / "curated"
        dataset = (tables / "CURRENT").read_text(encoding="utf-8")
        week = json.loads((tables / dataset / "build_report.json").read_text(encoding="utf-8"))["latest_week"]
        (site / "snapshot").mkdir(parents=True)
        (site / "index.html").write_text(f'<div id="root"></div> {dataset} program {program}', encoding="utf-8")
        (site / "snapshot" / "status.json").write_text(json.dumps({"saved": dataset, "dataset": dataset, "covers": {"week": week, "month": "2026-09-30"}, "built_at": status["checked_at"], "commit": None, **status}), encoding="utf-8")

    def why(self) -> tuple[str, str]:
        found = self.call("why")
        return found["step"], found["reason"]

    def publish(self, at: str, parcel: Path) -> str:
        carried = self.folder / "carried"                           # the file store between two jobs
        shutil.rmtree(carried, ignore_errors=True)
        shutil.copytree(parcel, carried)
        self.computer()
        done = self.call("record", "--store", str(self.store.root), "--parcel", str(carried), "--now", at)
        if done is None:
            return "failed"
        if done["go"] == "false":
            return "stopped"
        self.computer()
        assert self.call("take", "--parcel", str(carried), "--out", str(self.home / "site")) is not None
        self._deploy()
        return "published"

    def again(self, step: str = "", reason: str = "") -> None:
        """Publish the site of the newest release once more, with a new date or with the reason of a failure."""
        if not self.store.tags():
            return
        checked = self.seen["checked"]
        self.computer()
        assert self.call("take", "--store", str(self.store.root), "--out", str(self.home / "site")) is not None
        assert self.call("status", "--site", str(self.home / "site"), "--checked", checked, "--failed-step", step, "--failed-reason", reason) is not None
        self._deploy()

    def _deploy(self) -> None:
        shutil.rmtree(self.live, ignore_errors=True)
        shutil.copytree(self.home / "site", self.live)

    # -- what is there afterwards --------------------------------------------------
    @property
    def status(self) -> dict:
        return json.loads((self.live / "snapshot" / "status.json").read_text(encoding="utf-8"))

    @property
    def newest(self) -> R.Release:
        return R.newest(self.store, self.folder / "look")

    def table(self, name: str) -> pd.DataFrame:
        """A table of the newest published data."""
        folder = self.folder / "unpacked"
        R.unpack(self.store.take(self.store.tags()[0], R.DATA, self.folder / "look"), folder)
        return pd.read_parquet(folder / "curated" / (folder / "curated" / "CURRENT").read_text(encoding="utf-8") / f"{name}.parquet")

    def kept(self) -> dict[str, str]:
        """Fingerprints of everything that must survive a failure: releases, records and the page itself."""
        files = [*(self.store.root / "releases").rglob("*"), *(self.store.main / "data").rglob("*"), self.live / "index.html"]
        return {str(f): hashlib.sha256(f.read_bytes()).hexdigest() for f in files if f.is_file()}


@pytest.fixture(scope="module")
def start(tmp_path_factory) -> Path:
    """A site that was published on 24 December, with the report for the week ending 18 December."""
    folder = tmp_path_factory.mktemp("start")
    with pytest.MonkeyPatch.context() as patch:
        w = World(folder, patch)
        assert w.run("2026-12-24T10:47-05:00") == "published", w.reasons
    return folder


@pytest.fixture
def world(start, tmp_path, monkeypatch) -> World:
    return World(tmp_path, monkeypatch, start)


# --- the four kinds of news, and none -----------------------------------------------------------

def test_the_first_run_makes_everything(world):
    r = world.newest
    assert world.store.tags() == [r.tag] and r.follows is None and r.covers == {"week": "2026-12-18", "month": "2026-09-30"}
    assert world.status["covers"] == r.covers and world.status["failed"] is None and world.status["dataset"] == r.dataset
    records = {p.parent.name: p.name for p in (world.store.main / "data").rglob("*") if p.parent.name in U.RECORDS}
    assert records["vintages"].startswith("weekly_20261218_") and records["ledger"].endswith(".jsonl")
    assert r.estimate["week"] == "2026-12-25" and r.files.keys() >= {R.DATA, R.SITE}
    keys = set(world.table("series").key)
    assert "W.stocks_end.DISTILLATE.P3" in keys and not [k for k in keys if "price_spot" in k], "the public data hold no spot price"


def test_a_day_without_news_changes_only_the_date_on_the_site(world):
    before, checked = world.kept(), world.status["checked_at"]
    assert world.run("2026-12-28T17:41-05:00", "--daily") == "nothing new"
    assert world.kept() == before and world.status["checked_at"] == "2026-12-28T22:41:00Z" > checked
    assert world.status["refreshed_at"] == world.newest.refreshed_at, "the figures are as old as they were"
    assert [status for _, status in world.eia.asked[-2:]] == [304, 304], "EIA was asked, and sent nothing a second time"


def test_an_extra_check_with_nothing_due_leaves_the_site_alone(world):
    before = (world.live / "snapshot" / "status.json").read_bytes()
    assert world.run("2026-12-25T10:47-05:00") == "nothing new"
    assert (world.live / "snapshot" / "status.json").read_bytes() == before


def test_a_new_week(world):
    world.eia.week = world.eia.api_week = date(2026, 12, 25)
    assert world.run(THURSDAY) == "published", world.reasons
    r = world.newest
    assert r.covers["week"] == world.status["covers"]["week"] == "2026-12-25" and r.news == ["The weekly report for the week ending 25 December 2026 is out."]
    assert r.estimate["week"] == "2027-01-01" and len(world.store.tags()) == 2
    assert len(list((world.store.main / "data" / "vintages").iterdir())) == 2, "each report leaves its own copy"
    obs = world.table("obs")
    assert obs[obs.key == "W.stocks_end.DISTILLATE.US"].period.max() == pd.Timestamp("2026-12-25")


def test_with_a_key_the_new_week_comes_on_the_day_of_the_report(world):
    world.key, world.eia.api_week = KEY, date(2026, 12, 25)
    assert world.run(WEDNESDAY) == "published", world.reasons
    assert world.newest.covers["week"] == "2026-12-25" and world.newest.figures["weekly"]["to"] == "2026-12-18"
    world.eia.week = date(2026, 12, 25)                             # the petroleum file follows on the next morning
    assert world.run(THURSDAY) == "published"
    assert "has the whole report for the week ending 25 December 2026 now" in world.newest.news[0]
    assert KEY not in "".join(p.read_text(encoding="utf-8", errors="replace") for p in world.folder.rglob("*") if p.is_file())


def test_without_a_key_the_owner_reads_when_the_week_will_come(world, capsys):
    world.eia.api_week = date(2026, 12, 25)
    assert world.run(WEDNESDAY) == "nothing new" and world.status["checked_at"] == "2026-12-30T15:47:00Z", "a report is due, so readers see the time of the last look"
    assert "was due on Wednesday 30 December at 10:30 a.m. Eastern. EIA's petroleum file does not have it yet" in capsys.readouterr().out


def test_half_a_week_in_the_api_waits(world, capsys):
    world.key, world.eia.api_week, world.eia.fault = KEY, date(2026, 12, 25), "half a week"
    assert world.run(WEDNESDAY) == "nothing new"
    assert "EIA's API has 6 of about 12 series so far" in capsys.readouterr().out


def test_a_week_without_a_main_figure_waits_for_the_petroleum_file(world, capsys):
    world.key, world.eia.api_week, world.eia.gone = KEY, date(2026, 12, 25), {"WCESTP51"}
    assert world.run(WEDNESDAY) == "nothing new"
    assert "EIA's API has it without W.stocks_commercial.CRUDE.P5." in capsys.readouterr().out


def test_a_week_is_out_although_the_api_lost_a_lesser_series_for_good(world, monkeypatch):
    for module in (look, U):
        monkeypatch.setattr(module, "HEADLINES", tuple(k for k in look.HEADLINES if k != "W.stocks_commercial.CRUDE.P5"))
    world.key, world.eia.api_week, world.eia.gone = KEY, date(2026, 12, 25), {"WCESTP51"}
    assert world.run(WEDNESDAY) == "published", world.reasons
    assert world.newest.covers["week"] == "2026-12-25"
    newest = world.table("obs").groupby("key").period.max()
    assert newest["W.stocks_commercial.CRUDE.P4"] == pd.Timestamp("2026-12-25") and newest["W.stocks_commercial.CRUDE.P5"] == pd.Timestamp("2026-12-18")


def test_a_table_of_the_api_that_does_not_answer_starts_no_refresh(world, capsys):
    world.key, world.eia.api_week, world.eia.down = KEY, date(2026, 12, 25), {"pnp/wprodr"}
    assert world.run(WEDNESDAY) == "nothing new"
    assert "EIA's API did not answer. The petroleum file has the week tomorrow morning." in capsys.readouterr().out


def test_a_new_month(world):
    """It comes out on 31 December. The weekly report of the day before is late, so there is no estimate either: it would come after the report."""
    world.eia.month = date(2026, 10, 31)
    assert world.run(THURSDAY) == "published", world.reasons
    assert world.newest.covers == {"week": "2026-12-18", "month": "2026-10-31"} and world.newest.estimate is None
    assert "The monthly figures for October 2026 are out." in world.newest.news
    assert [c["name"] for c in world.newest.checks if not c["ok"]] == ["the next report has an estimate in the ledger"]


def test_new_retail_prices_and_a_new_outlook(world):
    world.eia.retail, world.eia.outlook = date(2026, 12, 28), 2
    assert world.run("2026-12-28T17:41-05:00") == "published", world.reasons
    assert world.newest.news == ["Retail prices of 28 December 2026 are out.", "EIA's monthly outlook has a new edition."]


def test_a_new_spot_price_is_no_news_for_a_site_that_shows_none(world):
    before = world.kept()
    world.eia.spot = 71.5
    assert world.run("2026-12-28T17:41-05:00") == "nothing new"
    assert world.eia.asked[-2] == ("PET.zip", 200) and world.kept() == before


def test_revised_history_replaces_the_old_figures_and_is_named(world):
    world.eia.revised = {("M.imports.DISTILLATE.P1", "2026-08-31"): 611.0, ("M.product_supplied.DISTILLATE.P1", "2026-08-31"): 33_000.0}
    world.eia.revised[("W.stocks_end.DISTILLATE.P2", "2026-12-11")] = 26_000.0
    assert world.run("2026-12-28T17:41-05:00") == "published", world.reasons
    assert world.newest.news == ["EIA changed earlier figures of the weekly report.", "EIA changed earlier figures of the monthly figures."]
    obs = world.table("obs").set_index(["key", "period"]).native
    assert obs["W.stocks_end.DISTILLATE.P2", "2026-12-11"] == 26_000 and obs["M.imports.DISTILLATE.P1", "2026-08-31"] == 611
    assert len(list((world.store.main / "data" / "vintages").iterdir())) == 2, "the figure as it was first published is still in the first copy"


# --- whatever fails, the last good data survive ----------------------------------------------------

@pytest.mark.parametrize(("fault", "step", "words"), [
    ("wrong figures", U.CHECKS, "regional stocks sum to the US total (W)"), ("lost series", U.CHECKS, "W.stocks_commercial.CRUDE.P3 (PET.WCESTP31.W, missing from source)"),
    ("damaged inside", U.LOOK, "arrived damaged"), ("cut short", U.LOOK, "arrived damaged"), ("error page", U.LOOK, "arrived damaged")])
def test_a_bad_file_from_eia_never_reaches_readers(world, fault, step, words):
    before = world.kept()
    world.eia.week, world.eia.fault = date(2026, 12, 25), fault
    assert world.run(THURSDAY) == "failed" and world.kept() == before
    assert world.reasons[-1].startswith(step) and words in world.reasons[-1]
    if step == U.CHECKS:
        assert world.status["failed"]["step"] == step and world.status["dataset"] == world.newest.dataset, "the page says so, and shows the old figures"
        assert world.status["checked_at"] == "2026-12-31T15:47:00Z", "EIA did answer"
    world.eia.fault = None                                          # the next run needs no help
    assert world.run("2026-12-31T11:23-05:00") == "published" and world.status["failed"] is None and world.newest.covers["week"] == "2026-12-25"


@pytest.mark.parametrize("fault", ["cut short", "damaged inside", "error page"])
def test_a_file_that_is_damaged_only_in_the_refresh(world, monkeypatch, fault):
    """The look at EIA was fine, and the second download of the same file was not."""
    before, fine = world.kept(), world.eia.answer
    world.eia.week, downloads = date(2026, 12, 25), []

    def answer(request):
        downloads.append(request.url.path)
        world.eia.fault = fault if sum(p.endswith("PET.zip") for p in downloads) > 1 else None
        return fine(request)

    monkeypatch.setattr(world.eia, "answer", answer)
    assert world.run(THURSDAY) == "failed" and world.kept() == before
    assert world.reasons[-1].startswith(U.DOWNLOAD) and world.status["failed"]["step"] == U.DOWNLOAD


def test_eia_does_not_answer(world):
    before, page = world.kept(), world.status
    world.eia.down = {"PET.zip"}
    assert world.run(THURSDAY, "--daily") == "failed" and world.kept() == before
    assert world.reasons[-1].startswith(f"{U.LOOK}. EIA did not answer") and world.status == page, "nobody could ask, so the date on the page stays"


def test_eia_stops_answering_between_the_look_and_the_refresh(world, monkeypatch):
    before, fine = world.kept(), world.eia.answer
    world.eia.week = date(2026, 12, 25)

    def answer(request):
        reply = fine(request)
        world.eia.down = {"PET.zip"}
        return reply

    monkeypatch.setattr(world.eia, "answer", answer)
    assert world.run(THURSDAY) == "failed" and world.kept() == before
    assert world.reasons[-1].startswith(f"{U.DOWNLOAD}. EIA did not answer")


def test_a_small_source_that_fails_keeps_its_earlier_table_and_warns(world):
    STATE["rates"], world.eia.week = "down", date(2026, 12, 25)
    assert world.run(THURSDAY) == "published", world.reasons
    assert world.newest.covers["week"] == "2026-12-25" and world.table("rates").rate.tolist() == [4.1]
    assert any("the Treasury does not answer" in w and "Kept the previous rates" in w for w in world.newest.warnings)


def test_the_first_release_needs_every_source(tmp_path, monkeypatch):
    w = World(tmp_path, monkeypatch)
    STATE["rates"] = "down"
    assert w.run(THURSDAY) == "failed" and w.store.tags() == [] and "The first release needs every source" in w.reasons[-1]


def test_a_model_that_fails_is_a_warning_without_a_price_in_it(world, capsys):
    world.models, world.eia.week = {"fairvalue": 1}, date(2026, 12, 25)
    assert world.run(THURSDAY) == "published"
    assert "A step after the refresh failed: fair-value models" in world.newest.warnings[0] and "ValueError: no such model" in world.newest.warnings[0]
    assert "12.34" not in capsys.readouterr().out + world.newest.text(), "the log is public, and the step had printed a spread"


def test_a_jump_in_old_figures_needs_a_person(world):
    old = [("W.stocks_end.DISTILLATE.P2", (date(2019, 1, 4) + timedelta(weeks=i)).isoformat()) for i in range(150)]
    world.eia.revised = {k: 40_000.0 for k in old} | {("W.stocks_end.DISTILLATE.US", p): 40_000.0 + sum(world.eia._stock(i, r, "stocks_end") for r in (0, 2, 3, 4)) for i, (_, p) in enumerate(old)}
    before = world.kept()
    assert world.run("2026-12-28T17:41-05:00") == "failed" and world.kept() == before
    assert "old figures hold" in world.reasons[-1] and "tick the box that accepts it" in world.reasons[-1]
    assert world.run("2026-12-28T18:41-05:00", accept=True) == "published", world.reasons
    assert world.table("obs").set_index(["key", "period"]).native["W.stocks_end.DISTILLATE.P2", "2019-01-04"] == 40_000


# --- stored releases -------------------------------------------------------------------------------

def test_a_damaged_release_is_passed_over(world):
    world.eia.week = date(2026, 12, 25)
    assert world.run(THURSDAY) == "published"
    newest, older = world.store.tags()
    file = world.store.root / "releases" / newest / R.DATA
    file.write_bytes(file.read_bytes()[:-100])
    world.eia.week = date(2027, 1, 1)
    assert world.run("2027-01-07T10:47-05:00") == "published", world.reasons
    assert world.newest.covers["week"] == "2027-01-01" and any(f"{newest} was passed over: {R.DATA}" in w for w in world.newest.warnings)


def test_no_whole_release_stops_the_run(world):
    before = world.kept()
    file = world.store.root / "releases" / world.store.tags()[0] / R.DATA
    whole = file.read_bytes()
    file.write_bytes(b"")
    world.eia.week = date(2026, 12, 25)
    world.again = lambda *_: None
    assert world.run(THURSDAY) == "failed" and "None of the stored releases is whole" in world.reasons[-1]
    file.write_bytes(whole)
    assert world.kept() == before


def test_a_parcel_that_changed_on_its_way_is_refused(world):
    world.computer()
    world.eia.week, world.now = date(2026, 12, 25), datetime.fromisoformat(THURSDAY)
    before, parcel = world.kept(), world.build(THURSDAY)
    with (parcel / R.SITE).open("ab") as f:
        f.write(b"!")
    assert world.publish(THURSDAY, parcel) == "failed" and world.kept() == before
    assert "is not the file that was stored" in world.reasons[-1]


@pytest.mark.parametrize("name", ["records/../tools/site/update.py", "records/ledger/../../README.md", "records/models/x.npz", "records/ledger/.hidden", "tools/x.py"])
def test_a_parcel_brings_nothing_but_records_into_the_repository(world, name):
    """The computer that packs a parcel runs packages of others. If one of them were bad, it could not reach the program through the job that may write."""
    world.computer()
    world.eia.week, world.now = date(2026, 12, 25), datetime.fromisoformat(THURSDAY)
    before, parcel = world.kept(), world.build(THURSDAY)
    file = parcel / name
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(b"x")
    about = json.loads((parcel / R.ABOUT).read_text(encoding="utf-8"))
    about["files"][name] = R.fingerprint(file)
    (parcel / R.ABOUT).write_text(json.dumps(about), encoding="utf-8")
    with pytest.raises(U.Failed, match="only the ledger and the weekly copies"):
        U.record(world.store, parcel, world.now)
    assert world.kept() == before


def test_a_release_without_a_readable_description_does_not_stop_the_updates(world):
    world.eia.week = date(2026, 12, 25)
    assert world.run(THURSDAY) == "published"
    (world.store.root / "releases" / world.store.tags()[0] / R.ABOUT).write_text("{", encoding="utf-8")
    assert world.run("2026-12-31T17:41-05:00", "--daily") == "published", world.reasons
    assert world.newest.covers["week"] == "2026-12-25" and len(world.store.tags()) == 3


def test_old_datasets_go_when_new_ones_come(world, monkeypatch):
    monkeypatch.setattr(R, "KEEP", 2)
    tags = world.store.tags()
    for i in (1, 2):
        world.eia.week = date(2026, 12, 18) + timedelta(weeks=i)
        assert world.run(f"{world.eia.week + timedelta(days=6)}T17:41-05:00") == "published", world.reasons
        tags.insert(0, world.newest.tag)
    assert world.store.tags() == tags[:2]


def test_new_programs_do_not_push_out_old_data(tmp_path):
    store, folder = R.FolderStore(tmp_path / "github"), tmp_path / "x"
    folder.mkdir()
    made = lambda tag, dataset: R.Release(tag, None, dataset, "", "/", {}, {}, {}, "", {}, None, None)
    for i, dataset in enumerate(["a", "b", "c", "d", "e", "f", "f", "f", "f", "f", "f"]):
        release = made(f"site-20270101T0000{i:02d}Z", dataset)
        (folder / R.ABOUT).write_text(release.text(), encoding="utf-8")
        store.put(release.tag, "", "", [folder / R.ABOUT])
    dropped = R.prune(store, folder)
    left = [R.describe(store, t, folder).dataset for t in store.tags()]
    assert left == ["f", "f", "f", "f", "f", "e", "d", "c", "b"] and len(dropped) == 2


# --- a new program, and the way back -----------------------------------------------------------------

def test_a_new_program_keeps_the_figures_and_the_dates_of_the_page(world, monkeypatch):
    """deploy.yml: nobody asks EIA, and a note about a failed refresh stays until the next refresh works."""
    world.eia.week, world.eia.fault = date(2026, 12, 25), "wrong figures"
    assert world.run(THURSDAY) == "failed"
    asked, shown, at = len(world.eia.asked), world.status, "2026-12-31T15:00-05:00"
    monkeypatch.setattr(U, "_get", lambda url: (world.live / "snapshot" / "status.json").read_bytes() if url.startswith("https://site.test/barrel/snapshot/status.json?") else 1 / 0)
    world.now = datetime.fromisoformat(at)
    world.computer()
    assert world.call("fetch", "--store", str(world.store.root)) is not None
    assert world.call("reuse", "--out", str(world.home / "public-data"), "--address", "https://site.test/barrel/") is not None
    checks = json.loads((world.home / "public-data" / "models" / "monitoring.json").read_text(encoding="utf-8"))
    assert checks["groups"] == [{"id": "weekly"}] and checks["made"].startswith("2026-12-24"), "what the last refresh worked out comes with its data, without prices"
    assert world.publish(at, world.pack(at, program="2")) == "published"
    assert "program 2" in (world.live / "index.html").read_text(encoding="utf-8") and world.status["failed"] == shown["failed"] and world.status["checked_at"] == shown["checked_at"]
    assert len(world.eia.asked) == asked and [world.newest.dataset] * 2 == [R.describe(world.store, t, world.folder / "look").dataset for t in world.store.tags()]
    world.eia.fault = None
    assert world.run("2026-12-31T17:41-05:00") == "published" and world.newest.covers["week"] == "2026-12-25", "the next refresh starts from this release"


def test_only_a_program_that_was_never_published_makes_the_long_trips(world, monkeypatch):
    """New figures can break a screen. They cannot break the view on a phone, and at GitHub all trips take half an hour."""
    last, every, went = world.newest, (*U.DATA_TRIPS, *U.PROGRAM_TRIPS), []
    monkeypatch.setattr(U, "run_program", lambda step, command, *_: went.append((step, [t for o, t in zip(command, command[1:]) if o == "--trip"], "--no-pictures" in command)))
    assert last.program == "one" and U.trips(last) == U.DATA_TRIPS and U.trips(None) == every
    world.computer()
    assert world.call("fetch", "--store", str(world.store.root)) is not None and world.call("visit", "--base", "/barrel/") is not None
    world.program = "two"                                           # so a program that failed a long trip cannot slip out with the next figures
    assert U.trips(last) == every and world.call("visit", "--base", "/barrel/") is not None
    assert went == [("Visit the site as a reader", list(U.DATA_TRIPS), True), ("Visit the site as a reader", list(every), True)]
    world.program = ""
    assert U.trips(dataclasses.replace(last, program="")) == every, "without Git nobody knows which program it is"


def test_going_back_lasts(world):
    """The older site becomes the newest release. Otherwise the next check would bring the faulty one back."""
    first = world.newest
    world.eia.week = date(2026, 12, 25)
    assert world.run(THURSDAY) == "published"
    world.computer()
    at = "2026-12-31T12:00-05:00"
    assert world.call("restore", "--store", str(world.store.root), "--tag", first.tag, "--base", "/barrel/", "--now", at) is not None
    assert world.publish(at, world.home / "work" / U.PARCEL) == "published" and world.status["dataset"] == first.dataset
    assert world.newest.news == [f"The owner went back to {first.tag}."] and len(world.store.tags()) == 3
    world.again()
    assert world.status["dataset"] == first.dataset
    world.computer()
    assert world.call("restore", "--store", str(world.store.root), "--tag", first.tag, "--base", "/") is None and "Choose a later release" in world.reasons[-1]
    assert world.call("take", "--store", str(world.store.root), "--out", str(world.home / "site"), "--base", "/") is None and "built for the folder /barrel/" in world.reasons[-1]
    assert world.call("restore", "--store", str(world.store.root), "--tag", "site-20200101T000000Z") is None and "There is no release site-20200101T000000Z" in world.reasons[-1]


def test_new_models_leave_out_what_must_not_be_in_the_repository(world, monkeypatch):
    """The model of a price spread holds the spread. The checks and stored forecasts are made again at each refresh."""
    models, moved = world.settings.models_dir, []
    U.note("before", {part: U._files(world.settings.data_dir / part) for part in (*U.RECORDS, U.MODELS)})

    def trained(name, *_):
        moved.append(name)
        if name == "nowcast":
            shutil.rmtree(models / "nowcast" / "stocks" / "stocks-1")
            for path in ("nowcast/stocks/stocks-2/card.json", "fairvalue/ulsd.json", "public/moves.parquet", "monitoring.json"):
                (models / path).parent.mkdir(parents=True, exist_ok=True)
                (models / path).write_text(path, encoding="utf-8")
            (models / "nowcast" / "stocks" / "CURRENT").write_text("stocks-2", encoding="utf-8")

    monkeypatch.setattr(U, "_quietly", trained)
    (world.settings.reference_dir / "release_calendar.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr("compare_models.report", lambda old, new: f"{(old / 'nowcast' / 'stocks' / 'CURRENT').read_text(encoding='utf-8')} against {(new / 'nowcast' / 'stocks' / 'CURRENT').read_text(encoding='utf-8')}")
    out = world.folder / "models"
    U.train(world.settings, out)
    assert moved == [*training.NAMES, "document"]
    assert {p.relative_to(out / "files").as_posix() for p in (out / "files").rglob("*") if p.is_file()} == {
        "data/models/nowcast/stocks/CURRENT", "data/models/nowcast/stocks/stocks-2/card.json", "data/reference/release_calendar.json", "MODEL_VALIDATION.md"}
    assert json.loads((out / "gone.json").read_text(encoding="utf-8")) == ["data/models/nowcast/stocks/stocks-1/card.json"]
    assert (out / "report.md").read_text(encoding="utf-8") == "stocks-1 against stocks-2"


# --- two runs at once, and runs that come too late ---------------------------------------------------

def test_two_runs_at_once_publish_once(world):
    """Both saw the new week. The slower one finds that the site has moved on, and stops without a failure."""
    world.eia.week, world.now = date(2026, 12, 25), datetime.fromisoformat(THURSDAY)
    world.computer()
    shutil.copytree(world.build(THURSDAY), world.folder / "slower")
    assert world.run("2026-12-31T11:23-05:00") == "published"
    before = world.kept()
    assert world.publish("2026-12-31T11:40-05:00", world.folder / "slower") == "stopped" and world.kept() == before
    assert len((world.store.main / "data" / "ledger" / "forecasts.jsonl").read_text(encoding="utf-8").splitlines()) == 2


def test_a_run_that_is_repeated_after_a_crash_adds_nothing_twice(world, monkeypatch):
    world.eia.week, world.now = date(2026, 12, 25), datetime.fromisoformat(THURSDAY)
    world.computer()
    shutil.copytree(world.build(THURSDAY), world.folder / "parcel")
    put = world.store.put

    def broken(*_):
        raise R.Refused("GitHub is down")

    monkeypatch.setattr(R.FolderStore, "put", broken)
    assert world.publish(THURSDAY, world.folder / "parcel") == "failed" and len(world.store.tags()) == 1
    monkeypatch.setattr(R.FolderStore, "put", lambda self, *a: put(*a))
    ledger = (world.store.main / "data" / "ledger" / "forecasts.jsonl").read_bytes()
    assert world.publish(THURSDAY, world.folder / "parcel") == "published" and world.publish(THURSDAY, world.folder / "parcel") == "published"
    assert (world.store.main / "data" / "ledger" / "forecasts.jsonl").read_bytes() == ledger and len(world.store.tags()) == 2


def test_somebody_else_commits_at_the_same_moment(world, monkeypatch):
    world.eia.week, world.now = date(2026, 12, 25), datetime.fromisoformat(THURSDAY)
    world.computer()
    parcel, commit, first = world.build(THURSDAY), R.FolderStore.commit, []

    def busy(self, *a, **k):
        if not first:
            first.append(1)
            (self.main / "README.md").write_text("a new line", encoding="utf-8")
        return commit(self, *a, **k)

    monkeypatch.setattr(R.FolderStore, "commit", busy)
    assert world.publish(THURSDAY, parcel) == "published" and (world.store.main / "README.md").exists()


def test_a_ledger_that_somebody_changed_is_not_overwritten(world):
    world.eia.week, world.now = date(2026, 12, 25), datetime.fromisoformat(THURSDAY)
    world.computer()
    parcel = world.build(THURSDAY)
    ledger = world.store.main / "data" / "ledger" / "forecasts.jsonl"
    ledger.write_bytes(ledger.read_bytes() + b'{"n":2}\n')
    before = world.kept()
    assert world.publish(THURSDAY, parcel) == "failed" and world.kept() == before
    assert "data/ledger/forecasts.jsonl in the repository was changed by somebody else" in world.reasons[-1]


def test_an_estimate_is_never_committed_after_its_report(world):
    """The run began before the report and took too long."""
    world.now = datetime.fromisoformat(TUESDAY)
    world.computer()
    assert "can use the weather of all its days" in world.call("check", "--store", str(world.store.root), "--now", TUESDAY)["why"]
    parcel, before = world.build(TUESDAY, why="The week is over."), world.kept()
    assert world.publish("2026-12-30T10:31-05:00", parcel) == "stopped" and world.kept() == before
    assert world.publish("2026-12-30T10:29-05:00", parcel) == "published"
    assert world.newest.news == ["The week is over."] and world.newest.estimate["weather_to"] == "2026-12-27", "the figures are the same, and the estimate is a better one"


def test_a_broken_ledger_stops_the_run(world):
    ledger = world.store.main / "data" / "ledger" / "forecasts.jsonl"
    ledger.write_bytes(ledger.read_bytes().replace(b'"estimate":0.0', b'"estimate":9.0'))
    world.eia.week = date(2026, 12, 25)
    assert world.run(THURSDAY) == "failed" and "no longer matches its hash" in world.reasons[-1]


# --- the calendar ---------------------------------------------------------------------------------------

def looked(world: World, at: str) -> look.Look:
    return U.look(world.newest, world.settings, RawStore(world.settings, world.eia.client()), datetime.fromisoformat(at))


def published_through(world: World, week: date, weather: date | None = None) -> None:
    """Pretend that the newest release covers another week."""
    about = world.store.root / "releases" / world.store.tags()[0] / R.ABOUT
    world.eia.week = world.eia.api_week = week
    reached = {"weekly": {**world.newest.figures["weekly"], "to": week.isoformat()}}
    file = world.folder / "PET.zip"
    file.write_bytes(world.eia.petroleum())
    reached = U.figures(file, U.public_series(world.settings))
    marks = {"PET.zip": {"etag": f'"{hashlib.md5(file.read_bytes()).hexdigest()}"'}, "STEO.zip": world.newest.marks["STEO.zip"]}
    estimate = {"week": (week + timedelta(days=7)).isoformat(), "release_at": "2027-01-01T00:00:00+00:00", "weather_to": (weather or week).isoformat()}
    about.write_text(dataclasses.replace(world.newest, covers={"week": week.isoformat(), "month": "2026-12-31"}, figures=reached, marks=marks, estimate=estimate).text(), encoding="utf-8")


@pytest.mark.parametrize(("covered", "at", "waiting", "words"), [
    # A normal week, to the minute.
    ("2027-01-01", "2027-01-13T10:29-05:00", False, "The next weekly report comes on Wednesday 13 January at 10:30 a.m. Eastern."), ("2027-01-01", "2027-01-13T10:31-05:00", True, "was due on Wednesday 13 January"),
    # Martin Luther King Jr. Day moves the report to Thursday noon. On Wednesday nothing is due.
    ("2027-01-08", "2027-01-20T15:23-05:00", False, "comes on Thursday 21 January at 12:00 p.m. Eastern"), ("2027-01-08", "2027-01-21T12:17-05:00", True, "was due on Thursday 21 January at 12:00 p.m."),
    # The clocks change on 14 March 2027. 10:30 in the east is 15:30 UTC before it and 14:30 UTC after it.
    ("2027-02-26", "2027-03-10T15:29+00:00", False, "Wednesday 10 March at 10:30 a.m."), ("2027-02-26", "2027-03-10T15:31+00:00", True, "Wednesday 10 March at 10:30 a.m."),
    ("2027-03-05", "2027-03-17T14:29+00:00", False, "Wednesday 17 March at 10:30 a.m."), ("2027-03-05", "2027-03-17T14:31+00:00", True, "Wednesday 17 March at 10:30 a.m."),
    # They change back on 7 November 2027.
    ("2027-10-22", "2027-11-03T14:31+00:00", True, "Wednesday 3 November at 10:30 a.m."), ("2027-10-29", "2027-11-10T14:31+00:00", False, "Wednesday 10 November at 10:30 a.m."),
    ("2027-10-29", "2027-11-10T15:31+00:00", True, "Wednesday 10 November at 10:30 a.m.")])
def test_the_calendar_decides_when_a_report_is_due(world, covered, at, waiting, words):
    published_through(world, date.fromisoformat(covered))
    found = looked(world, at)
    assert found.waiting is waiting and words in " ".join(found.notes)


@pytest.mark.parametrize(("covered", "at", "eve"), [
    ("2027-01-01", "2027-01-11T17:41-05:00", False), ("2027-01-01", "2027-01-12T17:41-05:00", True), ("2027-01-01", "2027-01-13T10:01-05:00", False),
    ("2027-01-08", "2027-01-19T17:41-05:00", False), ("2027-01-08", "2027-01-20T17:41-05:00", True)])           # the holiday week: the eve is a Wednesday
def test_the_last_estimate_is_made_on_the_day_before_the_report(world, covered, at, eve):
    week = date.fromisoformat(covered)
    published_through(world, week, weather=week)
    assert any("weather of all its days" in x for x in looked(world, at).news) is eve
    published_through(world, week, weather=week + timedelta(days=9))
    assert looked(world, at).news == [], "one estimate with the whole week's weather is enough"


def test_a_report_that_never_comes_is_not_overlooked(world):
    """EIA can move its file. The old one then stays where it was and never changes, and every check would say: nothing new."""
    published_through(world, date(2027, 1, 1))
    assert looked(world, "2027-01-15T17:41-05:00").warnings == []
    [warning] = looked(world, "2027-01-17T17:41-05:00").warnings
    assert "still does not find it" in warning and "EIA may have moved the file or renamed a series" in warning


def test_a_changed_program_or_address_is_a_reason_too(world):
    raw = RawStore(world.settings, world.eia.client())
    at = datetime.fromisoformat("2026-12-28T17:41-05:00")
    assert U.look(world.newest, world.settings, raw, at, base="/").news == ["The site moves to another address. Its folder was /barrel/ and is now /, so it has to be built again."]
    (world.settings.models_dir / "nowcast" / "stocks" / "CURRENT").write_text("stocks-2", encoding="utf-8")
    assert U.look(world.newest, world.settings, raw, at, force=True).news == ["Somebody asked for a full refresh.", "There are new models."]


# --- words, keys and files ---------------------------------------------------------------------------------

def test_no_command_changes_the_data_of_the_application(monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setattr(barrel.config, "get_settings", lambda: REAL)
    for command in ("fetch", "refresh", "forecast", "validate", "pack"):
        with pytest.raises(SystemExit, match="keeps its own data"):
            U.main([command, *(["--store", "x"] if command == "fetch" else [])])


def test_records_of_a_laptop_can_stand_apart_from_those_of_the_repository(tmp_path, monkeypatch):
    """GitHub adds to data/ledger and data/vintages. Somebody who also refreshes at home would otherwise get a conflict at the next pull."""
    get = barrel.config.get_settings.__wrapped__
    monkeypatch.setenv("BARREL_EDITION", "full")
    monkeypatch.setenv("BARREL_RECORDS_DIR", str(tmp_path / "mine"))
    mine = get()
    assert (mine.ledger_dir, mine.vintages_dir) == (tmp_path / "mine" / "ledger", tmp_path / "mine" / "vintages") and mine.models_dir == mine.data_dir / "models"
    monkeypatch.setenv("BARREL_EDITION", "public")
    assert get().ledger_dir == get().data_dir / "ledger", "the site shows the records of the repository"
    monkeypatch.setenv("BARREL_EDITION", "full")
    monkeypatch.setenv("BARREL_RECORDS_DIR", "")
    assert get().ledger_dir == get().data_dir / "ledger"


def test_an_answer_cannot_smuggle_in_another_one(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "out"))
    monkeypatch.setenv("EIA_API_KEY", KEY)
    U.tell(reason=f"first line\nEOF\nnews<<EOF\ntrue with {KEY}", news=False)
    lines = (tmp_path / "out").read_text(encoding="utf-8").splitlines()
    end = lines[0].removeprefix("reason<<")
    assert lines.index(end) == 5 and len(end) == 16 and lines[6].startswith("news<<") and lines[7] == "false"
    assert KEY not in "\n".join(lines) + capsys.readouterr().out


def test_a_program_that_fails_is_explained_by_its_last_words(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(notes, "WORK", tmp_path)
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "secret-token-1")
    code = "print('building'); raise SystemExit('The new site did not pass its checks: a.json holds secret-token-1')"
    assert U.main(["run", "Build the site", "--", "python", "-c", code]) == 1
    assert U.noted("failure")["step"] == "Build the site" and U.noted("failure")["reason"] == "building The new site did not pass its checks: a.json holds ***"
    assert U.main(["run", "Build the site", "--", "python", "-c", "print('done')"]) == 0 and U.noted("failure") is None


def test_an_archive_is_the_same_every_time_and_cannot_write_elsewhere(tmp_path):
    import tarfile

    folder = tmp_path / "site"
    (folder / "snapshot").mkdir(parents=True)
    (folder / "index.html").write_text("page", encoding="utf-8")
    (folder / "snapshot" / "a.json").write_text("{}", encoding="utf-8")
    first = R.pack(folder, tmp_path / "1.tar.gz")
    (folder / "index.html").touch()
    assert R.pack(folder, tmp_path / "2.tar.gz") == first
    R.unpack(tmp_path / "1.tar.gz", tmp_path / "again")
    assert (tmp_path / "again" / "snapshot" / "a.json").read_text(encoding="utf-8") == "{}"
    with tarfile.open(tmp_path / "bad.tar.gz", "w:gz") as archive:
        archive.add(folder / "index.html", "../outside.html")
    with pytest.raises(R.Damaged):
        R.unpack(tmp_path / "bad.tar.gz", tmp_path / "again")
    assert not (tmp_path / "outside.html").exists() and (tmp_path / "again" / "index.html").exists(), "the folder from before is still there"


def test_the_jobs_that_hold_a_key_need_nothing_but_python():
    """They install no package, so no package can read the key. ``-S`` leaves out everything that was ever installed."""
    code = f"import sys; sys.path.insert(0, {str(ROOT / 'tools' / 'site')!r}); import update, notify, build_site; update._parser(); print('ready')"
    done = subprocess.run([sys.executable, "-S", "-X", "utf8", "-c", code], capture_output=True, text=True, encoding="utf-8")
    assert done.stdout == "ready\n", done.stderr


def test_a_look_needs_no_large_package():
    """The check runs many times a week, so its job installs only what a look needs."""
    code = ("import sys\nfor name in ('pyarrow', 'scipy', 'sklearn', 'statsmodels', 'lightgbm', 'fastapi', 'shapely', 'openpyxl'): sys.modules[name] = None\n"
            f"sys.path.insert(0, {str(ROOT / 'tools' / 'site')!r})\nimport update\nfrom barrel.config import get_settings\nimport barrel.store.raw, barrel.connectors.eia_api\n"
            "wanted = update.public_series(get_settings())\nprint(len(wanted), sorted(set(wanted.values())))\nfrom barrel.core.calendar import wpsr_release, psm_release")
    done = subprocess.run([sys.executable, "-X", "utf8", "-c", code], capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    assert done.stdout.endswith("['monthly', 'prices', 'retail', 'weekly']\n") and int(done.stdout.split()[0]) > 11_000
