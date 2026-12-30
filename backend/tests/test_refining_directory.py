"""The refinery directory: four kinds of number stay apart, a status needs a recent source, and distances are right."""

from __future__ import annotations

import json
import math

import pandas as pd
import pytest
from refining_data import SITES, small_repo

from barrel.analytics import events
from barrel.refining import directory as D
from barrel.refining import process as P

near = lambda x, **kw: pytest.approx(x, **{"abs": 1e-9, "rel": 1e-9, **kw})


def miles(lat1, lon1, lat2, lon2) -> float:
    """Distance on a sphere, by another formula than the module's."""
    a, b, c, d = map(math.radians, (lat1, lon1, lat2, lon2))
    return 3958.76 * 2 * math.asin(math.sqrt(math.sin((c - a) / 2) ** 2 + math.cos(a) * math.cos(c) * math.sin((d - b) / 2) ** 2))


# ---------------------------------------------------------------------------
# What EIA's list says
# ---------------------------------------------------------------------------
def test_the_class_follows_from_the_reported_units(make_repo):
    kinds = {i: s.kind for i, s in D.sites(small_repo(make_repo)).items()}
    assert kinds == {"coker-tx": "coking", "cracker-la": "cracking", "skimmer-tx": "hydroskimming", "idle-la": "topping", "parts-tx": "no_crude_unit"} and set(kinds.values()) == set(D.CLASSES)


def test_the_list_runs_from_large_to_small_and_holds_only_reported_units(make_repo):
    listed = D.sites(small_repo(make_repo))
    assert list(listed) == ["coker-tx", "cracker-la", "skimmer-tx", "idle-la", "parts-tx"]
    for i, s in listed.items():
        assert s.units == near({u: x / 1000 for u, x in SITES[i][7].items()}) and (s.capacity, s.idle) == near((SITES[i][5] / 1000, SITES[i][6] / 1000))
    with pytest.raises(LookupError, match="no refinery with this id"):
        D.find(small_repo(make_repo), "atlantis")


def test_shares_add_up_and_leave_out_what_has_no_crude_unit(make_repo):
    repo = small_repo(make_repo)
    shares = {i: D.share(repo, s, "P3") for i, s in D.sites(repo).items()}
    assert shares["parts-tx"] is None and sum(x for x in shares.values() if x is not None) == near(100.0) and shares["coker-tx"] == near(100 * 300 / 490)
    assert D.totals(repo)["P3"]["ALKY"] == near(40.0)               # units count at every open site, also at one without a crude unit


# ---------------------------------------------------------------------------
# Status
# ---------------------------------------------------------------------------
def report(text: str, published: str, id: str = "e", **more) -> events.Event:
    source = events.Source("s", "Newspaper", "Title", "https://example.org", published, None)
    given = dict(id=id, name="Event", kind="refinery", category="outage", start="2026-12-01", end=None, first_public=published, regions=("P3",), products=(), summary="", facts=(), causes=(), caveats=(), watch=(),
                 refinery_ids=("coker-tx",), status=text, status_source=source)
    return events.Event(**{**given, **more})


@pytest.fixture
def told(monkeypatch):
    """Put these events in the library, and this day on the calendar."""
    def put(*found: events.Event, day: str = "2026-12-29") -> None:
        monkeypatch.setattr(D, "linked", lambda refinery_id: [e for e in found if refinery_id in e.refinery_ids])
        monkeypatch.setattr(D, "today", lambda repo: day)
    return put


@pytest.mark.parametrize("text, code, label", [
    ("Closed.", "shutdown", "Shut"), ("Closed. The new owner plans to restart a crude unit in 2027.", "shutdown", "Shut"), ("A power loss had shut several pieces of equipment.", "partial", "Partly shut"),
    ("The company halted the cracker and some other units.", "partial", "Partly shut"), ("The refinery is back at normal rates.", "normal", "Running normally"),
    ("The fire is out. The plant has returned to full operations.", "normal", "Running normally"),
    ("The refinery has not returned to normal operations.", "unknown", "Condition not clear"), ("The company expects full rates by the end of January.", "unknown", "Condition not clear"),
    ("The plant runs below normal rates.", "unknown", "Condition not clear"), ("Work goes on, and the plant isn't at full rates.", "unknown", "Condition not clear"),
    ("The state energy office named the plant as its main supplier.", "unknown", "Condition not clear")])
def test_only_the_words_of_a_source_give_a_status(make_repo, told, text, code, label):
    repo = small_repo(make_repo)
    told(report(text, "2026-12-20"))
    s = D.status(repo, D.find(repo, "coker-tx"))
    assert (s.code, s.label, s.text, s.url, s.published, s.until) == (code, label, text, "https://example.org", "2026-12-20", "2027-02-03")


