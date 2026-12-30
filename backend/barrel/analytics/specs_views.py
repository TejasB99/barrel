"""What the gasoline screen draws: the map, the calendar, the changes between two dates and the grades of each region.

Every function takes a repo and returns plain dicts. The words and numbers in them are final, so the screen only draws.
One area and one blend are in ``specs_answers.py``.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from math import inf

from ..core.calendar import EASTERN
from ..core.taxonomy import PADDS, REGIONS, DataClass
from ..store.repo import Repo
from .specs_areas import Area, Demand, Grade, areas, by_county, demand, grade_name, grade_of, grades, year_at
from .specs_book import LEVELS, ONE_DAY, Book, book, day_text, month_day, on_year
from .specs_check import KINDS, OCTANES, state_class, winter_swap
from .specs_engine import BASE, E10, E15, Day, Limit, Limits, Ruling, make_place, on_day, period, place_of, programs_on, strictest
from .specs_text import LEVEL_NAMES, capital, class_of, e15, limits_dict, limits_text, listed, notices, older_areas, percent, reason, short, source_dicts, waiver_dict, warnings

#: Earlier years need rules whose start dates the file does not have.
FIRST_DAY = date(2015, 1, 1)
YEARS_AHEAD = 5
DEMAND_NOTE = "EIA's figure for each state, split by county population (U.S. Census Bureau, 1 July 2025). Our estimate."
METHOD = ("An area is a group of counties with the same limits all year. In the lower 48 states the federal 9.0 psi limit applies to terminals from 1 May and "
          "to filling stations from 1 June, until 15 September. Other federal and state rules come on top. The strictest rule in season wins. "
          "A federal waiver lifts only what EPA enforces: a state limit stands until the state acts.")
WINTER_LIMIT = "Outside summer most states use the pressure classes of ASTM D4814. Its table is not public, so no limit is shown there."
SPLIT_LIMIT = ("County shares of demand follow population. They are estimates. People in big cities use less gasoline each, so reformulated areas get somewhat too much. "
               "A county that a rule covers only in part counts in full.")


# ---------------------------------------------------------------------------
# Shared pieces
# ---------------------------------------------------------------------------
def last_day(b: Book) -> date:
    return date(b.checked_on.year + YEARS_AHEAD, 12, 31)


def chosen(repo: Repo, b: Book, d: date | None) -> date:
    """The day asked for. Without one: the day of the view, or the day on which the rules were last checked. Nothing here reads the clock."""
    d = d or (repo.as_of.astimezone(EASTERN).date() if repo.as_of else b.checked_on)
    if not FIRST_DAY <= d <= last_day(b):
        raise ValueError(f"The gasoline rules cover {day_text(FIRST_DAY)} to {day_text(last_day(b))}. Choose a date between them.")
    return d


def chosen_year(repo: Repo, b: Book, year: int | None) -> int:
    """The year asked for. Without one: this year, or the next one from November on, when the last summer season is over."""
    if year is None:
        d = chosen(repo, b, None)
        return d.year + (d.month > 10)
    if not FIRST_DAY.year <= year <= last_day(b).year:
        raise ValueError(f"The gasoline rules cover {FIRST_DAY.year} to {last_day(b).year}. Choose a year between them.")
    return year


def check_level(level: str) -> None:
    if level not in LEVELS:
        raise ValueError(f"Unknown level: {level}. Choose from {', '.join(LEVELS)}.")


def quantity(value: float | None, unit: str, data_class: DataClass = DataClass.ESTIMATED, period: str | None = None, note: str | None = None) -> dict:
    return {"value": value, "unit": unit, "data_class": data_class if value is not None else DataClass.UNAVAILABLE, "period": period, "note": note}


def demand_dicts(use: Demand | None, kbd: float) -> dict:
    """Demand and its share of the country, or two blanks if no state figures were out yet."""
    if use is None:
        return {"demand": quantity(None, "kb/d", note="No state demand was published by this date."), "share": quantity(None, "%")}
    return {"demand": quantity(round(kbd, 1), "kb/d", period=str(use.year), note=DEMAND_NOTE),
            "share": quantity(round(100 * kbd / use.total, 2), "%", period=str(use.year), note="Share of US gasoline demand.")}


def of_area(use: Demand | None, area: Area) -> dict:
    return demand_dicts(use, use.of(area) if use else 0.0)


def rule_dict(b: Book, r: Ruling | None) -> dict | None:
    if r is None:
        return None
    return {"id": r.program.id, "name": capital(short(b, r.program)), "title": r.program.name, "layer": r.program.layer, "action": r.action, "source_ids": ruling_sources(r)}


def grade_dict(g: Grade) -> dict:
    """A grade and its two pressures. EPA's round figure for RBOB before ethanol is an estimate: operators publish no limit for it."""
    known = lambda x, estimated: DataClass.UNAVAILABLE if x is None else DataClass.ESTIMATED if estimated else DataClass.REPORTED               # noqa: E731
    return {"id": g.id, "name": g.name, "blendstock": g.blendstock, "neat": g.neat, "neat_class": known(g.neat, "estimate" in g.basis), "finished": g.finished,
            "finished_class": known(g.finished, False), "unit": "psi"}


