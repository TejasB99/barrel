"""Which gasoline can be sold where, and on what date.

Both tools ask the part of BARREL that holds the federal and state gasoline rules with their
sources. The rules go by county, so a town stands for its county. Where a rule is not public, the
answer is "not known", never a guess.
"""

from __future__ import annotations

import re
from collections import Counter
from datetime import date, timedelta
from typing import Annotated, Any, Iterable, Literal, Sequence

from pydantic import AfterValidator, Field

from ..core.taxonomy import PADDS, REGIONS, SUBPADDS, DataClass
from ..store.repo import Repo
from . import lexicon as L
from . import links, names
from .answer import AssistantBarChart, AssistantBars, AssistantCell, AssistantColumn, AssistantRow, AssistantTable, AssistantWorking, CannotAnswer, Findings, Shown, Writer, day, listed, place_text, upper, with_unit
from .endpoints import Page, offered, read
from .phrases import at_place
from .reader import Period, coming
from .tool import Draft, Inputs, Tool

ROUTER, MAP, AREA, CALENDAR, GRADES, CHECK = "specs", "/specs/map", "/specs/area/{id}", "/specs/calendar", "/specs/fragmentation", "/specs/compatibility"
BROAD = ("US", *PADDS, *SUBPADDS)
#: The county of New York Harbor in the rules: Union County, New Jersey, where Colonial Pipeline ends at Linden.
HARBOR = "34039"
LAST_YEAR = 2031                            # the rules are worked out up to the end of this year


# ---------------------------------------------------------------------------
# What the tools take
# ---------------------------------------------------------------------------
def _counties() -> dict[str, Any]:
    try:
        from ..analytics.specs_book import rule_file
    except ImportError:  # without the gasoline part there are no counties to name
        return {}
    return rule_file().counties


def _known_area(value: str) -> str:
    """A region, a state by its two letters, or a county by its five digits. Nothing else is accepted."""
    if value in BROAD or value in L.STATE_WORDS or value in _counties():
        return value
    raise ValueError("The gasoline rules have no such place.")


Area = Annotated[str, AfterValidator(_known_area)]
Level = Literal["refinery", "terminal", "retail"]
Base = Literal["CBOB", "RBOB", "CARBOB", "AZRBOB"]
Kind = Literal["CBOB", "RBOB", "CONVENTIONAL", "RFG", "CARBOB", "CALIFORNIA", "AZRBOB", "ARIZONA"]
Octane = Literal["REGULAR", "MIDGRADE", "PREMIUM"]
KINDS: dict[str, str] = {"CBOB": "CBOB", "RBOB": "RBOB", "CONVENTIONAL": "conventional gasoline", "RFG": "reformulated gasoline", "CARBOB": "CARBOB", "CALIFORNIA": "California gasoline", "AZRBOB": "AZRBOB",
                         "ARIZONA": "Arizona cleaner burning gasoline"}
#: The type behind each product of BARREL's own tables.
KIND_OF = {"CBOB": "CBOB", "RBOB": "RBOB", "GASOLINE_CONV": "CONVENTIONAL", "GASOLINE_RFG": "RFG"}
#: The base each finished type is made from, and the finished type that a place with that base sells.
BASE_OF = {"CONVENTIONAL": "CBOB", "RFG": "RBOB", "CALIFORNIA": "CARBOB", "ARIZONA": "AZRBOB"}
SOLD_AS = {base: kind for kind, base in BASE_OF.items()}
WHO = {"refinery": "refineries and importers", "terminal": "terminals", "retail": "filling stations"}


class RulesInputs(Inputs):
    look_for: Literal["limit", "season", "grades", "waivers"] = "limit"
    area: Area = "US"
    at: date
    level: Level = "terminal"                           # who has to meet the limit
    needs: Base | None = None                           # only the areas that need this base
    rvp: Annotated[float, Field(gt=0, le=20)] | None = None             # only the areas with this limit, psi
    turn: Literal["start", "end"] | None = None         # which end of the summer season


class BlendInputs(Inputs):
    kind: Kind
    area: Area = "US"
    at: date
    rvp: Annotated[float, Field(gt=0, le=20)] | None = None             # psi
    after_ethanol: bool | None = None                                   # None: as the trade states it for this type
    ethanol: Annotated[float, Field(ge=0, le=85)] = 10.0                # percent
    sulfur: Annotated[float, Field(ge=0, le=1000)] | None = None        # ppm
    octane: Octane = "REGULAR"
    level: Level = "terminal"


def area_text(id: str) -> str:
    """A place of the rules in words: "East Coast", "Texas", "Harris County, TX"."""
    if id in REGIONS:
        return upper(place_text(id).removeprefix("the "))
    if id in L.STATE_WORDS:
        return L.state_name(id)
    county = _counties()[id]
    return f"{county.long_name}, {county.state}"


def _where(id: str) -> str:
    """The place inside a sentence: "on the East Coast", "in Texas"."""
    return at_place(id) if id in REGIONS else f"in {area_text(id)}"


# ---------------------------------------------------------------------------
# From a question to a place and a day
# ---------------------------------------------------------------------------
def _today(repo: Repo) -> date:
    return repo.as_of.date() if repo.as_of else date.today()


def _middle(p: Period) -> date:
    """One day that stands for a period: the middle of a month or a season, and July for a year."""
    if p.kind in {"day", "week"}:
        return p.end
    if p.kind == "year":
        return date(p.start.year, 7, 15)
    return p.start.replace(day=15) if p.kind == "month" else (p.start + timedelta(days=31)).replace(day=15)


def _next(today: date, season: str) -> date:
    """The middle of the summer, or of the winter, that is under way or comes next."""
    month, last = (7, (9, 15)) if season == "summer" else (1, (3, 31))
    return date(today.year + ((today.month, today.day) > last), month, 15)


