"""Market autopsy: what happened around one event, in ten steps.

An autopsy starts from a documented event or from a large move in the data. In every step it keeps
three things apart:

* **What the data show**: published and calculated figures, and dated statements from sources.
* **What they may mean**: a reading by fixed rules, always worded as a possibility.
* **What supports a cause**: a source that names a cause, or a comparison between places. If there is
  neither, the step says so.

"More than usual" always means further from the expected path in ``autopsy_paths``, and that path uses
only data from before the event. ``autopsy_series`` reads the figures, ``autopsy_evidence`` decides what
can belong to the story, ``autopsy_supply`` and ``autopsy_market`` write the steps, and this file puts them
together with one timeline and the lines for the charts.
"""

from __future__ import annotations

import re
from dataclasses import asdict, replace

import numpy as np
import pandas as pd

from ..core.taxonomy import PRODUCTS, DataClass
from ..store.repo import Repo
from . import autopsy_market, autopsy_supply
from . import autopsy_paths as AP
from . import autopsy_words as W
from . import brief_text as X
from . import events as E
from . import replay as R
from . import signal_features as F
from .autopsy_evidence import EARLY, Evidence, subject
from .autopsy_series import BEFORE, Quote, Track

STEPS = autopsy_supply.STEPS + autopsy_market.STEPS
HINDSIGHT = ("This is hindsight. Somebody chose this event because it turned out to matter, and BARREL knew the outcome when it picked the figures to show. "
             "The expected paths use only data from before the event.")
MOVE_HINDSIGHT = ("This is hindsight. BARREL lists this move because it turned out large, and it knew the outcome when it picked the figures to show. "
                  "The expected paths use only data from before the move.")
LIMITATIONS = [
    "The expected path knows the season and nothing else. Other news in the same weeks also shows up as a gap.",
    "Weekly figures come from a sample survey, and EIA revises them. BARREL shows today's figures on their original dates.",
    "Many figures move together. Ten figures off their path are not ten separate pieces of evidence.",
    "The band for a late week rests on about five independent years, so treat it as a rough guide.",
    "The earlier stretches that a price is compared with overlap. For an event of a year, about five of them are independent. So treat their share as a rough guide.",
    "EIA publishes no weekly demand, exports or receipts by region. For a region, outflow is what production, imports and the stock change leave over.",
    "Small flows that jump about in ordinary times are shown but not judged.",
    "EIA publishes spot prices for New York Harbor, the Gulf Coast and Los Angeles only. A story elsewhere uses the closest one and says so.",
    "EIA publishes no output of single refineries. The size of a plant only gives an upper limit for what its loss can explain.",
]
#: The same line for the public edition, which has pump prices only.
NO_MARKET = "This public edition has no spot prices. Where EIA has a pump price of the product, the page uses that, and one average for the country says little about one region."
PRICE_METHOD = ("A price stands out when its largest change is at least three times the usual change over as many days in the year before, and when no more than one in ten "
                "earlier stretches of the same length, over five years, saw as large a change for their time. So by chance alone about one price in ten passes.")
#: The order of entries that share a day.
LANES = ("event", "source", "data", "price", "signal", "recovery", "other")


def report(repo: Repo, id: str, product: str | None = None, region: str | None = None, library: E.Library | None = None) -> dict:
    """The whole autopsy of one event or move."""
    R.need_history(repo, "An autopsy")
    library = library or E.library()
    ev = Evidence(repo, library, subject(repo, library, id, product, region))
    s, steps = ev.subject, [build(ev) for build in STEPS]
    if s.move:
        steps = [_as_move(x) for x in steps]
    return {
        "id": s.id, "title": s.title, "kind": s.kind, "start": f"{s.start:%Y-%m-%d}", "end": None if s.end is None else f"{s.end:%Y-%m-%d}", "when": _when(ev),
        "product": s.product, "product_name": PRODUCTS[s.product].name, "region": s.region, "region_name": X.capital(F.place(s.region)), "area": s.area,
        "products": list(s.products), "regions": list(s.regions), "headline": _headline(ev, steps), "hindsight": MOVE_HINDSIGHT if s.move else HINDSIGHT,
        "revised_note": R.REVISED,
        "base_week": f"{ev.base:%Y-%m-%d}", "base_public": ev.published(ev.base), "seen_week": f"{ev.seen:%Y-%m-%d}", "last_week": f"{ev.weeks[-1]:%Y-%m-%d}",
        "steps": [{**asdict(x), "number": i, "tables": [_table(t) for t in x.tables]} for i, x in enumerate(steps, 1)],
        "timeline": _timeline(ev), "dates": [f"{d:%Y-%m-%d}" for d in pd.date_range(ev.base - pd.Timedelta(weeks=BEFORE), ev.weeks[-1], freq="7D")], "base_index": BEFORE,
        "lines": [_line(ev, t) for t in ev.tracks.values()], "price_lines": [_price_line(q) for q in ev.quotes], "pairs": [asdict(p) for p in ev.pairs],
        "also": [{"id": e.id if ev.day is None else e.code, "title": ev.title(e), "start": e.start} for e in ev.also],
        "method": [AP.METHOD, AP.MONTHLY_METHOD, PRICE_METHOD], "caveats": ev.caveats, "limitations": [*ev.caveats, *_limitations(repo)],
    }


