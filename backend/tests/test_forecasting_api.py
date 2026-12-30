"""The forecast endpoints on the real dataset and the trained models."""

import math
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from barrel.analytics import brief_forecasts as BF
from barrel.api.main import create_app
from barrel.api.routers import forecasts as R
from barrel.forecasting import forward as F
from barrel.forecasting import models as M
from barrel.forecasting import shared as X
from barrel.forecasting import steo as S
from barrel.forecasting import weekly as W
from barrel.forecasting.registry import Registry
from barrel.forecasting.targets import HORIZONS, MEASURES, TARGETS, groups

pytestmark = pytest.mark.data


@pytest.fixture(scope="module")
def client():
    if set(Registry().names()) != set(MEASURES) or Registry("forward").names() != ["balance"]:
        pytest.skip("No trained models yet. Run: python -m barrel.forecasting.train")
    app = create_app()
    assert "forecasts" not in app.state.failed_routers
    return TestClient(app)


def get(client, path, status=200, **query):
    r = client.get(f"/api/forecast/{path}", params=query)
    assert r.status_code == status, r.text
    return r.json()


# -- fan ------------------------------------------------------------------------
@pytest.mark.parametrize("measure,product,region", [("stocks", "DISTILLATE", "P1"), ("stocks", "CRUDE", "US"), ("product_supplied", "GASOLINE", "US"), ("production", "JET", "P3"),
                                                    ("imports", "GASOLINE", "P1"), ("exports", "DISTILLATE", "US"), ("refinery_inputs", "CRUDE", "P2"), ("utilization", "CRUDE", "P3"), ("exports", "CRUDE", "US"), ("production", "CRUDE", "US")])
def test_fan(client, repo, measure, product, region):
    x = get(client, "fan", measure=measure, product=product, region=region)
    assert x["available"] and x["last"]["data_class"] == "REPORTED" and x["last"]["period"] == f"{repo.latest_period('W'):%Y-%m-%d}"
    assert [p["horizon"] for p in x["points"]] == list(HORIZONS) and x["history"]["dates"][-1] == x["last"]["period"]
    for p in x["points"]:
        assert p["value"]["data_class"] == "FORECAST" and p["actual"] is None
        assert p["low95"] <= p["low80"] <= p["value"]["value"] <= p["high80"] <= p["high95"]
        assert sum(d["effect"] for d in p["drivers"]) == pytest.approx(p["change"], abs=1e-6)
        assert not p["is_rule"] or {d["name"] for d in p["drivers"]} <= {"Recent moves", "Time of year"}          # a plain rule smooths nothing
        assert {r["id"] for r in p["rules"]} >= {"last_value", "average_change"} and p["verdict"].endswith(".")
        tested = next(r for r in get(client, "validation", measure=measure)["rows"] if r["key"] == x["key"] and r["horizon"] == p["horizon"])
        assert min(r["average_miss"] for r in p["rules"]) == pytest.approx(tested["rule_miss"]), "the misses beside the forecast are those of the accuracy table"
    assert repo.get(x["key"]).iloc[-1] == pytest.approx(x["last"]["value"])
    lineage = client.get("/api/lineage", params={"ref": x["last"]["ref"]})
    assert lineage.status_code == 200


def test_fan_for_a_past_date_uses_the_stored_forecast(client, repo):
    x = get(client, "fan", measure="stocks", product="DISTILLATE", region="P1", as_of="2024-06-01")
    assert not x["live"] and "including later ones" in x["basis"] and x["last"]["period"] == "2024-05-24" and x["history"]["dates"][-1] == "2024-05-24" and all(p["actual"] is None for p in x["points"])
    first = x["points"][0]
    assert first["date"] == "2024-05-31"
    stored = Registry().current("stocks").table("backtest", filters=[("key", "==", x["key"]), ("horizon", "==", 1)]).set_index("week").loc["2024-05-24"]
    assert first["value"]["value"] == pytest.approx(stored[Registry().current("stocks").entry(x["key"], 1)["chosen"]], rel=1e-5)


