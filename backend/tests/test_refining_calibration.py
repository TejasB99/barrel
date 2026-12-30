"""The test of the test: does the check against EIA's yields count right, and does it say what the model cannot do?"""

from __future__ import annotations

import json
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest
from refining_data import SITES, bulk_file, small_repo, stored_inputs_in

from barrel.config import get_settings
from barrel.refining import calibration as C
from barrel.refining import inputs as I
from barrel.refining import process as P
from barrel.refining.process import Plant, Settings, run

near = lambda x, **kw: pytest.approx(x, **{"abs": 1e-9, "rel": 1e-9, **kw})
FILE_NAMES = {"gasoline": "GASOLINE", "distillate": "DISTILLATE", "jet": "JET", "coke": "COKE", "asphalt": "ASPHALT", "resid": "RESID"}


# ---------------------------------------------------------------------------
# The stored inputs
# ---------------------------------------------------------------------------
def test_inputs_are_read_from_the_bulk_file(tmp_path):
    raw = bulk_file(tmp_path, {"PET.M_EPC0_YIY_NUS_2.M": {"200912": 1.0, "202501": 15_000.0, "202502": 15_500.0, "202503": None}, "PET.MCRCCP32.M": {"202501": 2_500.0}, "PET.SOMETHING_ELSE.M": {"202501": 7.0}})
    assert I.load(tmp_path / "models") is None              # nobody has built them yet
    report = I.build(raw, tmp_path / "models")
    stored = I.load(tmp_path / "models")
    assert stored.get("crude", "US").to_dict() == {pd.Timestamp("2025-01-31"): 15_000.0, pd.Timestamp("2025-02-28"): 15_500.0}         # nothing before 2010, and a blank month stays blank
    assert stored.get("FCC", "P3").tolist() == [2_500.0] and stored.get("FCC", "P1").empty and stored.url("FCC", "P1") is None
    assert report["values"] == 3 and len(report["series"]) == 2 and len(report["not_found"]) == len(I.codes()) - 2 and "MCRCCP32" in stored.url("FCC", "P3")


def test_inputs_need_the_bulk_file(tmp_path):
    with pytest.raises(FileNotFoundError, match="Refresh the data first"):
        I.build(tmp_path / "raw", tmp_path / "models")


def test_a_past_view_holds_only_the_months_that_were_out(tmp_path):
    I.build(bulk_file(tmp_path, {"PET.M_EPC0_YIY_NUS_2.M": {f"2025{m:02d}": 15_000.0 + m for m in range(1, 13)}}), tmp_path / "models")
    stored, day = I.load(tmp_path / "models"), pd.Timestamp("2025-08-15", tz="America/New_York").to_pydatetime()
    assert stored.get("crude", "US", day).index[-1] == pd.Timestamp("2025-05-31") and len(stored.get("crude", "US")) == 12           # EIA takes two months


def test_the_check_says_when_the_stored_inputs_are_behind(make_repo, tmp_path, monkeypatch):
    """A refresh brings new yields. The stored inputs need a step of their own, and nobody may miss that it has not run."""
    folder = stored_inputs_in(monkeypatch, tmp_path)
    yields = lambda *months: make_repo({("M", "yield_pct", "GASOLINE_FIN", "US"): pd.Series(45.0, index=pd.DatetimeIndex(months, name="period"))})
    assert C.behind(yields("2025-01-31")) is None                       # without any inputs, the answer has another message
    I.build(bulk_file(tmp_path, {"PET.M_EPC0_YIY_NUS_2.M": {"202501": 15_000.0, "202502": 15_500.0}}), folder)
    late = yields("2025-01-31", "2025-02-28", "2025-03-31")
    assert "up to March 2025" in C.behind(late) and "end in February 2025" in C.behind(late) and I.COMMAND in C.behind(late)
    assert C.behind(yields("2025-02-28")) is None and C.behind(late.view("2026-06-01")) is None


