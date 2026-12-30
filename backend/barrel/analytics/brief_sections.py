"""Parts of the morning brief that sit beside the ranked list of weekly changes.

* the inventories that are furthest from normal,
* movements between regions and trade by country, from the monthly report,
* reports that are due.

Each part uses the same measure as the main list: the share of earlier weeks or months that
were at least this unusual.
"""

from __future__ import annotations

from datetime import datetime, timezone

import numpy as np
import pandas as pd

from ..core.calendar import BASIS, EASTERN, release_for
from ..core.taxonomy import PRODUCTS, REGIONS, DataClass
from ..store.repo import Repo
from . import brief_measures as M
from . import brief_text as X
from .brief_lines import line
from .lineage import series_ref

COMMON = 40.0                   # percent of weeks. Anything seen more often than this is ordinary
LEVEL_FLOOR = 5.0               # percent from the five-year average. A smaller gap is not a deviation worth a line
MOVE_FLOOR = 25.0               # kb/d from the five-year average for the month
MOVE_MONTHS = 120               # months that a movement is ranked against
MOVE_PRODUCTS = ("DISTILLATE", "GASOLINE", "JET", "CRUDE")
MONTHLY = {"name": "EIA, Petroleum Supply Monthly", "url": "https://www.eia.gov/petroleum/supply/monthly/"}


def link(workspace: str, label: str, product: str, region: str, freq: str, at: pd.Timestamp, **params: str) -> dict:
    """Where the application shows the detail. The browser and the exported page build the address from these fields."""
    return {"workspace": workspace, "label": label, "product": product, "region": "P2" if region == "CUSHING" else region, "freq": freq, "at": f"{at:%Y-%m-%d}", "params": params}


def unusual(percent: float, compared: int, z: float | None, noun: str = "week") -> dict:
    return {"percent": percent, "odds": X.odds(percent, compared, noun), "label": X.label(percent), "z": z, "compared": compared}


def quantity(value: float, unit: str, cls: DataClass, ref: str | None, at: pd.Timestamp, note: str | None = None) -> dict:
    return {"value": round(float(value), 6), "unit": unit, "data_class": cls, "ref": ref, "period": f"{at:%Y-%m-%d}", "note": note}


# ---------------------------------------------------------------------------
# Inventories furthest from normal
# ---------------------------------------------------------------------------
def levels(values: pd.DataFrame, standings: M.Standings, limit: int = 8, fewest: int = 4) -> list[dict]:
    """Inventories that are unusually high or low for the week. One line for each product and direction."""
    cat, week = M.catalogue(), values.index[-1]
    ranks = M.level_ranks(values[[c for c in values.columns if cat[c].measure == "stocks" and cat[c].ranked]])
    groups: dict[tuple, list[dict]] = {}
    for c, (percent, weeks, z) in sorted(ranks.items(), key=lambda kv: (kv[1][0], -abs(kv[1][2]))):
        s, stats = cat[c], standings.of(c)
        if stats["deviation_pct"] is None or abs(stats["deviation_pct"]) < LEVEL_FLOOR or stats["deviation"] * z <= 0:
            continue
        groups.setdefault((s.product, z > 0), []).append({
            "id": c, "name": s.name, "product": s.product, "region": s.region, "key": s.key, "sentence": _level_sentence(s, stats), "unusual": unusual(percent, weeks, z),
            "stats": {"unit": s.unit, "data_class": s.data_class, "ref": series_ref(s.key, week), "period": f"{week:%Y-%m-%d}", **stats},
            "link": link("inventories", "Open inventories", s.product, s.region, "W", week), "parts": []})
    out = []
    for lead, *rest in groups.values():
        if lead["unusual"]["percent"] <= COMMON or len(out) < fewest:
            parts = [p for p in rest if p["unusual"]["percent"] <= COMMON]
            out.append({**lead, "parts": [{k: p[k] for k in ("id", "name", "sentence", "unusual")} for p in parts], "also": _also(parts)})
    return out[:limit]


def _also(parts: list[dict]) -> str | None:
    """The other places in one short sentence, the widest gap first: "Also low: New England 3.35 MMbbl (−30%), East Coast 27.5 MMbbl (−19%)."

    A region can be nearer to its own usual spread than the one that leads the line and still be short of far more barrels.
    """
    if not parts:
        return None
    up = parts[0]["stats"]["deviation"] > 0
    ranked = sorted((p["stats"] | {"place": M.place(p["region"])} for p in parts), key=lambda s: -abs(s["deviation_pct"]))
    listed = [f"{s['place']} {X.level(s['value'], s['unit'])} ({'+' if up else X.MINUS}{abs(s['deviation_pct']):.0f}%)" for s in ranked]
    return f"Also {'high' if up else 'low'}: {', '.join(listed)}."