def test_fan_can_start_from_an_earlier_report_and_shows_what_followed(client, repo):
    same = dict(measure="stocks", product="DISTILLATE", region="US")
    x, reported = get(client, "fan", **same, at="2026-06-08"), repo.get("W.stocks_end.DISTILLATE.US")
    assert not x["live"] and x["last"]["period"] == x["history"]["dates"][-1] == x["outcome"]["dates"][0] == "2026-06-05"
    assert [p["actual"] for p in x["points"]] == pytest.approx([float(reported[p["date"]]) for p in x["points"]])
    # On 10 July 2026 only the first two of the four outcomes were public. The forecast is the same one.
    y = get(client, "fan", **same, at="2026-06-08", as_of="2026-07-10")
    assert [p["value"]["value"] for p in y["points"]] == pytest.approx([p["value"]["value"] for p in x["points"]])
    assert [p["actual"] is None for p in y["points"]] == [False, False, True, True] and y["outcome"]["dates"][-1] == "2026-07-03"
    newest = get(client, "fan", **same, at="2027-03-31")
    assert newest["live"] and newest["outcome"] is None and newest["last"]["period"] == f"{repo.latest_period('W'):%Y-%m-%d}"


@pytest.mark.parametrize("as_of", ["2021-10-25", "2021-12-20", "2022-01-05"])
def test_a_replay_across_the_end_of_2021_has_every_forecast(client, as_of):
    """The models were chosen on outcomes up to 2021. The forecasts made late in that year, for weeks in 2022, were once blank and read "nan"."""
    for measure, product in (("stocks", "GASOLINE"), ("exports", "CRUDE")):
        x = get(client, "fan", measure=measure, product=product, region="US", as_of=as_of)
        assert [p["horizon"] for p in x["points"]] == list(HORIZONS) and all(p["value"]["value"] is not None and p["low80"] is not None for p in x["points"])
        assert "nan" not in x["summary"]


@pytest.mark.parametrize("query,words", [
    (dict(measure="product_supplied", product="DISTILLATE", region="P1"), "United States only"),
    (dict(measure="imports", product="JET", region="P2"), "no barrels"),
    (dict(measure="stocks", product="RESID", region="US"), "no forecast"),
    (dict(measure="utilization", product="JET", region="US"), "Choose crude oil"),
    (dict(measure="stocks", product="JET", region="US", as_of="2012-05-01"), "first test forecast"),
])
def test_fan_says_why_there_is_no_forecast(client, query, words):
    x = get(client, "fan", **query)
    assert not x["available"] and words in x["reason"] and x["points"] == []


def test_unknown_names_are_refused(client):
    assert "Unknown measure" in get(client, "fan", 404, measure="nonsense")["error"]
    assert "Unknown product" in get(client, "fan", 404, product="WATER")["error"]
    assert "horizon" in get(client, "validation", 422, horizon=3)["error"]


def test_targets_list_every_choice(client):
    x = get(client, "targets")
    assert x["horizons"] == list(HORIZONS) and len(x["targets"]) == len(MEASURES) * 4 * 6
    assert all(t["available"] != bool(t["reason"]) for t in x["targets"])
    assert sum(t["available"] for t in x["targets"]) > 75


# -- validation ---------------------------------------------------------------------
@pytest.mark.parametrize("measure", list(MEASURES))
def test_validation_compares_with_every_simple_rule(client, measure):
    x = get(client, "validation", measure=measure)
    assert x["choose_years"] == [2015, 2021] and x["test_start"] == "2022-01-01" and len(x["rows"]) % 4 == 0 and x["rows"]
    for r in x["rows"]:
        assert r["n"] > 150 and r["average_miss"] <= r["rmse"] + 1e-9
        assert len(r["against"]) == (4 if r["tested"] == "Average of the best three" else 3)
        assert 0.5 < r["cover80"] <= r["cover95"] <= 1
        lowest = min([a["average_miss"] for a in r["against"]] + ([] if r["members"] else [r["average_miss"]]))      # a rule in use is one of the four
        assert r["rule_miss"] == pytest.approx(lowest) and (r["gain_pct"] > 0) == (r["average_miss"] < lowest)       # a gain is one over every simple rule
        assert "less than the best simple rule" not in r["verdict"] or r["gain_pct"] > 0
    assert "beaten every simple rule." in x["summary"] and "since 2022, the 80% range held" in x["intervals"]
    clear = sum(r["clear"] for r in x["rows"])
    assert f" In {clear} of them, the gain on the best of those rules is unlikely to be luck." in x["summary"]          # one test against one rule, so no claim about the others
    assert sum(g["clearly_better"] for g in x["by_horizon"]) == clear and "Benjamini and Hochberg" in x["summary"]
    for r in x["rows"]:
        assert r["clear"] == (r["gain_pct"] > 0 and r["p_corrected"] is not None and r["p_corrected"] < 0.05) and (r["p_value"] is None or r["p_corrected"] >= r["p_value"])
        assert "unlikely to be luck" not in r["verdict"] or r["clear"]
    before = {(e["key"], e["horizon"]): e["test"]["rule_mae"] for e in Registry().current(measure).card["models"]}   # the rule that looked best from 2015 to 2021
    for key in {r["key"] for r in x["rows"]}:                                                # one method for each series, and the rule only if it won
        series = [r for r in x["rows"] if r["key"] == key]
        ratio = sum(math.log(r["average_miss"] / before[key, r["horizon"]]) for r in series)
        assert len(series) == 4 and len({(r["is_rule"], r["switched"], r["tested"] == "Average of the best three") for r in series}) == 1
        assert series[0]["switched"] == (series[0]["tested"] == "Average of the best three" and ratio > 0)
    for h in HORIZONS:
        board = [s for s in x["scoreboard"] if s["horizon"] == h]
        assert sum(s["best"] for s in board) == 1 and sum(s["wins"] for s in board) == max(s["series"] for s in board) and len(board) >= 10
        assert all(s["relative_miss"] >= 1 - 1e-9 for s in board if s["is_rule"])                                    # no rule beats the best rule
    assert sum(g["forecasts"] for g in x["by_horizon"]) == len(x["rows"]) == sum(g["forecasts"] for g in x["by_region"])


