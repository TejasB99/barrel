"""Reverse stress tests: every answer, run forwards, must take stocks to the target.

The market is made up. East Coast distillate stocks are 3 MMbbl above their usual level for the season, so
losing 100 kb/d for 30 days takes them back to it. That is the kind of answer a test can check by hand.
"""

from __future__ import annotations

import json
import re

import numpy as np
import pandas as pd
import pytest
import scenario_market as K

from barrel.scenario import baseline as BL
from barrel.scenario import engine as N
from barrel.scenario import reverse as V
from barrel.scenario.shocks import P, R, Scenario

ABOVE = 3.0                     # MMbbl
CUT = dict(type="corridor_cut", destination="P1", product="DISTILLATE", size=100, days=14)
ASKED = {
    "a loss to the usual low": dict(question="loss"),
    "a loss to the lowest on record": dict(question="loss", target="record_low", days=60),
    "a loss to a chosen level": dict(question="loss", target="level", value=30, days=20, start="2025-08-01"),
    "a loss to a chosen cover": dict(question="loss", target="cover", value=24),
    "extra demand to a chosen level": dict(question="demand", target="level", value=30),
    "extra gasoline demand": dict(question="demand", product="GASOLINE", target="level", value=55),
    "extra demand to a chosen cover": dict(question="demand", product="JET", target="cover", value=15),
    "supply for a chosen cover": dict(question="supply", value=30),
    "supply from a chosen day": dict(question="supply", target="level", value=33, hold_from="2025-08-20"),
    "an import rate": dict(question="imports", target="level", value=34),
    "production back to a level": dict(question="production", target="level", value=35, days=40),
    "crude supply": dict(question="supply", region="P2", product="CRUDE", target="level", value=115),
    "a loss after a shock": dict(question="loss", scenario={"name": "Before", "shocks": [CUT]}),
}


@pytest.fixture
def market(make_repo, monkeypatch):
    high = lambda key, s: s + ABOVE * (s.index >= "2025-01-01") if key == ("W", "stocks_end", "DISTILLATE", "P1") else s
    return K.market(make_repo, monkeypatch, "high", high)


@pytest.fixture
def short_market(make_repo, monkeypatch):
    low = lambda key, s: s - ABOVE * (s.index >= "2025-01-01") if key == ("W", "stocks_end", "DISTILLATE", "P1") else s
    return K.market(make_repo, monkeypatch, "low", low)


def ask(repo, **q) -> dict:
    return V.solve(repo, V.ReverseQuestion.model_validate(q))


def forward(repo, spec: dict, region: str = "P1", product: str = "DISTILLATE") -> tuple[pd.Series, N.Run]:
    """Run an answer as an ordinary scenario. Returns stocks by date."""
    r = N.run(repo, Scenario.model_validate(spec), bands=False)
    i, days = r.cell(R[region], P[product]), r.scenario.horizon_days
    level = r.whole.stocks[: days + 1, R[region], P[product]].copy()
    level[r.offset :] += r.main.gap[:, i, 0]
    return pd.Series(level, index=r.whole.dates[: days + 1]), r


@pytest.mark.parametrize("name", ASKED)
def test_an_answer_run_forwards_reaches_the_target(market, name):
    q = ASKED[name]
    x = ask(market, **q)
    assert x["status"] == "solved" and x["answer"]["value"] > 0 and x["check"]["agrees"] and x["check"]["closes"], x["headline"]
    stocks, r = forward(market, x["scenario"], x["region"], x["product"])
    target = pd.Series(x["paths"]["target"], index=pd.DatetimeIndex(x["paths"]["dates"]), dtype=float).dropna()
    if name == "extra demand to a chosen cover":                            # extra demand also raises the stock that each day of cover needs
        target = target + 15 * x["answer"]["change"] / 1000
    assert (target.index[0], target.index[-1]) == (pd.Timestamp(x["timing"]["counts_from"]), pd.Timestamp(x["timing"]["counts_to"]))
    away = stocks[target.index] - target
    assert away.min() == pytest.approx(0, abs=V.TOLERANCE)                  # stocks touch the target, and never pass it
    assert away.idxmin() == pd.Timestamp(x["deciding"]["date"])
    assert r.accounting.closes and r.main.unmet.sum() < 1e-3


def test_the_loss_that_uses_up_a_surplus_can_be_worked_out_by_hand(market):
    x = ask(market, question="loss", target="five_year_average")
    assert x["answer"]["value"] == pytest.approx(ABOVE * 1000 / 30, rel=0.02)       # 3 MMbbl over 30 days
    assert x["answer"]["volume"] == pytest.approx(x["answer"]["value"] * 30 / 1000) and x["timing"]["days"] == 30
    b = BL.get_baseline(market)
    stocks, usual = (a[14:44, R["P1"], P["DISTILLATE"]] for a in (b.stocks, b.normal["avg"]))
    assert x["answer"]["value"] == pytest.approx(((stocks - usual) * 1000 / np.arange(1, 31)).min(), abs=1e-6)