def _level_sentence(s: M.Subject, stats: dict) -> str:
    gap, value = stats["deviation"], stats["value"]
    text = (f"{s.name} are {X.level(value, s.unit)}, {abs(stats['deviation_pct']):.0f}% ({X.amount(gap, s.unit)}) {'above' if gap > 0 else 'below'} "
            "the five-year average for this week")
    if value < stats["min"]:
        return f"{text} and below the five-year low."
    return f"{text} and above the five-year high." if value > stats["max"] else f"{text}."


# ---------------------------------------------------------------------------
# Movements between regions and trade by country
# ---------------------------------------------------------------------------
def movements(repo: Repo, limit: int = 8) -> dict:
    """Monthly movements furthest from their five-year average for the month, most unusual first."""
    from . import flow_data as D

    rows, latest, compared = [], None, 0
    for product in MOVE_PRODUCTS:
        g = D.grid(repo, product)
        month = D.month_of(repo, None, g)
        if latest is None or month > latest:
            rows, latest, compared = [], month, 0
        if month == latest:
            found, checked = _unusual_moves(g, month, D)
            rows, compared = rows + found, compared + checked
    if latest is None:
        raise LookupError("EIA has published no movements between regions.")
    rows.sort(key=lambda r: (r["unusual"]["percent"], -abs(r["difference"])))
    kept, count = [], {}
    for r in rows:                                              # no product fills the list on its own
        count[r["product"]] = count.get(r["product"], 0) + 1
        if count[r["product"]] <= 3:
            kept.append(r)
    release = release_for("M", latest.date())
    return {"period": f"{latest:%Y-%m-%d}", "period_text": f"{latest:%B %Y}", "released_at": release.at.isoformat(), "new": release.at > release_for("W", repo.latest_period("W").date()).at, "compared": compared, "rows": kept[:limit], "source": MONTHLY,
            "note": f"BARREL compared {compared} movements with their own last ten years. With that many, a few always look unusual."}


def _unusual_moves(g, month: pd.Timestamp, D) -> tuple[list[dict], int]:
    """(unusual movements of one product, movements compared). In a past month, a blank that the flows screen counts as nothing moved counts so here too."""
    pos, now, v = g.row(month), g.values[g.row(month)], g.table(12)
    trade = {kind: D.trade_level(g, kind) for kind in ("import", "export")}
    chosen = [j for j, e in enumerate(g.edges) if (e.kind == "domestic" and e.mode == "all")
              or (e.kind in trade and (e.region == "US") == (trade[e.kind] == "US"))]
    rows = np.arange(max(pos - MOVE_MONTHS, 0), pos + 1)
    same = np.stack([np.where((rows >= 12 * k)[:, None], v[np.maximum(rows - 12 * k, 0)][:, chosen], np.nan) for k in range(1, M.SPEC.years + 1)])
    known = np.sum(~np.isnan(same), axis=0)
    average = np.where(known >= M.SPEC.min_years, np.nansum(same, axis=0) / np.maximum(known, 1), np.nan)
    past, latest = np.abs(v[rows[:-1]][:, chosen] - average[:-1]), now[chosen] - average[-1]
    out, compared = [], int(np.sum(~np.isnan(latest) & (np.fmax(now[chosen], average[-1]) >= MOVE_FLOOR)))
    for i, j in enumerate(chosen):
        if np.isnan(latest[i]) or abs(latest[i]) < MOVE_FLOOR:
            continue
        percent, months = M.share_at_least(past[:, i], abs(latest[i]))
        if months < 60 or percent > 25:
            continue
        out.append(_movement(g, j, month, average[-1, i], latest[i], percent, months, D))
    return out, compared


_WITH_THE = {"Netherlands", "Philippines", "Gambia", "Bahamas", "Maldives", "United Kingdom", "United Arab Emirates"}


def _place(x: str, e) -> str:
    """An end of a movement inside a sentence: "the Gulf Coast", "Mexico", "the United Kingdom"."""
    if x in REGIONS:
        return "the United States" if x == "US" else M.in_text(x)
    name = "Canada" if e.partner.id.startswith("CAN-") else e.partner.name       # EIA does not say which part of Canada. BARREL's split is a guess from the region
    return f"the {name}" if name in _WITH_THE or name.endswith((" Islands", " Republic", " Antilles")) else name


