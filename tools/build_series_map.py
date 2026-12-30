"""Generate data/reference/eia_series_map.csv from EIA's own series names.

The map is the contract between EIA's 181,000 series and BARREL's vocabulary. It is
generated once, reviewed, and committed as plain CSV so every link is auditable.
The refresh pipeline reads the CSV; it does not guess names at run time.

    .venv/Scripts/python tools/build_series_map.py
"""

from __future__ import annotations

import csv
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
sys.stdout.reconfigure(encoding="utf-8")

from barrel.config import get_settings  # noqa: E402
from barrel.connectors import eia_bulk  # noqa: E402
from barrel.connectors.refineries import STATES  # noqa: E402

REGION_PATTERNS = [
    ("P1A", r"New England \(PADD 1A ?\)"), ("P1B", r"Central Atlantic \(PADD 1B ?\)"),
    ("P1C", r"Lower Atlantic \(PADD 1C ?\)"),
    ("P1", r"East Coast \(PADD (?:1|I)\)"), ("P2", r"Midwest \(PADD ?(?:2|II)\)"),
    ("P3", r"Gulf Coast \(PADD ?(?:3|III)\)"), ("P4", r"(?:Rocky )?Mountains? \(PADD ?(?:4|IV)\)"),
    ("P5", r"West Coast \(PADD ?(?:5|V)\)"), ("CUSHING", r"Cushing, (?:OK|Oklahoma)"),
    ("US", r"U\. ?S\."),
]
#: EIA writes a few names with other capitals ("EAST Coast (PADD 1) Imports from Kuwait …").
REGION_RE = re.compile("^(?:" + "|".join(f"(?P<{k}>{v})" for k, v in REGION_PATTERNS) + r")\s*", re.I)
ANY_PADD = r"(?:" + "|".join(v for k, v in REGION_PATTERNS if k not in {"US", "CUSHING"}) + ")"