def _limitations(repo: Repo) -> list[str]:
    return [NO_MARKET if repo.edition == "public" and x.startswith("EIA publishes spot prices") else x for x in LIMITATIONS]


def _when(ev: Evidence) -> str:
    """The dates of the event or the move in words, no more exact than the sources."""
    s, e = ev.subject, ev.subject.event
    if e is None:
        return f"The four weeks to {X.day(s.move.week)}"
    return X.capital(e.period if ev.day is None else E.said_day(e.start, e.start_precision))


def _as_move(step: W.Step) -> W.Step:
    """The step in the words for a move in the data. BARREL's own sentences then say "the move" and not "the event". What a source says stays as it is."""
    say = lambda text: text and re.sub(r"\b([Tt]he|[Tt]his) event\b", r"\1 move", text)
    own = lambda points: [p if p.source else replace(p, text=say(p.text)) for p in points]
    tables = [replace(t, title=say(t.title), columns=[(say(label), unit) for label, unit in t.columns]) for t in step.tables]
    return replace(step, title=say(step.title), question=say(step.question), finding=say(step.finding), data=own(step.data), meaning=[say(m) for m in step.meaning],
                   cause=own(step.cause), no_cause=say(step.no_cause), tables=tables)


def _headline(ev: Evidence, steps: list[W.Step]) -> str:
    """Three findings: the first that says that something broke, then what stocks did and what prices did. A price move starts with the price."""
    by, groups = {x.id: x.finding for x in steps}, {t.group for t in ev.moved}
    by |= {"before": f"Before the start, {by['before']}", "size": autopsy_supply.too_small(ev)}
    early = any(t.path.first < EARLY for t in ev.moved)
    first = "production" if groups & {"refining", "wells"} else "size" if by["size"] else "shock" if early else "movements" if groups & {"trade", "reserve"} else "before"
    return " ".join(by[id] for id in (("prices", first, "stocks") if ev.own_price else (first, "stocks", "prices")))


def _table(t: W.Table) -> dict:
    return {"title": t.title, "columns": [{"label": label, "unit": unit} for label, unit in t.columns],
            "rows": [{"name": name, "unit": unit, "line": line, "cells": [asdict(c) for c in cells]} for name, unit, line, cells in t.rows]}


# ---------------------------------------------------------------------------
# Charts
# ---------------------------------------------------------------------------
def _line(ev: Evidence, t: Track) -> dict:
    """One weekly figure, with its expected path and band from the last week before the event on."""
    digits, path = 1 if t.unit == "%" else 2 if t.unit == "MMbbl" else 0, t.path
    lead = np.full(BEFORE, np.nan)
    full = lambda ahead, start: F.rounded(np.r_[lead, start, ahead], digits) if path else None
    date = lambda h: None if h is None else f"{ev.weeks[h]:%Y-%m-%d}"
    return {"id": t.id, "measure": t.measure, "product": t.product, "region": t.region, "label": X.capital(t.name), "unit": t.unit, "key": t.key, "data_class": t.data_class,
            "values": F.rounded(ev.shown(t), digits), "expected": full(path.expected, path.level) if path else None,
            "low": full(path.expected - path.band, path.level) if path else None, "high": full(path.expected + path.band, path.level) if path else None, "judged": t.steady,
            **({k: date(getattr(path, k)) if t.abnormal(ev.limit) else None for k in ("first", "worst", "back")} if path else {"first": None, "worst": None, "back": None})}