def _movement(g, j: int, month: pd.Timestamp, average: float, gap: float, percent: float, months: int, D) -> dict:
    e, value = g.edges[j], g.values[g.row(month), j]
    a, b = (_place(x, e) for x in (e.origin, e.destination))
    product = X.capital(D.text_name(g.product))
    what = f"{product} movements from {a} to {b}" if e.kind == "domestic" else f"{product} imports from {a} into {b}" if e.kind == "import" else f"{product} exports from {a} to {b}"
    side = "above" if gap > 0 else "below"
    normal = f"the five-year average of {X.level(average, 'kb/d')} for the month" if average >= 0.5 else f"a five-year average of {'almost ' if average > 1e-9 else ''}zero for the month"
    cls, ref = D.published(e.keys, month, listed=bool(g.listed[g.row(month), j]))
    region = e.destination if e.kind != "export" else e.origin
    lines = _by_mode(g, e, month, gap, D) if e.kind == "domestic" else []
    return {
        "id": f"movement.{g.product}.{e.id}", "product": g.product, "product_name": PRODUCTS[g.product].name, "kind": e.kind, "origin": e.origin, "destination": e.destination,
        "region": region, "sentence": f"{what} averaged {X.level(value, 'kb/d')} in {month:%B %Y}, {X.amount(gap, 'kb/d')} {side} {normal}.",
        "value": quantity(value, "kb/d", cls, ref, month), "average": float(average), "difference": float(gap), "unusual": unusual(percent, months, None, "month"), "lines": lines,
        "link": link("flows", "Open flows", g.product, region, "M", month, corridor=e.id, **({} if e.kind == "domestic" else {"tab": "trade"})),
    }


def _by_mode(g, e, month: pd.Timestamp, gap: float, D) -> list[dict]:
    """The movement by pipeline, by water and by rail, each against its own average. The effects add up to the gap in the sentence."""
    pos, whole, v, out = g.row(month), g.column[e.id], g.table(12), []
    years = [t for k in range(1, M.SPEC.years + 1) if (t := pos - 12 * k) >= 0 and not np.isnan(v[t, whole])]        # the years behind the average of the whole
    for mode in D.MODES:
        k = g.column.get(f"{e.id}:{mode}")
        if k is None:
            continue
        now, before, mean = g.values[pos, k], g.values[pos - 1, k], float(np.nan_to_num(v[years, k]).mean())
        if np.isnan(now) and mean < 0.05:
            continue
        cls, ref = D.published(g.edges[k].keys, month)
        out.append(line(D.MODE_NAMES[mode], None if np.isnan(now) else now, "kb/d", cls, ref=ref, change=now - before, average=mean, effect=np.nan_to_num(now) - mean))
    rest = gap - sum(x["effect"] for x in out)
    if out and abs(rest) >= 0.5:
        out.append(line(D.MODE_NAMES["other"], None, "kb/d", DataClass.DERIVED, effect=rest))
    return out


# ---------------------------------------------------------------------------
# Reports that are due
# ---------------------------------------------------------------------------
def release(repo: Repo, freq: str, now: datetime | None = None) -> dict:
    """The newest report in the data and the one after it. ``overdue`` means the next one is out but not loaded."""
    period = repo.latest_period(freq)
    following = period + (pd.Timedelta(days=7) if freq == "W" else pd.offsets.MonthEnd(1))
    now = now or repo.as_of or datetime.now(timezone.utc)
    last, due = release_for(freq, period.date()), release_for(freq, following.date())
    words = (lambda d: f"week ending {X.day(d)}") if freq == "W" else (lambda d: f"{d:%B %Y}")
    return {
        "freq": freq, "name": "Weekly Petroleum Status Report" if freq == "W" else "Petroleum Supply Monthly", "period": f"{period:%Y-%m-%d}", "period_text": words(period),
        "released_at": last.at.isoformat(), "released_text": when(last.at, last.basis), "basis": last.basis, "next_period": f"{following:%Y-%m-%d}", "next_period_text": words(following),
        "next_release_at": due.at.isoformat(), "next_text": when(due.at, due.basis), "next_basis": due.basis, "overdue": due.at <= now,
    }


def when(at: datetime, basis: str) -> str:
    """A release time in words. The hour appears only if EIA states it, and a day that EIA does not state is marked."""
    t = at.astimezone(EASTERN)
    day, clock = f"{t:%A} {t.day} {t:%B %Y}", f"{t.hour % 12 or 12}:{t.minute:02d} {'a.m.' if t.hour < 12 else 'p.m.'} Eastern"
    return {"confirmed": f"{day}, {clock}", "hour_assumed": day, "rule": f"{day} (expected from the usual schedule)"}.get(basis, f"{day} ({BASIS[basis]})")