PRODUCTS = {
    "crude oil": "CRUDE",
    "distillate fuel oil": "DISTILLATE", "total distillate": "DISTILLATE",
    "distillate fuel oil, 0 to 15 ppm sulfur": "ULSD",
    "distillate fuel oil, greater than 15 to 500 ppm sulfur": "DIST_LS",
    "distillate fuel oil, greater than 500 ppm sulfur": "DIST_HS",
    "distillate fuel oil greater than 500 ppm sulfur": "DIST_HS",
    "total gasoline": "GASOLINE", "total motor gasoline": "GASOLINE",
    "finished motor gasoline": "GASOLINE_FIN",
    # EIA's biofuels-plant table words the same products differently.
    "finished gasoline": "GASOLINE_FIN", "gasoline conventional": "GASOLINE_CONV", "gasoline reformulated": "GASOLINE_RFG",
    "gasoline blending components": "GASOLINE_BC", "motor gasoline blending components": "GASOLINE_BC",
    "motor gasoline blending components, rbob": "RBOB", "reformulated rbob gasoline blending components": "RBOB",
    "reformulated gasoline blending components, rbob": "RBOB", "motor gasoline blending components reformulated rbob": "RBOB",
    "conventional cbob gasoline blending components": "CBOB",
    "reformulated motor gasoline": "GASOLINE_RFG", "conventional motor gasoline": "GASOLINE_CONV",
    "kerosene-type jet fuel": "JET", "residual fuel oil": "RESID", "fuel ethanol": "ETHANOL",
    "renewable diesel fuel": "RENEWABLE_DIESEL", "other renewable diesel fuel": "RENEWABLE_DIESEL",
    "biodiesel": "BIODIESEL", "other biofuels": "OTHER_BIOFUELS",
    "crude oil and petroleum products": "TOTAL", "processing gain": "PROCESSING_GAIN",
}
#: Weekly "petroleum products" supplied is the same concept as monthly total product supplied.
PRODUCT_BY_COMPONENT = {("product_supplied", "petroleum products"): "TOTAL"}
MODE = r"(?P<mode>Pipeline, Tanker, Barge and Rail|Pipeline, Tanker, and Barge|Pipeline Tanker and Barge|Pipeline|Tanker and Barge|Rail)"
#: EIA writes "All PADD's" and "All Countries" for RBOB where it writes "Other PADDs" and plain "Imports of" for the rest.
OTHERS = r"(?:Other PADDs|All PADD's) of\s*"
GASOLINE = r"(?P<p>(?:Finished|Reformulated|Conventional) Motor Gasoline)"
#: By month EIA also has this longer series of ethanol output. It must not enter a balance: until December 2008 EIA counted that output
#: in the supply adjustment, so the balance would count it twice. "Net Production" starts in January 2009, when EIA gave it a line of its own.
WEEKLY_ONLY = "Oxygenate Plant Production"
COMPONENTS = [
    ("field_production", r"^Field Production of (?P<p>.+)$"),
    ("refinery_production", r"^(?:Refinery|Refiner) and Blender Net Production of\s+(?P<p>.+)$"),
    ("refinery_only_production", rf"^(?:Refinery|Refiner) Net Production of {GASOLINE}$"),
    ("blender_production", rf"^Blender Net Production of {GASOLINE}$"),
    ("biofuel_production", r"^(?:Biofuels Plant|Renewable Fuels? (?:Plant )?(?:and|&) Oxygenate Plant) Net Production of (?P<p>.+)$"),
    ("biofuel_production", rf"^{WEEKLY_ONLY} of (?P<p>.+)$"),
    ("commercial_imports", r"^Commercial (?P<p>Crude Oil) Imports Excluding SPR$"),
    ("imports", r"^Imports of (?P<p>.+)$"),
    ("imports", r"^Imports from\s+All Countries of (?P<p>.+)$"),
    ("exports", r"^Exports of (?P<p>.+)$"),
    ("net_receipts", rf"^Net Receipts by {MODE} from\s+{OTHERS}(?P<p>.+)$"),
    ("receipts", rf"^Receipts by {MODE} from\s+{OTHERS}(?P<p>.+)$"),
    ("shipments", rf"^Shipments by {MODE} to {OTHERS}(?P<p>.+)$"),
    ("adjustments", r"^Supply Adjustment of (?P<p>.+)$"),
    ("transfers", r"^(?P<p>.+) Transfers to Crude Oil Supply$|^Transfers to Crude Oil Supply of (?P<p2>.+)$"),
    ("refinery_inputs", r"^(?:Refinery|Refiner) and Blender Net Input of (?P<p>.+)$"),
    ("refinery_inputs", r"^Refiner Net Input of (?P<p>Crude Oil)$"),
    ("product_supplied", r"^Product Supplied of (?P<p>.+)$"),
    ("stock_change", r"^(?P<p>.+) Stock Change$"),
    ("stocks_commercial", r"^Ending Stocks excluding SPR of (?P<p>Crude Oil)$"),
    ("stocks_spr", r"^Ending Stocks of (?P<p>Crude Oil) in SPR$"),
    ("stocks_end", r"^Ending Stocks of (?P<p>.+)$"),
    ("days_supply", r"^Days of Supply of (?P<p>.+)$"),
    ("yield_pct", r"^Refinery Yield of (?P<p>.+)$"),
    ("yield_pct", r"^Refinery (?P<p>Processing Gain)$"),
    ("refinery_production", r"^Refinery and Blender (?P<p>Processing Gain)$"),
]
COMPONENTS = [(c, re.compile(p, re.I)) for c, p in COMPONENTS]
NO_PRODUCT = [
    ("gross_inputs", re.compile(r"^Gross Inputs (?:to|into) (?:Refineries|Atmospheric Crude Oil Distillation Units)$", re.I)),
    ("capacity_operable", re.compile(r"^Operable Crude Oil Distillation Capacity$", re.I)),
    ("capacity_operating", re.compile(r"^Operating Crude Oil Distillation Capacity$", re.I)),
    ("capacity_idle", re.compile(r"^Idle Crude Oil Distillation Capacity$", re.I)),
    ("utilization", re.compile(r"^Percent Utilization of Refinery Operable Capacity$", re.I)),
]
MOVE = re.compile(rf"^(?:Receipts|Movements) by {MODE} from\s+(?P<origin>{ANY_PADD}) of (?P<p>.+)$", re.I)
#: The name of this country holds the word "of", which otherwise ends the name.
COUNTRY = r"(?P<c>Federated States of Micronesia|.+?)"
#: EIA uses two word orders: "Exports to Canada of Jet Fuel" and "Renewable Diesel Fuel Exports To Canada".
TRADE = [
    ("imports_from", re.compile(rf"^Imports from\s+(?!\s*All Countries){COUNTRY}\s+of\s+(?P<p>.+)$", re.I)),
    ("exports_to", re.compile(rf"^Exports to\s+{COUNTRY}\s+of\s+(?P<p>.+)$", re.I)),
    ("imports_from", re.compile(r"^(?P<p>.+?)\s+Imports from\s+(?P<c>.+)$", re.I)),
    ("exports_to", re.compile(r"^(?P<p>.+?)\s+Exports to\s+(?P<c>.+)$", re.I)),
]
AGGREGATE_PARTNERS = re.compile(r"\b(OPEC|All Countries|Persian Gulf|Other|Total)\b", re.I)
SPOT = {
    "PET.RWTC": ("price_spot", "WTI", "Cushing, OK"), "PET.RBRTE": ("price_spot", "BRENT", "Europe"),
    "PET.EER_EPMRU_PF4_RGC_DPG": ("price_spot", "GASOLINE_CONV", "USGC"),
    "PET.EER_EPMRU_PF4_Y35NY_DPG": ("price_spot", "GASOLINE_CONV", "NYH"),
    "PET.EER_EPMRR_PF4_Y05LA_DPG": ("price_spot", "RBOB", "LA"),
    "PET.EER_EPD2DXL0_PF4_RGC_DPG": ("price_spot", "ULSD", "USGC"),
    "PET.EER_EPD2DXL0_PF4_Y35NY_DPG": ("price_spot", "ULSD", "NYH"),
    "PET.EER_EPD2DC_PF4_Y05LA_DPG": ("price_spot", "ULSD_CARB", "LA"),
    "PET.EER_EPD2F_PF4_Y35NY_DPG": ("price_spot", "HEATING_OIL", "NYH"),
    "PET.EER_EPJK_PF4_RGC_DPG": ("price_spot", "JET", "USGC"),
    "PET.EER_EPLLPA_PF4_Y44MB_DPG": ("price_spot", "PROPANE", "Mont Belvieu"),
}
# Refining districts and retail prices are identified by EIA's area codes, not by name.
DISTRICT = {"EC": "RD_EC", "EE": "RD_EC", "AP": "RD_AP", **{c: f"RD_{c}" for c in ("2A", "2B", "2C", "3A", "3B", "3C", "3D", "3E")}}
D_ALT = "EC|EE|AP|2A|2B|2C|3A|3B|3C|3D|3E"
DISTRICT_IDS = [
    ("gross_inputs", re.compile(rf"^PET\.MGIRI({D_ALT})2\.M$")), ("capacity_operable", re.compile(rf"^PET\.MOCLE({D_ALT})2\.M$")),
    ("utilization", re.compile(rf"^PET\.MOPUE({D_ALT})2\.M$")), ("yield_pct", re.compile(rf"^PET\.M[A-Z]{{2}}RY({D_ALT})3\.M$")),
    ("yield_pct", re.compile(rf"^PET\.M_EPL0_YRY_R({D_ALT})_PER\.M$")),
    ("refinery_production", re.compile(rf"^PET\.M[A-Z]{{2}}RP({D_ALT})1\.M$")),
]
DISTRICT_PRODUCT = re.compile(r"(?:Refinery Yield|Refinery and Blender Net Production) of (?P<p>.+?), Monthly$", re.I)
#: Average gravity (AP) and sulfur (S1) of the crude that refineries ran, for the country, the PADDs and the refining districts.
QUALITY = re.compile(rf"^PET\.MCR(AP|S1)(US|P[1-5]|{D_ALT})2\.M$")
QUALITY_COMPONENT = {"AP": "crude_gravity", "S1": "crude_sulfur"}
RETAIL_PRODUCT = {"EMM_EPMR": "RETAIL_REGULAR", "EMM_EPMRR": "RETAIL_REGULAR_RFG", "EMM_EPMRU": "RETAIL_REGULAR_CONV",
                  "EMM_EPMP": "RETAIL_PREMIUM", "EMM_EPMPR": "RETAIL_PREMIUM_RFG", "EMM_EPMPU": "RETAIL_PREMIUM_CONV",
                  "EMD_EPD2DXL0": "RETAIL_DIESEL_ULSD", "EMD_EPD2D": "RETAIL_DIESEL"}