def ruling_sources(r: Ruling) -> list[str]:
    return list(dict.fromkeys((*r.program.source_ids, *(s for w in r.waivers for s in w.source_ids), *(r.answer.source_ids if r.answer else ()))))


def limitations(b: Book, d: date) -> list[str]:
    found = [f"The rules were last checked on {day_text(b.checked_on)}. A later waiver, rule or court decision is not in them.", WINTER_LIMIT,
             SPLIT_LIMIT]
    if d < (swap := winter_swap(b)):
        found.append(f"The rule that lets reformulated and ordinary gasoline swap outside summer dates from {day_text(swap)}. BARREL does not have the rule before it.")
        found += [u["why"] for u in b.raw["unknowns"] if u["topic"].startswith("Older federal 7.8")]
        found.append("Until 2021 reformulated gasoline had to meet a limit on emissions, not on pressure, so those areas have no number.")
    return found


@dataclass(frozen=True)
class Bar:
    """Days in a row with the same limits from the same rule. Both ends count."""

    start: date
    end: date
    day: Day


def bars(b: Book, area: Area, year: int, level: str) -> tuple[Bar, ...]:
    """A year of an area as the calendar shows it. Changes that only touch 10 to 15% ethanol do not cut a bar."""
    key = ("bars", area.place, year, level)
    if key not in b.cache:
        found: list[tuple[Bar, tuple]] = []
        for s in year_at(b, area.place, year, level):
            g = s.day.governing
            look = s.day.limits and s.day.limits[:E15], g and (g.program.id, g.action)
            if found and found[-1][1] == look:
                found[-1] = Bar(found[-1][0].start, s.end, found[-1][0].day), look
            else:
                found.append((Bar(s.start, s.end, s.day), look))
        b.cache[key] = tuple(x for x, _ in found)
    return b.cache[key]


def why(b: Book, state: str, day: Day, d: date, end: date | None, level: str) -> str:
    """The reason for a limit. Outside the summer season a few states have a table of their own, and then it says what that allows."""
    if day.limits is None and not day.exempt:
        limits, table = state_class(b, state, d, level)
        if table:
            return f"No federal or state summer limit applies{f' until {day_text(end)}' if end else ''}. {b.state_name(state)}'s own table for {d:%B}: {limits_text(limits)}."
    return reason(b, day, d, end)


def _move(a: tuple[Limit, ...], b: tuple[Limit, ...]) -> str:
    """How limits move from one day to another. A limit that is not known can still have moved for certain."""
    if a == b:
        return "same"
    pairs = list(zip(a, b))
    if all(y.barred <= x.safe for x, y in pairs):
        return "tighter"
    if all(y.safe >= x.barred for x, y in pairs):
        return "looser"
    return "unclear" if any(x.safe != x.barred for x in (*a, *b)) else "mixed"


def direction(a: Day, b: Day) -> str:
    """tighter, looser, mixed, unclear or same, for gasoline without ethanol and with 10%."""
    free = (Limit(inf, inf, inf),) * 3
    return _move((a.limits or free)[:E15], (b.limits or free)[:E15])


def turns(b: Book, year: int, level: str) -> list[dict]:
    """The days of a year on which limits change, with the areas that change."""
    key = ("turns", year, level)
    if key not in b.cache:
        found: dict[date, dict[str, list[str]]] = defaultdict(lambda: {"tighter": [], "looser": [], "unclear": []})
        for area in areas(b, year).values():
            shown = bars(b, area, year, level)
            for old, new in zip(shown, shown[1:]):
                way = direction(old.day, new.day)
                if way != "same":
                    found[new.start]["unclear" if way == "mixed" else way].append(area.id)
        b.cache[key] = [{"date": d, **found[d], "text": _turn_text(d, found[d])} for d in sorted(found)]
    return b.cache[key]


def _turn_text(d: date, moved: dict[str, list[str]]) -> str:
    count = lambda n: "1 area" if n == 1 else f"{n} areas"                      # noqa: E731
    words = {"tighter": "a tighter limit", "looser": "a looser limit", "unclear": "a limit that is not clear"}
    return f"{day_text(d)}: {listed([f'{count(len(ids))} {'get' if len(ids) > 1 else 'gets'} {words[way]}' for way, ids in moved.items() if ids])}."


def _strictness(day: Day) -> tuple:
    """Strict classes first, then "not known", then the places without a limit."""
    if day.limits is None:
        return 3 if day.exempt else 2, 0.0, 0.0
    base, e10, _ = day.limits
    return (1, 0.0, 0.0) if base.psi is None or e10.psi is None else (0, e10.psi, base.psi)