@pytest.mark.parametrize("name", ASKED)
def test_the_equation_repeats_the_numbers_behind_the_answer(market, name):
    x = ask(market, **ASKED[name])
    d, a = x["deciding"], x["answer"]
    line = x["equation"]["lines"][0]["numbers"]
    shown = float(re.search(r"= ([\d,.]+) kb/d$", line).group(1).replace(",", ""))
    assert shown == pytest.approx(a["value"], abs=0.5 if a["value"] >= 99.95 else 0.05), line
    # The line itself is arithmetic that anyone can repeat.
    words = line.split(" = ")[0].replace(",", "").replace("−", "-").replace("×", "*").replace("÷", "/")
    assert re.fullmatch(r"[\d.()+\-*/ ]+", words) and eval(words) == pytest.approx(a["value"], rel=2e-3, abs=0.6), line      # noqa: S307
    if x["question"] == "loss":
        assert (d["stocks"] - d["target"]) * 1000 / d["days"] == pytest.approx(a["value"])
    assert x["title"].endswith("?") and x["equation"]["explanation"] and len(x["equation"]["terms"]) >= 3


@pytest.mark.parametrize("name", ASKED)
def test_one_answer_has_one_figure_everywhere(market, name):
    """The headline, the equation and the name of the scenario print the rate with the decimals that the screen gives the answer beside them."""
    x = ask(market, **ASKED[name])
    a, rate = x["answer"], lambda v: f"{v:,.{0 if v >= 99.95 else 1}f} kb/d"
    assert rate(a["value"]) in x["headline"] and x["equation"]["lines"][0]["numbers"].endswith(f"= {rate(a['value'])}") and x["scenario"]["name"].endswith(f"of {rate(a['change'])}"), x["headline"]


def test_production_also_shows_the_crude_it_takes(market):
    x = ask(market, **ASKED["production back to a level"])
    assert x["equation"]["lines"][1]["numbers"].endswith(f"÷ 0.300 = {x['answer']['value'] / 0.30:,.0f} kb/d")
    assert [o["type"] for o in x["options"]] == ["runs"] and x["options"][0]["needed"] == pytest.approx(x["answer"]["value"] / 0.30)


def test_the_import_answer_is_a_rate_and_not_only_the_extra(market):
    x = ask(market, **ASKED["an import rate"])
    assert x["answer"]["baseline"] == pytest.approx(150) and x["answer"]["value"] == pytest.approx(150 + x["answer"]["change"])
    assert "of the last five years at this time of year was 300 kb/d, so history supports this rate" in " ".join(x["sentences"])


def test_a_lower_import_rate_is_an_answer_too(market):
    """Stocks would end above the target, so the region needs fewer imports than the baseline has. The figure is the one that the equation gives."""
    x = ask(market, question="imports", target="level", value=29, days=60)
    a, d = x["answer"], x["deciding"]
    assert x["status"] == "already" and x["headline"].startswith("No extra imports are needed.") and x["scenario"] is None and a["change"] == 0
    assert a["value"] == pytest.approx(150 + (d["target"] - d["stocks"]) * 1000 / d["days"]) and 0 < a["value"] < a["baseline"] == pytest.approx(150)
    assert x["equation"]["lines"][0]["numbers"].endswith(f"= {V.kbd(a['value'])}") and any(f"An import rate of {V.kbd(a['value'])} would be enough" in t for t in x["sentences"])
    assert dict(zip(x["curve"]["days"], x["curve"]["values"]))[60] == pytest.approx(a["value"], abs=0.01) and x["sensitivity"]["base"] == a["value"]
    assert x["comparisons"][0]["share_pct"] == pytest.approx(100 * a["value"] / 150)


def test_ethanol_carries_its_share_of_extra_gasoline_demand(market):
    x = ask(market, **ASKED["extra gasoline demand"])
    d = x["deciding"]
    assert x["answer"]["value"] == pytest.approx((d["stocks"] - 55) * 1000 / (d["days"] * 0.9))


def test_days_of_cover_count_the_extra_demand_as_well(market):
    x = ask(market, **ASKED["extra demand to a chosen cover"])
    stocks, _ = forward(market, x["scenario"], "P1", "JET")
    assert stocks[x["deciding"]["date"]] * 1000 / (600 + x["answer"]["value"]) == pytest.approx(15, abs=0.01)


