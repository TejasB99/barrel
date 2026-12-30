"""Pipelines, terminals, reserve sites and biofuel plants.

EIA's map services now ask for a token, so nothing here uses them. EIA still offers older
copies of the same layers as open downloads on its website. This module reads those files
and fills gaps from open federal sources. Every date is in the manifest.
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from typing import Iterable

import numpy as np
import shapely
from geo_cities import NAMES_URL, names_credit, town_centres, _match_key
from geo_common import (GEO_DIR, PUBLIC_DOMAIN_US, Context, Credit, Layer, RawFile, arcgis_features, check_json, check_zip, distance_km, feature,
                        line_miles, rounded, slug)
from geo_editions import in_words, of_shape_file
from geo_names import tidy
from geo_shapefile import read_zip

from barrel.core.taxonomy import STATE_TO_PADD

EIA_FILE = "https://www.eia.gov/maps/map_data/{}_US_EIA.zip"
EIA_LICENCE = f"{PUBLIC_DOMAIN_US} EIA's file states: 'None (public use)'."
BTS = "https://services.arcgis.com/xOi1kZaI0eWDREZv/arcgis/rest/services"
TERMINALS_URL = f"{BTS}/NTAD_Intermodal_Freight_Facilities_Pipeline_Terminals/FeatureServer/0"
BIOFUEL_URL = "https://www.eia.gov/biofuels/capacity/biofuelscapacity.xlsx"
EPA_YEAR = 2023                    # a request has to name the year
EPA_URL = f"https://data.epa.gov/efservice/PUB_DIM_FACILITY/YEAR/{EPA_YEAR}/NAICS_CODE/{{}}/JSON"
EPA_INDUSTRIES = ("325193", "311221", "324110", "325199", "311224", "312140", "325998", "325120")      # ethanol, corn wet milling, refining and so on
REFERENCE = GEO_DIR / "reference"

EIA_PIPELINE_NOTE = (
    "These are EIA's generalised routes, drawn from public sources of mixed accuracy. EIA does not intend them for use beyond a scale of 1:1,000,000. Do not "
    "read them as surveyed positions. Routes are as EIA published them: none has been added, joined or simplified. Coordinates are rounded to 11 m. The file "
    "is EIA's edition of {edition}, so lines built since are missing and some operators have since changed hands. EIA publishes no pipeline capacity.")
PIPELINE_FIELDS = {
    "system": "Pipeline system. Use it as promoteId, so that hovering over one segment lights up the whole system", "name": "Pipeline name",
    "operator": "Operator at the time of EIA's edition", "product": "crude, products or hgl", "miles": "Length of this segment, measured along the drawn route",
    "system_miles": "Length of all segments of the system", "source_name": "EIA's spelling, when a misspelling was corrected",
    "source_operator": "EIA's operator name, when it was corrected or merged with another spelling"}
# The same company under two names in one file.
SAME_OPERATOR = {
    "BP Pipeline (North America)": "BP Pipelines (North America)", "Enterprise": "Enterprise Products", "Enterprise Products Partners": "Enterprise Products",
    "Holly Energy": "Holly Energy Partners",
}

PRODUCT_FLAGS = {"CRUDE_OIL": "crude oil", "GASOLINE": "gasoline", "DISTILLATE": "distillate", "JETFUEL": "jet fuel", "ETHANOL": "ethanol",
                 "BIODIESEL": "biodiesel", "NGL": "NGLs"}
MODE_FLAGS = {"TRUCK": "truck", "RAIL": "rail", "WATER": "water"}
# Words that many terminal companies share. Two records match only when they share a word that is not in this list.
SHARED_WORDS = set("""
    AMERICA AMERICAN AMERICAS AND ASPHALT BULK CENTRAL CITY CO COAST COMPANIES COMPANY CORP CORPORATION DE DISTRIBUTING ENERGY ENGLAND FUEL FUELS GAS GROUP
    GULF HOLDING HOLDINGS INC INTERNATIONAL INTL LIMITED LINE LLC LOGISTICS LP LTD MANAGEMENT MARINE MARKETING MIDSTREAM NA NEW NORTH OF OIL OPER OPERATING
    OPERATIONS PACIFIC PARTNERS PARTNERSHIP PETROLEUM PIPE PIPELINE PL PRODUCTS REFINING SE SERVICE SERVICES SOUTHEAST STATES STORAGE SUPPLY TANK TANKS
    TERMINAL TERMINALING TERMINALS THE TRANSPORT TRANSPORTATION TRMNLS UNITED US USA
