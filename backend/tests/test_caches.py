"""What the server remembers: nothing is worked out twice, no store grows without a limit, and nothing of an old dataset stays.

``tools/measure_api.py`` measures the memory itself. These tests keep the causes of its growth from coming back.
"""

from __future__ import annotations

import functools
import gc
import importlib
import inspect
import io
import json
import pkgutil
import time
import weakref
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import pytest
from fastapi import FastAPI, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.testclient import TestClient

import barrel
from barrel.analytics import balances as B
from barrel.analytics import signal_features as F
from barrel.api import main
from barrel.api.deps import answer, memo
from barrel.api.schemas import Model, Number
from barrel.scenario.baseline import once
from barrel.store import repo as store


@pytest.fixture
def small(make_repo):
    return make_repo({("W", "stocks_end", "DISTILLATE", "US"): pd.Series(100.0, index=pd.date_range("2024-01-05", "2026-06-26", freq="7D"))})


class Answer(Model):
    place: str
    value: Number


# --- one calculation for each question ------------------------------------------
def test_people_who_ask_the_same_at_the_same_time_share_one_calculation(small):
    runs = []

    @memo(4)
    def slow(repo, place):
        runs.append(place)
        time.sleep(0.05)
        return object()

    with ThreadPoolExecutor(6) as pool:
        found = list(pool.map(lambda place: slow(small, place), ["P1", "P1", "P1", "P2", "P2", "P1"]))
    assert sorted(runs) == ["P1", "P2"] and len({id(x) for x in found}) == 2
    assert slow(small.view("2025-01-10"), "P1") is not found[0], "another point in time is another question"


def test_a_cache_keeps_the_latest_answers_and_no_refusal(small):
    runs = []

    @memo(2)
    def work(repo, x):
        runs.append(x)
        if x < 0:
            raise ValueError("no such place")
        return x

    for x in (1, 2, 1, 3, 1, 2):            # 3 takes the place of 2, because 1 was asked for more recently
        work(small, x)
    assert runs == [1, 2, 3, 2]
    for _ in range(2):
        with pytest.raises(ValueError):
            work(small, -1)
    assert runs[4:] == [-1, -1] and work(small, 2) == 2 and len(runs) == 6, "a refusal is worked out again, and pushes nothing out"


def test_an_answer_is_kept_as_the_text_that_is_sent(small):
    runs = []

    @answer(4)
    def where(repo, place) -> Answer:
        runs.append(place)
        return Answer(place=place, value=float("nan"))

    first, second = where(small, "P1"), where(small, "P1")
    assert isinstance(first, Response) and first.body == second.body == b'{"place":"P1","value":null}' and runs == ["P1"]
    assert first.media_type == "application/json"


def test_a_long_answer_is_kept_packed_and_everybody_can_read_it(small):
    """A browser gets the file as it is kept, so nobody packs it again. A program that does not know gzip gets the text."""
    app = FastAPI()
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    place = "New York Harbor, " * 400

    @answer(4)
    def where(repo) -> Answer:
        return Answer(place=place, value=1.5)

    app.get("/where")(lambda: where(small))
    client, text = TestClient(app), json.dumps({"place": place, "value": 1.5}, separators=(",", ":")).encode()
    kept = where(small)
    assert kept.body == text and len(kept.file) < len(text) / 10
    browser, program = client.get("/where"), client.get("/where", headers={"Accept-Encoding": "identity"})
    assert browser.content == program.content == text and program.headers["content-length"] == str(len(text))
    assert browser.headers["content-encoding"] == "gzip" and browser.headers["content-length"] == str(len(kept.file)) and "content-encoding" not in program.headers
    assert {r.headers["content-type"] for r in (browser, program)} == {"application/json"} and {r.headers["vary"] for r in (browser, program)} == {"Accept-Encoding"}


