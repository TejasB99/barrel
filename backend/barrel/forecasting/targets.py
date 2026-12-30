"""What BARREL forecasts each week, and what it cannot.

A target is one published weekly series. EIA publishes weekly demand, exports and field
production for the United States only, so there are no regional targets for those. A
regional forecast exists only where a published number can later prove it right or wrong.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..core.taxonomy import PRODUCTS, REGIONS, Kind

HORIZONS: tuple[int, ...] = (1, 4, 8, 12)
FORECAST_REGIONS: tuple[str, ...] = ("US", "P1", "P2", "P3", "P4", "P5")
FORECAST_PRODUCTS: tuple[str, ...] = ("GASOLINE", "DISTILLATE", "JET", "CRUDE")

#: Measures a user can choose, in screen order, with the words shown on screen.
MEASURES: dict[str, str] = {
    "stocks": "Closing stocks",
    "product_supplied": "Product supplied (implied demand)",
    "production": "Production",
    "imports": "Imports",
    "exports": "Exports",
    "refinery_inputs": "Crude runs",
    "utilization": "Refinery utilization",
}
#: A series with no barrels in more than this share of weeks is not worth a model.
MAX_ZERO_SHARE = 0.5


@dataclass(frozen=True)
class Target:
    key: str                        # series key, for example W.stocks_end.DISTILLATE.P1
    measure: str                    # one of MEASURES. Targets with the same measure are trained together.
    product: str                    # the market product, one of FORECAST_PRODUCTS
    region: str
    kind: Kind

    @property
    def unit(self) -> str:
        return {Kind.STOCK: "MMbbl", Kind.PERCENT: "%"}.get(self.kind, "kb/d")

    @property
    def is_stock(self) -> bool:
        return self.kind is Kind.STOCK

    @property
    def name(self) -> str:
        """Plain name, for example "Distillate fuel oil closing stocks, East Coast (PADD 1)"."""
        product = PRODUCTS[self.product].name
        what = {
            "stocks": "Commercial crude oil closing stocks" if self.product == "CRUDE" else f"{product} closing stocks",
            "product_supplied": f"{product} supplied (implied demand)",
            "production": {"CRUDE": "Crude oil field production", "GASOLINE": "Finished gasoline production, refiners and blenders"}.get(self.product, f"{product} production"),
            "imports": f"{product} imports", "exports": f"{product} exports",
            "refinery_inputs": "Crude oil runs at refineries", "utilization": "Refinery utilization",
        }[self.measure]
        return f"{what}, {REGIONS[self.region].name}"


def _catalogue() -> dict[str, Target]:
    out: list[Target] = []

    def add(measure: str, product: str, regions: tuple[str, ...], component: str, series_product: str | None = None, kind: Kind = Kind.FLOW) -> None:
        for region in regions:
            out.append(Target(f"W.{component}.{series_product or product}.{region}", measure, product, region, kind))

    everywhere, padds = FORECAST_REGIONS, FORECAST_REGIONS[1:]
    for p in ("GASOLINE", "DISTILLATE", "JET"):
        add("stocks", p, everywhere, "stocks_end", kind=Kind.STOCK)
    add("stocks", "CRUDE", everywhere, "stocks_commercial", kind=Kind.STOCK)
    for p in ("GASOLINE", "DISTILLATE", "JET"):
        # EIA's headline weekly figures for gasoline demand and production are for finished gasoline.
        series = "GASOLINE_FIN" if p == "GASOLINE" else p
        add("product_supplied", p, ("US",), "product_supplied", series)
        add("production", p, everywhere, "refinery_production", series)
        add("imports", p, everywhere, "imports")
        add("exports", p, ("US",), "exports")
    add("production", "CRUDE", ("US",), "field_production")
    add("imports", "CRUDE", ("US",), "imports")
    add("imports", "CRUDE", padds, "commercial_imports")
    add("exports", "CRUDE", ("US",), "exports")
    add("refinery_inputs", "CRUDE", everywhere, "refinery_inputs")
    add("utilization", "CRUDE", everywhere, "utilization", kind=Kind.PERCENT)
    return {t.key: t for t in out}


TARGETS: dict[str, Target] = _catalogue()


def find_target(measure: str, product: str, region: str) -> Target:
    """The target for one choice on screen. Raises ``LookupError`` with the reason if there is none."""
    if measure not in MEASURES:
        raise LookupError(f"Unknown measure: {measure}. Choose from {', '.join(MEASURES)}.")
    for t in TARGETS.values():
        if (t.measure, t.product, t.region) == (measure, product, region):
            return t
    raise LookupError(why_not(measure, product, region))


def why_not(measure: str, product: str, region: str) -> str:
    """Why there is no weekly forecast for this choice, in words for the screen."""
    if region not in FORECAST_REGIONS:
        return f"BARREL forecasts the United States and the five PADDs. It has no forecast for {REGIONS[region].name if region in REGIONS else region}."
    if measure in {"refinery_inputs", "utilization"} and product != "CRUDE":
        return f"{MEASURES[measure]} describes all crude processing, not one product. Choose crude oil."
    if product not in FORECAST_PRODUCTS:
        return f"BARREL forecasts gasoline, distillate, jet fuel and crude oil. It has no forecast for {PRODUCTS[product].in_text if product in PRODUCTS else product}."
    if measure == "product_supplied" and product == "CRUDE":
        return "Crude oil has almost no demand of its own. Choose crude runs instead."
    if region != "US" and measure in {"product_supplied", "exports", "production"}:
        return f"EIA publishes weekly {'field production' if measure == 'production' else MEASURES[measure].lower()} for the United States only, so a regional forecast could never be checked."
    return "EIA does not publish this weekly series."


def groups() -> dict[str, list[Target]]:
    """Targets by measure. Each group is trained together because the tree models learn from all of its series."""
    out: dict[str, list[Target]] = {}
    for t in TARGETS.values():
        out.setdefault(t.measure, []).append(t)
    return out