""".split())
SAME_SITE_KM = 1.0

STATE_NAME = dict(zip(
    """AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA
       WA WV WI WY PR GU VI""".split(),
    [name.replace("_", " ") for name in """
        Alabama Alaska Arizona Arkansas California Colorado Connecticut Delaware District_of_Columbia Florida Georgia Hawaii Idaho Illinois Indiana Iowa
        Kansas Kentucky Louisiana Maine Maryland Massachusetts Michigan Minnesota Mississippi Missouri Montana Nebraska Nevada New_Hampshire New_Jersey
        New_Mexico New_York North_Carolina North_Dakota Ohio Oklahoma Oregon Pennsylvania Rhode_Island South_Carolina South_Dakota Tennessee Texas Utah
        Vermont Virginia Washington West_Virginia Wisconsin Wyoming Puerto_Rico Guam Virgin_Islands""".split()]))
STATE_CODE = {name: code for code, name in STATE_NAME.items()}


# ---------------------------------------------------------------------------
# Sources
# ---------------------------------------------------------------------------
def eia_file(ctx: Context, name: str) -> RawFile:
    return ctx.fetch("geo_eia", f"{name}_US_EIA.zip", EIA_FILE.format(name), check_zip)


def eia_credit(title: str, file: RawFile) -> Credit:
    return Credit(f"US Energy Information Administration, {title}", file.url, EIA_LICENCE, of_shape_file(file), "US Energy Information Administration")


def bts_validated(records: list[dict]) -> str:
    """The day of the latest check, which the Bureau of Transportation Statistics writes in every record."""
    return in_words(max(datetime.strptime(r["properties"]["VAL_DATE"], "%m/%d/%Y") for r in records).date().isoformat())


def bts_credit(records: list[dict]) -> Credit:
    return Credit("US Department of Transportation, Bureau of Transportation Statistics, National Transportation Atlas Database, pipeline terminals", TERMINALS_URL,
                  f"{PUBLIC_DOMAIN_US} The atlas states: 'available for unrestricted public use'.", f"Records validated {bts_validated(records)}", "US Bureau of Transportation Statistics")


def epa_credit(records: Iterable[dict]) -> Credit:
    return Credit("US Environmental Protection Agency, Greenhouse Gas Reporting Program, facility table", EPA_URL.format("325193"), PUBLIC_DOMAIN_US,
                  f"Reporting year {max(r['year'] for r in records)}", "US Environmental Protection Agency")


def point(lon: float, lat: float) -> shapely.Point:
    return shapely.Point(round(float(lon), 4), round(float(lat), 4))


def region(state: str | None) -> str | None:
    """The PADD code used across the application, such as P3. None outside the fifty states."""
    return STATE_TO_PADD.get(state or "")


def position_fixes(layer_id: str) -> list[dict]:
    fixes = json.loads((REFERENCE / "position_fixes.json").read_text(encoding="utf-8"))["fixes"]
    return [f for f in fixes if f["layer"] == layer_id]


def yes(record: dict, flag: str) -> bool:
    return str(record.get(flag) or "").strip().upper() == "Y"


# ---------------------------------------------------------------------------
# Pipelines
# ---------------------------------------------------------------------------
def pipelines(ctx: Context, name: str, product: str, layer_id: str, title: str, coverage: str, expected: int) -> Layer:
    file = eia_file(ctx, name)
    rows = []
    for record, line in read_zip(file.path):
        published, operator = " ".join((record["Opername"] or "").split()), tidy(record["Opername"])
        if operator == "Midstream Partners" and "Magellan" in (record["Pipename"] or ""):
            operator = "Magellan Midstream Partners"                  # the first word is missing in EIA's file
        operator = SAME_OPERATOR.get(operator, operator)
        original, label = " ".join((record["Pipename"] or "").split()), tidy(record["Pipename"])
        rows.append({
            "system": slug(product, operator, label), "name": label or operator, "operator": operator, "product": product, "miles": round(line_miles(line), 1),
            "source_name": original if original.lower() != label.lower() else None,
            "source_operator": published if published.lower() != operator.lower() else None, "line": rounded(line)})
    if len(rows) != expected:
        raise ValueError(f"{layer_id}: EIA's file holds {len(rows)} segments, not {expected}. Check the new edition before using it.")
    miles = Counter()
    for r in rows:
        miles[r["system"]] += r["miles"]
    rows.sort(key=lambda r: (-miles[r["system"]], r["system"], -r["miles"]))
    features = [feature(r.pop("line"), {**r, "system_miles": round(miles[r["system"]])}, i + 1) for i, r in enumerate(rows)]
    return Layer(layer_id, title, f"infra/{layer_id}.geojson", features, [eia_credit(title, file)], f"{coverage} {EIA_PIPELINE_NOTE.format(edition=of_shape_file(file))}",
                 PIPELINE_FIELDS, [file], {"segments": len(rows), "systems": len(miles), "miles": round(sum(miles.values()))}, 1_500_000)


# ---------------------------------------------------------------------------
# Terminals
# ---------------------------------------------------------------------------
def bts_details(record: dict) -> dict:
    """Capacity, products and transport links from one Bureau of Transportation Statistics record."""
    products = [word for flag, word in PRODUCT_FLAGS.items() if yes(record, flag)]
    if yes(record, "REFINED") and not set(products) & {"gasoline", "distillate", "jet fuel"}:
        products.insert(1 if products[:1] == ["crude oil"] else 0, "refined products")
    capacity = str(record["CAPACITY"] or "").strip()
    return {"capacity_bbl": int(float(capacity)) if re.fullmatch(r"\d+(\.\d+)?", capacity) and float(capacity) > 0 else None,
            "products": ", ".join(products), "modes": ", ".join(word for flag, word in MODE_FLAGS.items() if yes(record, flag))}


def _words(text: str) -> set[str]:
    return {w for w in re.sub(r"[^A-Z0-9 ]", " ", text.upper().replace("&", " ")).split() if len(w) > 1 and w not in SHARED_WORDS}


def same_terminals(eia: list[tuple[dict, shapely.Point]], bts: list[tuple[dict, tuple[float, float]]]) -> dict[int, int]:
    """Pairs of records that are the same terminal: they share a company name, lie within 1 km, and each is the other's nearest such record."""
    ours = np.array([[p.x, p.y] for _, p in eia])
    theirs = np.array([xy for _, xy in bts])
    words = [_words(r["COMP_NAME"] + " " + (r["TERM_NAME"] or "")) for r, _ in bts]
    apart = np.array([distance_km(theirs[:, 0], theirs[:, 1], lon, lat) for lon, lat in ours])
    for i, (record, _) in enumerate(eia):
        mine = _words(record["Company"])
        for j in np.flatnonzero(apart[i] <= SAME_SITE_KM):
            if not mine & words[j]:
                apart[i, j] = np.inf
    apart[apart > SAME_SITE_KM] = np.inf
    nearest = {i: int(apart[i].argmin()) for i in range(len(eia)) if np.isfinite(apart[i].min())}
    return {i: j for i, j in nearest.items() if int(apart[:, j].argmin()) == i}


