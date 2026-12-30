"""Write DATA_COVERAGE.md, DATA_DICTIONARY.md and SCENARIO_ASSUMPTIONS.md, so they never drift from the data and the code.

    ./.venv/Scripts/python.exe -X utf8 tools/build_docs.py [coverage] [dictionary] [assumptions]

Without a name it writes all three. Run it after a refresh that adds a source or a table, and after a change in a file of
``data/reference`` or in the assumptions of the scenario, network or refinery modules. Do not edit the three documents by hand.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from barrel.analytics import quality  # noqa: E402
from barrel.core import taxonomy as tax  # noqa: E402
from barrel.store.curated import CuratedStore  # noqa: E402
from barrel.store.repo import Repo  # noqa: E402

MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
KINDS = {"flow": "Rate over the period", "stock": "Level at the end of the period", "price": "Price", "percent": "Percentage", "days": "Number of days", "capacity": "Capacity", "quality": "Property of the oil"}

# What each column of the curated tables means. The build fails if a table gains a column that is not described here.
COLUMNS = {
    "series": ("One row for each published series: what it measures and where it comes from.", {
        "key": "BARREL's name for the series: frequency.component.product.region, then the partner if there is one",
        "freq": "D daily, W weekly, M monthly, A annual", "component": "Line of the balance or kind of price", "product": "Product code", "region": "Region or hub code",
        "partner": "The other region or country of a movement. Empty for most series.", "kind": "flow, stock, price, percent, days, capacity or quality",
        "unit": "Unit that BARREL shows", "unit_native": "Unit in the source", "source": "Publisher", "source_series_id": "Series number at the source",
        "source_name": "Title at the source", "start": "First period", "end": "Last period", "n": "Number of periods", "source_updated": "When the publisher last changed the series"}),
    "obs": ("One row for each observation.", {
        "key": "Links to `series`", "period": "Last day of the period", "native": "Value as published, in the native unit", "value": "The same value in BARREL's unit. Empty if the source gives none.",
        "flag": "Why there is no value: the source's own marker, such as W for withheld, or missing. Empty beside a value"}),
    "trade_series": ("Imports and exports by country. The columns are those of `series`, which holds the totals and the movements between regions.", None),
    "trade_obs": ("Observations for `trade_series`. Same columns as `obs`.", None),
    "balance_residuals": ("How well each monthly balance closes.", {
        "product": "Product code", "region": "Region code", "period": "Last day of the month", "implied_change": "Supply minus disposition, thousand barrels", "stock_change": "Reported change in stocks, thousand barrels",
        "residual": "implied_change minus stock_change", "reported_components": "Number of lines that EIA reports for this balance"}),
    "steo_series": ("Series in EIA's Short-Term Energy Outlook.", {
        "series_id": "Series number at EIA", "name": "Title", "units": "Unit", "freq": "Frequency", "start": "First period", "end": "Last period, which can be a forecast", "n": "Number of periods", "last_updated": "Date of the outlook"}),
    "steo_obs": ("History and forecasts in EIA's Short-Term Energy Outlook.", {
        "source_series_id": "Links to `steo_series`", "period": "Last day of the period", "value": "Value in the unit of the series", "flag": "Why there is no value. EIA does not mark which months are forecasts"}),
    "refineries": ("One row for each refinery in EIA's annual refinery capacity report, with its unit capacities side by side.", {
        "refinery_id": "BARREL's stable identifier", "name": "Short name", "operator": "Operator in the report", "parent": "Parent company", "site": "Town in the report", "state": "State", "padd": "Reporting region",
        "district": "EIA refining district", "lat": "Latitude", "lon": "Longitude", "location_basis": "How the position was found", "operating_classification": "Kind of operation, as EIA classifies it",
        "cdu_operable_bcd": "Operable crude capacity, barrels per calendar day", "cdu_operating_bcd": "Of that, capacity in operation", "cdu_idle_bcd": "Of that, idle capacity",
        "cdu_bsd": "Crude capacity in barrels per stream day", "capacity_date": "Day that the capacities describe", "released": "Day on which EIA published the report",
        "padd_share": "Share of the region's crude capacity, 0 to 1", "us_share": "Share of the country's crude capacity, 0 to 1", "complexity_index": "Complexity index, BARREL's estimate",
        "complexity_basis": "How the index was worked out", "complexity_unscored": "Kinds of unit that have no published factor, so the index leaves them out"}),
    "refinery_units": ("Every capacity figure that a refinery reports.", {
        "refinery_id": "Links to `refineries`", "unit_id": "Kind of unit", "unit_name": "Name of the unit", "unit_group": "Process family", "source_label": "Label in the report",
        "basis": "charge, what the unit takes in, or production, what it makes", "value": "Capacity",
        "unit": "b/cd barrels per calendar day, b/sd barrels per stream day, MMcf/d million cubic feet a day, st/d short tons a day", "year_basis": "current, 1 January of the year of the report, or next, what the owner expects a year later"}),
    "degree_days": ("Heating and cooling need by region: the average of its states, weighted by the number of people.", {
        "freq": "D daily or W weekly", "region": "Region code", "period": "Last day of the period", "basis": "observed, or forecast for the days ahead", "hdd": "Heating degree days, Fahrenheit", "cdd": "Cooling degree days, Fahrenheit",
        "hdd_normal": "Normal heating degree days for that time of year, from 1991 to 2020", "cdd_normal": "Normal cooling degree days, the same way",
        "hdd_normal_then": "Normal heating degree days as they could have been worked out on that day, from the years before. For everything that must not know the future", "cdd_normal_then": "Normal cooling degree days, the same way",
        "days": "Days with data", "complete": "True when every day has data",
        "known_at": "When the figure became public. Past views hide it before that time."}),
    "state_demand": ("Yearly petroleum use by state and sector.", {
        "state": "State", "year": "Year", "product": "Product code", "sector": "Sector", "kb": "Thousand barrels in the year", "kbd": "Thousand barrels a day", "source_series_id": "Series number at EIA"}),
    "rates": ("U.S. Treasury bill rates. They give the arbitrage worksheet its default interest rate.", {
        "date": "Day", "tenor": "Weeks to maturity: 4W, 13W or 26W", "pct": "Rate in percent a year", "basis": "coupon_equivalent, which the worksheet uses, or bank_discount"}),
}


def table(head: list[str], rows: list[list]) -> str:
    clean = [["" if c is None else str(c).replace("|", "\\|").replace("\n", " ") for c in r] for r in rows]
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(r) + " |" for r in clean)])


def span(row: dict, freq: str) -> str:
    if row["status"] == "none":
        return "–"
    first, last = row["start"], row["end"]
    text = f"{first:%Y} to {last:%Y}" if first.year != last.year else f"{first:%Y}"
    if row["status"] == "ended":
        return f"{text} (ended {MONTHS[last.month - 1]})"
    return text + (f", {row['missing']:,} missing" if row["missing"] else "")


def heading(title: str, version: str, latest: dict[str, str]) -> str:
    return (f"# {title}\n\nThis file is generated by `tools/build_docs.py` from dataset `{version}`. Do not edit it by hand.\n\n"
            f"Latest period in this dataset: week ending {latest['W']}, month {latest['M']}.\n")


def coverage(repo: Repo, report: dict, registry: dict, version: str, latest: dict[str, str]) -> str:
    out = [heading("Data coverage", version, latest)]
    out.append("## What BARREL holds\n")
    used = [d for d in registry["datasets"] if d["status"] == "in_use"]
    out.append(table(["Dataset", "Publisher", "How often", "History", "Delay"], [[f"[{d['name']}]({d['url']})", d["publisher"], d["frequency"], d["historical_coverage"], d["publication_lag"]] for d in used]))

    regions = ["US", *tax.PADDS, *tax.SUBPADDS]
    for freq, title in (("M", "Monthly balances"), ("W", "Weekly balances")):
        out.append(f"\n## {title}\n\nYears covered for each line and region. A dash means that EIA does not publish the combination. \"Missing\" counts periods without a value between the first and the last one.\n")
        for product in tax.PRODUCTS:
            rows = quality.coverage(repo, product, freq)
            if not rows:
                continue
            by: dict[str, dict[str, str]] = {}
            for r in rows:
                by.setdefault(r["component"], {})[r["region"]] = span(r, freq)
            if all(v == "–" for line in by.values() for v in line.values()):
                continue
            out.append(f"\n### {tax.PRODUCTS[product].name}\n")
            out.append(table(["Line", *regions], [[tax.COMPONENTS[c].name, *(line.get(r, "–") for r in regions)] for c, line in by.items()]))
    out.append("\nRegions: " + ", ".join(f"{r} = {tax.REGIONS[r].name}" for r in regions) + ".\n")

    out.append("\n## Why cells are empty\n")
    out += [f"* {text}" for *_, text in quality.REASONS] + ["* EIA does not publish the other missing combinations."]

    checks = report["checks"]
    good = sum(c["ok"] for c in checks)
    out.append(f"\n## Checks on this dataset\n\n{good} of {len(checks)} checks passed. A refresh goes live only if every critical check passes.\n")
    out.append(table(["Check", "Result", "Detail"], [[c["name"], "Passed" if c["ok"] else "Warning", c["detail"]] for c in checks]))
    gaps = quality.largest_gaps(repo, top=10)
    listed = gaps[gaps.kbd.abs() >= 0.05]           # a smaller one would read 0.0
    out.append("\n## Largest gaps in the balances since 2015\n\nSupply minus disposition should equal the change in stocks. These months miss by most. BARREL shows the gap as its own line and never hides it in demand.\n")
    out.append(table(["Product", "Region", "Month", "Gap, kb/d"], [[g.product, g.region, f"{g.period:%b %Y}", f"{g.kbd:,.1f}"] for g in listed.itertuples()]))
    if len(listed) < len(gaps):
        out.append("\nAll other months close to within 0.05 kb/d.")
    out.append("\n## Looked at and not used\n")
    out.append(table(["Dataset", "Why not"], [[d["name"], d["reason"]] for d in registry["considered_and_rejected"]]))
    return "\n".join(out).rstrip() + "\n"


def dictionary(repo: Repo, report: dict, version: str, latest: dict[str, str]) -> str:
    out = [heading("Data dictionary", version, latest)]
    out.append("## Classes\n\nEvery figure in BARREL carries one of these classes, on the screen and in the API.\n")
    out.append(table(["Class", "Meaning"], [[k, v] for k, v in tax.CLASS_DESCRIPTIONS.items()]))
    out.append("\n## Units\n\n* Flows: thousand barrels a day (kb/d). EIA's monthly totals are divided by the days in the month.\n* Stocks: million barrels (MMbbl) at the end of the period.\n* Refinery capacity: barrels per calendar day for crude units and barrels per stream day for most others, as EIA reports them.\n* Product prices: dollars per gallon or cents per gallon. Crude prices: dollars per barrel. One barrel is 42 gallons.\n")
    out.append("## Keys\n\n`W.stocks_end.DISTILLATE.P1` means: weekly, ending stocks, distillate, East Coast. A fifth part names a partner, for example the region or country at the other end of a movement.\n")
    out.append("## Balance lines\n")
    used = repo.table("series")
    lines = []
    for code in tax.COMPONENTS:
        hit = used[used.component == code]
        if len(hit):
            lines.append([tax.COMPONENTS[code].name, f"`{code}`", ", ".join(sorted(hit.unit.unique())), KINDS[hit.kind.iloc[0]], tax.COMPONENTS[code].note, len(hit)])
    out.append(table(["Line", "Code", "Unit", "Kind", "Note", "Series"], lines))
    out.append("\n## Products\n")
    out.append(table(["Product", "Code", "Note", "Series"], [[v.name, f"`{k}`", v.note, int((used["product"] == k).sum())] for k, v in tax.PRODUCTS.items()]))
    out.append("\n## Regions\n")
    out.append(table(["Region", "Code", "States"], [[v.name, f"`{k}`", ", ".join(v.states)] for k, v in tax.REGIONS.items()]))
    out.append("\n## Tables\n\nParquet files in `data/curated/<version>/`.\n")
    unknown = []
    for name, info in report["tables"].items():
        about, columns = COLUMNS.get(name, (None, {}))
        if about is None:
            unknown.append(name)
            continue
        out.append(f"### `{name}`: {info['rows']:,} rows\n\n{about}\n")
        if columns is None:
            continue
        frame = repo.store.read(name)
        rest = [c for c in frame.columns if c not in columns]
        out.append(table(["Column", "Meaning"], [[f"`{c}`", columns[c]] for c in frame.columns if c in columns]) + "\n")
        if name == "refineries":
            marks, sizes = [c for c in rest if c.startswith("has_")], [c for c in rest if c.endswith(("_bsd", "_mmcfd", "_std"))]
            out.append(f"{len(marks)} columns say whether the refinery has a kind of unit: " + ", ".join(f"`{c}`" for c in marks) + ".\n")
            out.append(f"{len(sizes)} columns hold the capacity of one kind of unit, 0 where there is none: " + ", ".join(f"`{c}`" for c in sizes)
                       + ". The end of the name gives the unit: `bsd` is barrels per stream day, `mmcfd` million cubic feet a day and `std` short tons a day.\n")
            rest = [c for c in rest if c not in marks and c not in sizes]
        unknown += [f"{name}.{c}" for c in rest]
    if unknown:
        raise SystemExit("Describe these in COLUMNS first: " + ", ".join(unknown))
    return "\n".join(out).rstrip() + "\n"


# ---------------------------------------------------------------------------
# SCENARIO_ASSUMPTIONS.md
# ---------------------------------------------------------------------------
PRODUCT_WORDS = {"GASOLINE": "gasoline", "DISTILLATE": "distillate", "JET": "jet fuel", "CRUDE": "crude"}
#: What each of the user's own numbers is called, and the end of the record's id that holds its range.
OWN_NUMBERS = {"size": "Size of a shock", "days": "Days at full size", "recovery_days": "Days to recover", "share": "Share that is hit", "delay": "Days late", "process": "Result of the process model for a unit outage",
               "refining": "Crude runs lost in a hurricane", "imports": "Imports, exports, shipments or crude output lost in a hurricane", "output": "Gasoline output lost in a grade switch"}


def figure(x: float | None, digits: int = 3) -> str:
    """A number for a table: no needless zeros, a comma for thousands and a real minus sign."""
    if x is None or not np.isfinite(x):
        return "–"
    text = f"{x:,.0f}" if abs(x) >= 100 or abs(x - round(x)) < 1e-9 else f"{float(f'{x:.{digits}g}'):,.8f}".rstrip("0").rstrip(".")
    return "0" if text == "-0" else text.replace("-", "−")


def ends(low: float | None, high: float | None, unit: str = "") -> str:
    return "–" if low is None and high is None else f"{figure(low)} to {figure(high)}{'%' if unit == '%' else f' {unit}' if unit else ''}"


def cite(source: dict | None) -> str:
    return "" if not source else f"[{source['publisher']}]({source['url']})" if source.get("url") else source["publisher"]


def short(text: str, sentences: int = 2) -> str:
    """The first sentences of a note. The screen shows the whole note beside the value."""
    parts = re.split(r"(?<=[.!?]) (?=[A-Z$0-9])", " ".join(text.split()))
    return " ".join(parts[:sentences])


def plain(day) -> str:
    """A date in words: 9 March 2026."""
    return f"{day.day} {day:%B %Y}"


def upper(text: str) -> str:
    return text[:1].upper() + text[1:]


def ranked_label(row: dict) -> str:
    """The name of an assumption without the name of its shock. A response keeps its name, because there are several."""
    text = upper(row["label"].split(": ", 1)[-1] if row["id"].startswith("shock.") else row["label"])
    return "Size of the shock" if text == "Size" else text


def scenario_part(repo: Repo) -> tuple[list[str], list[list]]:
    """The scenario engine: inputs, ranges, what BARREL fills in, responses and the ready-made scenarios. Also returns rows for the summary of what matters most."""
    from barrel.scenario import baseline as BL, engine as N, evidence as E, form, responses as A, results as O, shocks as K, templates as T

    base, out, lead = BL.get_baseline(repo), [], []
    regions = {r: tax.REGIONS[r].short for r in tax.PADDS}

    # What the user enters
    rows = []
    for cls in K.SHOCK_TYPES:
        name = K.SHOCK_NAMES[cls.model_fields["type"].default]
        for f in form.fields(cls, ("id", "label", "enabled", "start", "days", "recovery", "recovery_days")):
            if f["kind"] not in {"number", "whole number"}:
                continue
            unit = next((x["default"] for x in form.fields(cls) if x["name"] == "unit"), f["unit"]) if f["name"] == "size" else f["unit"]
            low, high = (f["pct_low"], f["pct_high"]) if unit == "%" and f["pct_low"] is not None else (f["low"], f["high"])
            rows.append([name, f["title"], "–" if f["default"] is None else figure(f["default"]), ends(low, high), unit, f["about"] or ""])
            name = ""
    out.append("### What you enter\n\nEvery shock also has a start, a length (14 days unless you change it, at most 180) and a recovery: at once, the same amount each day, or fast at first and then slow. "
               "The table shows the other numbers. \"Starts with\" is only the value in the empty form. It says nothing about what is likely.\n")
    out.append(table(["Shock", "Number", "Starts with", "Allowed", "Unit", "Note"], rows))
    out.append("\n**Where a size is in percent,** it is a share of the flow in the baseline, BARREL's projection of stocks and flows without a shock.\n")

    # Every record of the ready-made scenarios, and of one grade switch, which has no template
    runs = [(t, N.run(repo, s)) for t in T.templates(repo) if t.reason is None for s in t.scenarios]
    switch = N.run(repo, K.Scenario(name="Grade switch", shocks=[K.SpecTransition()]), bands=False)
    records: dict[str, K.Assumption] = {}
    for _, run in runs:
        for i, a in run.ctx.book.items.items():
            records.setdefault(i, a)

    spans: dict[str, tuple] = {}
    for a in [*records.values(), *switch.ctx.book.items.values()]:
        key = a.id.split(".")[-1]
        if a.id.startswith("shock.") and key in OWN_NUMBERS and a.central and a.low < a.high and key not in spans:
            spans[key] = (100 * a.low / a.central, 100 * a.high / a.central, a)
    rows = [[OWN_NUMBERS[k], f"{ends(a.low, a.high, '%')}, the range of past storms" if k == "refining" else f"{figure(low)}% to {figure(high)}% of your value", "Yes" if a.in_band else "No", short(a.basis.replace("You set this. ", ""), 1)]
            for k, (low, high, a) in ((k, spans[k]) for k in OWN_NUMBERS if k in spans)]
    out.append("### The range around your own numbers\n\nBARREL also tests each number that you enter at a low and a high value. That shows how much the result depends on it. "
               "Ranges that only show this stay out of the 80% band, because you know best how sure you are.\n")
    out.append(table(["Number", "Range that BARREL tests", "Part of the 80% band", "Why"], rows))

    # What BARREL fills in
    filled = [a for i, a in records.items() if not i.startswith(("shock.", "response.", "floor.", "loss.")) and (not i.startswith("yield.") or ".P3." in i)] + [a for i, a in records.items() if i in {"response.pace"}]
    out.append("\n### What BARREL fills in\n\nThese values come from the data. The examples are those of the ready-made scenarios. A scenario for another region or month takes the figures of that region and month.\n")
    out.append(table(["Assumption", "Low", "Central", "High", "Unit", "Class", "Where it comes from"], [[a.label, figure(a.low), figure(a.central), figure(a.high), a.unit, a.data_class.value, a.basis] for a in filled]))

    # Values by region
    rows = []
    for r, name in regions.items():
        u, cold = base.utilization.loc[r], E.cold_sensitivity(repo, r, "DISTILLATE")
        share = E.yields(repo, r, base.dates[1], base.dates[30]).fuels
        rows.append([name, f"{figure(float(u['now']))} ({ends(float(u['low']), float(u['high']))})", *(figure(share[p].mean) for p in ("GASOLINE", "DISTILLATE", "JET")),
                     "–" if cold is None else f"{figure(cold.slope)} ({ends(cold.slope - 1.2816 * cold.error, cold.slope + 1.2816 * cold.error)})"])
    out.append(f"\n### Values by region\n\nUtilization is the average of the latest four weeks, with the range of the last year. Yields are barrels of a product from 100 barrels of crude, from EIA's reports for the calendar months from {base.dates[1]:%B} to {base.dates[30]:%B} in the last three years. "
               "The last column says how much heating demand one colder degree adds, with its 80% range. BARREL measures it on winter months since 2010.\n")
    out.append(table(["Region", "Utilization, %", "Gasoline yield, %", "Distillate yield, %", "Jet fuel yield, %", "Distillate demand, kb/d for each °F"], rows))
    loose = [K.PLACE[r] for r in regions if (c := E.cold_sensitivity(repo, r, "DISTILLATE")) and abs(c.slope) < 1.96 * c.error]
    if loose:
        out.append(f"\n**No clear link** for {listing(loose)}: chance alone could explain the effect that past winters show there. BARREL says so if you use a cold snap in one of them.")

    out.append(f"\n### How low stocks can go\n\nNobody publishes how much oil a region's tanks need in order to work. BARREL takes the lowest weekly level since {base.floor_since} instead. Below it, the model counts demand that is not met, or crude runs that stop. "
               "Where stocks were lower before that year, the older level is the low end of the range.\n")
    rows = []
    for r, name in regions.items():
        i = tax.PADDS.index(r)
        rows.append([name, *(f"{figure(float(base.floor[i, p]))} ({pd.Timestamp(base.floor_date[i, p]):%b %Y})" for p in range(len(tax.CORE_PRODUCTS)))])
    out.append(table(["Lowest level, MMbbl", *(tax.PRODUCTS[p].short for p in tax.CORE_PRODUCTS)], rows))

    # Responses
    out.append("\n### How the market responds\n\nBARREL suggests responses for the largest shortages. Each one starts after a delay, builds up and never passes a limit. **No public source measures these times.** They are BARREL's judgement, so check them first.\n")
    out.append(table(["Response", "Starts after, days", "Days to full size", "Reason"], [[name, " / ".join(figure(x) for x in a), " / ".join(figure(x) for x in b), upper(why.removeprefix("BARREL's assumption: "))]
                                                                                             for name, (a, b, why) in [*((K.RESPONSE_NAMES[k], x) for k, x in A.TIMING.items()), *((f"{K.RESPONSE_NAMES[k]}, {regions[r]}", x) for (k, r), x in A.ELSEWHERE.items())]]))
    demand = " / ".join(f"{figure(x)}%" for x in A.DEMAND_PCT)
    out.append(f"\nThe three numbers are low, central and high.\n\n**The limit** is half of the room that the last five years show, tested from a quarter of that room to all of it. The room is the distance between the baseline and the most helpful value of the same calendar months: the highest for imports and receipts, the lowest for exports. "
               "For refinery runs it is the best four weeks. This is what the market has done, not a measured capacity. Three things can leave less room:\n\n"
               "* Gasoline, distillate and jet fuel share the pipelines and ships between two regions, so they share the room there.\n"
               "* A region helps only as far as its own stocks stay above their lowest level on record.\n"
               "* All suggested responses together close a gap only at the speed of the past: see \"Part of a gap that suggested responses close in a month\" above.\n\n"
               f"**Off until you switch it on:** lower demand ({demand} of demand), and shipping less to a neighbour, because that only moves the shortage. Fewer exports are off where higher exports caused the shortage, or where buyers abroad already share the loss. If a region's tanks run dry, BARREL switches both kinds of cut in shipments on by itself.\n\n"
               f"The room for imports and exports on {plain(base.origin)}, in kb/d:\n")
    rows, none = [], []
    for r, name in regions.items():
        for p in ("GASOLINE", "DISTILLATE", "JET"):
            i, e = A.room(base, "imports", r, p, None, 90), A.room(base, "exports", r, p, None, 90)
            if max(i.now, i.best, e.now) >= 10:
                rows.append([name, tax.PRODUCTS[p].short, figure(round(i.now)), figure(round(i.best)), figure(round(e.now)), figure(round(e.best))])
                none += [f"{name} {PRODUCT_WORDS[p]} {kind}" for kind, over in (("imports", round(i.now) > round(i.best)), ("exports", round(e.now) < round(e.best))) if over]
    out.append(table(["Region", "Product", "Imports now", "Highest for the season", "Exports now", "Lowest for the season"], rows))
    out.append("\n\"Now\" is the average of the baseline over the next 90 days. The highest and the lowest are those of the same calendar months in the last five years."
               + (f" For {listing(none)} the baseline is already beyond that value, so there is no room left." if none else ""))

    loss = [a for i, a in records.items() if i.startswith("loss.")]
    if loss:
        out.append("\n### Who goes short after a refinery loss\n\nIf \"Share the loss with buyers\" is on, a loss of refinery output also cuts shipments to other regions and exports. Otherwise the region's own tanks cover it first.\n")
        out.append(table(["Assumption", "Low", "Central", "High", "Unit", "Class", "Where it comes from"], [[a.label, figure(a.low), figure(a.central), figure(a.high), a.unit, a.data_class.value, a.basis] for a in loss]))

    storms = E.storm_history(repo)
    if storms:
        out.append(f"\n### What past storms did\n\nThe form for a hurricane starts with {figure(K.Hurricane.model_fields['refining_pct'].default)}% of Gulf Coast runs lost, falling back to nothing over the recovery. BARREL tests the whole range of the past episodes:\n")
        out.append(table(["Episode", "Largest weekly fall in crude runs", "Crude not run in eight weeks, MMbbl"], [[f"{name}, {E.STORMS[name][0][:4]}", f"{figure(x)}%", figure(storms.lost[name])] for name, x in storms.worst.items()]))

    # The ready-made scenarios and what moves them
    out.append("\n### The ready-made scenarios\n\n" + table(["Scenario", "What happens", "Where the size comes from"], [[t.name, t.about, t.size] for t in T.templates(repo)]))
    rows = []
    for t, run in runs:
        seen = O.views(repo, run)
        cell = O.largest(seen)
        found = O.sensitivity(run, seen[cell], top=3)
        two = lambda x: figure(round(x, 2))
        say = [f"{ranked_label(x)}: {x['low']['input']} to {x['high']['input']} gives {two(x['low']['result'])} to {two(x['high']['result'])}" for x in found["rows"]]
        rows.append([run.scenario.name, f"{regions[cell[0]]} {PRODUCT_WORDS[cell[1]]}", two(found["base"]), *(say + ["–"] * 3)[:3]])
        if found["rows"] and t.id in {"refinery-outage", "receipts-cut", "hurricane"}:
            x = found["rows"][0]
            lead.append(["Scenarios", f"{t.name}: largest gap in {regions[cell[0]]} {PRODUCT_WORDS[cell[1]]} stocks, {two(found['base'])} MMbbl", ranked_label(x), f"{two(x['low']['result'])} to {two(x['high']['result'])} MMbbl"])
    out.append("\n### What matters most in each of them\n\nBARREL moves one assumption at a time to its low and its high value and works out the largest gap to the baseline again, in MMbbl. The screen shows the same ranking for your own scenario, under \"What matters most\".\n")
    out.append(table(["Scenario", "Largest gap in", "MMbbl", "First", "Second", "Third"], rows))
    return out, lead


def reverse_part(repo: Repo) -> tuple[list[str], list[list]]:
    from barrel.scenario import reverse as V

    names = {k: g.name for k, g in V.TARGETS.items()}
    out = [table(["Question", "Usual target", "Usual length, days", "What the answer measures"], [[q.about, names[q.target] + (f" ({figure(V.USUAL_COVER)} days)" if q.target == "cover" else ""), figure(q.days), q.noun] for q in V.QUESTIONS.values()]),
           "\nThe targets you can choose:\n", table(["Target", "Meaning"], [[g.name, g.about] for g in V.TARGETS.values()]),
           f"\nIf stocks are already below the five-year low, BARREL asks about the lowest level on record instead and says so. Extra supply gets {V.SETTLE} days before the target counts, or {V.CATCH_UP} if stocks are below the target when it starts.\n",
           "**Ranges.** The example is East Coast distillate:\n"]
    rows, lead, seen = [], [], set()
    for id in V.QUESTIONS:
        for i, a in V.prepare(repo, V.ReverseQuestion(question=id, region="P1", product="DISTILLATE")).ctx.book.items.items():
            kind = (i, a.unit) if i == "reverse.target" else i
            if i.startswith("reverse.") and kind not in seen and a.low < a.high:
                seen.add(kind)
                rows.append([a.label, figure(a.low), figure(a.central), figure(a.high), a.unit, a.data_class.value, a.basis])
    out.append(table(["Assumption", "Low", "Central", "High", "Unit", "Class", "Where it comes from"], rows))
    rows = []
    for id in V.QUESTIONS:
        x = V.solve(repo, V.ReverseQuestion(question=id, region="P1", product="DISTILLATE"))
        ranked, answer = x["sensitivity"]["rows"], x["answer"]
        say = [f"{r['label']}: {figure(r['low']['result'])} to {figure(r['high']['result'])}" for r in ranked[:2]]
        rows.append([x["title"], figure(answer["value"]), ends(answer["low"], answer["high"]), *(say + ["–"] * 2)[:2]])
        if id == "loss" and ranked:
            lead.append(["Reverse stress test", f"{x['title'].rstrip('?')}: {figure(answer['value'])} kb/d", ranked[0]["label"], f"{figure(ranked[0]['low']['result'])} to {figure(ranked[0]['high']['result'])} kb/d"])
    out.append("\n**What matters most.** Answers for East Coast distillate, in kb/d:\n")
    out.append(table(["Question", "Answer", "80% range", "First", "Second"], rows))
    return out, lead


def refining_part(repo: Repo) -> tuple[list[str], list[list], list[str]]:
    """The process model: settings that matter, outages and the full list of parameters for the average US plant."""
    from barrel.refining import process as F
    from barrel.scenario import evidence as E

    lib, plant = F.library(), F.Plant.from_region(repo, "P3")
    given, main = F.usual_utilization(repo, plant), ("GASOLINE", "DISTILLATE", "JET")
    share = lambda own: (lambda r: np.array([100 * r.products[p] / r.balance.feed for p in main]))(F.run(plant, F.Settings(utilization=given, overrides=own)))
    start, moved = share({}), []
    known = F.parameters(plant)
    for p in known.values():
        if p.group == "outage":
            continue
        steps = []
        for end in (p.low, p.high):
            if end is None or abs(end - p.value) < 1e-9:
                steps.append(np.zeros(3))
                continue
            try:
                steps.append(share({p.id: end}) - start)
            except ValueError:                      # the ranges of two settings can exclude each other
                steps.append(np.zeros(3))
        moved.append((float(max(np.abs(x).max() for x in steps)), p, steps))
    moved.sort(key=lambda x: -x[0])
    both = lambda steps, k: "–" if max(abs(x[k]) for x in steps) < 0.05 else " / ".join(("+" if x[k] > 0.05 else "") + figure(round(float(x[k]), 1)) for x in steps)
    out = [f"The Gulf Coast makes {figure(start[0])} barrels of gasoline, {figure(start[1])} of diesel and heating oil and {figure(start[2])} of jet fuel from 100 barrels of crude in the model. This table moves one setting at a time to the low and the high end of its range. The effects are in the same unit:\n",
           table(["Setting", "Low", "Usual", "High", "Unit", "Basis", "Gasoline", "Diesel", "Jet fuel"],
                 [[p.name, figure(p.low), figure(p.value), figure(p.high), p.unit, p.basis.capitalize(), *(both(steps, k) for k in range(3))] for _, p, steps in moved[:12]])]
    lead = [["Process model", f"Gulf Coast yields: {figure(start[0])}% gasoline, {figure(start[1])}% diesel, {figure(start[2])}% jet fuel", moved[0][1].name, f"One of the three moves by up to {figure(round(moved[0][0], 1))} points"]]

    rate = min(float(given or 0.9), 1.0)
    rows = []
    for row in lib.raw["outages"]["units"]:
        u = row["unit"]
        change = E.units_out(repo, region="P3", refinery_id=None, availability={u: 0.0}, utilization=rate, capacity_kbd=300.0, crude=None)
        cut = known.get(f"crude_cut.{u}")
        rows.append([F.UNITS[u], "All of it" if cut is None else f"{figure(cut.value)} ({ends(cut.low, cut.high)})", *(figure(round(change.get(k, 0.0))) for k in ("CRUDE", *main))])
    out.append(f"\n**When a unit stops,** the plant also cuts crude, because the feed of the unit has no home. How far it cuts is mostly judgement: few public reports say it. The table shows a plant of 300 kb/d with the average units of the Gulf Coast, at {100 * rate:.0f}% of capacity, in kb/d:\n")
    out.append(table(["Unit that stops", "Barrels of crude cut for each barrel of lost feed (range)", "Crude", "Gasoline", "Diesel", "Jet fuel"], rows))
    listed = [k for k in ("spare_capacity", "outage_purchases", "replacement_hydrogen", "outage_octane_min") if k in known]
    out.append("\nOther rules of an outage:\n\n" + table(["Setting", "Low", "Usual", "High", "Unit", "Basis"], [[known[k].name, figure(known[k].low), figure(known[k].value), figure(known[k].high), known[k].unit, known[k].basis.capitalize()] for k in listed]))

    usual = F.parameters(F.Plant.of_type("us_average"))
    count = pd.Series([p.basis for p in usual.values()]).value_counts()
    out.append(f"\nThe model has {len(usual)} settings for the average US plant: {count.get('published', 0)} are published values and {len(usual) - count.get('published', 0)} are assumptions. [All of them](#every-setting-of-the-process-model) stand at the end of this document.")
    long, group = [], None
    names = {"operation": "Operation", "crude": "Crude", "yields": "Yields of the units", "blending": "Blending", "purchases": "Purchases", "outage": "Outages"}
    for g, title in names.items():
        rows = [[p.name, F.UNITS.get(p.process, "") if p.process else "", figure(p.low), figure(p.value), figure(p.high), p.unit, cite(lib.sources.get(p.source)) if p.basis == "published" else "Assumption"] for p in usual.values() if p.group == g]
        if rows:
            long += [f"\n#### {title}\n", table(["Setting", "Unit of the plant", "Low", "Usual", "High", "Measured in", "Source"], rows)]
    return out, lead, long


def margin_part(repo: Repo) -> tuple[list[str], list[list]]:
    """Costs, stand-in prices and what moves the margin. It shows changes only, because the margin itself rests on market prices that BARREL may not pass on."""
    from barrel.refining import economics as W, process as F
    from barrel.scenario import logistics as L

    lib, book, plant = F.library(), L.book(), F.Plant.from_region(repo, "P3")
    source = lambda i: cite(lib.sources.get(i)) or cite(book.sources.get(i))
    words = {"assumption": "Assumption", "tariff": "Filed tariff", "derived": "Worked out", "outlook": "EIA's outlook", "owner": "The owner's report"}
    out = [table(["Cost", "Low", "Usual", "High", "Unit", "Basis", "Source", "Note"], [[c.name, figure(c.low), figure(c.usual), figure(c.high), c.unit, words.get(c.basis, c.basis), source(c.source), short(c.note)] for c in W.costs(repo, plant).values()])]
    rows, done = [], set()
    for padd in ("P3", "P1", "P2"):
        for item, rule in W.rules(padd).items():
            if rule.proxy and (item, rule.formula) not in done and item != "feed.hydrogen":
                done.add((item, rule.formula))
                rows.append([W.item_name(item) + ("" if padd == "P3" else f", {F.in_text(padd)}"), rule.formula, f"{figure(100 * rule.low)}% to {figure(100 * rule.high)}%", rule.reason])
    out.append("\n**Stand-ins for missing prices.** EIA has spot prices for gasoline, diesel and jet fuel at a few hubs. For everything else a rule stands in. The range is a share of the value that the rule gives:\n")
    out.append(table(["Product or bought feed", "Rule", "Range", "Why"], rows))

    usual = W.evaluate(repo, plant)
    start, stand_ins = usual.now.per["cash_margin"], W.proxy_range(usual.run, usual.terms)
    left = lambda i, x: 0.0 if x is None else W.evaluate(repo, plant, edits=W.Edits(**{i: x})).now.per["cash_margin"] - start
    signed = lambda x: ("+" if x >= 0.05 else "") + figure(round(x, 1))
    moved = sorted([("Share of the operating cost that moves with throughput" if i == "variable_pct" else c.name, left(i, c.low), left(i, c.high)) for i, c in W.costs(repo, plant).items() if c.low is not None or c.high is not None]
                   + [("All stand-in prices together", stand_ins.low - start, stand_ins.high - start)], key=lambda x: -max(abs(x[1]), abs(x[2])))
    out.append("\n**What matters most.** Change of the cash margin in $/bbl of crude, if one cost goes to the end of its range:\n")
    out.append(table(["Cost", "Low end", "High end"], [[name, signed(low), signed(high)] for name, low, high in moved]))
    if any(max(abs(low), abs(high)) < 0.05 for _, low, high in moved):
        out.append("\nThe share that moves with throughput counts only when the plant runs less than usual. The smaller it is, the more a slowdown costs.")
    out.append("\n**Prices move the margin more,** because in a month they usually change by much more than $1. The tab \"Economics\" shows by how much. If one published price rises by $1 a barrel and the others stay, the margin changes by:\n")
    out.append(table(["Price", "$/bbl of crude"], [[s.name, ("+" if s.per_dollar > 0 else "") + figure(round(s.per_dollar, 2))] for s in sorted(W.sensitivities(repo, usual.run, usual.terms), key=lambda s: -abs(s.per_dollar))
                                                       if s.id in usual.terms.prices.board.price and abs(s.per_dollar) >= 0.005]))
    name, low, high = moved[0]
    return out, [["Refinery margin", "Cash margin of the Gulf Coast as one plant", name, f"Margin changes by {signed(low)} to {signed(high)} $/bbl"]]


def network_part(repo: Repo) -> tuple[list[str], list[list], list[str]]:
    from barrel.scenario import logistics as L, network_data as D, network_lp as M

    book, months = L.book(), {p: D.month(repo, p) for p in ("DISTILLATE", "GASOLINE", "JET")}
    problems = {p: M.build(m) for p, m in months.items()}
    solved = {p: M.solve(x) for p, x in problems.items()}
    costs = problems["DISTILLATE"].lever_costs
    label = {"stocks": "Change stocks", "exports": "Change exports", "output": "Change refinery output", "unmet": "Leave demand unmet"}
    period = next(iter(months.values())).period
    out = [f"**Limits.** A flow can rise to its highest month of the last {D.D.HIGH_MONTHS // 12} years. Where a source publishes a capacity and the other products leave less room, the lower figure counts. **That month is not a capacity.** Two rules hold flows up. Barrels that cross a border both ways stay. And ships keep what they landed in the Lower Atlantic states, because no products pipeline from the Gulf Coast reaches Florida.\n",
           "**Costs of last resort.** These four costs are not prices. They only set the order in which the model gives way when trips alone cannot supply a region. The first three stand above the dearest trip in the model:\n",
           table(["Change", "$/bbl for distillate", "Why"], [[label[k], figure(v), M.LEVER_REASON[k]] for k, v in costs.items()])]

    fees = ("loss_marine", "insurance_marine", "harbor_maintenance_fee", "duty_distillate", "duty_gasoline_jet", "superfund_tax", "terminal_pipe_to_vessel_gulf", "terminal_pipe_to_vessel_sf", "terminal_products_throughput", "inspection", "interest_in_transit")
    titles = {"loss_marine": "Losses on a ship", "insurance_marine": "Cargo insurance", "harbor_maintenance_fee": "Harbor maintenance fee", "duty_distillate": "Import duty, distillate", "duty_gasoline_jet": "Import duty, gasoline and jet fuel",
              "superfund_tax": "Federal petroleum tax", "terminal_pipe_to_vessel_gulf": "Loading onto a ship, Gulf Coast", "terminal_pipe_to_vessel_sf": "Loading onto a ship, San Francisco", "terminal_products_throughput": "Terminal at the destination (marginal barrel only)",
              "inspection": "Inspection (marginal barrel only)", "interest_in_transit": "Interest while in transit"}
    rows = []
    for i in fees:
        h = book.handling[i]
        v = h["value"]
        rows.append([titles[i], figure(v["low"]), figure(v["mid"]), figure(v["high"]), h["unit"], L.BASIS[h["basis"]], ", ".join(dict.fromkeys(cite(book.sources.get(s)) for s in (h.get("source_ids") or [])[:2])), short(h.get("reason") or h.get("what_it_is") or "", 2)])
    less, usual, more = (L.CREDITS[c] for c in L.CASES)
    credit = L.fuel_credits()
    rows.append(["Renewable fuel credits on an import", figure(credit.low), figure(credit.mid), figure(credit.high), "$/bbl", L.BASIS["example"], "", f"A round example. {usual[0]:.0%} of each gallon needs a credit that costs ${usual[1]:.2f}. The range runs from {less[0]:.0%} at ${less[1]:.2f} to {more[0]:.0%} at ${more[1]:.2f}. No free source gives the price"])
    out.append("\n**Fees and charges on a trip:**\n")
    out.append(table(["Charge", "Low", "Middle", "High", "Unit", "Basis", "Source", "Note"], rows))
    out.append("\n**The price of a foreign barrel is an example.** No free source gives it. It starts at the Gulf Coast price less the fuel credits, so the two cancel until you type a price.\n")

    rows, lead = [], []
    base = {p: solved[p].cost for p in problems}
    cases = {p: {c.id: c for c in M.what_if(x)} for p, x in problems.items()}
    gap = lambda p, i: "–" if i not in cases[p] else "No answer" if cases[p][i].solution is None else (lambda x: ("+" if x > 0.05 else "") + figure(round(x, 1)) + "%")(100 * (cases[p][i].solution.cost / base[p] - 1))
    for i, text, _ in M.WHAT_IF:
        rows.append([text, *(gap(p, i) for p in problems)])
    out.append(f"**What matters most.** Change in the lowest total cost for {period:%B %Y}, if one thing changes:\n")
    out.append(table(["If", "Distillate", "Gasoline", "Jet fuel"], rows))
    out.append("\nLower demand can raise the cost: a region then has barrels too many, and the model pays a cost of last resort to store or export them.")
    lead.append(["Network", f"Lowest cost of supplying distillate in {period:%B %Y}", "All transport costs together, at the low or the high end of their ranges", f"Cost changes by {gap('DISTILLATE', 'low')} to {gap('DISTILLATE', 'high')}"])

    trips: dict[tuple, list[str]] = {}
    for p, m in months.items():
        for a in m.arcs:
            x = next(x for x in a.lines if x.id == "transport")
            trips.setdefault((a.kind != "domestic", D.arc_name(a.kind, a.origin, a.destination, a.mode), x.fixed.low, x.fixed.mid, x.fixed.high, x.basis, book.place_name(a.route.origin), book.place_name(a.route.destination)), []).append(PRODUCT_WORDS[p])
    rows = [[name, f"{start} to {end}", listing(p), figure(low), figure(mid), figure(high), L.BASIS[basis]] for (_, name, low, mid, high, basis, start, end), p in sorted(trips.items(), key=lambda x: x[0][:2])]
    guessed = sum(r[-1] == L.BASIS["assumption"] for r in rows)
    out.append(f"\n**Freight and tariffs.** {guessed} of the {len(rows)} transport costs in the model are assumptions, among them every ship and barge. [The list](#transport-costs-in-the-network) stands at the end of this document.")
    return out, lead, [f"The cost of the trip alone, in $/bbl, before fees. Costs are those of {pd.Timestamp(book.as_of):%B %Y}, for every month that you look at.\n", table(["Movement", "Typical trip", "Products", "Low", "Middle", "High", "Basis"], rows)]


def marginal_part(repo: Repo) -> tuple[list[str], list[list]]:
    from barrel.analytics import pricing
    from barrel.scenario import logistics as L, marginal as G

    book = L.book()
    rows = [[G.MODE_NAMES[k], " / ".join(figure(x) for x in (s.low, s.mid, s.high)), L.BASIS[basis], why] for k, (s, basis, why) in G.LEAD.items()]
    out = [table(["Way", "Days until loading: low / middle / high", "Basis", "Why"], rows), f"\n{G.UNLOAD_NOTE}\n",
           table(["Setting", "Starts with", "Note"], [["Volume", f"{figure(G.VOLUME_KB)} thousand barrels", "One medium-range tanker"], ["Days over which it is lifted", figure(G.WINDOW_DAYS), "This turns the volume into a rate that the history of a route can be compared with"],
                                                      ["Price at the origin", "The last published spot price of that market", "Where there is none, a hypothetical price stands beside the option, and BARREL does not rank it until you accept that price or type your own"]])]
    last = max(s.index[-1] for i in pricing.PRICES if len(s := pricing.price(repo, i)))
    day = max(pd.Timestamp(book.as_of), last).date()
    x = G.run(repo, G.Need(order_date=day))
    out.append(f"\n**What matters most.** Example: {figure(G.VOLUME_KB)} thousand barrels of ULSD for New York Harbor, ordered on {plain(day)}. BARREL changes one thing at a time and looks which option is the cheapest then:\n")
    out.append(table(["If", "What happens"], [[r["label"], r["text"]] for r in x["sensitivity"]]))
    changed = {r["id"] for r in x["sensitivity"] if r["changes_winner"]}
    what = [text for ids, text in (({"ships_down", "ships_up"}, "freight on the water"), ({"example", "credits_down", "credits_up"}, "the price at foreign origins"), ({"slow"}, "travel time")) if ids & changed]
    return out, [["Supply options", "Cheapest source of ULSD for New York Harbor", upper(listing(what)) if what else "None. The same source wins every test", f"Another source wins in {len(changed)} of {len(x['sensitivity'])} tests"]]


def listing(parts: list[str]) -> str:
    parts = list(dict.fromkeys(parts))
    return parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"


WHERE = [
    ["Scenarios", "\"Scenarios\", view \"Scenario\", tab \"Assumptions\"", "Any row: low, central and high value. The 80% band and the ranking follow"],
    ["Reverse stress test", "\"Scenarios\", view \"Reverse stress test\", tab \"Assumptions\"", "The same. Question, target, start, length and the largest change you allow stand beside the answer"],
    ["Process model", "\"Refineries\", tab \"Process model\"", "Crude run, crude, gasoline against diesel, extra gain or loss, each unit on or off, and every setting behind the button \"Assumptions\""],
    ["Refinery margin", "\"Refineries\", tab \"Economics\"", "Every cost, every price, and the way of the crude to the plant"],
    ["Network", "\"Marginal barrel\", tab \"Network\"", "Cost, limit and minimum of each movement, demand, the price at each origin, fuel credits, the share fixed by contract, and the costs of last resort"],
    ["Supply options", "\"Marginal barrel\", tab \"Supply options\"", "The price at each origin, every cost line, travel time, the wait to load, and the volume you can get"],
]


def assumptions(repo: Repo, version: str, latest: dict[str, str]) -> str:
    """Every assumption behind a "what if" answer, read from the reference files and from the records of the code."""
    from barrel.scenario.baseline import MAX_DAYS
    from barrel.scenario.shocks import MAX_SHOCKS, Scenario

    scenario, lead1 = scenario_part(repo)
    draws = Scenario.model_fields["draws"]
    reverse, lead2 = reverse_part(repo)
    refining, lead3, settings = refining_part(repo)
    margin, lead6 = margin_part(repo)
    network, lead4, trips = network_part(repo)
    marginal, lead5 = marginal_part(repo)
    out = [
        "# Scenario assumptions: what BARREL assumes, and what changes an answer\n",
        "Six tools in BARREL answer \"what if\" questions: scenarios, reverse stress tests, the refinery process model, the refinery margin, the network of the five regions, and the supply options for the next barrel. "
        "Each answer rests on assumptions. This document lists them, with value, range, source and effect.\n",
        "* **Nothing here is a forecast.** A result says what follows from its assumptions. It does not say that something will happen.\n"
        "* **You can change the assumptions on the screen.** [Where to change them](#where-to-change-an-assumption) names the place for each tool. Your changes stay with you: on your computer, or in your browser if you use the website.\n"
        "* **A few assumptions decide most answers.** The next section shows which.\n"
        "* **Some have no public source.** BARREL then chose a value and says why. [The weakest ones](#the-weakest-assumptions) are listed together.\n",
        f"`tools/build_docs.py` writes this file from dataset `{version}` and the files in `data/reference`. Do not edit it by hand. The latest week of data ends on {latest['W']}, and the latest month is {latest['M']}. Values taken from the data move with each refresh, so the screens can show newer ones.\n",
        "[METHODOLOGY.md](METHODOLOGY.md) explains the calculations, and [LIMITATIONS.md](LIMITATIONS.md) what they cannot say.\n",
        "## What decides the answer\n\nOne example for each tool. BARREL moved the assumptions to both ends of their ranges. This is what moved the answer most:\n",
        table(["Tool", "Example", "Assumption that matters most", "Answer at its low and high end"], [*lead1, *lead2, *lead3, *lead6, *lead4, *lead5]),
        "\n## How to read the tables\n\n"
        "* **Low, central (or usual, or middle) and high.** The central value gives the answer. The other two show how far it can move. A range that comes from data holds past values. A range that BARREL chose is a judgement.\n"
        "* **Class** is the label of the screen: REPORTED (published), DERIVED (arithmetic on published figures), ESTIMATED (a model or a stand-in) and SCENARIO (chosen, by BARREL or by you).\n"
        "* **Units.** kb/d is thousand barrels a day, MMbbl million barrels, and $/bbl US dollars for a barrel of 42 gallons.\n",
        "\n## 1. Scenarios\n\nA scenario starts from a *baseline*, the path that stocks would take without a shock. It adds shocks and responses of the market, day by day.\n\n"
        f"**How ranges become a band.** BARREL runs the scenario {draws.default} times (you can choose {ends(draws.json_schema_extra['low'], draws.json_schema_extra['high'])}). Each run draws the uncertain assumptions at random between their low and high values, most often near the central one (a triangular distribution). "
        "It also takes one past error of the baseline from the same time of year. Eight in ten runs lie inside the band on the chart. The random numbers are fixed, so the same scenario always gives the same band.\n",
        *scenario,
        "\n## 2. Reverse stress tests\n\nA reverse test starts from an outcome, such as a level of stocks, and works out the change that leads to it.\n",
        *reverse,
        "\n## 3. Refinery process model\n\nThe model follows a barrel of crude through the units of a refinery. Most of its numbers are published averages of EIA for each kind of unit. **No public source says which crude one refinery runs, how full its units are or what it buys.** For a single plant, BARREL uses averages of its region and a rule for the crude.\n",
        *refining,
        "\n## 4. Refinery margin\n\nThe margin is the worth of the products less crude, transport, credits and running cost. The example is the Gulf Coast.\n",
        *margin,
        "\n## 5. Network\n\nThe network model looks for the cheapest pattern of movements that gives each of the five regions what it received in a month.\n",
        *network,
        "\n## 6. Supply options for the next barrel\n\nThe marginal barrel uses the transport costs and charges of section 5. It adds the time until a barrel lands:\n",
        *marginal,
        "\n## Where to change an assumption\n\n" + table(["Tool", "Screen", "What you can change"], WHERE),
        f"\nSome limits are fixed in the code: the length of the horizon ({MAX_DAYS} days at most), the number of shocks ({MAX_SHOCKS}), and the rule that stocks never fall below the lowest level on record without unmet demand. You can change that lowest level itself.\n",
        "## The weakest assumptions\n\nNo public source supports these. Test them first if an answer matters to you:\n\n"
        "1. **How fast the market responds.** All delays and build-up times in section 1 are judgement.\n"
        "2. **How far a plant cuts crude when one unit stops.** Few public reports say it, and it decides the loss of diesel and jet fuel.\n"
        "3. **Freight on the water.** BARREL works it out from ship earnings, distances and fuel. Nobody publishes today's rate for a route.\n"
        "4. **What a foreign barrel costs at its origin,** and what fuel credits cost. Both are round examples.\n"
        "5. **The crude, the unit loads and the purchases of a single refinery.** They are averages or rules.\n"
        "6. **The costs of last resort in the network.** Only their order means something.\n",
        "## Long tables\n\n### Transport costs in the network\n",
        *trips,
        "\n### Every setting of the process model\n\nValues for the average US plant. A plant of a region starts from the averages of that region for its unit loads, its crude, its purchases and its share of jet fuel. The screen shows those values.",
        *settings,
    ]
    return "\n".join(out).rstrip() + "\n"


def main() -> None:
    store = CuratedStore()
    version = store.current_version()
    repo, report = Repo(store, version), store.report()
    registry = json.loads((ROOT / "data" / "reference" / "dataset_registry.json").read_text(encoding="utf-8"))
    latest = {"W": f"{pd.Timestamp(repo.latest_period('W')):%d %B %Y}".lstrip("0"), "M": f"{pd.Timestamp(repo.latest_period('M')):%B %Y}"}
    documents = {"coverage": ("DATA_COVERAGE.md", lambda: coverage(repo, report, registry, version, latest)), "dictionary": ("DATA_DICTIONARY.md", lambda: dictionary(repo, report, version, latest)),
                 "assumptions": ("SCENARIO_ASSUMPTIONS.md", lambda: assumptions(repo, version, latest))}
    wanted = sys.argv[1:] or list(documents)
    if unknown := [x for x in wanted if x not in documents]:
        raise SystemExit(f"Unknown document: {unknown[0]}. Choose from {', '.join(documents)}.")
    for name, make in (documents[x] for x in wanted):
        text = make()
        (ROOT / name).write_text(text, encoding="utf-8", newline="\n")
        print(f"{name}: {len(text.splitlines()):,} lines, {len(text) / 1000:.0f} kB")


if __name__ == "__main__":
    main()
