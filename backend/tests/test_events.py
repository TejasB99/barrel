"""The event library: what it holds, and what an earlier view may see of it."""

from __future__ import annotations

import json
import re
from dataclasses import replace
from datetime import datetime

import pandas as pd
import pytest

from barrel.analytics import events as E
from barrel.core.calendar import EASTERN
from barrel.core.taxonomy import PRODUCTS, find_region

SOURCES = {
    "early": {"publisher": "Coast Guard", "title": "Bulletin", "url": "https://example.gov/a", "published": "2020-03-04", "quote": "Port shut"},
    "late": {"publisher": "EIA", "title": "Review", "url": "https://example.gov/b", "published": "2020-06-01", "quote": None},
    "undated": {"publisher": "Company", "title": "Page", "url": "https://example.com/c", "published": None, "quote": None},
}
EVENT = {
    "id": "refinery-explosion-and-closure", "name": "Refinery explosion and closure", "type": "refinery", "start": "2020-03-02", "end": "2020-05-20", "first_public": "2020-03-03",
    "regions": ["P3", "P1C"], "products": ["GASOLINE"], "summary": "The plant never came back.", "caveats": ["The size is an estimate."],
         "watch_series": ["W.stocks_end.GASOLINE.P3"],
    "facts": [
        {"statement": "Port closed", "value": None, "unit": None, "date": "2020-03-02", "source_id": "early"},
        {"statement": "Refining capacity lost (about)", "value": 300, "unit": "kb/d", "date": "2020-03-02", "source_id": "late"},
        {"statement": "Workers on site", "value": 40, "unit": "people", "date": "2020-03-02", "source_id": "undated"},
        {"statement": "Restart planned", "value": None, "unit": None, "date": "2020-03-20", "source_id": "early"},
    ],
    "causal_evidence": [{"statement": "EIA links the price rise to the closure.", "source_id": "late"}],
}
HIDDEN = ("explosion", "closure", "never came back", "2020-05-20", "estimate", "links the price", "P1C")


@pytest.fixture
def small(tmp_path) -> E.Library:
    secret = {**EVENT, "id": "quiet", "name": "Quiet event", "first_public": None, "start": "2020-01-10"}
    ahead = {**EVENT, "id": "rule", "name": "New rule", "type": "policy", "start": "2020-09-01", "end": None, "first_public": "2020-02-01", "facts": [], "causal_evidence": []}
    doc = {"as_of": "2026-12-01", "sources": SOURCES, "events": [EVENT, secret, ahead]}
    (tmp_path / "events.json").write_text(json.dumps(doc), encoding="utf-8")
    return E.library(tmp_path)


def test_newest_first_and_found_by_id_or_code(small):
    assert [e.id for e in small.events] == ["rule", "refinery-explosion-and-closure", "quiet"]
    e = small.find("refinery-explosion-and-closure")
    assert small.find(e.code) is e
    with pytest.raises(LookupError):
        small.find("nothing")


def test_a_missing_library_says_so(tmp_path):
    with pytest.raises(LookupError, match="not installed"):
        E.library(tmp_path)


def test_a_changed_file_is_read_again(small, tmp_path):
    doc = json.loads((tmp_path / "events.json").read_text(encoding="utf-8"))
    doc["events"] = doc["events"][:1]
    (tmp_path / "events.json").write_text(json.dumps(doc) + "\n", encoding="utf-8")
    assert len(E.library(tmp_path).events) == 1


def test_without_the_full_file_the_public_copy_is_read(small, tmp_path):
    """The repository carries a copy without market prices. The full file wins where it is installed."""
    full = json.loads((tmp_path / "events.json").read_text(encoding="utf-8"))
    (tmp_path / "events.public.json").write_text(json.dumps({**full, "events": full["events"][:1]}), encoding="utf-8")
    assert len(E.library(tmp_path).events) == 3
    (tmp_path / "events.json").unlink()
    assert len(E.library(tmp_path).events) == 1


def test_an_event_shows_from_the_day_it_became_public(small):
    e = small.find("refinery-explosion-and-closure")
    assert E.known(e, "2020-03-02") is None
    assert E.known(e, "2020-03-03").title == "Refinery event, Gulf Coast"
    assert E.known(small.find("quiet"), "2026-01-01") is None                   # nobody knows when it became public