def class_table(b: Book, year: int, levels: tuple[str, ...], now: dict[str, Day], use: Demand | None) -> list[dict]:
    """Every class that occurs in a year, so the legend stays the same while the slider moves. The counts are for one day."""
    found: dict[str, tuple[tuple, str, Day]] = {}
    for area in areas(b, year).values():
        for day in [x.day for level in levels for x in bars(b, area, year, level)] + [now[area.id]]:
            id_, label = class_of(day)
            found.setdefault(id_, (_strictness(day), label, day))
    counts, weight = defaultdict(int), defaultdict(float)
    for id_, day in now.items():
        counts[class_of(day)[0]] += 1
        weight[class_of(day)[0]] += use.of(areas(b, year)[id_]) if use else 0.0
    out = []
    for order, (id_, (_, label, day)) in enumerate(sorted(found.items(), key=lambda x: x[1][0])):
        base, e10 = (x.psi for x in day.limits[:E15]) if "/" in id_ else (None, None)
        out.append({"id": id_, "label": label, "base": base, "e10": e10, "unit": "psi", "data_class": None if base is None else DataClass.REPORTED, "order": order, "areas": counts[id_],
                    "share": demand_dicts(use, weight[id_])["share"]})
    return out


# ---------------------------------------------------------------------------
# Map
# ---------------------------------------------------------------------------
def map_on(repo: Repo, d: date | None = None, level: str = "terminal") -> dict:
    """Every area on one day, and its classes through the year for the slider."""
    b = book(repo)
    d = chosen(repo, b, d)
    check_level(level)
    use, found = demand(repo, b), areas(b, d.year)
    now = {id_: on_day(b, a.place, d, level) for id_, a in found.items()}
    rows = [_map_row(b, a, now[a.id], d, level, use) for a in found.values()]
    cited = dict.fromkeys(s for r in rows if r["rule"] for s in r["rule"]["source_ids"])
    after, told = min((r["next"]["date"] for r in rows if r["next"]), default=None), notices(b, d)
    letters = [s for n in told for s in n["source_ids"] if s not in cited]      # the letter or the law behind a notice comes with its own words
    return {
        "date": d, "level": level, "level_name": LEVEL_NAMES[level], "headline": _headline(b, rows, now, d, level), "classes": class_table(b, d.year, (level,), now, use), "areas": rows,
        "turns": turns(b, d.year, level), "spans": _spans(rows, found, d.year, use),
        "next_change": after and {"date": after, "areas": [r["id"] for r in rows if r["next"] and r["next"]["date"] == after], "text": _next_text(rows, after)},
        "notices": told, "sources": [*source_dicts(b, cited, quotes=False), *source_dicts(b, letters)], "method": METHOD,
        "limitations": limitations(b, d), "checked_on": b.checked_on}


def _spans(rows: list[dict], found: dict[str, Area], year: int, use: Demand | None) -> list[dict]:
    """The areas and the demand under each class between two days on which a limit changes. Together the spans cover the year."""
    out, days = [], sorted({p["start"] for r in rows for p in r["periods"]})
    for first, after in zip(days, [*days[1:], date(year + 1, 1, 1)]):
        count, weight = defaultdict(int), defaultdict(float)
        for r in rows:
            id_ = next(p["class_id"] for p in r["periods"] if p["start"] <= first <= p["end"])
            count[id_] += 1
            weight[id_] += use.of(found[r["id"]]) if use else 0.0
        out.append({"start": first, "end": after - ONE_DAY, "classes": [{"id": id_, "areas": count[id_], "share": demand_dicts(use, weight[id_])["share"]} for id_ in count]})
    return out


def _map_row(b: Book, a: Area, day: Day, d: date, level: str, use: Demand | None) -> dict:
    around, grade = period(b, a.lead, d, level), grade_of(b, a, day)
    after = None
    if around.after is not None:
        first = around.end + ONE_DAY
        after = {"date": first, "class_id": class_of(around.after)[0], "direction": direction(day, around.after), "text": f"From {day_text(first)}: {limits_text(around.after.limits)}."}
    return {
        "id": a.id, "name": a.name, "label": a.label, "state": a.state, "padd": a.padd, "counties": list(a.counties), "split": list(a.split), "class_id": class_of(day)[0],
        "limits": limits_dict(day.limits), "rule": rule_dict(b, day.governing), "reason": why(b, a.state, day, d, around.end, level), "since": around.start, "until": around.end, "next": after,
        "warnings": [*warnings(b, day, programs_on(b, a.place, d), d, level), *older_areas(b, a.state, day, d)],
        "e15": e15(b, a.state, day, d), "grade": grade and {"id": grade, "name": grade_name(b, day, grade)}, **of_area(use, a),
        "periods": [{"start": x.start, "end": x.end, "class_id": class_of(x.day)[0]} for x in bars(b, a, d.year, level)]}