def move_terminals(eia: list[tuple[dict, shapely.Point]], bts: list[tuple[dict, tuple[float, float]]], towns: dict) -> dict[int, str]:
    """Correct the points listed in position_fixes.json, in place. Returns the reason for each, by index."""
    index = {record["OBJECTID"]: i for i, (record, _) in enumerate(eia)}
    original = {record["OBJECTID"]: place for record, place in eia}
    reasons = {}
    for fix in position_fixes("product_terminals"):
        i = index[fix["id"]]
        record, place = eia[i]
        if record["Site"].strip() != fix["site"]:
            raise ValueError(f"EIA's terminal file changed: record {fix['id']} is now {record['Site']}")
        if fix["use"] == "swap":
            place = original[fix["with"]]
        elif fix["use"] == "lon":
            place = shapely.Point(fix["lon"], place.y)
        elif fix["use"] == "town":
            place = shapely.Point(towns[_match_key(fix["town"], record["State_Name"])][0])
        else:
            found = [xy for r, xy in bts if r["STATE"] == STATE_CODE[record["State_Name"]] and _words(record["Company"]) & _words(r["COMP_NAME"])
                     and (r["TERM_NAME"] == fix.get("bts_name") or r["CITY"] == fix.get("bts_city"))]
            if len(found) != 1:
                raise ValueError(f"Expected one matching BTS record for {fix['site']}, found {len(found)}")
            place = shapely.Point(found[0])
        eia[i], reasons[i] = (record, place), fix["why"]
    return reasons