def _price_line(q: Quote) -> dict:
    return {"id": q.id, "name": q.name, "unit": q.unit, "kind": q.kind, "key": q.key, "data_class": q.data_class, "days": [f"{d:%Y-%m-%d}" for d in q.shown.index],
            "values": F.rounded(q.shown, 3 if q.unit == "$/gal" else 2), "base_index": int(q.shown.index.get_loc(q.after.index[0]))}


# ---------------------------------------------------------------------------
# One timeline
# ---------------------------------------------------------------------------
def _timeline(ev: Evidence) -> list[dict]:
    """Everything with a date, in order: the event, what sources reported, when figures left their paths, prices, alerts and the return."""
    s, out = ev.subject, []

    def add(date, lane: str, text: str, step: str, public: str | None = None, source: E.Source | None = None, data_class: DataClass | None = None) -> None:
        out.append({"date": date if isinstance(date, str) else f"{date:%Y-%m-%d}", "public": public, "lane": lane, "text": text, "step": step,
                    "source": source.publisher if source else None, "url": source.url if source else None, "data_class": data_class})

    e = s.event
    if e is None:
        add(s.start, "event", f"{s.title} (start of the four weeks).", "shock")
    else:
        exact = e.start_precision == "day"
        add(s.start, "event", f"{s.title} {'begins' if exact else f'had begun {E.when(e.start, e.start_precision)}' if e.start_precision == 'by' else f'began {E.when(e.start, e.start_precision)}'}.",
            "shock", e.first_public)
    if s.end is not None and s.end <= ev.weeks[-1]:
        text = "The four weeks end." if e is None else f"{s.title} ends." if e.end_precision == "day" else \
            f"{s.title} {'had ended' if e.end_precision == 'by' else 'ended'} {E.when(e.end, e.end_precision)}."
        add(s.end, "event", text, "recovery")
    for step, found in ev.facts.items():
        for e, f in found:
            add(f.date, "source", (f"{ev.title(e)}: " if s.event is None else "") + E.say(f), step, f.public, f.source, DataClass.REPORTED)
    for t in _leading(ev):
        their, week = W.their(t), lambda h: ev.weeks[h]
        add(week(t.path.first), "data", f"{X.capital(t.name)} left {their} expected path.", "order", ev.published(week(t.path.first)), None, DataClass.ESTIMATED)
        if t.path.worst != t.path.first:
            step = "stocks" if t.group == "stocks" else "production" if t.group in {"refining", "wells"} else "movements"
            add(week(t.path.worst), "data", f"Widest gap for {t.name}: {W.gap(t)} {their} path.", step, ev.published(week(t.path.worst)), None, DataClass.ESTIMATED)
        if t.path.back is not None:
            add(week(t.path.back), "recovery", f"{X.capital(t.name)} closed the gap to {their} expected path.", "recovery", ev.published(week(t.path.back)), None,
                DataClass.ESTIMATED)
    for q in ev.telling:
        text = f"Largest change: {q.name} {W.price_moved(q)} from its price before the {'event' if s.event else 'move'}."
        add(q.after.index[q.peak], "price", text, "prices", None, None, DataClass.DERIVED)
    for a in [a for a in ev.alerts.found if not a.standing][:3] if ev.alerts else []:
        week = ev.alert_weeks[a.first]
        add(week, "signal", f"New alert. {a.text}.", "signals", ev.published(week), None, DataClass.DERIVED)
    for e in ev.also:
        add(e.start, "other", f"Also{'' if e.start_precision == 'day' else f', {E.when(e.start, e.start_precision)}'}: {ev.title(e)}.", "shock", e.first_public)
    first, last = (f"{d:%Y-%m-%d}" for d in (ev.base - pd.Timedelta(weeks=BEFORE), ev.weeks[-1]))
    return sorted((x for x in out if first <= x["date"] <= last), key=lambda x: (x["date"], LANES.index(x["lane"]), x["text"]))        # what the charts cover


def _leading(ev: Evidence) -> list[Track]:
    """The two widest gaps of each kind of activity: enough for a timeline that people can read."""
    out, count = [], {}
    for t in sorted(ev.moved, key=lambda t: -W.strength(t)):
        if count.get(t.group, 0) < 2:
            count[t.group] = count.get(t.group, 0) + 1
            out.append(t)
    return out
