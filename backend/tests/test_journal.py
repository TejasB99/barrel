"""The log: one line of JSON for each request, without questions, file contents or keys, and never larger than its limit."""

from __future__ import annotations

import asyncio
import contextlib
import json
import time

import pytest
from fastapi.testclient import TestClient
from starlette.routing import Mount, Route

from barrel.api.main import LEFT, create_app
from barrel.config import Settings
from barrel.store.journal import Journal


def lines(path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]


def test_a_line_has_a_time_a_name_a_duration_and_a_result(tmp_path):
    Journal(tmp_path / "logs" / "refresh.jsonl").write("refresh weather", 5.2104, "failed", error="Read timed out")
    line, = lines(tmp_path / "logs" / "refresh.jsonl")
    assert line.pop("time").endswith("+00:00")
    assert line == {"name": "refresh weather", "ms": 5210, "result": "failed", "error": "Read timed out"}


def test_the_files_never_grow_beyond_the_limit(tmp_path):
    journal = Journal(tmp_path / "requests.jsonl", limit=2_000)
    for i in range(200):
        journal.write(f"GET /api/number/{i}", 0.001, 200)
    files = sorted(tmp_path.iterdir())
    assert [f.name for f in files] == ["requests.1.jsonl", "requests.jsonl"]
    assert all(f.stat().st_size < 2_200 for f in files)
    kept = [x["name"] for f in files for x in lines(f)]
    assert kept[-1] == "GET /api/number/199" and len(kept) > 20, "the newest lines stay, whole"


def test_a_log_that_cannot_be_written_costs_nothing_else(tmp_path):
    (tmp_path / "logs").write_text("a file stands where the folder should be")
    Journal(tmp_path / "logs" / "requests.jsonl").write("GET /api/meta", 0.1, 200)


@pytest.fixture
def server(tmp_path):
    """A server that keeps a log, and a function that waits for its lines. They are written behind the answer."""
    path = tmp_path / "requests.jsonl"
    client = TestClient(create_app(journal=Journal(path)), raise_server_exceptions=False)

    def logged(count: int) -> list[dict]:
        end = time.monotonic() + 10
        while time.monotonic() < end and (not path.exists() or len(lines(path)) < count):
            time.sleep(0.02)
        return lines(path)

    return client, logged


@pytest.mark.data
def test_every_request_leaves_one_line_with_what_made_it_slow(server):
    client, logged = server
    client.get("/api/balance", params={"product": "JET", "region": "P3", "as_of": "2020-06-01"})
    client.get("/api/balance", params={"product": "UNICORN"})
    client.get("/api/nothing-here")
    found = sorted(logged(3), key=lambda x: str(x["result"]) + str(x.get("product")))
    assert [(x["name"], x["result"]) for x in found] == [("GET /api/balance", 200), ("GET /api/nothing-here", 404), ("GET /api/balance", 404)]
    assert found[0]["product"] == "JET" and found[0]["region"] == "P3" and found[0]["as_of"] == "2020-06-01" and found[0]["ms"] >= 0


@pytest.mark.data
def test_the_log_holds_no_question_and_no_file(server):
    client, logged = server
    client.post("/api/assistant/ask", json={"question": "What do I pay for my secret cargo?"})
    client.post("/api/prices/import", json={"text": "date,series,value,unit\n2026-12-22,My secret price,2.31,$/gal", "check_only": True})
    client.get("/api/events", params={"text": "my secret word"})
    assert len(logged(3)) == 3 and "secret" not in json.dumps(logged(3))


def test_an_error_inside_the_server_is_logged_too(tmp_path):
    app = create_app(journal=Journal(tmp_path / "requests.jsonl"))
    app.router.routes.insert(0, Route("/broken", lambda request: 1 / 0))
    assert TestClient(app, raise_server_exceptions=False).get("/broken").status_code == 500
    end = time.monotonic() + 10
    while time.monotonic() < end and not (tmp_path / "requests.jsonl").exists():
        time.sleep(0.02)
    assert [(x["name"], x["result"]) for x in lines(tmp_path / "requests.jsonl")] == [("GET /broken", 500)]


@pytest.mark.parametrize("waits, result", [(False, LEFT), (True, 500)])
def test_a_reader_who_left_is_no_error_of_the_server(tmp_path, waits, result):
    """Whoever opens another screen gives up what was still loading, and the framework then ends without an answer. With somebody waiting, that is a fault."""
    app, body = create_app(journal=Journal(tmp_path / "requests.jsonl"), only=()), [{"type": "http.request", "body": b"", "more_body": False}]

    async def ends_without_an_answer(scope, receive, send):
        await receive()                                     # the question, as every endpoint does

    async def receive() -> dict:
        if body:
            return body.pop()
        if waits:
            await asyncio.sleep(60)
        return {"type": "http.disconnect"}

    async def send(message: dict) -> None:
        pass

    app.router.routes.insert(0, Mount("/file", app=ends_without_an_answer))
    visit = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET", "scheme": "http", "path": "/file/coast", "raw_path": b"/file/coast", "root_path": "", "query_string": b"",
             "headers": [(b"host", b"127.0.0.1")], "client": ("127.0.0.1", 1), "server": ("127.0.0.1", 80)}
    with contextlib.suppress(RuntimeError):
        asyncio.run(app(visit, receive, send))
    assert [(x["name"], x["result"]) for x in lines(tmp_path / "requests.jsonl")] == [("GET /file/coast", result)]


def test_the_logs_live_beside_the_data_and_not_in_a_package(tmp_path):
    settings = Settings(data_dir=tmp_path, host="127.0.0.1", port=0, eia_api_key=None, offline=True)
    assert settings.logs_dir == tmp_path / "work" / "logs"
