"""Where a number came from.

Every number the API returns carries a short reference, and this module expands it:

    series:W.stocks_end.DISTILLATE.P1@2026-12-18
    balance:M.GASOLINE.P1.refinery_production@2026-09-30
    balance:M.GASOLINE.P1.refinery_production@2026-09-30~avg

The part after ``~`` names a comparison column: previous, change, year_ago, yoy, avg or vs_avg.

References that start with ``forecast:``, ``nowcast:`` or ``score:`` stand for figures that a model or
a formula produced. ``lineage_models`` expands those.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import get_settings
from ..core.calendar import EASTERN, release_for, schedule_of
from ..core.taxonomy import CLASS_DESCRIPTIONS, COMPONENTS, PRODUCTS, REGIONS, SUPPLIERS, DataClass, product_name, region_name
from ..store.edition import no_series
from ..store.repo import Repo
from . import balances as B
from . import signal_features as F
from . import sources as register
from .quality import figures_seen
from .seasonality import snapshot

COLUMNS = {
    "previous": "Value for the previous period",
    "change": "Current period minus the previous period",
    "year_ago": "Value for the same period a year earlier",
    "yoy": "Current period minus the same period a year earlier",
    "avg": "Mean of the same calendar position in each of the previous five years",
    "vs_avg": "Current period minus the five-year average",
}
_REF = re.compile(r"^(series|balance|forecast|nowcast|score):(.+)@(\d{4}-\d{2}-\d{2})(?:~(\w+))?$")
FLAGS = {"W": "Withheld by EIA to protect company data", "NA": "Not available from EIA", "--": "Not applicable", "-": "No data reported"}


def series_ref(key: str, period) -> str:
    return f"series:{key}@{pd.Timestamp(period):%Y-%m-%d}"


def balance_ref(b: B.Balance, row_id: str, period, column: str | None = None) -> str:
    return f"balance:{b.freq}.{b.product}.{b.region}.{row_id}@{pd.Timestamp(period):%Y-%m-%d}" + (f"~{column}" if column else "")


def forecast_ref(key: str, week, horizon: int) -> str:
    """A weekly forecast for ``week``, made ``horizon`` weeks before."""
    return f"forecast:{key}@{pd.Timestamp(week):%Y-%m-%d}~{horizon}w"


def month_ref(product: str, region: str, row_id: str, month, origin) -> str:
    """One month of the forward balance, made from the weekly report of ``origin``."""
    return f"forecast:M.{product}.{region}.{row_id}@{pd.Timestamp(month):%Y-%m-%d}~{pd.Timestamp(origin):%Y%m%d}"


def nowcast_ref(key: str, week) -> str:
    return f"nowcast:{key}@{pd.Timestamp(week):%Y-%m-%d}"


def score_ref(product: str, region: str, week, weights: list[float] | None = None) -> str:
    """A tightness score. ``weights`` are shares in the order of the score's parts, and are left out for the usual ones."""
    mix = "" if weights is None else "." + "-".join(f"{10_000 * w:.0f}" for w in weights)
    return f"score:tightness.{product}.{region}{mix}@{pd.Timestamp(week):%Y-%m-%d}"


def explain(repo: Repo, ref: str, vintages: Path | None = None) -> dict:
    """Full provenance for one number. ``vintages`` is the folder with earlier copies of the weekly data, to show what EIA has changed since."""
    m = _REF.match(ref)
    if not m:
        raise ValueError("This reference is not valid.")
    kind, body, period, column = m[1], m[2], pd.Timestamp(m[3]), m[4]
    if kind in {"forecast", "nowcast", "score"}:
        from . import lineage_models            # it needs the models, and they need this module
        out = lineage_models.explain(repo, kind, body, period, column)
    elif column and column not in COLUMNS:
        raise ValueError(f"Unknown comparison column: {column}.")
    else:
        out = (_series if kind == "series" else _balance)(repo, body, period, column)
    for term in out["terms"]:
        term["revisions"] = figures_seen(vintages, term["key"], pd.Timestamp(term["period"]), repo.as_of) if vintages else []
    return out