def terminals(ctx: Context) -> list[Layer]:
    file, names_file = eia_file(ctx, "PetroleumProduct_Terminals"), ctx.fetch("geo_usgs", "PopulatedPlaces_National_Text.zip", NAMES_URL, check_zip)
    eia = list(read_zip(file.path))
    records, bts_files = arcgis_features(ctx, "geo_bts", "pipeline_terminals", TERMINALS_URL)
    bts = [(f["properties"], tuple(f["geometry"]["coordinates"][:2])) for f in records]
    moved = move_terminals(eia, bts, town_centres(names_file))
    pairs = same_terminals(eia, bts)
    products = []
    for i, (record, place) in enumerate(eia):
        code = STATE_CODE[record["State_Name"]]
        details = bts_details(bts[pairs[i]][0]) if i in pairs else {}
        products.append(feature(point(place.x, place.y), {
            "name": tidy(record["Site"], code), "operator": tidy(record["Company"], code), "state": code, "padd": region(code), **details,
            "details_from": "BTS" if details else None, "position_note": moved.get(i)}, i + 1))
    with_capacity = sum("capacity_bbl" in f["properties"] for f in products)

    crude = []
    for record, (lon, lat) in sorted(bts, key=lambda r: -(bts_details(r[0])["capacity_bbl"] or 0)):
        if not yes(record, "CRUDE_OIL"):
            continue
        town = tidy(record["CITY"])
        crude.append(feature(point(lon, lat), {
            "name": tidy(record["TERM_NAME"], record["STATE"]) or town, "operator": tidy(record["COMP_NAME"], record["STATE"]), "town": town, "state": record["STATE"],
            "padd": region(record["STATE"]), **bts_details(record)}, len(crude) + 1))
    cushing = [f["properties"].get("capacity_bbl", 0) for f in crude if f["properties"]["town"] == "Cushing"]
    detail_fields = {"capacity_bbl": "Storage capacity in barrels, as listed by the Bureau of Transportation Statistics",
                     "products": "Products handled, separated by commas. The source's petrochemicals flag is left out, because it is set at many ordinary fuel racks", "modes": "Transport links other than pipeline: truck, rail, water"}
    return [
        Layer("product_terminals", "Petroleum product terminals", "infra/product_terminals.geojson", products,
              [eia_credit("Petroleum product terminals", file), bts_credit(records)],
              "Every operable bulk terminal in EIA's survey (form EIA-815): 50,000 barrels of storage or more, or able to receive by tanker, barge or pipeline. EIA's file "
              f"gives no capacity. For {len(pairs):,} terminals the capacity, products and transport links come from the Bureau of Transportation Statistics (details_from = BTS). "
              f"They are filled in only when both lists name the same company within 1 km. Where capacity is missing, it is unknown, not zero. {len(moved)} points that are plainly "
              "wrong in EIA's file have been moved (position_note says why). Some operators have since changed.",
              {"name": "Site name", "operator": f"Company in {of_shape_file(file)}", "state": "Postal code", "padd": "PADD code, P1 to P5. Absent in the territories", **detail_fields,
               "details_from": "BTS when capacity, products and modes come from the Bureau of Transportation Statistics",
               "position_note": "Why the point was moved from EIA's position"},
              [file, *bts_files], {"terminals": len(products), "matched_to_bts": len(pairs), "with_capacity": with_capacity, "moved": len(moved)}, 600_000),
        Layer("crude_terminals", "Crude oil terminals and tank farms", "infra/crude_terminals.geojson", crude, [bts_credit(records)],
              "Terminals that the Bureau of Transportation Statistics marks as handling crude oil. Some also handle products, so a site can appear in the product terminals layer "
              f"too. The list is partial: at Cushing it holds {len(cushing)} sites with {sum(cushing) / 1e6:.1f} million barrels in all, and Enbridge's terminal is not among them. One Cushing "
              "entry (Plains, 35,714 barrels) looks like a unit error and is shown as published. Do not add these capacities up.",
              {"name": "Terminal name, or the town when the source gives none", "operator": f"Company on {bts_validated(records)}", "town": "Town", "state": "Postal code", "padd": "PADD code, P1 to P5", **detail_fields},
              bts_files, {"terminals": len(crude), "with_capacity": sum("capacity_bbl" in f["properties"] for f in crude), "bts_records_read": len(bts)}, 200_000),
    ]


