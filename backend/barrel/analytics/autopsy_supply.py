"""Steps 1 to 5 of an autopsy: conditions before, the first changes, production, movements and stocks.

Every step answers one question and keeps three columns apart: what the data show, what they may mean,
and what supports a cause. A reading in the middle column follows a fixed rule. The third column holds
only sources that name a cause and comparisons between places. A step without either says so.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..core.calendar import release_for
from ..core.taxonomy import PRODUCTS, REGIONS, DataClass
from ..store.curated import MissingTable
from . import autopsy_paths as AP
from . import brief_text as X
from . import events as E
from . import pricing as P
from . import replay as R
from . import signal_features as F
from .autopsy_evidence import EARLY, PARTNER, Evidence, news_day
from .autopsy_series import Monthly, Track
from .autopsy_words import (
    Cell, Point, Step, Table, at, begin, calm, cell, claims, der, est, facts, followed, gap, gap_text, located, multiple, names, number, off_path, on, on_path, place, prior,
    strength, their, volume, week_text, weeks_text, why_empty,
)
from .lineage import series_ref

CLOSE_CALL = 0.75                       # of the way to abnormal, from which on a flow is named although it did not get there
SLACK = 5.0                             # points of utilization below the average for the season; from there on, a rise can be a return to normal
#: Kinds of event that cut refining in a whole region, and kinds that stop one plant for a while.
HIT_REFINING, STOPPED = {"hurricane", "winter_storm", "demand"}, {"fire", "outage", "planned_maintenance"}
STATES = {
    "AL": "Alabama", "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "LA": "Louisiana", "MA": "Massachusetts", "MD": "Maryland",
    "ME": "Maine", "MS": "Mississippi", "NC": "North Carolina", "NH": "New Hampshire", "NJ": "New Jersey", "NY": "New York", "PR": "Puerto Rico", "RI": "Rhode Island",
    "SC": "South Carolina", "TX": "Texas", "VA": "Virginia", "VI": "the US Virgin Islands",
}


# ---------------------------------------------------------------------------
# 1. Conditions before
# ---------------------------------------------------------------------------
def before(ev: Evidence) -> Step:
    s, rows, levels = ev.subject, [], {}
    for t in ev.stocks:
        if (stats := ev.season(t.key, ev.base)) is not None and stats.get("avg") is not None:
            levels[t.region] = (t, stats)
            rows.append((begin(t), t.unit, t.id, [cell(ev, t, stats["value"]), der(stats["avg"]), der(stats["deviation_pct"]), der(stats["percentile"])]))
    home, refining = levels.get(s.region), _refining_before(ev)
    others = [v for r, v in levels.items() if r not in {s.region, "US"} and (r in ev.near or r == ev.partner) and abs(v[1]["deviation_pct"] or 0) >= 10]
    far = max(others, key=lambda v: abs(v[1]["deviation_pct"]), default=None)
    points = [_level_before(ev, *v) for v in (home, levels.get("US") if s.region != "US" else None, far) if v]
    points += [p for p in (refining[0] if refining else None, _tightness_before(ev), _spread_before(ev)) if p]
    points += [_still_on(ev, e) for e in ev.background] + facts(ev, "before") + [_report_before(ev)]
    table = Table(f"{PRODUCTS[s.product].name} stocks in {week_text(ev.base)}",
                  [("Stocks", None), ("Five-year average", None), ("Difference", "%"), ("Rank in five years", "percentile")], rows)
    cause = claims(ev, "before")
    return Step("before", "Conditions before", "How did the market stand on the eve?", _before_finding(home, refining), points,
                _before_meaning(ev, home[1]["deviation_pct"] if home else None, refining[1] if refining else None), cause,
                why_empty(ev, cause, "Conditions before an event do not cause it. They can make its effect larger or smaller."),
                [table] if rows else [], [t.id for t in ev.stocks[:4]])


def _level_before(ev: Evidence, t: Track, stats: dict) -> Point:
    value, low, high = stats["value"], stats["min"], stats["max"]
    edge = f", and below the lowest of those years ({X.level(low, t.unit)})" if value < low else ""
    edge = edge or (f", and above the highest of those years ({X.level(high, t.unit)})" if value > high else "")
    return at(ev, t, None, f"{begin(t)} stood at {X.level(value, t.unit)}, {R.versus(stats['deviation_pct'])} the five-year average for the week{edge}.", DataClass.DERIVED)


def _refining_before(ev: Evidence) -> tuple[Point, float, str] | None:
    """Refining on the eve, as a statement, a level and a name. EIA's weekly figure for the country is older than those for the regions."""
    for region in dict.fromkeys((ev.subject.area, "US")):
        t = ev.track("utilization", region, "CRUDE")
        stats = ev.season(t.key, ev.base) if t else None
        if stats and stats.get("avg") is not None:
            gap = stats["deviation"]
            side = "level with" if abs(gap) < 0.5 else f"{X.amount(gap, '%')} {'above' if gap > 0 else 'below'}"
            text = f"{begin(t)} was {X.level(stats['value'], '%')}, {side} the five-year average for the week."
            return at(ev, t, None, text, DataClass.DERIVED), stats["value"], t.name
    return None


def _tightness_before(ev: Evidence) -> Point | None:
    from . import tightness as T

    s = ev.subject
    region = s.region if F.supported(s.product, s.region) else s.area
    if ev.base < pd.Timestamp(T.HISTORY_START) or not F.supported(s.product, region):
        return None
    score = T.history(ev.whole, s.product, region)["score"].get(ev.base)
    if score is None or not np.isfinite(score):
        return None
    text = f"The tightness score for {F.product_name(s.product)} {located(place(region))} was {score:.0f} of 100, which BARREL calls {T.band(score)[1].lower()}."
    return Point(text, "data", DataClass.DERIVED, None, f"{ev.base:%Y-%m-%d}", ev.published(ev.base))


