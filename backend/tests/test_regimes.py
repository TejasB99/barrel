import json

import numpy as np
import pandas as pd
import pytest

from barrel.analytics import regimes as G
from barrel.analytics import signal_features as F


def model(means, stay=0.9, variances=None):
    k = len(means)
    move = np.full((k, k), (1 - stay) / (k - 1))
    np.fill_diagonal(move, stay)
    return {"means": means, "variances": variances or [[1.0] * len(means[0])] * k, "transitions": move.tolist(), "start": [1 / k] * k, "center": [0.0] * len(means[0]), "scale": [1.0] * len(means[0])}


TWO = model([[-2.0, 0.0, 1.0], [2.0, 0.5, -1.0]])
THREE = model([[-2.0, 0.0, 1.0], [0.0, 0.0, 0.0], [2.0, 0.5, -1.0]], stay=0.95)


@pytest.fixture
def weeks():
    rng = np.random.default_rng(5)
    state = np.repeat([0, 1, 0, 1], 60)
    return np.array(TWO["means"])[state] + rng.normal(0, 1, (240, 3)), state


# --- The filter --------------------------------------------------------------
def test_the_filter_matches_hmmlearn_at_the_last_week(weeks):
    """At the last week, filtered and smoothed probabilities are the same thing, so hmmlearn can check ours."""
    hmm = pytest.importorskip("hmmlearn.hmm")
    m = hmm.GaussianHMM(3, covariance_type="diag")
    m.startprob_, m.transmat_, m.means_, m.covars_ = (np.array(THREE[k]) for k in ("start", "transitions", "means", "variances"))
    x, _ = weeks
    p = G.filtered(THREE, x)
    for t in (1, 40, 61, 150, 240):
        np.testing.assert_allclose(p[t - 1], m.predict_proba(x[:t])[-1], atol=1e-9)


def test_a_probability_never_uses_a_later_week(weeks):
    x, _ = weeks
    changed = x.copy()
    changed[100:] = 9.0
    np.testing.assert_array_equal(G.filtered(TWO, x)[:100], G.filtered(TWO, changed)[:100])


def test_filtering_models_together_changes_nothing(weeks):
    x, _ = weeks
    together = G.filtered_all([TWO, THREE], x)
    np.testing.assert_allclose(together[0], G.filtered(TWO, x), atol=1e-12)
    np.testing.assert_allclose(together[1], G.filtered(THREE, x), atol=1e-12)


def test_the_filter_recovers_known_regimes(weeks):
    x, state = weeks
    assert (G.filtered(TWO, x).argmax(axis=1) == state).mean() > 0.95


def test_a_missing_measure_does_not_break_the_filter(weeks):
    x, _ = weeks
    x[50:60, 1], x[70] = np.nan, np.nan
    p = G.filtered(TWO, x)
    assert np.isfinite(p).all() and np.allclose(p.sum(axis=1), 1)


# --- Reporting ---------------------------------------------------------------
def test_one_odd_week_does_not_change_the_regime():
    assert G.confirm(np.array([0, 0, 1, 0, 0, 1, 1, 1])).tolist() == [0, 0, 0, 0, 0, 0, 1, 1]
    assert G.confirm(np.array([0, 1, 2, 1, 2, 2])).tolist() == [0, 0, 0, 0, 0, 2]


def test_weeks_are_judged_by_a_model_that_had_not_seen_them():
    refits = [{"cutoff": "2019-12-27"}, {"cutoff": "2020-12-25"}]
    index = pd.DatetimeIndex(["2019-12-27", "2020-01-03", "2020-12-25", "2021-01-01"])
    assert G.in_force(refits, index).tolist() == [-1, 0, 0, 1]


def test_names_come_from_the_averages():
    assert G.name(-2.0, -1.0, 0.0) == "Very low stocks, falling"
    assert G.name(0.1, 0.1, -0.2) == "Normal stocks, steady"
    assert G.name(3.0, 0.6, 0.9) == "Very high stocks, rising, strong outflow"
    assert "short supply" in G.reading(-1, -1, -1, -1) and "weak demand" in G.reading(1, 1, -1, -1)
    for stocks in (-2, 0, 2):
        for trend in (-1, 0, 1):
            for outflow in (-1, 0, 1):
                text = G.reading(stocks, trend, outflow, 0.0)
                assert text.endswith(".") and ("falling" in text) == ("falling" in G.name(stocks, trend, outflow))


