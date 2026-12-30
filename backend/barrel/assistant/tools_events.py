"""What happened: the library of documented events, and what one line of data did around an event.

The library keeps facts, causal statements and hindsight apart. This tool does the same. It quotes
the library word for word, and it never says that an event caused a move unless a source says so.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Annotated, Any, Literal, Sequence

import pandas as pd
from pydantic import AfterValidator, Field

from ..core.taxonomy import CORE_PRODUCTS, REGIONS
from ..store.repo import Repo
from . import lexicon as L
from . import links
from .answer import (AssistantCell, AssistantColumn, AssistantRow, AssistantTable, CannotAnswer, Findings, Writer, day, place_text, product_text, upper, when)
from .endpoints import offered, read
from .phrases import notice_of, rose, they
from .reader import Reading
from .tool import CoreProduct, Draft, Inputs, RegionChoice, Tool
from .tools_lines import MeasureChoice
from .tracks import MEASURES, find

ROUTER, PATH = "replay", "/events"
Category = Literal[tuple(L.EVENT_KINDS)]                   # type: ignore[valid-type]
StateChoice = Literal[tuple(L.STATE_WORDS)]                # type: ignore[valid-type]
SHOWN = 10                                                  # rows in a table when the question gives no number
#: The library is searched by word, and "Arkansas" holds "Kansas". These two states use their region instead.
INSIDE_ANOTHER = {"KS", "VA"}
#: A label for events of one kind. Other kinds use the library's own name.
SEVERAL = {"hurricane": "hurricanes", "winter_storm": "winter storms", "pipeline": "pipeline events", "fire": "refinery fires", "outage": "refinery outages", "closure": "refinery closures",
           "planned_maintenance": "periods of planned maintenance", "sale": "refinery sales", "conversion": "refinery conversions", "restart": "refinery restarts", "policy": "policy events", "geopolitical": "geopolitical events"}


def _known_event(value: str) -> str:
    """The id of an event in the library. Nothing else is accepted."""
    from ..analytics import events

    if any(value == e.id for e in events.library().events):
        return value
    raise ValueError("That is not an event in BARREL's library.")


EventId = Annotated[str, AfterValidator(_known_event)]


class EventInputs(Inputs):
    event: EventId | None = None                                            # one event. The rest choose from the library
    category: Category | None = None
    region: RegionChoice | None = None
    state: StateChoice | None = None
    product: CoreProduct | None = None
    measure: MeasureChoice | None = None                                    # the line to show around one event
    start: date | None = None
    end: date | None = None
    count: Annotated[int, Field(ge=1, le=50)] | None = None


#: The Colonial pipeline has stopped three times in the library.
COLONIAL = ("colonial-ransomware-2021", "colonial-line1-leak-2016-09", "colonial-line1-explosion-2016-10")


def fill_events(d: Draft) -> None:
    r = d.r
    if (r.names.get("event") or r.has("colonial")) and not one_event(d, COLONIAL):                   # "how long was the Colonial pipeline down in 2021"
        return
    if "event" not in d.values:
        if kind := kind_of(r):
            d.put("category", kind)
        if r.since or r.periods:
            d.put("start", r.since or r.periods[0].start)
            if r.periods:
                d.put("end", r.periods[-1].end)
        elif r.back:
            from .reader import back_to

            d.put("start", back_to(r.back, d.repo.latest_period("W").date()))
        if r.count:
            d.put("count", max(1, min(50, r.count)))
    product = r.product if r.product in CORE_PRODUCTS else None
    if product:
        d.put("product", product)
    if r.states and r.states[0] not in INSIDE_ANOTHER and "event" not in d.values:
        d.put("state", r.states[0])
    elif r.region:
        d.region(tuple(REGIONS), what="The event library")
    if measure := next((m for m in r.measures if m in MEASURES), None):
        d.put("measure", measure)


def kind_of(r: Reading) -> str | None:
    """The kind of event in the question, by the library's name for it."""
    named = next(iter(r.names.get("event_kind", [])), None)
    return named or ("hurricane" if "hurricane" in r.shocks else "winter_storm" if "cold" in r.shocks else "outage" if r.has("outage") and r.has("refinery") else None)


