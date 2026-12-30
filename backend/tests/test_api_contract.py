"""What the interface relies on in every answer of the server."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from barrel.api.main import create_app, fingerprint
from barrel.config import PROJECT_ROOT

TYPES = PROJECT_ROOT / "frontend" / "src" / "api" / "schema.d.ts"


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app())


@pytest.mark.skipif(not TYPES.exists(), reason="This copy holds only the built interface.")
def test_the_types_of_the_interface_describe_this_server(client):
    top = TYPES.read_text(encoding="utf-8").splitlines()[:3]
    assert f"// Fingerprint of the API: {fingerprint(client.app)}" in top, "The API has changed since the types were made. Run `npm run types` in the folder frontend."


def test_the_order_of_choices_does_not_change_the_fingerprint():
    """Which of two equal choices Python keeps depends on the file that a test run imports first."""
    app = lambda enum, more=(): SimpleNamespace(openapi=lambda: {"paths": {"/x": {"get": {"parameters": [{"schema": {"anyOf": [{"enum": enum}, *more]}}]}}}, "components": {}})
    assert fingerprint(app(["M", "W"])) == fingerprint(app(["W", "M"])) != fingerprint(app(["M", "W", "D"]))
    assert fingerprint(app(["M", "W"])) != fingerprint(app(["M", "W"], [{"type": "null"}]))


def test_nothing_loads_from_the_internet(client):
    assert client.get("/api/openapi.json").json()["info"]["title"] == "BARREL"
    assert client.get("/api/docs").status_code == 404


@pytest.mark.data
@pytest.mark.parametrize("path", ["/api/meta", "/api/balance?as_of=2020-06-01", "/api/prices/board", "/api/map/basins", "/api/balance?product=UNICORN"])
def test_each_answer_names_its_dataset(client, repo, path):
    """The interface compares the names. A second one means that a refresh has published new data."""
    assert client.get(path).headers["X-Barrel-Dataset"] == repo.version