def rail_terminals(ctx: Context) -> Layer:
    file, names_file = eia_file(ctx, "CrudeOil_RailTerminals"), ctx.fetch("geo_usgs", "PopulatedPlaces_National_Text.zip", NAMES_URL, check_zip)
    fixes, towns = {f["site"]: f for f in position_fixes("crude_rail_terminals")}, town_centres(names_file)
    features, empty = [], 0
    for r, place in read_zip(file.path):
        if not r["Site_Name"].strip() and not r["LATITUDE"]:          # EIA's file ends with blank rows
            empty += 1
            continue
        town, fix = tidy(r["CITY"]), fixes.get(r["Site_Name"].strip())
        lon, lat = towns[_match_key(fix["town"], STATE_NAME[r["STATE"]])][0] if fix else (place.x, place.y)
        features.append(feature(point(lon, lat), {
            "name": tidy(r["Site_Name"], r["STATE"]) or town, "town": town, "state": r["STATE"], "padd": region(r["STATE"]), "handling": (r["HANDLING"] or "").strip().lower(),
            "station_type": (r["STATION_TY"] or "").strip().lower(), "facility": (r["FACILITY_T"] or "").strip().lower(), "position_note": fix and fix["why"]}, len(features) + 1))
    return Layer("crude_rail_terminals", "Crude oil rail terminals", "infra/crude_rail_terminals.geojson", features,
                 [eia_credit("Crude oil rail terminals", file)],
                 f"Rail terminals that loaded or unloaded crude oil at some time in {of_shape_file(file).replace(' to ', ' or ')}. EIA has published no newer open edition. Crude by rail has shrunk since then, so many of "
                 "these sites may be idle. EIA gives no operator or capacity. Its file also has five blank rows, which are left out.",
                 {"name": "Site name", "town": "Town", "state": "Postal code", "padd": "PADD code, P1 to P5", "handling": "loading or unloading", "station_type": "origin, destination or transload",
                  "facility": "terminal or refinery", "position_note": "Why the point was moved from EIA's position"},
                 [file], {"terminals": len(features), "blank_rows_skipped": empty}, 60_000)


