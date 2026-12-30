"""The hazards endpoint passes on what the sources said, and never turns "unknown" into "nothing"."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from barrel.api.main import create_app
from barrel.connectors import hazards as H


def feed(records=(), available=True, error=None):
    return H.HazardFeed("Test source", "https://example.test", tuple(records), available, not available, None, None, error)


def alert(n: int, regions: tuple[str, ...]) -> H.WeatherAlert:
    return H.WeatherAlert(f"a{n}", "Ice Storm Warning", "winter", "warning", "Severe", "Likely", "Expected", None, "Harris, TX", ("TX",), regions,
                          (), (), None, None, None, "NWS Houston", None, "2026-12-29T18:00:00+00:00", "https://example.test", False)


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(create_app())


def test_alerts_can_be_limited_to_a_region(client, monkeypatch):
    monkeypatch.setattr(H, "active_alerts", lambda: feed([alert(1, ("P3",)), alert(2, ("P1", "P1B"))]))
    monkeypatch.setattr(H, "tropical_systems", lambda: feed())
    everything, gulf = client.get("/api/hazards").json(), client.get("/api/hazards?region=P3").json()
    assert everything["alerts"]["total"] == 2
    assert [a["id"] for a in gulf["alerts"]["records"]] == ["a1"]


def test_an_unreachable_source_is_reported_as_unknown(client, monkeypatch):
    monkeypatch.setattr(H, "active_alerts", lambda: feed(available=False, error="timed out"))
    monkeypatch.setattr(H, "tropical_systems", lambda: feed())
    alerts = client.get("/api/hazards").json()["alerts"]
    assert alerts["available"] is False and alerts["error"] == "timed out" and alerts["records"] == []


def test_an_unknown_region_is_not_found(client):
    assert client.get("/api/hazards?region=P9").status_code == 404


@pytest.mark.data
def test_the_public_site_asks_nobody_and_says_so(client, monkeypatch):
    """Its page connects to no other host. An empty list alone would say that the weather is quiet."""
    monkeypatch.setattr(H, "get_settings", lambda: SimpleNamespace(public=True))
    monkeypatch.setattr(H, "_newest_copy", lambda *a: pytest.fail("The public edition asked the weather service."))
    for part in client.get("/api/hazards").json().values():
        assert part["available"] is False and part["records"] == [] and part["error"] == H.NOT_ON_THE_SITE
    assert client.get("/api/map/weather").json()["reason"] == H.NOT_ON_THE_SITE