def test_a_fact_waits_for_its_own_date_and_for_its_source(small):
    e = small.find("refinery-explosion-and-closure")
    shown = lambda day: [f.statement for f in E.known(e, day).facts]
    assert shown("2020-03-03") == []
    assert shown("2020-03-04") == ["Port closed"]
    assert shown("2020-03-19") == ["Port closed"]                               # the restart plan is in the source, but its date lies ahead
    assert shown("2020-03-20") == ["Port closed", "Restart planned"]
    assert "Refining capacity lost (about)" in shown("2020-06-01")
    assert "Workers on site" not in shown("2030-01-01")                         # a source without a date never becomes public in a blind view


def test_a_past_card_and_record_give_nothing_away(small):
    e, latest = small.find("refinery-explosion-and-closure"), pd.Timestamp("2026-12-18")
    for body in (E.card(e, latest, "2020-03-05"), E.record(small, e, latest, "2026-12-29", "2020-03-05")):
        text = json.dumps(body, default=lambda x: x.__dict__)
        for word in HIDDEN:
            assert word not in text, word
        assert body["id"] == e.code and body["end"] is None and body["summary"] is None
    record = E.record(small, e, latest, "2026-12-29", "2020-03-05")
    assert [f["text"] for f in record["facts"]] == ["Port closed."] and record["causes"] == [] and record["watch"] == []


def test_a_start_that_lies_ahead_stays_hidden(small):
    card = E.card(small.find("rule"), pd.Timestamp("2026-12-18"), "2020-03-05")
    assert card["start"] is None and card["replay_start"] is None and card["replay_end"] is None
    assert E.card(small.find("rule"), pd.Timestamp("2026-12-18"), "2020-01-31") is None


def test_the_full_card_has_everything(small):
    card = E.card(small.find("refinery-explosion-and-closure"), pd.Timestamp("2026-12-18"))
    assert (card["title"], card["end"], card["facts"], card["causes"]) == ("Refinery explosion and closure", "2020-05-20", 4, 1)
    assert (card["replay_start"], card["replay_end"]) == ("2019-12-13", "2021-03-05")


def test_words_of_a_fact(small):
    facts = {f.statement: f for f in small.find("refinery-explosion-and-closure").facts}
    assert E.say(facts["Refining capacity lost (about)"]) == "Refining capacity lost: about 300 kb/d."
    assert E.say(facts["Port closed"]) == "Port closed."
    assert E.amount(-6, "MMbbl") == "−6 MMbbl" and E.amount(2.4, "$/gal") == "$2.40/gal" and E.amount(115, "kt") == "115 knots" and E.amount(63, "%") == "63%"


@pytest.mark.parametrize("precision, first, words, inside", [
    ("day", "2026-09-30", "30 September 2026", "on 30 September 2026"), ("week", "2026-09-24", "the week to 30 September 2026", "in the week to 30 September 2026"),
    ("month", "2026-09-01", "September 2026", "in September 2026"), ("quarter", "2026-07-01", "the third quarter of 2026", "in the third quarter of 2026"),
    ("year", "2026-01-01", "2026", "in 2026"), ("by", "2026-09-30", "30 September 2026 or earlier", "by 30 September 2026")])
def test_an_inexact_date_in_days_and_in_words(precision, first, words, inside):
    assert (E.first_day("2026-09-30", precision), E.said_day("2026-09-30", precision), E.when("2026-09-30", precision)) == (first, words, inside)


def test_the_order_of_announced_events_gives_nothing_away(small):
    """In the full library the newest start comes first. In an earlier view that order would tell which of two announced events begins sooner."""
    rule = small.find("rule")
    a, b = replace(rule, id="a", first_public="2020-01-05"), replace(rule, id="b", first_public="2020-01-20")
    order = lambda x, y: [c["code"] for c in E.cards(E.Library((x, y), "2026-12-01"), pd.Timestamp("2026-12-18"), "2020-03-05")]
    assert order(a, replace(b, start="2027-01-01")) == order(replace(a, start="2027-01-01"), b) == [b.code, a.code]
    assert [c["id"] for c in E.cards(small, pd.Timestamp("2026-12-18"))] == [e.id for e in small.events]


