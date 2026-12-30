"""Names that come from the dataset: countries, trade regions, refineries, the companies that own them, events and places to deliver to.

They join the fixed vocabulary when a question is read. What comes out is the identifier in
BARREL's own tables, never the text of the question.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass

from ..api.deps import memo
from ..config import get_settings
from ..core.taxonomy import STATE_TO_PADD
from ..store.repo import Repo
from . import lexicon as L


def _phrase(name: str) -> L.Phrase:
    """"Congo (Brazzaville)" as the words a person types: ("congo",)."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return tuple(L.singular(w) for w in re.findall(r"[a-z]+", re.sub(r"\(.*?\)", " ", plain)))


def _title(name: str) -> L.Phrase:
    """The title of an event as a phrase. Its numbers count, because two releases of the reserve differ only in their size."""
    words = re.findall(r"[a-z]+|\d+", re.sub(r"\(.*?\)", " ", name.lower().replace("'s ", " ")))
    return tuple(f"{L.NUMBER_WORDS[w]:g}" if w in L.NUMBER_WORDS else L.singular(w) for w in words)


@memo(4)
def vocabulary(repo: Repo) -> dict[L.Phrase, list[L.Meaning]]:
    """Phrases from the dataset. A phrase that already has a meaning, such as Georgia the state, keeps it."""
    out: dict[L.Phrase, list[L.Meaning]] = {}
    for name in _countries():
        phrase = _phrase(name)
        if phrase and phrase not in L.VOCABULARY:
            out.setdefault(phrase, []).append(("country", name)) if ("country", name) not in out.get(phrase, []) else None
    for id, words in _refineries(repo):
        for phrase in words:
            out.setdefault(phrase, []).append(("refinery", id))
    for name in _companies(repo):
        for phrase in dict.fromkeys([*L.phrases(L.COMPANY_WORDS.get(name, "")), _title(name)]):
            if phrase and phrase not in L.VOCABULARY and not any(slot == "refinery" for slot, _ in out.get(phrase, [])):
                out.setdefault(phrase, []).extend([("company", name), *([("cue", "refinery")] if {"refinery", "plant"} & set(phrase) else [])])
    for id, storm, words in _events():
        for phrase in words:
            if ("event", id) not in out.setdefault(phrase, []):
                out[phrase] += [("event", id), *([("shock", "hurricane")] if storm and ("shock", "hurricane") not in out[phrase] else [])]
    for id, region, phrase in _places():
        new = phrase not in L.VOCABULARY and all(slot == "refinery" for slot, _ in out.get(phrase, []))          # Houston already means the Gulf Coast
        out.setdefault(phrase, []).extend([("port", id), *([("region", region), ("town", id)] if new else [])])
    for name, region, phrase in _cities():
        if phrase not in L.VOCABULARY and phrase not in out:
            out[phrase] = [("region", region), ("town", name)]
    return out


#: A city of this size stands for its region. Smaller towns share too many names with other words.
LARGE = 270_000


def _cities() -> list[tuple[str, str, L.Phrase]]:
    """The large cities of the United States, with the region each is in."""
    file = get_settings().geo_dir / "base" / "cities.geojson"
    found = [f["properties"] for f in json.loads(file.read_text(encoding="utf-8"))["features"]] if file.exists() else []
    return [(p["name"], L.region_of_state(p["state"]), _phrase(p["name"])) for p in found if p["country"] == "USA" and p["state"] in STATE_TO_PADD and (p["population"] or 0) >= LARGE]


# ---------------------------------------------------------------------------
# Towns, for the gasoline rules
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Town:
    """A place in the United States. The gasoline rules go by county, so a town stands for its county."""

    name: str
    state: str
    lat: float
    lon: float