@pytest.mark.data
def test_the_pages_of_the_refineries_are_kept_packed(repo):
    """There are 130 refineries. Whoever goes through them would leave 50 MB of small objects behind."""
    client = TestClient(main.create_app())
    plant = client.get("/api/refineries").json()["refineries"][0]["id"]
    for path, kept in ((f"/api/refineries/{plant}", "refineries._detail_kept"), (f"/api/refining/parameters?refinery={plant}", "refining._parameters_kept")):
        assert client.get(path).json()
        found = repo.worked_out(f"barrel.api.routers.{kept}")
        assert found and all(isinstance(x, bytes) and len(x) < 60_000 for x in found.values()), path


# --- limits -----------------------------------------------------------------------
def test_every_cache_has_a_limit():
    """A cache without one grows for as long as the server runs. Only a function without inputs needs none, because it has one result."""
    without = []
    for module in pkgutil.walk_packages(barrel.__path__, "barrel."):
        if module.name.rsplit(".", 1)[-1] in {"__main__"}:
            continue
        for name, x in vars(importlib.import_module(module.name)).items():
            if isinstance(x, functools._lru_cache_wrapper) and x.__module__ == module.name and x.cache_info().maxsize is None and inspect.signature(x).parameters:
                without.append(f"{module.name}.{name}")
    assert not without, "Give these caches a maxsize that suits the weight of a result"


def test_results_for_past_dates_make_room_for_each_other(small):
    for month in range(1, 13):
        view = small.view(f"2025-{month:02d}-20")
        F.cached(view, ("line",), lambda: [month])
        once(view, "kind", (), lambda: [month], keep=3)
    assert len(small.worked_out("signals")) <= F.PAST_VIEWS + 1
    assert [key[0].month for key in small.worked_out("scenario")["kind"]] == [10, 11, 12]


def test_what_is_in_use_stays_while_past_dates_come_and_go(small):
    runs = []
    for month in range(1, 13):
        once(small, "kind", (), lambda: runs.append("now"), keep=3)
        once(small.view(f"2025-{month:02d}-20"), "kind", (), lambda: runs.append(month), keep=3)
    assert runs.count("now") == 1


# --- one copy of what everybody reads -----------------------------------------------
@pytest.mark.data
def test_the_dataset_takes_thirteen_bytes_for_each_figure(repo):
    """It has more than two million figures: a number of days, a value and a mark for a missing one."""
    table = repo._base()._core
    assert table.days.nbytes + table.value.nbytes + table.flag.cat.codes.to_numpy().nbytes == 13 * len(table.value)
    assert not [name for name, x in vars(table).items() if len(x) == len(table.value) and name not in {"days", "value", "flag"}]


