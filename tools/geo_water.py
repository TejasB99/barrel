"""Waterways that carry petroleum, the docks that handle it, and the main cargo ports.

All of it comes from the US Army Corps of Engineers. The Corps publishes a line for every
navigable link and, in a second table, the tonnage each link carried by commodity. Joining the
two shows which waterways matter for bulk liquids.
"""

from __future__ import annotations

import re
from collections import defaultdict

import numpy as np
import shapely
from geo_common import PUBLIC_DOMAIN_US, Context, Credit, Layer, RawFile, arcgis_features, distance_km, feature, from_mercator_degrees, rounded, to_mercator_degrees
from geo_editions import of_service, year_of_service
from geo_names import tidy
from shapely.geometry import shape
from shapely.geometry.base import BaseGeometry

from barrel.core.taxonomy import STATE_TO_PADD

CORPS = "https://services7.arcgis.com/n1YM8pTrFmm7L4hs/ArcGIS/rest/services"
LINKS_URL = f"{CORPS}/Waterway_Networks/FeatureServer/1"
TONNAGE_URL = f"{CORPS}/Link_Tonnages/FeatureServer/0"
PORTS_URL = f"{CORPS}/Principal_Ports/FeatureServer/0"
DOCKS_URL = f"{CORPS}/Docks/FeatureServer/0"
LICENCE = f"{PUBLIC_DOMAIN_US} The Corps states: 'publicly available without any use restrictions'."
ATTRIBUTION = "US Army Corps of Engineers"

SMALLEST_FLOW = 1_000_000                       # short tons of petroleum a year; about 20 thousand barrels a day
REGION = shapely.box(-180, 10, -50, 72)
CHANNEL_TOLERANCE, OPEN_TOLERANCE = 0.0035, 0.02  # degrees at the equator, on the map projection
# Waterway types in the network's data dictionary. In open water a line is only a representative path.
TYPES = {1: "harbor", 2: "intracoastal", 3: "sea lane", 4: "sea lane", 5: "open water", 6: "river", 7: "estuary", 8: "channel", 9: "canal",
         10: "great lakes", 11: "great lakes", 12: "lock"}
REPRESENTATIVE = {"open water", "great lakes"}
MISSPELT = {"MASSACHUSSETS": "MASSACHUSETTS", "INTRACOASTAL WATER": "INTRACOASTAL WATERWAY", "SAN JUAN DE FUCA": "STRAIT OF JUAN DE FUCA",
            "CARRIBBEAN": "CARIBBEAN", "SUISON": "SUISUN", "EDGEMONT": "EGMONT"}


def corps_links(ctx: Context) -> tuple[list[dict], list[RawFile], list[RawFile]]:
    """Every link that carried cargo: its name, type, line and tonnage. Then the files of the tonnage and of the network."""
    table, table_files = arcgis_features(ctx, "geo_usace", "link_tonnages", TONNAGE_URL, page=2000, geometry=False)
    network, network_files = arcgis_features(ctx, "geo_usace", "waterway_networks", LINKS_URL)
    lines = defaultdict(list)
    for f in network:
        if f["geometry"]:
            lines[f["properties"]["LINKNUM"]].append(f)
    links = []
    for row in table:
        t = row["properties"]
        for f in lines.get(t["LINKNUM_1"], []):
            p = f["properties"]
            links.append({"name": _waterway_name(p["RIVERNAME"]), "kind": TYPES.get(p["WTWY_TYPE"], "channel"), "line": shape(f["geometry"]),
                          "up": t["PETROLUP"], "down": t["PETRODOWN"], "all": t["TOTALUP"] + t["TOTALDOWN"]})
    return links, table_files, network_files


def _waterway_name(text: str | None) -> str:
    text = re.sub(r",\s*[A-Z]{2}$", "", " ".join((text or "").split()))
    for wrong, right in MISSPELT.items():
        text = re.sub(rf"\b{wrong}$" if wrong.endswith("WATER") or wrong.startswith("SAN") else rf"\b{wrong}\b", right, text)
    return tidy(text).replace(" De Fuca", " de Fuca")


def tonnage_year(files: list[RawFile]) -> str:
    """The Corps names the year only in the title of the service: linktons23."""
    return year_of_service(files, r"linktons(\d\d)\b")


def petroleum_links(links: list[dict]) -> list[dict]:
    return [k for k in links if k["up"] + k["down"] >= SMALLEST_FLOW]