def _names(b: Book, rows: list[dict], most: int = 3) -> str:
    """A few areas by name, the largest first."""
    if len(rows) > most and len({r["state"] for r in rows}) == 1:
        return f"{len(rows)} areas of {b.state_name(rows[0]['state'])}"
    rows = sorted(rows, key=lambda r: -(r["share"]["value"] or 0))
    names = [r["label"] for r in rows[:most]] + ([f"{len(rows) - most} more"] if len(rows) > most else [])
    return listed(names) if len(names) < 3 else f"{'; '.join(names[:-1])}; and {names[-1]}"         # the names have commas of their own


def _headline(b: Book, rows: list[dict], now: dict[str, Day], d: date, level: str) -> str:
    limited, who = [r for r in rows if r["limits"]], capital(LEVEL_NAMES[level])
    known = {r["class_id"]: now[r["id"]] for r in limited if r["class_id"] != "unknown"}
    share = lambda some: sum(r["share"]["value"] or 0 for r in some)            # noqa: E731
    if len(limited) < len(rows) / 2:
        open_ = " or an open question" if any(r["class_id"] == "unknown" for r in limited) else ""
        rest = f" {len(limited)} area{'s have' if len(limited) > 1 else ' has'} a limit{open_}: {_names(b, limited)}." if limited else ""
        return f"On {day_text(d)} most of the country has no summer limit on vapor pressure. The winter classes of the states count, and most of their tables are not public.{rest}"
    below = [r for r in limited if (now[r["id"]].limits[E10].barred, now[r["id"]].limits[BASE].barred) < (10.0, 9.0)]
    strictest = min(known.values(), key=_strictness) if known else None
    lines = [f"On {day_text(d)} {who[0].lower() + who[1:]} face {len(known)} different summer limits." if len(known) > 1 else
             f"On {day_text(d)} one summer limit applies to {who[0].lower() + who[1:]}."]
    if strictest:
        lines.append(f"The strictest is {limits_text(strictest.limits)}, in {_names(b, [r for r in limited if now[r['id']].limits[:E15] == strictest.limits[:E15]])}.")
    if rows[0]["share"]["value"] is not None:
        lines.append(f"{capital(percent(share(below)))} of US demand sits in areas with a limit below the ordinary 9.0 psi (10.0 psi with 10% ethanol).")
        if open_ := [r for r in limited if r["class_id"] == "unknown"]:
            lines.append(f"For {percent(share(open_))} the limit is not known.")
    return " ".join(lines)


def _next_text(rows: list[dict], day: date) -> str:
    some = [r for r in rows if r["next"] and r["next"]["date"] == day]
    if len(some) == 1:
        return f"The next change is on {day_text(day)}: {some[0]['label']}. {some[0]['next']['text']}"
    return f"The next change is on {day_text(day)}, in {len(some)} areas{_ways({way: sum(r['next']['direction'] == way for r in some) for way in ('tighter', 'looser', 'mixed', 'unclear')})}."


def _ways(counts: dict[str, int]) -> str:
    """How some areas move, for the end of a sentence: ``, all looser`` or `` (68 looser and 1 unclear)``."""
    some = {way: n for way, n in counts.items() if n}
    if len(some) == 1:
        way, n = next(iter(some.items()))
        return f", all {way}" if n > 1 else f" ({way})"
    return f" ({listed([f'{n} {way}' for way, n in some.items()])})"


# ---------------------------------------------------------------------------
# Calendar
# ---------------------------------------------------------------------------
def calendar(repo: Repo, year: int | None = None) -> dict:
    """A year of every area at each level, and the dates that the trade works to."""
    b = book(repo)
    year = chosen_year(repo, b, year)
    use, found = demand(repo, b), areas(b, year)
    middle = date(year, 7, 15)
    now = {id_: on_day(b, a.place, middle, "terminal") for id_, a in found.items()}
    rows = [_calendar_row(b, a, year, use) for a in found.values()]
    waivers = [waiver_dict(b, w) for w in b.waivers if w.start.year <= year <= w.end.year]
    dates = _dates(b, year, found)
    watch = [{"id": w["id"], "date": w.get("date"), "what": w["what"], "why": w["why_it_matters"], "basis": w["basis"], "source_ids": w["source_ids"]}
             for w in b.raw["watch_list"] if b.known is None and (int(w["date"][:4]) == year if w.get("date") else year >= b.checked_on.year)]
    ids = [s for x in (*dates, *waivers, *watch) for s in x["source_ids"]]
    return {
        "year": year, "headline": _calendar_headline(b, rows, year), "classes": class_table(b, year, LEVELS, now, use), "areas": rows, "dates": dates,
        "turns": {level: turns(b, year, level) for level in ("terminal", "retail")}, "waivers": waivers, "watch": watch,
        "notices": notices(b, chosen(repo, b, None) if year == chosen(repo, b, None).year else middle), "sources": source_dicts(b, ids, quotes=False),
        "method": METHOD + " " + CALENDAR_METHOD, "limitations": limitations(b, middle), "checked_on": b.checked_on}