def test_the_count_of_clear_gains_allows_for_every_weekly_forecast_tested(client):
    """Hundreds of comparisons let some lucky ones through. The table, the fan and the side panel must use one corrected answer."""
    rows = [r for measure in MEASURES for r in get(client, "validation", measure=measure)["rows"]]
    p = sorted(r["p_value"] for r in rows if r["p_value"] is not None)
    limit = max((x for i, x in enumerate(p, 1) if x <= 0.05 * i / len(p)), default=0.0)       # the rule of Benjamini and Hochberg in its first form
    assert {(r["key"], r["horizon"]) for r in rows if r["clear"]} == {(r["key"], r["horizon"]) for r in rows if r["gain_pct"] > 0 and r["p_value"] is not None and r["p_value"] <= limit}
    lucky = [r for r in rows if r["gain_pct"] >= 0.5 and not r["is_rule"] and not r["clear"] and r["p_value"] is not None and r["p_value"] < 0.05]
    assert lucky, "the correction changes the answer for some forecasts"
    r = lucky[0]
    fan = get(client, "fan", measure=next(m for m, ts in groups().items() if r["key"] in {t.key for t in ts}), product=r["product"], region=r["region"])
    point = next(x for x in fan["points"] if x["horizon"] == r["horizon"])
    assert point["verdict"] == r["verdict"] and r["verdict"].endswith("The gain is small enough to be luck.")
    assert client.get("/api/lineage", params={"ref": point["value"]["ref"]}).json()["model"]["record"] == r["verdict"]


def test_every_live_figure_comes_from_the_method_in_use(client, repo):
    """Where a simple rule is in use, all readers must show the rule. The stored table holds the models' forecasts beside it."""
    registry, checked = Registry(), 0
    fb = X.builder(repo)
    for measure in MEASURES:
        bundle = registry.current(measure)
        for key in dict.fromkeys(e["key"] for e in bundle.card["models"] if e["model"] != "blend"):
            target, checked = TARGETS[key], checked + 1
            fan = {p["horizon"]: p for p in get(client, "fan", measure=measure, product=target.product, region=target.region)["points"]}
            levels, stored, inputs = W.levels(repo, target, registry, fb), BF._stored(bundle, repo.latest_period("W"))[key], BF._Inputs(repo)
            for h in HORIZONS:
                entry, d = bundle.entry(key, h), fb.build(target, h)
                says = {name: float(d.to_level(moves)[-1]) for name, moves in M.baseline_moves(d, fb.grid(key)).items()}      # worked out from EIA's figures alone
                rule = pytest.approx(says[entry["model"]])
                assert fan[h]["value"]["value"] == rule == levels[h] and fan[h]["is_rule"] and BF._now(repo, measure, bundle, {}, inputs, h, (key,))[key] == rule
                assert client.get("/api/lineage", params={"ref": fan[h]["value"]["ref"]}).json()["value"] == rule
                if h in stored:                                                            # the brief compares today's figure with earlier ones of the same method
                    assert stored[h].iloc[-1] == pytest.approx(says[entry["model"]], rel=1e-5)
    assert checked, "a simple rule is in use for some series"