def test_every_series_belongs_to_one_item_and_region():
    codes = I.codes()
    assert len(set(codes.values())) == len(codes) and {r for _, r in codes.values()} == set(I.REGIONS)
    assert codes["PET.MCRCH_R2B_2.M"] == ("HCU", "RD_2B") and codes["PET.MCRCCP32.M"] == ("FCC", "P3")


# ---------------------------------------------------------------------------
# Counting
# ---------------------------------------------------------------------------
def test_a_year_weighs_its_months_by_their_barrels(make_repo, tmp_path, monkeypatch):
    """One long month with much crude and two short ones with little. A plain average of the three yields would be 50."""
    months = pd.DatetimeIndex(["2025-01-31", "2025-02-28", "2025-04-30"], name="period")
    crude, days = np.array([20_000.0, 10_000.0, 10_000.0]), np.array([31, 28, 30])
    monthly = lambda values: dict(zip(("202501", "202502", "202504"), values))
    I.build(bulk_file(tmp_path, {
        "PET.M_EPC0_YIY_NUS_2.M": monthly(crude.tolist()), "PET.M_EPOOOH_YIY_NUS_MBBLD.M": monthly([400.0, 200.0, 200.0]), "PET.MCRCCUS2.M": monthly([6_000.0, 3_000.0, None]),
        "PET.MCRAPUS2.M": monthly([30.0, 34.0, 34.0]), "PET.MCRS1US2.M": monthly([1.0, 2.0, 2.0])}), stored_inputs_in(monkeypatch, tmp_path))
    repo = make_repo({("M", "yield_pct", p, "US"): pd.Series(v, index=months) for p, v in (("GASOLINE_FIN", [40.0, 50.0, 60.0]), ("DISTILLATE", [30.0, 30.0, 30.0]), ("PROCESSING_GAIN", [-6.0, -6.0, -6.0]))})
    case, barrels = C.cases(repo, "US")[2025], crude * days
    assert case.crude == near(barrels.sum() / days.sum()) and case.months == 3 and case.last_month == months[-1]
    assert case.eia["GASOLINE"] == near((np.array([40, 50, 60]) @ barrels) / barrels.sum()) and case.eia["GASOLINE"] < 48 and case.eia["GAIN"] == near(6.0) and case.eia["JET"] == 0
    assert case.basis == near(1.02) and case.feeds["FCC"] == near((6_000 * 31 + 3_000 * 28) / days.sum())             # a unit that ran nothing in a month has a blank
    density = 141.5 / (131.5 + np.array([30.0, 34.0, 34.0]))
    assert case.gravity == near(141.5 / (density @ barrels / barrels.sum()) - 131.5) and case.sulfur == near(np.array([1.0, 2.0, 2.0]) @ (barrels * density) / (barrels @ density))
    assert case.year_before is None


def test_a_score_averages_the_size_of_the_misses():
    rows = [C.Row("P1", 2026, "GASOLINE", 45.0, 46.0, 44.0, 50.0), C.Row("P2", 2026, "GASOLINE", 50.0, 48.0, None, 50.0)]
    assert C.score(rows) == {"GASOLINE": C.Score("GASOLINE", 1.5, -0.5, 1.0, 2.5)}


def test_yields_follow_the_definition_of_eia():
    """Output over crude, hydrogen and net unfinished oils, with bought butane and natural gasoline out of gasoline."""
    r = run(Plant.of_type("us_average", 100.0))
    made, k = C.on_eia_basis([r], 1.05), 100 / r.balance.feed / 1.05
    burnt = sum(s.kbd for s in r.streams if s.target == "FUEL" and s.material == "catalyst_coke")
    assert made["GASOLINE"] == near(k * (r.products["GASOLINE"] - sum(r.purchased[f] for f in ("isobutane", "normal_butane", "natural_gasoline")))) and burnt > 0
    assert made["COKE"] == near(k * (r.products["COKE"] + burnt)) and made["MIDDLE"] == near(made["JET"] + made["DISTILLATE"]) and made["GAIN"] == near(k * r.balance.gain)
    assert C.on_eia_basis([r, r], 1.05) == near(made)