CALENDAR_METHOD = ("Dates of refineries, terminals and stations are kept apart. Refiners have the terminal's dates, except in California, where the state sets their dates a month earlier. "
                   "Pipeline dates are commercial practice, not law.")


def summer(b: Book, area: Area, year: int) -> dict | None:
    """The strictest season of an area as the rules are written, before any waiver or state order: first day at each level, and the last day.

    A rule can date stations only. Terminals then change before them, on a day that nobody wrote down, so their first day is empty.
    Two rules can share a limit and follow each other, as in Baltimore. The season then starts with the first one.
    """
    place, july = make_place(b, area.place.exempt, area.place.covers, ()), date(year, 7, 15)
    found, starts = {}, {}
    for level in LEVELS:
        days = [(s, as_written(s.day)) for s in year_at(b, place, year, level)]
        k = middle = next(i for i, (s, _) in enumerate(days) if s.start <= july <= s.end)
        limits = days[k][1]
        if limits is None:
            return None
        while k and class_of(Day(False, days[k - 1][1])) == class_of(Day(False, limits)):
            k -= 1
        while middle + 1 < len(days) and class_of(Day(False, days[middle + 1][1])) == class_of(Day(False, limits)):
            middle += 1
        leads = k and any(r.open_point == "lead" for r in days[k - 1][0].day.rulings)
        found[level], starts[level] = (limits, days[middle][0].end), None if leads else days[k][0].start
    who: dict[date, list[str]] = defaultdict(list)
    for level in LEVELS:
        if starts[level] and (level != "refinery" or starts["refinery"] != starts["terminal"]):
            who[starts[level]].append(LEVEL_NAMES[level])
    when = "; ".join(f"{'everyone' if len(set(starts.values())) == 1 else listed(names)} from {day_text(d)}" for d, names in who.items()) + (
        "" if starts["terminal"] else ". Terminals have to change before that, on a day that the rule does not give")
    limits, end = found["retail"]
    return {"class_id": class_of(Day(False, limits))[0], **{f"{level}_start": starts[level] for level in LEVELS}, "end": end,
            "text": f"{capital(limits_text(limits))}. {capital(when)}. The last day is {day_text(end)}."}


def as_written(day: Day) -> Limits | None:
    """What the rules of a day add up to before any waiver or state order. The limit for 10 to 15% ethanol moves on dates of its own, so it stays out."""
    if not day.rulings:
        return None
    limits = day.rulings[0].written
    for r in day.rulings[1:]:
        limits = tuple(strictest(x, y) for x, y in zip(limits, r.written))
    return limits[BASE], limits[E10], limits[BASE]


def bar_dicts(b: Book, a: Area, year: int, levels: tuple[str, ...] = LEVELS) -> list[dict]:
    """The bars of a year with a limit. The refinery level is there only if it differs from the terminal's."""
    out = []
    looks = {level: [(x.start, class_of(x.day)[0]) for x in bars(b, a, year, level)] for level in levels}
    for level in levels:
        if level == "refinery" and looks["refinery"] == looks.get("terminal"):
            continue
        for x in bars(b, a, year, level):
            if x.day.limits is not None:
                g = x.day.governing
                out.append({"level": level, "start": x.start, "end": x.end, "class_id": class_of(x.day)[0], "text": capital(limits_text(x.day.limits)),
                            "rule_id": g.program.id, "rule": capital(short(b, g.program)), "layer": g.program.layer, "action": g.action})
    return out


def _calendar_row(b: Book, a: Area, year: int, use: Demand | None) -> dict:
    return {"id": a.id, "label": a.label, "state": a.state, "padd": a.padd, "share": of_area(use, a)["share"], "summer": summer(b, a, year), "bars": bar_dicts(b, a, year)}


def _dates(b: Book, year: int, found: dict[str, Area]) -> list[dict]:
    """The dates that the trade works to, placed in a year. Some are the last day of a season, not the first day of the next one."""
    out = []
    for t in b.raw["transitions"]:
        here = [a.id for a in found.values() if any(c.program_id in t["program_ids"] and c.in_year(year) for c in a.place.covers)]
        everywhere = "FED_90" in t["program_ids"]
        printed = t["layer"] != "operator" or (year >= b.checked_on.year and all(b.is_public(d) for d in b.file.dated(tuple(t["source_ids"]))))
        if not (here or everywhere) or not printed:
            continue                                                            # the rule was not in force, or the pipeline documents are younger
        start, last = on_year(year, month_day(t["start_mmdd"])), t["effect"].startswith("Last day")
        end = on_year(year, month_day(t["end_mmdd"])) if t["end_mmdd"] else None
        out.append({
            "id": t["id"], "start": start, "end": end, "kind": "period" if end else "last_day" if last else "first_day", "estimated": t["basis"] == "assumption", "who": t["who"],
            "where": t["where"], "layer": t["layer"], "change": t["change"], "text": b.told(t["effect"]) or "", "everywhere": everywhere, "areas": [] if everywhere else here,
            "source_ids": t["source_ids"], "data_class": DataClass.ESTIMATED if t["basis"] == "assumption" else DataClass.REPORTED})
    return sorted(out, key=lambda x: (x["start"], x["id"]))