def test_a_target_already_passed_needs_no_change(market):
    x = ask(market, question="loss", target="level", value=40)
    assert (x["status"], x["answer"]["value"], x["scenario"], x["check"]) == ("already", 0, None, None) and x["headline"].startswith("No loss is needed.")
    y = ask(market, question="supply", target="level", value=20)
    assert y["status"] == "already" and y["headline"].startswith("No extra supply is needed.")


def test_an_empty_question_always_has_an_answer(market, short_market):
    plenty, short = ask(market), ask(short_market)
    assert (plenty["target"], short["target"]) == ("five_year_low", "record_low")
    for x in (plenty, short):
        assert x["status"] == "solved" and x["answer"]["value"] > 0 and x["check"]["agrees"] and x["equation"]["lines"][0]["numbers"].endswith(" kb/d"), x["headline"]
    # Stocks are already under the five-year low, so the usual target would need no loss. The answer says why it uses another one.
    assert short["deciding"]["target"] == pytest.approx(18.0) and "lowest level on record" in short["title"]
    assert re.match(r"In the baseline, stocks are already \d\.\d+ MMbbl below the five-year low on \d+ \w+\. So the target here is the lowest level on record\.$", short["sentences"][0]), short["sentences"]
    assert re.match(r"the lowest on record\. The baseline itself is \d\.\d+ MMbbl below the five-year low on \d+ \w+$", next(f["text"] for f in short["facts"] if f["label"] == "Target"))
    assert not any("already" in t and "five-year low" in t for t in plenty["sentences"])
    assert ask(short_market, question="demand")["target"] == "record_low" and ask(short_market, question="demand")["answer"]["value"] > 0


def test_a_target_that_the_user_chose_stays(short_market):
    x = ask(short_market, target="five_year_low")
    assert (x["target"], x["status"]) == ("five_year_low", "already") and x["headline"].startswith("No loss is needed.")


def test_a_target_out_of_reach_is_said_to_be_so(market):
    x = ask(market, question="loss", target="record_low", days=3)
    assert x["status"] == "out_of_reach" and x["answer"]["value"] is None and x["scenario"] is None and x["headline"].startswith("No loss of supply for 3 days")
    lost = (300 + 150 + 850) * 3 / 1000                                     # all production, imports and receipts for three days
    assert x["check"]["level"] == pytest.approx(BL.get_baseline(market).stocks[16, R["P1"], P["DISTILLATE"]] - lost)


def test_responses_make_a_larger_loss_bearable(market):
    x = ask(market, question="loss", days=60)
    h = x["with_responses"]
    assert h["value"] > x["answer"]["value"] and h["agrees"] and h["responses"]
    stocks, _ = forward(market, h["scenario"])
    target = pd.Series(x["paths"]["target"], index=pd.DatetimeIndex(x["paths"]["dates"]), dtype=float).dropna()
    assert (stocks[target.index] - target).min() == pytest.approx(0, abs=V.TOLERANCE)


def test_a_limit_shows_where_stocks_would_be(market):
    x = ask(market, question="loss", target="five_year_average", limit_kbd=50)
    assert not x["limit"]["within"] and x["limit"]["level"] == pytest.approx(x["deciding"]["stocks"] - 50 * 30 / 1000)
    assert "would not take stocks to the target" in x["limit"]["note"]
    assert ask(market, question="loss", target="five_year_average", limit_kbd=150)["limit"]["within"]


def test_only_what_moves_the_answer_is_an_assumption_of_it(market):
    """The table of sources that could cover the need also uses refinery yields. They change nothing in the answer, so the reader does not meet them there."""
    x = ask(market, **ASKED["supply for a chosen cover"])
    assert any(o["type"] == "runs" for o in x["options"]) and not [a["id"] for a in x["assumptions"] if a["id"].startswith("yield.")]
    assert [a["id"] for a in ask(market, **ASKED["production back to a level"])["assumptions"] if a["id"].startswith("yield.")]


def test_a_test_can_start_from_a_scenario(market):
    plain, after = ask(market, question="loss", target="five_year_average"), ask(market, question="loss", target="five_year_average", scenario={"name": "Before", "shocks": [CUT]})
    assert after["answer"]["value"] == pytest.approx(plain["answer"]["value"] - 1400 / 30, abs=0.5)      # 1.4 MMbbl are gone already
    assert "Before" in after["starting_point"] and len(after["scenario"]["shocks"]) == 2