def test_a_name_that_does_not_fit_stocks_now_comes_with_a_warning():
    high, now = {"averages": {"stocks": 1.0}}, lambda z, pct: pd.Series({"stocks": z, "stocks_pct": pct})
    assert G.misfit(high, now(-1.5, -10.3)) == "The name does not fit stocks now: they are 10% below normal."
    assert G.misfit(high, now(-0.4, 0.4)) == "The name does not fit stocks now: they are close to normal."
    assert G.misfit({"averages": {"stocks": 0.0}}, now(1.6, 3.7)) == "The name does not fit stocks now: they are 4% above normal."
    for z, pct in ((0.6, 3.0), (0.4, 2.0), (3.0, 20.0), (np.nan, np.nan)):
        assert G.misfit(high, now(z, pct)) is None
    very = {"averages": {"stocks": 3.5}}                       # "Very high stocks"
    assert G.misfit(very, now(1.3, 2.0)) == "The name does not fit stocks now: they are 2% above normal."
    assert G.misfit(very, now(2.6, 9.0)) is None and G.misfit({"averages": {"stocks": -1.6}}, now(-0.9, -6.0)) is None


def test_the_headline_says_when_a_refit_redrew_the_past():
    """The path shows what BARREL reported each week. The newest model can count a longer spell, so the words must say whose count it is."""
    text = lambda shown: G._headline("CRUDE", "P2", "Low stocks, steady", 99.9, 307, None, 0.0, shown)
    assert "held for 307 weeks by the latest yearly model, and" in text(51) and "held for 307 weeks, and" in text(307)


def test_stability_counts_only_the_refits_made_by_then():
    stored = {"verdict": "unstable", "same_state_median": 62.0, "same_state_worst": 40.0, "rand_index_median": 0.5, "states_by_refit": [2, 2, 3, 4],
              "refit_dates": ["2012-12-28", "2013-12-27", "2014-12-26", "2015-12-25"], "same_state_by_refit": [96.0, 90.0, 40.0]}
    entry = {"refits": [{}] * 4, "stability": stored}
    assert G.stability_at(entry, 3) == stored | G.NO_SEARCH and "random starts" not in G.stability_sentence(G.stability_at(entry, 3))
    then = G.stability_at(entry, 2)
    assert (then["verdict"], then["same_state_median"], then["same_state_worst"], then["states_by_refit"], then["refit_dates"][-1]) == ("stable", 93.0, 90.0, [2, 2, 3], "2014-12-26")
    assert "too few yearly refits" in G.stability_sentence(G.stability_at(entry, 0))
    assert [G.rating(*x) for x in ((85, 60), (85, 59), (70, 10), (69, 60), (None, None))] == ["stable", "fairly stable", "fairly stable", "unstable", "not tested"]


def test_regimes_that_have_a_rival_are_not_called_stable():
    """Weeks can keep their regime at every refit while another set of regimes explains them just as well. The rating used to miss that."""
    search = {"starts": 20, "starts_that_agree": 35.0, "gap": 1.6}
    entry = {"refits": [{"search": search}] * 3, "stability": {"verdict": "", "same_state_median": 99.0, "same_state_worst": 98.0, "rand_index_median": 0.9, "states_by_refit": [2, 2, 2],
                                                              "refit_dates": ["2012-12-28", "2013-12-27", "2014-12-26"], "same_state_by_refit": [99.0, 98.0]}}
    then = G.stability_at(entry, 1)
    assert then["verdict"] == "unstable" and "7 of 20 random starts found these regimes, but another set fits the same weeks about as well. BARREL rates this as unstable, so do not rely" in G.stability_sentence(then)
    assert [G.rating(99, 98, gap, agree) for gap, agree in ((1.9, 100), (2, 100), (6, 20), (6, 15), (None, 100))] == ["unstable", "fairly stable", "stable", "fairly stable", "stable"]
    assert "All 20 random starts found these regimes. " in G.stability_sentence(then | {"starts_that_agree": 100.0, "gap": None})


def test_a_spell_ends_when_the_yearly_model_renames_the_regime():
    index = pd.date_range("2020-12-04", periods=8, freq="7D")
    h = pd.DataFrame({"state": [0, 0, 0, 0, 0, 0, 1, 1], "refit": [0, 0, 0, 0, 1, 1, 1, 1], "probability": 0.9}, index=index)
    runs = G.spells(h, {(0, 0): "Normal stocks, steady", (1, 0): "Low stocks, steady", (1, 1): "High stocks, steady"})
    assert [(r["name"], r["weeks"], r["from_refit"]) for r in runs] == [("Normal stocks, steady", 4, False), ("Low stocks, steady", 2, True), ("High stocks, steady", 2, False)]