#: Names for movements and trade. They are not lines of the balance, so the list of components does not have them.
_MOVES = {"move_all": "Movement between regions", "move_pipeline": "Movement by pipeline", "move_marine": "Movement by tanker and barge", "move_rail": "Movement by rail",
          "imports_from": "Imports", "exports_to": "Exports"}


def _other_end(component: str, partner: str | None) -> str | None:
    """The region or country at the other end, with its direction: "from Gulf Coast (PADD 3)", "to Mexico"."""
    if not partner or component not in _MOVES:
        return partner or None
    return f"{'to' if component == 'exports_to' else 'from'} {region_name(partner) if partner in REGIONS else partner}"


def _observation(repo: Repo, key: str, period: pd.Timestamp, sign: int = 1) -> dict:
    info = repo.info(key)
    if info is None:
        raise no_series(repo, key)
    native = repo.get(key, native=True, start=period, end=period)
    value = repo.get(key, start=period, end=period)
    schedule, missing = schedule_of(key), value.empty
    release = release_for(schedule, period.date())
    return {
        "key": key, "sign": sign, "name": info.source_name, "component": _MOVES.get(info.component) or (COMPONENTS[info.component].name if info.component in COMPONENTS else info.component),
        "product": product_name(info.product), "region": region_name(info.region), "partner": _other_end(info.component, info.partner),
        "publisher": ("U.S. Energy Information Administration" if info.source == "EIA" else info.source) + (f", from {SUPPLIERS[info.component]}" if info.component in SUPPLIERS else ""),
        "source_series_id": info.source_series_id, "url": _url(info.source_series_id), "period": f"{period:%Y-%m-%d}",
        "published_value": None if native.empty else float(native.iloc[0]), "published_unit": info.unit_native,
        "value": None if missing else float(value.iloc[0]), "unit": info.unit,
        "missing_reason": None if not missing else _not_yet(repo, schedule, period) or FLAGS.get(repo.flag(key, period) or "", "EIA did not report a value for this period"),
        "released_at": release.at.isoformat(), "release_basis": release.basis, "source_updated": info.source_updated,
        "conversion": _conversion(info.unit_native, info.unit, info.freq, period),
    }


def _now(repo: Repo) -> datetime:
    """The moment of the view."""
    return repo.as_of or datetime.now(timezone.utc)


def _not_yet(repo: Repo, freq: str, period: pd.Timestamp) -> str | None:
    """Says that a figure was still to come at the moment of the view, and when it came. None if it was out."""
    now, released = _now(repo).astimezone(EASTERN), release_for(freq, period.date()).at.astimezone(EASTERN)
    if released <= now:
        return None
    clock = ", %H:%M Eastern" if released.date() == now.date() else ""
    say = lambda t: f"{t.day} {t.strftime('%B %Y' + clock)}"
    return f"Not published yet on {say(now)}. The release date {'was' if released <= datetime.now(timezone.utc) else 'is'} {say(released)}"


def _conversion(native: str, unit: str, freq: str, period: pd.Timestamp) -> str:
    if native == unit:
        return "None. The value is shown as published."
    if native == "kb" and unit == "MMbbl":
        return "Thousand barrels divided by 1,000."
    if native == "kb" and unit == "kb/d":
        days = period.days_in_month if freq == "M" else 7
        return f"Thousand barrels divided by the {days} days in the period."
    return f"Converted from {native} to {unit}."


def _url(series_id: str) -> str:
    """Public EIA page for a petroleum series, for example hist/LeafHandler.ashx?n=PET&s=WDISTP11&f=W."""
    parts = series_id.split(".")
    if len(parts) == 3 and parts[0] == "PET":
        return f"https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s={parts[1]}&f={parts[2]}"
    if parts[0] == "STEO":
        return "https://www.eia.gov/outlooks/steo/"
    return "https://www.eia.gov/petroleum/data.php"


def _retrieved(repo: Repo, freq: str, period: pd.Timestamp) -> dict:
    report = repo.store.report(repo.version)
    source = report.get("sources", {}).get("eia_bulk/PET.zip", {})
    api = report.get("api_weeks")
    if api and freq == "W" and period >= pd.Timestamp(api["from"]):
        return {"dataset_version": repo.version, "retrieved_at": api["retrieved_at"], "file": api["url"], "stale": False}
    return {"dataset_version": repo.version, "retrieved_at": source.get("fetched_at") or source.get("retrieved_at"), "file": source.get("url"),
            "stale": "eia_bulk/PET.zip" in register.missed(get_settings(), report)}