def test_crude_moves_only_as_far_as_its_quality_does():
    crude = P.library().crudes["us_average_2025"]
    gravity, sulfur = crude["api_gravity"]["mid"], crude["sulfur_wt_pct"]["mid"]
    same, lighter, sour = C.moved_crude(crude, gravity, sulfur), C.moved_crude(crude, gravity + 2, sulfur), C.moved_crude(crude, gravity, sulfur + 0.3)
    total = sum(v["mid"] for v in crude["yields"].values())
    assert {k: v for k, v in same.items() if k.startswith("cut.")} == near({f"cut.{k}": 100 * v["mid"] / total for k, v in crude["yields"].items()}, abs=1e-6)
    assert lighter["cut.vacuum_residue"] < same["cut.vacuum_residue"] < sour["cut.vacuum_residue"] and lighter["cut.light_naphtha"] > same["cut.light_naphtha"]
    assert all(sum(v for k, v in x.items() if k.startswith("cut.")) == near(100.0) and min(v for k, v in x.items() if k.startswith("cut.")) >= 0 for x in (same, lighter, sour))


def test_the_year_of_the_settings_is_never_called_a_test():
    assert [C.role(y) for y in (2019, 2025, 2026)] == ["earlier", "set", "later"]


def test_without_the_stored_inputs_there_is_no_verdict(make_repo, tmp_path, monkeypatch):
    stored_inputs_in(monkeypatch, tmp_path)
    repo = small_repo(make_repo)
    plant = Plant.from_region(repo, "P3")
    assert C.years(repo) == [] and C.verdict(repo) is None and C.fit(repo, "P3") is None and C.check(repo, "P3", 2025) == () and C.sites_added(repo) == () and C.against_history(repo, run(plant)) == () and C.misfits(repo, "P3") == ()


# ---------------------------------------------------------------------------
# Refineries whose owners publish yields
# ---------------------------------------------------------------------------
OWNERS = json.loads(C.OWNER_FILE.read_text(encoding="utf-8"))["reports"]


@pytest.mark.parametrize("report", OWNERS, ids=lambda r: r["refinery_id"])
def test_the_figures_of_an_owner_add_up_to_its_total(report):
    """Copied by hand, so check each year against the owner's own total. PBF rounds to whole points, Par Pacific to a tenth."""
    assert P.library().sources[report["source_id"]]["url"].startswith("https://") and report["locator"]
    for year, v in report["years"].items():
        parts = [v[p] for p in C.OWNER_PARTS if p in v]
        assert set(v) <= {*C.OWNER_PARTS, "throughput", "total", "cost", "margin", "slate"} and v["throughput"] > 0 and 3 < v["cost"] < 20 and 0 < v["margin"] < 40
        assert set(v.get("slate", {})) <= set(C.OWNER_FEEDS) and sum(v.get("slate", {"all": 100}).values()) == 100
        assert sum(parts) == pytest.approx(v["total"], abs=1.01 if report["owner"] == "PBF Energy" else 0.11), year


def test_a_year_with_a_long_stop_is_not_the_usual_cost():
    """Newcastle stood still for 66 days in 2025. The same cost on fewer barrels says nothing about a normal year."""
    year = lambda y, ran, cost: C.OwnerYear(y, ran, {}, cost)
    report = lambda *years: C.OwnerReport("x", "Owner", "pbf_fy_2025", "table", None, years)
    assert report(year(2025, 13.3, 14.24), year(2024, 17.5, 8.1), year(2023, 17.6, 7.5)).usual_year.year == 2024
    assert report(year(2025, 84.1, 4.43), year(2024, 81.1, 4.58)).usual_year.year == 2025 and report(C.OwnerYear(2025, 100.0, {})).usual_year is None