# ---------------------------------------------------------------------------
# Reserve sites
# ---------------------------------------------------------------------------
def reserve_sites(ctx: Context) -> Layer:
    file, facts = eia_file(ctx, "SPR"), json.loads((REFERENCE / "spr_sites.json").read_text(encoding="utf-8"))
    extra = {s["name"]: s for s in facts["sites"]}
    features = []
    for r, place in sorted(read_zip(file.path), key=lambda x: -x[0]["Capacity"]):
        features.append(feature(point(place.x, place.y), {
            "name": r["Name"], "state": r["State"], "padd": region(r["State"]), "capacity_mmbbl": r["Capacity"], "caverns": r["Caverns"],
            "max_drawdown_mbd": extra[r["Name"]]["max_drawdown_mbd"], "place": extra[r["Name"]]["place"]}, len(features) + 1))
    if len(features) != 4:
        raise ValueError(f"Expected four reserve sites, found {len(features)}")
    doe = facts["sources"][1]
    return Layer("spr_sites", "Strategic Petroleum Reserve sites", "infra/spr_sites.geojson", features, [
        eia_credit("Strategic Petroleum Reserve sites", file),
        Credit(f"US Department of Energy, {doe['title']}", doe["url"], PUBLIC_DOMAIN_US, in_words(doe["updated"]), "US Department of Energy")],
        "The four storage sites. Capacity is the authorised maximum, not the oil in store: EIA's weekly data gives that. Drawdown is the design maximum of each site.",
        {"name": "Site", "state": "Postal code", "padd": "PADD code", "capacity_mmbbl": "Authorised capacity, million barrels", "caverns": "Storage caverns",
         "max_drawdown_mbd": "Maximum drawdown, thousand barrels a day", "place": "Address or location"},
        [file], {"sites": 4, "capacity_mmbbl": round(sum(f["properties"]["capacity_mmbbl"] for f in features), 1)}, 5_000)


# ---------------------------------------------------------------------------
# Biofuel plants
# ---------------------------------------------------------------------------
BIOFUEL_LAYERS = {
    "Ethanol": ("ethanol_plants", "Ethanol plants"), "Biodiesel": ("biodiesel_plants", "Biodiesel plants"),
    "Renewable Diesel Fuel and Other Biofuels": ("renewable_diesel_plants", "Renewable diesel and other biofuel plants"),
}


def biofuel_list(file: RawFile) -> tuple[list[dict], str]:
    """Rows of the plant list in EIA's workbook, and the day EIA saved it."""
    import openpyxl

    workbook = openpyxl.load_workbook(file.path, read_only=True, data_only=True)
    rows = [r for r in workbook["Plant-level_list"].iter_rows(values_only=True) if r[-1] in BIOFUEL_LAYERS]
    return ([{"entity": str(r[0]).strip(), "facility": str(r[1]).strip(), "state": r[2], "mmgal": r[4], "kind": r[6]} for r in rows],
            workbook.properties.modified.date().isoformat())