@pytest.mark.data
@pytest.mark.parametrize("name", ["obs", "trade_obs"])
def test_the_published_figure_follows_exactly_from_the_normalised_one(repo, name):
    """The server does not keep it, to save memory. The lineage shows it, so it must be the figure of the source and not one beside it."""
    stored = repo.store.read(name, repo.version, ["key", "period", "native"])
    keys = stored["key"].drop_duplicates().astype(str)
    some = stored[stored["key"].isin(keys[:: len(keys) // 300])]
    for key, rows in some.groupby(some["key"].astype(str)):
        ours = repo.get(key, native=True, dropna=False)
        assert np.array_equal(ours.to_numpy(), rows["native"].to_numpy(), equal_nan=True) and (ours.index == rows["period"]).all(), key


@pytest.mark.data
def test_the_weather_has_one_copy_for_all_forecasts_and_scenarios(repo):
    """It takes 10 MB. Two sets of forecast inputs and the scenarios each had a copy of their own."""
    from barrel.forecasting.features import FeatureBuilder
    from barrel.scenario.evidence import _degree_days

    readers = [FeatureBuilder(repo)._degree_days, FeatureBuilder(repo)._degree_days, _degree_days(repo)]
    assert len({x["hdd"].to_numpy().__array_interface__["data"][0] for x in readers}) == 1 and not readers[0]["complete"].all()


@pytest.mark.data
def test_balances_of_the_same_weeks_share_their_list_of_weeks(repo):
    east, gulf = (B.compute(repo, "DISTILLATE", region, "W") for region in ("P1", "P3"))          # not from the cache: a balance of an earlier test may hold a list that has left since
    assert east.values.index is gulf.values.index


def test_a_past_view_looks_for_its_newest_week_once(small, monkeypatch):
    """An answer asks for it hundreds of times. In a past view, only a whole series can tell."""
    view, reads, get = small.view("2025-06-20"), [], store.Repo.get
    monkeypatch.setattr(store.Repo, "get", lambda self, *a, **k: reads.append(a) or get(self, *a, **k))
    assert {view.latest_period("W") for _ in range(5)} == {pd.Timestamp("2025-06-13")} and len(reads) == 1


# --- the memory of the server itself ------------------------------------------------
def test_free_memory_goes_back_after_every_25_answers(monkeypatch):
    asked = []
    monkeypatch.setattr(main.host, "give_back_memory", lambda: asked.append(1))
    app = main.create_app()
    with TestClient(app) as client:
        for _ in range(50):
            client.get("/api/no-such-page")
        assert client.get("/api/openapi.json").json()["paths"]
    assert len(asked) == 2 and app.openapi_schema is None, "the description of the API is kept as text"


def test_giving_back_memory_never_fails():
    assert main.host.give_back_memory() is None


# --- an old dataset leaves ----------------------------------------------------------
def test_an_old_dataset_leaves_the_memory_with_everything_worked_out_from_it(make_repo, monkeypatch):
    """Results often point back to their dataset. A store beside the dataset would then keep every old one for ever."""
    index = pd.date_range("2024-01-05", "2026-06-26", freq="7D")
    data = {("W", "stocks_end", "DISTILLATE", "US"): pd.Series(100.0, index=index)}
    live = {"repo": make_repo(data)}

    class Store:
        root, settings = live["repo"].store.root, type("Settings", (), {"public": False})

        def __init__(self, *_):
            pass

        def current_version(self):
            return live["repo"].version

    monkeypatch.setattr(store, "CuratedStore", Store)
    monkeypatch.setattr(store, "Repo", lambda *_: live["repo"])
    monkeypatch.setattr(store, "_repo", None)

    @memo(4)
    def remembered(repo):
        return repo

    old = store.get_repo()
    for repo in (old, old.view("2025-06-20")):
        remembered(repo)
        F.cached(repo, ("line",), lambda: repo)
        once(repo, "kind", (), lambda: repo)
        B.get_balance(repo, "DISTILLATE", "US", "W")
    gone = weakref.ref(old)
    new = make_repo(data)
    new.version = "newer"
    live["repo"] = new
    assert store.get_repo() is new
    del old, repo
    gc.collect()
    assert gone() is None


def test_the_next_screens_are_prepared_again_after_a_refresh(monkeypatch):
    """The first calls on a new dataset take seconds. Nobody should wait for them on the morning of a report."""
    class Closed(Exception):
        """The server ends, and its threads end with it."""

    asked, opened, naps, versions = [], [], [], iter(["v1", "v1", "v2", "v2"])

    def sleep(seconds: float) -> None:
        naps.append(seconds)
        if len(naps) > 3:
            raise Closed

    monkeypatch.setattr("urllib.request.urlopen", lambda url, timeout: asked.append(url.removeprefix("http://here")) or io.BytesIO(b"{}"))
    monkeypatch.setattr("webbrowser.open", opened.append)
    monkeypatch.setattr(main.time, "sleep", sleep)
    with pytest.raises(Closed):
        main._open_when_ready("http://here", lambda: next(versions))
    assert opened == ["http://here"] and asked == [*main.FIRST, *main.NEXT, *main.FIRST, *main.NEXT]


def test_a_request_that_still_reads_the_old_dataset_can_finish(small):
    assert F.cached(small, ("line",), lambda: 1) == 1
    small.__dict__.pop("results")                       # what ``get_repo`` does when a newer version is live
    assert F.cached(small, ("line",), lambda: 2) == 2
