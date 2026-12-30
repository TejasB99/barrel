"""The four readings beside the tightness score: what they measure, what was public, and what they would change."""

import numpy as np
import pandas as pd
import pytest

from barrel.analytics import signal_features as F
from barrel.analytics import tightness as T
from barrel.analytics import tightness_context as C
from barrel.core.calendar import release_for

BRIEF = ["Inventory deviation", "Days of supply", "Inventory momentum", "Domestic production changes", "Refinery utilization", "Domestic receipt dependency", "Import availability", "Export pressure",
         "Product supplied changes", "Seasonal demand", "Verified disruption exposure", "Regional price structure"]


def test_every_input_that_the_brief_names_is_in_the_score_or_beside_it():
    assert [i.label for i in C.INPUTS] == BRIEF
    assert {i.part for i in C.INPUTS} - {None} == set(T.IDS) and {i.id for i in C.INPUTS if i.part is None} == set(C.IDS) == set(C.LEFT_OUT)
    assert all(i.note.endswith(".") for i in C.INPUTS) and all(text.startswith("Left out because") for text in C.LEFT_OUT.values())


def test_high_runs_loosen_the_market_for_products_and_tighten_it_for_crude():
    runs, price = C.READINGS[0], C.READINGS[3]
    assert [C.direction(runs, p) for p in ("GASOLINE", "CRUDE")] == [-1, 1] and [C.direction(price, p) for p in ("GASOLINE", "CRUDE")] == [1, 1]


def test_a_tenth_of_the_weight_moves_the_score_a_tenth_of_the_way():
    """Where parts are missing, the others share their weight, with and without the reading. Without a score or a reading there is nothing to say."""
    gone = np.nan
    parts = np.array([[50.0, 50, 50, 50, 50], [80, gone, 80, gone, gone], [50, 50, 50, 50, 50], [80, gone, gone, gone, gone]])
    out = C.with_reading(parts, np.array([100.0, 20, gone, 100]), T.DEFAULT_WEIGHTS)
    assert out == pytest.approx([55, (0.9 * 0.55 * 80 + 0.1 * 20) / (0.9 * 0.55 + 0.1), gone, gone], nan_ok=True)


def test_a_change_in_a_link_is_found_when_it_is_there_and_only_then():
    rng, index = np.random.default_rng(3), pd.date_range("2010-01-01", periods=600, freq="7D")
    later, noise = pd.Series(rng.normal(size=600), index), pd.Series(rng.normal(size=600), index)
    better, same, short = C.link_change(noise, noise + later, later), C.link_change(noise, noise, later), C.link_change(noise[:100], noise[:100], later)
    assert better["low"] > 0.3 and better["change"] == pytest.approx(better["after"] - better["before"]) and better["after"] == pytest.approx((noise + later).rank().corr(later.rank()))
    assert same["change"] == same["low"] == same["high"] == 0 and short["change"] is None and short["weeks"] == 100


def test_the_result_of_the_test_is_told_as_it_is(monkeypatch):
    link = lambda change, low, high: {"weeks": 800, "before": -0.07, "after": -0.07 + change, "change": change, "low": low, "high": high}
    found = {"move": 2.34, "other_band": 16.4}
    say = lambda x: (monkeypatch.setattr(T, "stored_test", lambda: {"inputs": {"price": {"markets": {"CRUDE.P3": found | {"next_price": x}}}}}), C.tested("price", "CRUDE", "P3"))[1]
    assert "move the score by 2.3 points in a typical week and change its band in 16% of weeks" in say(link(0.0, -0.01, 0.01))
    assert "say nothing new about later prices (rank correlation −0.07 instead of −0.07)" in say(link(0.0, -0.01, 0.01))
    assert "slightly weaker prices" in say(link(-0.03, -0.05, -0.01)) and "slightly firmer prices" in say(link(0.03, 0.01, 0.05))
    assert C.tested("price", "CRUDE", "P9") is None