# --- Training ----------------------------------------------------------------
def test_states_keep_their_ids_when_a_refit_shuffles_them():
    from barrel.analytics.train_signals import match_states

    old = np.repeat([0, 1], 50)
    assert match_states(old, 1 - old, [4, 7], 2, 9) == ([7, 4], 9)
    split = old.copy()
    split[70:] = 2                                            # the second state splits in two: the larger part keeps the id
    ids, following = match_states(old, split, [4, 7], 3, 9)
    assert ids == [4, 9, 7] and following == 10


def scaled(x):
    return (x - x.mean(axis=0)) / x.std(axis=0)


def test_the_state_count_follows_the_data(weeks):
    pytest.importorskip("hmmlearn")
    from barrel.analytics.train_signals import choose_states

    count, models, table = choose_states(scaled(weeks[0]))
    assert count == len(models[count]["means"]) == 2 and [t["states"] for t in table if t["chosen"]] == [2]
    assert min(table, key=lambda t: t["corrected_bic"])["states"] == 2 and table[0]["allowed"]


def test_starts_disagree_when_two_sets_of_regimes_fit_equally_well():
    """The second measure is the first one read backwards. Two states can follow either and fit equally well. Only four states tell every week apart."""
    pytest.importorskip("hmmlearn")
    from barrel.analytics.train_signals import choose_states

    rng = np.random.default_rng(2)
    level = np.where(np.searchsorted([20, 70, 160, 200, 260], np.arange(300), side="right") % 2, 2.0, -2.0)
    one = level + rng.normal(0, 1, 300)
    count, _, table = choose_states(scaled(np.column_stack([one, one[::-1], rng.normal(0, 1, 300)])))
    two, _, four = table
    assert two["starts_that_agree"] < 100 and two["gap"] < G.SLIGHT and not two["allowed"]
    assert G.rating(100, 100, two["gap"], two["starts_that_agree"]) == "unstable"
    assert count == 4 and four["allowed"] and four["gap"] > 10 * G.CLEAR and G.rating(100, 100, four["gap"], four["starts_that_agree"]) == "stable"


def test_a_state_cannot_shrink_onto_one_value(weeks):
    """With a hard limit, extreme weeks shared one value and became a state of their own. The variance has a floor now, and the scores have no limit."""
    pytest.importorskip("hmmlearn")
    from barrel.analytics.train_signals import VARIANCE_FLOOR, fit_states

    x = weeks[0].copy()
    x[200:230, 0] = 4.0
    model, *_ = fit_states(scaled(x), 3)
    assert np.min(model["variances"]) >= VARIANCE_FLOOR - 1e-9
    z = np.array([-30.0, -4.0, -2.0, -0.5, 0.0, 1.9, 2.0, 2.001, 4.0, 5.0, np.nan])
    soft = G.soften(z)
    assert (np.diff(soft[:-1]) > 0).all() and np.isnan(soft[-1]) and soft[2:7].tolist() == z[2:7].tolist() and soft[7] == pytest.approx(2.001, abs=1e-5)


def test_the_number_of_regimes_changes_only_for_a_clear_reason():
    from barrel.analytics.train_signals import pick_count

    trial = lambda states, bic, allowed=True, gap=8.0, smallest=20.0: {"states": states, "corrected_bic": bic, "allowed": allowed, "gap": gap, "smallest_state": smallest}
    assert pick_count([trial(2, 100), trial(3, 95)]) == 3
    assert pick_count([trial(2, 100), trial(3, 95)], last=2) == 2                       # better, but not clearly
    assert pick_count([trial(2, 100), trial(3, 93)], last=2) == 3
    assert pick_count([trial(2, 100), trial(3, 93, allowed=False, gap=4.0)], last=3) == 3     # still ahead of its rivals
    assert pick_count([trial(2, 100), trial(3, 93, allowed=False, gap=1.0)], last=3) == 2     # another set of three now fits as well
    assert pick_count([trial(2, 100, allowed=False, gap=0.5), trial(3, 93, allowed=False, gap=1.0)]) == 2


# --- Real data ---------------------------------------------------------------
@pytest.mark.data
def test_a_past_view_shows_the_regime_the_history_shows(repo):
    """The regime shown for October 2022 must be the one a user would have seen then."""
    then, now = G.explain(repo.view("2022-10-20"), "DISTILLATE", "P1"), G.explain(repo, "DISTILLATE", "P1", at="2022-10-14")
    for key in ("at", "state", "name", "headline", "caution", "spells", "state_by_week", "weeks_in_state", "stability"):
        assert then[key] == now[key], key
    assert then["probability"] == pytest.approx(now["probability"]) and then["model"]["cutoff"] < "2022-01-01"


