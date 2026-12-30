"""EIA's API adds the newest week, and only when that is safe."""

from __future__ import annotations

import json
from datetime import datetime, timezone

import httpx
import numpy as np
import pandas as pd
import pytest

from barrel.config import Settings
from barrel.connectors import eia_api
from barrel.ingest.build import IngestContext
from barrel.ingest.normalize import MapRow
from barrel.store.curated import DatasetBuild
from barrel.store.raw import RawStore

KEY = "not-a-real-key"
OLD, NEW = pd.Timestamp("2026-12-18"), pd.Timestamp("2026-12-25")
AFTER = datetime(2027, 1, 2, tzinfo=timezone.utc)       # the new week has been released
BEFORE = datetime(2026, 12, 26, tzinfo=timezone.utc)    # it has not
IDS = [f"S{i}" for i in range(40)]
ROWS = [MapRow("W", "stocks_end", "JET", f"R{i}", "", f"PET.{s}.W", "MBBL", s) for i, s in enumerate(IDS)]
ROWS.append(MapRow("W", "price_retail", "ULSD", "US", "", "PET.RETAIL.W", "$/GAL", "retail"))


def bulk() -> pd.DataFrame:
    frames = [pd.DataFrame({"source_series_id": f"PET.{s}.W", "period": [OLD - pd.Timedelta(days=7), OLD], "value": [100.0 + i, 200.0 + i], "flag": ""}) for i, s in enumerate(IDS)]
    frames.append(pd.DataFrame({"source_series_id": "PET.RETAIL.W", "period": [pd.Timestamp("2026-12-28")], "value": [3.5], "flag": ""}))
    return pd.concat(frames, ignore_index=True)


def reply(new: dict[str, float | None] | None, scale: float = 1.0) -> dict:
    data = [{"series": s, "period": f"{OLD:%Y-%m-%d}", "value": str((200.0 + i) * scale)} for i, s in enumerate(IDS)]
    data += [{"series": s, "period": f"{NEW:%Y-%m-%d}", "value": None if v is None else str(v)} for s, v in (new or {}).items()]
    return {"response": {"total": str(len(data)), "data": data}}


@pytest.fixture
def world(tmp_path):
    """Returns a function that runs the connector against a pretend API."""
    def run(body, now=AFTER, key: str | None = KEY, status: int = 200, silent: str = "-"):
        seen: list[httpx.Request] = []

        def answer(request):
            seen.append(request)
            if silent in request.url.path:
                return httpx.Response(503)
            return httpx.Response(status, text=body if isinstance(body, str) else json.dumps(body))

        settings = Settings(data_dir=tmp_path, host="", port=0, eia_api_key=key, offline=False)
        build = DatasetBuild(tmp_path, "vtest")
        ctx = IngestContext(settings, RawStore(settings, httpx.Client(transport=httpx.MockTransport(answer))), build, None)
        return eia_api.add_newest_weeks(ctx, bulk(), ROWS, now), build.report, seen

    return run


def full_week() -> dict[str, float | None]:
    return {s: 300.0 + i for i, s in enumerate(IDS)}


def test_a_complete_new_week_is_added_and_history_is_untouched(world):
    out, report, _ = world(reply(full_week()))
    wide = out.pivot(index="period", columns="source_series_id", values="value")
    assert wide.loc[NEW, "PET.S7.W"] == 307 and wide.loc[OLD, "PET.S7.W"] == 207
    assert wide.loc[pd.Timestamp("2026-12-28"), "PET.RETAIL.W"] == 3.5
    assert not out.duplicated(["source_series_id", "period"]).any()
    assert len(out) == len(bulk()) + len(IDS)
    assert report["api_weeks"]["from"] == "2026-12-25" and not report["warnings"] and not report["notes"]


def test_half_published_week_waits(world):
    out, report, _ = world(reply(dict(list(full_week().items())[:20])))
    pd.testing.assert_frame_equal(out, bulk())
    assert "still publishing" in report["notes"][0] and "50%" in report["notes"][0] and not report["warnings"]
    assert "api_weeks" not in report


def without(names: list[str]) -> dict:
    """A complete new week from an API that knows nothing of some series, neither now nor for the week before."""
    data = [r for r in reply(full_week())["response"]["data"] if r["series"] not in names]
    return {"response": {"total": str(len(data)), "data": data}}


def test_a_series_that_left_the_api_does_not_hold_up_the_others(world):
    out, report, _ = world(without(IDS[:8]))
    assert set(out[out.period == NEW].source_series_id) == {f"PET.{s}.W" for s in IDS[8:]} and report["api_weeks"]["to"] == "2026-12-25"


def test_a_table_without_an_answer_is_not_taken_for_series_that_left(world):
    out, report, _ = world(without(IDS[:8]), silent="pnp/wprodr/")
    pd.testing.assert_frame_equal(out, bulk())
    assert f"did not answer 1 of {len(eia_api.ROUTES)} requests" in report["warnings"][0]


def test_changed_units_are_refused(world):
    out, report, _ = world(reply(full_week(), scale=0.001))
    pd.testing.assert_frame_equal(out, bulk())
    assert "disagree" in report["warnings"][0]


def test_unpublished_week_and_failures_change_nothing(world):
    for body, status, kind, words in ((reply(None), 200, "notes", "has not published"), ("<html>down</html>", 200, "warnings", "did not answer"),
                                      ("", 503, "warnings", "did not answer")):
        out, report, _ = world(body, status=status)
        pd.testing.assert_frame_equal(out, bulk())
        assert words in report[kind][0] and len(report["notes"] + report["warnings"]) == 1


def test_no_request_without_a_key_or_before_the_release(world):
    for kwargs in ({"key": None}, {"now": BEFORE}):
        out, _, seen = world(reply(full_week()), **kwargs)
        assert not seen
        pd.testing.assert_frame_equal(out, bulk())


def test_missing_values_stay_missing(world):
    out, _, _ = world(reply({**full_week(), "S3": None}))
    row = out[(out.source_series_id == "PET.S3.W") & (out.period == NEW)].iloc[0]
    assert np.isnan(row.value) and row.flag == "missing"


def test_the_key_is_sent_but_never_written_down(world, tmp_path):
    _, report, seen = world(reply(full_week()))
    assert seen[0].url.params["api_key"] == KEY
    assert KEY not in json.dumps(report)
    assert all(KEY.encode() not in p.read_bytes() for p in tmp_path.rglob("*") if p.is_file())