def _day(d: Draft, now: bool) -> date:
    """The day the rules are read for. ``now``: a question without a date is about today. If not, it is about the coming summer, because the limits apply only then."""
    r, today = d.r, _today(d.repo)
    season = next(iter(r.names.get("season", [])), None)
    offers = {x.isoformat(): x for x in (today, _next(today, "summer"), _next(today, "winter"))}
    if pressed := d.chosen("at", tuple(offers)):
        d.put("at", offers[pressed], "choice")
    elif r.period:
        p = r.period if r.asks_past else coming(r.period, today)
        d.put("at", _middle(p))
        if p.kind != "day":
            d.assume(f"The rules are read for one day, so {p.text} is read as {day(_middle(p))}.", "at")
        elif p.bare:
            d.assume(f"The question gave no year, so this uses {day(p.end)}.", "at")
    elif season:
        d.put("at", _next(today, season))
        d.assume(f"The rules are read for one day, so {season} is read as {day(_next(today, season))}.", "at")
    elif r.has("now"):
        d.put("at", today)
    elif before := d.context.previous.get("at"):
        d.put("at", before, "previous")
    elif now or (5, 1) <= (today.month, today.day) <= (9, 15):
        d.put("at", today, "default")
        d.assume(f"The question gave no date, so this uses today, {day(today)}.", "at")
        if now:
            d.ask("at", "Another date?", [(iso, day(x)) for iso, x in offers.items() if x != today], required=False)
    else:
        d.put("at", _next(today, "summer"), "default")
        d.assume(f"The question gave no date. Most summer limits run from May to 15 September, so this shows {day(_next(today, 'summer'))}.", "at")
    return d.values["at"]


def _place(d: Draft) -> str:
    """The place: the county of a town, a state, a region or the whole country."""
    r, towns = d.r, names.towns(d.repo)
    if (pressed := d.choices.get("area")) and pressed in _counties():
        d.put("area", pressed, "choice")
        return pressed
    found: dict[str, list[str]] = {}
    for id in r.names.get("city", []):
        found.setdefault(towns[id].name, []).append(id)
    picks = [next((i for i in ids if towns[i].state in r.states), ids[0]) for ids in found.values()]
    states = [s for s in r.states if s not in {towns[p].state for p in picks}]
    if "NYH" in r.hubs:
        id, state = HARBOR, "NJ"
        d.assume("The gasoline rules go by county. New York Harbor is read as Union County, NJ, where Colonial Pipeline ends.", "area")
    elif picks:
        id, state = names.county_of(d.repo, picks[0]), towns[picks[0]].state
        d.assume(f"The gasoline rules go by county, so {towns[picks[0]].name} is read as {area_text(id)}.", "area")
        twins = [t for t in found[towns[picks[0]].name] if t != picks[0]]
        if twins and state not in r.states:
            d.ask("area", f"Another {towns[picks[0]].name}?", [(names.county_of(d.repo, t), t) for t in twins[:4]], required=False)
    elif states:
        id = state = states.pop(0)
    else:
        state, named = None, r.regions or ([d.context.region] if r.has("here") and d.context.region else [])
        if r.countries and not named:
            raise CannotAnswer(f"These are rules of the United States. BARREL has none for {r.countries[0]}.")
        if named or not d.context.previous.get("area"):
            id = named[0] if named else "US"
            d.put("area", id, "question" if r.regions else "screen" if named else "default")
            if not named:
                d.assume("The question did not name a place, so this covers the whole country.", "area")
        else:
            id = d.context.previous["area"]
            d.put("area", id, "previous")
            d.assume(f"This keeps the place of the answer before: {area_text(id)}.")
        d.others += [place_text(x) for x in named[1:] if x != "US" and L.padd_of(x) != L.padd_of(id)]
        return id
    d.put("area", id)
    seen = {L.padd_of(L.region_of_state(s)) for s in (state, *states, *(towns[p].state for p in picks))}
    more = picks[0 if "NYH" in r.hubs else 1:]
    if more:
        d.ask("area", "The other place in your question?" if len(more) == 1 else "The other places in your question?", [(names.county_of(d.repo, p), p) for p in more[:6]], required=False)
    d.others += [*(towns[p].name for p in more), *map(L.state_name, states), *(place_text(x) for x in r.regions if x != "US" and L.padd_of(x) not in seen)]
    return id


def _offer_parts(d: Draft, id: str, on: date) -> None:
    """Buttons for the parts of a state that has several sets of rules."""
    if id not in L.STATE_WORDS or d.missing:
        return
    _, inside = _areas(d.repo, on, "terminal", id)
    whole = [(next((c for c in a.counties if c not in a.split), None), a.label) for a in inside]
    if len(inside) > 1:
        d.ask("area", f"One part of {L.state_name(id)}?", [(county, label) for county, label in whole if county][:8], required=False)


def _who(d: Draft) -> None:
    if level := next(iter(d.r.names.get("level", [])), None):
        d.put("level", level)


# ---------------------------------------------------------------------------
# The rules of a place: the question
# ---------------------------------------------------------------------------
def fill_rules(d: Draft) -> None:
    r = d.r
    waivers = "waivers" in r.names.get("ask", [])
    on, id = _day(d, now=waivers), _place(d)
    season, turn = next(iter(r.names.get("season", [])), None), next(iter(r.names.get("turn", [])), None)
    kind = next(iter(r.names.get("blend", [])), None) or next((KIND_OF[p] for p in r.products if p in KIND_OF), None)
    if turn or r.has("when", "how_long"):
        d.put("look_for", "season")
        if turn:                                                        # winter gasoline starts where summer gasoline ends
            d.put("turn", turn if season != "winter" else "end" if turn == "start" else "start")
        elif season == "winter":
            d.put("turn", "end")
    elif waivers:
        d.put("look_for", "waivers")
    elif kind and r.has("restore", "must"):
        d.put("needs", BASE_OF.get(kind, kind))
    elif "grades" in r.names.get("ask", []) and (r.has("how_many", "rank") or id in BROAD):
        d.put("look_for", "grades")
        if id not in ("US", *PADDS):
            padd = L.padd_of(id if id in REGIONS else L.region_of_state(id if id in L.STATE_WORDS else _counties()[id].state))
            d.put("area", padd, d.origins["area"])
            d.assume(f"BARREL counts grades by region, so {area_text(id)} is read as {place_text(padd)}.", "area")
    _who(d)
    if size := next((s for s in r.sizes if s.unit == "psi"), None):
        d.put("rvp", size.value)
    if r.ethanol is not None and r.ethanol != 10 and id in (*BROAD, *L.STATE_WORDS):
        d.others.append("no ethanol" if r.ethanol == 0 else f"{r.ethanol:g}% ethanol")
    if d.values.get("look_for", "limit") == "limit":
        _offer_parts(d, id, on)


