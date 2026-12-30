"""BARREL without a server. These tests run on a computer and take away what a browser lacks: threads, and files that have not arrived.

``tools/site/engine_test.py`` asks the same questions in a real browser.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import sys
import threading

import pytest
from fastapi.testclient import TestClient

from barrel import config, web
from barrel.api.main import create_app
from barrel.core import host


@pytest.fixture(scope="module")
def routes() -> dict[str, list[str]]:
    return web.routes()


@pytest.fixture
def engine(routes, tmp_path):
    """An engine whose shelf can hold things back. Python never forgets an audit hook, so an empty shelf takes its place afterwards."""
    e = web.Engine({"routes": routes}, tmp_path / "user")
    sys.addaudithook(e.shelf.opened)
    sys.meta_path.insert(0, e.shelf)
    yield e
    e.shelf.files, e.shelf.packages = {}, {}
    sys.meta_path.remove(e.shelf)


def ask(engine: web.Engine, method: str, url: str, body=None) -> web.Reply:
    path, _, query = url.partition("?")
    return asyncio.run(engine.ask(method, path, query, None if body is None else json.dumps(body)))


def test_every_endpoint_is_found_in_its_own_file(routes):
    whole = {p.removeprefix("/api") for p in create_app().openapi()["paths"]}
    assert whole <= {p for paths in routes.values() for p in paths} and len(whole) > 80
    parts = web.Endpoints(routes)
    assert parts.part("/api/scenario/run") == "scenarios" and parts.part("/api/scenario/saved/0123456789ab") == "scenarios"
    assert parts.part("/api/balance/waterfall") == "balance"
    with pytest.raises(web.NoSuchEndpoint):
        parts.part("/api/nothing")


@pytest.mark.data
@pytest.mark.parametrize("method, url, body", [
    ("GET", "/api/balance?product=DISTILLATE&region=P1&freq=W&periods=14", None),
    ("GET", "/api/balance?product=GASOLINE&region=P3&freq=M&as_of=2024-06-01", None),
    ("GET", "/api/balance?product=NOTHING", None),
    ("GET", "/api/series?keys=M.stocks_end.JET.US&start=2025-01-01", None),
    ("POST", "/api/scenario/run?quick=true", {"name": "Outage", "shocks": []}),
    ("GET", "/api/nothing", None),
])
def test_the_answer_is_the_servers(engine, method, url, body, monkeypatch):
    server = TestClient(create_app()).request(method, url, json=body)
    monkeypatch.setattr(threading.Thread, "start", lambda self: pytest.fail("a browser cannot start a thread"))
    here = ask(engine, method, url, body)
    assert (here.status, here.needs) == (server.status_code, ())
    if url != "/api/nothing":
        assert json.loads(here.body) == server.json()
    assert "error" in json.loads(here.body) or here.headers["x-barrel-dataset"] == server.headers["X-Barrel-Dataset"]


@pytest.mark.data
def test_a_missing_file_stops_the_question_and_names_its_parcel(engine, monkeypatch, tmp_path):
    settings, here = config.get_settings(), tmp_path / "reference"
    shutil.copytree(settings.reference_dir, here)                       # in a new place, where no cache knows the files yet
    monkeypatch.setattr(type(settings), "reference_dir", property(lambda self: here))
    engine.shelf.files = {(here / "events.json").as_posix(): "events"}
    reply = ask(engine, "GET", "/api/events?limit=7")
    assert (reply.status, reply.body, reply.needs) == (0, b"", ("events",))
    engine.arrived("events")
    assert json.loads(ask(engine, "GET", "/api/events?limit=7").body)["events"]


def test_a_package_that_has_not_arrived_is_asked_for(engine, monkeypatch):
    engine.shelf.packages = {"barrel_test_package": "extras"}
    with pytest.raises(web.NotHere):
        __import__("barrel_test_package")
    assert engine.shelf.needs == ["extras"]
    engine.arrived("extras")
    with pytest.raises(ModuleNotFoundError):                    # now it is an ordinary missing package
        __import__("barrel_test_package")


def test_a_stop_is_no_error_that_the_program_could_swallow(engine, tmp_path):
    file = tmp_path / "waits.json"
    file.write_text("{}")
    engine.shelf.files = {file.as_posix(): "later"}
    with pytest.raises(web.NotHere):
        try:
            file.read_text()
        except Exception:
            pytest.fail("an ordinary handler caught it")
    engine.arrived("later")
    assert file.read_text() == "{}"


@pytest.fixture
def own(engine, monkeypatch):
    """The engine with a folder of its own for what the reader stores."""
    settings = config.get_settings()
    monkeypatch.setattr(type(settings), "user_dir", property(lambda self: engine.user))
    return engine


@pytest.mark.data
def test_what_the_reader_stores_comes_back_to_the_worker(own):
    body = {"name": "My outage", "shocks": []}
    made = ask(own, "POST", "/api/scenario/saved", body)
    assert made.status in (200, 201), made.body
    (name, content), = made.changed.items()
    assert name.startswith("scenarios/") and json.loads(content)["scenario"]["name"] == "My outage"
    assert json.loads(made.head)["stored"] == [name]
    assert ask(own, "GET", "/api/scenario/saved").changed == {}

    id = json.loads(content)["id"]
    gone = ask(own, "DELETE", f"/api/scenario/saved/{id}")
    assert gone.status in (200, 204) and gone.changed == {name: None}
    own.keep({name: content})                                    # the worker brings it back from the browser's database
    assert "My outage" in ask(own, "GET", "/api/scenario/saved").body.decode()
    own.keep({name: None})
    assert "My outage" not in ask(own, "GET", "/api/scenario/saved").body.decode()


@pytest.mark.data
def test_a_stop_leaves_nothing_half_stored(own, monkeypatch):
    from barrel.scenario import saved

    usual = saved.create

    def create_then_need(*args):
        usual(*args)
        own.shelf._stop("later", "a file")

    monkeypatch.setattr(saved, "create", create_then_need)
    reply = ask(own, "POST", "/api/scenario/saved", {"name": "Twice", "shocks": []})
    assert reply.needs == ("later",) and reply.changed == {}
    monkeypatch.setattr(saved, "create", usual)
    assert ask(own, "POST", "/api/scenario/saved", {"name": "Twice", "shocks": []}).status in (200, 201)      # not "you already have one"


def test_work_that_wants_a_thread_has_a_way_without(monkeypatch):
    monkeypatch.setattr(host, "IN_BROWSER", True)
    one = host.one_thread("test")
    assert one.submit(lambda a, b: a + b, 1, b=2).result() == 3
    with pytest.raises(ValueError, match="no"):
        one.submit(lambda: (_ for _ in ()).throw(ValueError("no"))).result()
    host.ahead(lambda: pytest.fail("a browser has no background"))
