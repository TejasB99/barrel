"""Refreshing data must be safe: a failed refresh never damages the last valid dataset."""

from __future__ import annotations

import dataclasses
import hashlib
import json
import threading
import time
import zipfile
from pathlib import Path

import httpx
import numpy as np
import pandas as pd
import pytest

from barrel.analytics import sources
from barrel.config import Settings
from barrel.connectors import eia_bulk
from barrel.connectors.eia_bulk import SeriesMeta
from barrel.ingest import build, checks
from barrel.ingest.build import Stage, build_lock, due_stages, run
from barrel.ingest.normalize import MapRow, build_tables, load_map
from barrel.store.curated import KEEP_VERSIONS, BuildRejected, CuratedStore, DatasetBuild, NoCuratedData
from barrel.store.raw import NotPublished, RawStore, SourceUnavailable

SECRET = "not-a-real-key"
URL = "https://example.test/file"


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(data_dir=tmp_path, host="127.0.0.1", port=0, eia_api_key=SECRET, offline=False)


# --- downloads ----------------------------------------------------------------

def raw_store(settings: Settings, *replies) -> tuple[RawStore, list[httpx.Request]]:
    """A store whose source answers with each reply in turn. A reply is a Response or an exception."""
    queue, seen = list(replies), []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        reply = queue.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    return RawStore(settings, httpx.Client(transport=httpx.MockTransport(answer))), seen


def test_a_passing_fault_is_tried_again(settings, monkeypatch):
    monkeypatch.setattr("barrel.store.raw.RETRY_WAITS", (0, 0))
    raw, seen = raw_store(settings, httpx.ConnectError("dropped"), httpx.Response(503), httpx.Response(200, content=b"data"))
    got = raw.fetch("src", "f.bin", URL)
    assert got.path.read_bytes() == b"data" and not got.stale and len(seen) == 3


def test_a_refusal_is_not_tried_again(settings, monkeypatch):
    monkeypatch.setattr("barrel.store.raw.RETRY_WAITS", (0, 0))
    raw, seen = raw_store(settings, httpx.Response(403), httpx.Response(200, content=b"data"))
    with pytest.raises(SourceUnavailable):
        raw.fetch("src", "f.bin", URL)
    assert len(seen) == 1


@pytest.mark.parametrize("failure", [
    httpx.Response(500),
    httpx.Response(403, text="blocked"),
    httpx.Response(200, content=b""),
    httpx.ConnectError("no network"),
    httpx.ReadTimeout("too slow"),
])
def test_failed_download_keeps_the_last_copy_and_says_so(settings, failure):
    store, _ = raw_store(settings, httpx.Response(200, content=b"good"), failure)
    first = store.fetch("src", "f.bin", URL)
    second = store.fetch("src", "f.bin", URL)
    assert not first.stale
    assert second.stale and second.error
    assert second.path.read_bytes() == b"good"
    assert second.retrieved_at == first.retrieved_at
    # The next process must see the same warning, not a clean record.
    assert RawStore(settings).cached("src", "f.bin").stale


def test_unusable_content_never_replaces_a_good_file(settings):
    def must_be_good(data: bytes) -> None:
        if data != b"good":
            raise ValueError("not a data file")

    store, _ = raw_store(settings, httpx.Response(200, content=b"good"), httpx.Response(200, content=b"<html>error page</html>"))
    store.fetch("src", "f.bin", URL, check=must_be_good)
    again = store.fetch("src", "f.bin", URL, check=must_be_good)
    assert again.stale and "not a data file" in again.error
    assert again.path.read_bytes() == b"good"


def test_first_download_failure_is_reported_not_invented(settings):
    store, _ = raw_store(settings, httpx.Response(503))
    with pytest.raises(SourceUnavailable):
        store.fetch("src", "f.bin", URL)
    assert store.cached("src", "f.bin") is None


def test_a_file_that_is_not_out_yet_is_no_failure(settings, caplog):
    def no_rows(data: bytes) -> None:
        raise NotPublished("the table for the new year is empty")

    store, _ = raw_store(settings, httpx.Response(404), httpx.Response(200, content=b"empty table"), httpx.Response(503))
    with pytest.raises(NotPublished):
        store.fetch("src", "new.bin", URL, may_be_missing=True)
    with pytest.raises(NotPublished):
        store.fetch("src", "new.bin", URL, check=no_rows)
    assert not [r for r in caplog.records if r.levelname == "WARNING"]
    with pytest.raises(SourceUnavailable) as fault:         # a broken server still is a failure
        store.fetch("src", "new.bin", URL, may_be_missing=True)
    assert not isinstance(fault.value, NotPublished) and "Refresh failed for src/new.bin" in caplog.text


def test_unchanged_file_is_confirmed_without_a_new_download(settings):
    """EIA's server looks only at the date, others only at the etag. So both go along."""
    store, seen = raw_store(settings, httpx.Response(200, content=b"good", headers={"etag": '"1"', "last-modified": "Tue, 08 Dec 2026 20:44:03 GMT"}), httpx.Response(304))
    first = store.fetch("src", "f.bin", URL)
    second = store.fetch("src", "f.bin", URL)
    assert seen[1].headers["if-none-match"] == '"1"' and seen[1].headers["if-modified-since"] == "Tue, 08 Dec 2026 20:44:03 GMT"
    assert not second.stale and not second.changed
    assert second.sha256 == first.sha256


