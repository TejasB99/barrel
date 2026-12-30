"""The defaults of a scenario rest on what happened after past shortages. These tests hold that evidence, and what follows from it.

The market is made up (see ``scenario_market.py``), so the answers can be worked out by hand. The tests marked ``data`` ask
the real dataset whether the defaults still agree with it.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
import scenario_market as K
from test_scenario_engine import CUT, LESS_IMPORTS, OUTAGE, gap, line, market, run, scenario  # noqa: F401

from barrel.core.taxonomy import PADDS
from barrel.scenario import baseline as BL
from barrel.scenario import engine as N
from barrel.scenario import evidence as E
from barrel.scenario import results as O
from barrel.scenario import templates as T
from barrel.scenario import track_record as TR
from barrel.scenario.responses import PACE, room
from barrel.scenario.shocks import Hurricane, P, R, Scenario

LOST = 300 * 0.90                                               # kb/d of crude that the plant of ``OUTAGE`` runs
AT_ONCE = {"id": N.PASSED_AFTER, "central": 0}
ALIKE = {"id": N.EXPORTS_FIRST, "central": 1}
BUYERS = {"P1": 800, "P2": 200, "P5": 40}                       # kb/d of distillate that the Gulf Coast ships, beside 900 of local demand and 1,200 of exports


def levers(repo, *shocks, **kw) -> dict[str, dict]:
    return {x["id"]: x for x in O.lever_rows(run(repo, *shocks, **kw))}


# ---------------------------------------------------------------------------
# What past losses show
# ---------------------------------------------------------------------------
def test_autumn_maintenance_does_not_count_as_storm_damage(make_repo, monkeypatch):
    """Runs fall by 600 kb/d in the autumn of every year. Harvey took 30%, 15% and 6% of 9,000 kb/d in three weeks, and nothing more."""
    autumn = lambda key, s: s - 600.0 * s.index.month.isin([9, 10]) if key == ("W", "refinery_inputs", "CRUDE", "P3") else s
    seen = E.storm_history(K.market(make_repo, monkeypatch, "maintenance", autumn))
    assert seen.lost["Harvey"] == pytest.approx(9000 * 0.30 * 1.7 * 7 / 1000, rel=0.02) and seen.worst["Harvey"] == pytest.approx(30, abs=2.5)
    assert "against the usual for the season" in seen.sentence


def test_the_pace_is_the_part_of_a_loss_that_supply_makes_up_in_a_month(make_repo):
    """In this market, refineries always make up exactly half of a month's loss in the month after."""
    months, data, rng = pd.date_range("2003-01-31", "2025-04-30", freq="ME"), {}, np.random.default_rng(1)
    days = months.days_in_month.to_numpy()
    for region in PADDS:
        for product, made in {"GASOLINE": "GASOLINE_FIN", "DISTILLATE": "DISTILLATE", "JET": "JET"}.items():
            loss = rng.normal(size=len(months))                                              # MMbbl of extra demand
            supply = 1000.0 + np.r_[0.0, 0.5 * loss[:-1]] * 1000 / days
            data["M", "refinery_production", made, region] = pd.Series(supply, index=months)
            data["M", "stocks_end", product, region] = pd.Series(100 + np.cumsum(np.r_[0.0, 0.5 * loss[:-1]] - loss), index=months)
    found = E.pace(make_repo(data))
    assert found.markets == 15 and found.months > 150 and 48 < found.low <= found.central <= found.high < 52         # the first years have fewer than five years before them


def test_a_short_history_gives_an_assumption_and_says_so(market):  # noqa: F811
    r = run(market, LESS_IMPORTS)
    assert "BARREL's assumption" in r.ctx.book.items[PACE].basis and r.ctx.book.items[PACE].central == 50
    assert E.shared_losses(market) is None and E.squeeze(market) is None and not any("2022" in t for t in O.build(market, r)["limits"])


