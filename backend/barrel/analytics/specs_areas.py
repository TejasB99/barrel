"""The areas that gasoline rules make, the grade each one needs, and how much demand sits behind it.

An area is a group of counties in one state with the same limits on every day of a year. Its name comes from the rule
that governs it, such as "Chicago" or "East and central Texas". What is left over is "Rest of Illinois".

A grade is what a supplier has to make: ordinary summer CBOB, summer RBOB, East Texas CBOB and so on. The reference
file calls them pools. Outside summer the pools merge into ordinary winter gasoline, except in California and Phoenix.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

from ..config import get_settings
from ..core.taxonomy import STATE_TO_PADD
from ..store.repo import Repo
from .specs_book import LEVELS, WAIVER_LEVELS, Book, Cover
from .specs_engine import BASE, E10, Day, Limits, Place, Ruling, Stretch, make_place, place_of, stretches, written
from .specs_text import listed, number

#: Grades outside the summer pools of the reference file. The file gives no single pressure for them.
WINTER, CARBOB_WINTER, AZRBOB_OTHER = "WINTER", "CARBOB_WINTER", "AZRBOB_OTHER"
#: A place this close to a county counts as in it, in degrees. Harbors lie in the water, and the map's coast is simplified.
SHORE = 0.15
#: The file marks a rule that reaches no filling station with these words: it covers a mountain top in Essex County, New York.
NOBODY = "No market effect"
#: The parts of a city's area across a state line. "Washington, MD" would read as Washington County in Maryland, which has other rules.
SUBURBS = {("Washington", "MD"), ("Washington", "VA"), ("Chicago", "IN"), ("Philadelphia", "MD"), ("St. Louis", "IL")}


@dataclass(frozen=True)
class Area:
    id: str
    name: str                           # Chicago
    label: str                          # Chicago, IL
    state: str
    padd: str
    counties: tuple[str, ...]
    lead: str                           # a county that shows the rules of the whole area
    place: Place                        # the rules where the strictest one reaches
    split: tuple[str, ...]              # counties where that rule covers only a part


@dataclass(frozen=True)
class Grade:
    id: str
    name: str
    blendstock: str
    neat: float | None                  # psi before ethanol
    finished: float | None              # psi with 10% ethanol
    serves: str
    basis: str
    source_ids: tuple[str, ...]


# ---------------------------------------------------------------------------
# Areas
# ---------------------------------------------------------------------------
def year_at(book: Book, place: Place, year: int, level: str) -> tuple[Stretch, ...]:
    """A year at one level. Refiners have the terminal's dates, except in California and under two waivers that left them out."""
    if level == "refinery" and not any(book.programs[c.program_id].maker for c in place.covers) and all("refinery" in WAIVER_LEVELS.get(w.id, LEVELS) for w in place.waivers):
        level = "terminal"
    return stretches(book, place, year, level)


def _look(day: Day) -> tuple:
    """What a trader sees of a day. The three kinds of reformulated area differ only in how they joined."""
    limits, rule, *rest = day.signature
    return limits, rule and ("RFG" if day.governing.program.kind == "RFG" else rule[0], *rule[1:]), *rest


def _signature(book: Book, place: Place, year: int) -> tuple:
    found = []
    for level in LEVELS:
        looks = []
        for s in year_at(book, place, year, level):
            if not looks or looks[-1][1] != _look(s.day):
                looks.append((s.start, _look(s.day)))
        found.append(tuple(looks))
    return tuple(found)


def _names(book: Book, place: Place, year: int, statewide: set[str]) -> tuple[str | None, str | None]:
    """What the governing summer rule calls this place, and what a rule about winter oxygen calls it."""
    july, local = date(year, 7, 15), [c for c in place.covers if c.program_id not in statewide and c.area]

    def tightness(c: Cover) -> tuple:
        p = book.programs[c.program_id]
        found = written(book, p, july, "retail")
        return (found[0][E10].safe, found[0][BASE].safe, p.layer != "federal") if found else (99.0,)

    limits = [c for c in local if book.programs[c.program_id].sets_limit and c.on(july)]
    tightest = min(limits, key=tightness, default=None)
    needs = next((c.area for c in local if book.programs[c.program_id].needs and not book.programs[c.program_id].sets_limit), None)
    return tightest.area if tightest and tightness(tightest)[0] < 10.0 else None, needs


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", re.sub(r"\(.*?\)", "", text).lower()).strip("-")