# ---------------------------------------------------------------------------
# Shared by the answers
# ---------------------------------------------------------------------------
def _areas(repo: Repo, on: date, level: str, id: str) -> tuple[Page, list[Any]]:
    """The gasoline areas of a state or a region on one day."""
    page = read(repo, ROUTER, MAP, date=on, level=level)
    return page, [a for a in page.data.areas if id in {"US", a.state, a.padd, L.region_of_state(a.state)}]


def _one(id: str, inside: Sequence[Any] | None = None) -> str | None:
    """The area behind a place, when there is only one."""
    return id if id in _counties() else inside[0].id if inside is not None and len(inside) == 1 else None


def _tenths(value: float | None) -> int:
    """The rules give tenths of a pound, and California gives hundredths."""
    return 2 if value is not None and round(value, 1) != value else 1


def _psi(w: Writer, page: Page, label: str, field: str, cls: DataClass | str = DataClass.REPORTED) -> Shown:
    return page.figure(w, label, field, "psi", cls, digits=_tenths(page.get(field)))


def _psi_cell(value: float | None, field: str, cls: DataClass | str = DataClass.REPORTED) -> AssistantCell:
    return AssistantCell(text=with_unit(value, "psi", digits=_tenths(value)), value=value, data_class=cls, field=field) if value is not None else AssistantCell()               # type: ignore[arg-type]


def _limit(w: Writer, page: Page, a: Any) -> str:
    """The limit of one area on the map in words: "7.4 psi, with or without ethanol"."""
    base, mixed = (_psi(w, page, f"{a.label}, pressure limit {text}", f"areas[id={a.id}].limits.{x}.psi") for x, text in (("base", "without ethanol"), ("e10", "with 10% ethanol")))
    return f"{base}, with or without ethanol" if base.value == mixed.value else f"{base}, or {mixed} with 10% ethanol" if mixed.value is not None else str(base)


def _inside(labels: Iterable[str]) -> str:
    """Names of areas in a sentence, at most three: "El Paso, TX and the rest of Texas"."""
    found = [f"the {x[0].lower()}{x[1:]}" if x.startswith("Rest of") else x for x in labels]
    return listed(found) if len(found) <= 3 else f"{', '.join(found[:3])} and elsewhere"


def _grade(name: str, base: str | None) -> str:
    """A grade in a sentence. Some names repeat the limit, and a number belongs in a figure."""
    if re.search(r"\d", name):
        return f"a special {base or 'grade'}"
    return name[0].lower() + name[1:] if name.split(" ")[0] in {"Summer", "Ordinary"} else name


def _to(repo: Repo, q: Any, id: str) -> str:
    return links.screen("specs", as_of=repo.as_of, at=q.at, params={links.AREA: id, links.LEVEL: q.level if q.level != "terminal" else ""})


def _on_screen(q: Any) -> dict[str, str]:
    """The view that answers the question. A blend goes with it, in the words of the screen's own address, without what is usual there."""
    if not isinstance(q, BlendInputs):
        return {links.VIEW: {"season": "dates", "waivers": "dates", "grades": "grades"}.get(q.look_for, "")}
    number = lambda x, usual=None: "" if x is None or x == usual else f"{x:g}"
    return {"show": "blend", "type": q.kind if q.kind != "CBOB" else "", "grade": q.octane.lower() if q.octane != "REGULAR" else "", "rvp": number(q.rvp) or "none", "basis": {True: "after", False: "before", None: ""}[q.after_ethanol],
            "ethanol": number(q.ethanol, 10.0), "sulfur": number(q.sulfur)}


def _finish(w: Writer, repo: Repo, q: Any, page: Page) -> None:
    """The screen, the documents behind the rules, and what the rules do not hold."""
    local = q.area not in BROAD
    w.link("Gasoline specifications", "specs", at=q.at, region=None if local or q.area == "US" else q.area,
           params={links.AREA: q.area if local else "", links.LEVEL: q.level if q.level != "terminal" else "", **_on_screen(q)})
    begins = lambda text: text.split(". ")[0]
    w.limits += [x for x in page.data.limitations[:2] if begins(x) not in map(begins, w.limits)]        # both lists of the endpoint can say when the rules were checked
    for s in page.data.sources[:4]:
        w.refer(f"{s.publisher}, {s.title}", url=s.url)


# ---------------------------------------------------------------------------
# The rules of a place: the answers
# ---------------------------------------------------------------------------
def gasoline_rules(repo: Repo, q: RulesInputs) -> Findings:
    w = Writer(repo)
    page, inside = _areas(repo, q.at, q.level, q.area) if q.area not in _counties() else (None, None)
    if page and not inside:
        raise CannotAnswer(f"The gasoline rules have no area {_where(q.area)}.")
    single = _one(q.area, inside)
    if q.look_for == "waivers":
        shown = _waivers(w, repo, q, single, page, inside)
    elif q.look_for == "grades" and q.area in ("US", *PADDS):
        shown = _count_grades(w, repo, q)
    elif q.look_for == "season":
        shown = _season_of_one(w, repo, q, single) if single else _seasons(w, repo, q)
    elif single:
        shown = _one_area(w, repo, q, single)
    elif q.needs:
        shown = _who_needs(w, repo, q, page, inside)
    elif q.rvp:
        shown = _with_limit(w, repo, q, page, inside)
    elif q.area == "US":
        shown = _country(w, page)
    else:
        shown = _several(w, repo, q, page, inside)
    _finish(w, repo, q, shown)
    w.suggestions += ["Can I deliver 9 psi CBOB to Houston on 15 June?", "When does summer gasoline start?" if q.look_for != "season" else "Which areas need reformulated gasoline?", "How many gasoline grades does the Midwest need?" if q.look_for != "grades" else
                      "What is the RVP limit in Chicago in July?", "What does RVP mean?"]
    return w.done()