def _spread_before(ev: Evidence) -> Point | None:
    q = ev.main_spread
    if q is None:
        return None
    day, past = q.after.index[0], P.daily(ev.repo, q.id)
    average = float(past[(past.index <= day) & (past.index > day - pd.DateOffset(years=1))].mean())
    text = f"{q.name} stood at {X.level(q.start, q.unit)} on {X.day(day)}, against an average of {X.level(average, q.unit)} over the year before."
    return Point(text, "data", q.data_class, None, f"{day:%Y-%m-%d}")


def _still_on(ev: Evidence, e: E.Event) -> Point:
    return Point(f"Another event was still going on: {ev.title(e)}, since {X.day(pd.Timestamp(e.start))}.", "fact", DataClass.REPORTED, None, e.start, e.first_public)


def _report_before(ev: Evidence) -> Point:
    """When the last figures before the event came out."""
    public, e = ev.published(ev.base), ev.subject.event
    began = "the event began" if e is None or e.start_precision == "day" else "the event could have begun"
    text = f"EIA published the figures for {week_text(ev.base)} on {X.day(pd.Timestamp(public))}"
    text += f", after {began}. The last report before it covered {week_text(ev.seen)}." if ev.seen < ev.base else f", before {began}."
    return Point(text, "data", DataClass.REPORTED, None, f"{ev.base:%Y-%m-%d}", public)


def _before_finding(home: tuple[Track, dict] | None, refining: tuple[Point, float, str] | None) -> str:
    parts = []
    if home:
        parts.append(f"{home[0].name} stood {R.versus(home[1]['deviation_pct'])} the five-year average")
    if refining:
        parts.append(f"{refining[2]} was {X.level(refining[1], '%')}")
    return f"{X.capital(', and '.join(parts))}." if parts else "EIA has no full figures for this week."


def _before_meaning(ev: Evidence, dev: float | None, utilization: float | None) -> list[str]:
    out = []
    if dev is not None and dev >= 5:
        out.append("Stocks were high, so the market had a cushion. Tanks could cover a short loss of supply.")
    elif dev is not None and dev <= -5:
        out.append("Stocks were low, so there was little to draw on. The same loss of supply can then move prices more.")
    elif dev is not None:
        out.append("Stocks were near normal, so they give no reason to expect an unusually large or small effect.")
    if utilization is not None and utilization >= 93:
        out.append("Refineries were close to full. So plants had little room to make up for a loss elsewhere.")
    elif utilization is not None and utilization < 85:
        out.append("Refineries had room to spare. So plants that kept running could make up for part of a loss.")
    if ev.background:
        out.append("The market already had other news to digest. Part of what follows can belong to that.")
    return out


# ---------------------------------------------------------------------------
# 2. The first changes
# ---------------------------------------------------------------------------
def shock(ev: Evidence) -> Step:
    early = [t for t in ev.nearby if t.path.first < EARLY]
    h = early[0].path.first if early else 0
    leaders = _leaders(ev, [t for t in early if t.path.first == h], h)
    points = _opening(ev) + facts(ev, "shock") + [_first_move(ev, t, h) for t in leaders[:3]] + [_how_many(ev)] + _until_next(ev) + _noted(ev)
    ranked = sorted((t for t in ev.judged if np.isfinite(t.path.factor[h]) and ev.belongs(t)), key=lambda t: -strength(t, h))[:8]
    rows = [(begin(t), t.unit, t.id, [cell(ev, t, prior(t, h), None if h == 0 else h - 1), cell(ev, t, t.path.actual[h], h), der(t.path.actual[h] - prior(t, h)),
                                      der(_times(t, h)), est(t.path.gap[h]), est(t.path.factor[h])]) for t in ranked]
    table = Table(f"The largest gaps in {week_text(ev.weeks[h])}",
                  [("Week before", None), ("This week", None), ("Change", None), ("Times the usual weekly change", "times"), ("Gap to the expected path", None),
                   ("Gap", "times the band")], rows)
    cause = claims(ev, "shock")
    if leaders:
        finding = f"{begin(leaders[0])} left {their(leaders[0])} expected path first, in {week_text(ev.weeks[h])}."
    else:
        finding = f"No weekly figure near the event left its expected path within {weeks_text(min(EARLY, ev.limit))}."
    return Step("shock", "The first changes", "What moved first, and was it unusual?", finding, points, [_first_reading(ev, early, leaders[0] if leaders else None)],
                cause, why_empty(ev, cause), [table] if rows else [], [t.id for t in leaders[:3]] or [t.id for t in ranked[:2]])


def _times(t: Track, h: int) -> float | None:
    """The change of one week as a multiple of the usual weekly change."""
    change = t.path.actual[h] - prior(t, h)
    return abs(change) / t.path.usual_move if t.path.usual_move and np.isfinite(change) else None


def _leaders(ev: Evidence, tracks: list[Track], h: int) -> list[Track]:
    """One figure for each kind of activity: the widest gap, from the main region if one opened there. The main region comes first."""
    rank = lambda t: (ev.main(t), strength(t, h))
    best: dict[str, Track] = {}
    for t in tracks:
        if t.group not in best or rank(t) > rank(best[t.group]):
            best[t.group] = t
    return sorted(best.values(), key=rank, reverse=True)


def _opening(ev: Evidence) -> list[Point]:
    """What began, from the library, the storm record or the move itself."""
    s, e = ev.subject, ev.subject.event
    if e is None:
        return [Point(f"{s.move.title}, to {X.day(s.move.week)}. {s.move.text}", "data", DataClass.DERIVED, None, f"{s.move.week:%Y-%m-%d}")]
    out = [Point(_began(e), "fact", DataClass.REPORTED, None, e.start, e.first_public)]
    if e.category == "hurricane" and ev.day is None:
        out += _landfalls(e)
    if e.category == "winter_storm" or (e.season is None and "cold" in e.name.lower()):
        out += _cold(ev)
    return out