def test_the_summary_claims_nothing_where_a_rule_is_in_use(client):
    x = get(client, "validation", measure="stocks", product="DISTILLATE", region="US")
    if not all(r["is_rule"] for r in x["rows"]):
        pytest.skip("After the last training a model serves this series.")
    assert x["summary"].startswith("Closing stocks: since 2022, none of 4 forecasts has beaten every simple rule.") and "luck" not in x["summary"]


def test_validation_for_one_series_shows_every_model_and_the_record(client):
    x = get(client, "validation", measure="stocks", product="DISTILLATE", region="P1", horizon=4)
    assert len(x["features"]) == len(set(x["features"])) > 30                                # no input is named twice
    assert {m["id"] for m in x["models"]} >= {"blend", "ridge", "boosting", "forest", "ets", "sarimax", "last_value", "seasonal_naive", "average_change", "rolling_mean"}
    h = x["history"]
    assert h["actual"]["dates"] == h["forecast"]["dates"] and len(h["actual"]["dates"]) > 600
    test = [(a, f) for d, a, f in zip(h["actual"]["dates"], h["actual"]["values"], h["forecast"]["values"]) if d >= "2022-02-01" and a is not None]
    row = next(r for r in x["rows"] if r["horizon"] == 4)
    assert sum(abs(a - f) for a, f in test) / len(test) == pytest.approx(row["average_miss"], rel=0.02)      # the chart and the table tell the same story


@pytest.mark.parametrize("as_of,newest,last", [("2024-06-01", "2024-05-24", "2024-06-21"), ("2019-03-06T09:00", "2019-02-22", "2019-03-22")])
def test_the_record_for_a_past_date_ends_with_the_forecast_of_that_date(client, as_of, newest, last):
    """A forecast made later starts from later figures, so it would give them away."""
    choice = {"measure": "stocks", "product": "DISTILLATE", "region": "P1", "horizon": 4}
    now, then = get(client, "validation", **choice)["history"], get(client, "validation", **choice, as_of=as_of)["history"]
    n, number = len(then["forecast"]["dates"]), lambda line: np.array(line["values"], dtype=float)
    assert then["forecast"]["dates"][-1] == last and [d for d, v in zip(then["actual"]["dates"], then["actual"]["values"]) if v is not None][-1] == newest
    for line in ("forecast", "low80", "high80", "rule"):
        assert then[line]["dates"] == now[line]["dates"][:n]
        np.testing.assert_allclose(number(then[line]), number(now[line])[:n])                                        # the bands of that time too


# -- forward balance ------------------------------------------------------------------
def _rows(x):
    return {r["id"]: r for r in x["rows"]}


@pytest.mark.parametrize("product,region", [("JET", "US"), ("CRUDE", "P2")])
def test_forward_accuracy_is_held_against_every_simple_rule(client, repo, product, region):
    x = get(client, "forward-balance", product=product, region=region)
    tests = Registry("forward").current("balance").table("metrics", filters=[("product", "==", product), ("region", "==", region), ("period", "==", "test")]).set_index(["item", "lead"])
    shown = [(r["id"], a) for r in x["rows"] for a in r["accuracy"]]
    assert len(shown) >= 20
    for item, a in shown:
        lowest = tests.loc[(item, a["lead"]), ["mae_last_value", "mae_last_year", "mae_average"]].min()
        assert a["rule_miss"] == pytest.approx(lowest) and (a["gain_pct"] is None or (a["gain_pct"] > 0) == (a["average_miss"] < lowest))
    # Five-year averages: the same month of the five years before, and of a published month only.
    reported, at = repo.get(f"M.stocks_end.{product}.{region}"), len(x["months"]) - 1
    month, cell = x["months"][at]["month"], _rows(x)["stocks_end"]["cells"][at]
    assert cell["normal"] == pytest.approx(sum(float(reported[f"{int(month[:4]) - y}{month[4:]}"]) for y in range(1, 6)) / 5)


def test_the_headline_says_when_a_simple_rule_was_closer(client):
    """A trader reads the sentence first. It must not leave the better rule to the table."""
    found = {True: 0, False: 0}
    for product in ("DISTILLATE", "JET"):
        for region in ("US", "P1", "P2", "P5"):
            x = get(client, "forward-balance", product=product, region=region)
            row = _rows(x)["stocks_end"]
            last = row["accuracy"][-1]
            lost = last["lead"] == 6 and last["gain_pct"] < -0.5
            # Where a rule sets the figure, the headline names that one instead. The test of closing stocks below checks it.
            assert ("a simple rule (the" in x["summary"]) == (lost and not row["switched"]) and last["rule"] != "Five-year average"
            found[lost] += 1
    assert found[False]                                                                      # the sentence is not there for every market
    then = get(client, "forward-balance", product="DISTILLATE", region="US", as_of="2020-06-05")
    assert "since 2022" not in then["summary"].lower()                                       # a view of 2020 must not know it