def test_a_day_counts_as_past_only_when_it_has_ended():
    assert E.last_day(datetime(2020, 3, 4, 23, 59, tzinfo=EASTERN)) == "2020-03-04"
    assert E.last_day(datetime(2020, 3, 4, 10, 30, tzinfo=EASTERN)) == "2020-03-03"


def test_a_grade_belongs_to_events_on_its_family():
    assert E.concerned("RBOB", ["GASOLINE"]) and E.concerned("ULSD", ["DISTILLATE"]) and not E.concerned("DISTILLATE", ["ULSD"]) and not E.concerned("JET", ["GASOLINE"])
    assert E.concerned("RESID", ["TOTAL"]) and not E.concerned("TOTAL", ["RESID"])


# ---------------------------------------------------------------------------
# The real library
# ---------------------------------------------------------------------------
def test_the_real_library_is_complete():
    library = E.library()
    assert len(library.events) >= 100 and {id for id in E.CASES} <= {e.id for e in library.events}
    for e in library.events:
        assert e.category in E.CATEGORIES and all(p in PRODUCTS for p in e.products) and all(find_region(r) for r in e.regions), e.id
        assert e.end is None or e.end >= e.start, e.id
        assert all(f.source.url.startswith("http") and f.source.publisher for f in e.facts), e.id
        assert all(c.source.url.startswith("http") for c in e.causes), e.id


def test_inexact_dates_are_the_last_day_that_fits():
    """A blind replay relies on this: it never tells a start or an end too early. An autopsy starts from the first day instead."""
    span = {"month": "M", "quarter": "Q", "year": "Y"}
    inexact = [(e.id, day, p) for e in E.library().events for day, p in ((e.start, e.start_precision), (e.end, e.end_precision)) if day and p in span]
    assert len(inexact) >= 20 and all(pd.Timestamp(day) == pd.Timestamp(day).to_period(span[p]).end_time.normalize() for _, day, p in inexact)
    e = E.library().find("big-spring-turnaround-2026")
    assert (e.opens, e.start, e.period) == ("2026-01-01", "2026-03-31", "the first quarter of 2026")
    assert E.window(e, pd.Timestamp("2026-12-18"))[0] == pd.Timestamp("2025-10-10")                             # twelve weeks before it can have begun
    assert E.window(E.library().find("wynnewood-turnaround-2027"), pd.Timestamp("2026-12-18")) is None


def test_the_library_speaks_in_words():
    """The files name their own fields. A reader never sees them."""
    for e in E.library().events:
        for text in (e.summary, *e.caveats, *(f.statement for f in e.facts), *(c.statement for c in e.causes)):
            assert not re.search(r"[a-z]_[a-z]|\bis empty\b|\bnull\b", text), (e.id, text)


def test_a_plain_title_says_no_more_than_the_first_news():
    """On 3 August 2020 the owner idled Martinez with no plan to restart it. Renewable diesel came later. And no title puts a war abroad into the United States."""
    library = E.library()
    assert library.find("martinez-marathon-conversion-2020").blind_title == "Refinery closure, Martinez, CA"
    assert library.find("distillate-shortage-2022").blind_title == "Market event, East Coast"
    assert library.find("abqaiq-attack-2019").blind_title == "Geopolitical event" and not any("United States" in e.blind_title for e in library.events)


def test_a_stop_that_became_a_closure_is_only_a_stop_at_first():
    """The library files Limetree Bay under "closure". On its first public day it was a pause of 60 days."""
    library = E.library()
    e = library.find("limetree-bay-closure-2021")
    early, full = (E.record(library, e, pd.Timestamp("2021-05-14"), "2026-12-29", day) for day in ("2021-05-20", None))
    assert (early["title"], early["category"], early["category_name"]) == ("Refinery outage, Kingshill, St. Croix, VI", "outage", "Refinery outage")
    assert len(early["facts"]) == 2 and "clos" not in str(early).lower() and full["category"] == "closure"


def test_plain_titles_and_codes_of_the_real_library_give_nothing_away():
    library = E.library()
    assert len({e.code for e in library.events}) == len(library.events)
    for e in library.events:
        assert e.code != e.id and not any(word in e.blind_title.lower()
                                          for word in ("explosion", "permanent", "bankrupt", "shortage", "collapse", "ransomware", "leak")), e.blind_title