def _began(e: E.Event) -> str:
    """When it began, no more exact than the source, and when it became news if that was another day."""
    if e.start_precision == "by":
        text = f"The event had begun {E.when(e.start, 'by')}. No source says when, so the weeks before can already hold a part of its effect."
    elif e.start_precision == "day":
        text = f"The event began on {X.day(pd.Timestamp(e.start))}."
    else:
        text = f"The event began {E.when(e.start, e.start_precision)}. The source gives no day, so BARREL compares with the last week before that {e.start_precision}."
    if e.first_public and e.first_public < e.opens:
        text += f" It was news from {X.day(pd.Timestamp(e.first_public))} on."
    elif e.first_public and e.first_public > e.start:
        text += f" The first public report came on {X.day(pd.Timestamp(e.first_public))}."
    return text


def _noted(ev: Evidence) -> list[Point]:
    """What the library says about reading these figures. All its caveats stand with the limits of the method."""
    return [Point(f"The library notes: {text}", "fact") for text in ev.warnings]


def _landfalls(e: E.Event) -> list[Point]:
    """The strongest landfall in the United States, from the hurricane center's final track."""
    doc = R.storm_file()
    track = next((f["properties"] for f in doc["features"] if f["properties"]["name"] == e.storm and f["properties"]["year"] == e.season), None)
    hits = [x for x in track["landfalls"] if x["state"]] if track else []
    if not hits:
        return []
    top, meta = max(hits, key=lambda x: x["wind_kt"]), doc["metadata"]
    what = f"a category {top['category']} hurricane" if top["category"] else "a tropical storm"
    day = pd.Timestamp(top["time"])
    source = E.Source("hurdat2", "National Hurricane Center", meta["title"], meta["source_url"], None, None)
    text = f"{track['name']} reached {STATES.get(top['state'], top['state'])} on {X.day(day)} (UTC) as {what}, with winds of {top['wind_kt']} knots."
    return [Point(text, "fact", DataClass.REPORTED, None, f"{day:%Y-%m-%d}", None, source)]


def _cold(ev: Evidence) -> list[Point]:
    """The coldest of the first weeks against usual weather."""
    region = ev.subject.area
    clock = R.clock(ev.repo, f"{ev.base:%Y-%m-%d}", f"{ev.weeks[min(3, ev.ahead - 1)]:%Y-%m-%d}", "research")
    try:
        row = next((w for w in R.weather(ev.repo, clock) if w["region"] == region), None)
    except MissingTable as e:
        return [Point(f"{e} Until then, this step cannot say how cold it was.", "data", DataClass.UNAVAILABLE)]
    if row is None:
        return []
    gaps = [None if a is None or b is None else a - b for a, b in zip(row["hdd"], row["hdd_usual"])]
    best = max((i for i, g in enumerate(gaps) if g is not None), key=lambda i: gaps[i], default=None)
    if best is None or gaps[best] <= 0:
        return []
    week = clock.weeks[best]
    text = f"{X.capital(place(region))} had {row['hdd'][best]:.0f} heating degree days in {week_text(week)}. Normal is {row['hdd_usual'][best]:.0f}."
    return [Point(text, "data", DataClass.DERIVED, None, f"{week:%Y-%m-%d}")]


def _first_move(ev: Evidence, t: Track, h: int) -> Point:
    now, change, times = float(t.path.actual[h]), t.path.actual[h] - prior(t, h), _times(t, h)
    text = f"{X.moved(begin(t), change, now, t.unit, t.plural)} in {week_text(ev.weeks[h])}."
    if times and times >= 1.5:
        text += f" That is {multiple(times)} {their(t)} usual weekly change."
    return at(ev, t, h, text, DataClass.DERIVED)


def _how_many(ev: Evidence) -> Point:
    """How many figures left their path, against the number that would do so by chance."""
    within = min(EARLY, ev.limit)
    gone, usual = sum(t.abnormal(within) for t in ev.judged), round(sum(t.path.false_alarms for t in ev.judged) / 100.0)
    count = X.capital(X.count(gone)) if gone else "None"
    text = f"{count} of {X.count(len(ev.judged))} weekly figures for the country and its regions left their expected path within {weeks_text(within)}. "
    text += f"In an ordinary stretch of {weeks_text(EARLY)}, about {X.count(usual)} {'does' if usual == 1 else 'do'}."
    return Point(text, "data", DataClass.ESTIMATED)


def _until_next(ev: Evidence) -> list[Point]:
    """Where the search for effects stops, because the next shock was news."""
    e = ev.next_shock
    if e is None or ev.limit == ev.reach:
        return []
    day = news_day(e)
    text = f"The next documented shock here is {ev.title(e)}, which was news from {X.day(day)}. The steps below look for effects only up to then. Only the recovery looks further."
    return [Point(text, "fact", DataClass.REPORTED, None, f"{day:%Y-%m-%d}", e.first_public)]


def _first_reading(ev: Evidence, early: list[Track], lead: Track | None) -> str:
    if lead is None:
        return "No sudden break shows in the weekly figures. That fits a slow change, or an effect that is small beside the usual noise."
    down = lead.path.gap[lead.path.first] < 0
    way = "fall" if down else "rise"
    if lead.group == "refining":
        if _too_large(ev, lead, lead.path.first):
            return (f"The first large moves were {'falls' if down else 'rises'} at refineries. "
                    "This refinery is too small to explain them, so something else changed refining in the same weeks.")
        return _refining_first(ev) if down else \
            f"The first large moves were rises at refineries. {_comeback(ev, lead.path.first) or 'That fits plants that ran harder to make up for supply lost elsewhere.'}"
    if lead.group == "wells":
        return "The first large move was a fall in crude output. That fits wells or platforms that had to stop." if down else "The first large move was a rise in crude output."
    if lead.group == "demand":
        return (f"The first large move was a {way} in {lead.name}. That fits people and firms using {'less' if down else 'more'} fuel. "
                "The other lines leave this figure over, so it also takes in their errors.")
    if lead.group == "outflow":
        return (f"The first large move was a {way} in {lead.name}. That fits {'less' if down else 'more'} oil leaving the region or being used there, "
                f"or {'more' if down else 'less'} coming in from other regions. The other lines leave this figure over, so it also takes in their errors.")
    if lead.group == "reserve":
        return "The first large move was in the strategic reserve, which the government decides."
    if lead.group == "trade":
        return f"The first large move was a {way} in {lead.name}. That fits {_FITS[lead.measure, not down]}."
    return _stocks_first(early, down)