def test_a_doubt_that_the_owner_answers_is_not_shown(make_repo, monkeypatch):
    """The model leaves much fuel oil at some sites, and says that few refineries sell that much. Where the owner reports as much, the doubt would mislead."""
    repo = small_repo(make_repo, sites={**SITES, "resid-tx": ("Resid", "Resid Inc", "TX", "P3", "RD_3B", 100_000, 0, {"CDU": 105_000, "VDU": 40_000, "REFORMER": 15_000, "HDT_NAPHTHA": 20_000})})
    r = run(Plant.from_refinery(repo, "resid-tx"), Settings(0.9, "medium_sour"))
    told = lambda share: {"resid-tx": C.OwnerReport("resid-tx", "Owner", "pbf_fy_2025", "table", None, (C.OwnerYear(2025, 90.0, {"fuel_oil": share}),))}
    said = lambda reports: (monkeypatch.setattr(C, "owner_reports", lambda repo: reports), " ".join(C.doubts(repo, r)))[1]
    assert "as residual fuel oil" in said({}) and "as residual fuel oil" in said(told(2.0)) and "as residual fuel oil" not in said(told(30.0))


def test_an_owner_is_compared_on_the_same_parts_of_the_barrel(make_repo, monkeypatch):
    """Naphtha is a part of the owner's gasoline, and the model keeps chemicals in its gasoline. The base is crude and other feeds."""
    repo = small_repo(make_repo)
    told = C.OwnerReport("coker-tx", "Alpha", "pbf_fy_2025", "table", None, (C.OwnerYear(2025, 280.0, {"gasoline": 50.0, "chemicals": 3.0, "distillate": 35.0}), C.OwnerYear(2024, 270.0, {"gasoline": 10.0, "distillate": 10.0})))
    monkeypatch.setattr(C, "owner_reports", lambda repo: {"coker-tx": told, "gone": told})
    r = run(Plant.from_refinery(repo, "coker-tx"))
    feed = r.balance.feed + sum(x for f, x in r.purchased.items() if f != "hydrogen")
    rows = {x.line: x for x in C.against_owners(repo)}
    assert set(rows) == {"LIGHT", "MIDDLE"} and rows["LIGHT"].reported == 53.0 and rows["MIDDLE"].reported == 35.0 and rows["LIGHT"].year == 2025              # the newest year only
    assert rows["LIGHT"].model == near(100 * (r.products["GASOLINE"] + r.products["PETCHEM_NAPHTHA"]) / feed) and rows["MIDDLE"].model == near(100 * (r.products["JET"] + r.products["DISTILLATE"]) / feed)
    assert C.owner_miss(repo)["MIDDLE"] == near((abs(rows["MIDDLE"].gap), abs(rows["MIDDLE"].gap)))


# ---------------------------------------------------------------------------
# The real years
# ---------------------------------------------------------------------------
@pytest.mark.data
def test_the_inputs_agree_with_the_dataset(repo):
    """Two readings of the same EIA series: the dataset counts barrels, the bulk file rounds to thousand barrels a day."""
    ours, listed = I.load().get("crude", "US"), repo.get("M.refinery_inputs.CRUDE.US")
    months = ours.index.intersection(listed.index)
    assert len(months) > 180 and (ours[months] - listed[months]).abs().max() <= 1.0


@pytest.mark.data
def test_2025_matches_the_check_of_the_process_file(repo):
    """The person who collected the parameters made the same comparison with a program of his own.

    That program divides by EIA's yearly volumes, which are whole thousands of barrels a day. In a district that runs 90 of them, the
    rounding moves a yield by up to half a point. This module adds up the months, which rounds less."""
    listed = json.loads((get_settings().reference_dir / "refining_process.json").read_text(encoding="utf-8"))["blending"]["reference_check"]["regions_2025"]
    assert len(listed) == len(C.REGIONS)
    for region, own in listed.items():
        case, plant = C.cases(repo, region)[2025], Plant.from_region(repo, region, as_listed=True)
        bought = sum(P.parameters(plant)[f"buy.{f}"].value for f in C.LIGHT_FEEDS)
        model = C.on_eia_basis([run(plant)], case.basis, bought)              # with the averages of 2025 from the file. The check itself takes EIA's feeds of that year
        for name, line in FILE_NAMES.items():
            assert case.eia[line] == pytest.approx(own["eia"][name], abs=0.16), (region, name)
            assert model[line] == pytest.approx(own["model"][name], abs=0.07 + own["model"][name] / case.crude), (region, name)