def test_a_month_ahead_says_why_it_differs_from_the_weekly_forecast(client, repo):
    """The monthly survey stands above or below the weekly one, and the balance adds the usual difference."""
    week, month = repo.get("W.stocks_end.DISTILLATE.P1"), repo.get("M.stocks_end.DISTILLATE.P1").tail(12)
    days = pd.date_range(week.index[0], week.index[-1])
    daily = week.reindex(days).interpolate()
    usual = float((month - daily.reindex(month.index)).mean())
    how = _rows(get(client, "forward-balance", product="DISTILLATE", region="P1"))["stocks_end"]["how"]
    assert f"{'plus' if usual > 0 else 'minus'} {abs(usual):.2f} MMbbl: the monthly survey stood that far {'above' if usual > 0 else 'below'} the weekly one" in how


def test_the_text_about_past_months_and_changed_lines_is_true(client):
    x = get(client, "forward-balance", product="CRUDE", region="P2")
    done = [m for m in x["months"] if m["kind"] == "estimated"]
    assert ("from weekly reports, or from the usual pattern of a line without one." in x["basis"]) == bool(done)
    rows, order = _rows(x), [r["id"] for r in x["rows"]]
    assert order.index("stocks_commercial") == order.index("stocks_end") + 1                 # "of which" stands under the figure that it is a part of
    assert "Until December 2021 this line also held the transfers" in rows["adjustments"]["note"] and "only since January 2022" in rows["transfers"]["how"]
    assert "Until December 2021" not in "".join(r["note"] for r in get(client, "forward-balance", product="JET", region="US")["rows"])


def test_a_blank_month_is_not_a_zero_in_net_imports():
    values = pd.DataFrame({"imports": [700.0, np.nan, 650.0], "exports": [500.0, 520.0, np.nan]}, index=pd.date_range("2026-07-31", periods=3, freq="ME"))
    net = R._forward_history(None, SimpleNamespace(values=values, product="GASOLINE"), "US")[S.NET_IMPORTS]
    assert net.iloc[0] == 200.0 and net.iloc[1:].isna().all()


@pytest.mark.parametrize("product", ["DISTILLATE", "CRUDE"])
def test_forward_balance_adds_up_on_screen(client, product):
    """Check the numbers a user sees, not the solver."""
    seen = {region: get(client, "forward-balance", product=product, region=region) for region in ("US", "P1", "P2", "P3", "P4", "P5")}
    months = seen["US"]["months"]
    ahead = [i for i, m in enumerate(months) if m["kind"] != "reported"]
    assert [m["lead"] for m in months if m["kind"] == "forecast"][-1] == 6
    for region, x in seen.items():
        rows = _rows(x)
        assert x["months"] == months and max(gap for name, gap in x["checks"].items() if name != "data_class") < 0.01
        for i in ahead:
            value = lambda id: rows[id]["cells"][i]["value"]
            assert value("total_supply") - value("total_disposition") == pytest.approx(value("stock_change"), abs=0.01)
            assert sum(r["sign"] * r["cells"][i]["value"] for r in x["rows"] if r["sign"]) == pytest.approx(value("stock_change"), abs=0.01)
            days = int(months[i]["month"][-2:])
            assert value("stocks_end") - value("stocks_begin") == pytest.approx(value("stock_change") * days / 1000, abs=0.01)
            assert rows["stocks_end"]["cells"][i]["data_class"] == ("ESTIMATED" if months[i]["kind"] == "estimated" else "FORECAST")
    for i in ahead:
        for line in ("stocks_end", "refinery_inputs" if product == "CRUDE" else "product_supplied"):
            assert sum(_rows(seen[p])[line]["cells"][i]["value"] for p in ("P1", "P2", "P3", "P4", "P5")) == pytest.approx(_rows(seen["US"])[line]["cells"][i]["value"], abs=0.02)
        assert sum(_rows(seen[p])["net_receipts"]["cells"][i]["value"] for p in ("P1", "P2", "P3", "P4", "P5")) == pytest.approx(0, abs=0.01)