def _refining_first(ev: Evidence) -> str:
    """Plants run less for two reasons: they cannot run, or nobody wants their output. Stocks of the product tell the two apart."""
    text = "The first large moves were falls at refineries. That fits plants that had to stop. It also fits plants that ran less because demand was weak."
    if ev.subject.product == "CRUDE" or ev.home is None:
        return f"{text} Product stocks tell the two apart: they fall in the first case and rise in the second."
    if not ev.home.abnormal(ev.limit):
        return f"{text} Product stocks tell the two apart, but here they did not leave their path."
    fell = ev.home.path.gap[ev.home.path.first] < 0
    return f"{text} {begin(ev.home)} then {'fell below' if fell else 'rose above'} their path, which fits the {'first' if fell else 'second'} better."


def _stocks_first(early: list[Track], down: bool) -> str:
    start = early[0].path.first
    refining = min((t.path.first for t in early if t.group == "refining"), default=None)
    also = "while refineries ran as usual" if refining is None else "in the same week as refining changed" if refining == start else "before refining changed"
    sides = {np.sign(t.path.gap[t.path.first]) for t in early if t.group == "stocks"}
    if len(sides) == 2:
        return f"Stocks rose in one place and fell in another {also}. That fits a break in the transport between them."
    if refining == start:
        return f"Stocks {'fell' if down else 'rose'} {also}. Weekly data cannot show which of the two came first."
    return f"Stocks fell {also}. That fits higher use, or less supply from elsewhere." if down else f"Stocks rose {also}. That fits lower use, or more supply from elsewhere."


# ---------------------------------------------------------------------------
# 3. Production
# ---------------------------------------------------------------------------
def production(ev: Evidence) -> Step:
    s, crude = ev.subject, ev.subject.product == "CRUDE"
    hard, runs, wells = ev.refining(s.area), ev.track("runs", s.area, "CRUDE"), ev.track("production", "US", "CRUDE")
    made = None if crude else ev.track("production", s.area)
    chosen = [hard, runs if crude and runs is not hard else None, made, wells if wells is not None and ev.belongs(wells) else None]
    own = [t for t in chosen if t is not None and t.path is not None]
    far = sorted((t for t in ev.moved if t.group in {"refining", "wells"} and t not in own and t.region not in {"US", s.area}), key=lambda t: -strength(t))[:2]
    out = [t for t in own if t.abnormal(ev.limit)]
    flows = [t for t in out if t.measure != "utilization" and not (t is hard and made in out)]        # runs stand in for the output of a fuel only when that did not leave its path
    lost = [_lost(ev, t) for t in flows]
    points = [followed(ev, t) for t in own] + _plant_point(ev) + [off_path(ev, t) for t in far] + [p for x in lost for p in x.points] + facts(ev, "production")
    cause = claims(ev, "production")
    return Step("production", "Production", "What did refineries and wells do?", _production_finding(ev, own, out, far), points, _production_reading(ev, own, out, far, lost),
                cause, why_empty(ev, cause), [], [t.id for t in own + far])


def _production_finding(ev: Evidence, own: list[Track], out: list[Track], far: list[Track]) -> str:
    if out:
        lead = _production_lead(ev, out)
        text = f"{begin(lead)} reached {X.level(float(lead.path.actual[lead.path.worst]), lead.unit)}, {gap(lead)} {their(lead)} expected path."
        if _against(ev, lead):
            return f"{text} That is a {'fall, which a restart' if ev.plant.adds else 'rise, which the loss of a plant'} cannot explain."
        return f"{text} The plant can explain {X.amount(ev.plant.most(lead.unit), lead.unit)} of that at most." if _too_large(ev, lead) else text
    if not own:
        return "EIA has too little earlier data to judge production here."
    who = "Refineries" if ev.subject.area == "US" else f"{REGIONS[ev.subject.area].short} refineries"
    near = max(strength(t, t.path.widest) for t in own) < 1
    end = f", but {far[0].name} went {gap(far[0])} {their(far[0])} own." if far else "." if near else ", but not far enough to call it abnormal."
    return f"{who} {'stayed near' if near or far else 'strayed from'} their expected path{end}"


def _production_lead(ev: Evidence, out: list[Track]) -> Track:
    """The figure that broke furthest from its path. In the story of a fuel, refining speaks before wells."""
    return max(out, key=lambda t: (t.group != "wells" or ev.subject.product == "CRUDE", strength(t)))


def _production_reading(ev: Evidence, own: list[Track], out: list[Track], far: list[Track], lost: list[_Lost]) -> list[str]:
    lead = _production_lead(ev, out) if out else None
    said = _plant_reading(ev, lead)
    up = lead is not None and lead.path.gap[lead.path.worst] > 0
    if up and lead.group == "refining" and (back := _comeback(ev, lead.path.worst)):
        said.append(back)
    if lost:
        return said + [x.reading for x in lost]
    if out:
        crude, product = ev.subject.product == "CRUDE", F.product_name(ev.subject.product)
        line = ev.track("runs", ev.subject.area, "CRUDE") if crude else ev.track("production", ev.subject.area)
        what = "crude runs" if crude else f"{product} output"
        if line is None or not line.steady:
            return said + [f"BARREL cannot say how much was lost, because EIA has too little steady data on {what} here."]
        fits = "plants that made more of something else" if up else "a short break, or plants that changed what they made"
        return said + [f"Refineries ran far from their usual rate, but {what} did not leave the expected path. That fits {fits}."]
    if far:
        return said + ["Refining changed in another region, not where the event began. The two may have nothing to do with each other."]
    if own and not said:
        so = "the event does not seem to have worked through lost refining" if ev.subject.event else "lost refining does not seem to be behind the move"
        return [f"No clear break in refining shows after the start. So {so}. Capacity that closed earlier does not show here."]
    return said