def _freshness(repo: Repo, freq: str, period: pd.Timestamp, latest: pd.Timestamp | None) -> str:
    """How new a figure is at the moment of the view. ``latest`` is the last period that was public then."""
    if _not_yet(repo, freq, period):
        return "unpublished"
    if latest is not None and period < latest:
        return "historical"
    age = (_now(repo) - release_for(freq, period.date()).at).days
    if age <= {"D": 5, "W": 9, "M": 40, "PMM": 40}.get(freq, 400):
        return "current"
    newest = repo.latest_period("M" if freq == "PMM" else freq)
    return "ended" if period < newest - pd.DateOffset(years=1) else "ageing"      # oil futures, for example: EIA stopped them in April 2024


def _outlook(repo: Repo, key: str, period: pd.Timestamp) -> dict:
    """A monthly figure of EIA's Short-Term Energy Outlook, such as a wholesale average that stands in for a spot price."""
    from . import outlook_prices as O

    a = next((x for x in (*O.AVERAGES.values(), *O.FORECAST_ONLY.values()) if x.key == key), None)
    issued, value = O.issued(repo), None if a is None else O.series(repo, a.id).get(period)
    if a is None or issued is None:
        raise LookupError(f"No series called {key}.")
    cls = DataClass.UNAVAILABLE if value is None else O.class_of(repo, a.id, period)
    report = repo.store.report(repo.version)
    sources = report.get("sources", {}).get("eia_bulk/STEO.zip", {})
    came = issued.tz_localize(EASTERN).isoformat()
    figure = None if value is None else float(value)
    why = O.ONLY_FORECAST if a.id in O.FORECAST_ONLY and period < issued.to_period("M").start_time else "EIA's outlook has no figure for this month."
    term = {
        "key": key, "sign": 1, "name": a.name, "component": "Price, US monthly average", "product": product_name(a.product), "region": region_name("US"), "partner": None,
        "publisher": "U.S. Energy Information Administration, Short-Term Energy Outlook", "source_series_id": key, "url": _url(key), "period": f"{period:%Y-%m-%d}",
        "published_value": figure, "published_unit": a.unit, "value": figure, "unit": a.unit, "missing_reason": None if value is not None else why,
        "released_at": came, "release_basis": "confirmed", "source_updated": came, "conversion": _conversion(a.unit, a.unit, "M", period),
    }
    newest = O.series(repo, a.id).index
    return {
        "title": f"{a.name}, {period:%B %Y}", "value": figure, "unit": a.unit, "class": cls.value, "class_meaning": CLASS_DESCRIPTIONS[cls], "period": f"{period:%Y-%m-%d}", "freq": "M", "formula": None,
        "terms": [term], "note": f"{a.note} {O.LIMIT}", "released_at": came, "release_basis": "confirmed", "freshness": "historical" if len(newest) and period < O.month_now(repo) - pd.offsets.MonthEnd(1) else "current",
        "dataset_version": repo.version, "retrieved_at": sources.get("fetched_at") or sources.get("retrieved_at"), "file": sources.get("url"), "stale": "eia_bulk/STEO.zip" in register.missed(get_settings(), report),
    }


def _series(repo: Repo, key: str, period: pd.Timestamp, column: str | None = None) -> dict:
    if key.startswith("STEO."):
        return _outlook(repo, key, period)
    o, public = _observation(repo, key, period), repo.get(key, dropna=False).index
    freq = key[0]
    cls = DataClass.UNAVAILABLE if o["value"] is None else DataClass.REPORTED
    waits = o["value"] is None and _not_yet(repo, schedule_of(key), period)
    value, comparison, note = o["value"], None, COMPONENTS[key.split(".")[1]].note if key.split(".")[1] in COMPONENTS else ""
    if column and value is not None:
        value, comparison, extra = _compared(repo.get(key, end=period), key, period, column)
        cls, note = DataClass.UNAVAILABLE if value is None else DataClass.DERIVED, " ".join(filter(None, (extra, note)))
    return {
        "title": o["name"], "value": value, "unit": o["unit"], "class": cls.value, "class_meaning": "Not published yet." if waits else CLASS_DESCRIPTIONS[cls],
        "period": f"{period:%Y-%m-%d}", "freq": freq, "formula": None, "terms": [o], "comparison": comparison, "note": note,
        "released_at": o["released_at"], "release_basis": o["release_basis"], "freshness": _freshness(repo, schedule_of(key), period, public[-1] if len(public) else None), **_retrieved(repo, freq, period),
    }