def in_period(repo: Repo, r: Reading) -> list[str]:
    """Market events of the kind and in the period that the question names: "the October 2012 storm"."""
    if not r.periods:
        return []
    from ..analytics.events import library

    codes = {x: e.id for e in library().events for x in (e.id, e.code)}
    found = read(repo, ROUTER, PATH, category=kind_of(r), start=r.periods[0].start, end=r.periods[-1].end, limit=500).get("events")
    return [codes[e.id] for e in found if e.kind == "market"]


def one_event(d: Draft, offer: Sequence[str] = ()) -> bool:
    """Put the event that the question names into the draft. "The SPR release" fits more than one, so then the user picks. ``offer`` is for a question that names none."""
    named = d.r.names.get("event", [])
    if len(named) == 1:
        d.put("event", named[0])
        return True
    titles = _public(d.repo)
    if not named and len(dated := in_period(d.repo, d.r)) == 1:
        d.put("event", dated[0])
        d.assume(f"The question gave a kind of event and a date, so this uses {titles[dated[0]]}.", "event")
        return True
    if not named and offer and d.r.periods:                             # "how long was Colonial down in 2021"
        from ..analytics.events import library

        inside = [e.id for e in library().events if e.id in offer and e.id in titles and e.start and d.r.periods[0].start.isoformat() <= f"{e.start}"[:10] <= d.r.periods[-1].end.isoformat()]
        if len(inside) == 1:
            d.put("event", inside[0])
            return True
    buttons = [(id, titles[id]) for id in named or offer if id in titles]
    if picked := d.chosen("event", [id for id, _ in buttons]):
        d.put("event", picked, "choice")
        return True
    if not buttons:
        raise CannotAnswer("Those events were not public yet at the date that you are viewing.", ["Show me past hurricanes."])
    d.ask("event", "Which event?", buttons[:6])
    return False


def _public(repo: Repo) -> dict[str, str]:
    """Every event that was public at this point in time: the library's own id, and the title to show. An earlier view lists events by a code."""
    from ..analytics.events import library

    shown = {e.id: e.title if e.start is None or re.search(r"\b\d{4}\b", e.title) else f"{e.title}, {e.start[:4]}" for e in read(repo, ROUTER, PATH, limit=500).get("events")}
    return {e.id: title for e in library().events if (title := shown.get(e.id) or shown.get(e.code))}


#: Titles that are whole sentences, such as "WTI futures trade below zero". They do not fit into a question.
_SENTENCE = re.compile(r"\b(?:allows|returns|close|opens|trade)\b")
_COMMON = {"Attack", "Attacks", "End", "Pandemic", "Polar", "Tariff"}


def called(id: str, title: str) -> str | None:
    """A market event inside a question: "Hurricane Harvey", "the February 2021 freeze". None for an event at one plant, which a question finds by the refinery and the date."""
    from ..analytics.events import library

    short = title.split(" (")[0]
    if _SENTENCE.search(short) or not any(e.id == id and e.kind == "market" for e in library().events):
        return None
    if short.startswith(("Hurricane", "Winter Storm", "Russia's")):
        return short
    return f"the {short[0].lower() + short[1:] if short.split()[0] in _COMMON else short}"


def events(repo: Repo, q: EventInputs) -> Findings:
    return _one(repo, q) if q.event else _several(repo, q)