RETAIL = re.compile(rf"^PET\.({'|'.join(RETAIL_PRODUCT)})_PTE_(\w+)_DPG$")
AREA = {"NUS": "US", "R10": "P1", "R1X": "P1A", "R1Y": "P1B", "R1Z": "P1C", "R20": "P2", "R30": "P3", "R40": "P4", "R50": "P5"}
FUTURES = re.compile(r"Future Contract (?P<n>[1-4])", re.I)
#: What the first buyer pays for a crude stream at the lease, averaged over the month, with the PADD it comes from.
FIRST_PURCHASE = {
    "PET.F003075773": ("LLS", "P3"), "PET.F003075783": ("HLS", "P3"), "PET.F003075793": ("MARS", "P3"), "PET.F003048623": ("WTI", "P3"), "PET.F003048633": ("WTS", "P3"),
    "PET.F004056693": ("WYOMING_SWEET", "P4"), "PET.F005071__3": ("ANS", "P5"), "PET.F005006133": ("KERN_RIVER", "P5"), "PET.F005006143": ("MIDWAY_SUNSET", "P5"),
    "PET.F000000__3": ("CRUDE", "US"),
}
#: The only stocks that EIA also publishes by state. They leave out pipelines. A state keeps EIA's code, as for retail prices: SNJ.
TERMINAL_STOCKS = re.compile(r"^(?P<p>.+) Stocks at Refineries, Bulk Terminals, and Natural Gas Plants$", re.I)
STATE_RE = re.compile(rf"^(?P<state>{'|'.join(sorted(STATES, key=len, reverse=True))})\s+")