# ---------------------------------------------------------------------------
# Who goes without
# ---------------------------------------------------------------------------
def test_buyers_share_a_loss_unless_the_user_says_otherwise(market):  # noqa: F811
    assert Scenario.model_validate({"shocks": [OUTAGE]}).share_loss
    assert all(s.share_loss for t in T.templates(market) for s in t.scenarios)


def test_buyers_get_less_only_after_a_week(market):  # noqa: F811
    """Until then the region's own tanks cover the whole loss. In the end every buyer has lost its part and no barrel has two owners."""
    r = run(market, OUTAGE, responses=[], share_loss=True, overrides=[ALIKE])
    a = r.ctx.book.items[N.PASSED_AFTER]
    assert (a.low, a.central, a.high) == (0, 7, 18) and "18.5 days" in a.basis
    lost, total = 0.30 * LOST, 900 + 1200 + sum(BUYERS.values())
    own, east = gap(r, "P3", "DISTILLATE"), gap(r, "P1", "DISTILLATE")
    assert own[7] == pytest.approx(-lost * 7 / 1000) and not east[:8].any()
    assert east[21:] == pytest.approx(-lost * 14 / 1000 * 800 / total) and own[21:] == pytest.approx(-lost * 14 / 1000 * 900 / total)
    assert own.min() == pytest.approx(own[14]) and own[14] < own[-1]                         # the tanks fill again while the buyers still wait


def test_exports_take_a_larger_part_of_a_loss_than_other_regions(market):  # noqa: F811
    r = run(market, OUTAGE, responses=[], share_loss=True, overrides=[AT_ONCE, {"id": N.EXPORTS_FIRST, "central": 3}])
    lost, total = 0.30 * LOST * 14 / 1000, 900 + 3 * 1200 + sum(BUYERS.values())
    assert line(r, "exports", "P3", "DISTILLATE").sum() / 1000 == pytest.approx(-lost * 3 * 1200 / total)
    assert {o: gap(r, o, "DISTILLATE")[-1] for o in BUYERS} == pytest.approx({o: -lost * v / total for o, v in BUYERS.items()})
    x = O.build(market, r)
    table = next(d for d in x["downstream"] if d["product"] == "DISTILLATE")
    share = {y["region"] or y["kind"]: y["share_pct"] for y in table["rows"]}
    assert share == pytest.approx({"P3": 90000 / total, "exports": 360000 / total, **{o: 100 * v / total for o, v in BUYERS.items()}}) and "3 times as much as shipments" in table["note"]


def test_a_closed_port_counts_towards_what_buyers_abroad_lose(market):  # noqa: F811
    """The storm keeps all exports back for five days and takes 30% of the runs for 30. Without this rule, buyers abroad would go short twice."""
    port = dict(type="hurricane", region="P3", days=5, refining_pct=0, imports_pct=0, exports_pct=100, movements_pct=0, crude_output_pct=0, other_recovery_days=0)
    plants = dict(type="utilization_cut", region="P3", points=30 * 9000 / 9800, days=30)
    exports = lambda *shocks, **kw: line(run(market, *shocks, responses=[], share_loss=True, overrides=[AT_ONCE, ALIKE], **kw), "exports", "P3", "DISTILLATE").sum() / 1000
    closed, short, both = exports({**port, "refining_pct": 0.1, "days": 5}), exports(plants), exports(port, plants)
    assert short == pytest.approx(-0.30 * 9000 * 0.30 * 30 / 1000 * 1200 / 3140) and closed == pytest.approx(-1200 * 5 / 1000, rel=0.01)
    assert both == pytest.approx(min(closed, short), rel=0.01)                                 # the larger of the two, and not their sum


def test_a_region_that_shares_its_loss_does_not_cut_exports_again(market):  # noqa: F811
    shared, alone = (levers(market, OUTAGE, share_loss=x)["exports-p3-distillate"] for x in (True, False))
    assert not shared["enabled"] and "take their part of the lost refinery output already" in shared["basis"]
    assert alone["enabled"] and "take their part" not in alone["basis"]