def _comeback(ev: Evidence, h: int) -> str | None:
    """Why refining may have risen up to week ``h``: a plant came back, or utilization had stood well below its average for the season."""
    first, last = (f"{d:%Y-%m-%d}" for d in (ev.subject.start - pd.Timedelta(weeks=EARLY), ev.weeks[h]))
    ended = [e for e in ev.library.events if ev.day is None and e.kind == "refinery" and e.category in STOPPED and e.end and first <= e.end
             and E.first_day(e.end, e.end_precision) <= last and e.region == ev.subject.area and e is not ev.subject.event]
    if ended:
        e = max(ended, key=lambda e: e.end)
        return f"{e.name} {'had ended' if e.end_precision == 'by' else 'ended'} {E.when(e.end, e.end_precision)}. So the rise can be that plant coming back."
    t = ev.track("utilization", ev.subject.area, "CRUDE")
    stats = ev.season(t.key, ev.base) if t else None
    if not stats or stats.get("avg") is None or stats["deviation"] > -SLACK:
        return None
    return (f"{begin(t)} had stood {X.amount(stats['deviation'], '%')} below the five-year average before the start. "
            "So the rise looks like plants that came back from earlier trouble.")


# -- the size of the refinery ------------------------------------------------
def _plant_point(ev: Evidence) -> list[Point]:
    """The refinery beside its region: the most that its event can explain."""
    p = ev.plant
    if p is None:
        return []
    text = f"{p.text}. That is {p.share:.1f}% of the capacity {located(place(ev.subject.area))}, so it can move utilization there by {X.amount(p.share, '%')} at most."
    return [Point(text, "data", DataClass.DERIVED, None, None, p.source.published if p.source else None, p.source)]


def _by_plant(ev: Evidence, t: Track) -> bool:
    """Whether a figure can be held against the size of the refinery."""
    return ev.plant is not None and t.group == "refining" and t.region == ev.subject.area


def _against(ev: Evidence, t: Track) -> bool:
    """Whether refining went the way that the event cannot explain. A closed plant leaves EIA's capacity figure, so it can lift utilization."""
    leaves = t.measure == "utilization" and ev.subject.event is not None and ev.subject.event.category in {"closure", "conversion"}
    return _by_plant(ev, t) and not leaves and bool(t.path.gap[t.path.worst] > 0) != ev.plant.adds


def _too_large(ev: Evidence, t: Track, h: int | None = None) -> bool:
    """Whether a gap in refining goes the way of the event, but is at least twice what the refinery can explain."""
    h = t.path.worst if h is None else h
    return _by_plant(ev, t) and bool(t.path.gap[h] > 0) == ev.plant.adds and beyond_plant(ev, t, h)


def beyond_plant(ev: Evidence, t: Track, h: int) -> bool:
    """Whether the gap of any figure is at least twice what the refinery of this event can explain by then."""
    return ev.plant is not None and abs(float(t.path.gap[h])) >= 2 * ev.plant.most(t.unit, h + 1)


def _noise(ev: Evidence) -> tuple[Track, float] | None:
    """Refining in the region, and the smallest gap that would stand out there. Only when the refinery is too small to cause one."""
    hard = ev.refining(ev.subject.area)
    if ev.plant is None or hard is None or not hard.steady:
        return None
    least = max(AP.ABNORMAL * float(np.nanmin(hard.path.band[: ev.limit])), hard.path.floor)
    return (hard, least) if ev.plant.most(hard.unit) < least else None


def too_small(ev: Evidence) -> str | None:
    """A sentence for the headline when no regional figure can show what happened to the refinery."""
    return None if _noise(ev) is None else f"This refinery holds {ev.plant.share:.1f}% of the capacity {located(place(ev.subject.area))}, too little to show in regional figures."


def _plant_reading(ev: Evidence, lead: Track | None) -> list[str]:
    """What the size of the refinery says about the change, or about why no change shows."""
    if ev.plant is None:
        return []
    if lead is None:
        if (found := _noise(ev)) is None:
            return []
        hard, least = found
        return [f"This refinery can move {hard.name} by {X.amount(ev.plant.most(hard.unit), hard.unit)} at most, and a gap stands out only from {X.amount(least, hard.unit)} on. "
                "So these figures cannot show what the event did."]
    if not _too_large(ev, lead):
        return []
    others = [e for e in ev.crowd(ev.weeks[lead.path.worst]) if e.category in HIT_REFINING]
    more = f"{names(ev, others)} came in the same weeks, so most of it can belong to {'that' if len(others) == 1 else 'them'}." if others else "So most of it has another cause."
    return [f"This refinery is too small to explain the {'rise' if ev.plant.adds else 'fall'}. {more}"]


@dataclass(frozen=True)
class _Lost:
    points: list[Point]
    reading: str