def _one_area(w: Writer, repo: Repo, q: RulesInputs, id: str) -> Page:
    """One area on one day: the limit, the grade that fits, the season, and every rule behind it."""
    page = read(repo, ROUTER, AREA, id=id, date=q.at, level=q.level)
    x = page.data
    if q.needs:
        w.lead(f"{'Yes' if x.grade.blendstock == q.needs else 'No'}. {x.label} takes {_grade(x.grade.name, x.grade.blendstock)} on {day(q.at)}." if x.grade.name else f"BARREL does not know which grade {x.label} needs on {day(q.at)}.")
    page.quote(w, "headline", lead=not q.needs)
    if x.grade.name and not q.needs:
        w.say(f"The grade that fits is {_grade(x.grade.name, x.grade.blendstock)}{_made_to(w, repo, q, x.grade.id)}.")
    if x.summer and x.summer.end < q.at and q.at.year < LAST_YEAR:                            # that summer is over, so the next one counts
        later = read(repo, ROUTER, AREA, id=id, date=date(q.at.year + 1, 7, 15), level=q.level)
        later.quote(w, "headline")
        x = later.data if later.data.summer else x
    if x.summer:
        w.say(_season(x.summer))
    x = page.data
    page.quote(w, "e15.text")
    for i, n in enumerate(x.notices):
        if n.kind == "waiver":
            page.quote(w, f"notices[{i}].text")
    now = {"applies": "Applies", "lifted": "Set aside", "kept": "Kept by the state", "unknown": "Not known", "out_of_season": "Out of season"}
    w.table = AssistantTable(title=f"Rules that cover {x.label}", source=page.source(), note=f"On {day(q.at)}, for {WHO[q.level]}.", columns=[
        AssistantColumn(id=id_, label=label, kind="text") for id_, label in (("rule", "Rule"), ("layer", "Made by"), ("limit", "Limit"), ("season", "Season"), ("now", "On this date"), ("text", "What it says"))],
        rows=[AssistantRow(id=r.id, cells=[AssistantCell(text=t) for t in (r.name, {"federal": "Federal government", "state": "State"}[r.layer], r.limit, r.season, now[r.now], r.text)]) for r in x.rules])
    w.limits += list(x.cautions[:2])
    return page


def _made_to(w: Writer, repo: Repo, q: RulesInputs, grade: str) -> str:
    """The pressure a grade is made to, before and after ethanol."""
    page = read(repo, ROUTER, GRADES, year=q.at.year, level=q.level)
    g = page.get(f"grades[id={grade}]")
    if g.neat is None or g.finished is None:
        return ""
    before = _psi(w, page, f"{g.name}, most pressure before ethanol", f"grades[id={grade}].neat", DataClass.ESTIMATED if "estimate" in g.basis.lower() else DataClass.REPORTED)
    after = _psi(w, page, f"{g.name}, most pressure with ethanol in it", f"grades[id={grade}].finished")
    return f": at most {before} before ethanol and {after} with ethanol in it"


def _start(s: Any, level: str) -> tuple[date, str]:
    """The first day of a season for one part of the chain. Some rules date filling stations only, and then that day counts."""
    own = {"refinery": s.refinery_start, "terminal": s.terminal_start, "retail": s.retail_start}[level]
    return (own, WHO[level]) if own else (s.retail_start, WHO["retail"])


def _season(s: Any) -> str:
    """When a summer season starts for each part of the chain, and its last day."""
    starts: dict[date, list[str]] = {}
    for who, first in ((WHO["refinery"], s.refinery_start), (WHO["terminal"], s.terminal_start), (WHO["retail"], s.retail_start)):
        if first is not None:                                       # some states set no date for one of the three
            starts.setdefault(first, []).append(who)
    if len(starts) == 1 and len(next(iter(starts.values()))) == 3:
        text = f"on {day(next(iter(starts)))} for the whole chain"
    else:
        text = ", and ".join(f"on {day(d)} for {listed([p for w in who for p in w.split(' and ')])}" for d, who in sorted(starts.items()))
    return f"The summer limit starts {text}. The last day is {day(s.end)}."


def _season_of_one(w: Writer, repo: Repo, q: RulesInputs, id: str) -> Page:
    """The summer season of one area."""
    page = read(repo, ROUTER, AREA, id=id, date=date(q.at.year, 7, 15), level=q.level)
    x = page.data
    if x.summer is None:
        w.lead(f"No federal or state summer limit applies in {x.label} in {q.at.year}.")
        page.quote(w, "headline")
        return page
    first, who = _start(x.summer, q.level)
    if q.turn == "end":
        w.lead(f"In {x.label} the last day of the summer limit is {day(x.summer.end)}. Winter gasoline may follow on {day(x.summer.end + timedelta(days=1))}.")
    else:
        w.lead(f"In {x.label} the summer limit starts on {day(first)} at {who}.")
    w.say(_season(x.summer))
    if q.turn == "end" and q.at < first:                                  # it is winter on the day asked about
        read(repo, ROUTER, AREA, id=id, date=q.at, level=q.level).quote(w, "headline")
    page.quote(w, "headline")
    w.table = AssistantTable(title=f"Limits through {q.at.year} in {x.label}", source=page.source(), columns=[AssistantColumn(id=id_, label=label, kind=kind) for id_, label, kind in (           # type: ignore[arg-type]
        ("who", "Who", "text"), ("from", "From", "date"), ("to", "To", "date"), ("limit", "Limit", "text"), ("rule", "Rule", "text"))],
        rows=[AssistantRow(id=str(i), cells=[AssistantCell(text=t) for t in (upper(WHO[p.level]), p.start.isoformat(), p.end.isoformat(), p.limits.text if p.limits else "No limit", p.rule)]) for i, p in enumerate(x.periods)])
    return page