def test_exports_that_jumped_do_not_fall_back_by_themselves(market, monkeypatch):  # noqa: F811
    pull = dict(type="export_change", region="P3", product="DISTILLATE", size=200, days=30)
    r = run(market, pull)
    x = {y["id"]: y for y in O.lever_rows(r)}["exports-p3-distillate"]
    assert not x["enabled"] and x["limit"] > 0 and "After past jumps they stayed high" in x["basis"] and line(r, "exports", "P3", "DISTILLATE").min() == 0
    assert levers(market, {**pull, "size": -200}, LESS_IMPORTS)["exports-p1-distillate"]["enabled"]                    # another region still can
    # Tanks that would run dry leave no choice, and then nothing speaks against the cut.
    dry = levers(market, {**pull, "size": 1000, "days": 60})["exports-p3-distillate"]
    assert dry["enabled"] and "by itself" not in dry["basis"]
    # Nothing to suggest is not the same as a user who switches every response off.
    monkeypatch.setattr(N, "suggest", lambda ctx, short, dry: [])
    words = [" ".join(O.build(market, run(market, pull, **kw))["sentences"]) for kw in ({}, {"responses": []})]
    assert "BARREL suggests no response here, so this run has none." in words[0] and "This run assumes that the market does not respond." in words[1]


def test_the_words_name_only_what_changes_and_when(market):  # noqa: F811
    """West Coast plants sell almost nothing to other regions here, and buyers abroad notice a week later. A pipeline that stops keeps every fuel at its origin."""
    west = O.build(market, run(market, {**OUTAGE, "region": "P5", "capacity_kbd": 100}, responses=[], share_loss=True))
    assert any(s.startswith("Gulf Coast") or "Buyers share the loss, about 7 days later: " in s for s in west["sentences"]) and "0.00 MMbbl" not in " ".join(west["sentences"])
    stop = [{**CUT, "origin": "P3", "product": p, "size": 100, "unit": "%", "days": 5} for p in ("GASOLINE", "DISTILLATE", "JET")]
    assert "The cut keeps 15.4 MMbbl where it came from, so Gulf Coast stocks rise by up to 15.4 MMbbl." in O.build(market, run(market, *stop, responses=[]))["sentences"][0]           # 1,800, 800 and 480 kb/d


# ---------------------------------------------------------------------------
# What the market does about it
# ---------------------------------------------------------------------------
def test_responses_of_barrels_own_size_close_a_part_of_the_gap_each_day(market):  # noqa: F811
    quick = dict(type="imports", region="P1", product="DISTILLATE", delay_days=0, ramp_days=0)
    cut = {**LESS_IMPORTS, "type": "demand_change", "unit": "kb/d", "days": 10}                # 1 MMbbl in ten days
    r = run(market, cut, responses=[quick], overrides=[{"id": PACE, "central": 60}])
    used, g, share = r.main.volumes["r1"][:, 0], gap(r, "P1", "DISTILLATE"), 1 - 0.4 ** (1 / 30)
    assert used[0] == pytest.approx(100 * share) and used[10:] == pytest.approx(-g[10:-1] * 1000 * share)
    assert g[40] == pytest.approx(0.4 * g[10])                                                 # 60% of the gap is gone after a month
    # At 100% the response runs at its largest size until the gap is closed. So does one whose size the user enters, at any pace.
    full = run(market, cut, responses=[quick], overrides=[{"id": PACE, "central": 100}])
    told = run(market, cut, responses=[{**quick, "limit_kbd": 75}], overrides=[{"id": PACE, "central": 1}])
    for x in (full, told):
        assert x.main.volumes["r1"][:13, 0] == pytest.approx(75) and gap(x, "P1", "DISTILLATE")[-1] == pytest.approx(0, abs=1e-9)
    assert PACE not in told.ctx.book.items or told.ctx.book.items[PACE].changed