def _lost(ev: Evidence, t: Track) -> _Lost:
    """The volume between a flow and its path, and whether other regions made up for it."""
    first, last = t.path.first, t.path.last
    total = volume(t.path.gap, first, last)
    down = total < 0
    span = f"From {week_text(ev.weeks[first])} to {week_text(ev.weeks[last])}" if last > first else f"In {week_text(ev.weeks[first])}"
    end = (f"{ev.weeks[last]:%Y-%m-%d}", ev.published(ev.weeks[last]))
    text = f"{span}, {t.name} came to {X.amount(total, 'MMbbl')} {'less' if down else 'more'} than expected in total."
    points = [Point(text, "data", DataClass.ESTIMATED, None, *end)]
    if t.group == "wells":
        return _Lost(points, "Crude that wells did not pump had to come out of tanks, from abroad or out of exports." if down
                     else "The extra crude had to go to refineries, into tanks or abroad.")
    if t.measure == "runs" and ev.subject.product == "CRUDE":
        return _Lost(points, "Crude that refineries did not take had to go into tanks, go abroad or stay in the ground." if down
                     else "The extra crude had to come out of tanks, from abroad or from higher output.")
    if not down:
        return _Lost(points, "The extra oil had to go into stocks, exports or higher use.")
    if t.measure == "runs":
        return _Lost(points, "Refineries that take less crude also make less fuel. The gap had to come out of stocks, trade or lower use.")
    others = _elsewhere(ev, t, first, last)
    if others is None:
        return _Lost(points, "The gap had to come out of stocks, trade or lower use.")
    made, noise = others
    text = f"Over the same weeks the other regions together made {X.amount(made, 'MMbbl')} {'less' if made < 0 else 'more'} than expected. "
    text += f"Their usual miss over so many weeks is up to {X.amount(noise, 'MMbbl')}."
    return _Lost([*points, Point(text, "data", DataClass.ESTIMATED, None, *end)], _made_up(made, noise, -total))


def _elsewhere(ev: Evidence, t: Track, first: int, last: int) -> tuple[float, float] | None:
    """What all other regions together made above their path over the same weeks, and how far that sum usually misses (MMbbl)."""
    if t.region == "US" or ev.track(t.measure, "US", t.product) is None:
        return None
    rest = ev.reader.values(t.measure, t.product, "US")[0] - ev.reader.values(t.measure, t.product, t.region)[0]
    path = AP.follow(rest, ev.reader.base, ev.ahead, flow=True, until=ev.limit)
    return None if path is None else (volume(path.gap, first, last), volume(path.band, first, last))


def _made_up(made: float, noise: float, loss: float) -> str:
    """Whether other regions made up for a loss. Say so only when their extra output stands out from its usual noise."""
    if noise >= loss:
        return "The loss was small beside the usual noise in the output of the other regions. So these figures cannot show whether they made up for it."
    if made <= noise:
        return "Other regions did not clearly make up for the loss. So most of it had to come from stocks, trade or lower use."
    share = min(made / loss, 1.0)
    return f"Other regions made up for about {share:.0%} of the loss. " + ("The rest had to come from stocks, trade or lower use." if share < 0.95
                                                                           else "So the country as a whole lost little.")


# ---------------------------------------------------------------------------
# 4. Movements
# ---------------------------------------------------------------------------
#: What a flow far above or far below its path fits.
_FITS = {
    ("exports", True): "buyers abroad who paid more, too much oil at home, or ports that worked through a backlog",
    ("exports", False): "ports that had to close, buyers abroad who needed less, or better prices at home",
    ("imports", True): "a market that replaced lost supply, or sellers abroad who had too much",
    ("imports", False): "ports that had to close, less oil on offer abroad, or buyers who needed less",
    ("domestic", True): "a receiver that had to look elsewhere, or a sender with too much",
    ("domestic", False): "a sender with less to give, a receiver that needed less, or a route that was cut",
}


def movements(ev: Evidence) -> Step:
    trade = sorted((t for t in ev.moved if t.group in {"trade", "reserve"}), key=lambda t: -strength(t))[:4]
    calm_ones = [t for t in ev.tracks.values() if t.group == "trade" and t.path is not None and t.product == ev.subject.product and ev.belongs(t)] if not trade else []
    quiet = sorted(calm_ones, key=lambda t: (not t.steady, -t.path.nearness))[:2]              # a few thousand barrels a day are no story, however rare
    m, ranked = _month(ev)
    far = [r for r in ranked if r.path.abnormal[m]]
    judged = bool(ranked) or any(t.steady for t in trade + quiet)
    points = [off_path(ev, t) for t in trade] + [on_path(ev, t) for t in quiet] + [_route_point(ev, r, m) for r in far[:3]] + facts(ev, "movements")
    if ev.no_routes:
        points.append(Point(f"{ev.no_routes} Until then, this step sees weekly trade only.", "data", DataClass.UNAVAILABLE))
    if far and (not trade or abs(far[0].path.factor[m]) > strength(trade[0])):
        finding = f"{far[0].name}: {gap_text(float(far[0].path.gap[m]), far[0].unit, float(far[0].path.expected[m]))} the expected path in {ev.months[m]:%B %Y}."
    elif trade:
        finding = f"{begin(trade[0])} moved furthest from {their(trade[0])} path: {gap(trade[0])} it, in {week_text(ev.weeks[trade[0].path.worst])}."
    elif quiet and quiet[0].steady and quiet[0].path.nearness >= CLOSE_CALL:
        h = quiet[0].path.widest
        finding = f"No flow broke far from its expected path. {begin(quiet[0])} came closest: {gap(quiet[0], h)} it, in {week_text(ev.weeks[h])}."
    elif any(t.steady and strength(t, t.path.widest) >= 1 for t in quiet):
        finding = "No flow broke far from its expected path."
    elif judged:
        finding = "Weekly trade stayed near its expected path." if ev.no_routes else "Trade and movements between regions stayed near their expected paths."
    else:
        finding = "The flows here jump about too much in ordinary times to judge." if quiet else "BARREL has too little data on trade and movements for these weeks."
    cause = claims(ev, "movements")
    return Step("movements", "Imports, exports and routes", "Where did the oil go instead?", finding, points,
                _movement_reading(ev, trade, far, m) or [_calm_flows(ev) if judged else "Without flows that BARREL can judge, this step cannot say where the oil went."], cause, why_empty(ev, cause),
                _route_table(ev, ranked, m), [t.id for t in trade or quiet])


