"""What the map draws: tank gauges with a fixed range, history for playback, and stocks by state.

A gauge compares a region's stocks with that region's own ten-year range, so a small region
and a large one read the same way. The server works out every level; the map only draws it.
Nothing here is finer than the region EIA reports.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..connectors.refineries import STATES
from ..core.calendar import EASTERN
from ..core.taxonomy import PRODUCTS, REGIONS, DataClass
from ..store.repo import Repo
from . import flow_data as F
from . import flows
from .balances import _GAS, Balance, get_balance, inventory_key, supported
from .seasonality import Spec, seasonal_table

RANGE_YEARS = 10
MISSING_AFTER = pd.Timedelta(weeks=3)       # a series that stopped is shown as "no data", never as its last value
SUB_PADDS = ("P1A", "P1B", "P1C")
REFINING = ("P1", "P2", "P3", "P4", "P5")
HUBS = {"CUSHING": ("Cushing, Oklahoma", "W.stocks_commercial.CRUDE.CUSHING"),
        "SPR": ("Strategic Petroleum Reserve", "W.stocks_spr.CRUDE.US")}


def gauge_keys(repo: Repo, product: str) -> list[tuple[str, str, str, str]]:
    """Kind, id, name and series of every gauge: the finest regions EIA reports, then storage hubs for crude."""
    def has(region: str) -> bool:
        return not repo.get(inventory_key(product, region)).empty

    east = SUB_PADDS if all(has(r) for r in SUB_PADDS) else ("P1",)
    rows = [("region", r, REGIONS[r].name, inventory_key(product, r)) for r in (*east, "P2", "P3", "P4", "P5") if has(r)]
    if product == "CRUDE":
        rows += [("hub", id, name, key) for id, (name, key) in HUBS.items() if not repo.get(key).empty]
    return rows


def days_line(repo: Repo, product: str, region: str) -> tuple[Balance, str] | None:
    """The weekly line that says how long a gauge's stocks last. All outflow counts, or only local use where EIA publishes no more.

    A part of the East Coast has no balance of its own, so its gauge takes the line of PADD 1.
    """
    place = REGIONS[region].parent if region in SUB_PADDS else region
    if not supported(product, place, "W"):
        return None
    b = get_balance(repo, product, place, "W")
    row = next((r for r in ("days_cover", "days_supply") if r in b.values and b.values[r].notna().any()), None)
    return (b, row) if row else None


def week_of(repo: Repo, at: str | None) -> pd.Timestamp:
    """The latest published week, or the last one on or before ``at``."""
    latest = repo.latest_period("W")
    if at is None:
        return latest
    day = F.parse_day(at)
    return min(latest, day - pd.Timedelta(days=(day.weekday() - 4) % 7))


def place_in(values: pd.Series | float | None, low: float, high: float):
    """Position between ``low`` (0) and ``high`` (1)."""
    if values is None or not high > low:
        return None
    return (values - low) / (high - low)


def ten_year_range(s: pd.Series, week: pd.Timestamp) -> tuple[float, float]:
    window = s[(s.index > week - pd.DateOffset(years=RANGE_YEARS)) & (s.index <= week)]
    return (float(window.min()), float(window.max())) if len(window) else (np.nan, np.nan)


def playback(repo: Repo, product: str, start: str, end: str | None = None) -> dict:
    """Weekly stocks and refinery runs, and monthly movements, on scales that stay the same from first to last frame."""
    last, first = week_of(repo, end), week_of(repo, start)
    if first >= last:
        raise ValueError("The start of playback must be earlier than its end.")
    weeks = pd.date_range(first, last, freq="7D")
    rows = []
    for kind, id, name, key in gauge_keys(repo, product):
        s = repo.get(key, end=last)
        low, high = ten_year_range(s, last)
        shown = s[s.index >= first]
        if shown.empty or np.isnan(low):
            continue
        low, high = min(low, float(shown.min())), max(high, float(shown.max()))
        table = seasonal_table(s, "W", Spec()).reindex(weeks)
        rows.append({"id": id, "name": name, "kind": kind, "key": key, "low": low, "high": high,
                     "values": _list(s.reindex(weeks)), "fill": _list(place_in(s.reindex(weeks), low, high)),
                     "average_fill": _list(place_in(table["avg"], low, high)), "deviation_pct": _list(table["deviation_pct"])})
    if not rows:
        raise LookupError(f"EIA does not publish weekly regional stocks of {PRODUCTS[product].name.lower()} for these dates.")

    runs = [{"id": r, "name": REGIONS[r].name, "key": key, "values": _list(repo.get(key).reindex(weeks))}
            for r in REFINING if not repo.get(key := f"W.utilization.CRUDE.{r}").empty]
    months, edges = _movements(repo, product, first, last)
    return {"product": product, "unit": "MMbbl", "flow_unit": F.UNIT, "range_years": RANGE_YEARS, "dates": [F.iso(w) for w in weeks], "stocks": rows, "utilization": runs,
            "months": [F.iso(m) for m in months], "month_of_week": _month_index(weeks, months), "movements": edges}


def _movements(repo: Repo, product: str, first: pd.Timestamp, last: pd.Timestamp) -> tuple[pd.DatetimeIndex, list[dict]]:
    """Monthly volumes on every route that EIA reports, trade grouped by world region."""
    try:
        g = F.grid(repo, product)
        newest = min(F.month_of(repo, None, g), last + pd.offsets.MonthEnd(0))
    except LookupError:
        return pd.DatetimeIndex([]), []
    keep = (g.index >= first + pd.offsets.MonthEnd(0)) & (g.index <= newest)
    months, chosen, out = g.index[keep], flows.select(g), []
    for edge, column in zip(chosen.edges, chosen.columns):
        shown = np.where(np.isfinite(column[keep]), column[keep], np.nan)
        peak = np.nanmax(shown) if np.isfinite(shown).any() else 0
        if peak <= 0:
            continue
        out.append({"id": edge.id, "kind": edge.kind, "origin": edge.origin, "destination": edge.destination, "origin_name": flows.end_name(edge, edge.origin),
                    "destination_name": flows.end_name(edge, edge.destination), "data_class": edge.data_class, "peak": float(peak), "values": _list(pd.Series(shown))})
    return months, sorted(out, key=lambda e: -e["peak"])


STATE_NAMES = {code: name for name, (code, _) in STATES.items()}
STATE_NOTE = "Stocks at refineries, terminals and gas plants at the end of the month. Oil in pipelines is left out, so the states add up to less than the stocks of a region."


def _in_states(product: str) -> tuple[str, ...]:
    """The products that EIA lists by state in place of this one. It gives gasoline in two parts."""
    return _GAS if product == "GASOLINE" else (product,)


def has_states(repo: Repo, product: str) -> bool:
    return any(repo.has(f"M.stocks_terminal.{p}.US") for p in _in_states(product))


def state_stocks(repo: Repo, product: str) -> dict[str, tuple[pd.Series, tuple[str, ...]]]:
    """Month-end stocks of the country ("US") and of each state, with the series behind them. EIA publishes these for a few products only.

    BARREL adds the two parts of gasoline, from the first month in which EIA lists both. Before that, finished gasoline alone would pass for all of it.
    From then on, a part that EIA leaves blank is none in that state: the states it lists add up to its national figure.
    """
    national = [repo.get(f"M.stocks_terminal.{p}.US") for p in _in_states(product)]
    if all(s.empty for s in national):
        raise LookupError(f"EIA publishes no stocks of {F.text_name(product)} by state. It does for distillate, gasoline and residual fuel oil.")
    if any(s.empty for s in national):                          # a view from before 2005
        return {}
    first, out = max(s.index[0] for s in national), {}
    for place, region in [("US", "US"), *((code, f"S{code}") for code in STATE_NAMES)]:
        parts = {k: s for p in _in_states(product) if len(s := repo.get(k := f"M.stocks_terminal.{p}.{region}"))}
        if parts:
            out[place] = (pd.concat(list(parts.values()), axis=1).sum(axis=1, min_count=1).loc[first:], tuple(parts))
    return out


DEMAND_NOTE = ("EIA estimates demand by state once a year. It shares the country's product supplied between the states, and counts fuel in the state where it was sold or loaded. "
               "So the states of a region do not add up to the monthly implied demand of that region.")


def state_demand(repo: Repo, product: str, at: str | None = None) -> tuple[int, list[dict]]:
    """What each state used, in kb/d, in the year on screen or in the last one that EIA has published. Largest first, with its share of the country."""
    table = repo.table("state_demand")
    table = table[(table["product"] == product) & (table["sector"] == "TOTAL")]
    if at:
        table = table[table["year"] <= pd.Timestamp(at).year]
    if table.empty:
        raise LookupError(f"EIA has no demand by state for {F.text_name(product)}" + (f" up to {pd.Timestamp(at).year}." if at else "."))
    year = int(table["year"].max())
    own = table[table["year"] == year].sort_values(["kbd", "state"], ascending=[False, True])
    total = float(own["kbd"].sum())
    return year, [{"id": r.state, "kbd": float(r.kbd), "share_pct": 100 * float(r.kbd) / total, "series": r.source_series_id} for r in own.itertuples()]


def _month_index(weeks: pd.DatetimeIndex, months: pd.DatetimeIndex) -> list[int | None]:
    """For each week, the position of its month in ``months``, or None where EIA has not published that month."""
    where = {(m.year, m.month): i for i, m in enumerate(months)}
    return [where.get((w.year, w.month)) for w in weeks]


def _list(s: pd.Series | None) -> list[float | None]:
    return [] if s is None else [None if pd.isna(x) else round(float(x), 4) for x in s]


# ---------------------------------------------------------------------------
# Plants and oil fields
# ---------------------------------------------------------------------------
UNITS = {"vacuum_bsd": "vacuum", "fcc_bsd": "catalytic_cracking", "coker_bsd": "coking", "visbreaker_bsd": "visbreaking", "hydrocracker_bsd": "hydrocracking",
         "hydrotreater_bsd": "desulfurization", "reformer_bsd": "reforming", "alkylation_bsd": "alkylation", "isomerization_bsd": "isomerization",
         "aromatics_bsd": "aromatics", "asphalt_bsd": "asphalt", "lubricants_bsd": "lubricants"}
# EIA's own monthly estimates of crude output, in million barrels a day.
BASINS = {"PERMIAN": ("Permian", "COPRPM"), "BAKKEN": ("Bakken", "COPRBK"), "EAGLE_FORD": ("Eagle Ford", "COPREF"), "APPALACHIA": ("Appalachia", "COPRAP"),
          "HAYNESVILLE": ("Haynesville", "COPRHA"), "OTHER_LOWER_48": ("Other lower 48 states", "COPRR48"), "GULF": ("Federal Gulf of America", "PAPRPGLF"),
          "ALASKA": ("Alaska", "PAPRPAK")}


def refineries(repo: Repo) -> list[dict]:
    """Every refinery in EIA's capacity report with the process units it reports, largest first.

    ``eia_class`` is EIA's label on the day of its list. It says nothing about today, so it must never stand as a status.
    """
    rows = []
    for r in repo.table("refineries").sort_values(["cdu_operable_bcd", "refinery_id"], ascending=[False, True]).itertuples():
        units = {name: float(v) for column, name in UNITS.items() if (v := getattr(r, column)) > 0}
        rows.append({"id": r.refinery_id, "name": r.name, "operator": r.operator, "site": r.site, "state": r.state, "region": r.padd, "district": r.district, "lon": float(r.lon), "lat": float(r.lat),
                     "capacity_bcd": float(r.cdu_operable_bcd), "idle_bcd": float(r.cdu_idle_bcd), "eia_class": r.operating_classification, "units_bsd": units,
                     "hydrogen_mmcfd": _positive(r.hydrogen_mmcfd), "sulfur_std": _positive(r.sulfur_std),
                     "capacity_date": F.iso(r.capacity_date), "released": F.iso(r.released)})
    return rows


def _positive(x) -> float | None:
    return float(x) if pd.notna(x) and x > 0 else None


def _is_later(repo: Repo, released: pd.Timestamp) -> bool:
    """True when a past view shows an edition from after its date. BARREL holds one edition of each list, so the answer must say so."""
    return repo.as_of is not None and pd.Timestamp(released) > pd.Timestamp(repo.as_of).tz_convert(EASTERN).tz_localize(None)


def _day(d: pd.Timestamp) -> str:
    return f"{d.day} {d:%B %Y}"


def refineries_note(repo: Repo) -> str | None:
    table = repo.table("refineries")
    capacity, released = table.capacity_date.max(), table.released.max()
    return (f"This list shows capacity on {_day(capacity)}. EIA published it on {_day(released)}, after the date you chose. BARREL has no earlier edition."
            if _is_later(repo, released) else None)


def basins(repo: Repo, at: str | None = None) -> dict:
    """Crude output by producing area for the last month before EIA's outlook turns into a forecast."""
    codes = {f"STEO.{code}.M": id for id, (_, code) in BASINS.items()}
    info = repo.table("steo_series").set_index("series_id")
    released = pd.Timestamp(info.loc[next(iter(codes)), "last_updated"])
    obs = repo.table("steo_obs", source_series_id=codes)
    if obs.empty:
        raise LookupError("EIA had no estimate of crude output by area on this date.")
    month = min(pd.Timestamp(released.date()).to_period("M") - 1, obs.period.max().to_period("M"))      # a past view holds no later month
    if at is not None:
        month = min(month, F.parse_day(at).to_period("M"))
    obs, end = obs[obs.period.dt.to_period("M") == month], month.end_time.normalize()
    values = {codes[s]: float(v) * 1000 for s, v in zip(obs.source_series_id, obs.value) if pd.notna(v)}
    later = _is_later(repo, released.tz_convert(EASTERN).tz_localize(None))
    note = f"These are the figures for {end:%B %Y} in EIA's outlook of {_day(released)}. BARREL has no earlier edition, so they include EIA's later corrections." if later else None
    return {"month": F.iso(end), "released": F.iso(released), "unit": "kb/d", "note": note,
            "basins": [{"id": id, "name": name, "output": values.get(id), "series": f"STEO.{code}.M"} for id, (name, code) in BASINS.items()]}