@pytest.mark.data
def test_a_past_view_does_not_know_later_refits(repo):
    """By June 2016 the US crude model had been refitted four times, and it had been stable. The later refits that broke it were not known."""
    then, now = G.explain(repo.view("2016-06-30"), "CRUDE", "US"), G.explain(repo, "CRUDE", "US")
    s = then["stability"]
    assert then["model"]["refits"] == len(s["refit_dates"]) == len(s["same_state_by_refit"]) + 1 < now["model"]["refits"] and s["refit_dates"][-1] < "2016"
    assert s["same_state_worst"] == min(s["same_state_by_refit"]) and f"refitted {len(s['refit_dates'])} times" in G.stability_sentence(s)


@pytest.mark.data
def test_every_misfit_is_flagged_on_the_board_too(repo):
    """In a table, a name such as High stocks stands alone. Where stocks stand elsewhere, the cell must say so."""
    flagged = 0
    for product in ("GASOLINE", "DISTILLATE", "JET", "CRUDE"):
        for c in G.board(repo, product):
            e = G.explain(repo, product, c["region"])
            assert c["caution"] == e["caution"] and (e["caution"] is None) == ("does not fit" not in e["headline"])
            words, pct = c["name"].lower(), c["stocks_pct"]
            if ("low stocks" in words and pct > 5) or ("high stocks" in words and pct < -5):
                flagged += 1
                assert c["caution"], (product, c["region"])
    assert flagged or all(c["caution"] is None or "%" in c["caution"] or "close to normal" in c["caution"] for c in G.board(repo, "GASOLINE"))


@pytest.mark.data
@pytest.mark.parametrize("product", ["GASOLINE", "DISTILLATE", "JET", "CRUDE"])
def test_every_market_has_a_regime_and_a_stability_verdict(repo, product):
    cells = G.board(repo, product)
    assert [c["region"] for c in cells] == list(F.FULL_REGIONS) and len({c["at"] for c in cells}) == 1
    for c in cells:
        e = G.explain(repo, product, c["region"])
        assert sum(s["probability"] for s in e["states"]) == pytest.approx(100) and e["stability"]["verdict"] in {"stable", "fairly stable", "unstable"}
        assert len(e["dates"]) == len(e["state_by_week"]) == len(e["stocks_pct_by_week"]) == sum(s["weeks"] for s in e["spells"])
        assert c["weeks_in_state"] >= 1 and "BARREL rates this as" in G.stability_sentence(e["stability"])


@pytest.mark.data
def test_outflow_percentages_are_shares_of_all_that_leaves(repo):
    """Most East Coast jet fuel arrives from other regions. A percentage of what is left after those receipts would exaggerate every change."""
    for product, region, net in (("JET", "P1", True), ("DISTILLATE", "P1", True), ("DISTILLATE", "US", False), ("CRUDE", "P5", False)):
        d = F.lines(repo, product, region)
        four = d["outflow"].rolling(4).mean()
        usual = F.SeasonalPanel(four.to_frame()).average().iloc[-1, 0]
        whole = usual + (F.receipts_12m(repo, product, region).iloc[-1] if net else 0.0)
        assert G.inputs(repo, product, region)["outflow_pct"].iloc[-1] == pytest.approx(100 * (four.iloc[-1] - usual) / whole), (product, region)
        assert whole > 2 * usual or not net, "the East Coast receives more than it needs from elsewhere"


@pytest.mark.data
@pytest.mark.parametrize("product", ["GASOLINE", "DISTILLATE", "JET", "CRUDE"])
def test_a_name_never_contradicts_the_percentage_beside_it(repo, product):
    """Outflow can be below the middle of comparable weeks and above their average. Such a regime is called neither weak nor strong."""
    for region in F.FULL_REGIONS:
        for s in G.explain(repo, product, region)["states"]:
            assert s["steps"]["outflow"] * s["outflow_pct"] >= 0, (region, s["name"], s["outflow_pct"])
            assert ("weak outflow" in s["name"], "strong outflow" in s["name"]) == (s["steps"]["outflow"] < 0, s["steps"]["outflow"] > 0)


@pytest.mark.data
def test_stored_models_are_plain_and_dated():
    for path in F.model_dir().glob("regimes_*.json"):
        for entry in json.loads(path.read_text(encoding="utf-8"))["models"].values():
            assert entry["created_at"] and entry["dataset"] and all(r["cutoff"] < entry["trained_to"] for r in entry["refits"])


def test_markets_without_flows_are_refused(make_repo):
    with pytest.raises(ValueError, match="No regimes for distillate in the Central Atlantic"):
        G.explain(make_repo({("W", "stocks_end", "DISTILLATE", "US"): pd.Series([1.0], index=pd.DatetimeIndex(["2026-01-02"]))}), "DISTILLATE", "P1B")