def _month(ev: Evidence) -> tuple[int, list[Monthly]]:
    """The month in which routes strayed most in total, and the routes by the size of their gap."""
    if not ev.routes:
        return 0, []
    gaps = np.array([r.path.gap[: ev.months_open] for r in ev.routes])
    known = np.isfinite(gaps)
    if not known.any():
        return 0, []
    full = known.sum(axis=0) >= 0.5 * known.sum(axis=0).max()
    m = int(np.argmax(np.nansum(np.abs(gaps), axis=0) * full))
    return m, [ev.routes[i] for i in np.argsort(-np.nan_to_num(np.abs(gaps[:, m])), kind="stable") if known[i, m]]


def _route_point(ev: Evidence, r: Monthly, m: int) -> Point:
    month = ev.months[m]
    text = f"{r.name}: {X.level(float(r.path.actual[m]), r.unit)} in {month:%B %Y}, {gap_text(float(r.path.gap[m]), r.unit, float(r.path.expected[m]))} the expected path."
    ref = series_ref(r.keys[0], month) if len(r.keys) == 1 else None
    return Point(text, "data", DataClass.ESTIMATED, ref, f"{month:%Y-%m-%d}", f"{release_for('M', month.date()).at:%Y-%m-%d}")


def _route_table(ev: Evidence, ranked: list[Monthly], m: int) -> list[Table]:
    if not ranked:
        return []
    month, rows = ev.months[m], []
    for r in ranked[:8]:
        ref = series_ref(r.keys[0], month) if len(r.keys) == 1 else None
        rows.append((r.name, r.unit, None, [der(r.path.level), Cell(number(r.path.actual[m]), None, r.data_class, ref), est(r.path.expected[m]),
                                            est(r.path.gap[m]), est(r.path.factor[m])]))
    public = X.day(pd.Timestamp(release_for("M", month.date()).at.date()))
    return [Table(f"Routes with the largest gaps in {month:%B %Y}, published on {public}",
                  [("Three months before", None), (f"{month:%B %Y}", None), ("Expected", None), ("Gap", None), ("Gap", "times the band")], rows)]


def _movement_reading(ev: Evidence, trade: list[Track], far: list[Monthly], m: int) -> list[str]:
    """What the widest gaps fit: the strategic reserve, trade by week, and routes by month."""
    out, seen = [], set()
    for t in trade:
        up = bool(t.path.gap[t.path.worst] > 0)
        if (t.measure, up) in seen:
            continue
        seen.add((t.measure, up))
        if t.measure == "spr_release":
            out.append("Oil from the strategic reserve adds to supply for as long as it flows, and the reserve is smaller afterwards." if up
                       else "The strategic reserve gave the market less than usual, or took oil in.")
        else:
            out.append(f"{begin(t)} were {'high' if up else 'low'} in {week_text(ev.weeks[t.path.worst])}. That fits {_FITS[t.measure, up]}.")
    for r in sorted(far, key=lambda r: r.kind != "domestic"):              # one for each kind of route and direction, unless the weekly figures said it
        what = {"import": "imports", "export": "exports"}.get(r.kind, r.kind), bool(r.path.gap[m] > 0)
        if what not in seen:
            seen.add(what)
            out.append(f"{'More' if what[1] else 'Less'} oil than usual went {r.way}. That fits {_FITS[what]}.")
    return out[:4]


def _calm_flows(ev: Evidence) -> str:
    if ev.no_routes:
        return "Weekly trade kept its usual course, or the change was too small to stand out. The routes between regions could still have changed."
    return "The usual routes kept working, or the change was too small to stand out."


# ---------------------------------------------------------------------------
# 5. Stocks
# ---------------------------------------------------------------------------
def stocks(ev: Evidence) -> Step:
    home, far = ev.home, ev.extreme
    out = sorted((t for t in ev.stocks if ev.belongs(t) and t.abnormal(ev.limit)), key=lambda t: (t is not home, -strength(t)))
    shown = ([home] if home is not None and home not in out else []) + out[:4]
    points = [followed(ev, t) for t in shown]
    if far is not None:
        text = f"{begin(home)} stood {far.word} against the five-year average in {week_text(far.week)}: {X.level(far.value, home.unit)}, {R.versus(far.pct)} it."
        points.append(at(ev, home, far.row - 1, text, DataClass.DERIVED))
    crude = next((t for t in ev.moved if t.group == "stocks" and t.product != ev.subject.product), None)
    points += ([off_path(ev, crude)] if crude else []) + facts(ev, "stocks")
    rows = [(begin(t), t.unit, t.id, [cell(ev, t, t.last), cell(ev, t, t.path.actual[h], h), est(t.path.expected[h]), est(t.path.gap[h]), est(t.path.factor[h]), on(ev.weeks[h])])
            for t in ev.stocks if t.path is not None and (h := t.path.worst if t.abnormal(ev.limit) else t.path.widest) is not None]
    tables = [Table("Stocks against their expected path, at the widest gap",
                    [("Before", None), ("At the widest gap", None), ("Expected", None), ("Gap", None), ("Gap", "times the band"), ("Week to", None)], rows)] if rows else []
    account, reading = _account(ev, out[0] if out else home)
    cause = claims(ev, "stocks")
    return Step("stocks", "Stocks against the expected path", "How far did stocks move from what the season explains?", _stock_finding(ev, out), points,
                _stock_reading(ev, out) + ([reading] if reading else []), cause, why_empty(ev, cause), tables + ([account] if account else []),
                [t.id for t in (shown + [t for t in ev.stocks if t not in shown])[:4]])


