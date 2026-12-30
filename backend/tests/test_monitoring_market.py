"""The check of the models outside the forecasts: fair value, the market signals and the monthly balance."""

from __future__ import annotations

import pandas as pd
import pytest

from barrel.forecasting import monitoring as Q
from barrel.forecasting import monitoring_market as MM
from barrel.forecasting.registry import Registry

pytestmark = pytest.mark.data


@pytest.fixture(scope="module")
def groups(repo) -> dict[str, dict]:
    found, forward = {g["id"]: g for g in MM.check(repo)}, Registry("forward")
    if len(found) < 5 or "balance" not in forward.names():
        pytest.skip("Fair value, the signals or the forward balance have not been trained on this computer.")
    balance = Q.forward_check(repo, forward, Registry("weekly"))
    return found | {balance["id"]: MM.forward_details(repo, balance, forward.current("balance"))}


def test_each_set_gives_every_fact_or_says_why_it_cannot(groups):
    for g in groups.values():
        gaps = g.get("gaps", {})
        assert g["name"] and g["target"] and g["horizon"] and g["uses"] and g["command"].startswith(r".\train.ps1 -Only ")
        assert g["version"] != MM.FIXED or gaps["version"]
        assert g["trained_from"] or gaps["training"]
        assert g["rows"] or g["readings"]                                                    # the latest prediction
        assert any(h["ratio"] for h in g["horizons"]) or gaps["recent"]
        assert any(h["against_rule"] for h in g["horizons"]) or gaps["baseline"]
        assert g["inputs"] or gaps["inputs"]
        assert g["state"] in {Q.GOOD, Q.WATCH, Q.RETRAIN} and g["text"].endswith(".")
        assert all(text.endswith(".") for text in gaps.values())


def test_readings_name_a_market_and_a_period(groups, repo):
    latest = f"{repo.latest_period('W'):%Y-%m-%d}"
    for id, g in groups.items():
        for r in g.get("readings", []):
            assert r["name"] and r["text"] and (r["period"] > latest if id == "forward/balance" else r["period"] == latest)
        assert len({(r["product"], r["region"]) for r in g.get("readings", [])}) == len(g.get("readings", []))


def test_the_signals_are_due_again_when_a_new_year_begins(repo):
    """The same rule and the same words as on the signals screen."""
    made, latest = "2026-12-29T18:00:00+00:00", repo.latest_period("W")
    assert MM._yearly(repo, made, f"{latest:%Y-%m-%d}") == (Q.GOOD, [])
    state, reasons = MM._yearly(repo, made, f"{latest.year - 2}-12-26")
    assert state == Q.RETRAIN and reasons == [MM.F.training_age(repo, made, f"{latest.year - 2}-12-26")["note"]] and r".\train.ps1" in reasons[0]


def test_the_regimes_name_the_last_week_they_learned_from(groups):
    """The newest regime model stops at the end of a year. The newest week in the data says nothing about it."""
    cutoffs = {m["refits"][-1]["cutoff"] for p in ("GASOLINE", "DISTILLATE", "JET", "CRUDE") for m in MM.regimes.stored(p)["models"].values()}
    assert groups["signals/regimes"]["trained_through"] == min(cutoffs) == max(cutoffs)


def test_a_model_becomes_too_old_after_the_age_that_its_test_covers(repo):
    latest = repo.latest_period("W")
    assert MM._age(repo, latest) == (Q.GOOD, [])
    assert MM._age(repo, latest - pd.Timedelta(weeks=Q.YEAR - 3))[0] == Q.WATCH
    state, reasons = MM._age(repo, latest - pd.Timedelta(weeks=5), most=4)
    assert state == Q.RETRAIN and "more than 4 weeks old" in reasons[0]