def _compared(s: pd.Series, key: str, period: pd.Timestamp, column: str) -> tuple[float | None, dict, str | None]:
    """One comparison column of a published series, with the years behind an average. The rules are those of ``snapshot``, which every list of stocks uses."""
    if key[0] not in "MW":
        raise ValueError("Only weekly and monthly figures are compared with other periods here.")
    stats, history = snapshot(s, key[0], period), B.seasonal_history(s, key[0], period)
    if stats["yoy"] is not None:
        stats["year_ago"] = stats["value"] - stats["yoy"]
    stats["vs_avg"] = stats["deviation"]
    out = {"column": column, "meaning": COLUMNS[column], "current": stats["value"]}
    if column not in {"avg", "vs_avg"}:
        return stats.get(column), out, None
    out["history"] = [{"year": int(y), "value": float(x)} for y, x in history.items()]
    return stats[column], out, None if stats["avg"] is None else B.average_note([key], period, s.first_valid_index())


def _balance(repo: Repo, body: str, period: pd.Timestamp, column: str | None) -> dict:
    freq, product, region, row_id = body.split(".", 3)
    b = B.get_balance(repo, product, region, freq)
    row = b.row(row_id)
    if period not in b.values.index:
        later = _not_yet(repo, freq, period)
        raise LookupError(f"{later}." if later else f"No {PRODUCTS[product].in_text} balance for {period:%Y-%m-%d}.")
    raw = b.values.loc[period, row_id]
    value, inputs = (None if pd.isna(raw) else float(raw)), []
    formula = row.formula or None
    if row.terms and len(row.terms) > 1:
        formula = " ".join(f"{'+' if t.sign > 0 else '−'} {COMPONENTS[t.component].name.lower()} of {PRODUCTS[t.product].in_text}" for t in row.terms).lstrip("+ ")
    if not row.terms:
        inputs = _weekly_days(repo, b, row, period) if freq == "W" and row_id in {"days_supply", "days_cover"} else _inputs(b, row, period)
    if row_id == "stocks_begin":
        at = b.values.index.get_loc(period)
        terms = [_observation(repo, B._stock_key(product, region, freq), b.values.index[at - 1])] if at else []
    elif row_id in {"days_supply", "days_cover"} and product == "CRUDE":
        terms = [_observation(repo, B.cover_key(product, region, freq), period)]           # no line of the balance shows commercial stocks alone
    else:
        terms = [_observation(repo, f"{freq}.{t.component}.{t.product}.{region}", period, t.sign) for t in row.terms if repo.info(f"{freq}.{t.component}.{t.product}.{region}")]
    cls = DataClass.UNAVAILABLE if value is None else row.data_class
    comparison, note = None, row.note
    if column:
        stats = B.summarise(b, period)[row_id]
        value, cls = stats[column], (DataClass.DERIVED if stats[column] is not None else DataClass.UNAVAILABLE)
        comparison = {"column": column, "meaning": COLUMNS[column], "current": stats["current"]}
        if column in {"avg", "vs_avg"}:
            comparison["history"] = [{"year": int(y), "value": float(x)} for y, x in B.seasonal_history(b.values[row_id], freq, period).items()]
            note = " ".join(filter(None, (stats["avg_note"], note)))
    release = release_for(freq, period.date())
    return {
        "title": f"{row.label}, {PRODUCTS[product].in_text}, {REGIONS[region].name}", "value": value, "unit": b.unit(row_id), "class": cls.value,
        "class_meaning": CLASS_DESCRIPTIONS[cls], "period": f"{period:%Y-%m-%d}", "freq": freq, "formula": formula, "terms": terms, "inputs": inputs,
        "comparison": comparison, "note": note, "status": str(b.status.loc[period, row_id]), "released_at": release.at.isoformat(), "release_basis": release.basis,
        "freshness": _freshness(repo, freq, period, b.values.index[-1]), **_retrieved(repo, freq, period),
    }