def _stock_finding(ev: Evidence, out: list[Track]) -> str:
    home, far = ev.home, ev.extreme
    if out and (out[0] is home or home is None):
        return f"At the widest, {out[0].name} were {gap(out[0])} their expected path."
    if out:
        return f"{begin(home)} {calm(home)}. {begin(out[0])} went {gap(out[0])} theirs."
    if home is None:
        return "EIA has too little earlier data to judge stocks here."
    if far is not None and abs(far.pct) >= 10:
        if abs(far.pct - far.before) >= 5:
            return f"{begin(home)} {'fell' if far.pct < far.before else 'rose'} to {R.versus(far.pct)} the five-year average, but no week broke far from the expected path."
        return f"{begin(home)} stayed about {R.versus(far.pct)} the five-year average, and near the expected path."
    return f"{begin(home)} {calm(home)}."


def _stock_reading(ev: Evidence, out: list[Track]) -> list[str]:
    far = ev.extreme
    if not out:
        if far is None or abs(far.pct) < 10 or far.share is None or far.pct * (far.pct - far.before) <= 0:
            return ["The change after the start was no larger than in earlier years."]
        what = "shortfall" if far.pct < 0 else "surplus"
        return [f"About {far.share:.0%} of the {what} against the five-year average was there before the first week. "
                f"The rest built up over {weeks_text(far.row)}, too slowly for one week to stand out."]
    ups, downs = ([t for t in out if side * t.path.gap[t.path.worst] > 0] for side in (1, -1))
    if ups and downs:
        cut = next(((u, d) for d in downs for u in ups if u.region in senders(d.region)), None)          # the sender is full and the receiver runs dry
        up, down = cut or (ups[0], downs[0])
        return [f"Oil built up {located(place(up.region))} and ran down {located(place(down.region))}. That fits "
                + ("a break between the place that makes it and the place that uses it." if cut else "a change that did not hit every region in the same way.")]
    if downs:
        line = ev.refining(ev.subject.area) if ev.subject.product == "CRUDE" else ev.track("production", ev.subject.area)
        line = line if line is not None and line.path is not None else ev.refining(ev.subject.area)
        short = ev.subject.product != "CRUDE" and line is not None and line.abnormal(ev.limit) and line.path.gap[line.path.worst] < 0
        if short and downs[0].region not in ev.near:
            return [f"{begin(downs[0])} fell below their path while production {located(place(ev.subject.area))} was short. That fits oil that went there to cover the loss."]
        return ["Stocks fell below their path while production was short. That fits tanks that covered the loss." if short
                else "Stocks fell below their path. That fits supply that fell short of use and shipments."]
    return ["Crude backed up in tanks. That fits refineries that took less of it, or more supply than buyers wanted." if ev.subject.product == "CRUDE"
            else "Stocks rose above their path. That fits oil that arrived faster than it left."]


def senders(region: str) -> set[str]:
    """The regions that a region's oil usually comes from. The whole East Coast draws on the Gulf Coast."""
    if region == "P3":
        return set()
    return ({PARTNER[region]} if region in PARTNER else set()) | ({"P3"} if region.startswith("P1") else set())


#: How each line of the accounts moves stocks when it stands above its path, and what to say when it adds to stocks or takes from them.
_ACCOUNT = {
    "production": (1, "Production", "higher production put {} in", "lower production took {} out"),
    "imports": (1, "Imports", "higher imports put {} in", "lower imports took {} out"),
    "spr_release": (1, "Strategic reserve", "the strategic reserve put {} in", "less oil from the strategic reserve took {} out"),
    "outflow": (-1, "Net outflow (implied)", "lower net outflow (less use, fewer shipments out or more receipts) left {} in",
                "higher net outflow (more use, more shipments out or fewer receipts) took {} out"),
    "demand": (-1, "Implied demand", "lower demand left {} in", "higher demand took {} out"),
    "exports": (-1, "Exports", "lower exports left {} in", "higher exports took {} out"),
    "runs": (-1, "Refinery runs", "lower refinery runs left {} in", "higher refinery runs took {} out"),
}


def _account(ev: Evidence, t: Track | None) -> tuple[Table | None, str | None]:
    """Where a stock gap came from. Stocks change by what comes in less what goes out, so the gaps of those lines add up to it."""
    if t is None or t.path is None:
        return None, None
    crude = t.product == "CRUDE"                                         # EIA publishes a full weekly crude balance for the country only
    region = "US" if crude else t.region if t.region in F.FULL_REGIONS else ev.subject.area
    whole = ev.track("stocks", region)
    if whole is None or whole.path is None:
        return None, None
    h = whole.path.worst if whole.abnormal(ev.limit) else whole.path.widest
    whole_country = ("production", "imports", "spr_release", "exports", "runs") if crude else ("production", "imports", "demand", "exports")
    lines = whole_country if region == "US" else ("production", "imports", "outflow")
    parts = {m: ev.track(m, region) for m in lines}
    if h is None or any(x is None or x.path is None for x in parts.values()):
        return None, None
    total = float(whole.path.gap[h])
    amounts = {m: _ACCOUNT[m][0] * volume(x.path.gap, 0, h) for m, x in parts.items()}
    rest = total - sum(amounts.values())
    if not abs(rest) <= 0.5 * abs(total):                                # the paths of the lines do not add up well enough to say more
        return None, None
    rows = [(_ACCOUNT[m][1], "MMbbl", None, [est(v)]) for m, v in amounts.items()]
    rows += [("Not explained by the method", "MMbbl", None, [est(rest)]), (f"Gap in {whole.name}", "MMbbl", whole.id, [est(total)])]
    large = [(m, v) for m, v in sorted(amounts.items(), key=lambda x: -abs(x[1])) if abs(v) >= 0.15 * abs(total)][:3]
    said = X.join([_ACCOUNT[m][2 if v > 0 else 3].format(X.amount(v, "MMbbl")) for m, v in large])
    when = week_text(ev.weeks[h])
    text = f"Set against their expected paths up to {when}, {said}. The total for {whole.name} was {gap(whole, h)} the path. This is an addition, not a cause." if large else None
    return Table(f"Where the gap in {whole.name} came from, up to {when}", [("Contribution", None)], rows), text


STEPS = (before, shock, production, movements, stocks)
