import numpy as np
import pandas as pd
import pytest

from barrel.analytics import signal_features as F
from barrel.analytics import tightness as T
from barrel.analytics.seasonality import seasonal_table

WEEKS = pd.date_range("2012-01-06", "2026-06-26", freq="7D")


@pytest.fixture
def market(make_repo):
    """East Coast distillate with a plain season. ``draw`` is taken from stocks each week over the last eight weeks."""

    def build(draw: float = 0.0):
        rng, season = np.random.default_rng(5), 5 * np.sin(2 * np.pi * WEEKS.dayofyear / 365.25)
        stocks = pd.Series(50 + season + rng.normal(0, 1, len(WEEKS)), index=WEEKS)
        stocks.iloc[-8:] -= draw * np.arange(1, 9)
        months = pd.date_range("2011-01-01", "2026-03-01", freq="MS")
        return make_repo({("W", "stocks_end", "DISTILLATE", "US"): 3 * stocks, ("W", "stocks_end", "DISTILLATE", "P1"): stocks, ("W", "refinery_production", "DISTILLATE", "P1"): pd.Series(300 + rng.normal(0, 5, len(WEEKS)), index=WEEKS),
                          ("W", "imports", "DISTILLATE", "P1"): pd.Series(150 + rng.normal(0, 5, len(WEEKS)), index=WEEKS), ("M", "receipts", "DISTILLATE", "P1"): pd.Series(600.0, index=months)})

    return build


# --- What the score means ----------------------------------------------------
def test_a_long_draw_is_tight_and_a_long_build_is_loose(market):
    tight, loose = T.explain(market(2.0), "DISTILLATE", "P1"), T.explain(market(-2.0), "DISTILLATE", "P1")
    assert tight["score"] > 80 and loose["score"] < 30
    assert tight["band"] in {"tight", "very_tight"} and "tight" in tight["headline"]


def test_each_part_points_the_right_way(market):
    """Low stocks, short cover, a fast draw and high outflow are tight. Each part must say so with the right sign."""
    parts = {c["id"]: c for c in T.explain(market(2.0), "DISTILLATE", "P1")["components"]}
    for name in ("inventories", "cover", "momentum"):
        assert parts[name]["percentile"] < 10 and parts[name]["tightness"] > 90 and parts[name]["points"] > 0
    assert parts["outflow"]["percentile"] == parts["outflow"]["tightness"] > 90


def test_points_and_fifty_add_up_to_the_score(market):
    h = T.history(market(1.0), "DISTILLATE", "P1").dropna(subset=["score"])
    np.testing.assert_allclose(50 + h[list(T.IDS)].sum(axis=1), h["score"], atol=1e-9)


def test_a_later_week_never_changes_an_earlier_score(market):
    """The last eight weeks differ between these two markets. No earlier score may move."""
    a, b = (T.history(market(d), "DISTILLATE", "P1")["score"].iloc[:-8] for d in (0.0, 3.0))
    pd.testing.assert_series_equal(a, b)


# --- Weights -----------------------------------------------------------------
def test_weights_are_scaled_to_one_and_mistakes_are_explained():
    assert T.parse_weights("inventories:30,cover:10") == {"inventories": 0.75, "cover": 0.25, "momentum": 0.0, "supply": 0.0, "outflow": 0.0}
    assert sum(T.parse_weights(None).values()) == pytest.approx(1)
    for text, message in (("stocks:1", "Unknown weight"), ("cover:x", "not a number"), ("cover:-1", "zero or more"), ("cover:0", "above zero"), ("cover:inf", "zero or more")):
        with pytest.raises(ValueError, match=message):
            T.parse_weights(text)


def test_all_the_weight_on_one_part_gives_that_part(market):
    e = T.explain(market(1.0), "DISTILLATE", "P1", weights=T.parse_weights("cover:5"))
    assert e["score"] == pytest.approx(next(c["tightness"] for c in e["components"] if c["id"] == "cover"))


def test_the_range_stays_between_the_lowest_and_highest_part():
    pct = np.random.default_rng(1).uniform(0, 100, (60, 5))
    r = T.weight_range(pct)
    assert (r[:, 0] >= pct.min(axis=1)).all() and (r[:, 1] <= pct.max(axis=1)).all() and (r[:, 0] < r[:, 1]).all()