def _name_groups(book: Book, state: str, groups: dict[tuple, list[Place]], counties: dict[Place, list[str]]) -> dict[str, list[Place]]:
    """Give each group of counties in a state its own name."""
    whole = book.state_name(state)
    if len({signature for _, _, signature in groups}) == 1:                     # one set of limits for the whole state, whatever the rules call the areas
        return {whole: [p for places in groups.values() for p in places]}
    named: dict[str, list[Place]] = {}
    shared = defaultdict(int)
    for limit, _, _ in groups:
        shared[limit] += 1
    size = lambda places: sum(len(counties[p]) for p in places)                 # noqa: E731
    for (limit, need, _), places in sorted(groups.items(), key=lambda g: -size(g[1])):
        if need:
            name = need
        elif limit:
            name = f"Rest of {limit}" if any(a == limit and b for a, b, _ in groups) else f"{limit} " if limit == whole else limit
        else:
            name = f"Rest of {whole}"
        if name in named:                                                       # a waiver for single counties, or a rule that ends early, sets them apart
            members = [book.counties[f].name for p in places for f in sorted(counties[p])]
            name = listed(members) if len(members) <= 3 else f"{limit or whole}: {len(members)} counties with other dates"
        named[name] = places
    return named


def _shown(book: Book, state: str, name: str, inside: tuple[str, ...]) -> str:
    """The name for the screen. The id keeps the words of the file, so that it is the same in every year."""
    if (name, state) in SUBURBS:
        return f"{name} suburbs"
    outside = {book.counties[f].name for f in book.states[state]} - {book.counties[f].name for f in inside}
    return " and ".join(x for x in name.split(" and ") if x not in outside) or name                     # in 2026 Los Angeles and Imperial had different dates


def _label(book: Book, state: str, name: str) -> str:
    whole = book.state_name(state)
    return name if name.endswith(whole) and name.strip() != whole else f"{name.strip()}, {state}"


def areas(book: Book, year: int) -> dict[str, Area]:
    """Every area of a year, by id. The id of a whole state is its code."""
    key = ("areas", year)
    if key in book.cache:
        return book.cache[key]
    signatures: dict[Place, tuple] = {}
    out: list[Area] = []
    for state, fips_codes in book.states.items():
        counties: dict[Place, list[str]] = defaultdict(list)                    # most counties of a state share one set of rules
        for fips in fips_codes:
            counties[_market(book, place_of(book, fips, year))].append(fips)
        covered = defaultdict(int)
        for place, members in counties.items():
            for p in {c.program_id for c in place.covers if not c.partial}:
                covered[p] += len(members)
        statewide = {p for p, n in covered.items() if n == len(fips_codes)}
        groups: dict[tuple, list[Place]] = defaultdict(list)
        for place in counties:
            if place not in signatures:
                signatures[place] = _signature(book, place, year)
            groups[(*_names(book, place, year, statewide), signatures[place])].append(place)
        whole = book.state_name(state)
        for name, places in _name_groups(book, state, groups, counties).items():
            split = tuple(sorted(f for p in places if any(c.partial for c in p.covers) and len({_signature(book, x, year) for x in _parts(book, p)}) > 1 for f in counties[p]))
            lead = next((p for p in places if counties[p][0] not in split), places[0])
            id_ = state if name == whole else f"{state}-rest" if name == f"Rest of {whole}" else f"{state}-{_slug(name)}"
            inside = tuple(sorted(f for p in places for f in counties[p]))
            shown = _shown(book, state, name, inside)
            label = whole if name == whole else _label(book, state, shown)
            out.append(Area(id_, shown.strip(), label, state, STATE_TO_PADD[state], inside, counties[lead][0], lead, split))
    out.sort(key=lambda a: (a.padd, book.state_name(a.state), a.name.startswith("Rest of"), a.name))
    book.cache[key] = {a.id: a for a in out}
    if len(book.cache[key]) != len(out):
        raise ValueError("Two gasoline areas have the same id.")
    return book.cache[key]