@memo(2)
def towns(repo: Repo) -> dict[str, Town]:
    """Every town that BARREL can place, by a name such as "Houston, TX", the largest first: the cities on the map, the places with a trip cost, and the refineries."""
    out: dict[str, Town] = {}

    def add(name: str, state: str, lat: float, lon: float) -> None:
        if state in STATE_TO_PADD:
            out.setdefault(f"{name}, {state}", Town(name, state, lat, lon))

    file = get_settings().geo_dir / "base" / "cities.geojson"
    cities = [f for f in json.loads(file.read_text(encoding="utf-8"))["features"] if f["properties"]["country"] == "USA"] if file.exists() else []
    for f in sorted(cities, key=lambda f: -(f["properties"]["population"] or 0)):
        add(f["properties"]["name"], f["properties"]["state"], *reversed(f["geometry"]["coordinates"]))
    try:
        from ..scenario import logistics

        for p in logistics.book().places.values():
            name, _, state = p["name"].rpartition(", ")
            add(re.sub(r"\s*\(.*?\)", "", name), state, p["lat"], p["lon"])
        for r in repo.table("refineries").itertuples():
            add(r.site, r.state, r.lat, r.lon)
    except Exception:  # the cities are enough without the other two
        pass
    return out


@memo(256)
def county_of(repo: Repo, town: str) -> str:
    """The county a town is in, by its five digits. Raises ``LookupError`` for a place outside the United States."""
    from ..analytics.specs_areas import county_at

    t = towns(repo)[town]
    return county_at(t.lat, t.lon)


@memo(2)
def gasoline_vocabulary(repo: Repo) -> dict[L.Phrase, list[L.Meaning]]:
    """The vocabulary for a question about gasoline rules: every name above, and the towns, types, seasons and dates that only these rules use."""
    out = {phrase: list(meanings) for phrase, meanings in vocabulary(repo).items()}

    def add(text: str, *meanings: L.Meaning) -> None:
        for phrase in L.phrases(text):
            _join(out, phrase, *meanings)

    gasolines = {phrase: value for value in ("GASOLINE", "GASOLINE_RFG", "GASOLINE_CONV", "RBOB", "CBOB") for phrase in L.phrases(L.PRODUCT_WORDS[value])}
    add("unleaded, unleaded gasoline", ("product", "GASOLINE"))
    for value, words in L.BLEND_WORDS.items():
        add(words, ("blend", value), ("product", "GASOLINE"), *((("state", "CA"),) if value == "CALIFORNIA" else (("state", "AZ"),) if value == "ARIZONA" else ()))
    for value, words in L.LEVEL_WORDS.items():
        add(words, ("level", value))
    for value, words in L.OCTANE_WORDS.items():
        for word in L.phrases(words):
            _join(out, word, ("octane", value))
            for phrase, product in ((("unleaded",), "GASOLINE"), *gasolines.items()):
                _join(out, (*word, *phrase), ("octane", value), ("product", product))
    for value, words in L.TURN_WORDS.items():
        for phrase in L.phrases(words):
            _join(out, phrase, ("turn", value), *((("cue", "spec"),) if len(phrase) > 2 or "transition" in phrase else ()))
    add(L.GRADE_COUNT_WORDS, ("ask", "grades"))
    add(L.MAY_WORDS, ("cue", "may"))
    add(L.RULE_WORDS, ("cue", "spec"))
    add(L.WAIVER_WORDS, ("cue", "spec"), ("ask", "waivers"))
    for season in ("summer", "winter"):
        for tail in L.SEASON_TAILS:
            rest = L.phrases(tail)[0] if tail else ()
            _join(out, (season, *rest), ("season", season), ("cue", "spec"), *([("product", gasolines[rest])] if rest in gasolines else []), *([("ask", "grades")] if "grade" in rest else []))
    names = {phrase: code for code, words in L.STATE_WORDS.items() for phrase in L.phrases(words)}
    for id, town in towns(repo).items():
        phrase = _phrase(town.name)
        if not phrase or len(phrase) == 1 and (phrase[0] in L.ORDINARY or phrase[0] in L.MONTHS):
            continue                                                          # "Reading" and "Orange" are towns too
        if names.get(phrase, town.state) != town.state or any(slot not in {"region", "place", "state", "refinery", "port", "town", "hub"} for slot, _ in L.VOCABULARY.get(phrase, ())):
            continue                                                          # "Washington" is the state here, and "Normal" is not a town in Illinois
        for spelled in {phrase, *([("saint", *phrase[1:])] if phrase[0] == "st" else [("ft", *phrase[1:])] if phrase[0] == "fort" else [])}:
            _join(out, spelled, ("city", id))
    for id, words in L.TOWN_WORDS.items():
        if id in towns(repo):
            add(words, ("city", id))
    add("new york state, state of new york", ("state", "NY"))
    return out