def _simple(line: BaseGeometry, tolerance: float) -> BaseGeometry:
    # Each link keeps its end points, so links still meet.
    return shapely.transform(shapely.simplify(shapely.transform(line, to_mercator_degrees), tolerance), from_mercator_degrees)


def waterways(links: list[dict], tonnage: list[RawFile], network: list[RawFile]) -> Layer:
    groups, year = defaultdict(list), tonnage_year(tonnage)
    for k in petroleum_links(links):
        path = "representative" if k["kind"] in REPRESENTATIVE else "defined"
        line = _simple(shapely.intersection(k["line"], REGION), OPEN_TOLERANCE if path == "representative" else CHANNEL_TOLERANCE)
        pieces = [p for p in shapely.get_parts(line) if p.geom_type == "LineString" and p.length > 2e-4]      # shorter links vanish when rounded
        if pieces:
            groups[k["name"], k["kind"], path, k["up"], k["down"], k["all"]] += pieces
    features = []
    for (name, kind, path, up, down, total), pieces in sorted(groups.items(), key=lambda g: (-(g[0][3] + g[0][4]), g[0][0], g[0][1])):
        features.append(feature(rounded(shapely.line_merge(shapely.multilinestrings(pieces))), {
            "name": name, "kind": kind, "path": path, "petroleum_mst": round((up + down) / 1e6, 2), "petroleum_up_mst": round(up / 1e6, 2),
            "petroleum_down_mst": round(down / 1e6, 2), "all_cargo_mst": round(total / 1e6, 2)}, len(features) + 1))
    return Layer(
        "waterways", "Waterways that carry petroleum", "water/waterways.geojson", features, [
            Credit("US Army Corps of Engineers, National Waterway Network", LINKS_URL, LICENCE, of_service(network), ATTRIBUTION),
            Credit("US Army Corps of Engineers, tonnage by waterway link", TONNAGE_URL, LICENCE, f"Calendar year {year}", ATTRIBUTION)],
        f"Every waterway link that carried at least one million short tons of crude oil and petroleum products in {year}, about 20 thousand barrels a day. Lines with path = defined "
        "follow real rivers, channels and sea lanes. Lines with path = representative cross open water or the Great Lakes: the Corps draws them to join places, and ships need not "
        "follow them. Draw those fainter or dashed. Neighbouring links count the same cargo again, so do not add tonnages together. The Corps' petroleum group covers crude oil and all products.",
        {"name": "Waterway", "kind": "harbor, intracoastal, sea lane, open water, river, estuary, channel, canal, great lakes or lock",
         "path": "defined (a real channel or lane) or representative (a line drawn across open water)", "petroleum_mst": f"Petroleum both ways in {year}, million short tons",
         "petroleum_up_mst": "Upbound part", "petroleum_down_mst": "Downbound part", "all_cargo_mst": "All cargo both ways, million short tons"},
        [*tonnage, *network], {"links_with_cargo": len(links), "links_kept": len(petroleum_links(links)), "features": len(features)}, 600_000)


# ---------------------------------------------------------------------------
# Docks
# ---------------------------------------------------------------------------
# The Corps' list also holds owners' phone numbers. Those columns are never requested.
DOCK_FIELDS = "OBJECTID,NAV_UNIT_NAME,DATA_RECORD_STATUS,CITY_OR_TOWN,STATE,WTWY_NAME,PORT_NAME,PURPOSE,COMMODITIES,DEPTH_MAX,BERTHING_LARGEST"
CRUDE = re.compile(r"crude[- ](?:oil|petrol)", re.I)
PRODUCTS = re.compile(r"petroleum[- ](?:prod|feed|gas)|liquefied petrol|gasoline|fuel[- ]oil|jet[- ]fuel|diesel|heating oil|kerosene|naph?tha|"
                      r"asphalt(?! (?:sand|plant|producer|&|paving))", re.I)
OIL_CLASS = "Petroleum and Petroleum Products"          # the Corps' own class for docks whose main trade is oil


def corps_docks(ctx: Context) -> tuple[list[dict], list[RawFile]]:
    return arcgis_features(ctx, "geo_usace", "docks", DOCKS_URL, where="FAC_TYPE='Dock'", fields=DOCK_FIELDS, page=2000)


def handles_oil(p: dict) -> bool:
    """True when the dock's stated purpose names oil. Docks with no purpose are judged by the Corps' class."""
    if p["PURPOSE"]:
        return bool(CRUDE.search(p["PURPOSE"]) or PRODUCTS.search(p["PURPOSE"]))
    return OIL_CLASS in (p["COMMODITIES"] or "")