def _calendar_headline(b: Book, rows: list[dict], year: int) -> str:
    some = [r["summer"] for r in rows if r["summer"] and r["summer"]["terminal_start"]]
    first, last = min(some, key=lambda s: s["terminal_start"]), max(some, key=lambda s: s["end"])
    where = lambda s, key: _names(b, [r for r in rows if r["summer"] and r["summer"][key] == s[key]])         # noqa: E731
    return (f"In {year} the summer limits start at terminals on {day_text(first['terminal_start'])} in {where(first, 'terminal_start')}. "
            f"Most terminals follow on {day_text(date(year, 5, 1))} and most stations on {day_text(date(year, 6, 1))}. "
            f"The last season ends on {day_text(last['end'])}, in {where(last, 'end')}.")


# ---------------------------------------------------------------------------
# Changes between two dates
# ---------------------------------------------------------------------------
def changes(repo: Repo, first: date, last: date, level: str = "terminal") -> dict:
    """The areas whose limits differ between two dates. Counties are matched one by one, because areas can change from year to year."""
    b = book(repo)
    first, last = chosen(repo, b, first), chosen(repo, b, last)
    check_level(level)
    if first >= last:
        raise ValueError("The second date must be later than the first.")
    use, old, new = demand(repo, b), by_county(b, first.year), by_county(b, last.year)
    groups: dict[tuple[str, Limits | None, str | None], list[str]] = defaultdict(list)
    for fips in b.counties:
        before = on_day(b, old[fips].place, first, level)
        groups[new[fips].id, before.limits, before.governing and before.governing.program.id].append(fips)
    pieces = defaultdict(int)
    for id_, *_ in groups:
        pieces[id_] += 1
    rows, same = [], 0.0
    for (id_, *_), counties in groups.items():
        area, was = areas(b, last.year)[id_], old[counties[0]]
        before, after = on_day(b, was.place, first, level), on_day(b, area.place, last, level)
        way, high = direction(before, after), _e15_move(before, after)
        kbd = sum(use.counties[f] for f in counties) if use else 0.0
        if way == "same" and high == "same":
            same += kbd
            continue
        label = area.label if pieces[id_] == 1 else f"{area.label}: {b.counties[counties[0]].name}" if len(counties) == 1 else f"{area.label}: {len(counties)} counties"
        rows.append({
            "id": id_, "label": label, "state": area.state, "padd": area.padd, "counties": sorted(counties), "direction": way, "e15_direction": high, **demand_dicts(use, kbd),
            **{side: {"class_id": class_of(day)[0], "limits": limits_dict(day.limits), "rule": rule_dict(b, day.governing), "reason": why(b, area.state, day, d, None, level)}
               for side, day, d in (("before", before, first), ("after", after, last))}})
    rows.sort(key=lambda r: (("tighter", "looser", "mixed", "unclear", "same").index(r["direction"]), -(r["share"]["value"] or 0)))
    ids = [s for r in rows for side in ("before", "after") if r[side]["rule"] for s in r[side]["rule"]["source_ids"]]
    ways = {way: demand_dicts(use, sum(r["demand"]["value"] or 0 for r in rows if r["direction"] == way))["share"] for way in ("tighter", "looser", "mixed", "unclear")}
    return {"first": first, "last": last, "level": level, "headline": _changes_headline(rows, ways, first, last), "areas": rows, "shares": ways,
            "unchanged": demand_dicts(use, same)["share"], "notices": notices(b, last), "sources": source_dicts(b, ids, quotes=False),
            "method": "Both dates use the rules as they stood then, waivers included. "
                      "An area counts as changed if its limit for gasoline without ethanol, with 10% or with 10 to 15% ethanol differs.",
            "limitations": limitations(b, first)}


def _e15_move(a: Day, b: Day) -> str:
    free = (Limit(inf, inf, inf),) * 3
    return _move((a.limits or free)[E15:], (b.limits or free)[E15:])