def by_county(book: Book, year: int) -> dict[str, Area]:
    key = ("by county", year)
    if key not in book.cache:
        book.cache[key] = {f: a for a in areas(book, year).values() for f in a.counties}
    return book.cache[key]


def _market(book: Book, place: Place) -> Place:
    """Leave out rules that reach nobody who sells gasoline."""
    return make_place(book, place.exempt, tuple(c for c in place.covers if NOBODY not in c.note), place.waivers)


def _parts(book: Book, place: Place) -> tuple[Place, ...]:
    split = [c for c in place.covers if c.partial]
    if not split:
        return (place,)
    periods = [c for c in split if book.programs[c.program_id].kind == "CARB"]
    without = lambda out: make_place(book, place.exempt, tuple(c for c in place.covers if c not in out), place.waivers)            # noqa: E731
    if len(periods) > 1:                                                        # two of California's periods share the county between them
        return tuple(without([c for c in periods if c is not one]) for one in periods)
    return place, without(split)


def parts(book: Book, fips: str, year: int) -> tuple[Place, ...]:
    """The sets of rules inside one county. A county that a rule covers only in part has two."""
    return _parts(book, _market(book, place_of(book, fips, year)))


def find(book: Book, id_: str, year: int) -> Area:
    """An area by its id, or the area of a county by its five-digit code."""
    found = areas(book, year)
    if id_ in found:
        return found[id_]
    if id_ in book.counties:
        return by_county(book, year)[id_]
    if id_ in book.states:
        raise ValueError(f"{book.state_name(id_)} has more than one gasoline area. Choose one of these: {', '.join(a.id for a in found.values() if a.state == id_)}.")
    raise LookupError(f"There is no gasoline area {id_} in {year}. The list of areas is in /api/specs/options.")


# ---------------------------------------------------------------------------
# Places on the map
# ---------------------------------------------------------------------------
@lru_cache(maxsize=2)
def _shapes(path: Path, field: str):
    """The shapes of a map file, and one field of each."""
    from shapely import STRtree, from_geojson

    features = json.loads(path.read_text(encoding="utf-8"))["features"]
    return STRtree(from_geojson([json.dumps(f["geometry"]) for f in features])), [f["properties"][field] for f in features]


def county_at(lat: float, lon: float) -> str:
    """The county at a position. Raises ``LookupError`` outside the 50 states and Washington, D.C."""
    from shapely import Point

    folder, spot = get_settings().geo_dir / "base", Point(lon, lat)
    tree, codes = _shapes(folder / "us_counties.geojson", "fips")
    near = tree.query_nearest(spot, max_distance=SHORE, all_matches=False)
    if len(near) and (tree.geometries[near[0]].intersects(spot) or not _abroad(folder, spot)):
        return codes[int(near[0])]
    raise LookupError("This place is outside the 50 states, so none of the gasoline rules here covers it.")


def _abroad(folder: Path, spot) -> bool:
    """On land in Canada or Mexico? Sarnia lies closer to Michigan than some US harbors lie to their own county."""
    return len(_shapes(folder / "neighbors.geojson", "code")[0].query(spot, predicate="intersects")) > 0


# ---------------------------------------------------------------------------
# Grades
# ---------------------------------------------------------------------------
def grades(book: Book) -> dict[str, Grade]:
    """Every grade a region can need: the summer pools of the reference file, and three for the rest of the year."""
    if "grades" not in book.cache:
        blendstock = {p: b["id"] for b in book.raw["blendstocks"] for p in b["pool_ids"]}
        found = [Grade(p["id"], p["name"], blendstock[p["id"]], p["neat_rvp_max_psi"], p["finished_rvp_max_psi_e10"], p["serves"], p["neat_basis"], tuple(p["source_ids"]))
                 for p in book.raw["pools"]]
        merge = tuple(book.raw["winter"]["pools_merge"]["source_ids"])
        found += [
            Grade(WINTER, "Ordinary winter gasoline", "CBOB", None, None,
                  "Everywhere outside California and Phoenix, once the summer season is over. ASTM sets several classes by state and month. Its table is not public, so they count as one.",
                  "state rules and pipeline documents", merge),
            Grade(CARBOB_WINTER, "CARBOB outside the low-pressure season", "CARBOB", None, None,
                  "California. The state's recipe applies all year, its pressure cap only in the season.", "state rule", ("CA_2262",)),
            Grade(AZRBOB_OTHER, "AZRBOB outside June to September", "AZRBOB", None, None,
                  "Phoenix. The state's recipe applies all year, with a looser pressure limit outside summer.", "state rule", ("AZ_R3_7_751", "KM_3_7")),
        ]
        book.cache["grades"] = {g.id: g for g in found}
    return book.cache["grades"]