def test_the_range_and_the_ranking_show_what_the_answer_depends_on(market):
    x = ask(market, question="loss", target="five_year_average")
    value, r = x["answer"]["value"], x["range"]
    assert r["draws"] >= 400 and r["level"] == 80 and r["covers"] and r["leaves_out"]
    rows = {y["id"]: y for y in x["sensitivity"]["rows"]}
    assert {"reverse.days", "reverse.target"} <= set(rows)
    assert rows["reverse.days"]["low"]["result"] == pytest.approx(value / 0.8, rel=0.03) and rows["reverse.days"]["high"]["result"] == pytest.approx(value / 1.2, rel=0.03)
    for a in x["assumptions"]:
        assert a["low"] <= a["central"] <= a["high"] and a["basis"] and a["data_class"], a["id"]


def test_past_errors_of_the_baseline_give_the_answer_a_range(market):
    x = ask(market, **ASKED["extra gasoline demand"])
    assert x["answer"]["low"] < x["answer"]["value"] < x["answer"]["high"]
    none = ask(market, **ASKED["extra gasoline demand"], overrides=[{"id": N.BASELINE_ERROR, "central": 0}])
    assert none["answer"]["low"] == pytest.approx(none["answer"]["high"]) == pytest.approx(x["answer"]["value"])


def test_an_assumption_can_be_changed(market):
    x = ask(market, question="loss", target="five_year_average", overrides=[{"id": "reverse.target", "central": 95}])
    plain = ask(market, question="loss", target="five_year_average")
    assert x["answer"]["value"] > plain["answer"]["value"] and next(a for a in x["assumptions"] if a["id"] == "reverse.target")["changed"]
    odd = ask(market, question="loss", overrides=[{"id": "nothing.here", "central": 1}])
    assert "You changed an assumption that this test does not use: nothing.here." in odd["warnings"]


def test_the_curve_passes_through_the_answer_and_falls_with_time(market):
    x = ask(market, question="loss", target="five_year_average")
    at = dict(zip(x["curve"]["days"], x["curve"]["values"]))
    assert at[30] == pytest.approx(x["answer"]["value"], abs=0.01) and at[60] < at[30] < at[15]
    assert (np.diff(x["curve"]["values"]) <= 1e-9).all()


def test_the_same_question_always_gets_the_same_answer(market):
    q = ASKED["supply for a chosen cover"]
    assert json.dumps(ask(market, **q)) == json.dumps(ask(market, **q))


@pytest.mark.parametrize("name", ASKED)
def test_facts_hold_no_number_that_the_sentences_do_not(market, name):
    """The screen shows the facts and other readers get the sentences, so the two must agree."""
    x = ask(market, **ASKED[name])
    numbers = lambda text: set(re.findall(r"\d[\d,]*(?:\.\d+)?", text))
    said = numbers(" ".join([x["headline"], *x["sentences"]]))
    assert x["facts"] and len({f["id"] for f in x["facts"]}) == len(x["facts"])
    for f in x["facts"]:
        assert f["label"] and f["text"] and not f["text"].endswith(".") and numbers(f["text"]) <= said, f


def test_every_text_is_plain(market):
    for q in ASKED.values():
        x = ask(market, **q)
        text = " ".join([x["title"], x["headline"], *x["sentences"], x["timing"]["note"]])
        assert not re.search(r"\$|\bprices?\b|\bnan\b|\bNone\b|  |\.\.|\{|\bwill\b", text), text
        assert 2 <= len(x["sentences"]) <= 7


@pytest.mark.parametrize("q, words", [
    (dict(question="demand", product="CRUDE"), "Demand for crude is refinery runs"),
    (dict(target="level"), "Give the level in MMbbl"),
    (dict(target="level", value=5000), "level must be between 0.1 and 1,000 MMbbl"),
    (dict(target="level", value=10), "have not been below 18.0 MMbbl since 2010"),
    (dict(target="cover", value=0.1), "target must be between 0.5 and 365 days"),
    (dict(start="2025-06-01"), "stocks are already known to 27 June 2025"),
    (dict(start="2026-06-20"), "the last day that BARREL can project"),
    (dict(days=400), "length must be between 1 and 180 days"),
    (dict(question="supply", hold_from="2026-01-01"), "must count from a day between"),
    (dict(limit_kbd=-1), "largest change you allow must be between"),
    (dict(scenario={"name": "Full", "shocks": [CUT] * 12}), "adds one shock"),
    (dict(scenario={"name": "Clash", "shocks": [{**CUT, "id": "reverse"}]}), "Rename it"),
    (dict(overrides=[{"id": "reverse.days", "central": 0}]), "each value must be between 1 and 180 days"),
])
def test_a_bad_question_gets_a_clear_message(market, q, words):
    with pytest.raises(ValueError, match=words):
        ask(market, **q)