def _changes_headline(rows: list[dict], shares: dict, first: date, last: date) -> str:
    counts = {way: [r for r in rows if r["direction"] == way] for way in ("tighter", "looser", "mixed", "unclear")}
    high = {way: n for way in ("tighter", "looser", "unclear") if (n := sum(r["direction"] == "same" and r["e15_direction"] == way for r in rows))}
    also = f" For 10 to 15% ethanol only, the limit differs in {sum(high.values())} more{_ways(high)}." if high else ""
    if not any(counts.values()):
        return f"No area has a different limit for gasoline or 10% ethanol on {day_text(last)} than on {day_text(first)}.{also}"
    words = {"tighter": "a tighter limit", "looser": "a looser limit", "mixed": "a limit that is tighter for one blend and looser for another",
             "unclear": "a limit that is not known on one of the dates"}
    parts = [f"{len(some)} {'areas have' if len(some) > 1 else 'area has'} {words[way]}"
             + (f" ({percent(shares[way]['value'])} of US demand)" if shares[way]["value"] is not None else "") for way, some in counts.items() if some]
    return f"Between {day_text(first)} and {day_text(last)}: {listed(parts)}.{also}"


# ---------------------------------------------------------------------------
# Grades of each region
# ---------------------------------------------------------------------------
OUTSIDE = "OUTSIDE"
FRAGMENT_METHOD = ("A grade is what a supplier has to make: ordinary summer CBOB, summer RBOB, East Texas CBOB and so on. Two areas share a grade if one base serves both. "
                   "Outside summer the grades merge into ordinary winter gasoline, except in California and Phoenix. The share of a grade is the demand of the areas that need it.")


def _needs(b: Book, region: str, d: date, level: str, use: Demand | None) -> tuple[dict[str | None, float], dict[str | None, int]]:
    weight, count = defaultdict(float), defaultdict(int)
    for a in areas(b, d.year).values():
        if region in ("US", a.padd):
            day = next(x.day for x in bars(b, a, d.year, level) if x.start <= d <= x.end)
            grade = OUTSIDE if day.exempt else grade_of(b, a, day)
            weight[grade] += use.of(a) if use else 0.0
            count[grade] += 1
    return weight, count


def _region(b: Book, region: str, year: int, level: str, use: Demand | None) -> list[dict]:
    """The grades that a region needs through a year, cut where they change."""
    days = sorted({x.start for a in areas(b, year).values() if region in ("US", a.padd) for x in bars(b, a, year, level)})
    out: list[dict] = []
    order = list(grades(b))
    for first, after in zip(days, [*days[1:], date(year + 1, 1, 1)]):
        weight, count = _needs(b, region, first, level, use)
        total = sum(weight.values())
        share = lambda x: quantity(round(100 * x / total, 1) if use else None, "%", period=use and str(use.year))                 # noqa: E731, B023
        found = [{"id": g, "share": share(weight[g]), "demand": quantity(round(weight[g], 1) if use else None, "kb/d", period=use and str(use.year)), "areas": count[g]}
                 for g in order if g in count]
        row = {"start": first, "end": after - ONE_DAY, "count": len(found), "at_least": None in count, "grades": found, "unknown": share(weight[None]), "outside": share(weight[OUTSIDE])}
        if out and all(out[-1][k] == row[k] for k in ("grades", "unknown")):
            out[-1]["end"] = row["end"]
        else:
            out.append(row)
    return out


def _july_counts(b: Book, year: int) -> dict[str, tuple[int, bool]]:
    """The number of grades at terminals on 15 July. It goes by county, which is quicker than building a year's areas."""
    d, found = date(year, 7, 15), {r: set() for r in ("US", *PADDS)}
    seen: dict[tuple, str | None] = {}
    for c in b.counties.values():
        place = place_of(b, c.fips, year)
        key = place, c.state == "CA"
        if key not in seen:
            day = on_day(b, place, d, "terminal")
            seen[key] = OUTSIDE if day.exempt else grade_of(b, Area(c.fips, c.name, c.name, c.state, "", (c.fips,), c.fips, place, ()), day)
        for r in ("US", REGION_OF[c.state]):
            found[r].add(seen[key])
    return {r: (len(x - {None, OUTSIDE}), None in x) for r, x in found.items()}


REGION_OF = {s: p for p in PADDS for s in REGIONS[p].states}


def reported_share(repo: Repo, region: str, last: date) -> dict | None:
    """EIA's own monthly split of gasoline demand between reformulated and conventional, for a check from outside."""
    keys = [f"M.product_supplied.{p}.{region}" for p in ("GASOLINE_RFG", "GASOLINE_CONV")]
    if not all(repo.has(k) for k in keys):
        return None
    frame = repo.frame({"rfg": keys[0], "conv": keys[1]}, start=date(last.year - 3, 1, 1), end=last).dropna()
    share = (100 * frame["rfg"] / (frame["rfg"] + frame["conv"])).round(1)
    if share.empty:
        return None
    return {"id": region, "name": REGIONS[region].name, "unit": "%", "data_class": DataClass.DERIVED, "dates": [f"{x:%Y-%m-%d}" for x in share.index], "values": share.tolist(),
            "note": "Reformulated gasoline as a share of product supplied. EIA counts finished gasoline by formula."}


