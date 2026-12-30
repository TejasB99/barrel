"""The shared vocabulary: products, regions, balance components, classifications.

Every table, model and API response uses these identifiers. If a concept is not
defined here it does not exist in BARREL. Keep definitions aligned with the EIA
Petroleum Supply Monthly explanatory notes; the ``note`` fields record the traps.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


# ---------------------------------------------------------------------------
# Data classification (shown next to every number in the interface)
# ---------------------------------------------------------------------------
class DataClass(str, Enum):
    REPORTED = "REPORTED"        # published directly by a verified source
    DERIVED = "DERIVED"          # deterministic arithmetic on reported values
    ESTIMATED = "ESTIMATED"      # output of an analytical model or proxy
    FORECAST = "FORECAST"        # statement about a future period from a documented model
    SCENARIO = "SCENARIO"        # hypothetical, user-controlled assumption or its result
    UNAVAILABLE = "UNAVAILABLE"  # cannot be obtained reliably from public sources


CLASS_DESCRIPTIONS: dict[str, str] = {
    "REPORTED": "Published directly by a verified source.",
    "DERIVED": "Calculated with fixed arithmetic from reported observations.",
    "ESTIMATED": "Produced by an analytical model or a proxy.",
    "FORECAST": "A statement about a future period from a documented model.",
    "SCENARIO": "A hypothetical assumption you control, or a result that depends on one.",
    "UNAVAILABLE": "Not reliably available from public sources.",
}


class Kind(str, Enum):
    STOCK = "stock"        # a level at a point in time
    FLOW = "flow"          # a volume per unit of time
    PRICE = "price"
    PERCENT = "percent"
    CAPACITY = "capacity"
    DAYS = "days"
    QUALITY = "quality"    # a property of the oil, such as its gravity


# ---------------------------------------------------------------------------
# Regions
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Region:
    id: str
    name: str
    short: str
    level: str                      # national | padd | subpadd
    parent: str | None
    eia_new: str                    # area code in newer EIA series ids (R10, NUS)
    eia_old: str                    # area code in legacy EIA series ids (P1, US)
    states: tuple[str, ...] = ()
    centroid: tuple[float, float] = (0.0, 0.0)  # lon, lat used for labels and flow arcs


REGIONS: dict[str, Region] = {
    r.id: r
    for r in [
        Region("US", "United States", "US", "national", None, "NUS", "US", (), (-98.5, 39.5)),
        Region("P1", "East Coast (PADD 1)", "East Coast", "padd", "US", "R10", "P1",
               ("CT", "ME", "MA", "NH", "RI", "VT", "DE", "DC", "MD", "NJ", "NY", "PA", "FL", "GA", "NC", "SC", "VA", "WV"),
               (-77.2, 38.6)),
        Region("P1A", "New England (PADD 1A)", "New England", "subpadd", "P1", "R1X", "1A",
               ("CT", "ME", "MA", "NH", "RI", "VT"), (-71.6, 43.6)),
        Region("P1B", "Central Atlantic (PADD 1B)", "Central Atlantic", "subpadd", "P1", "R1Y", "1B",
               ("DE", "DC", "MD", "NJ", "NY", "PA"), (-75.9, 41.2)),
        Region("P1C", "Lower Atlantic (PADD 1C)", "Lower Atlantic", "subpadd", "P1", "R1Z", "1C",
               ("FL", "GA", "NC", "SC", "VA", "WV"), (-81.4, 34.2)),
        Region("P2", "Midwest (PADD 2)", "Midwest", "padd", "US", "R20", "P2",
               ("IL", "IN", "IA", "KS", "KY", "MI", "MN", "MO", "NE", "ND", "OH", "OK", "SD", "TN", "WI"),
               (-93.2, 41.6)),
        Region("P3", "Gulf Coast (PADD 3)", "Gulf Coast", "padd", "US", "R30", "P3",
               ("AL", "AR", "LA", "MS", "NM", "TX"), (-95.6, 31.2)),
        Region("P4", "Rocky Mountain (PADD 4)", "Rocky Mountain", "padd", "US", "R40", "P4",
               ("CO", "ID", "MT", "UT", "WY"), (-109.3, 43.2)),
        Region("P5", "West Coast (PADD 5)", "West Coast", "padd", "US", "R50", "P5",
               ("AK", "AZ", "CA", "HI", "NV", "OR", "WA"), (-119.2, 39.8)),
    ]
}
#: EIA refining districts. Finer than PADDs, so they give better yield proxies for a refinery.
#: ``label`` matches RDIST_LABEL in the Refinery Capacity Report.
REFINING_DISTRICTS: dict[str, Region] = {
    r.id: r
    for r in [
        Region("RD_EC", "East Coast refining district", "East Coast district", "district", "P1", "REC", "EC"),
        Region("RD_AP", "Appalachian No. 1 refining district", "Appalachian No. 1", "district", "P1", "RAP", "AP"),
        Region("RD_2A", "Indiana-Illinois-Kentucky refining district", "IN-IL-KY", "district", "P2", "R2A", "2A"),
        Region("RD_2B", "Minnesota-Wisconsin-Dakotas refining district", "MN-WI-ND-SD", "district", "P2", "R2B", "2B"),
        Region("RD_2C", "Oklahoma-Kansas-Missouri refining district", "OK-KS-MO", "district", "P2", "R2C", "2C"),
        Region("RD_3A", "Texas Inland refining district", "Texas Inland", "district", "P3", "R3A", "3A"),
        Region("RD_3B", "Texas Gulf Coast refining district", "Texas Gulf Coast", "district", "P3", "R3B", "3B"),
        Region("RD_3C", "Louisiana Gulf Coast refining district", "Louisiana Gulf Coast", "district", "P3", "R3C", "3C"),
        Region("RD_3D", "North Louisiana-Arkansas refining district", "N. Louisiana-Arkansas", "district", "P3", "R3D", "3D"),
        Region("RD_3E", "New Mexico refining district", "New Mexico", "district", "P3", "R3E", "3E"),
    ]
}
HUBS: dict[str, Region] = {
    "CUSHING": Region("CUSHING", "Cushing, Oklahoma", "Cushing", "hub", "P2", "YCUOK", "", ("OK",), (-96.77, 35.98)),
}
PADDS: tuple[str, ...] = ("P1", "P2", "P3", "P4", "P5")
SUBPADDS: tuple[str, ...] = ("P1A", "P1B", "P1C")
STATE_TO_PADD: dict[str, str] = {s: p for p in PADDS for s in REGIONS[p].states}
STATE_TO_SUBPADD: dict[str, str] = {s: p for p in SUBPADDS for s in REGIONS[p].states}


# ---------------------------------------------------------------------------
# Products
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Product:
    id: str
    name: str
    short: str
    tier: str                       # primary | component | biofuel | other
    parent: str | None = None
    note: str = ""

    @property
    def in_text(self) -> str:
        """The name inside a sentence. Abbreviations keep their capitals."""
        return self.name[0].lower() + self.name[1:]


PRODUCTS: dict[str, Product] = {
    p.id: p
    for p in [
        Product("GASOLINE", "Total motor gasoline", "Gasoline", "primary", None,
                "Finished gasoline plus blending components. In a balance, blending-component inputs are netted "
                "against finished production so no barrel is counted twice."),
        Product("DISTILLATE", "Distillate fuel oil", "Distillate", "primary", None,
                "All sulfur grades. Includes ULSD, low-sulfur and heating-oil grades, so it is broader than ULSD."),
        Product("ULSD", "Ultra-low sulfur diesel (0-15 ppm)", "ULSD", "primary", "DISTILLATE",
                "Distillate with 15 ppm sulfur or less. A subset of total distillate."),
        Product("JET", "Kerosene-type jet fuel", "Jet fuel", "primary", None, ""),
        Product("CRUDE", "Crude oil", "Crude", "primary", None,
                "Monthly stocks include the Strategic Petroleum Reserve. Weekly regional stocks exclude it."),
        Product("RESID", "Residual fuel oil", "Resid", "primary", None, ""),
        Product("GASOLINE_FIN", "Finished motor gasoline", "Finished gasoline", "component", "GASOLINE",
                "Most US gasoline is finished at the terminal by blending ethanol, so finished stocks are small."),
        Product("GASOLINE_BC", "Motor gasoline blending components", "Blending components", "component", "GASOLINE",
                "RBOB, CBOB, GTAB and other components. Net inputs can be negative where refiners make more than they use."),
        Product("RBOB", "Reformulated blendstock (RBOB)", "RBOB", "component", "GASOLINE_BC",
                "Ethanol turns it into reformulated gasoline. Net inputs are negative where refineries make more of it than blenders use."),
        Product("CBOB", "Conventional blendstock (CBOB)", "CBOB", "component", "GASOLINE_BC",
                "Ethanol turns it into conventional gasoline. Net inputs are negative where refineries make more of it than blenders use."),
        Product("GASOLINE_RFG", "Reformulated motor gasoline", "Reformulated", "component", "GASOLINE_FIN", ""),
        Product("GASOLINE_CONV", "Conventional motor gasoline", "Conventional", "component", "GASOLINE_FIN", ""),
        Product("DIST_LS", "Distillate, 15 to 500 ppm sulfur", "Low-sulfur distillate", "component", "DISTILLATE", ""),
        Product("DIST_HS", "Distillate, above 500 ppm sulfur", "High-sulfur distillate", "component", "DISTILLATE",
                "The closest public proxy for higher-sulfur heating oil and marine grades."),
        Product("ETHANOL", "Fuel ethanol", "Ethanol", "biofuel", None, ""),
        Product("RENEWABLE_DIESEL", "Renewable diesel", "Renewable diesel", "biofuel", None, ""),
        Product("BIODIESEL", "Biodiesel", "Biodiesel", "biofuel", None, ""),
        Product("OTHER_BIOFUELS", "Other biofuels", "Other biofuels", "biofuel", None,
                "Includes sustainable aviation fuel, renewable naphtha and others. EIA does not report SAF separately here."),
        Product("TOTAL", "Crude oil and petroleum products", "Total petroleum", "other", None, ""),
    ]
}
PRIMARY_PRODUCTS: tuple[str, ...] = tuple(p.id for p in PRODUCTS.values() if p.tier == "primary")
#: Products used by default in forecasting, signals and scenarios.
CORE_PRODUCTS: tuple[str, ...] = ("GASOLINE", "DISTILLATE", "JET", "CRUDE")
#: Grades and streams that have a price series but no balance.
PRICED: dict[str, str] = {
    "RETAIL_REGULAR": "Regular gasoline", "RETAIL_REGULAR_CONV": "Regular gasoline, conventional", "RETAIL_REGULAR_RFG": "Regular gasoline, reformulated",
    "RETAIL_PREMIUM": "Premium gasoline", "RETAIL_PREMIUM_CONV": "Premium gasoline, conventional", "RETAIL_PREMIUM_RFG": "Premium gasoline, reformulated",
    "RETAIL_DIESEL": "Diesel", "RETAIL_DIESEL_ULSD": "Ultra-low sulfur diesel",
    "LLS": "Light Louisiana Sweet (LLS)", "HLS": "Heavy Louisiana Sweet (HLS)", "MARS": "Mars Blend", "WTI": "West Texas Intermediate (WTI)", "WTS": "West Texas Sour (WTS)",
    "WYOMING_SWEET": "Wyoming Sweet", "ANS": "Alaska North Slope (ANS)", "KERN_RIVER": "Kern River, California", "MIDWAY_SUNSET": "Midway-Sunset, California",
}


# ---------------------------------------------------------------------------
# Balance components
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Component:
    id: str
    name: str
    kind: Kind
    side: str                       # supply | disposition | position | context
    sign: int                       # contribution to net stock change (+1, -1, or 0 if not in the identity)
    note: str = ""


COMPONENTS: dict[str, Component] = {
    c.id: c
    for c in [
        Component("stocks_begin", "Beginning stocks", Kind.STOCK, "position", 0, "Ending stocks of the previous period."),
        Component("field_production", "Field production", Kind.FLOW, "supply", +1, "Crude oil and lease condensate production."),
        Component("refinery_production", "Refinery and blender net production", Kind.FLOW, "supply", +1,
                  "Net of inputs of the same product. Can be negative when more is reprocessed than made."),
        Component("refinery_only_production", "Refinery net production", Kind.FLOW, "context", 0,
                  "Made at refineries. Together with blender output it is refinery and blender net production."),
        Component("blender_production", "Blender net production", Kind.FLOW, "context", 0,
                  "Made at terminals that blend components and ethanol into finished gasoline."),
        Component("biofuel_production", "Biofuels plant net production", Kind.FLOW, "supply", +1, ""),
        Component("imports", "Imports", Kind.FLOW, "supply", +1, "From outside the 50 states and DC."),
        Component("receipts", "Gross domestic receipts", Kind.FLOW, "context", 0,
                  "Inbound movements from other PADDs. Shown for context; net receipts enter the balance."),
        Component("shipments", "Gross domestic shipments", Kind.FLOW, "context", 0,
                  "Outbound movements to other PADDs. Shown for context; net receipts enter the balance."),
        Component("net_receipts", "Net domestic receipts", Kind.FLOW, "supply", +1,
                  "Receipts minus shipments between PADDs. Sums to zero across the five PADDs."),
        Component("adjustments", "Supply adjustment", Kind.FLOW, "supply", +1,
                  "EIA balancing adjustment for components with known measurement gaps. Not an observed barrel."),
        Component("transfers", "Transfers to crude oil supply", Kind.FLOW, "supply", +1,
                  "Unfinished oils and gas liquids blended into crude. Reported separately from 2022."),
        Component("refinery_inputs", "Refinery and blender net inputs", Kind.FLOW, "disposition", -1,
                  "Crude runs, or components and ethanol blended into finished gasoline."),
        Component("exports", "Exports", Kind.FLOW, "disposition", -1, ""),
        Component("product_supplied", "Product supplied (implied demand)", Kind.FLOW, "disposition", -1,
                  "Calculated by EIA as the balancing item. It approximates demand; nobody measures it directly."),
        Component("stock_change", "Net stock change", Kind.FLOW, "position", 0, "Positive is a build, negative is a draw."),
        Component("stocks_end", "Ending stocks", Kind.STOCK, "position", 0, ""),
        Component("days_supply", "Days of supply", Kind.DAYS, "position", 0, "Ending stocks divided by average daily demand."),
        Component("gross_inputs", "Gross inputs to distillation", Kind.FLOW, "context", 0, ""),
        Component("capacity_operable", "Operable distillation capacity", Kind.CAPACITY, "context", 0, ""),
        Component("capacity_operating", "Operating distillation capacity", Kind.CAPACITY, "context", 0, ""),
        Component("utilization", "Refinery utilization", Kind.PERCENT, "context", 0,
                  "Gross inputs divided by operable capacity. A regional average, never a single refinery's rate."),
        Component("yield_pct", "Refinery yield", Kind.PERCENT, "context", 0,
                  "Share of crude and unfinished-oil input. Yields sum to more than 100% because of processing gain."),
        Component("stocks_commercial", "Commercial crude stocks (excluding SPR)", Kind.STOCK, "position", 0, ""),
        Component("stocks_spr", "Strategic Petroleum Reserve stocks", Kind.STOCK, "position", 0, ""),
        Component("stocks_terminal", "Stocks at refineries, terminals and gas plants", Kind.STOCK, "context", 0,
                  "The only stocks that EIA also publishes by state. Oil in pipelines is left out, so the states add up to less than a region's ending stocks."),
        Component("commercial_imports", "Commercial crude imports (excluding SPR)", Kind.FLOW, "context", 0, ""),
        Component("capacity_idle", "Idle distillation capacity", Kind.CAPACITY, "context", 0, ""),
        Component("price_spot", "Spot price", Kind.PRICE, "context", 0, ""),
        Component("price_retail", "Retail price", Kind.PRICE, "context", 0, ""),
        Component("price_first_purchase", "First purchase price of crude", Kind.PRICE, "context", 0,
                  "What the first buyer pays at the lease, averaged over all purchases of the month. It is not a spot price at a hub."),
        *(Component(f"price_future_{n}", f"Futures price, contract {n}", Kind.PRICE, "context", 0,
                    f"The daily settlement price on NYMEX. Contract {n} is the {word} month still open for trading. EIA's series ends on 5 April 2024.")
          for n, word in enumerate(("nearest", "second", "third", "fourth"), 1)),
        Component("crude_gravity", "Gravity of the crude that refineries ran", Kind.QUALITY, "context", 0,
                  "The average of all crude input in the area, weighted by volume, in degrees API. A higher figure means lighter crude. It is not the crude of any one refinery."),
        Component("crude_sulfur", "Sulfur in the crude that refineries ran", Kind.QUALITY, "context", 0,
                  "The average of all crude input in the area, weighted by volume, in percent by weight. It is not the crude of any one refinery."),
    ]
}
#: Prices that EIA republishes with the permission of a private company. Every other petroleum figure is EIA's own.
SUPPLIERS: dict[str, str] = {"price_spot": "Refinitiv", **{f"price_future_{n}": "CME Group" for n in range(1, 5)}}
SUPPLY_COMPONENTS: tuple[str, ...] = (
    "field_production", "refinery_production", "biofuel_production", "imports", "net_receipts", "adjustments", "transfers",
)
DISPOSITION_COMPONENTS: tuple[str, ...] = ("refinery_inputs", "exports", "product_supplied")
BALANCE_COMPONENTS: tuple[str, ...] = SUPPLY_COMPONENTS + DISPOSITION_COMPONENTS

FREQ_NAMES: dict[str, str] = {"W": "Weekly", "M": "Monthly", "D": "Daily", "A": "Annual"}


#: Normalised display unit for each kind of quantity.
NORM_UNITS: dict[Kind, str] = {
    Kind.STOCK: "MMbbl",
    Kind.FLOW: "kb/d",
    Kind.CAPACITY: "kb/d",
    Kind.PERCENT: "%",
    Kind.DAYS: "days",
    Kind.PRICE: "$/gal",
}


def find_region(region_id: str) -> Region | None:
    """Look up a statistical region, refining district or hub."""
    return REGIONS.get(region_id) or REFINING_DISTRICTS.get(region_id) or HUBS.get(region_id)


def region_name(region_id: str) -> str:
    region = find_region(region_id)
    return region.name if region else region_id


def product_name(product_id: str) -> str:
    return PRODUCTS[product_id].name if product_id in PRODUCTS else PRICED.get(product_id, product_id)