def test_a_look_at_a_source_stores_nothing(settings):
    """The daily update of the public site asks first and downloads later."""
    store, seen = raw_store(settings, httpx.Response(304), httpx.Response(200, content=b"new"), httpx.Response(500))
    assert store.newer(URL, '"1"', "Tue, 08 Dec 2026 20:44:03 GMT") is None and store.newer(URL) == b"new"
    assert seen[0].headers["if-modified-since"] == "Tue, 08 Dec 2026 20:44:03 GMT" and "if-none-match" not in seen[1].headers
    with pytest.raises(httpx.HTTPStatusError):
        store.newer(URL)
    assert store.cached("src", "f.bin") is None and not settings.raw_dir.exists()


def test_the_list_of_downloads_can_be_read_while_another_thread_replaces_it(settings, monkeypatch):
    """Windows refuses to open a file for a moment while a newer one takes its place."""
    store, _ = raw_store(settings, httpx.Response(200, content=b"good"))
    store.fetch("src", "f.bin", URL)
    refusals, read = [1, 2, 3], Path.read_bytes

    def busy(path):
        if path.name == "_manifest.json" and refusals:
            refusals.pop()
            raise PermissionError(13, "Permission denied")
        return read(path)

    monkeypatch.setattr(Path, "read_bytes", busy)
    assert store.cached("src", "f.bin").url == URL and not refusals


def test_recovery_clears_the_stale_mark(settings):
    store, _ = raw_store(settings, httpx.Response(200, content=b"one"), httpx.Response(500), httpx.Response(200, content=b"two"))
    for _ in range(2):
        store.fetch("src", "f.bin", URL)
    latest = store.fetch("src", "f.bin", URL)
    assert latest.changed and not latest.stale and latest.error is None
    assert latest.path.read_bytes() == b"two"


def test_offline_mode_makes_no_request(settings):
    online, _ = raw_store(settings, httpx.Response(200, content=b"good"))
    online.fetch("src", "f.bin", URL)
    offline, seen = raw_store(dataclasses.replace(settings, offline=True))
    assert offline.fetch("src", "f.bin", URL).path.read_bytes() == b"good"
    with pytest.raises(SourceUnavailable):
        offline.fetch("src", "other.bin", URL)
    assert not seen


def test_api_key_is_sent_but_never_stored(settings, tmp_path, caplog):
    leaky = httpx.ConnectError(f"cannot reach {URL}?api_key={SECRET}")
    store, seen = raw_store(settings, httpx.Response(200, content=b"good"), leaky)
    for _ in range(2):
        store.fetch("src", "f.bin", URL, secret_params={"api_key": SECRET})
    assert seen[0].url.params["api_key"] == SECRET
    written = b"".join(p.read_bytes() for p in tmp_path.rglob("*") if p.is_file())
    assert SECRET.encode() not in written
    assert SECRET not in caplog.text


# --- publishing a dataset -------------------------------------------------------

STATE: dict = {}


def main_stage(ctx):
    """Behaves as STATE says: writes good data, fails validation, or crashes after writing."""
    ctx.build.write("main", pd.DataFrame({"x": [STATE["value"]]}))
    ctx.build.check("main has rows", True, f"value {STATE['value']}")
    if STATE["mode"] == "invalid":
        ctx.build.check("balances close", False, "residual of 900 kb/d")
    if STATE["mode"] == "crash":
        raise RuntimeError(f"disk full while calling {URL}?api_key={SECRET}")


def side_stage(ctx):
    """An optional source with two tables that belong together."""
    if STATE["side"] == "crash":
        raise SourceUnavailable("weather service is down")
    ctx.build.write("side", pd.DataFrame({"y": [STATE["value"]]}))
    if STATE["side"] == "half":
        raise ValueError("second file is unreadable")
    ctx.build.write("side_detail", pd.DataFrame({"y": [STATE["value"]]}))
    ctx.build.check("side is complete", STATE["side"] != "invalid", f"value {STATE['value']}")


STAGES = [
    Stage("main", f"{__name__}:main_stage", ("main",), required=True),
    Stage("side", f"{__name__}:side_stage", ("side", "side_detail")),
]


@pytest.fixture
def refresh(settings):
    def go(value: int, mode: str = "good", side: str = "good", **kwargs) -> str:
        STATE.update(value=value, mode=mode, side=side)
        return run(settings, stages=STAGES, **kwargs)

    return go


def snapshot(store: CuratedStore) -> dict[str, bytes]:
    folder = store.folder()
    return {p.name: p.read_bytes() for p in folder.iterdir()}


@pytest.mark.parametrize(("mode", "error"), [("invalid", BuildRejected), ("crash", RuntimeError)])
def test_failed_refresh_preserves_the_last_valid_dataset(settings, refresh, mode, error):
    """Whatever goes wrong during a refresh, the version that was live before stays live and unchanged."""
    version = refresh(1)
    store = CuratedStore(settings)
    before = snapshot(store)
    with pytest.raises(error):
        refresh(2, mode=mode)
    assert store.current_version() == version
    assert snapshot(store) == before
    assert store.read("main").x.tolist() == [1]
    assert not list(store.root.glob(".staging-*")), "a failed build left files behind"
    assert store.versions() == [version]