def oil_trade(p: dict) -> dict[str, set[str]]:
    """What the dock does with crude oil and with products: receives, ships, or no direction given.

    The purpose is free text such as "Receipt of crude oil; and shipment of petroleum products by
    barge". It also holds clerks' notes, so only these facts are published, never the text itself.
    """
    if not p["PURPOSE"]:
        listed = p["COMMODITIES"] or ""
        return {"crude oil": set()} | ({"products": set()} if PRODUCTS.search(listed) else {}) if CRUDE.search(listed) else {"products": set()}
    trade: dict[str, set[str]] = {}
    goods: list[str] = []
    for clause in re.split(r"[;.]\s+", " ".join(p["PURPOSE"].split())):
        moves = {word for word, found in (("receives", r"\brecei(?:pt|v)"), ("ships", r"\bship(?:ment|s\b|- ment)")) if re.search(found, clause, re.I)}
        named = [name for name, rule in (("crude oil", CRUDE), ("products", PRODUCTS)) if rule.search(clause)]
        if not named and moves and re.search(r"\bsame\b|(?:receipt|shipment) by\b", clause, re.I):
            named = goods                       # "receipt of petroleum products by tanker; and shipment of same by barge"
        for name in named:
            trade.setdefault(name, set()).update(moves)
        goods = named or goods
    return trade


def _trade_text(trade: dict[str, set[str]]) -> str:
    by_verb: dict[str, list[str]] = {}
    for name, moves in trade.items():
        by_verb.setdefault(" and ".join(sorted(moves)) or "handles", []).append(name)
    return "; ".join(f"{verb} {' and '.join(names)}" for verb, names in by_verb.items()).capitalize()


def _number(text: str | None) -> int | None:
    found = re.match(r"\d+", (text or "").strip())
    return int(found[0]) or None if found else None


def petroleum_docks(docks: list[dict], files: list[RawFile]) -> Layer:
    features = []
    for f in sorted(docks, key=lambda d: (d["properties"]["STATE"] or "", d["properties"]["NAV_UNIT_NAME"] or "", d["properties"]["OBJECTID"])):
        p = f["properties"]
        if not handles_oil(p):
            continue
        lon, lat = f["geometry"]["coordinates"]
        trade, port = oil_trade(p), PORT_NAME.match((p["PORT_NAME"] or "").strip())
        features.append(feature(shapely.Point(round(lon, 4), round(lat, 4)), {
            "name": tidy((p["NAV_UNIT_NAME"] or "").rstrip(". ")), "town": tidy(p["CITY_OR_TOWN"] or ""), "state": p["STATE"], "padd": STATE_TO_PADD.get(p["STATE"]),
            "port": port["name"] if port else None, "crude": "crude oil" in trade, "products": "products" in trade, "trade": _trade_text(trade),
            "depth_ft": _number(p["DEPTH_MAX"]), "berth_ft": _number(p["BERTHING_LARGEST"])}, len(features) + 1))
    return Layer(
        "petroleum_docks", "Docks that handle petroleum", "water/petroleum_docks.geojson", features,
        [Credit("US Army Corps of Engineers, Navigation Facilities (docks)", DOCKS_URL, LICENCE, f"{of_service(files)}; records are of mixed age", ATTRIBUTION)],
        "Every dock whose stated purpose names crude oil or a petroleum product, or that the Corps classes under petroleum. One terminal can have several docks. The Corps checks records at "
        "different times: some still name a former owner or a trade that has ended. Treat names and trades as background, and check them before you rely on them. No throughput is published by dock.",
        {"name": "Dock, as the Corps names it", "town": "Nearest town", "state": "Postal code", "padd": "PADD code", "port": "Port it belongs to", "crude": "true when the record names crude oil",
         "products": "true when the record names petroleum products", "trade": "What the dock receives and ships, taken from the Corps' record", "depth_ft": "Deepest water alongside, feet", "berth_ft": "Longest berth, feet"},
        files, {"docks_listed": len(docks), "petroleum_docks": len(features), "crude_docks": sum(f["properties"]["crude"] for f in features)}, 600_000)


# ---------------------------------------------------------------------------
# Principal ports
# ---------------------------------------------------------------------------
PORT_NAME = re.compile(r"^(?P<name>.*?),?\s*(?P<states>\b[A-Z]{2}(?:\s*(?:,|&|and)\s*[A-Z]{2})*)\s*(?:,?\s*(?P<port>Port of))?$")


def middle_dock(places: np.ndarray) -> np.ndarray:
    """The dock with the shortest total distance to all the others."""
    lon, lat = places[:, 0], places[:, 1]
    return places[np.argmin([distance_km(x, y, lon, lat).sum() for x, y in places])]