def _seasons(w: Writer, repo: Repo, q: RulesInputs) -> Page:
    """The summer seasons of a state, a region or the country."""
    page = read(repo, ROUTER, CALENDAR, year=q.at.year)
    x = page.data
    if q.area == "US":
        turns = x.turns.retail if q.level == "retail" else x.turns.terminal
        if q.turn == "end":
            i = max(range(len(turns)), key=lambda k: len(turns[k].looser))
            field = f"turns.{'retail' if q.level == 'retail' else 'terminal'}[{i}].looser"
            n = w.figure(f"Areas that get a looser limit on {day(turns[i].date)}", len(turns[i].looser), "areas", DataClass.DERIVED, source=page.source(field), working=AssistantWorking(rule="count", text="A count of the areas on the list", of=[]), digits=0)
            w.lead(f"Most of the country can switch to winter gasoline on {day(turns[i].date)}: the summer limit ends the day before in {n}.")
        page.quote(w, "headline", lead=q.turn != "end")
        days = sorted({t.date for t in (*x.turns.terminal, *x.turns.retail)})
        text = lambda group, d: next((t.text.split(": ", 1)[-1] for t in group if t.date == d), "No change")             # noqa: E731
        w.table = AssistantTable(title=f"Days on which limits change in {x.year}", source=page.source(), columns=[AssistantColumn(id="date", label="From", kind="date"), AssistantColumn(id="terminal", label="At terminals", kind="text"),
                                                                                                                AssistantColumn(id="retail", label="At filling stations", kind="text")],
                                 rows=[AssistantRow(id=d.isoformat(), cells=[AssistantCell(text=t) for t in (d.isoformat(), text(x.turns.terminal, d), text(x.turns.retail, d))]) for d in days])
        return page
    rows = [a for a in x.areas if q.area in {a.state, a.padd, L.region_of_state(a.state)} and a.summer]
    if not rows:
        w.lead(f"No federal or state summer limit applies {_where(q.area)} in {x.year}.")
        return page
    first = lambda a: _start(a.summer, q.level)[0]                         # noqa: E731
    start, end = (Counter(v).most_common(1)[0][0] for v in ([first(a) for a in rows], [a.summer.end for a in rows]))
    alike = "every area" if all((first(a), a.summer.end) == (start, end) for a in rows) else "most areas"
    if q.turn == "end":
        w.lead(f"In {alike} {_where(q.area)} the last day of the summer limit is {day(end)}. It starts on {day(start)} at {WHO[q.level]}.")
    else:
        w.lead(f"In {alike} {_where(q.area)} the summer limit starts on {day(start)} at {WHO[q.level]}. The last day is {day(end)}.")
    for a in [a for a in rows if (first(a), a.summer.end) != (start, end)][:3]:
        w.say(f"{upper(_inside([a.label]))}: from {day(first(a))} to {day(a.summer.end)}.")
    classes = {c.id: c.label for c in x.classes}
    w.table = AssistantTable(title=f"Summer season of {x.year} {_where(q.area)}", source=page.source(), columns=[AssistantColumn(id=id_, label=label, kind=kind) for id_, label, kind in (          # type: ignore[arg-type]
        ("area", "Area", "text"), ("refinery", "Refineries", "date"), ("terminal", "Terminals", "date"), ("retail", "Filling stations", "date"), ("end", "Last day", "date"), ("limit", "Limit", "text"))],
        rows=[AssistantRow(id=a.id, cells=[AssistantCell(text=t) for t in (a.label, *(d.isoformat() if d else None for d in (a.summer.refinery_start, a.summer.terminal_start, a.summer.retail_start, a.summer.end)), classes.get(a.summer.class_id))])
              for a in rows])
    return page


def _country(w: Writer, page: Page) -> Page:
    """The whole country on one day: how much gasoline is sold under each limit."""
    page.quote(w, "headline", lead=True)
    page.quote(w, "next_change.text")
    used = [c for c in page.data.classes if c.areas]
    cell = lambda c, f, v, cls=DataClass.DERIVED: AssistantCell(value=v, data_class=cls, field=f"classes[id={c.id}].{f}")             # noqa: E731
    w.table = AssistantTable(title=f"Limits on {day(page.data.date)}, strictest first", source=page.source(), note="Shares of demand follow population inside a state. They are estimates.", columns=[
        AssistantColumn(id="limit", label="Limit", kind="text"), AssistantColumn(id="areas", label="Areas"), AssistantColumn(id="share", label="Share of US gasoline demand", unit="%")],
        rows=[AssistantRow(id=c.id, cells=[AssistantCell(text=c.label), cell(c, "areas", c.areas), cell(c, "share.value", c.share.value, c.share.data_class) if c.share.value is not None else AssistantCell()]) for c in used])
    if all(c.share.value is not None for c in used):
        w.charts.append(AssistantBarChart(title="Share of US gasoline demand under each limit", unit="%", categories=[c.label for c in used], horizontal=True, source=page.source(), series=[AssistantBars(id="share", name="Share of demand", values=[c.share.value for c in used])]))
    return page


def _several(w: Writer, repo: Repo, q: RulesInputs, page: Page, inside: list[Any]) -> Page:
    """Several areas on one day: the strictest limit, the loosest one, and a table of all."""
    order = {c.id: c.order for c in page.data.classes}
    known = sorted((a for a in inside if a.limits and a.limits.base.psi is not None), key=lambda a: (order.get(a.class_id, 99), -(a.share.value or 0)))
    where = _where(q.area)
    if not known:
        free = all(a.class_id == "none" for a in inside)
        w.lead(f"No federal or state pressure limit applies {where} on {day(q.at)}." if free else f"BARREL does not know the limits {where} on {day(q.at)}.")
        if after := min((a.next.date for a in inside if a.next), default=None):
            w.say(f"The next change comes on {day(after)}.")
    else:
        strict, loose = ([a for a in known if a.class_id == end.class_id] for end in (known[0], known[-1]))
        if strict[0].class_id == loose[0].class_id:
            w.lead(f"{'Every area' if len(known) == len(inside) else 'Every area with a known limit'} {where} has the same limit on {day(q.at)}: {_limit(w, page, strict[0])}.")
        else:
            w.lead(f"The strictest limit {where} on {day(q.at)} is {_limit(w, page, strict[0])}, in {_inside(a.label for a in strict)}. The loosest is {_limit(w, page, loose[0])}, in {_inside(a.label for a in loose)}.")
        last = Counter(a.until for a in known if a.until).most_common(1)
        if last:
            w.say(f"Most of these limits hold until {day(last[0][0])}.")
    for id_, text in (("exempt", "outside the federal rule"), ("unknown", "not known to BARREL")):
        if odd := [a.label for a in inside if a.class_id == id_]:
            w.say(f"{_inside(odd)} {'are' if len(odd) > 1 else 'is'} {text}." if id_ == "exempt" else f"The limit in {_inside(odd)} is {text}.")
    _area_table(w, repo, q, page, [*known, *(a for a in inside if a not in known)], f"Limits {where} on {day(q.at)}")
    if len(known) > 1:
        shown = known[:16]
        w.charts.append(AssistantBarChart(title=f"Pressure limit {where}, strictest first", unit="psi", categories=[a.label for a in shown], horizontal=True, source=page.source(), series=[
            AssistantBars(id="base", name="Without ethanol", values=[a.limits.base.psi for a in shown]), AssistantBars(id="e10", name="With 10% ethanol", values=[a.limits.e10.psi for a in shown])]))
    return page