def fragmentation(repo: Repo, year: int | None = None, level: str = "terminal") -> dict:
    """How many different grades each region needs through a year, and the demand behind each one."""
    b = book(repo)
    year = chosen_year(repo, b, year)
    check_level(level)
    use, july = demand(repo, b), date(year, 7, 15)
    regions = [{"id": r, "name": REGIONS[r].name, "short": REGIONS[r].short, "periods": _region(b, r, year, level, use)} for r in ("US", *PADDS)]
    peak = {r["id"]: next(p for p in r["periods"] if p["start"] <= july <= p["end"]) for r in regions}
    seen = {g["id"] for r in regions for p in r["periods"] for g in p["grades"]}
    table = [{**grade_dict(g), "serves": b.told(g.serves) or "", "basis": g.basis, "source_ids": list(g.source_ids)} for g in grades(b).values() if g.id in seen]
    top = min(max(date(b.checked_on.year + 1, 7, 15), july).year, last_day(b).year)
    history = [{"year": y, "region": r, "count": n, "at_least": open_} for y in range(2021, top + 1) for r, (n, open_) in _july_counts(b, y).items()]
    return {"year": year, "level": level, "headline": _fragment_headline(peak, july, level), "regions": regions, "grades": table, "history": history,
            "reported": [x for r in ("US", *PADDS) if (x := reported_share(repo, r, date(year, 12, 31)))], "demand_year": use.year if use else None,
            "notices": notices(b, chosen(repo, b, None)), "sources": source_dicts(b, [s for g in table for s in g["source_ids"]], quotes=False), "method": FRAGMENT_METHOD,
            "limitations": ["In winter ASTM sets several pressure classes by state and month. Its table is not public, so they count as one grade. "
                            "The true number of winter grades is higher.",
                            "Regular and premium need separate tanks. They count as one grade here.",
                            *(["Some earlier local rules, such as those of Pittsburgh and Kansas City, needed a CBOB with the pressure of the East Texas or the Detroit grade. They count under that name."]
                              if any(not b.programs[c.program_id].pool and b.programs[c.program_id].base is not None for a in areas(b, year).values() for c in a.place.covers) else []),
                            *limitations(b, july)]}


def _fragment_headline(peak: dict, july: date, level: str) -> str:
    count = lambda some: f"{'at least ' if any(p['at_least'] for p in some) else ''}{some[0]['count']}"            # noqa: E731
    most = max(p["count"] for r, p in peak.items() if r != "US")
    split = {f"the {REGIONS[r].short}": p for r, p in peak.items() if r != "US" and p["count"] == most}
    where = f"region is {listed(list(split))}" if len(split) == 1 else f"regions are {listed(list(split))}"
    return (f"On {day_text(july)} {LEVEL_NAMES[level]} need {count([peak['US']])} different gasoline grades. "
            f"The most split {where}, with {count(list(split.values()))}{' each' if len(split) > 1 else ''}. In winter most of them merge into one.")


# ---------------------------------------------------------------------------
# Choices for the form
# ---------------------------------------------------------------------------
#: The ordinary summer grade of each family of types. The form starts with its pressure.
USUAL = {"conventional": "CBOB_90", "reformulated": "RBOB_74", "california": "CARBOB_599", "arizona": "AZRBOB_57"}


def options(repo: Repo, d: date | None = None) -> dict:
    """What a user can choose: areas, types, grades, levels and dates. With the words of the trade, and the points that nobody could find out."""
    b = book(repo)
    d = chosen(repo, b, d)
    usual = {k.id: grades(b)[USUAL[k.family]] for k in KINDS.values()}
    terms = [{"term": x["term"], "name": x["name"], "text": x["definition"], "source_ids": x["source_ids"]} for x in b.raw["definitions"]]
    return {"date": d, "first_date": FIRST_DAY, "last_date": last_day(b), "checked_on": b.checked_on,
            "areas": [{"id": a.id, "label": a.label, "state": a.state, "state_name": b.state_name(a.state), "padd": a.padd} for a in areas(b, d.year).values()],
            "types": [{"id": k.id, "name": k.name, "base": k.base, "after_ethanol": k.after_ethanol, "about": k.about,
                       "usual_rvp": usual[k.id].finished if k.after_ethanol else usual[k.id].neat} for k in KINDS.values()],
            "octanes": [{"id": id_, "name": name} for id_, name in OCTANES.items()], "levels": [{"id": x, "name": capital(LEVEL_NAMES[x])} for x in LEVELS],
            "terms": terms, "open_points": [{"topic": x["topic"], "why": x["why"]} for x in b.raw["unknowns"]],
            "sources": source_dicts(b, [s for x in terms for s in x["source_ids"]], quotes=False)}


__all__ = ["as_written", "bar_dicts", "bars", "calendar", "changes", "check_level", "chosen", "direction", "fragmentation", "grade_dict", "last_day", "limitations", "map_on",
           "of_area", "options", "quantity", "rule_dict", "ruling_sources", "summer", "why"]