def _went_to_winter(r: Ruling) -> bool:
    """A letter let winter gasoline in. It may give no number, or only one before ethanol, but the grade is clear."""
    winter = any(w.winter for w in r.waivers) or (r.limits[BASE].psi or 0.0) > 10.0
    return r.open_point in ("no_number", "base_only") and r.limits[E10].barred > 11.0 and winter


def grade_name(book: Book, day: Day, id_: str) -> str:
    """The name of the grade that an area needs. An earlier local rule, as in Pittsburgh, has no grade of its own in the file. It must not read as "East Texas CBOB"."""
    g, r = grades(book)[id_], day.governing
    borrowed = r is not None and r.action != "lifted" and r.program.pool is None and g.neat is not None
    return f"CBOB with {number(g.neat)} psi before ethanol" if borrowed else g.name


def _like(book: Book, limits: Limits) -> str | None:
    """The CBOB that fits these limits, once a waiver has set a rule's own grade aside."""
    return WINTER if limits[E10].safe > 10.0 else next((g.id for g in grades(book).values() if g.blendstock == "CBOB" and g.finished == limits[E10].psi), None)


def grade_of(book: Book, area: Area, day: Day) -> str | None:
    """The grade that an area needs on a day. ``None`` if the limit is not known, or if the area is outside the federal rule."""
    if day.exempt:
        return None
    recipe = next((r for r in day.rulings if r.program.kind in ("CARB", "AZ_CBG")), None)
    if area.state == "CA":
        return CARBOB_WINTER if recipe is None or recipe.open_point == "no_number" else "CARBOB_599" if recipe.action in ("applies", "kept") else None
    if recipe and recipe.action != "lifted":
        return "AZRBOB_57" if recipe.limits[E10].psi == 7.0 else AZRBOB_OTHER if recipe.open_point in (None, "lead") else None
    if recipe and any(w.effect == "REGIONAL_RVP_RELIEF" for w in recipe.waivers):
        return None                                                             # EPA raised the pressure. The file does not say if ordinary gasoline could enter
    binding = [r for r in day.rulings if not _went_to_winter(r)]
    if not binding:
        return WINTER
    if day.limits[E10].psi is not None:
        g = day.governing
    elif any(r.open_point for r in binding):
        return None
    else:                                                                       # the only doubt is the class of the early winter gasoline
        g = min(binding, key=lambda r: (r.limits[E10].safe, r.limits[BASE].safe))
    return g.program.pool if g.action != "lifted" and g.program.pool else _like(book, g.limits)


# ---------------------------------------------------------------------------
# Demand
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Demand:
    """Gasoline demand of each county in kb/d: the state's figure from EIA, split by population."""

    year: int
    counties: dict[str, float]

    @property
    def total(self) -> float:
        return sum(self.counties.values())

    def of(self, area: Area) -> float:
        return sum(self.counties[f] for f in area.counties)


def demand(repo: Repo, book: Book) -> Demand | None:
    """The latest year that was public. ``None`` if no state figure was out yet."""
    table = repo.table("state_demand", product=["GASOLINE"], sector=["TOTAL"])
    if table.empty:
        return None
    year = int(table["year"].max())
    states = table[table["year"] == year].set_index("state")["kbd"]
    out = {}
    for state, counties in book.states.items():
        people = [book.counties[f].people for f in counties]
        weights = people if all(people) else [1] * len(people)                  # Connecticut: one rule for the whole state, so any split will do
        for fips, w in zip(counties, weights):
            out[fips] = float(states[state]) * w / sum(weights)
    return Demand(year, out)