# ---------------------------------------------------------------------------
# One event
# ---------------------------------------------------------------------------
def _one(repo: Repo, q: EventInputs) -> Findings:
    from ..analytics.events import library

    code = next(e.code for e in library().events if e.id == q.event)        # an earlier view knows events by a code that gives nothing away
    try:
        page = read(repo, ROUTER, "/events/{event_id}", event_id=q.event)
    except LookupError as e:
        raise CannotAnswer(str(e.args[0]) if e.args else "That event is not in the library.", ["Show me past hurricanes."]) from e
    w, e = Writer(repo), page.data
    move, later = _around(w, repo, q, e) if q.measure or q.product or q.region else (None, None)
    first = move if q.measure or q.product else None                        # a question about one line gets that line first
    if first:
        w.lead(first)
    elif e.summary:
        page.quote(w, "summary", lead=True)
    else:
        w.lead(f"{upper(e.title)} was public by this date. BARREL shows only what was known then.")
    if move:
        if not first:
            w.say(move)
        if later:
            w.say(later)
        w.say("That is what the data show. It does not say how much of the change the event caused.")
    if first and e.summary:
        page.quote(w, "summary")
    for i in range(min(2, len(e.causes))):
        page.quote(w, f"causes[{i}].text")
    if e.facts:
        w.table = AssistantTable(title=f"{e.title}: what the sources say", source=page.source(), note=None if len(e.facts) <= 30 else "The table shows the first 30 facts.",
                                 columns=[AssistantColumn(id="date", label="Date", kind="date"), AssistantColumn(id="text", label="Fact", kind="text"), AssistantColumn(id="source", label="Source", kind="text")],
                                 rows=[AssistantRow(id=str(i), cells=[AssistantCell(text=f.date), AssistantCell(text=f.text), AssistantCell(text=f.source.publisher)]) for i, f in enumerate(e.facts[:30])])
    for x in [*e.causes[:2], *e.facts[:30]]:
        w.refer(f"{x.source.publisher}, {x.source.title}", url=x.source.url)
    w.limits += [*e.caveats[:2], e.note]
    w.link("Replay", "replay", **_market_of(e, q.product, q.region), params={links.EVENT: e.id if e.id == q.event else code})
    if name := called(e.id, e.title):
        w.suggestions += [f"What was the effect of {name}?", f"How long did it take to recover from {name}?"]
    if "P3" in e.regions and e.category == "hurricane":
        w.suggestions.append("What if a hurricane hits the Gulf Coast?")
    w.suggestions += ["Show me past hurricanes." if e.category != "hurricane" else "Which refineries have closed since 2020?", "Find historical periods similar to current conditions."]
    return w.done()


def _market_of(e: Any, product: str | None, region: str | None) -> dict[str, str | None]:
    """The market for the replay screen: the one in the question, or the first one that the event touched. The screen picks the opening week."""
    return {"product": product or next((p for p in e.products if p in CORE_PRODUCTS), None), "region": region or next((r for r in e.regions if r in REGIONS), None)}


def _around(w: Writer, repo: Repo, q: EventInputs, e: Any) -> tuple[str | None, str | None]:
    """What one line did from the last report before the event to eight weeks later. A line that dropped and came back gets its turning point first, and where it ended after that. Arithmetic, not a cause."""
    if e.start is None:
        return None, None
    product = q.product or next((p for p in e.products if p in CORE_PRODUCTS), "CRUDE")
    region = q.region or next((r for r in e.regions if r in REGIONS), "US")
    try:
        t = find(repo, product, region, q.measure or "stocks")
    except CannotAnswer:
        return None, None
    start, step = pd.Timestamp(e.start), pd.DateOffset(weeks=8) if t.freq == "W" else pd.DateOffset(months=2)
    before, after = t.values.index[t.values.index < start], t.values.index[(t.values.index >= start) & (t.values.index <= start + step)]
    if not len(before) or not len(after):
        w.limits.append(f"EIA has no figures for {t.name} around that time.")
        return None, None
    first, last = t.figure(w, "value", before[-1]), t.figure(w, "value", after[-1])
    if first.value is None or last.value is None:
        return None, None
    on = lambda p: f"on {day(p)}" if t.freq == "W" and t.measure in {"stocks", "spr"} else f"in {when(p, t.freq)}"
    about = e.title if e.title.startswith(("Hurricane", "Winter Storm")) else "this event"
    notice_of(w, t)
    span = t.values[(t.values.index >= start - 2 * step) & (t.values.index <= start + 3 * step)]
    w.charts.append(t.line_chart(w, span, note=f"The event began on {day(start)}."))
    unit, moved = "points" if t.unit == "%" else t.unit, lambda p: abs(float(t.values[p] - t.values[before[-1]]))
    far = max(after, key=moved)
    if far != after[-1] and moved(far) > 1.5 * moved(after[-1]):
        turn = t.figure(w, "value", far)
        swing = w.work(f"{upper(t.name)}, change over the event", "difference", [turn, first], unit, "The figure furthest from the one before the event, minus that one", period=far, freq=t.freq)
        return (f"{upper(t.name)} {rose(swing, 'rose as much as', 'fell as much as')} around {about}, from {first} {on(before[-1])} to {turn} {on(far)}.", f"{they(t)} {t.was} at {last} {on(after[-1])}.")
    change = w.work(f"{upper(t.name)}, change over the event", "difference", [last, first], unit, "The later figure minus the figure before the event", period=after[-1], freq=t.freq)
    return f"{upper(t.name)} {rose(change)} around {about}, from {first} {on(before[-1])} to {last} {on(after[-1])}.", None