def split_region(name: str) -> tuple[str | None, str]:
    m = REGION_RE.match(name)
    if not m:
        return None, name
    return m.lastgroup, name[m.end():].strip()


def main() -> None:
    settings = get_settings()
    path = settings.raw_dir / "eia_bulk" / "PET.zip"
    candidates: dict[tuple, list] = defaultdict(list)
    unmatched: Counter = Counter()
    for s in eia_bulk.iter_meta(path):
        if s.freq not in {"M", "W", "D"} or not s.n:
            continue
        stem = s.series_id.rsplit(".", 1)[0]
        if stem in SPOT and s.freq in {"D", "W"}:
            comp, prod, loc = SPOT[stem]
            candidates[(s.freq, comp, prod, loc, "")].append((s, 0))
            continue
        if s.freq == "M" and stem in FIRST_PURCHASE:
            candidates[("M", "price_first_purchase", *FIRST_PURCHASE[stem], "")].append((s, 0))
            continue
        if q := QUALITY.match(s.series_id):
            candidates[("M", QUALITY_COMPONENT[q[1]], "CRUDE", DISTRICT.get(q[2], q[2]), "")].append((s, 0))
            continue
        if s.freq == "D":
            m = FUTURES.search(s.name)
            if m and ("Cushing" in s.name or "RBOB" in s.name or "Heating Oil" in s.name):
                prod = "WTI" if "Cushing" in s.name else "RBOB" if "RBOB" in s.name else "ULSD"
                candidates[(s.freq, f"price_future_{m['n']}", prod, "NYMEX", "")].append((s, 0))
            continue
        retail = RETAIL.match(stem)
        if retail and s.freq in {"W", "M"}:
            area = AREA.get(retail[2], retail[2])   # states keep their EIA code, e.g. SCA; cities e.g. YBOS
            candidates[(s.freq, "price_retail", RETAIL_PRODUCT[retail[1]], area, "")].append((s, 0))
            continue
        for comp, rx in DISTRICT_IDS:
            m = rx.match(s.series_id)
            if m:
                pm = DISTRICT_PRODUCT.search(s.name if s.name.endswith("Monthly") else s.name + ", Monthly")
                if "Processing Gain" in s.name:
                    prod = "PROCESSING_GAIN"
                elif comp in {"yield_pct", "refinery_production"}:
                    if pm is None:
                        print("skipped, product not recognised:", s.series_id, s.name)
                        break
                    prod = PRODUCTS.get(pm["p"].lower()) or re.sub(r"[^A-Z0-9]+", "_", pm["p"].upper()).strip("_")
                else:
                    prod = "CRUDE"
                candidates[("M", comp, prod, DISTRICT[m[1]], "")].append((s, 0))
                break
        else:
            m = None
        if m:
            continue
        name = re.sub(r",\s*(Monthly|Weekly)\s*$", "", s.name).strip()
        region, rest = split_region(name)
        if region is None and (st := STATE_RE.match(name)):
            region, rest = "S" + STATES[st["state"]][0], name[st.end():]
            if not TERMINAL_STOCKS.match(rest):
                continue
        if region is None or s.freq == "M" and rest.startswith(WEEKLY_ONLY):
            continue
        units = s.units.lower()
        if tanks := TERMINAL_STOCKS.match(rest):
            prod = PRODUCTS.get(tanks["p"].lower())
            if prod and s.freq == "M" and units == "mbbl":
                candidates[("M", "stocks_terminal", prod, region, "")].append((s, 0))
            continue
        mv = MOVE.match(rest)
        if mv and s.freq == "M" and units == "mbbl":
            prod = PRODUCTS.get(mv["p"].lower())
            origin = split_region(mv["origin"] + " ")[0]
            if prod and region != "US":
                mode = {"pipeline": "pipeline", "tanker and barge": "marine", "rail": "rail"}.get(mv["mode"].lower(), "all")
                candidates[("M", f"move_{mode}", prod, region, origin)].append((s, 0))
            continue
        for comp, rx in TRADE:
            t = rx.match(rest)
            if t:
                prod = PRODUCTS.get(t["p"].lower())
                if prod and s.freq == "M" and units == "mbbl" and not AGGREGATE_PARTNERS.search(t["c"]):
                    candidates[("M", comp, prod, region, t["c"].strip())].append((s, 0))
                break
        else:
            for comp, rx in NO_PRODUCT:
                if rx.match(rest):
                    candidates[(s.freq, comp, "CRUDE", region, "")].append((s, 0))
                    break
            else:
                for rank, (comp, rx) in enumerate(COMPONENTS):
                    m = rx.match(rest)
                    if not m:
                        continue
                    phrase = (m.groupdict().get("p") or m.groupdict().get("p2") or "").strip().lower()
                    prod = PRODUCTS.get(phrase) or PRODUCT_BY_COMPONENT.get((comp, phrase))
                    if prod is None and comp == "yield_pct":
                        prod = re.sub(r"[^A-Z0-9]+", "_", phrase.upper()).strip("_")
                    if prod is None:
                        unmatched[(comp, phrase)] += 1
                        break
                    want = {"M": {"mbbl"}, "W": {"mbbl", "mbbl/d"}}[s.freq]
                    if comp == "yield_pct" and units != "%":
                        break
                    if comp in {"yield_pct", "days_supply"} or units in want:
                        candidates[(s.freq, comp, prod, region, "")].append((s, rank))
                    break

    rows = []
    for (freq, comp, prod, region, partner), options in candidates.items():
        # Prefer the series that is most current, then the longest history, then the first pattern.
        best, _ = max(options, key=lambda o: (o[0].end, o[0].n, -o[1]))
        rows.append({
            "freq": freq, "component": comp, "product": prod, "region": region, "partner": partner,
            "series_id": best.series_id, "units": best.units, "start": best.start, "end": best.end, "n": best.n,
            "name": best.name, "alternatives": " ".join(o[0].series_id for o in options if o[0] is not best),
        })
    rows.sort(key=lambda r: (r["freq"], r["component"], r["product"], r["region"], r["partner"]))
    out = settings.reference_dir / "eia_series_map.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    print(f"{len(rows)} mapped series -> {out}")
    for freq in ("W", "M", "D"):
        print(freq, dict(Counter(r["component"] for r in rows if r["freq"] == freq)))
    comps = ["field_production", "refinery_production", "biofuel_production", "imports", "net_receipts", "receipts",
             "shipments", "adjustments", "transfers", "refinery_inputs", "exports", "product_supplied", "stock_change", "stocks_end"]
    have = {(r["component"], r["product"], r["region"]): r for r in rows if r["freq"] == "M"}
    order = ["US", "P1", "P1A", "P1B", "P1C", "P2", "P3", "P4", "P5"]
    print("\nMonthly coverage (region codes present; * means the series has ended)")
    for prod in ["CRUDE", "GASOLINE", "GASOLINE_FIN", "GASOLINE_BC", "GASOLINE_RFG", "GASOLINE_CONV", "RBOB", "CBOB", "DISTILLATE", "ULSD",
                 "DIST_LS", "DIST_HS", "JET", "RESID", "ETHANOL", "RENEWABLE_DIESEL", "BIODIESEL", "OTHER_BIOFUELS", "TOTAL"]:
        print(prod)
        for c in comps:
            got = [(r, have[(c, prod, r)]["end"]) for r in order if (c, prod, r) in have]
            if got:
                print(f"   {c:20s}", " ".join(r + ("" if e >= "202609" else f"*{e}") for r, e in got))
    print("\nMost common unmatched phrases:", unmatched.most_common(12))


if __name__ == "__main__":
    main()