def test_a_response_with_a_size_works_before_the_others(market):  # noqa: F811
    own = dict(type="exports", region="P1", product="DISTILLATE", delay_days=0, ramp_days=0, limit_kbd=30)
    other = dict(type="imports", region="P1", product="DISTILLATE", delay_days=0, ramp_days=0)
    r = run(market, {**LESS_IMPORTS, "type": "demand_change", "unit": "kb/d"}, responses=[other, own], overrides=[{"id": PACE, "central": 60}])
    assert r.main.volumes["r2"][0, 0] == pytest.approx(30) and r.main.volumes["r1"][0, 0] == pytest.approx((100 - 30) * (1 - 0.4 ** (1 / 30)))


def test_room_is_judged_by_the_same_time_of_year(market):  # noqa: F811
    """Trade was twice as high in one August. That says nothing about January."""
    winter = {**LESS_IMPORTS, "start": "2026-01-12"}
    assert levers(market, LESS_IMPORTS)["imports-p1-distillate"]["best"] == pytest.approx(300)
    assert "imports-p1-distillate" not in levers(market, winter, horizon_days=330)
    b = BL.get_baseline(market)
    assert b.most(b.highest["imports"])[R["P1"], P["DISTILLATE"]] == pytest.approx(300) and b.most(b.highest["imports"], 30)[R["P1"], P["DISTILLATE"]] == pytest.approx(150)
    assert b.least(b.lowest["exports"], 90)[R["P1"], P["DISTILLATE"]] == pytest.approx(25) and b.most(b.highest["imports"])[R["P4"], P["JET"]] == 0


def test_fuels_share_the_room_on_a_route(make_repo, monkeypatch):
    """In the August that moved 400 kb/d more distillate to the East Coast, the line carried 360 kb/d less gasoline. So all fuels together have room for the rest only."""
    def swap(key, s):
        if key[1].startswith("move_") and key[3:] == ("P1", "P3"):
            usual, busy = s.iloc[-1], {"DISTILLATE": 1.5, "GASOLINE_BC": 1 - 360 / 1500}.get(key[2], 1.0)
            return s.where(s.index != K.SPARE_MONTH, usual * busy).where(s.index != K.OPPOSITE_MONTH, usual * (2 - busy))
        return s

    crowded = K.market(make_repo, monkeypatch, "a crowded line", swap)
    x = room(BL.get_baseline(crowded), "receipts", "P1", "DISTILLATE", "P3", 90)
    assert (x.now, x.best, x.size) == pytest.approx((800, 1200, 40)) and x.route == pytest.approx((3080, 3120))
    assert "all fuels share this route" in levers(crowded, LESS_IMPORTS)["receipts-p1-distillate"]["basis"]


def test_spare_capacity_is_measured_in_barrels(make_repo, monkeypatch):
    """The East Coast ran at 96% of 800 kb/d. EIA now counts 900, but the plants never took in more than 810, which is what they take in now."""
    grown = lambda key, s: s.where(s.index >= "2024-01-01", 800.0) if key == ("W", "capacity_operable", "CRUDE", "P1") else s
    x = room(BL.get_baseline(K.market(make_repo, monkeypatch, "a larger plant", grown)), "runs", "P1", "DISTILLATE", None, 90)
    assert x.now == pytest.approx(810) and x.size == pytest.approx(0, abs=4.6)                 # the four-week average of the made-up rate moves by half a point


def test_a_region_that_is_short_keeps_its_refineries_for_itself(make_repo, monkeypatch):
    """Gulf Coast plants are full. The East Coast could run more, but it is short of the same fuel."""
    full = lambda key, s: s.clip(upper=90.0) if key == ("W", "utilization", "CRUDE", "P3") else s
    repo = K.market(make_repo, monkeypatch, "a full Gulf Coast", full)
    runs = [(x["region"], x["partner"]) for x in levers(repo, OUTAGE, share_loss=True).values() if x["type"] == "runs" and x["enabled"]]
    assert ("P3", "P1") not in runs and ("P1", None) in runs