# --- Coverage ----------------------------------------------------------------
def test_missing_parts_drop_out_and_lower_the_coverage():
    score, share = T.combine(np.array([[80.0, np.nan, 40.0, np.nan, np.nan]]), T._vector(T.DEFAULT_WEIGHTS))
    assert share[0, 0] == pytest.approx(0.55) and score[0, 0] == pytest.approx((0.35 * 80 + 0.20 * 40) / 0.55)
    score, share = T.combine(np.array([[np.nan, 80.0, 40.0, np.nan, np.nan]]), T._vector(T.DEFAULT_WEIGHTS))
    assert share[0, 0] == pytest.approx(0.45) and np.isnan(score[0, 0])         # less than half the weight: no score


@pytest.mark.data
def test_sub_padds_show_a_score_from_stocks_alone_and_say_so(repo):
    e = T.explain(repo, "DISTILLATE", "P1B")
    assert e["score"] is not None and e["coverage"] == pytest.approx(55) and "no weekly supply or demand, only stocks" in e["coverage_note"]
    assert {c["id"] for c in e["components"] if c["value"] is None} == {"cover", "supply", "outflow"}
    assert all("Not available" in c["sentence"] for c in e["components"] if c["value"] is None)


def test_markets_without_weekly_stocks_are_refused(market):
    with pytest.raises(ValueError, match="EIA publishes no weekly crude stocks at this level"):
        T.explain(market(), "CRUDE", "P1A")
    with pytest.raises(ValueError, match="Scores cover gasoline, distillate, jet fuel, crude, ULSD and resid"):
        T.explain(market(), "ETHANOL", "US")


def test_a_part_without_a_score_gives_the_true_reason():
    """A figure that EIA printed is not one that EIA left out. Production by PADD starts in 2010, so in 2012 it was there and had no normal yet."""
    part = {c.id: c for c in T.COMPONENTS}
    say = lambda id, value, region="P1": T._sentence(part[id], value, None, region, "GASOLINE")
    assert say("supply", 1361.0) == say("cover", 14.0) == "Not counted: fewer than three earlier years to compare with."
    assert "did not report" in say("supply", None) and "no outflow to divide stocks by" in say("cover", None)
    assert "only stocks" in say("supply", None, "P1A")


def test_sentences_name_the_parts_in_plain_words():
    lead = lambda part: T._headline("DISTILLATE", "P1", 70.0, "Tight", [{"id": part, "points": 12.0}])
    assert "Days of cover pull hardest towards the tight side" in lead("cover") and "Supply pulls hardest" in lead("supply")
    missing = [{"id": c, "tightness": None, "weight": 10.0} for c in ("cover", "supply", "outflow")]
    assert T._coverage_note("P1A", missing, 60.0).startswith("No data for days of cover, supply and outflow.")


def test_regional_crude_is_described_as_net_of_what_left():
    """A PADD's crude supply is runs plus stock change. The Gulf Coast exports millions of barrels a day, so it is not all crude that arrived."""
    assert "less crude that was exported or shipped" in T.definition("supply", "CRUDE", "P3") and "exported or shipped" in T.definition("cover", "CRUDE", "P3")
    assert "exported" not in T.definition("supply", "CRUDE", "US") and any("For crude, supply is implied" in x for x in T.LIMITATIONS)


# --- Real data ---------------------------------------------------------------
@pytest.mark.data
@pytest.mark.parametrize("product, region", [("DISTILLATE", "P1"), ("CRUDE", "P5"), ("JET", "US")])
def test_the_score_matches_a_calculation_by_hand(repo, product, region):
    d, total = F.lines(repo, product, region), 0.0
    measures = {"inventories": d["stocks"], "cover": F.cover(repo, product, region), "momentum": d["stocks"].diff(4),
                "supply": d["supply"].rolling(4).mean(), "outflow": d["outflow"].rolling(4).mean()}
    for name, weight, high_is_tight in (("inventories", 0.35, False), ("cover", 0.25, False), ("momentum", 0.20, False), ("supply", 0.10, False), ("outflow", 0.10, True)):
        percentile = seasonal_table(measures[name].dropna(), "W")["percentile"].iloc[-1]
        total += weight * (percentile if high_is_tight else 100 - percentile)
    assert T.explain(repo, product, region)["score"] == pytest.approx(total)