def test_a_report_expires_after_45_days_and_the_newest_wins(make_repo, told):
    repo = small_repo(make_repo)
    site = D.find(repo, "coker-tx")
    told(report("Closed.", "2026-11-14"))
    assert D.status(repo, site).code == "shutdown"                      # 45 days old
    told(report("Closed.", "2026-11-13"))
    old = D.status(repo, site)
    assert (old.code, old.label, old.url) == ("unknown", "No public status report", None) and "does not guess it from capacity" in old.text
    told(report("Closed.", "2026-12-01", "a"), report("The refinery is back at full rates.", "2026-12-15", "b"))
    assert D.status(repo, site).code == "normal"


def test_neither_idle_capacity_nor_a_low_regional_rate_gives_a_status(make_repo, told):
    """EIA's label describes one day of the year, and utilization describes a region."""
    told()
    for rate in (5.0, 100.0):
        repo = small_repo(make_repo, rate)
        assert {D.status(repo, s).code for s in D.sites(repo).values()} == {"unknown"} and D.find(repo, "idle-la").eia_class == "idle"


# ---------------------------------------------------------------------------
# Estimates
# ---------------------------------------------------------------------------
def test_the_crude_run_is_capacity_times_the_rate_of_the_region_and_says_so(make_repo, told):
    told()
    repo = small_repo(make_repo, 90.0)
    rate, reason = D.throughput(repo, D.find(repo, "coker-tx"))
    assert (rate.kbd, rate.utilization, rate.key, reason) == (near(270.0), 90.0, "W.utilization.CRUDE.P3", None) and rate.week == pd.Timestamp("2026-12-18")
    assert "Regional average applied to this site" in rate.note and "BARREL has no weekly rate for the site itself" in rate.note
    for i, why in (("idle-la", "listed all crude capacity here as idle on 1 January 2026"), ("parts-tx", "no crude capacity here")):
        none, reason = D.throughput(repo, D.find(repo, i))
        assert none is None and why in reason                           # never zero
    assert set(D.estimates(repo)) == {"coker-tx", "cracker-la", "skimmer-tx"}


def test_a_report_of_trouble_warns_that_the_real_rate_is_lower(make_repo, told):
    repo = small_repo(make_repo)
    told(report("A fire has shut some units.", "2026-12-20"))
    assert "the real rate is probably lower" in D.throughput(repo, D.find(repo, "coker-tx"))[0].note


def test_an_open_event_warns_that_the_real_rate_may_be_lower(make_repo, monkeypatch):
    """Maintenance without a reported end stands beside the estimate, so the estimate must not look like the whole truth."""
    repo = small_repo(make_repo)
    site, story = D.find(repo, "coker-tx"), dict(id="e", title="Work", category="planned_maintenance", category_name="Planned maintenance", start="2026-09-30", start_precision="quarter", end=None, timing="open", summary=None, capacity=None, capacity_note=None, facts=(), caveats=())
    note = lambda **more: (monkeypatch.setattr(D, "stories", lambda repo, site: [D.Story(**{**story, **more})]), D.throughput(repo, site)[0].note)[1]
    monkeypatch.setattr(D, "today", lambda repo: "2026-12-29")
    assert "BARREL's events show planned maintenance here since the third quarter of 2026, with no reported end. So the real rate may be lower." in note()
    assert "an outage here since 1 December 2026" in note(category="outage", start="2026-12-01", start_precision="day")
    for quiet in (dict(timing="past", end="2026-10-31"), dict(start="2026-01-15"), dict(category="sale"), dict(category="fire")):
        assert "real rate" not in note(**quiet), quiet


def test_output_is_the_process_model_at_that_rate(make_repo, told):
    told()
    repo = small_repo(make_repo, 90.0)
    rows, made, months = D.outputs(repo, D.find(repo, "coker-tx"))
    direct = P.run(P.Plant.from_refinery(repo, "coker-tx"), P.Settings(0.9))
    assert {x.product: x.kbd for x in rows} == near(direct.products) and made.balance.feed == near(270.0) and months is None
    gasoline = next(x for x in rows if x.product == "GASOLINE")
    assert gasoline.percent_of_crude == near(100 * gasoline.kbd / 270) and 0 < gasoline.share_of_output < 100 and gasoline.share_of_demand is None              # no demand in this small dataset
    assert all(x.share_of_output is None for x in rows if x.product not in D.DEMAND)
    assert D.outputs(repo, D.find(repo, "idle-la"))[:2] == ([], None) and D.main_product(direct) == max(direct.products, key=direct.products.get)