def test_rejected_build_explains_itself(settings, refresh):
    refresh(1)
    with pytest.raises(BuildRejected, match=r"balances close \(residual of 900 kb/d\)"):
        refresh(2, mode="invalid")
    saved = json.loads((settings.curated_dir / "last_failed_build.json").read_text(encoding="utf-8"))
    assert [c["detail"] for c in saved["checks"] if not c["ok"]] == ["residual of 900 kb/d"]


def test_good_refresh_goes_live_as_a_whole(settings, refresh):
    first = refresh(1)
    second = refresh(2)
    store = CuratedStore(settings)
    assert second != first and store.current_version() == second
    assert store.read("main").x.tolist() == [2] and store.read("side").y.tolist() == [2]
    assert store.read("main", first).x.tolist() == [1], "the earlier version stays readable"


@pytest.mark.parametrize(("side", "reason"), [
    ("crash", "weather service is down"), ("half", "second file is unreadable"), ("invalid", "side is complete")])
def test_failed_optional_source_keeps_all_its_previous_tables(settings, refresh, side, reason):
    """New petroleum data still goes live, and the failed source never mixes old and new tables."""
    refresh(1)
    refresh(2, side=side)
    store = CuratedStore(settings)
    assert store.read("main").x.tolist() == [2]
    assert store.read("side").y.tolist() == store.read("side_detail").y.tolist() == [1]
    report = store.report()
    assert report["stages"]["side"]["ok"] is False
    assert report["stages"]["side"]["kept_previous"] == ["side", "side_detail"]
    assert any(reason in w for w in report["warnings"])
    assert [c["detail"] for c in report["checks"]] == ["value 2", "value 1"], "each check describes the table published"