def biofuel_plants(ctx: Context) -> list[Layer]:
    workbook = ctx.fetch("geo_eia", "biofuelscapacity.xlsx", BIOFUEL_URL, check_zip)
    maps = {name: eia_file(ctx, name) for name in ("Ethanol_Plants", "Biodiesel_Plants")}
    epa_files = [ctx.fetch("geo_epa", f"ghgrp_facilities_{EPA_YEAR}_{code}.json", EPA_URL.format(code), check_json) for code in EPA_INDUSTRIES]
    names_file = ctx.fetch("geo_usgs", "PopulatedPlaces_National_Text.zip", NAMES_URL, check_zip)
    epa = {int(r["facility_id"]): r for f in epa_files for r in json.loads(f.path.read_bytes())}
    eia = {(name, r["OBJECTID"]): (r["Company"], place) for name, f in maps.items() for r, place in read_zip(f.path)}
    towns = town_centres(names_file)
    placed = json.loads((REFERENCE / "biofuel_plant_sites.json").read_text(encoding="utf-8"))
    known = {(p["entity"], p["facility"], p["state"]): p for p in placed["plants"]}
    plants, saved = biofuel_list(workbook)
    # EIA gives the edition on its web page and not in the workbook, so the words hold only for the workbook they were read with.
    read = placed["sources"][0]
    edition = read["edition"] if read["workbook_saved"] == saved else f"Workbook of {in_words(saved)}"

    def locate(p: dict) -> tuple[float, float]:
        if p["position_from"] == "imagery":
            return p["lon"], p["lat"]
        if p["position_from"] == "epa":
            record = epa[p["epa_facility"]]
            return float(record["longitude"]), float(record["latitude"])
        if p["position_from"] == "eia":
            company, place = eia[p["eia_plant"]["list"], p["eia_plant"]["id"]]
            if company != p["eia_plant"]["company"]:
                raise ValueError(f"EIA's plant map changed: record {p['eia_plant']} is now {company}")
            return place.x, place.y
        return towns[_match_key(p["town"], STATE_NAME[p["state"]])][0]

    features, not_placed, basis = defaultdict(list), defaultdict(list), defaultdict(Counter)
    for row in sorted(plants, key=lambda r: -r["mmgal"]):
        p = known.get((row["entity"], row["facility"], row["state"]))
        if p is None:
            not_placed[row["kind"]].append(f"{row['entity']}, {row['facility']}, {row['state']}")
            continue
        basis[row["kind"]][p["position_from"]] += 1
        operator, name = tidy(row["entity"], row["state"]), tidy(row["facility"], row["state"])
        features[row["kind"]].append(feature(point(*locate(p)), {
            "name": name if name != operator else p["town"], "operator": operator, "town": p["town"], "state": row["state"], "padd": region(row["state"]),
            "capacity_mmgal_y": row["mmgal"], "capacity_mbd": round(row["mmgal"] * 1000 / 42 / 365, 2), "position": "town" if p["position_from"] == "town" else "site",
            "note": p.get("note")}, len(features[row["kind"]]) + 1))
    layers = []
    for kind, (layer_id, title) in BIOFUEL_LAYERS.items():
        rows, sources = features[kind], basis[kind]
        credits = [Credit("US Energy Information Administration, U.S. Biofuels Operable Production Capacity", BIOFUEL_URL, PUBLIC_DOMAIN_US, edition,
                          "US Energy Information Administration"), epa_credit(epa.values())]
        if kind != "Renewable Diesel Fuel and Other Biofuels":
            credits.append(eia_credit(f"{title} map file, for positions", maps["Ethanol_Plants" if kind == "Ethanol" else "Biodiesel_Plants"]))
        if sources["town"]:
            credits.append(names_credit(names_file))
        layers.append(Layer(
            layer_id, title, f"infra/{layer_id}.geojson", rows, credits,
            f"Every plant in EIA's list of operable capacity ({edition}). EIA's list has no coordinates. "
            f"Positions come from EPA facility records ({sources['epa']}), EIA's older plant maps ({sources['eia']}), USGS aerial images ({sources['imagery']}) or the town centre ({sources['town']}). "
            "Where EPA and EIA disagreed by more than 1 km, aerial images settled it. data/geo/reference/biofuel_plant_sites.json records the choice for each plant."
            + (" Two mills on one site share a point." if kind == "Ethanol" else "")
            + (" This group holds every biofuel that is not ethanol or biodiesel, such as renewable diesel, heating oil, jet fuel and naphtha." if kind.startswith("Renewable") else ""),
            {"name": "Site name in EIA's list", "operator": "Company", "town": "Nearest town", "state": "Postal code", "padd": "PADD code, P1 to P5",
             "capacity_mmgal_y": "Capacity, million gallons a year", "capacity_mbd": "The same capacity in thousand barrels a day (42 gallons to the barrel, 365 days)",
             "position": "site (the plant) or town (the town centre, because no better position is public)", "note": "How the position was settled, when that needs explaining"},
            [workbook, *epa_files, *maps.values(), names_file],
            {"plants": len(rows), "capacity_mbd": round(sum(f["properties"]["capacity_mbd"] for f in rows)), "positions": dict(sources), "not_placed": not_placed[kind]}, 120_000))
    return layers


def build(ctx: Context) -> list[Layer]:
    return [
        pipelines(ctx, "CrudeOil_Pipelines", "crude", "crude_pipelines", "Crude oil pipelines",
                  "Major crude oil trunk lines in the United States, selected lines within states and selected Canadian lines. Gathering lines are left out.", 236),
        pipelines(ctx, "PetroleumProduct_Pipelines", "products", "product_pipelines", "Petroleum product pipelines",
                  "Major petroleum product trunk lines in the United States and selected lines within states.", 329),
        pipelines(ctx, "HGL_Pipelines", "hgl", "hgl_pipelines", "Hydrocarbon gas liquids pipelines",
                  "Major lines for ethane, propane, butanes and mixed natural gas liquids in the United States, and selected Canadian lines.", 133),
        *terminals(ctx), rail_terminals(ctx), reserve_sites(ctx), *biofuel_plants(ctx),
    ]