def _with_limit(w: Writer, repo: Repo, q: RulesInputs, page: Page, inside: list[Any]) -> Page:
    """The areas that have one limit, such as 7.8 psi."""
    found = sorted((a for a in inside if a.limits and q.rvp in (a.limits.base.psi, a.limits.e10.psi)), key=lambda a: -(a.share.value or 0))
    where = _where(q.area)
    if not found:
        w.lead(f"No area {where} has that limit on {day(q.at)}.")
        page.quote(w, "headline")
        return page
    a = found[0]
    limit = _psi(w, page, f"{a.label}, pressure limit", f"areas[id={a.id}].limits.{'base' if a.limits.base.psi == q.rvp else 'e10'}.psi")
    w.lead(f"On {day(q.at)} a limit of {limit} applies in {_inside(x.label for x in found)}.")
    w.say("The table shows the limit of each one without ethanol and with 10% ethanol.")
    _area_table(w, repo, q, page, found, f"Areas {where} with this limit on {day(q.at)}")
    return page


def _waivers(w: Writer, repo: Repo, q: RulesInputs, id: str | None, page: Page | None, inside: list[Any] | None) -> Page:
    """The waivers in force on one day."""
    page = read(repo, ROUTER, AREA, id=id, date=q.at, level=q.level) if id else page
    states = {a.state for a in inside or []}
    found = [i for i, n in enumerate(page.data.notices) if n.kind == "waiver" and (id or not n.states or states & set(n.states))]
    if found:
        for k, i in enumerate(found[:5]):
            page.quote(w, f"notices[{i}].text", lead=k == 0)
    else:
        w.lead(f"BARREL knows of no waiver of the gasoline rules {f'in {page.data.label}' if id else _where(q.area)} on {day(q.at)}.")
    page.quote(w, "headline")
    if found:
        w.table = AssistantTable(title=f"Waivers in force on {day(q.at)}", source=page.source(), columns=[AssistantColumn(id=id_, label=label, kind=kind) for id_, label, kind in (            # type: ignore[arg-type]
            ("name", "Waiver", "text"), ("from", "From", "date"), ("to", "To", "date"), ("states", "States", "text"))],
            rows=[AssistantRow(id=n.id, cells=[AssistantCell(text=t) for t in (n.title, n.start.isoformat(), n.end.isoformat() if n.end else None, ", ".join(n.states) or "All")]) for n in (page.data.notices[i] for i in found)])
    return page


def _area_table(w: Writer, repo: Repo, q: Any, page: Page, areas: list[Any], title: str) -> None:
    share = lambda a: AssistantCell(value=a.share.value, data_class=a.share.data_class, field=f"areas[id={a.id}].share.value") if a.share.value is not None else AssistantCell()             # noqa: E731
    w.table = AssistantTable(title=title, source=page.source(), note="Shares of demand follow population inside a state. They are estimates.", columns=[
        AssistantColumn(id="area", label="Area", kind="text"), AssistantColumn(id="base", label="Without ethanol"), AssistantColumn(id="e10", label="With 10% ethanol"), AssistantColumn(id="grade", label="Grade that fits", kind="text"),
        AssistantColumn(id="until", label="Until", kind="date"), AssistantColumn(id="share", label="Share of US demand", unit="%")],
        rows=[AssistantRow(id=a.id, to=_to(repo, q, a.counties[0]) if a.counties else None, cells=[AssistantCell(text=a.label), *(_psi_cell(getattr(a.limits, f).psi if a.limits else None, f"areas[id={a.id}].limits.{f}.psi") for f in ("base", "e10")),
                                                                                                 AssistantCell(text=a.grade.name if a.grade else None), AssistantCell(text=a.until.isoformat() if a.until else None),
                                                                                                 share(a)]) for a in areas[:40]])


def _period_of(page: Page, region: str, on: date) -> str:
    """The field of the grades that a region needs on one day."""
    periods = page.get(f"regions[id={region}].periods")
    i = next((i for i, p in enumerate(periods) if p.start <= on <= p.end), None)
    if i is None:
        raise CannotAnswer(f"BARREL has no count of grades for {day(on)}.")
    return f"regions[id={region}].periods[{i}]"


def _count_grades(w: Writer, repo: Repo, q: RulesInputs) -> Page:
    """How many grades a region needs at once."""
    page = read(repo, ROUTER, GRADES, year=q.at.year, level=q.level)
    x = page.data
    counts = {r.id: page.get(f"{_period_of(page, r.id, q.at)}.count") for r in x.regions}
    many = lambda r: page.figure(w, f"Gasoline grades that {place_text(r)} needs on {day(q.at)}", f"{_period_of(page, r, q.at)}.count", "", DataClass.DERIVED)               # noqa: E731
    least = "at least " if page.get(f"{_period_of(page, q.area, q.at)}.at_least") else ""
    if q.area == "US":
        most = max(PADDS, key=lambda r: counts.get(r, 0))
        ties = [r for r in PADDS if counts.get(r) == counts[most]]
        w.lead(f"{upper(listed([place_text(r) for r in ties]))} {'needs' if len(ties) == 1 else 'need'} the most gasoline grades on {day(q.at)}: {many(most)}{' each' if len(ties) > 1 else ''}. The whole country needs {least}{many('US')}.")
    else:
        w.lead(f"{upper(place_text(q.area))} needs {least}{many(q.area)} different gasoline {'grade' if counts[q.area] == 1 else 'grades'} on {day(q.at)}. The whole country needs {many('US')}.")
    page.quote(w, "headline")
    field, names_ = _period_of(page, q.area, q.at), {g.id: g for g in x.grades}
    uses = page.get(f"{field}.grades")
    cell = lambda f, v, cls: AssistantCell(value=v, data_class=cls, field=f) if v is not None else AssistantCell()             # noqa: E731
    known = lambda g: DataClass.ESTIMATED if "estimate" in g.basis.lower() else DataClass.REPORTED             # noqa: E731
    w.table = AssistantTable(title=f"Grades that {place_text(q.area)} needs on {day(q.at)}", source=page.source(), note="Shares of demand follow population inside a state. They are estimates.", columns=[
        AssistantColumn(id="grade", label="Grade", kind="text"), AssistantColumn(id="neat", label="Before ethanol"), AssistantColumn(id="finished", label="With ethanol"), AssistantColumn(id="areas", label="Areas"),
        AssistantColumn(id="share", label="Share of demand", unit="%")],
        rows=[AssistantRow(id=u.id, cells=[AssistantCell(text=names_[u.id].name), _psi_cell(names_[u.id].neat, f"grades[id={u.id}].neat", known(names_[u.id])), _psi_cell(names_[u.id].finished, f"grades[id={u.id}].finished"),
                                           cell(f"{field}.grades[{j}].areas", u.areas, DataClass.DERIVED), cell(f"{field}.grades[{j}].share.value", u.share.value, u.share.data_class)]) for j, u in enumerate(uses)])
    w.charts.append(AssistantBarChart(title=f"Gasoline grades needed on {day(q.at)}", unit="", categories=[r.short for r in x.regions if r.id != "US"], source=page.source(), series=[AssistantBars(id="count", name="Grades", values=[counts[r.id] for r in x.regions if r.id != "US"])]))
    return page