def test_each_step_of_a_refresh_leaves_a_line_in_the_log(settings, refresh):
    """What ran, how long it took and how it ended. An error text goes through the same filter as on screen, so it holds no key."""
    refresh(1)
    refresh(2, side="crash")
    with pytest.raises(RuntimeError):
        refresh(3, mode="crash")
    lines = [json.loads(x) for x in (settings.logs_dir / "refresh.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [(x["name"], x["result"]) for x in lines] == [("refresh main", "ok"), ("refresh side", "ok"), ("refresh main", "ok"), ("refresh side", "failed"), ("refresh main", "failed")]
    assert "weather service is down" in lines[3]["error"] and "disk full" in lines[4]["error"] and SECRET not in json.dumps(lines)
    assert all(x["ms"] >= 0 and x["time"].endswith("+00:00") for x in lines)


def test_a_failed_source_is_called_by_its_name():
    """The top bar shows this line to a trader."""
    assert set(build.NAMES) == {s.id for s in build.STAGES}
    steo = next(s for s in build.STAGES if s.id == "eia_steo")
    said = build._failure(steo, {"error": "BuildRejected: failed checks: outlook has no missing month (1 of 41)", "kept_previous": ["steo_obs"]})
    assert said == "EIA Short-Term Energy Outlook: failed checks: outlook has no missing month (1 of 41). Kept the previous steo_obs."


def test_optional_source_that_never_worked_leaves_no_table(settings, refresh):
    refresh(1, side="half")
    store = CuratedStore(settings)
    assert not store.has("side") and not store.has("side_detail")
    assert any("No earlier copy exists" in w for w in store.report()["warnings"])


def test_partial_refresh_copies_the_other_tables_unchanged(settings, refresh):
    refresh(1)
    refresh(2, only=["side"])
    store = CuratedStore(settings)
    assert store.read("main").x.tolist() == [1]
    assert store.read("side").y.tolist() == [2]
    report = store.report()
    assert [c["detail"] for c in report["checks"]] == ["value 1", "value 2"]
    assert all(s["ok"] for s in report["stages"].values())


def test_a_partial_refresh_repeats_what_failed_before(settings, refresh):
    """The other tables stay as old as they were, so the warning about them stays too."""
    refresh(1)
    refresh(2, side="crash")
    refresh(3, only=["main"])
    report = CuratedStore(settings).report()
    assert [w for w in report["warnings"] if "weather service is down" in w and "Kept the previous side, side_detail" in w]


def test_partial_refresh_needs_a_first_full_one(refresh):
    with pytest.raises(NoCuratedData):
        refresh(1, only=["side"])


def test_daily_sources_come_due_after_their_limit(settings, refresh):
    refresh(1)
    daily = [Stage("optional", "x:y", ("t",), max_age_hours=20), Stage("weekly", "x:y", ("t",))]
    report = CuratedStore(settings).folder() / "build_report.json"
    for hours, expected in ((1, []), (30, ["optional"])):
        data = json.loads(report.read_text(encoding="utf-8"))
        at = pd.Timestamp.now(tz="UTC") - pd.Timedelta(hours=hours)
        data["stages"] = {"optional": {"ok": True, "refreshed_at": at.isoformat()}, "weekly": {"ok": True}}
        report.write_text(json.dumps(data), encoding="utf-8")
        assert due_stages(settings, daily) == expected
    assert due_stages(dataclasses.replace(settings, offline=True), daily) == []


MAIN, SIDE = {"main"}, {"side", "side_detail"}


@pytest.mark.parametrize(("arguments", "side", "renewed"), [
    (["--force"], "good", [MAIN | SIDE]), (["--force"], "crash", [MAIN]), (["--force", "--no-models"], "good", []),
    (["--only", "side"], "good", [SIDE]), ([], "good", [SIDE])])         # without arguments, only the daily source is due
def test_every_refresh_names_its_new_tables_to_the_models(settings, refresh, monkeypatch, arguments, side, renewed):
    """Weather alone can change an estimate, so a refresh of one source counts too."""
    told = []
    refresh(1)
    STATE.update(value=2, side=side)
    for name, value in {"get_settings": lambda: settings, "STAGES": STAGES, "is_current": lambda _: True, "due_stages": lambda _: ["side"],
                        "after_refresh": lambda tables: told.append(tables) or True}.items():
        monkeypatch.setattr(build, name, value)
    assert build.main(arguments) == (build.PARTLY if side == "crash" else build.DONE)
    assert told == renewed


@pytest.mark.parametrize(("mode", "side", "models", "code", "words"), [
    ("good", "good", True, 0, "Live dataset"), ("good", "crash", True, 2, "weather service is down"), ("good", "good", False, 2, "something failed"),
    ("invalid", "good", True, 1, "balances close"), ("crash", "good", True, 1, "previous dataset is still in use")])
def test_the_exit_code_says_how_the_refresh_ended(settings, refresh, monkeypatch, capsys, mode, side, models, code, words):
    """A scheduler sees only this number: 0, all done. 1, no new dataset. 2, the dataset is live, but something failed."""
    first = refresh(1)
    STATE.update(value=2, mode=mode, side=side)
    for name, value in {"get_settings": lambda: settings, "STAGES": STAGES, "after_refresh": lambda _: models}.items():
        monkeypatch.setattr(build, name, value)
    assert build.main(["--force"]) == code
    said = capsys.readouterr()
    assert words in said.out + said.err and SECRET not in said.out + said.err
    assert (CuratedStore(settings).current_version() == first) is (code == 1)


@pytest.mark.parametrize("arguments", [[], ["--no-models"]])
def test_a_refresh_without_news_still_repeats_a_step_that_failed(settings, refresh, monkeypatch, arguments):
    told = []
    refresh(1)
    for name, value in {"get_settings": lambda: settings, "is_current": lambda _: True, "due_stages": lambda _: [], "after_refresh": lambda tables: told.append(tables)}.items():
        monkeypatch.setattr(build, name, value)
    assert build.main(arguments) == (build.DONE if arguments else build.PARTLY)
    assert told == ([] if arguments else [set()]), "no table is new, so only a step that failed before may run"


def test_a_wrong_argument_does_not_look_like_a_live_dataset():
    assert build.main(["--typo"]) == 1


# --- sources that cannot be reached -----------------------------------------------

EIA, TREASURY = "EIA petroleum bulk file", "Treasury bill rates"


def eia_stage(ctx):
    ctx.used(*(eia_bulk.download(ctx.raw, which) for which in ("PET", "STEO")))
    ctx.build.write("main", pd.DataFrame({"x": [1]}))
    ctx.build.report["series_map_sha256"] = STATE["map"]


def rates_stage(ctx):
    ctx.used(ctx.raw.fetch("us_treasury", "rates.csv", "https://example.test/rates.csv"))
    ctx.build.write("rates", pd.DataFrame({"x": [1]}))


@pytest.fixture
def world(settings, monkeypatch, capsys):
    """BARREL's refresh against a web that may be down. ``go`` runs the command and returns its exit code and its words."""
    settings = dataclasses.replace(settings, eia_api_key=None)
    settings.reference_dir.mkdir(parents=True)
    (settings.reference_dir / "eia_series_map.csv").write_text("the map", encoding="utf-8")
    (settings.reference_dir / "dataset_registry.json").write_text(json.dumps({"datasets": [
        {"id": "eia_pet", "name": EIA, "url": "https://example.test", "raw_source": "eia_bulk/PET.zip"},
        {"id": "rates", "name": TREASURY, "url": "https://example.test", "raw_source": "us_treasury"}]}), encoding="utf-8")
    STATE["map"] = hashlib.sha256(b"the map").hexdigest()
    asked: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[-1]
        asked.append(name)
        if name in STATE["down"]:
            raise httpx.ConnectError("no route to the server")
        return httpx.Response(200, content=name.encode())

    stages = [Stage("eia_petroleum", f"{__name__}:eia_stage", ("main",), required=True), Stage("rates", f"{__name__}:rates_stage", ("rates",), max_age_hours=0)]
    for name, value in {"STAGES": stages, "after_refresh": lambda _: True, "RawStore": lambda s: RawStore(s, httpx.Client(transport=httpx.MockTransport(answer)))}.items():
        monkeypatch.setattr(build, name, value)
    monkeypatch.setattr(eia_bulk, "download", lambda raw, which: raw.fetch("eia_bulk", f"{which}.zip", f"https://example.test/{which}.zip"))

    def go(*arguments: str, down: tuple[str, ...] = (), daily: float = 0, offline: bool = False) -> tuple[int, str]:
        STATE["down"] = down
        stages[1] = dataclasses.replace(stages[1], max_age_hours=daily)
        monkeypatch.setattr(build, "get_settings", lambda: dataclasses.replace(settings, offline=offline))
        code, said = build.main(list(arguments)), capsys.readouterr()
        return code, said.out + said.err

    go.settings, go.asked = settings, asked
    go.unchecked = lambda: sources.unchecked(settings, CuratedStore(settings).report())
    return go


def test_a_refresh_that_reaches_every_source_reports_no_problem(world):
    assert world()[0] == 0
    code, said = world(daily=20)
    assert code == 0 and "No newer data found" in said and "FAILED" not in said and world.unchecked() == []


def test_a_refresh_that_cannot_reach_eia_says_so_and_since_when_the_copy_is_in_use(world):
    """The checksums still match, so this used to end with "Already up to date" and exit code 0."""
    world()
    entry = json.loads((world.settings.raw_dir / "eia_bulk" / "_manifest.json").read_text(encoding="utf-8"))
    entry["PET.zip"] |= {"retrieved_at": "2026-12-24T16:00:00+00:00", "checked_at": "2026-12-28T16:00:00+00:00"}
    (world.settings.raw_dir / "eia_bulk" / "_manifest.json").write_text(json.dumps(entry), encoding="utf-8")
    before = CuratedStore(world.settings).current_version()
    code, said = world(down=("PET.zip",), daily=20)
    expected = f"{EIA}: the last refresh could not check this source. BARREL uses the copy from 24 Dec 2026, which was still the newest on 28 Dec 2026."
    assert code == 2 and f"FAILED {expected}" in said
    assert CuratedStore(world.settings).current_version() == before and world.unchecked() == [expected]
    assert world(daily=20)[0] == 0 and world.unchecked() == [], "the next refresh that reaches EIA clears the mark"


def test_a_secondary_source_that_cannot_be_reached_is_named(world):
    code, said = world(down=("rates.csv",))
    assert code == 2 and "No earlier copy exists" in said, "the very first download failed"
    assert world()[0] == 0
    code, said = world(down=("rates.csv",))
    assert code == 2 and f"FAILED {TREASURY}: the last refresh could not check this source" in said and EIA not in said


@pytest.mark.parametrize("daily", [20, None])
def test_the_next_refresh_asks_again_for_a_source_that_it_could_not_check(world, daily):
    """The top bar says "Refresh the data to try again". Neither the age limit of a daily source nor the lack of one may stand in the way."""
    world(daily=daily)
    assert world("--force", down=("rates.csv",), daily=daily)[0] == 2
    assert world(down=("rates.csv",), daily=daily)[0] == 2, "still down"
    before = len(world.asked)
    code, said = world(daily=daily)
    assert "rates.csv" in world.asked[before:] and code == 0 and "FAILED" not in said and world.unchecked() == []
    before = len(world.asked)
    assert world(daily=daily)[0] == 0 and "rates.csv" not in world.asked[before:], "once it has answered, there is nothing to repeat"


def test_offline_rebuilds_from_the_files_on_disk(world):
    """The mark of an earlier failure is no news for somebody who asked for no download."""
    world()
    world(down=("PET.zip",), daily=20)
    before, asked = CuratedStore(world.settings).current_version(), len(world.asked)
    code, said = world("--offline")
    assert code == 0 and "did not look for newer data" in said and CuratedStore(world.settings).current_version() > before
    code, said = world(offline=True)            # BARREL_OFFLINE=1, without a word about a rebuild
    assert code == 0 and "No newer data found" in said and "did not look for newer data" in said
    assert len(world.asked) == asked, "no request left the computer"


def test_unknown_stage_is_refused(refresh):
    with pytest.raises(ValueError, match="Unknown stage"):
        refresh(1, only=["typo"])


def test_leftovers_of_a_killed_build_are_removed(settings, refresh):
    refresh(1)
    dead = settings.curated_dir / ".staging-v20200101T000000Z"
    dead.mkdir()
    (dead / "main.parquet").write_bytes(b"half a file")
    refresh(2)
    assert not dead.exists()


def test_a_version_without_a_pointer_is_never_served(settings, refresh):
    """A crash between the two last steps of publishing leaves the old dataset live."""
    version = refresh(1)
    (settings.curated_dir / "v29990101T000000Z").mkdir()
    assert CuratedStore(settings).current_version() == version


def test_old_versions_are_pruned(settings, refresh):
    versions = [refresh(i) for i in range(KEEP_VERSIONS + 2)]
    store = CuratedStore(settings)
    assert store.versions() == versions[-KEEP_VERSIONS:]
    assert store.current_version() == versions[-1]


def test_only_one_refresh_runs_at_a_time(settings):
    with build_lock(settings):
        with pytest.raises(TimeoutError, match="still running"):
            with build_lock(settings, wait=0):
                pass
    with build_lock(settings, wait=0):
        pass   # free again


def test_publishing_waits_for_a_reader_to_finish(settings, refresh):
    """Windows will not replace a file that is open. A short read must not fail the refresh."""
    refresh(1)
    pointer = settings.curated_dir / "CURRENT"

    def read_slowly():
        with pointer.open("rb"):
            opened.set()
            time.sleep(0.6)

    opened = threading.Event()
    reader = threading.Thread(target=read_slowly)
    reader.start()
    opened.wait()
    version = refresh(2)
    reader.join()
    assert CuratedStore(settings).current_version() == version


# --- reading EIA's bulk file ----------------------------------------------------

@pytest.fixture
def bulk_file(tmp_path):
    def series(sid, freq, data, units="MBBL"):
        return json.dumps({"series_id": sid, "name": sid, "units": "Thousand Barrels", "unitsshort": units, "f": freq,
                           "start": "", "end": "", "last_updated": "2026-12-23T11:00:00-05:00", "data": data},
                          separators=(",", ":"))

    lines = [
        series("PET.W1.W", "W", [["20261218", 110], ["20261211", None], ["20261204", 0], ["20261127", "W"], ["20261120", "NA"]]),
        series("PET.M1.M", "M", [["202602", "12.5"], ["202601", 11]]),
        series("PET.UNUSED.A", "A", [["2025", 1]]),
        '{"category_id":"1","name":"a category, not a series"}',
    ]
    path = tmp_path / "PET.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("PET.txt", "\n".join(lines))
    return path


def test_missing_values_stay_missing_and_zero_stays_zero(bulk_file):
    obs, _ = eia_bulk.read_series(bulk_file, {"PET.W1.W"})
    by_day = obs.set_index("period")
    assert by_day.value["2026-12-04"] == 0
    assert np.isnan(by_day.value[["2026-12-11", "2026-11-27", "2026-11-20"]]).all()
    assert by_day.flag["2026-11-27"] == "W", "a withheld value keeps EIA's own mark"
    assert by_day.flag["2026-12-04"] == ""


def test_bulk_series_come_back_oldest_first_with_period_ends(bulk_file):
    obs, meta = eia_bulk.read_series(bulk_file, {"PET.W1.W", "PET.M1.M", "PET.NOT_THERE.M"})
    assert set(meta) == {"PET.W1.W", "PET.M1.M"}, "an absent series is reported by its absence"
    for _, part in obs.groupby("source_series_id"):
        assert part.period.is_monotonic_increasing
    monthly = obs[obs.source_series_id == "PET.M1.M"]
    assert monthly.period.dt.strftime("%Y-%m-%d").tolist() == ["2026-01-31", "2026-02-28"]
    assert monthly.value.tolist() == [11.0, 12.5]


def test_a_web_page_is_not_accepted_as_a_bulk_file(settings):
    store, _ = raw_store(settings, httpx.Response(200, text="<html>Service unavailable</html>"))
    with pytest.raises(SourceUnavailable):
        eia_bulk.download(store)


# --- the weekly copy that the forecast ledger reads -------------------------------

@pytest.fixture
def refresh_petroleum(settings, bulk_file, monkeypatch):
    """The real petroleum stage on a small file. The test decides whether the critical checks pass."""
    for folder in (settings.raw_dir / eia_bulk.SOURCE, settings.reference_dir):
        folder.mkdir(parents=True)
    bulk_file.rename(settings.raw_dir / eia_bulk.SOURCE / "PET.zip")
    (settings.reference_dir / "eia_series_map.csv").write_text(
        "freq,component,product,region,partner,series_id,units,end,name\n"
        "W,stocks_end,DISTILLATE,US,,PET.W1.W,MBBL,20261218,PET.W1.W\nM,exports_to,DISTILLATE,US,CANADA,PET.M1.M,MBBL,202602,PET.M1.M\n", encoding="utf-8")
    stages = [Stage("eia_petroleum", "barrel.ingest.build:ingest_eia_petroleum", ("series", "obs", "trade_series", "trade_obs"), required=True)]

    def go(valid: bool) -> str:
        monkeypatch.setattr(checks, "run", lambda dataset, *_: dataset.check("the figures make sense", valid))
        return run(dataclasses.replace(settings, offline=True), stages=stages)

    return go


def test_a_rejected_build_leaves_no_weekly_copy(settings, refresh_petroleum):
    """The ledger takes the earliest copy as EIA's first figure, so a wrong one would stand there for good."""
    saved = lambda: [p.name for p in settings.vintages_dir.glob("*")]
    with pytest.raises(BuildRejected):
        refresh_petroleum(valid=False)
    assert saved() == []
    refresh_petroleum(valid=True)
    refresh_petroleum(valid=True)           # the same file again adds nothing
    assert len(saved()) == 1 and saved()[0].startswith("weekly_20261218_")
    copy = pd.read_parquet(settings.vintages_dir / saved()[0])
    assert set(copy.key) == {"W.stocks_end.DISTILLATE.US"} and copy.set_index("period").native["2026-12-18"] == 110


def test_a_weekly_copy_that_cannot_be_saved_does_not_undo_the_refresh(settings, refresh_petroleum, monkeypatch, caplog):
    def full(*_):
        raise OSError("no space left")

    monkeypatch.setattr(build, "_save_new", full)
    version = refresh_petroleum(valid=True)
    assert CuratedStore(settings).current_version() == version and "no space left" in caplog.text
    assert "no space left" in CuratedStore(settings).report()["warnings"][0], "the refresh and the Data screen read it here"


# --- series that vanish or change unit ---------------------------------------------

STOCKS = MapRow("W", "stocks_end", "DISTILLATE", "US", "", "PET.WDISTUS1.W", "MBBL", "Distillate stocks")
RETAIL = [MapRow("W", "price_retail", "ULSD", f"R{i}", "", f"PET.RETAIL{i}.W", "$/GAL", "Retail price") for i in range(99)]
TRADE = [MapRow("M", "imports_from", "DISTILLATE", "US", f"C{i}", f"PET.FROM{i}.M", "MBBL", "Imports") for i in range(100)]


def verdict(rows: list[MapRow], gone: list[MapRow], unit: str | None = None) -> tuple[dict, dict]:
    """What the two checks say after ``gone`` left EIA's file, or came in another unit: the one that stops a build, and the one that warns."""
    meta = {r.series_id: SeriesMeta(r.series_id, r.name, unit if r in gone else r.units, r.freq, "", "", 1, "") for r in rows if unit or r not in gone}
    obs = pd.DataFrame({"source_series_id": list(meta), "period": pd.Timestamp("2026-11-30"), "value": 1.0, "flag": ""})
    series, _, drift = build_tables(rows, obs, meta)
    dataset = DatasetBuild(None, "test")
    checks.published(dataset, "mapped series still published", series, drift)
    stop, warn = dataset.report["checks"]
    assert (stop["critical"], warn["critical"]) == (True, False), "the severity belongs to the rule, whatever the result"
    return stop, warn


@pytest.mark.parametrize(("unit", "reason"), [(None, "missing from source"), ("MBBL/D", "units changed: MBBL -> MBBL/D")])
def test_the_loss_of_one_needed_series_stops_the_build(unit, reason):
    """One of a hundred is far below the general limit, but a balance and a forecast rest on this one."""
    found, _ = verdict([STOCKS, *RETAIL], [STOCKS], unit)
    assert not found["ok"] and f"W.stocks_end.DISTILLATE.US (PET.WDISTUS1.W, {reason})" in found["detail"]


@pytest.mark.parametrize(("rows", "lost", "stops"), [
    (RETAIL, RETAIL[:1], False), (RETAIL, RETAIL[:3], True), (TRADE, TRADE[:1], False), (TRADE, TRADE[:3], True),
    ([dataclasses.replace(STOCKS, ended=True), *RETAIL], [dataclasses.replace(STOCKS, ended=True)], False)])          # history only
def test_any_other_loss_is_named_and_stops_the_build_above_two_percent(rows, lost, stops):
    stop, warn = verdict(rows, lost)
    assert stop["ok"] is not stops and not warn["ok"]
    assert all(r.series_id in warn["detail"] for r in lost)
    assert all(c["ok"] for c in verdict(rows, []))


@pytest.mark.parametrize(("short", "stops"), [(0, False), (1, False), (3, True)])
def test_a_series_that_lost_its_newest_figure_is_named(short, stops):
    """EIA can take one figure back, so that only warns. More than one series in a hundred means a damaged file."""
    keys = [*(f"W.price_retail.ULSD.R{i}" for i in range(199)), "W.stocks_end.DISTILLATE.P1"]
    last = pd.DataFrame({"key": keys, "component": [k.split(".")[1] for k in keys], "end": pd.Timestamp("2026-12-18")})
    now, dataset = last.assign(end=[*last.end[: 200 - short], *[pd.Timestamp("2026-12-11")] * short]), DatasetBuild(None, "test")
    checks.reach(dataset, "series end as late as before", now, last)
    stop, warn = dataset.report["checks"]
    assert (stop["critical"], stop["ok"], warn["critical"], warn["ok"]) == (True, not stops, False, not short)
    assert warn["detail"].startswith(f"{short} of 200 end earlier than before" + (": W.stocks_end.DISTILLATE.P1 (now 2026-12-11, before 2026-12-18)" if short else "")), "a needed series comes first"


def test_a_reference_figure_that_is_missing_does_not_count_as_a_match(tmp_path):
    file, week = tmp_path / "figures.json", "2026-12-18"
    file.write_text(json.dumps({"observations": [{"key": k, "period": week, "value": 10_000.0} for k in ("same", "revised", "wrong", "missing")]}), encoding="utf-8")
    obs = pd.DataFrame({"key": ["same", "revised", "wrong"], "period": pd.Timestamp(week), "native": [10_000.0, 10_150.0, 12_000.0]})
    dataset = DatasetBuild(None, "test")
    checks.reproduced(dataset, obs, file)
    [found] = dataset.report["checks"]
    assert not found["ok"] and not found["critical"] and found["detail"].startswith("2 of 4 match")


# --- EIA's monthly outlook -----------------------------------------------------------

def edition(end: str = "2027-12", **changed) -> pd.DataFrame:
    """A small outlook with every series that BARREL shows. ``changed`` maps a code to a function of its table, or None to leave it out."""
    months, parts = pd.date_range("2015-01-31", pd.Period(end).end_time.normalize(), freq="ME"), []
    for i, series in enumerate(sorted(checks.outlook_series())):
        table = pd.DataFrame({"source_series_id": series, "period": months, "value": 5 + i + np.sin(np.arange(len(months))), "flag": ""})
        change = changed.get(series.split(".")[1], lambda t: t)
        parts += [change(table)] if change else []
    return pd.concat(parts, ignore_index=True)


@pytest.mark.parametrize(("change", "check"), [
    (None, "outlook has every series that BARREL shows"),
    (lambda t: t.drop(t.index[40]), "outlook has no missing month"),
    (lambda t: t.assign(value=t.value.where(t.index != 40)), "outlook has no missing month"),
    (lambda t: t[t.period < "2026-12-31"], "outlook did not shrink"),
    (lambda t: t.assign(value=t.value * 1000), "outlook values are plausible"),
    (lambda t: t.assign(value=0.0), "outlook values are plausible")])
def test_a_damaged_outlook_stops_its_stage(change, check):
    """One series of 41 is enough: a forecast and a map layer show it."""
    dataset = DatasetBuild(None, "test")
    checks.outlook(dataset, edition(COPRPUS=change), edition())
    assert [c["name"] for c in dataset.failures] == [check] and "STEO.COPRPUS.M" in dataset.failures[0]["detail"]


def test_an_outlook_that_lost_its_early_years_stops_its_stage():
    whole, dataset = edition(), DatasetBuild(None, "test")
    checks.outlook(dataset, whole[whole.period >= "2017"], whole)
    assert [c["name"] for c in dataset.failures] == ["outlook did not shrink"]


def test_a_normal_new_outlook_passes_and_a_redefined_series_only_warns():
    last = edition(end="2026-12")
    for new, warned in ((edition(COPRPUS=lambda t: t.assign(value=t.value * 1.01)), []), (edition(COUNPUS=lambda t: t.assign(value=t.value + 1.5)), ["outlook repeats the history of the last edition"])):
        dataset = DatasetBuild(None, "test")
        checks.outlook(dataset, new, last)
        assert not dataset.failures and [c["name"] for c in dataset.report["checks"] if not c["ok"]] == warned
    first = DatasetBuild(None, "test")
    checks.outlook(first, edition(), None)              # nothing to compare with yet
    assert not first.failures and len(first.report["checks"]) == 2


def test_the_map_knows_which_series_have_ended():
    from barrel.config import get_settings

    ended = {r.key: r.ended for r in load_map(get_settings().reference_dir / "eia_series_map.csv")}
    assert ended["D.price_future_1.WTI.NYMEX"] and not ended["W.stocks_end.DISTILLATE.US"] and not ended["M.imports.CRUDE.US"]


def test_the_map_holds_what_eia_publishes_beyond_the_balances():
    """Stocks by state with Alaska and Hawaii, the quality of crude by refining district, premium gasoline, and crude at the lease."""
    from barrel.config import get_settings
    from barrel.connectors.refineries import STATES
    from barrel.core.taxonomy import REFINING_DISTRICTS

    held = {r.key: r.series_id for r in load_map(get_settings().reference_dir / "eia_series_map.csv")}
    assert {k: held[k] for k in ("M.stocks_terminal.DISTILLATE.SAK", "M.stocks_terminal.DISTILLATE.SHI", "M.crude_gravity.CRUDE.P1", "M.crude_sulfur.CRUDE.RD_3B",
                                 "W.price_retail.RETAIL_PREMIUM.US", "M.price_first_purchase.LLS.P3")} == {
        "M.stocks_terminal.DISTILLATE.SAK": "PET.MDISXAK1.M", "M.stocks_terminal.DISTILLATE.SHI": "PET.MDISXHI1.M", "M.crude_gravity.CRUDE.P1": "PET.MCRAPP12.M",
        "M.crude_sulfur.CRUDE.RD_3B": "PET.MCRS13B2.M", "W.price_retail.RETAIL_PREMIUM.US": "PET.EMM_EPMP_PTE_NUS_DPG.W", "M.price_first_purchase.LLS.P3": "PET.F003075773.M"}
    assert all(f"M.stocks_terminal.DISTILLATE.S{code}" in held for code, _ in STATES.values())
    assert all(f"M.{c}.CRUDE.{d}" in held for c in ("crude_gravity", "crude_sulfur") for d in ("US", "P4", "P5", *REFINING_DISTRICTS))
    premium = {k.rsplit(".", 1)[1] for k in held if k.startswith("W.price_retail.RETAIL_PREMIUM.")}
    assert len(premium) == 29 and premium == {k.rsplit(".", 1)[1] for k in held if k.startswith("W.price_retail.RETAIL_REGULAR.")}


def test_everything_behind_a_balance_a_forecast_or_the_map_is_needed():
    from barrel.analytics import balances, fairvalue, flow_data, map_data, pricing
    from barrel.forecasting.targets import TARGETS

    lines = [t.component for table in (balances.MONTHLY, balances.WEEKLY_US, balances.WEEKLY_PADD) for rows in table.values() for row in rows for t in row.terms]
    keys = [*TARGETS, *(key for _, key in map_data.HUBS.values()), *(p.key for p in pricing.PRICES.values()), *(i.key for i in fairvalue.INPUTS.values() if i.key)]
    drawn = ["move_all", *(f"move_{mode}" for mode in flow_data.MODES), "stocks_terminal"]          # a state adds two series for gasoline, so a lost one would make a wrong sum
    assert {*lines, *drawn, *(k.split(".")[1] for k in keys)} <= checks.NEEDED
