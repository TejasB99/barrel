"""Ready-made scenarios to start from.

Each one says where its size comes from, measured on the data that this dataset holds, so nobody has to
take the numbers on trust.

Dates depend on the latest stocks. A seasonal event starts at its next usual time of year.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

from ..analytics import balances as B
from ..analytics.seasonality import PANDEMIC
from ..store.repo import Repo
from . import evidence as E
from .baseline import MAX_DAYS, Baseline, get_baseline, once
from .evidence import plain_date
from .shocks import P, R, ColdSnap, CorridorCut, DemandChange, ExportChange, Hurricane, ImportDelay, RefineryOutage, Scenario, Timing, UnitOutage, default_start

AFTER = 60                      # days shown after a shock is over, so that the recovery fits


@dataclass(frozen=True)
class Template:
    id: str
    name: str
    about: str                      # what happens
    size: str                       # where the size comes from
    scenarios: list[Scenario]       # one to run, or two to compare
    reason: str | None = None       # why it cannot run now, if it cannot


def templates(repo: Repo) -> list[Template]:
    """Every template, with dates and sizes for this dataset and point in time."""
    base = get_baseline(repo)
    return once(repo, "templates", (E.has_process_model(), base.origin), lambda: _build(repo, base), keep=4)


def next_time(base: Baseline, month: int, day: int, need: int) -> date:
    """The next time this date comes round with at least ``need`` days to show. If that is too far away, two weeks after the latest stocks."""
    first, last = base.dates[1].date(), base.dates[MAX_DAYS - need].date()
    return next((d for d in (date(first.year + k, month, day) for k in (0, 1)) if first <= d <= last), default_start(base))


def _scenario(base: Baseline, name: str, shock: Timing) -> Scenario:
    """A scenario long enough to show the shock and what follows it."""
    shock.start = shock.start or default_start(base)
    end = base.dates.get_loc(pd.Timestamp(shock.start)) + shock.days + shock.recovery_days
    return Scenario(name=name, horizon_days=int(np.clip(end + AFTER, 120, MAX_DAYS)), shocks=[shock])


def _build(repo: Repo, base: Baseline) -> list[Template]:
    supply = lambda line, region, product: float(base.flow(line, 60)[:, R[region], P[product]].mean())
    received = float(base.corridor(60)[:, :, R["P1"], P["DISTILLATE"]].sum(axis=1).mean())
    imported, used = supply("imports", "P1", "GASOLINE"), supply("product_supplied", "P1", "GASOLINE")
    storm = Hurricane(days=7, recovery="gradual", recovery_days=42, start=next_time(base, 8, 25, 50))
    unit = lambda name, what: _scenario(base, f"Gulf Coast {what} outage", UnitOutage(region="P3", capacity_kbd=300, unit=name))
    return [
        Template("refinery-outage", "Gulf Coast refinery outage", "A hypothetical 300 kb/d refinery on the Gulf Coast stops for 14 days. Buyers in other regions and abroad share the loss.", _plant_sizes(repo),
                 [_scenario(base, "Gulf Coast refinery outage", RefineryOutage(region="P3", capacity_kbd=300))]),
        Template("receipts-cut", "East Coast distillate receipts", "Distillate that reaches the East Coast from other regions falls by 100 kb/d for 14 days. With no response, stocks end 1.4 MMbbl below baseline.",
                 f"The cut is {100 * 100 / received:.0f}% of what the East Coast receives from other regions in the baseline ({received:,.0f} kb/d)." if received > 0 else "100 kb/d is an example.",
                 [_scenario(base, "East Coast distillate receipts", CorridorCut(destination="P1", product="DISTILLATE", size=100))]),
        Template("unit-outages", "Catalytic cracker against hydrocracker", "The same hypothetical 300 kb/d Gulf Coast refinery loses one unit for 14 days: first its catalytic cracker, then its hydrocracker.",
                 "Both plants have the Gulf Coast's average mix of units. The process model works out what each one loses.",
                 [unit("FCC", "catalytic cracker"), unit("HCU", "hydrocracker")], None if E.has_process_model() else E.NO_MODEL),
        Template("summer-demand", "Summer gasoline demand", "East Coast gasoline demand is 5% higher than the baseline for 60 days from 1 June.", _summer_rises(repo),
                 [_scenario(base, "Summer gasoline demand", DemandChange(region="P1", product="GASOLINE", size=5, unit="%", days=60, start=next_time(base, 6, 1, 85)))]),
        Template("hurricane", "Gulf Coast hurricane", f"A storm stops {storm.refining_pct:.0f}% of Gulf Coast refining and {storm.imports_pct:.0f}% of its imports and exports for a week. Ports and pipelines recover in a week, and refineries over six. Buyers in other regions and abroad share the loss.", _storms(repo, base, storm),
                 [_scenario(base, "Gulf Coast hurricane", storm)]),
        Template("cold-snap", "East Coast cold snap", "The East Coast is 10°F colder than normal for 10 days in January.", _cold_spells(repo),
                 [_scenario(base, "East Coast cold snap", ColdSnap(region="P1", degrees=10, days=10, start=next_time(base, 1, 5, 40)))]),
        Template("import-delay", "Late gasoline imports", "Gasoline cargoes due on the East Coast over 14 days arrive 10 days late. No barrel is lost.",
                 f"Imports are {100 * imported / used:.0f}% of East Coast gasoline demand in the baseline ({imported:,.0f} of {used:,.0f} kb/d). The delay is BARREL's example." if used > 0 else "The delay is BARREL's example.",
                 [_scenario(base, "Late gasoline imports", ImportDelay(region="P1", product="GASOLINE", delay_days=10))]),
        Template("export-pull", "Export pull on distillate", "Foreign buyers take 200 kb/d more distillate from the Gulf Coast for 30 days.", _export_jumps(repo),
                 [_scenario(base, "Export pull on distillate", ExportChange(region="P3", product="DISTILLATE", size=200, days=30))]),
    ]


# ---------------------------------------------------------------------------
# Where the sizes come from
# ---------------------------------------------------------------------------
def _plant_sizes(repo: Repo) -> str:
    table = E.refinery_table(repo)
    if table is None:
        return "300 kb/d is an example. This dataset has no refinery list to compare it with."
    size = table.loc[table["padd"] == "P3", "cdu_operable_bcd"].dropna() / 1000
    near = size.between(250, 350).sum()
    return f"300 kb/d is an example. {near} of the Gulf Coast's {(size > 0).sum()} refineries have a crude capacity between 250 and 350 kb/d."


def _summer_rises(repo: Repo) -> str:
    """Largest rises in summer demand from one year to the next, leaving out the pandemic and the rebound after it."""
    demand = B.get_balance(repo, "GASOLINE", "P1", "M").values["product_supplied"].dropna()
    summer = demand[demand.index.month.isin([6, 7, 8])]
    whole = summer.groupby(summer.index.year).agg(["mean", "count"])
    average = whole["mean"][(whole["count"] == 3) & (whole.index >= 2010)]
    rise = (100 * average.pct_change())[lambda s: ~s.index.isin({d.year + k for d in PANDEMIC for k in (0, 1)})].dropna()
    if rise.empty or rise.max() <= 0:
        return "The size is BARREL's example."
    return f"The largest rise in East Coast summer demand from one year to the next since 2010 was {rise.max():.1f}%, in {rise.idxmax()}. This leaves out the pandemic years."


def _storms(repo: Repo, base: Baseline, storm: Hurricane) -> str:
    first, days = base.dates.get_loc(pd.Timestamp(storm.start)), storm.days + storm.recovery_days
    runs = base.flow("refinery_inputs", min(first + days, MAX_DAYS))[first:, R["P3"], P["CRUDE"]].mean()
    full = storm.days + float(((1 - np.arange(1, storm.recovery_days + 1) / (storm.recovery_days + 1)) ** 2).sum())         # days at full size that lose as much
    this = f"This storm takes away about {storm.refining_pct / 100 * runs * full / 1000:.0f} MMbbl."
    history = E.storm_history(repo)
    if history is None:
        return f"The sizes are BARREL's example. This dataset shows too few past storms to compare them with. {this}"
    lost = sorted(history.lost.values())
    return f"In {len(lost)} past storm episodes, Gulf Coast refineries ran {lost[0]:.0f} to {lost[-1]:.0f} MMbbl less crude over the next eight weeks than is usual for the season. The median is {np.median(lost):.0f} MMbbl. {this}"


def _cold_spells(repo: Repo, days: int = 10, degrees: float = 10.0) -> str:
    """How often the East Coast was this cold for this long."""
    table = E._degree_days(repo)
    if table is None:
        return "The size is BARREL's example. The weather table is not in this dataset."
    d = table[(table["region"] == "P1") & (table["period"] >= "2010-01-01")].set_index("period").sort_index()
    extra = (d["hdd"] - d["hdd_normal"]).rolling(days).mean().dropna()
    if extra.empty:
        return "The size is BARREL's example. The weather table does not reach far enough back."
    worst, spells, rest = extra.max(), 0, extra
    while len(rest) and rest.max() >= degrees:              # spells at least a month apart count separately
        at = rest.idxmax()
        spells, rest = spells + 1, rest[abs(rest.index - at) > pd.Timedelta(days=30)]
    seen = f"The East Coast had {spells} spells this cold since 2010." if spells > 1 else "The East Coast had one spell this cold since 2010." if spells else "No spell since 2010 was this cold."
    return f"{seen} The coldest {days} days ended on {plain_date(extra.idxmax())}, {worst:.0f}°F colder than normal."


def _export_jumps(repo: Repo) -> str:
    exports = B.get_balance(repo, "DISTILLATE", "P3", "M").values["exports"].dropna()
    rise = exports.diff().tail(60).dropna()
    if rise.empty:
        return "The size is BARREL's example."
    often, change = int((rise >= 200).sum()), exports[exports.index >= "2010-01-01"].diff()
    jumps = [i for i in np.flatnonzero(change >= 200) if i + 1 < len(change)]
    stayed = sum(change.iloc[i] + change.iloc[i + 1] > 0 for i in jumps)
    after = f" After {stayed} of {len(jumps)} such rises since 2010, exports were still higher a month later than before the rise, so BARREL does not expect them to fall below the baseline afterwards." if len(jumps) >= 3 and stayed > 0.7 * len(jumps) else ""
    return f"In the last five years, monthly exports {'never rose by 200 kb/d or more' if not often else f'rose by 200 kb/d or more {often} times' if often > 1 else 'rose by 200 kb/d or more once'} from one month to the next. The largest rise was {rise.max():,.0f} kb/d, in {rise.idxmax():%B %Y}.{after}"