# --- Real data ---------------------------------------------------------------
@pytest.mark.data
def test_a_disruption_counts_for_13_weeks_and_only_where_it_was_felt(repo):
    """Hurricane Harvey reached Texas on 25 August 2017, a Friday evening. The library dates it to the 26th, so the week that ended on the 25th does not have it."""
    there, elsewhere = (C.readings(repo, "GASOLINE", r)["disruptions"] for r in ("P3", "P5"))
    assert there["2017-08-25"] == 0 and (there["2017-09-01":"2017-11-24"] == 1).all() and there["2017-12-01"] == 0 and elsewhere["2017-09-01"] == 0
    assert "Hurricane Harvey" in next(x["sentence"] for x in C.context(repo, "GASOLINE", "P3", "2017-09-22") if x["id"] == "disruptions")


@pytest.mark.data
@pytest.mark.parametrize("product, region, week", [("DISTILLATE", "P1", "2021-09-17"), ("GASOLINE", "P3", "2017-09-22"), ("CRUDE", "P5", "2024-06-14")])
def test_a_reading_uses_only_what_was_public_that_week(repo, product, region, week):
    past = repo.view(release_for("W", pd.Timestamp(week).date()).at)
    then, now = C.context(past, product, region), C.context(repo, product, region, week)
    same = lambda x: {k: v for k, v in x.items() if k != "sentence"}                         # a view of the past gives an event without its name
    assert [same(x) for x in then] == [pytest.approx(same(x)) if x["value"] is None else {**same(x), **{k: pytest.approx(x[k]) for k in ("value", "average", "percentile", "tightness", "score_with")}} for x in now]


@pytest.mark.data
def test_dependence_is_the_share_that_the_flows_screen_shows(repo):
    from barrel.analytics import flow_data as D

    monthly = D.supply_frame(repo, "DISTILLATE", "P1")[["receipts", "supply"]].dropna()
    last = monthly.index[-1]
    share = 100 * D.window_mean(monthly["receipts"], last, 12) / D.window_mean(monthly["supply"], last, 12)
    assert C.readings(repo, "DISTILLATE", "P1")["dependence"].iloc[-1] == pytest.approx(share)
    us = {x["id"]: x for x in C.context(repo, "DISTILLATE", "US")}
    assert us["dependence"]["value"] is None and "cancel out" in us["dependence"]["sentence"] and us["utilization"]["value"] is not None


@pytest.mark.data
@pytest.mark.parametrize("product, region, week", [("DISTILLATE", "P1", None), ("GASOLINE", "P5", "2019-06-07"), ("CRUDE", "P3", "2022-10-14"), ("JET", "P1", None)])
def test_a_reading_can_be_worked_out_again_from_the_figures_behind_it(repo, product, region, week):
    """The screen lists these figures when the reader asks where a reading comes from. A price in dollars a gallon counts 42 times."""
    from barrel.analytics import lineage as L

    found = {x["id"]: x for x in C.context(repo, product, region, week)}
    values = {id: [i["value"] * (42 if i["unit"] == "$/gal" else 1) for i in x["inputs"]] for id, x in found.items()}
    assert len(values["utilization"]) == 4 and np.mean(values["utilization"]) == pytest.approx(found["utilization"]["value"])
    receipts, supply = values["dependence"]
    assert 100 * receipts / supply == pytest.approx(found["dependence"]["value"])
    first, second = values["price"]
    assert first - second == pytest.approx(found["price"]["value"]) and values["disruptions"] == []
    for i in [*found["utilization"]["inputs"], *found["price"]["inputs"]]:
        assert L.explain(repo, i["ref"])["value"] == pytest.approx(i["value"])


@pytest.mark.data
def test_a_reading_without_a_value_lists_no_figures(repo):
    found = {x["id"]: x for x in C.context(repo, "RESID", "US")}
    assert found["price"]["value"] is None and found["price"]["inputs"] == [] and found["dependence"]["inputs"] == [] and all(x["definition"].endswith(".") for x in found.values())


@pytest.mark.data
def test_the_score_is_the_same_with_and_without_the_readings(repo):
    """The readings stand beside the score. The trial is a question, not a change."""
    e = T.explain(repo, "CRUDE", "P3")
    for x in C.context(repo, "CRUDE", "P3"):
        assert x["score_with"] == pytest.approx(0.9 * e["score"] + 0.1 * x["tightness"])
    assert e["score"] == pytest.approx(50 + sum(c["points"] for c in e["components"]))