def test_forward_balance_shows_eia_outlook_only_when_it_was_out(client):
    now, then = get(client, "forward-balance", product="DISTILLATE", region="US"), get(client, "forward-balance", product="DISTILLATE", region="US", as_of="2024-06-01")
    assert now["steo_issued"] and any(c["steo"] is not None for c in _rows(now)["product_supplied"]["cells"])
    assert not any(c["steo"] is not None for r in then["rows"] for c in r["cells"]) and "not out yet" in then["steo_note"]
    assert then["last_month"] == "2024-03-31" and then["last_week"] == "2024-05-24"


def test_forward_balance_says_where_a_simple_rule_took_over(client):
    card = Registry("forward").current("balance").card
    now, then = get(client, "forward-balance", product="GASOLINE", region="US"), get(client, "forward-balance", product="GASOLINE", region="US", as_of="2024-06-01")
    assert {r["id"] for r in now["rows"] if r["switched"]} == set(card["switched"]["GASOLINE"]["US"]) & set(_rows(now)) | ({"stocks_end"} if "US" in card.get("stock_rules", {}).get("GASOLINE", {}) else set())
    assert all(("since 2022" in (r["how"] or "")) == r["switched"] for r in now["rows"])
    assert not any(r["switched"] for r in then["rows"])                                       # nobody knew that in 2024
    assert now["live"] and "expects" in now["summary"] and "including later ones" not in now["basis"]
    assert not then["live"] and "expected" in then["summary"] and "including later ones" in then["basis"]


def test_a_rule_that_takes_over_closing_stocks_is_shown_with_the_lines_that_make_room(client, repo):
    """From month 4 a plain rule can take over closing stocks. The screen says so, names the month and the line that takes the difference, and the balance still closes."""
    taken = [(p, r, rule) for p, regions in Registry("forward").current("balance").card.get("stock_rules", {}).items() for r, rule in regions.items()]
    if not taken:
        pytest.skip("After the last training no rule sets closing stocks.")
    for product, region, rule in taken:
        now, then = get(client, "forward-balance", product=product, region=region), get(client, "forward-balance", product=product, region=region, as_of="2024-06-01")
        row, months = _rows(now)["stocks_end"], now["months"]
        first = next(m["month"] for m in months if m["lead"] == 4)
        assert row["switched"] and row["rule_from"] == first and not _rows(then)["stocks_end"]["switched"]
        when = f"{pd.Timestamp(first):%B %Y}"
        assert f"From {when}, a simple rule takes over step by step" in row["how"] and f"decides alone: {F.STOCK_RULES[rule]}." in row["how"]
        # The headline names the rule that sets the figures. Since 2022 another rule can have done better, and the text must not give that one as the reason.
        best = row["accuracy"][-1]
        other = best["gain_pct"] < -0.5 and best["rule"] != F.rule_name(rule, "stocks_end")
        assert f"A simple rule takes over from {when} on, step by step: {F.STOCK_RULES[rule]}." in now["summary"]
        assert (f"Another simple rule ({best['rule'].lower()}) has missed even less" in now["summary"]) == other
        assert "takes most (" in row["how"] or "The difference goes into" not in row["how"]
        assert "(-" not in row["how"], "a true minus sign, as in the table beside it"
        assert max(gap for name, gap in now["checks"].items() if name != "data_class") < 0.01
        # The side panel calls a month a rule only where the rule applies.
        for m, cell in zip(months, row["cells"]):
            if m["lead"] in (3, 4):
                assert client.get("/api/lineage", params={"ref": cell["ref"]}).json()["model"]["is_rule"] == (m["lead"] == 4)


def test_forward_balance_warns_about_the_years_used_to_choose(client):
    basis = lambda day: get(client, "forward-balance", product="JET", region="US", as_of=day)["basis"]
    assert "used to choose" in basis("2019-03-01") and "used to choose" not in basis("2023-03-01")


def test_forward_balance_reported_months_match_the_balance(client):
    x = get(client, "forward-balance", product="GASOLINE", region="P1")
    cell = _rows(x)["product_supplied"]["cells"][0]
    lineage = client.get("/api/lineage", params={"ref": cell["ref"]}).json()
    assert cell["data_class"] in {"REPORTED", "DERIVED"} and lineage["value"] == pytest.approx(cell["value"])


@pytest.mark.parametrize("product,region", [("RESID", "US"), ("DISTILLATE", "P1A")])
def test_forward_balance_says_why_there_is_none(client, product, region):
    x = get(client, "forward-balance", product=product, region=region)
    assert not x["available"] and x["reason"].endswith(".") and not x["rows"]