def _who_needs(w: Writer, repo: Repo, q: RulesInputs, page: Page, inside: list[Any]) -> Page:
    """The areas that need one type of gasoline."""
    grades = read(repo, ROUTER, GRADES, year=q.at.year, level=q.level)
    ids = {g.id for g in grades.data.grades if g.blendstock == q.needs and g.neat is not None}
    kind = KINDS[SOLD_AS[q.needs]]
    found = sorted((a for a in inside if a.grade and a.grade.id in ids), key=lambda a: -(a.share.value or 0))
    if not found:
        w.lead(f"No area {_where(q.area)} needs a summer grade of {q.needs} on {day(q.at)}.")
    elif q.area in ("US", *PADDS):
        field = _period_of(grades, q.area, q.at)
        uses = [j for j, u in enumerate(grades.get(f"{field}.grades")) if u.id in ids]
        named = {g.id: g.name for g in grades.data.grades}
        fig = lambda j, f, label, unit: grades.figure(w, f"{named[grades.get(f'{field}.grades[{j}].id')]}, {label.lower()}, {place_text(q.area)}", f"{field}.grades[{j}].{f}", unit, digits=0 if unit == "areas" else None)             # noqa: E731
        n, share = ([fig(j, f, label, unit) for j in uses] for f, label, unit in (("areas", "Areas", "areas"), ("share", "Share of gasoline demand", "%")))
        total = lambda parts, label, unit: parts[0] if len(parts) == 1 else w.work(label, "sum", parts, unit, "The grades added up")             # noqa: E731
        w.lead(f"{upper(kind)} is needed in {total(n, 'Areas', 'areas')} {_where(q.area)} on {day(q.at)}, with {total(share, 'Share of gasoline demand', '%')} of the gasoline demand there.")
        w.say(f"The largest {'is' if len(found) == 1 else 'are'} {listed([a.label for a in found[:4]])}.")
    else:
        w.lead(f"{upper(kind)} is needed in {_inside(a.label for a in found)} on {day(q.at)}.")
    if q.needs == "RBOB" and (own := [a.label for a in inside if a.grade and a.grade.id.startswith(("CARBOB", "AZRBOB"))]):
        w.say(f"{_inside(own)} {'have' if len(own) > 1 else 'has'} a reformulated gasoline of {'their' if len(own) > 1 else 'its'} own, so {'they are' if len(own) > 1 else 'it is'} not in this list.")
    if found:
        _area_table(w, repo, q, page, found, f"Areas that need {kind} on {day(q.at)}")
    return page


# ---------------------------------------------------------------------------
# May this blend be delivered? The question
# ---------------------------------------------------------------------------
def fill_blend(d: Draft) -> None:
    r = d.r
    on, id = _day(d, now=True), _place(d)
    _which(d, id, on)
    if size := next((s for s in r.sizes if s.unit == "psi"), None):
        d.put("rvp", size.value)
    for name in ("ethanol", "after_ethanol", "sulfur"):
        if getattr(r, name) is not None:
            d.put(name, getattr(r, name))
    if octane := next(iter(r.names.get("octane", [])), None):
        d.put("octane", octane)
    _who(d)
    if "ethanol" not in d.values and "ethanol" not in d.context.previous:
        d.assume("The question did not say how much ethanol the blend holds, so this uses 10%.", "ethanol")
    _offer_parts(d, id, on)


def _which(d: Draft, id: str, on: date) -> None:
    """The type of gasoline. "Gasoline" alone, or a blend by its ethanol or its pressure, is read as the finished gasoline that the place takes."""
    r, said = d.r, [*d.r.names.get("blend", []), *(KIND_OF[p] for p in d.r.products if p in KIND_OF)]
    if pressed := d.chosen("kind", tuple(KINDS)):
        d.put("kind", pressed, "choice")
    elif said:
        d.put("kind", said[0])
        d.others += [KINDS[k] for k in said[1:]]
    elif r.products or r.sizes or r.ethanol is not None:
        single = _one(id, _areas(d.repo, on, "terminal", id)[1] if id not in _counties() else None)
        base = read(d.repo, ROUTER, AREA, id=single, date=on).data.grade.blendstock if single else None
        kind = SOLD_AS.get(base or "", "CONVENTIONAL")
        d.put("kind", kind, "default")
        d.assume(f"The question did not name a type, so this uses {KINDS[kind]}" + (", the type that this place takes." if base in SOLD_AS else "."), "kind")
        d.ask("kind", "Another type?", [(k, upper(text)) for k, text in KINDS.items() if k != kind], required=False)
    else:
        d.ask("kind", "Which type of gasoline?", [(k, upper(text)) for k, text in KINDS.items()])


# ---------------------------------------------------------------------------
# May this blend be delivered? The answer
# ---------------------------------------------------------------------------
_SAID = {"yes": "Yes", "no": "No", "unknown": "Not known"}


def blend_check(repo: Repo, q: BlendInputs) -> Findings:
    w, single = Writer(repo), q.area
    if q.area not in _counties():
        inside = _areas(repo, q.at, q.level, q.area)[1]
        if not inside:
            raise CannotAnswer(f"The gasoline rules have no area {_where(q.area)}.")
        single = _one(q.area, inside)
    body = {"area": single or inside[0].id, "date": q.at.isoformat(), "level": q.level, "type": q.kind, "octane": q.octane, "ethanol": q.ethanol, "rvp": q.rvp, "rvp_after_ethanol": q.after_ethanol, "sulfur": q.sulfur}
    page = read(repo, ROUTER, CHECK, body={k: v for k, v in body.items() if v is not None})
    if single:
        _one_delivery(w, page)
    else:
        _many_deliveries(w, repo, q, page, inside)
    used = [r for r in page.data.elsewhere.regions if r.yes is not None]
    if used:
        w.charts.append(AssistantBarChart(title=f"Where this blend is legal on {day(q.at)}, by share of gasoline demand", unit="%", categories=[r.name for r in used], horizontal=True, stacked=True, source=page.source(), series=[
            AssistantBars(id=id_, name=name, values=[getattr(r, id_) for r in used]) for id_, name in (("yes", "Legal"), ("no", "Not legal"), ("unknown", "Not known"))]))
    w.limits += list(page.data.cautions[:2])
    _finish(w, repo, q, page)
    grade = {"RBOB": "RBOB", "CBOB": "CBOB", "RFG": "RBOB"}.get(q.kind, "conventional gasoline")
    w.suggestions += ["What is the RVP limit in Houston in July?", f"What is the cheapest way to bring {grade} to New York Harbor?", "When does summer gasoline start?", "Which areas need reformulated gasoline?"]
    return w.done()