def principal_ports(ctx: Context, links: list[dict], tonnage: list[RawFile], network: list[RawFile], docks: list[dict], dock_files: list[RawFile]) -> Layer:
    """Each port at the middle of its own docks.

    The Corps publishes the legal limits of a port, often a whole county, so the middle of that
    shape can lie far from the water.
    """
    records, files = arcgis_features(ctx, "geo_usace", "principal_ports", PORTS_URL, page=200)
    year = year_of_service(files, r"\bCY 20(\d\d)\b")
    petroleum, channels = np.array([k["up"] + k["down"] for k in links]), shapely.STRtree([k["line"] for k in links])
    places = np.array([d["geometry"]["coordinates"][:2] for d in docks])
    oil, berths = np.array([handles_oil(d["properties"]) for d in docks]), shapely.STRtree(shapely.points(places))
    features, without_docks = [], []
    for f in sorted(records, key=lambda r: r["properties"]["RANK"]):
        p = f["properties"]
        found = PORT_NAME.match(p["PORTNAME"].strip())
        name, states = (found["name"], re.findall(r"[A-Z]{2}", found["states"])) if found else (p["PORTNAME"].strip(), [])
        name = f"Port of {name}" if found and found["port"] else name
        limits = shapely.make_valid(shape(f["geometry"]))
        own, near = berths.query(limits, predicate="intersects"), channels.query(limits, predicate="intersects")
        if not len(own):
            without_docks.append(name)
        lon, lat = middle_dock(places[own]) if len(own) else shapely.get_coordinates(shapely.point_on_surface(limits))[0]
        features.append(feature(shapely.Point(round(float(lon), 4), round(float(lat), 4)), {
            "name": name, "state": ", ".join(states), "padd": STATE_TO_PADD.get(states[0]) if states else None, "rank": p["RANK"], "type": p["TYPE"].lower(),
            "total_mst": round(p["TOTAL"] / 1e6, 2), "domestic_mst": round(p["DOMESTIC"] / 1e6, 2), "foreign_mst": round(p["FOREIGN_"] / 1e6, 2),
            "imports_mst": round(p["IMPORTS"] / 1e6, 2), "exports_mst": round(p["EXPORTS"] / 1e6, 2),
            "petroleum_channel_mst": round(float(petroleum[near].max(initial=0)) / 1e6, 2), "petroleum_docks": int(oil[own].sum())}, len(features) + 1))
    return Layer(
        "principal_ports", "Principal cargo ports", "water/principal_ports.geojson", features, [
            Credit("US Army Corps of Engineers, Principal Ports", PORTS_URL, LICENCE, f"Calendar year {year}", ATTRIBUTION),
            Credit("US Army Corps of Engineers, tonnage by waterway link", TONNAGE_URL, LICENCE, f"Calendar year {tonnage_year(tonnage)}", ATTRIBUTION),
            Credit("US Army Corps of Engineers, Navigation Facilities (docks)", DOCKS_URL, LICENCE, of_service(dock_files), ATTRIBUTION)],
        f"The {len(features)} largest US ports by total cargo in {year}. Tonnage covers every kind of cargo, not only petroleum. To pick out the ports that matter for oil, filter on "
        "petroleum_channel_mst, the petroleum on the busiest channel inside the port limits, including cargo that only passes through, or on petroleum_docks. The Corps publishes port "
        "limits, often a whole county. Each point sits on the dock in the middle of the port's docks, so it marks the port, not one berth.",
        {"name": "Port", "state": "Postal code or codes", "padd": "PADD code of the first state", "rank": "1 is the largest by total cargo", "type": "coastal, internal or great lakes",
         "total_mst": "All cargo, million short tons", "domestic_mst": "Domestic part", "foreign_mst": "Foreign part", "imports_mst": "Imports", "exports_mst": "Exports",
         "petroleum_channel_mst": "Petroleum on the busiest channel within the port limits, million short tons, through traffic included",
         "petroleum_docks": "Docks within the port limits that handle petroleum"},
        [*files, *tonnage, *network, *dock_files], {"ports": len(features), "without_docks": without_docks}, 80_000)


def build(ctx: Context) -> list[Layer]:
    links, tonnage, network = corps_links(ctx)
    docks, dock_files = corps_docks(ctx)
    return [waterways(links, tonnage, network), petroleum_docks(docks, dock_files), principal_ports(ctx, links, tonnage, network, docks, dock_files)]