@pytest.mark.data
def test_the_model_beats_the_us_average_on_months_that_nobody_tuned_on(repo):
    year = C.years(repo)[-1]
    assert C.role(year) == "later"
    for line, x in ((line, C.padd_score(repo, year)[line]) for line in C.MAIN):
        assert x.model < 0.75 * x.us_average, line


@pytest.mark.data
def test_the_verdict_names_every_lasting_miss(repo):
    """The weak points must follow from the rows, also when they are unpleasant."""
    said, last = C.verdict(repo), C.years(repo)[-1]
    years = [y for y in (2024, 2025, last)]
    for region in C.PADDS:
        rows = [r for y in years for r in C.check(repo, region, y)]
        for line in (*C.MAIN, "RESID"):
            gap = np.mean([r.gap for r in rows if r.line == line])
            named = any(P.REGION_NAMES[region] in x and C.LINES[line][0].lower() in x for x in said.weak)
            assert named == (abs(gap) >= 1.5), (region, line, gap)
    poor = [g for g in C.REGIONS if C.fit(repo, g)[0] == "poor"]
    assert poor and all(P.REGION_NAMES[g].removesuffix(" district") in said.weak[-1] for g in poor)
    assert f"{np.mean([C.padd_score(repo, last)[line].model for line in C.MAIN]):.1f} points" in said.headline and "not to state the output of one refinery" in said.headline


@pytest.mark.data
def test_the_fit_of_a_region_leaves_the_year_of_the_settings_out(repo):
    word, worst, years = C.fit(repo, "P3")
    rows = [r for y in years for r in C.check(repo, "P3", y)]
    assert C.SET_YEAR not in years and len(years) >= 3 and worst == near(max(np.mean([abs(r.gap) for r in rows if r.line == line]) for line in C.MAIN))
    assert word == ("close" if worst <= 1.5 else "fair" if worst <= 3 else "poor")


@pytest.mark.data
def test_a_past_view_cannot_see_the_test_months(repo):
    then = repo.view("2026-03-01")
    case = C.cases(then, "US")[2025]
    assert case.last_month <= pd.Timestamp("2025-12-31") and C.years(then)[-1] == 2025 and C.verdict(then) is None
    early = C.cases(repo.view("2025-08-15"), "US")[2025]
    assert early.months == 5 and early.crude != C.cases(repo, "US")[2025].crude
    assert C.cases(repo.view("2025-08-15"), "P3")[2019] == C.cases(repo, "P3")[2019]          # the older years stay as they are


@pytest.mark.data
def test_the_two_rules_for_a_single_site_bring_the_sum_closer_to_eia(repo):
    """No public source gives the crude and the purchases of a site. The rules earn their place only if all sites together fit better with them."""
    def miss(rows) -> float:
        return float(np.mean([abs(r.gap) for r in rows if r.region != "US" and r.line in (*C.MAIN, "RESID", "COKE")]))

    plain, rows = [run(replace(p, crude_mix=()), Settings(overrides={"missing_feed": 0.0})) for p in P.sites(repo).values()], []
    for region in C.PADDS:
        case = C.cases(repo, region)[2025]
        made = C.on_eia_basis([r for r in plain if r.plant.padd == region], case.basis)
        rows += [C.Row(region, 2025, line, case.eia[line], made[line], None, None) for line in C.LINES]
    assert miss(C.sites_added(repo)) < 0.7 * miss(rows)


