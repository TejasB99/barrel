"""The decision log: an entry never changes, and it says nothing about the outcome before the reveal."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from barrel.analytics import decisions as D
from barrel.analytics import replay as R
from barrel.core.calendar import release_for
from later_data import later_repo

pytestmark = pytest.mark.data

GULF = dict(product="GASOLINE", region="P3", measure="stocks", week="2017-08-25", weeks_ahead=4, direction="down", change=-5.0, confidence=70, note="  Refineries will shut.  ")


@pytest.fixture
def log(tmp_path) -> D.Decisions:
    return D.Decisions(tmp_path)


def test_an_entry_holds_nothing_about_the_outcome(repo, log):
    entry = log.record(repo, **GULF)
    assert entry["value"] == pytest.approx(82.4, abs=0.1) and entry["seen_until"].startswith("2017-08-30T10:30") and entry["target_week"] == "2017-09-22"
    assert entry["outcome"] is None and entry["revealed_at"] is None and entry["note"] == "Refineries will shut." and entry["ref"] and entry["data_class"] == "REPORTED"
    later = repo.get("W.stocks_end.GASOLINE.P3", start="2017-09-01", end="2017-09-22")
    written = log.path.read_text(encoding="utf-8")
    assert all(f"{x:.3f}" not in written and f"{x:.2f}" not in written for x in later) and json.loads(written)["decisions"] == [entry]


def test_an_entry_uses_only_what_was_public(repo, log, tmp_path):
    """The value, the usual change and the meaning of "little change" stay the same when all later data is wrong."""
    wrong = later_repo(repo, release_for("W", pd.Timestamp("2017-08-25").date()).at)
    fixed = ("value", "ref", "usual_change", "little", "seen_until", "target_week")
    for measure in ("stocks", "production", "imports", "utilization", "price:GASOLINE_NYH_USGC", "price:GASOLINE_USGC"):
        a, b = log.record(repo, **{**GULF, "measure": measure}), D.Decisions(tmp_path / "wrong").record(wrong, **{**GULF, "measure": measure})
        assert {k: a[k] for k in fixed} == {k: b[k] for k in fixed}, measure
        assert a["value"] is not None and a["little"] > 0


def test_the_entry_matches_the_frame_on_screen(repo, log):
    body = R.frames(repo, "GASOLINE", "2017-08-04", "2017-08-25", "blind")
    price = next(p for p in body["prices"] if p["id"] == "GASOLINE_NYH_USGC")
    entry = log.record(repo, **{**GULF, "measure": "price:GASOLINE_NYH_USGC", "direction": "up", "change": None})
    assert entry["value"] == pytest.approx(price["values"][-1], abs=0.006) and entry["data_class"] == "DERIVED" and entry["ref"] is None and entry["unit"] == "c/gal"
    assert log.record(repo, **{**GULF, "measure": "price:GASOLINE_USGC", "direction": "up", "change": None})["ref"].endswith(price["days"][-1])


def test_a_reveal_adds_the_outcome_and_changes_nothing_else(repo, log):
    entry = log.record(repo, **GULF)
    seen = log.reveal(repo, entry["id"])
    outcome = seen["outcome"]
    assert outcome["value"] == pytest.approx(74.2, abs=0.1) and outcome["change"] == pytest.approx(outcome["value"] - entry["value"]) and \
        outcome["direction"] == "down" and outcome["right"]
    assert outcome["error"] == pytest.approx(abs(outcome["change"] + 5)) and outcome["no_change_error"] == pytest.approx(abs(outcome["change"])) and \
        outcome["public_on"] == "2017-09-27"
    assert "hurricane-harvey-2017" in [e["id"] for e in outcome["events"]] and outcome["text"].startswith("Gulf Coast gasoline stocks fell 8.")
    assert {k: v for k, v in seen.items() if k not in {"outcome", "revealed_at"}} == {k: v for k, v in entry.items() if k not in {"outcome", "revealed_at"}}
    before = log.path.read_bytes()
    assert log.reveal(repo, entry["id"]) == seen and log.path.read_bytes() == before


def test_an_entry_made_after_a_look_ahead_is_marked_and_left_out_of_the_score(repo, log):
    first = log.record(repo, **GULF)
    log.reveal(repo, first["id"])
    again = log.record(repo, **{**GULF, "week": "2017-09-01", "change": None})
    elsewhere, past_it = log.record(repo, **{**GULF, "region": "P1"}), log.record(repo, **{**GULF, "week": "2017-09-22"})
    assert again["informed"] and not first["informed"] and not elsewhere["informed"] and not past_it["informed"]
    log.reveal(repo, again["id"])
    score = D.score(log.read())
    assert (score["revealed"], score["right"], score["share_right"], score["left_out"], score["sized"]) == (1, 1, 100.0, 1, 1) and score["average_confidence"] == 70
    assert score["no_change_error"] > score["error"] > 0 and "says little about skill" in score["text"]
    assert D.score([])["share_right"] is None and D.score([])["text"] == "No revealed decisions yet."


def test_little_change_is_a_real_possibility(repo):
    """The three answers must be about equally likely, or "right" would mean nothing."""
    for key, at in (("W.stocks_end.GASOLINE.P3", "2019-01-04"), ("W.stocks_end.DISTILLATE.P1", "2015-06-26"), ("W.utilization.CRUDE.P2", "2024-03-01")):
        measure = "utilization" if "utilization" in key else "stocks"
        _, product, region = key.split(".")[1:]
        _, typical = D._usual(repo, D.Subject(measure, product, region), pd.Timestamp(at), 4)
        s = repo.get(key, end=at).tail(264).to_numpy()
        flat = np.mean(np.abs(s[4:] - s[:-4]) <= D.LITTLE * typical)
        assert 0.18 <= flat <= 0.4, key


@pytest.mark.parametrize("change, error", [({"weeks_ahead": 3}, ValueError), ({"direction": "sideways"}, ValueError), ({"change": 2.0}, ValueError),
                                           ({"measure": "exports"}, ValueError), ({"measure": "demand"}, ValueError),
                                           ({"region": "P1A", "measure": "production"}, ValueError), ({"product": "X"}, LookupError), ({"region": "MARS"}, LookupError),
                                           ({"week": "2090-01-05"}, ValueError)])
def test_a_request_that_makes_no_sense_is_refused(repo, log, change, error):
    with pytest.raises(error):
        log.record(repo, **{**GULF, **change})
    assert not log.path.exists()


def test_the_future_cannot_be_revealed(repo, log):
    entry = log.record(repo, **{**GULF, "week": f"{repo.latest_period('W'):%Y-%m-%d}"})
    with pytest.raises(ValueError, match="not public yet"):
        log.reveal(repo, entry["id"])
    assert log.read()[0]["outcome"] is None
    with pytest.raises(LookupError):
        log.reveal(repo, "nothing")


def test_a_damaged_log_is_never_overwritten(repo, log):
    log.path.parent.mkdir(parents=True, exist_ok=True)
    log.path.write_text('{"decisions": [', encoding="utf-8")
    with pytest.raises(ValueError, match="left the file as it is"):
        log.record(repo, **GULF)
    assert log.path.read_text(encoding="utf-8") == '{"decisions": ['


def test_the_figures_to_choose_from_are_ones_that_eia_publishes_weekly(repo):
    ids = lambda product, region: [s.id for s in D.choices(product, region)]
    assert ids("GASOLINE", "P3")[:4] == ["stocks", "production", "imports", "utilization"] and ids("CRUDE", "CUSHING")[0] == "stocks" and "imports" not in ids("CRUDE", "CUSHING")
    assert ids("CRUDE", "P3")[:4] == ["stocks", "runs", "imports", "utilization"] and "production" not in ids("GASOLINE", "P1C")
    for product, region in (("GASOLINE", "P3"), ("CRUDE", "CUSHING"), ("CRUDE", "US"), ("JET", "US"), ("DISTILLATE", "P1A")):
        for s in D.choices(product, region):
            value, _ = s.at(repo, pd.Timestamp("2024-05-10"))
            assert np.isfinite(value) and s.label and s.unit, s