@pytest.mark.data
def test_a_past_view_gives_the_score_the_history_shows(repo):
    then, now = T.explain(repo.view("2022-10-20"), "DISTILLATE", "P1"), T.explain(repo, "DISTILLATE", "P1", at="2022-10-14")
    assert then["at"] == now["at"] == "2022-10-14" and then["score"] == pytest.approx(now["score"])
    assert then["score"] > 80, "East Coast distillate stocks were at their lowest for the season in October 2022"


@pytest.mark.data
def test_the_animation_covers_every_market_in_whole_numbers(repo):
    h, (scores, _) = T.tracks(repo), T.panel(repo)
    assert len(h["tracks"]) == 30 and all(len(t["scores"]) == len(h["dates"]) for t in h["tracks"])
    assert all(s is None or (isinstance(s, int) and 0 <= s <= 100) for t in h["tracks"] for s in t["scores"])
    last = {(t["product"], t["region"]): t["scores"][-1] for t in h["tracks"]}
    assert last == {c: round(v) for c, v in scores.iloc[-1].items()}
    assert {(g["product"], g["region"]) for g in h["gaps"] if g["end"] == h["dates"][-1]} == {(p, r) for p in ("GASOLINE", "DISTILLATE") for r in ("P1A", "P1B", "P1C")}


@pytest.mark.data
def test_the_board_and_the_detail_agree(repo):
    cell = next(c for c in T.board(repo) if (c["product"], c["region"]) == ("GASOLINE", "P3"))
    e = T.explain(repo, "GASOLINE", "P3")
    assert cell["score"] == pytest.approx(e["score"]) and cell["change_4w"] == pytest.approx(e["change_4w"])
    lead = max(e["components"], key=lambda c: abs(c["points"]))
    assert cell["lead"] == lead["id"] and cell["lead_points"] == pytest.approx(lead["points"])


@pytest.mark.data
def test_the_board_and_the_detail_rank_a_tie_alike(repo):
    """With all the weight on one part, many past weeks have exactly the same score. The two screens used to rank such a week differently."""
    only = T.parse_weights("inventories:1")
    ties = 0
    for cell in T.board(repo, weights=only):
        e, past = T.explain(repo, cell["product"], cell["region"], weights=only), T.history(repo, cell["product"], cell["region"], only)["score"].dropna()
        assert cell["percentile"] == e["distribution"]["percentile"]
        ties += int((past.round(9) == round(cell["score"], 9)).sum() > 1)
    assert ties > 10


# --- Prices ------------------------------------------------------------------
def test_the_price_sentence_never_turns_the_score_into_a_forecast():
    link = lambda c, low, high: {"weeks": 800, "correlation": c, "low": low, "high": high}
    assert "weaker prices, not stronger ones" in T._later(link(-0.2, -0.3, -0.1), "Gulf Coast ULSD", 4)
    assert "said nothing reliable" in T._later(link(0.05, -0.1, 0.2), "Gulf Coast ULSD", 4)
    assert "not a forecast" in T._later(link(0.2, 0.1, 0.3), "Gulf Coast ULSD", 4)
    assert "-0.00" not in T._later(link(-0.2, -0.3, -0.001), "Gulf Coast ULSD", 4)
    assert "too little history" in T._later(link(None, None, None), "Gulf Coast ULSD", 4)


def test_the_price_sentence_claims_no_more_than_its_figures_show():
    """A range shown as -0.28 to 0.00 touches zero, so the words must not claim a link."""
    link = {"weeks": 800, "correlation": -0.14, "low": -0.28, "high": -0.001}
    assert "said nothing reliable" in T._later(link, "Gulf Coast ULSD", 4) and "no clear link" in T._same_time(link, "Gulf Coast ULSD less WTI")


@pytest.mark.data
def test_a_past_view_says_that_the_price_test_looked_ahead(repo):
    then, now = (T.explain(r, "DISTILLATE", "P1")["price_test"]["later_sentence"] for r in (repo.view("2022-10-20"), repo))
    assert then.startswith(now) and "after the date you chose" in then and "after the date you chose" not in now