# ---------------------------------------------------------------------------
# What stands nearby
# ---------------------------------------------------------------------------
HOME = (29.7, -95.0)            # every site of the small list


@pytest.fixture
def geo(tmp_path):
    """A small map: a pipeline in two pieces, terminals, and ports of which one handles no oil."""
    point = lambda lon, lat, **p: {"type": "Feature", "properties": p, "geometry": {"type": "Point", "coordinates": [lon, lat]}}
    line = lambda *at, **p: {"type": "Feature", "properties": p, "geometry": {"type": "LineString", "coordinates": [list(x) for x in at]}}
    files = {
        "infra/product_pipelines": [line((-95.1, 29.0), (-95.1, 30.5), system="a", name="Alpha", operator="Alpha Pipe", system_miles=500), line((-95.05, 29.0), (-95.05, 29.5), system="a", name="Alpha", operator="Alpha Pipe", system_miles=500),
                                    line((-94.95, 29.6), (-94.95, 29.8), system="b", name="Beta", operator="Beta Pipe"), line((-90.0, 29.0), (-90.0, 30.0), system="c", name="Far", operator="Far Pipe")],
        "infra/product_terminals": [point(-95.0 + 0.001 * k, 29.7, name=f"Tank {k}", operator="Tank Co", town="Town", state="TX") for k in range(1, 11)],
        "water/principal_ports": [point(-95.2, 29.7, name="Oil Port", state="TX", petroleum_docks=1, petroleum_channel_mst=12.4), point(-95.01, 29.7, name="Grain Port", state="TX", petroleum_docks=0, petroleum_channel_mst=0.1)],
        "water/petroleum_docks": [point(-95.02, 29.7, name="Dock 1", trade="Receives crude oil", depth_ft=40)],
    }
    for name, features in files.items():
        path = tmp_path / f"{name}.geojson"
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps({"type": "FeatureCollection", "features": features}), encoding="utf-8")
    (tmp_path / "manifest.json").write_text(json.dumps({"layers": [{"path": f"{name}.geojson", "source": f"Maker of {name}", "source_url": "https://example.org", "vintage": "2021", "notes": None} for name in files]}), encoding="utf-8")
    return tmp_path


def test_distances_agree_with_the_formula_for_a_sphere(make_repo, geo):
    found = {x.layer.id: x for x in D.nearby(D.find(small_repo(make_repo), "coker-tx"), geo)}
    pipes = found["product_pipelines"]
    assert [x.name for x in pipes.rows] == ["Beta", "Alpha"] and pipes.count == 2                  # nearest first, one line for each system, and nothing beyond ten miles
    assert pipes.rows[0].miles == pytest.approx(miles(*HOME, 29.7, -94.95), rel=0.01) and pipes.rows[1].miles == pytest.approx(miles(*HOME, 29.7, -95.1), rel=0.01)
    assert pipes.rows[1].detail == "500 miles in all" and pipes.source == "Maker of infra/product_pipelines"
    tanks = found["product_terminals"]
    assert tanks.count == 10 and len(tanks.rows) == tanks.layer.most and [x.miles for x in tanks.rows] == sorted(x.miles for x in tanks.rows)


def test_ports_and_docks_come_from_the_water_maps_and_only_with_oil(make_repo, geo):
    found = {x.layer.id: x for x in D.nearby(D.find(small_repo(make_repo), "coker-tx"), geo)}
    ports, docks = found["principal_ports"], found["petroleum_docks"]
    assert [(x.name, x.detail) for x in ports.rows] == [("Oil Port", "1 dock for petroleum. 12 million short tons of petroleum a year on its busiest channel")] and ports.source == "Maker of water/principal_ports"
    assert [(x.name, x.detail) for x in docks.rows] == [("Dock 1", "Receives crude oil. Water 40 feet deep")]
    assert D.nearby(D.find(small_repo(make_repo), "coker-tx"), geo / "nowhere") == []


def test_documented_routes_start_or_end_near_the_site(make_repo, told):
    """The small sites stand near Houston. Crude comes in and products go out, never the other way round."""
    told()
    repo = small_repo(make_repo)
    site, book = D.find(repo, "coker-tx"), D.logistics.book()
    found = D.options(repo, site)
    assert {x.brings for x in found} == {True, False} and [x.brings for x in found] == sorted((x.brings for x in found), reverse=True)
    for x in found:
        place, other = book.places[x.near], book.places[x.route.origin if x.brings else x.route.destination]
        assert x.near == (x.route.destination if x.brings else x.route.origin) and ("CRUDE" in x.route.products if x.brings else D.FUELS & set(x.route.products))
        assert x.miles == pytest.approx(miles(*HOME, place["lat"], place["lon"]), rel=0.02) and x.miles <= D.ROUTE_MILES < miles(*HOME, other["lat"], other["lon"]) * 1.02
    assert any(x.route.flag == "waiver" for x in found)
    told(day="2024-06-01")
    assert not any(x.route.flag == "waiver" for x in D.options(repo, site))              # foreign ships could not take this trip then