def _inputs(b: B.Balance, row: B.Row, period: pd.Timestamp) -> list[dict]:
    """Balance lines a computed row is built from."""
    signed, lines = [r for r in b.rows if r.sign], {r.id: r for r in b.rows}
    def these(*ids: str) -> list[B.Row]:
        """Only the lines this balance has. A weekly balance for a region has no demand, for example."""
        return [lines[i] for i in ids if i in lines]
    chosen = {
        "total_supply": [r for r in signed if r.sign > 0], "total_disposition": [r for r in signed if r.sign < 0],
        "residual": these("total_supply", "total_disposition", "stock_change"),
        "stock_change": these("stocks_begin", "stocks_end"),
        "days_supply": these(*(() if b.product == "CRUDE" else ("stocks_end",)), B.cover_demand(b.product)),
        "days_cover": these(*(() if b.product == "CRUDE" else ("stocks_end",)), "total_disposition", *(("refinery_inputs",) if b.product == "TOTAL" else ()), "shipments"),
    }.get(row.id, [r for r in signed if r.id != row.id] + these("stock_change") if row.id.startswith("implied") else [])
    return [_shown(b, r, period) for r in chosen]


def _shown(b: B.Balance, r: B.Row, period: pd.Timestamp) -> dict:
    """A line of the balance as an input, with a link to its own trace."""
    x = b.values.loc[period, r.id]
    return {"id": r.id, "label": r.label, "value": None if pd.isna(x) else float(x), "unit": b.unit(r.id), "class": r.data_class.value, "ref": balance_ref(b, r.id, period)}


def _weekly_days(repo: Repo, b: B.Balance, row: B.Row, period: pd.Timestamp) -> list[dict]:
    """What a weekly measure of days is built from. It divides stocks by a four-week average, so each of the four weeks is listed."""
    line = b.row("total_disposition" if row.id == "days_cover" else B.cover_demand(b.product))
    at = b.values.index.get_loc(period)
    weeks = b.values[line.id].iloc[max(at - 3, 0): at + 1]
    used = F.lines(repo, b.product, b.region)["outflow"].reindex(weeks.index) if row.id == "days_cover" else weeks
    out = [] if b.product == "CRUDE" else [_shown(b, b.row("stocks_end"), period)]
    for week, x in used.items():
        same = bool(np.isclose(x, weeks[week], equal_nan=True))         # before June 2010 EIA had no weekly exports, and the outflow is what supply and stocks leave
        out.append({**_shown(b, line, week), "id": f"{line.id}@{week:%Y-%m-%d}", "label": f"{line.label if same or pd.isna(x) else 'Supply less stock change'}, week ending {F.day(week)}",
                    "value": None if pd.isna(x) else float(x), **({} if same else {"class": DataClass.DERIVED.value, "ref": None})})
    average = lambda id_, label, x: {"id": id_, "label": label, "value": None if pd.isna(x) else float(x), "unit": "kb/d", "class": DataClass.DERIVED.value, "ref": None}
    out.append(average("average", "Average of these four weeks", used.mean() if len(used) == 4 and used.notna().all() else None))
    if row.id == "days_cover" and row.estimated:
        out.append(average("receipts", f"Receipts from other PADDs, average of {_receipt_months(repo, b.product, b.region, period)}", F.receipts_12m(repo, b.product, b.region).get(period)))
    return out


def _receipt_months(repo: Repo, product: str, region: str, week: pd.Timestamp) -> str:
    """The 12 months behind the average receipts of a week: the latest that EIA had published when that week's report came out."""
    months = repo.series("M", "receipts", "GASOLINE_FIN" if product == "GASOLINE" else product, region).dropna().index
    known = [m for m in months[months < week][-18:] if release_for("M", m.date()).at <= release_for("W", week.date()).at]
    return f"{known[-12]:%B %Y} to {known[-1]:%B %Y}" if len(known) >= 12 else "the latest 12 published months"