def _one_delivery(w: Writer, page: Page) -> None:
    """One blend, one place, one day: the answer, the rule behind it, how long it lasts, and what would change it."""
    x = page.data
    page.quote(w, "headline", lead=True)
    page.quote(w, "reason")
    p = x.pressure
    if p and p.given == "before" and p.after.low is not None and p.after.high is not None and p.after.high != p.before.high:
        low, high = (_psi(w, page, f"Pressure with the ethanol in it, {text}", f"pressure.after.{end}", p.data_class) for end, text in (("low", "low end"), ("high", "high end")))
        w.say(f"With the ethanol in it, the pressure would be about {low}." if low.value == high.value else f"With the ethanol in it, the pressure would be about {low} to {high}. That is an estimate.")
    if x.holds:
        page.quote(w, "holds.text")
    for i in range(min(3, len(x.fixes))):
        page.quote(w, f"fixes[{i}]")
    page.quote(w, "elsewhere.text")
    w.table = AssistantTable(title="What each set of rules says", source=page.source(), columns=[AssistantColumn(id=id_, label=label, kind="text") for id_, label in (("rules", "Rules"), ("answer", "Allowed?"), ("text", "Why"))],
                             rows=[AssistantRow(id=r.id, cells=[AssistantCell(text=t) for t in (r.name, _SAID[r.answer], r.text)]) for r in x.layers])


def _many_deliveries(w: Writer, repo: Repo, q: BlendInputs, page: Page, inside: list[Any]) -> None:
    """One blend and one day in every area of a state, a region or the country."""
    x, where = page.data, _where(q.area)
    groups = {answer: sorted((a for a in inside if x.elsewhere.answers.get(a.id) == answer), key=lambda a: -(a.share.value or 0)) for answer in _SAID}
    yes, no = groups["yes"], groups["no"]
    padd = q.area if q.area in ("US", *PADDS) else None
    share = page.figure(w, f"Gasoline demand {where} in areas where this blend is legal", f"elsewhere.regions[id={padd}].yes", "%", DataClass.ESTIMATED) if padd else None
    with_share = f", with {share} of the gasoline demand there" if share and share.value else ""
    if not yes:
        w.lead(f"No. This blend is not legal in any area {where} on {day(q.at)}." if not groups["unknown"] else f"BARREL knows of no area {where} where this blend is legal on {day(q.at)}.")
    elif len(yes) == len(inside):
        w.lead(f"Yes. This blend is legal in every area {where} on {day(q.at)}.")
    else:
        w.lead(f"This blend is legal in some areas {where} on {day(q.at)}{with_share}: {_inside(a.label for a in yes)}.")
        if no:
            w.say(f"It is not legal in {_inside(a.label for a in no)}.")
    if groups["unknown"] and yes:
        w.say(f"The answer is not known for {_inside(a.label for a in groups['unknown'])}.")
    page.quote(w, "elsewhere.text")
    w.assumptions.append(f"The blend is {x.blend[0].lower()}{x.blend[1:]}.")
    rows = [(a, answer) for answer in ("yes", "no", "unknown") for a in groups[answer]]
    w.table = AssistantTable(title=f"Areas {where} on {day(q.at)}", source=read(repo, ROUTER, MAP, date=q.at, level=q.level).source(), note="Shares of demand follow population inside a state. They are estimates.", columns=[
        AssistantColumn(id="area", label="Area", kind="text"), AssistantColumn(id="answer", label="Allowed?", kind="text"), AssistantColumn(id="limit", label="Limit", kind="text"), AssistantColumn(id="share", label="Share of US demand", unit="%")],
        rows=[AssistantRow(id=a.id, to=_to(repo, q, a.counties[0]) if a.counties else None, cells=[AssistantCell(text=a.label), AssistantCell(text=_SAID[answer]), AssistantCell(text=a.limits.text if a.limits else a.reason.split(". ")[0]),
                                                                                                 AssistantCell(value=a.share.value, data_class=a.share.data_class, field=f"areas[id={a.id}].share.value") if a.share.value is not None else AssistantCell()])
              for a, answer in rows[:40]])


# ---------------------------------------------------------------------------
# The tools
# ---------------------------------------------------------------------------
RULE_EXAMPLES = ("What is the RVP limit in Houston in July?", "When does summer gasoline start?", "Which region needs the most gasoline grades?")
BLEND_EXAMPLES = ("Can I deliver 9 psi CBOB to Houston on 15 June?", "Can I sell E15 in Iowa in July?", "Where can I sell 9 lb CBOB in July?")


def _ready(path: str, method: str = "GET") -> str | None:
    return None if offered(ROUTER, path, method) else "The gasoline specifications part of BARREL is not available."


def _stamp() -> str:
    """The answers change with the day and with the files of rules."""
    from ..config import get_settings

    folder = get_settings().reference_dir
    return " ".join([str(date.today()), *(str(p.stat().st_mtime_ns) for n in ("gasoline_specs.json", "gasoline_spec_areas.csv") if (p := folder / n).exists())])


TOOLS = (
    Tool("gasoline_rules", "Look up gasoline rules", "The summer pressure limit of a place, when the season starts and ends, and the grades that a region needs.", "query", RulesInputs, fill_rules, gasoline_rules,
         needs=("barrel.analytics.specs",), ready=lambda: _ready(MAP), stamp=_stamp, examples=RULE_EXAMPLES),
    Tool("blend_check", "Check a gasoline delivery", "Whether a gasoline blend may be delivered to a place on a date, with the rule behind the answer.", "query", BlendInputs, fill_blend, blend_check,
         needs=("barrel.analytics.specs",), ready=lambda: _ready(CHECK, "POST"), stamp=_stamp, examples=BLEND_EXAMPLES),
)
