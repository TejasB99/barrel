"""Steps 6 to 10 of an autopsy: prices, comparison regions, lead and lag, signals at the time, and recovery.

The rules of ``autopsy_supply`` hold here too: three columns that stay apart, and readings that say
"that fits". A comparison between places is the only evidence for a cause that BARREL works out itself.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..core.calendar import release_for
from ..core.taxonomy import PADDS, REFINING_DISTRICTS, REGIONS, DataClass
from ..store.edition import left_out
from . import autopsy_paths as AP
from . import brief_text as X
from . import pricing as P
from . import replay as R
from . import signal_features as F
from .autopsy_evidence import Alert, Evidence, Extreme
from .autopsy_series import BIG_MOVE, Monthly, Quote, Track
from .autopsy_supply import beyond_plant, senders
from .autopsy_words import (
    NO_SOURCE, Cell, Point, Step, Table, at, begin, claims, der, est, facts, gap, gap_text, located, matched, money, multiple, names, number, off_path, on, place, price_moved,
    strength, their, week_text, weeks_text, why_empty,
)
from .lineage import series_ref

TIGHT = 60.0                            # from this score on, BARREL calls a market tight
CLOSE = 4                               # weeks; two changes further apart may have different causes
LEAD = 60                               # days; news older than that did not run ahead of a report
COMMON, RARE = 25.0, 10.0               # percent of weeks with as many alerts
#: "One in five" in the text of step 9: on 75 dates between 2013 and 2026 without a documented shock, the market followed 21% of 218 standing alerts. A test measures it again.
TOO_SMALL = " This refinery is too small to explain the whole gap."
GROUPS = {"refining": "refining", "wells": "crude output", "stocks": "stocks", "demand": "demand", "trade": "trade", "outflow": "outflow", "reserve": "the strategic reserve"}


# ---------------------------------------------------------------------------
# 6. Prices
# ---------------------------------------------------------------------------
NO_SPOT = "This public edition has no spot prices"


def prices(ev: Evidence) -> Step:
    ranked, is_public = ev.ranked_quotes, ev.repo.edition == "public"
    if not ranked:
        return Step("prices", "Prices", "How did prices respond?", f"{NO_SPOT}." if is_public else "EIA has no prices for this product in these weeks.",
                    [Point(str(left_out()), "data")] if is_public else [], [], [], "There is no price to explain.")
    pump = next((q for q in ranked if q.kind == "retail"), None)
    points = [_price_point(q) for q in ranked[:4]] + ([_price_point(pump)] if pump is not None and pump not in ranked[:4] else []) + facts(ev, "prices")
    points.append(Point(f"EIA asks filling stations for these prices every Monday. {left_out()}" if is_public else "Traders saw these prices on the day itself. EIA posts them some days later.", "data"))
    cause = claims(ev, "prices")
    return Step("prices", "Prices", "How did prices respond?", _price_finding(ev), points, _price_reading(ev), cause, why_empty(ev, cause), _price_table(ev),
                [q.id for q in ranked[:3]])


def _price_finding(ev: Evidence) -> str:
    """The price that tells most, and a warning when EIA has none from the region itself."""
    s = ev.subject
    none = NO_SPOT if ev.repo.edition == "public" else f"EIA has no spot price of {F.product_name(s.product)}{'' if s.region == 'US' else f' for {place(s.area)}'}"
    if not ev.telling:
        if not ev.has_market:
            return f"{none}, and {'pump prices' if none == NO_SPOT else 'the closest prices'} moved no more than they often do."
        text, q = "No price near the event moved far more than it often does.", ev.common_quote
        return text if q is None else f"{text} {q.name} {price_moved(q)} by {X.day(q.after.index[q.peak])}, but {matched(q)} matched that."
    lead = ev.telling[0]
    times = lead.times(lead.peak)
    text = f"{lead.name} {price_moved(lead)} by {X.day(lead.after.index[lead.peak])}{f', {multiple(times)} the usual change' if times else ''}."
    text += f" Before that it stood well {'above' if lead.high else 'below'} its usual level." if lead.eased else ""
    return text if ev.has_market else f"{text} {none}, so this is the closest one."


def _price_table(ev: Evidence) -> list[Table]:
    quotes = [q for q in ev.ranked_quotes if q.kind != "retail"]
    if not quotes:
        return []
    rows = [(q.name, q.unit, q.id, [Cell(number(q.start), None, q.data_class, _price_ref(q, 0)), *(der(q.change(n)) for n in q.steps), der(q.change(q.peak)),
                                    on(q.after.index[q.peak]), der(q.times(q.peak)), der(q.rare)]) for q in quotes]
    return [Table(f"Change from {X.day(quotes[0].after.index[0])}, the last trading day before the {ev.price_mark}",
                  [("Before", None), ("After 1 day", None), ("After 5 days", None), ("After 20 days", None), (f"Largest change in {quotes[0].window} days", None), ("On", None),
                   ("Largest change", "times the usual"), ("Earlier stretches that matched it", "%")], rows)]


def _price_ref(q: Quote, n: int) -> str | None:
    return series_ref(q.key, q.after.index[n]) if q.key and n < len(q.after) else None


def _price_point(q: Quote) -> Point:
    day, times = q.after.index[q.peak], q.times(q.peak)
    if not q.peak:
        return Point(f"{q.name} did not change from {money(q, q.start, X.level)}.", "data", q.data_class, _price_ref(q, 0), f"{day:%Y-%m-%d}")
    text = f"{q.name} {price_moved(q)}, from {money(q, q.start, X.level)} on {X.day(q.after.index[0])} to {money(q, float(q.after.iloc[q.peak]), X.level)} on {X.day(day)}."
    if times:
        text += f" That is {multiple(times)} the usual change over as many {'weeks' if q.kind == 'retail' else 'days'}." if times >= 1.2 else " That is no more than usual."
        text += f" {X.capital(matched(q))} matched that." if q.large and q.rare is not None else ""
    if q.eased:
        text += f" Its usual level, the middle of the year before, was {money(q, q.level, X.level)}."
    return Point(text, "data", DataClass.DERIVED, _price_ref(q, q.peak), f"{day:%Y-%m-%d}")


def _price_reading(ev: Evidence) -> list[str]:
    big = ev.telling
    if ev.repo.edition == "public":
        return ["A pump price also holds taxes and the costs of the station, and it is an average for the country. So it cannot say whether this region or the whole oil market was behind a move, "
                "or whether the market expected the event."]
    out = [_difference_reading(q) for q in big if q.group in {"location", "product"}]
    brent = next((q for q in big if q.id == "WTI_BRENT"), None)
    if brent is not None:
        out.append(_brent_reading(brent))
    crude = next((q for q in ev.quotes if q.id == "WTI"), None)
    crack = next((q for q in big if q.group in {"crack", "margin"}), None)
    if crack is not None:
        out.append(_margin_reading(crack, crude))
    elif crude is not None and crude in big:
        out.append(_crude_reading(crude))
    if big and not out:
        margin = next((q for q in ev.quotes if q.group in {"crack", "margin"}), None)
        out.append("The price itself moved, but not its margin over crude. That fits news for the whole oil market, not for this product or this region alone."
                   if margin is not None and not margin.large else "The price itself moved. These figures cannot say whether this region or the whole oil market was behind it.")
    if big and (crowd := ev.crowd(max(q.after.index[q.peak] for q in big))):              # an event that came after the prices moved has no part in it
        so = "the change need not belong to this event alone" if ev.subject.event else "each of them can have had a part in this move"
        out.append(f"Other events ran in the same weeks: {names(ev, crowd)}. Prices react to all of them at once, so {so}.")
    out = out or ["Prices near the event give no clear sign of a shortage. The market may have expected the event, or judged it small." if ev.common_quote is None else
                  "The largest change is of a size that comes often. So these prices alone give no clear sign of a shortage."]
    if (far := next((q for q in ev.ranked_quotes if q.big and q not in big and q.group == "location"), None)) is not None:
        out.append(f"{far.name} moved far more than usual too, but prices {located(_market(ev.driver(far).place))} drove that. So it says little about this story.")
    return out


def _difference_reading(q: Quote) -> str:
    """Which side of a price difference gained, and what that fits. A difference that came back from an unusual level tells of a strain that ended."""
    legs, places = [P.PRICES[leg] for leg, _ in P.SPREADS[q.id].legs], q.group == "location"
    first, second = (_market(x.place) if places else x.short.split(" ", 1)[1] for x in legs)              # "USGC jet" without its place
    if q.eased:
        dear, cheap = (first, second) if q.high else (second, first)
        fits = f"a shortage {located(dear)} that eased, or a surplus {located(cheap)}" if places else f"a shortage of {dear} that eased, or a surplus of {cheap}"
        return f"{q.name} came back toward its usual level. That fits {fits} that cleared."
    up, down = (first, second) if q.change(q.peak) > 0 else (second, first)
    if places:
        return f"Prices {located(up)} gained on {down}. That fits supply that was shorter {located(up)}, or too much oil {located(down)}."
    return f"{X.capital(up)} gained on {down}. That fits {up} that was harder to get than {down}, or {down} in ample supply."


def _brent_reading(q: Quote) -> str:
    """WTI against Brent: crude inside the United States against crude abroad."""
    if q.eased:
        return "WTI − Brent came back toward its usual level. That fits " + (
            "a shortage of crude inside the United States that eased, or a surplus abroad that cleared." if q.high
            else "a shortage of crude abroad that eased, or a surplus inside the United States that cleared.")
    return "Brent gained on WTI. That fits supply that was shorter abroad, or too much crude inside the United States." if q.change(q.peak) < 0 \
        else "WTI gained on Brent. That fits supply that was shorter inside the United States, or more crude abroad."


def _crude_reading(q: Quote) -> str:
    if q.eased:
        return "Crude fell back from an unusual height. That fits a threat to crude supply that passed, or weaker demand." if q.high \
            else "Crude recovered from an unusual low. That fits a surplus that cleared, or demand that came back."
    return "Crude itself rose. That fits a threat to crude supply." if q.change(q.peak) > 0 else "Crude itself fell. That fits weaker demand for crude, or more supply of it."


def _margin_reading(crack: Quote, crude: Quote | None) -> str:
    """What refining margins say next to crude, read on the day on which the margin moved most."""
    if crack.eased:
        return "Refining margins came back from an unusual height. That fits a shortage of products that eased, or crude that rose faster than products." if crack.high \
            else "Refining margins came back from an unusual low. That fits a surplus of products that cleared, or less refining."
    day = crack.after.index[crack.peak]
    n = int(crude.after.index.searchsorted(day, side="right")) - 1 if crude is not None else 0
    change, times = (crude.change(n) or 0.0, crude.times(n) or 0.0) if n > 0 else (0.0, 0.0)
    if crack.change(crack.peak) < 0:
        return "Refining margins narrowed. That fits products in ample supply, or crude that rose faster than products."
    if times >= BIG_MOVE and change > 0:
        return "Refining margins widened, and crude rose sharply too. That fits a shortage of products on top of a shortage of crude."
    if times >= 1.5 and change > 0:
        return "Refining margins widened, and crude rose as well. That fits a shortage of products on top of dearer crude."
    if times >= 0.5 and change < 0:
        return "Refining margins widened while crude fell. That fits a loss of refining: products get scarcer, and crude loses buyers. It also fits a surplus of crude."
    did = "rose no more than it often does" if times >= 0.5 and change > 0 else "hardly moved"
    return f"Refining margins widened while crude {did}. That fits a shortage of products and not of crude, for example after a loss of refining."


def _market(where: str) -> str:
    return f"the {where}" if where.startswith("US ") else where


# ---------------------------------------------------------------------------
# 7. Comparison regions
# ---------------------------------------------------------------------------
def comparison(ev: Evidence) -> Step:
    title, question, lead = "Regions that the event did not hit", "Did other regions do the same?", _compared(ev)
    if lead is None:
        return Step("comparison", title, question, "There is no regional figure to compare.", [], [], [], NO_SOURCE)
    h = lead.path.worst if lead.abnormal(ev.limit) else lead.path.widest
    others = [t for r in PADDS if r != lead.region and (t := ev.track(lead.measure, r, lead.product)) is not None and t.path is not None and np.isfinite(t.path.gap[h])]
    levels = _levels_by_region(ev, h)
    finding, meaning, cause = _compare(ev, lead, others, levels, h)
    cause += _district_cause(ev)
    return Step("comparison", title, question, finding, _compare_points(ev, lead, others, levels, h), meaning, cause, why_empty(ev, cause, "No comparison here supports a cause."),
                _region_table(ev, lead, h, levels), [t.id for t in [lead, *others]])


def _compared(ev: Evidence) -> Track | None:
    """The regional figure that broke furthest from its path in the main region. When none did, its stocks."""
    s = ev.subject
    second = ev.track("production", s.area) if s.product != "CRUDE" else ev.track("imports", s.area)
    found = [t for t in (ev.refining(s.area), second, ev.track("stocks", s.area)) if t is not None and t.path is not None and t.path.widest is not None]
    broke = [t for t in found if t.abnormal(ev.limit)]
    return max(broke, key=strength) if broke else next((t for t in found if t.measure == "stocks"), found[-1] if found else None)


def _compare(ev: Evidence, lead: Track, others: list[Track], levels: dict[str, float], h: int) -> tuple[str, list[str], list[Point]]:
    """The finding, its reading and the support for a cause."""
    where, when = place(lead.region), week_text(ev.weeks[h])
    if lead.region == "US" or not others:
        return f"{begin(lead)} went {gap(lead, h)} {their(lead)} path in {when}.", ["The event touched the whole country, so no region can serve as a comparison."], []
    if not lead.abnormal(ev.limit):
        return *_compare_levels(levels, lead.region, when), []
    side = np.sign(lead.path.gap[h])
    off = lambda t, way: t.steady and way * t.path.factor[h] >= AP.ABNORMAL and abs(t.path.gap[h]) >= t.path.floor
    same, against = ([t for t in others if off(t, way)] for way in (side, -side))
    if against and not same:
        return _compare_opposite(ev, lead, against, when, h)
    if not same:
        return (f"In {when}, only {where} was off its path. The other regions kept to theirs.",
                ["The change was local. A cause that the whole country shares, such as weak demand, would have touched the other regions too."],
                [_local_cause(ev, lead, h)])
    finding = f"{X.capital(X.join([place(t.region) for t in same]))} moved the same way as {where} in {when}"
    if len(same) == 1 and abs(same[0].path.gap[h]) < abs(lead.path.gap[h]):
        finding += f", but by less ({X.plain(abs(same[0].path.gap[h]), lead.unit)} against {X.amount(lead.path.gap[h], lead.unit)})"
    return f"{finding}.", ["Either the event reached more than one region, or part of the change comes from something that the regions share."], []


def _local_cause(ev: Evidence, lead: Track, h: int) -> Point:
    """Only one region moved, which supports a cause inside it. Say so when the refinery of the event is too small to be that cause."""
    return Point(f"The comparison supports a cause that is local to {place(lead.region)}. It cannot say which one.{TOO_SMALL if beyond_plant(ev, lead, h) else ''}", "comparison")


def _compare_opposite(ev: Evidence, lead: Track, against: list[Track], when: str, h: int) -> tuple[str, list[str], list[Point]]:
    """Some other region left its path on the other side. For stocks along one route, that speaks for a break in transport."""
    other = max(against, key=lambda t: strength(t, h))
    finding = f"The regions moved in opposite directions in {when}: {lead.name} were {gap(lead, h)} their path, and {other.name} were {gap(other, h)} theirs." if lead.plural else \
        f"In {when}, {lead.name} was {gap(lead, h)} its path, while {other.name} was {gap(other, h)} its own."
    shared = "A cause that the whole country shares, such as weak demand, would move them the same way."
    down, up = (lead.region, other.region) if lead.path.gap[h] < 0 else (other.region, lead.region)
    if lead.measure == "stocks" and up in senders(down):
        return finding, [f"{shared} Opposite moves fit oil that could not travel from one to the other."], [
            Point(f"The comparison supports a cause that lies between {place(up)} and {place(down)}, such as a cut route. It cannot say which one.", "comparison")]
    if lead.measure != "stocks" and lead.path.gap[h] < 0:
        return finding, [f"The change was local, and output elsewhere was higher than usual. That fits plants that stepped in. {shared}"], [_local_cause(ev, lead, h)]
    return finding, [f"{shared} So the change did not hit every region alike."], []


def _compare_points(ev: Evidence, lead: Track, others: list[Track], levels: dict[str, float], h: int) -> list[Point]:
    points, week = [off_path(ev, lead, h)], (f"{ev.weeks[h]:%Y-%m-%d}", ev.published(ev.weeks[h]))
    if others:
        low, high = (pick(others, key=lambda t: t.path.gap[h]) for pick in (min, max))
        said = [f"{X.signed(float(t.path.gap[h]), lead.unit)} ({REGIONS[t.region].short})" for t in (low, high)]
        text = f"In the same week, the gap in the other regions ran from {said[0]} to {said[1]}, in {'points' if lead.unit == '%' else lead.unit}."
        points.append(Point(text, "data", DataClass.ESTIMATED, None, *week))
    if len(levels) >= 3:
        ends = sorted(levels, key=levels.get)
        said = [f"{R.versus(levels[r])} ({REGIONS[r].short})" for r in (ends[0], ends[-1])]
        text = f"Against the five-year average, {F.product_name(ev.subject.product)} stocks in that week ran from {said[0]} to {said[1]}."
        points.append(Point(text, "data", DataClass.DERIVED, None, *week))
    return points + _district_points(ev)


def _levels_by_region(ev: Evidence, h: int) -> dict[str, float]:
    """Stocks of each PADD against the five-year average in one week, in percent."""
    out = {}
    for r in PADDS:
        t = ev.track("stocks", r)
        stats = ev.season(t.key, ev.weeks[h]) if t is not None else None
        if stats and stats.get("deviation_pct") is not None:
            out[r] = float(stats["deviation_pct"])
    return out


def _compare_levels(levels: dict[str, float], region: str, when: str) -> tuple[str, list[str]]:
    """The finding for a slow change: which regions stood far from normal in the same week."""
    mine = levels.get(region)
    if mine is None or abs(mine) < 10:
        return f"No region stands out in {when}.", ["The regions moved much as they usually do."]
    word, side = "low" if mine < 0 else "high", np.sign(mine)
    others = [r for r in levels if r != region]
    same = [r for r in others if side * levels[r] >= 5]
    if not same:
        return (f"Stocks were {word} {located(place(region))} only ({R.versus(mine)} the five-year average in {when}).",
                ["The change was local. A cause that the whole country shares would show in the other regions too."])
    most = side * mine >= max(side * levels[r] for r in others)
    finding = f"Stocks were {word} in {X.count(len(same) + 1)} of {X.count(len(levels))} regions in {when}"
    finding += f", and {'lowest' if mine < 0 else 'highest'} against normal {located(place(region))}." if most else "."
    return finding, ["The change was shared, so a cause that several regions have in common fits better than a local one."]


def _region_table(ev: Evidence, lead: Track, h: int, levels: dict[str, float]) -> list[Table]:
    s, rows = ev.subject, []
    share = lambda t: None if t is None or t.path is None or not t.path.expected[h] else 100.0 * t.path.gap[h] / t.path.expected[h]
    hard = "runs" if lead.measure == "runs" else "utilization"
    for r in PADDS:
        used, made, held = ev.track(hard, r, "CRUDE"), ev.track("production", r) if s.product != "CRUDE" else ev.track("imports", r), ev.track("stocks", r)
        first = share(used) if hard == "runs" else used.path.gap[h] if used and used.path else None
        cells = [est(first), est(share(made)), est(share(held)), der(levels.get(r))]
        if any(c.value is not None for c in cells):
            rows.append((REGIONS[r].name, None, held.id if held else None, cells))
    columns = [("Refinery runs", "%") if hard == "runs" else ("Refinery utilization", "points"), ("Production" if s.product != "CRUDE" else "Imports", "%"), ("Stocks", "%"),
               ("Stocks against the five-year average", "%")]
    return [Table(f"Gaps to the expected path in {week_text(ev.weeks[h])}", columns, rows)] if rows else []


def _district_month(ev: Evidence) -> tuple[int, Monthly, Monthly] | None:
    """The month in which one large refining district lost most, with that district and the one that did best."""
    found = [(d, m) for d in ev.districts for m in range(len(d.path.gap)) if np.isfinite(d.path.gap[m])]
    if not found:
        return None
    worst, m = min(found, key=lambda x: x[0].path.gap[x[1]] * x[0].size)
    rest = [d for d in ev.districts if d is not worst and len(d.path.gap) > m and np.isfinite(d.path.gap[m])]
    return (m, worst, max(rest, key=lambda d: d.path.gap[m])) if rest and worst.path.abnormal[m] and worst.path.gap[m] < 0 else None


def _district_points(ev: Evidence) -> list[Point]:
    found, out = _district_month(ev), []
    if found is None:
        return []
    m, *both = found
    month = (ev.subject.start - pd.offsets.MonthEnd(1)) + pd.offsets.MonthEnd(m + 1)
    for d in both:
        text = f"Refineries in the {d.name} district ran at {X.level(float(d.path.actual[m]), '%')} in {month:%B %Y}, {gap_text(float(d.path.gap[m]), '%')} their expected path."
        out.append(Point(text, "data", DataClass.ESTIMATED, series_ref(d.keys[0], month), f"{month:%Y-%m-%d}", f"{release_for('M', month.date()).at:%Y-%m-%d}"))
    return out


def _district_cause(ev: Evidence) -> list[Point]:
    found = _district_month(ev)
    if found is None or found[2].path.factor[found[0]] <= -1:            # the best district fell too, so there is no contrast
        return []
    m, worst, best = found
    return [Point(f"{worst.name} refineries fell far below their path while {best.name} refineries did not. Both districts lie {located(place(ev.subject.area))}, "
                  f"so weak demand there would touch both. The comparison supports a cause that hit one place and not the other.{_not_this_plant(ev, worst, m)}", "comparison")]


def _not_this_plant(ev: Evidence, d: Monthly, m: int) -> str:
    """A warning when the refinery of the event cannot be what hit a district: it stands somewhere else, or it is too small."""
    e = ev.subject.event
    if e is None or e.kind != "refinery":
        return ""
    own = next((r for r in e.regions if r in REFINING_DISTRICTS), d.id)
    if own != d.id:
        return " The refinery of this event stands in another district, so it cannot be that cause."
    return TOO_SMALL if ev.plant is not None and abs(float(d.path.gap[m])) >= 200.0 * ev.plant.size / d.size else ""


# ---------------------------------------------------------------------------
# 8. Lead and lag
# ---------------------------------------------------------------------------
def order(ev: Evidence) -> Step:
    first: dict[str, Track] = {}
    for t in ev.nearby:
        first.setdefault(t.group, t)
    queue, lead, far = sorted(first.values(), key=lambda t: t.path.first), ev.lead_quote, ev.extreme
    week = lambda t: ev.weeks[t.path.first]
    points = [at(ev, t, t.path.first, f"{X.capital(GROUPS[t.group])}: the first gap was in {t.name}, in {week_text(week(t))}.", DataClass.ESTIMATED) for t in queue[:5]]
    ahead = None if lead is None or not queue else (pd.Timestamp(ev.published(week(queue[0]))) - lead.half).days
    if lead is not None:
        text = f"Prices: {lead.name} had made half of its largest move by {X.day(lead.half)}"
        text += f", {_days_text(ahead)} EIA published the first figure that left its path." if ahead is not None and abs(ahead) <= LEAD else "."
        points.append(Point(text, "data", DataClass.DERIVED, None, f"{lead.half:%Y-%m-%d}"))
    if far is not None and abs(far.pct - far.before) >= 5:
        points.append(at(ev, ev.home, far.row - 1, f"{begin(ev.home)} stood {far.word} against the five-year average in {week_text(far.week)}.", DataClass.DERIVED))
    points += [Point(p.text, "data", DataClass.DERIVED) for p in ev.pairs]
    rows = [(begin(t), t.unit, t.id, [on(week(t)), on(pd.Timestamp(ev.published(week(t)))), der((week(t) - ev.subject.start).days),
                                      Cell(None, "above" if t.path.gap[t.path.first] > 0 else "below")]) for t in ev.moved[:12]]
    table = Table("When each figure left its expected path", [("Week to", None), ("Published on", None), ("Days after the start", "days"), ("Side of the path", None)], rows)
    finding, meaning = _order_finding(ev, queue, lead, far)
    if ahead is not None and 0 < ahead <= LEAD:
        meaning.append("Prices moved before the report. Traders act on news from the field, and the weekly figures confirm it later.")
    if any(p.best is not None for p in ev.pairs):
        meaning.append("The link in earlier years shows what tends to move together or come first. It does not show that one causes the other. "
                       "Both can follow the season, the weather or prices.")
    return Step("order", "Lead and lag", "What moved first, and what followed?", finding, points, meaning, [],
                "An order in time and a correlation are association. Neither shows a cause.",
                [table] if rows else [], [t.id for t in queue[:3]] or [t.id for t in ev.stocks[:1]])


def _days_text(n: int) -> str:
    return "on the day that" if n == 0 else f"{X.count(abs(n))} day{'' if abs(n) == 1 else 's'} {'before' if n > 0 else 'after'}"


def _kind(ev: Evidence, t: Track) -> str:
    """One kind of activity in words. Crude and products each have stocks, so say which ones, unless both moved in that week."""
    together = {x.product for x in ev.nearby if x.group == "stocks" and x.path.first == t.path.first}
    return GROUPS[t.group] if t.group != "stocks" or len(together) > 1 else f"{F.product_name(t.product)} stocks"


def _order_finding(ev: Evidence, queue: list[Track], lead: Quote | None, far: Extreme | None) -> tuple[str, list[str]]:
    if len(queue) > 1:
        start = queue[0].path.first
        opened, later = [t for t in queue if t.path.first == start], [t for t in queue if t.path.first > start]
        finding = f"The first gap{'s' if len(opened) > 1 else ''} opened in {X.join([_kind(ev, t) for t in opened])}, in {week_text(ev.weeks[start])}."
        if not later:
            return finding, ["Weekly data cannot show an order inside one week."]
        weeks = later[0].path.first - start
        return f"{finding} {X.capital(_kind(ev, later[0]))} followed {weeks_text(weeks)} later.", [_order_reading(ev, opened, later[0])]
    if lead is not None and far is not None and abs(far.pct - far.before) >= 5 and far.week > lead.half:
        weeks = (far.week - lead.half).days // 7
        if not weeks:
            return f"Prices and stocks moved in the same week, by {X.day(lead.half)}.", ["Weekly data cannot show an order inside one week."]
        return (f"Prices made half of their move by {X.day(lead.half)}. Stocks stood {far.word} against normal about {weeks_text(weeks)} later.",
                ["Prices moved while stocks were still changing. That fits a market that saw the shortage or the surplus coming."])
    if not queue:
        return "No weekly figure near the event left its path, so there is no order to show.", ["The effect was small beside the usual noise, or too slow to have a first week."]
    t = queue[0]
    if len(ev.nearby) == 1:
        return f"Only {t.name} left {their(t)} path, in {week_text(ev.weeks[t.path.first])}. So there is no order to show.", ["One figure alone can also leave its path by chance."]
    return f"Only {GROUPS[t.group]} left the expected path, from {week_text(ev.weeks[t.path.first])} on.", ["The change stayed in one part of the supply chain."]


#: What it fits when refining moved first and stocks followed: whether refining fell, whether the stocks are crude, and whether they fell.
_THEN = {
    (True, False, True): "That fits a loss of supply that tanks then had to cover.",
    (True, False, False): "But the product did not run short, because its stocks rose. That fits lower use, or supply from elsewhere.",
    (True, True, False): "That fits crude that refineries could not take, and that went into tanks.",
    (True, True, True): "But crude did not back up, because its stocks fell too. That fits less crude on offer.",
    (False, False, False): "That fits extra output that went into tanks.",
    (False, True, True): "That fits refineries that drew crude out of tanks.",
}


def _order_reading(ev: Evidence, opened: list[Track], then: Track) -> str:
    """What the order of refining and stocks in the main region fits. Without the two, what the first gaps and the next one fit."""
    refining, held = (next((t for t in ev.nearby if t.group == group and ev.main(t)), None) for group in ("refining", "stocks"))
    both = refining is not None and held is not None and refining.path.first != held.path.first
    if (abs(held.path.first - refining.path.first) if both else then.path.first - opened[0].path.first) > CLOSE:
        return "The two lie far apart in time, so they may have different causes."
    if not both:
        if "US" not in {ev.subject.region, then.region} and not any(t.region == "US" or ev.main(t) == ev.main(then) for t in opened):
            return "The two gaps opened in different regions, so they need not belong together."
        return "The order fits a change that spread from one part of the supply chain to the next."
    what = f"{F.product_name(held.product)} stocks"
    if held.path.first < refining.path.first:
        return f"{X.capital(what)} moved before refining. That fits a break in transport or a change in use, not lost refining."
    fell = lambda t: bool(t.path.gap[t.path.first] < 0)
    return f"Refining moved before {what}. " + _THEN.get((fell(refining), held.product == "CRUDE", fell(held)),
                                                         "Those stocks then went the other way than refining alone would take them.")


# ---------------------------------------------------------------------------
# 9. Signals at the time
# ---------------------------------------------------------------------------
def signals(ev: Evidence) -> Step:
    from . import anomalies as A

    s, title, question, record = ev.subject, "Signals at the time", "Would BARREL's signals have warned before the event?", ev.alerts
    if record is None:
        why = f"BARREL does not watch {F.product_name(s.product)} for unusual weeks." if ev.watched is None else f"BARREL's alerts start in {A.HISTORY_START.year}."
        return Step("signals", title, question, f"{why} So this event cannot test them.", [], [], [], "A signal is not a cause.")
    right = [a for a in record.found if a.standing and _came_true(ev, a)]
    rank = lambda a: (a not in right, a.region != s.region)              # the ones that speak about this story come first
    standing = sorted((a for a in record.found if a.standing), key=rank)
    new = sorted((a for a in record.found if not a.standing), key=lambda a: (a.first, *rank(a)))
    n, share, score = len(standing), record.share(len(standing)), _score(ev)
    tight = score is not None and score[0] >= TIGHT and (ev.sudden or (ev.extreme is not None and ev.extreme.down))        # a tight market is no warning of a glut
    rows = [(a.text, None, a.line if a.line in ev.tracks else None, [Cell(None, "Yes" if a.standing else "No"), on(ev.alert_weeks[a.first]),
                                                                     on(pd.Timestamp(ev.published(ev.alert_weeks[a.first])))]) for a in (standing + new)[:12]]
    table = Table("Alerts around the event", [("On before the event", None), ("Week to", None), ("Published on", None)], rows)
    lines = [a.line for a in (right or new or standing) if a.line in ev.tracks]
    return Step("signals", title, question, _signal_finding(ev, right, n, score[0] if tight else None), _signal_points(ev, right, standing, new, share)
                + ([score[1]] if score else []),
                _signal_reading(ev, right, n, share, tight), [], "A signal that comes first is not a cause. It can only say that conditions were already unusual.",
                [table] if rows else [], list(dict.fromkeys(lines))[:3])


def _signal_points(ev: Evidence, right: list[Alert], standing: list[Alert], new: list[Alert], share: float) -> list[Point]:
    from . import anomalies as A

    n, then, usual = len(standing), (f"{ev.seen:%Y-%m-%d}", ev.published(ev.seen)), round(ev.alerts.usual)
    what = F.product_name(ev.watched) + ("" if ev.watched == "CRUDE" else " and refining")
    text = f"{X.capital(X.count(n))} alert{'' if n == 1 else 's'} on {what} near the event stood in the last report before it "
    points = [Point(f"{text}({week_text(ev.seen)}, published on {X.day(pd.Timestamp(then[1]))}).", "data", DataClass.DERIVED, None, *then)]
    for a in standing[:4]:
        text = f"{a.text}{'. The later move went the same way' if a in right else ''}."
        points.append(Point(text, "data", DataClass.DERIVED, series_ref(a.key, ev.seen) if a.key else None, *then))
    since = "In the five years before" if len(ev.alerts.counts) >= 260 else f"Since {A.HISTORY_START:%B %Y}"
    text = f"{since}, an ordinary week had about {X.count(usual)} such alert{'' if usual == 1 else 's'}"
    points.append(Point(text + (f", and {_weeks_with(share)} had at least {X.count(n)}." if n else "."), "data", DataClass.DERIVED))
    if n:
        points.append(Point("In ordinary times the market then follows about one standing alert in five. So one on the right side can be chance.", "data", DataClass.DERIVED))
    if new:
        week = ev.alert_weeks[new[0].first]
        public = pd.Timestamp(ev.published(week))
        after = (public - ev.subject.start).days
        text = f"The first new alert came with the report of {X.day(public)}, {X.count(after)} day{'' if after == 1 else 's'} after the start. {new[0].text}."
        points.append(Point(text, "data", DataClass.DERIVED, series_ref(new[0].key, week) if new[0].key else None, f"{week:%Y-%m-%d}", f"{public:%Y-%m-%d}"))
    return points


def _weeks_with(share: float) -> str:
    return "no week" if share == 0 else "less than 1% of weeks" if share < 1 else f"{share:.0f}% of weeks"


def _came_true(ev: Evidence, a: Alert) -> bool:
    """Whether the figure then moved further from its path in the direction of the alert."""
    t = ev.tracks.get(a.line)
    h = t.path.widest if t is not None and t.path is not None else None
    return h is not None and a.side * t.path.factor[h] >= 1.0


def _score(ev: Evidence) -> tuple[float, Point] | None:
    """The tightness score before the event, and a statement with its height afterwards."""
    from . import tightness as T

    product = ev.watched
    region = ev.subject.region if F.supported(product, ev.subject.region) else ev.subject.area
    if not F.supported(product, region):
        return None
    score = T.history(ev.whole, product, region)["score"]
    then, after = score.get(ev.seen), score.reindex(ev.weeks[: ev.limit])
    if then is None or not np.isfinite(then) or not after.notna().any():
        return None
    top = after.idxmax()
    text = (f"The tightness score for {F.product_name(product)} {located(place(region))} was {then:.0f} of 100 in that report. "
            f"Its highest later value was {after[top]:.0f}, in {week_text(top)}.")
    return float(then), Point(text, "data", DataClass.DERIVED, None, f"{top:%Y-%m-%d}", ev.published(top))


def _signal_finding(ev: Evidence, right: list[Alert], n: int, tight: float | None) -> str:
    """``tight`` is the tightness score when it was high enough to be a warning."""
    from . import tightness as T

    if right:
        some = "The one standing alert was" if n == 1 else f"{X.capital(X.count(len(right)))} of {X.count(n)} standing alerts {'was' if len(right) == 1 else 'were'}"
        verdict = "Not the event itself" if ev.sudden else "In part" if 2 * len(right) > n else "Hardly"
        return f"{verdict}. {some} on the side that the market then moved to."
    if not n:
        text = "No. No alert near the event stood in the last report before it."
    else:
        text = "No. The one standing alert did not point to what followed." if n == 1 else \
            f"No. {'Neither' if n == 2 else 'None'} of the {X.count(n)} standing alerts pointed to what followed."
    return text + (f" But the tightness score already read {tight:.0f} of 100 ({T.band(tight)[1].lower()})." if tight is not None else "")


def _signal_reading(ev: Evidence, right: list[Alert], n: int, share: float, tight: bool) -> list[str]:
    out = []
    if ev.sudden:
        out.append("A storm or an outage leaves no trace in weekly figures before it happens. So no method that reads only those figures can warn of it. "
                   "Alerts show how strained the market was, and how fast the effect reached the data.")
    elif 2 * len(right) > n and share < COMMON:
        out.append("The market was already unusual before the start. That fits a slow change, which leaves marks in the data before it makes news.")
    elif tight:
        out.append("The level of stocks was the warning here, not a sudden change. The tightness score reads levels. The alerts read what is unusual for the time of year.")
    if n and share >= COMMON:
        out.append("That many alerts are common, so they were weak evidence at the time.")
    elif right and share < RARE:
        out.append("That many alerts are rare, so they were worth a closer look at the time.")
    return out or ["A few alerts among many figures are weak evidence, even on the right side." if right else "The weekly figures gave no reason to expect a change."]


# ---------------------------------------------------------------------------
# 10. Recovery
# ---------------------------------------------------------------------------
def recovery(ev: Evidence) -> Step:
    moved = sorted(ev.moved, key=lambda t: (not ev.main(t), -strength(t)))
    back, open_ = [t for t in moved if t.path.back is not None], [t for t in moved if t.path.back is None]
    points = []
    for group in ("refining", "stocks", "trade", "wells", "outflow", "demand"):
        if (t := next((t for t in back if t.group == group), None)) is not None:
            text = f"{begin(t)} had closed the gap to {their(t)} expected path in {week_text(ev.weeks[t.path.back])}, {weeks_text(t.path.back - t.path.first)} after it opened."
            points.append(at(ev, t, t.path.back, text, DataClass.ESTIMATED))
    for t in open_[:2]:
        text = f"{begin(t)} had not closed the gap by {week_text(ev.weeks[-1])}, the last week covered here."
        points.append(at(ev, t, ev.ahead - 1, text, DataClass.ESTIMATED))
    level = _level_back(ev)
    if level or (not points and ev.extreme is not None):
        points.append(level[0] if level else _level_now(ev))
    for q in [q for q in ev.telling if q.back is not None][:2]:
        points.append(Point(f"{q.name} was back within its usual distance of the starting price on {X.day(q.back)}.", "data", DataClass.DERIVED, None, f"{q.back:%Y-%m-%d}"))
    rows = [(begin(t), t.unit, t.id, [on(ev.weeks[t.path.first]), est(t.path.gap[t.path.worst]), on(ev.weeks[t.path.worst]),
                                      Cell(None, X.day(ev.weeks[t.path.back]) if t.path.back is not None else "Not yet"),
                                      der(None if t.path.back is None else t.path.back - t.path.first)]) for t in moved[:12]]
    table = Table("How long each gap lasted", [("Gap opened, week to", None), ("Widest gap", None), ("Widest in the week to", None), ("Gap closed, week to", None),
                                               ("Weeks open", "weeks")], rows)
    finding, meaning = _recovery_finding(ev, moved, back, open_, level)
    if ev.next_shock is not None and any(t.path.back is None or t.path.back >= ev.until_shock for t in moved):
        meaning.append(f"{ev.title(ev.next_shock)} came before every gap had closed. So part of the time to recover can belong to that.")
    return Step("recovery", "Recovery", "How long did it take to return to normal?", finding, points, meaning, [],
                "These figures show when each line came back, not why. Repairs, imports and lower use can all help.", [table] if rows else [],
                [t.id for t in moved[:3]] or [t.id for t in ev.stocks[:2]])


def _recovery_finding(ev: Evidence, moved: list[Track], back: list[Track], open_: list[Track], level: tuple[Point, str, str] | None) -> tuple[str, list[str]]:
    if level and (not moved or (not ev.sudden and not any(t is ev.home for t in moved))):        # a slow change shows in the level of stocks, not in one week
        return level[1], [level[2]]
    if not moved:
        level = "" if ev.extreme is None else f", and {ev.home.name} kept about the same distance from the five-year average"
        return f"No weekly figure left its expected path{level}. So there is nothing to recover from.", ["The effect, if any, was too small or too slow to measure here."]
    lead = moved[0]
    finding = f"{begin(lead)} needed {weeks_text(lead.path.back - lead.path.first)} to close the gap." if lead.path.back is not None else \
        f"{begin(lead)} had not closed the gap after {weeks_text(ev.ahead - lead.path.first)}."
    if len(moved) > 1:
        finding += f" {X.capital(X.count(len(back))) if back else 'None'} of {X.count(len(moved))} gaps had closed within {weeks_text(ev.ahead)}."
    return finding, [_recovery_reading(ev, back, open_)]


def _level_back(ev: Evidence) -> tuple[Point, str, str] | None:
    """When the main stocks were back where they stood against the five-year average: a statement, a finding and a reading."""
    home, far = ev.home, ev.extreme
    if far is None or abs(far.pct - far.before) < 5:
        return None
    if far.back is not None:
        text = f"Against the five-year average, {home.name} were back where they stood before the event in {week_text(far.back)}, "
        text += f"{weeks_text((far.back - far.week).days // 7)} after the {far.word} point."
        return at(ev, home, ev.weeks.get_loc(far.back), text,
                  DataClass.DERIVED), text, "Stocks came back to where they started. That fits a passing shock, or other flows that made up for it."
    now = _level_now(ev)
    reading = "Stocks ended nearer to normal than they started. That fits a market that had time to adjust." if abs(far.last) < abs(far.before) else \
        "Stocks had not come back to where they started. That fits a lasting change, or a slow repair."
    return now, now.text, reading


def _level_now(ev: Evidence) -> Point:
    """Where the main stocks stood at the end, against where they stood before the event."""
    home, far = ev.home, ev.extreme
    text = (f"{begin(home)} were {R.versus(far.last)} the five-year average in {week_text(ev.weeks[-1])}, the last week covered here. "
            f"Before the event they stood {R.versus(far.before)} it.")
    return at(ev, home, ev.ahead - 1, text, DataClass.DERIVED)


def _recovery_reading(ev: Evidence, back: list[Track], open_: list[Track]) -> str:
    """What the return fits, read in the main region where it can be."""
    last = lambda group: max((t for t in back if t.group == group and ev.main(t)), key=lambda t: (t.product == ev.subject.product, t.path.back), default=None)
    if any(t.group == "refining" and ev.main(t) for t in open_):
        return "Refining had not come back by the end of the weeks covered. That fits damage, a closure or weak demand that lasts."
    refining, held = last("refining"), last("stocks")
    if refining is not None and held is not None and held.path.back != refining.path.back:
        drew, what = held.path.gap[held.path.worst] < 0, f"{F.product_name(held.product)} stocks"
        if held.path.back > refining.path.back:
            taken = "once refineries take the oil." if held.product == "CRUDE" else "once use runs above supply."
            return f"Refining came back before {what} did. That is the usual order, because tanks {'fill again only once supply runs above use.' if drew else f'empty again only {taken}'}"
        return f"{X.capital(what)} came back before refining did. That fits " + ("help from imports, other regions or lower use." if drew else "buyers elsewhere who took the extra oil.")
    if open_ and not back:
        return "Nothing came back in the time covered. That fits a lasting change, not a passing shock."
    return "Most of the change passed. That fits a shock with an end, not a lasting change." if len(back) >= len(open_) else \
        "Much of the change lasted. That fits a new situation, not a passing shock."


STEPS = (prices, comparison, order, signals, recovery)