def test_plants_that_run_harder_buy_the_crude_later(market):  # noqa: F811
    x = levers(market, LESS_IMPORTS)
    assert x["runs-p1-distillate"]["volume"] > 0 and x["imports-p1-crude"]["enabled"]
    r = run(market, LESS_IMPORTS, horizon_days=300)
    crude = gap(r, "P1", "CRUDE")
    assert crude.min() < 0 and crude[-1] > 0.35 * crude.min() and r.accounting.closes            # tanks give the crude first, and cargoes refill them


def test_a_cargo_to_the_west_coast_takes_a_week_longer(market):  # noqa: F811
    less = dict(type="import_cut", product="JET", size=20, days=14)
    west, east = (run(market, {**less, "region": r}, responses=[dict(type="imports", region=r, product="JET")]).ctx.book.items["response.r1.delay"] for r in ("P5", "P1"))
    assert (west.central, east.central) == (28, 21) and "Los Angeles" in west.basis and "New York" in east.basis


# ---------------------------------------------------------------------------
# The real dataset
# ---------------------------------------------------------------------------
@pytest.mark.data
def test_the_defaults_agree_with_past_losses(repo):
    pace, shared, storms = E.pace(repo), E.shared_losses(repo), E.storm_history(repo)
    assert pace.markets == 15 and pace.low < 40 < pace.central < 80 and pace.central < pace.high
    assert len(shared.tanks) >= 5 and shared.most < 50 and sorted(shared.exports.values())[0] > 1        # tanks never covered half of a loss, and exports always fell harder
    assert np.mean(list(shared.crude.values())) < 50                                         # as the limits say, crude stocks rise by far less than the crude that is not run
    t = next(t for t in T.templates(repo) if t.id == "hurricane")
    days = 7 + sum((1 - k / 43) ** 2 for k in range(1, 43))
    size = Hurricane.model_fields["refining_pct"].default / 100 * BL.get_baseline(repo).flow("refinery_inputs", 300)[-60:, R["P3"], P["CRUDE"]].mean() * days / 1000
    assert t.scenarios[0].share_loss and size == pytest.approx(np.median(list(storms.lost.values())), rel=0.15)


@pytest.mark.data
def test_east_coast_distillate_in_2022_is_told_only_to_those_who_could_know(repo):
    ask = dict(type="import_cut", region="P1", product="DISTILLATE", size=50, days=14)
    told = lambda view: any("Between February and April 2022" in t for t in O.limits(N.run(view, scenario(ask, responses=[]), bands=False)))
    assert told(repo) and not told(repo.view("2022-03-02"))


@pytest.mark.data
def test_past_losses_run_again_come_close_to_what_happened(repo):
    """And the numbers that every answer quotes about it are still true."""
    replays = [TR.replay(repo, name) for name in TR.EPISODES]
    for (region, product), quoted in O.TRACK_RECORD.items():
        now = TR.worst(replays, region, product)
        assert now == pytest.approx(quoted, abs=0.5), (region, product, now)
        assert 0.45 < now[0] / now[1] < 2.0, (region, product, now)
    single = [x.engine[cell].min() / x.real[cell].min() for x in replays for cell in O.TRACK_RECORD]
    assert 0.2 < min(single) < 0.35 and 2.0 < max(single) < 3.0, (min(single), max(single))             # "between a quarter of what happened and almost three times as much"
    words = O.limits(N.run(repo, scenario(OUTAGE, responses=[]), bands=False))
    assert any("8.9 against 8.1 MMbbl for Gulf Coast gasoline" in t for t in words)
    assert not any("was tested on five past losses" in t for t in O.limits(N.run(repo.view("2022-03-02"), scenario(OUTAGE, responses=[]), bands=False)))