@pytest.mark.data
def test_the_error_at_single_sites_is_stated_with_every_estimate(repo):
    """Six owners publish yields. The text must give the size of the miss there, also while it is unpleasant."""
    rows = C.against_owners(repo)
    assert {r.refinery_id for r in rows} == {r["refinery_id"] for r in OWNERS} <= set(P.sites(repo))
    middle = [abs(r.gap) for r in rows if r.line == "MIDDLE"]
    assert f"{np.mean(middle):.1f} points of throughput on average and by {max(middle):.1f} at worst" in C.owner_text(repo) and C.owner_text(repo) in C.verdict(repo).points
    assert np.mean(middle) < 8 and np.mean([abs(r.gap) for r in rows if r.line == "LIGHT"]) < 6             # a guard: a change of the site rules must not make this worse unseen


@pytest.mark.data
def test_a_past_view_does_not_quote_a_report_that_was_not_out(repo):
    assert {r.owner for r in C.owner_reports(repo.view("2026-02-20")).values()} == {"PBF Energy"} and C.owner_reports(repo.view("2026-02-10")) == {} and C.owner_text(repo.view("2026-02-10")) is None
    assert len(C.owner_reports(repo.view("2026-04-02"))) == len(OWNERS)             # the annual report gives only the month, so it counts from the end of it


# ---------------------------------------------------------------------------
# What the settings could and could not explain
# ---------------------------------------------------------------------------
@pytest.mark.data
@pytest.mark.parametrize("region", ["US", "P2", "P5", "RD_2B"])
def test_each_lasting_miss_is_explained_without_leaving_a_range(repo, region):
    rows, found = C.recent(repo, region), C.misfits(repo, region)
    missed = {line for line in C.LINES if line not in ("MIDDLE", "GAIN") and abs(np.mean([r.gap for r in rows if r.line == line])) >= C.LASTING}
    assert {m.line for m in found} == missed and missed and [abs(m.gap) for m in found] == sorted((abs(m.gap) for m in found), reverse=True)
    plant, case = Plant.from_region(repo, region, as_listed=True), C.cases(repo, region)[C.years(repo, region)[-1]]
    sized, given = C.case_run(plant, case)
    made = lambda own: C.on_eia_basis([run(sized, Settings(overrides={**given, **own}))], case.basis, sum(case.bought[f] for f in C.LIGHT_FEEDS))
    start = made({})
    for m in found:
        assert f"{abs(m.gap):.1f} points too {'high' if m.gap > 0 else 'low'}" in m.text and abs(m.left) <= abs(m.gap)
        if m.setting is None:
            assert "No single setting" in m.text and m.left == m.gap
            continue
        p = m.setting
        assert p.low - 1e-9 <= m.at <= p.high + 1e-9 and not p.id.startswith(("load.", "buy.", "cut."))              # never a value that EIA's data fix
        assert made({p.id: m.at})[m.line] - start[m.line] == pytest.approx(m.left - m.gap, abs=max(0.25, 0.25 * abs(m.gap)))           # the promise holds in a real run
        assert ("could close this inside its range" in m.text) == m.closes


@pytest.mark.data
def test_a_plant_without_crude_has_no_yields_to_compare(repo):
    plant = Plant.from_region(repo, "P3")
    assert C.against_history(repo, run(plant)) and C.against_history(repo, run(plant, Settings(availability={"CDU": 0.0}))) == ()


@pytest.mark.data
def test_the_usual_range_holds_nine_months_in_ten(repo):
    for region in ("US", "P3", "RD_2C"):
        for line, parts in (("GASOLINE", ("GASOLINE_FIN",)), ("JET", ("JET", "KEROSENE"))):
            total = sum(s.tail(120).reindex(C.reported(repo, "GASOLINE_FIN", region).tail(120).index).fillna(0.0) for s in (C.reported(repo, p, region) for p in parts) if len(s))
            middle, low, high = C.usual_range(repo, region)[line]
            assert (middle, low, high) == near((float(np.median(total)), float(np.percentile(total, 5)), float(np.percentile(total, 95)))) and low < middle < high
            assert 0.85 <= ((total >= low) & (total <= high)).mean() <= 0.95
