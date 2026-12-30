"""A small made-up market for the scenario tests: five regions, four products and round numbers.

It has the same series and keys as EIA's data, so the scenario code runs on it unchanged. Every flow has the
same value in every month, apart from two Augusts: one that shows where there is room for more, and one that
is as far on the other side, so that the average August stays as it is. So the baseline flows are exactly the
numbers in the tables below, and a test can work out each answer by hand. The one exception is distillate
demand in the Midwest, which follows the weather in winter.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from importlib.machinery import ModuleSpec
from types import ModuleType

import numpy as np
import pandas as pd

from barrel.core.taxonomy import CORE_PRODUCTS, PADDS

WEEKS = pd.date_range("2010-01-01", "2025-06-27", freq="W-FRI")
MONTHS = pd.date_range("2012-01-31", "2025-04-30", freq="ME")
SPARE_MONTH = pd.Timestamp("2022-08-31")            # in this month trade and movements were far from usual, so history shows room for more in summer
OPPOSITE_MONTH = pd.Timestamp("2023-08-31")         # and in this one they were as far on the other side

#: MMbbl in P1 to P5.
STOCKS = {"GASOLINE": (60, 48, 84, 8, 30), "DISTILLATE": (30, 30, 42, 4, 12), "JET": (10, 7, 14, 1, 9), "CRUDE": (8, 110, 240, 24, 48)}
LOWEST = 0.6                                        # the record low, in spring 2014, as a share of the usual level

#: kb/d in P1 to P5.
FLOWS = {
    ("refinery_production", "GASOLINE_FIN"): (1700, 2400, 2500, 300, 1400), ("refinery_inputs", "GASOLINE_BC"): (1300, 500, 300, 20, 100), ("refinery_inputs", "ETHANOL"): (290, 250, 140, 32, 145),
    ("imports", "GASOLINE_FIN"): (100, 2, 5, 0, 20), ("imports", "GASOLINE_BC"): (400, 5, 60, 0, 40), ("adjustments", "GASOLINE_BC"): (10, 20, 30, 1, 5),
    ("exports", "GASOLINE_FIN"): (10, 5, 700, 0, 40), ("exports", "GASOLINE_BC"): (5, 0, 100, 0, 5), ("product_supplied", "GASOLINE_FIN"): (2900, 2500, 1400, 320, 1450),
    ("refinery_production", "DISTILLATE"): (300, 1100, 3000, 200, 550), ("imports", "DISTILLATE"): (150, 5, 10, 5, 10), ("adjustments", "DISTILLATE"): (0, 10, -10, 0, 0),
    ("exports", "DISTILLATE"): (50, 10, 1200, 0, 100), ("product_supplied", "DISTILLATE"): (1200, 1250, 900, 170, 520),
    ("refinery_production", "JET"): (80, 230, 900, 30, 420), ("imports", "JET"): (30, 0, 1, 0, 80), ("exports", "JET"): (10, 1, 150, 0, 30), ("product_supplied", "JET"): (600, 280, 250, 40, 480),
    ("field_production", "CRUDE"): (50, 1900, 9500, 1000, 700), ("imports", "CRUDE"): (600, 2800, 1300, 350, 1100), ("refinery_inputs", "CRUDE"): (800, 4000, 9000, 600, 2300),
    ("exports", "CRUDE"): (5, 100, 3800, 5, 20), ("adjustments", "CRUDE"): (0, 50, 400, 10, 0),
}
BUSY = {"imports": 2.0, "exports": 0.5}             # the size of these flows in the spare month, against the usual month

#: kb/d from one region to another. Pipelines carry 80% of each movement and vessels 20%.
MOVES = {
    ("P3", "P1"): {"GASOLINE_FIN": 300, "GASOLINE_BC": 1500, "DISTILLATE": 800, "JET": 480, "CRUDE": 40},
    ("P3", "P2"): {"GASOLINE_FIN": 60, "GASOLINE_BC": 200, "DISTILLATE": 200, "JET": 60, "CRUDE": 700},
    ("P3", "P5"): {"GASOLINE_FIN": 20, "GASOLINE_BC": 60, "DISTILLATE": 40, "JET": 10},
    ("P2", "P1"): {"GASOLINE_FIN": 20, "GASOLINE_BC": 30, "DISTILLATE": 50, "JET": 5, "CRUDE": 200},
    ("P2", "P3"): {"GASOLINE_BC": 40, "DISTILLATE": 60, "JET": 5, "CRUDE": 1700},
    ("P2", "P4"): {"GASOLINE_FIN": 30, "DISTILLATE": 10, "JET": 5, "CRUDE": 200},
    ("P1", "P2"): {"GASOLINE_BC": 250, "DISTILLATE": 60, "JET": 2},
    ("P4", "P2"): {"GASOLINE_FIN": 10, "DISTILLATE": 20, "CRUDE": 900},
    ("P4", "P5"): {"GASOLINE_FIN": 40, "DISTILLATE": 20, "JET": 2},
}
SHARES = {"all": 1.0, "pipeline": 0.8, "marine": 0.2, "rail": 0.0}

#: Barrels from 100 barrels of crude. They add up to 100.
YIELDS = {"GASOLINE_FIN": 45.0, "DISTILLATE": 30.0, "JET": 10.0, "RESID": 20.0, "PROCESSING_GAIN": -5.0}
YIELD_STEP = 1.0                                    # each year's yield is this much below, at or above the average, in turn

CAPACITY = (900, 4200, 9800, 650, 2500)             # kb/d
UTILIZATION, BEST_UTILIZATION = 90.0, 96.0          # %. The four-week average is always 90, except in the spare month
COLD_SLOPE = 5.0                                    # kb/d of Midwest distillate demand for each degree colder than normal


def flow(component: str, product: str, region: str) -> float:
    return float(FLOWS[component, product][PADDS.index(region)])


def move(product: str, origin: str, destination: str) -> float:
    """A movement as the balance counts it: gasoline is finished gasoline plus blending components."""
    parts = ("GASOLINE_FIN", "GASOLINE_BC") if product == "GASOLINE" else (product,)
    return float(sum(MOVES.get((origin, destination), {}).get(p, 0) for p in parts))


def stocks(product: str, region: str) -> pd.Series:
    """A smooth season of 4% either way, and one deep low in 2014. Gasoline also wanders by about 1.5%, so that past baselines have errors."""
    usual = STOCKS[product][PADDS.index(region)]
    values = usual * (1 + 0.04 * np.cos(2 * np.pi * WEEKS.dayofyear / 365.25))
    if product == "GASOLINE":
        wander = pd.Series(np.random.default_rng(PADDS.index(region)).normal(size=len(WEEKS))).ewm(alpha=0.1, adjust=False).mean()
        values = values + 0.015 * usual * (wander / wander.std()).to_numpy()
    values = np.where((WEEKS >= "2014-04-01") & (WEEKS < "2014-05-01"), LOWEST * usual, values)
    return pd.Series(values, index=WEEKS)


def series(change=lambda key, s: s) -> dict[tuple, pd.Series]:
    """Every series, ready for ``make_repo``. ``change`` can alter one, given its key."""
    out: dict[tuple, pd.Series] = {}

    def monthly(value: float, busy: float = 1.0) -> pd.Series:
        s = pd.Series(float(value), index=MONTHS)
        s[SPARE_MONTH], s[OPPOSITE_MONTH] = value * busy, value * (2.0 - busy)
        return s

    for product in CORE_PRODUCTS:
        weekly = "stocks_commercial" if product == "CRUDE" else "stocks_end"
        by_region = {r: stocks(product, r) for r in PADDS}
        by_region["US"] = sum(by_region.values())
        for r, s in by_region.items():
            out["W", weekly, product, r] = s
            out["M", "stocks_end", product, r] = pd.Series(np.interp(MONTHS.asi8, WEEKS.asi8, s), index=MONTHS)
    out["W", "stocks_end", "CRUDE", "US"] = out["W", "stocks_commercial", "CRUDE", "US"]
    for (component, product), values in FLOWS.items():
        for r, value in zip(PADDS, values):
            if value:
                out["M", component, product, r] = monthly(value, BUSY.get(component, 1.0))
    out["M", "product_supplied", "DISTILLATE", "P2"] = out["M", "product_supplied", "DISTILLATE", "P2"] + COLD_SLOPE * _cold()
    for (origin, destination), products in MOVES.items():
        for product, value in products.items():
            for mode, share in SHARES.items():
                if share:
                    out["M", f"move_{mode}", product, destination, origin] = monthly(value * share, 1.5)
    for r, capacity in zip(PADDS, CAPACITY):
        for product, value in YIELDS.items():
            out["M", "yield_pct", product, r] = pd.Series(value + YIELD_STEP * (MONTHS.year % 3 - 1), index=MONTHS)
        rate = UTILIZATION + 2.0 * np.tile([-1, 0, 1, 0], len(WEEKS))[: len(WEEKS)]
        out["W", "utilization", "CRUDE", r] = pd.Series(np.where((WEEKS >= "2022-12-01") & (WEEKS < "2023-02-01"), BEST_UTILIZATION, rate), index=WEEKS)
        out["W", "capacity_operable", "CRUDE", r] = pd.Series(float(capacity), index=WEEKS)
    runs = pd.Series(9000.0, index=WEEKS)
    for landfall, fall in {"2012-08-29": 0.10, "2017-08-25": 0.30, "2020-08-27": 0.20, "2021-08-29": 0.15}.items():
        after = runs.index[runs.index >= landfall][:3]
        runs[after] = 9000.0 * (1 - fall * np.array([1.0, 0.5, 0.2]))
    out["W", "refinery_inputs", "CRUDE", "P3"] = runs
    return {key: change(key, s) for key, s in out.items()}


def _cold() -> np.ndarray:
    """Degrees colder than normal in each month. Any fixed pattern will do."""
    winter = MONTHS.month.isin([11, 12, 1, 2, 3]) & (MONTHS.year < 2025)
    return np.where(winter, 4.0 * np.sin(2.3 * np.arange(len(MONTHS)) + 1.0), 0.0)


def degree_days(region: str = "P2") -> pd.DataFrame:
    """Daily weather in one region, with the cold months that the demand above follows."""
    days = pd.date_range(MONTHS[0].replace(day=1), MONTHS[-1], freq="D")
    normal = 20.0 + 15.0 * np.cos(2 * np.pi * days.dayofyear / 365.25)
    extra = pd.Series(_cold(), index=MONTHS.to_period("M")).reindex(days.to_period("M")).to_numpy()
    return pd.DataFrame({"freq": "D", "basis": "observed", "region": region, "period": days, "hdd": normal + extra, "hdd_normal": normal, "known_at": (days + pd.Timedelta(days=2)).tz_localize("UTC")})


def refineries() -> pd.DataFrame:
    """Three plants. The second one reports no crude capacity."""
    row = lambda id, name, region, district, crude: dict(refinery_id=id, name=name, site=name, padd=region, district=district, cdu_operable_bcd=crude, cdu_idle_bcd=0.0, cdu_bsd=1.05 * crude, capacity_date=pd.Timestamp("2025-01-01"),
                                                         released=pd.Timestamp("2025-06-20"))
    return pd.DataFrame([row("A1", "Test Bay", "P3", "RD_3B", 300_000.0), row("A2", "Test Hill", "P2", "RD_2A", np.nan), row("A3", "Test Point", "P1", "RD_EC", 150_000.0)])


_built: dict = {}


def market(make_repo, monkeypatch, name: str = "usual", change=lambda key, s: s):
    """The made-up market, with no trained models. Each version is built once, because nothing changes it.

    Its supply never answers a loss, so there is no pace to measure. BARREL's own assumption stands in, as for a short history.
    """
    monkeypatch.setattr("barrel.scenario.baseline.model_stamp", lambda: ())
    monkeypatch.setattr("barrel.scenario.evidence.pace", lambda repo: None)
    if name not in _built:
        repo = make_repo(series(change))
        repo.store.tables |= {"refineries": refineries(), "degree_days": degree_days()}
        _built[name] = repo
    return _built[name]


# ---------------------------------------------------------------------------
# A stand-in for the refinery process model
# ---------------------------------------------------------------------------
@dataclass
class Plant:
    capacity: float

    @classmethod
    def from_refinery(cls, repo, refinery_id):
        return cls(300.0)

    @classmethod
    def from_region(cls, repo, region):
        return cls(9800.0)


@dataclass
class Settings:
    utilization: float
    crude: str = "medium_sour"
    availability: dict = field(default_factory=dict)
    overrides: dict = field(default_factory=dict)


@dataclass
class Result:
    products: dict
    balance: dict


#: What a plant loses when a whole unit stops, in barrels from 100 barrels of crude.
UNIT_LOSS = {"FCC": {"GASOLINE": -15.0, "DISTILLATE": -2.0, "JET": 0.0, "RESID": 14.0}, "HCU": {"GASOLINE": -2.0, "DISTILLATE": -8.0, "JET": -4.0, "RESID": 12.0}}


def run(plant: Plant, settings: Settings) -> Result:
    feed = plant.capacity * settings.utilization
    made = {"GASOLINE": 45.0, "DISTILLATE": 30.0, "JET": 10.0, "RESID": 20.0}
    for unit, available in settings.availability.items():
        for product, change in UNIT_LOSS.get(unit, {}).items():
            made[product] += change * (1 - available)
    return Result({p: feed * share / 100 for p, share in made.items()}, {"feed": feed})


def install_process_model(monkeypatch) -> None:
    """Put the stand-in where the scenario code looks for the process model."""
    package, module = ModuleType("barrel.refining"), ModuleType("barrel.refining.process")
    package.__path__, package.process = [], module
    package.__spec__, module.__spec__ = ModuleSpec("barrel.refining", None, is_package=True), ModuleSpec("barrel.refining.process", None)
    module.Plant, module.Settings, module.run = Plant, Settings, run
    monkeypatch.setitem(sys.modules, "barrel.refining", package)
    monkeypatch.setitem(sys.modules, "barrel.refining.process", module)