# ---------------------------------------------------------------------------
# The real list
# ---------------------------------------------------------------------------
@pytest.mark.data
def test_every_refinery_of_eia_is_here_once_and_the_totals_agree(repo):
    listed, table = D.sites(repo), repo.table("refineries")
    assert set(listed) == set(table["refinery_id"]) and len(listed) == len(table) >= 120
    closed = [s for s in listed.values() if s.closed]
    whole = sum(s.capacity for s in listed.values())
    assert whole == near(table["cdu_operable_bcd"].fillna(0).sum() / 1000) and D.totals(repo)["US"]["crude"] == near(whole - sum(s.capacity for s in closed))
    for region in ("P1", "P2", "P3", "P4", "P5"):
        assert sum(x for s in listed.values() if s.padd == region and (x := D.share(repo, s, region)) is not None) == near(100.0)
    assert all(D.share(repo, s, "US") is None for s in closed)


@pytest.mark.data
def test_a_status_always_names_its_source_and_its_last_day(repo):
    day = D.today(repo)
    for s in D.sites(repo).values():
        x = D.status(repo, s)
        assert x.code in D.STATUSES and (x.code == "unknown" or x.url)
        if x.url:
            assert x.publisher and x.published <= day <= x.until and D.linked(s.id), s.id
        else:
            assert x.label == "No public status report", s.id


@pytest.mark.data
def test_a_past_view_tells_nothing_that_came_later(repo):
    then = repo.view("2025-06-30")
    assert D.late_edition(then) and "That is after the date you chose" in D.edition(then) and not any(s.closed for s in D.sites(then).values())
    for s in D.sites(then).values():
        assert all(x.date <= "2025-06-30" for x in D.sales(then, s)) and (x := D.status(then, s)) and (x.published or "") <= "2025-06-30"
        for e in D.stories(then, s):
            assert (e.start is None or e.start <= "2025-06-30" or e.timing == "ahead") and all(f["date"] <= "2025-06-30" for f in e.facts), e.id
    assert not D.late_edition(repo)


@pytest.mark.data
def test_a_sale_names_seller_buyer_and_source(repo):
    found = [(s, x) for s in D.sites(repo).values() for x in D.sales(repo, s)]
    assert len(found) >= 5
    for s, x in found:
        assert x.seller and x.buyer and x.seller != x.buyer and x.seller in x.text and x.buyer in x.text and x.source and x.source.url.startswith("http"), (s.id, x.text)
        assert not [y for y in D.sales(repo.view((pd.Timestamp(x.date) - pd.Timedelta(days=1)).date()), s) if y.date == x.date], s.id
        assert x.after_list == (x.date > "2026-01-01") and ("the refinery changed hands" in D.owner_note(repo, s)) == any(y.after_list for y in D.sales(repo, s))


@pytest.mark.data
def test_a_closed_site_keeps_its_page_and_leaves_the_totals(repo):
    closed = [s for s in D.sites(repo).values() if s.closed]
    assert closed
    for s in closed:
        fact, rate = D.closure(repo, s), D.throughput(repo, s)
        assert fact.url and fact.publisher and rate[0] is None and "closed in" in rate[1] and s.id not in D.estimates(repo)
        assert "Take its capacity" not in fact.text and "BARREL leaves its capacity out of all totals from the month after" in fact.text            # the file tells its users what to do. A reader wants to know what BARREL did
        assert D.closure(repo.view((fact.month - pd.Timedelta(days=20)).date()), s) is None


@pytest.mark.data
def test_the_gulf_coast_and_the_harbor_have_neighbours(repo):
    """Known places: the Baytown refinery stands on the Houston Ship Channel, and Bayway in New York Harbor."""
    baytown, bayway = ({x.layer.id: x for x in D.nearby(D.find(repo, i))} for i in ("baytown-tx", "bayway-nj"))
    assert set(baytown) == {x.id for x in D.LAYERS} and all(x.source and x.url for x in baytown.values())
    assert "Colonial" in [x.name for x in baytown["product_pipelines"].rows] and "Houston Port Authority" in [x.name for x in baytown["principal_ports"].rows] and baytown["petroleum_docks"].count > 5
    assert "New York" in [x.name for x in bayway["principal_ports"].rows]
    inland = {x.layer.id: x.count for x in D.nearby(D.find(repo, "newcastle-wy"))}
    assert inland["principal_ports"] == inland["petroleum_docks"] == 0