def _join(out: dict[L.Phrase, list[L.Meaning]], phrase: L.Phrase, *meanings: L.Meaning) -> None:
    known = out.setdefault(phrase, [])
    known += [m for m in meanings if m not in known]


def _places() -> list[tuple[str, str, L.Phrase]]:
    """Places that BARREL has a trip cost to, with the region each is in."""
    try:
        from .tools_supply import places
        found = places()
    except Exception:  # without the logistics part there are no places to name
        return []
    return [(id, region, phrase) for id, (name, region) in found.items() if (phrase := _phrase(name.split(",")[0]))]


def _countries() -> list[str]:
    """Names that the flows screen accepts: countries as BARREL shows them, and its trade regions."""
    try:
        from ..analytics.flow_data import TRADE_REGIONS, partner_table
    except Exception:  # without the flows part there are no countries to name
        return []
    return list(dict.fromkeys([*(p.name for p in partner_table().values()), *(t for t in TRADE_REGIONS if t != "Other")]))


#: Storm names that are also other things in this market.
_NOT_ALONE = {"delta", "fern"}


def _events() -> list[tuple[str, bool, list[L.Phrase]]]:
    """Each market event by its title and by its other names: "Hurricane Harvey", "Harvey". The flag marks a hurricane."""
    try:
        from ..analytics import events
        found = events.library().events
    except Exception:  # without the event library there are no events to name
        return []
    out = []
    for e in found:
        if e.kind != "market":                                      # events at one plant are found by the refinery, the kind and the dates
            continue
        names = [_title(e.name), *L.phrases(L.EVENT_WORDS.get(e.id, ""))]
        if e.storm and (alone := _phrase(e.storm)) and alone[0] not in _NOT_ALONE and alone not in L.VOCABULARY:
            names.append(alone)
        out.append((e.id, e.category == "hurricane", list(dict.fromkeys(n for n in names if n))))
    return out


def _town(site: L.Phrase) -> L.Phrase:
    """"Tulsa East" as "Tulsa", which is what people type."""
    return site[:-1] if len(site) > 1 and site[-1] in {"east", "west", "north", "south"} else site


def _companies(repo: Repo) -> list[str]:
    """The parent companies in the refinery directory, by the names that its endpoint filters on."""
    try:
        from ..refining import directory
        return sorted({s.parent for s in directory.sites(repo).values() if s.parent})
    except Exception:  # without the refining part there are no companies to name
        return []


def _refineries(repo: Repo) -> list[tuple[str, list[L.Phrase]]]:
    """Each refinery by its full name, by its town, and by the name that the trade uses, such as Bayway for the one in Linden."""
    try:
        table = repo.table("refineries")
    except Exception:  # a dataset without the capacity report
        return []
    names = {r.refinery_id: _phrase(r.name) for r in table.itertuples()}

    def own(id: str) -> L.Phrase:
        """What is left of the name without the owner: the words that no other refinery of that owner starts with."""
        shared = max((next((i for i, (a, b) in enumerate(zip(names[id], other)) if a != b), 0) for x, other in names.items() if x != id), default=0)
        rest = names[id][shared:] if shared else ()
        return rest if rest not in L.VOCABULARY and not (len(rest) == 1 and rest[0] in L.ORDINARY) else ()

    return [(r.refinery_id, list(dict.fromkeys(p for p in (names[r.refinery_id], _phrase(r.site), _town(_phrase(r.site)), own(r.refinery_id)) if p))) for r in table.itertuples()]