# ---------------------------------------------------------------------------
# Several events
# ---------------------------------------------------------------------------
def _several(repo: Repo, q: EventInputs) -> Findings:
    w = Writer(repo)
    page = read(repo, ROUTER, PATH, product=q.product, region=q.region, category=q.category, text=L.state_name(q.state).lower() if q.state else None, start=q.start, end=q.end, limit=500)
    found = page.get("events")
    what = SEVERAL.get(q.category or "", "events")
    where = f" linked to {L.state_name(q.state)}" if q.state else f" that touched {place_text(q.region)}" if q.region else ""
    about = f" with an effect on {product_text(q.product)}" if q.product else ""
    span = f" from {day(q.start)} to {day(q.end)}" if q.start and q.end else f" since {day(q.start)}" if q.start else ""
    if not found:
        raise CannotAnswer(f"BARREL's event library has no {what}{where}{about}{span}.", ["Show me past hurricanes.", "What happened during Hurricane Harvey?"])
    total = page.figure(w, f"{upper(what)} in the library", "total", "")
    dated = next((i for i, e in enumerate(found) if e.start and e.start <= f"{repo.latest_period('W') + pd.Timedelta(days=14):%Y-%m-%d}"), 0)
    latest = found[dated]
    name = {"events": "event", "periods of planned maintenance": "period of planned maintenance"}.get(what, what.removesuffix("s"))
    w.lead(f"BARREL's library has {total} {name if total.value == 1 else what}{where}{about}{span}. The latest is {latest.title}" + (f", from {_began(latest)}." if latest.start else "."))
    if latest.summary:
        page.quote(w, f"events[{dated}].summary")
    w.table = AssistantTable(title=upper(what), source=page.source(), note=page.get("note"), columns=[
        AssistantColumn(id="start", label="Began", kind="date"), AssistantColumn(id="title", label="Event", kind="text"), AssistantColumn(id="category", label="Kind", kind="text"), AssistantColumn(id="place", label="Where", kind="text")],
        rows=[AssistantRow(id=e.id, to=links.screen("replay", as_of=repo.as_of, **_market_of(e, q.product, q.region), params={links.EVENT: e.id}), cells=[
            AssistantCell(text=e.start), AssistantCell(text=e.title), AssistantCell(text=e.category_name), AssistantCell(text=e.place or ", ".join(REGIONS[x].short for x in e.regions[:2] if x in REGIONS) or None)])
            for e in found[:q.count or SHOWN]])
    w.refer("BARREL's event library, from public sources", url=None)
    w.limits.append("People built this library later, from public sources. Some events are missing.")
    if q.state:
        w.limits.append(f"An event counts here when its place or its summary names {L.state_name(q.state)}.")
    if q.category in {"planned_maintenance", "outage"}:
        w.limits.append("Refiners rarely announce this work, so BARREL cannot say what is planned or shut today.")
    w.link("Replay", "replay", product=q.product, region=q.region)
    w.suggestions += ["What happened during Hurricane Harvey?", "What were the largest stock moves since 2010?", "What if a hurricane hits the Gulf Coast?"]
    return w.done()


def _began(e: Any) -> str:
    """When it began, no more exactly than the source says."""
    start = pd.Timestamp(e.start)
    return {"day": day(start), "week": f"the week of {day(start)}"}.get(e.start_precision, f"{start:%Y}" if e.start_precision in {"year", "by"} else f"{start:%B %Y}")


TOOLS = (
    Tool("events", "Look up an event", "What happened in a storm, an outage or a policy change, with a source for each fact, and what the data did around it.", "history", EventInputs, fill_events, events,
         needs=("barrel.analytics.events",), ready=lambda: None if offered(ROUTER, PATH) else "The event library is not available.", examples=("What happened during Hurricane Harvey?", "Show me past hurricanes.")),
)
