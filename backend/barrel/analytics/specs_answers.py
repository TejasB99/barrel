"""One gasoline area in detail, and the answer to "can this blend be delivered there on that day?".

Four layers stay apart in both. Federal rules and state rules are law. The dates of refineries, terminals and stations
say whom the law binds and when. Pipeline grades are commercial practice, and they never change the legal answer.
"""

from __future__ import annotations

from datetime import date, timedelta

from ..core.taxonomy import PADDS, REGIONS, DataClass
from ..store.repo import Repo
from .specs_areas import Area, Demand, areas, demand, find, grade_name, grade_of, grades, parts
from .specs_book import LEVELS, ONE_DAY, Book, Program, Window, book, day_text
from .specs_check import (KINDS, NO, OCTANES, TABLE_SINCE, UNKNOWN, YES, Blend, Check, Pressure, Spell, fixes, joint, legal_checks, pressure, spells, validate, verdict,
                          winter_table, worst)
from .specs_engine import E15, Day, Place, Ruling, on_day, period, programs_on, stretches
from .specs_lanes import LANES, OPERATORS, WHERE, about, crossing, in_file, legs, no_dates, no_place, offers, overall, published, where
from .specs_text import (LEVEL_NAMES, capital, class_of, e15, e15_cautions, explain, limits_dict, limits_text, listed, notices, number, older_areas, percent, short,
                         sold_later, source_dicts, waiver_dict, warnings, window_text)
from .specs_views import check_level, chosen, demand_dicts, grade_dict, last_day, limitations, of_area, rule_dict, ruling_sources, summer, why

YEAR = timedelta(days=364)


# ---------------------------------------------------------------------------
# One area
# ---------------------------------------------------------------------------
def area_on(repo: Repo, id_: str, d: date | None = None, level: str = "terminal") -> dict:
    """Everything the rules say about one area on a day, layer by layer, with the sources."""
    b = book(repo)
    d = chosen(repo, b, d)
    check_level(level)
    a, use = find(b, id_, d.year), demand(repo, b)
    days = {x: on_day(b, a.place, d, x) for x in LEVELS}
    day, grade = days[level], grade_of(b, a, days[level])
    lines, pipes = _rule_lines(b, a, day, d, level), [_pipeline(b, a, p, d.year) for p in crossing(b, a.state)]
    waivers = [waiver_dict(b, w) for w in a.place.waivers if w.end >= d - YEAR and w.start <= d + YEAR and any(p.id in w.lifts for p in programs_on(b, a.place, w.start))]
    ids = [s for x in (*lines, *waivers, *pipes) for s in x["source_ids"]] + [s for r in day.rulings for s in ruling_sources(r)] + (list(grades(b)[grade].source_ids) if grade else [])
    today = [_today(b, a, days[x], d, x) for x in LEVELS]
    return {
        "date": d, "level": level, "id": a.id, "name": a.name, "label": a.label, "state": a.state, "state_name": b.state_name(a.state), "padd": a.padd, **of_area(use, a),
        "counties": [{"fips": f, "name": b.counties[f].long_name, "split": f in a.split} for f in a.counties], "split_note": _split_note(b, a),
        "headline": f"{a.label} on {day_text(d)}: {'outside the federal rule' if day.exempt else limits_text(day.limits)}. "
                    f"{why(b, a.state, day, d, period(b, a.lead, d, level).end, level)}",
        "today": today, "rules": lines, "summer": summer(b, a, d.year), "periods": _periods(b, a, d.year), "grade": _grade(b, grade, day, a.state), "pipelines": pipes,
        "e15": e15(b, a.state, day, d), "cautions": _cautions(b, a, a.place, day, d, level), "waivers": waivers,
        "notices": [n for n in notices(b, d) if not n["states"] or a.state in n["states"]], "sources": source_dicts(b, ids),
        "method": AREA_METHOD, "limitations": limitations(b, d), "checked_on": b.checked_on}


AREA_METHOD = ("Federal rules, state rules, dates along the chain and pipeline grades are shown apart. The strictest federal or state rule in season sets the legal limit. "
               "A pipeline grade shows what an operator takes. It is not a legal limit, and where no public document exists the answer is \"unknown\".")


def _today(b: Book, a: Area, day: Day, d: date, level: str) -> dict:
    around = period(b, a.lead, d, level)
    return {"level": level, "name": capital(LEVEL_NAMES[level]), "class_id": class_of(day)[0], "limits": limits_dict(day.limits), "rule": rule_dict(b, day.governing),
            "reason": why(b, a.state, day, d, around.end, level), "since": around.start, "until": around.end}


def _split_note(b: Book, a: Area) -> str | None:
    if not a.split:
        return None
    return f"The rule covers only a part of {listed([b.counties[f].long_name for f in a.split])}. BARREL does not have the exact line, so check the address."


def _cautions(b: Book, a: Area, place: Place, day: Day, d: date, level: str) -> list[str]:
    found = warnings(b, day, programs_on(b, place, d), d, level)
    return [*sold_later(b, a.lead, d), *found, *older_areas(b, a.state, day, d), *([_split_note(b, a)] if a.split else [])]


def _codes(b: Book, id_: str, state: str) -> str | None:
    """How the pipelines that cross a state call a grade. The file names every operator, and those that never come near would only mislead."""
    near = [OPERATORS[p["id"]].split(" (")[0] for p in crossing(b, state)]
    listed_ = next((p["operator_grades"] for p in b.raw["pools"] if p["id"] == id_), None) or ""
    return "; ".join(x for x in listed_.split("; ") if any(x.startswith(name) for name in near)) or None


def _grade(b: Book, id_: str | None, day: Day, state: str) -> dict:
    """The grade that a supplier has to make for an area, or why it is not clear."""
    if id_ is None:
        text = "The federal rule does not reach this state." if day.exempt else "The limit is not known on this date, so the grade is not clear."
        return {"id": None, "name": None, "blendstock": None, "neat": None, "neat_class": DataClass.UNAVAILABLE, "finished": None, "finished_class": DataClass.UNAVAILABLE, "unit": "psi",
                "text": text, "operator_grades": None}
    g, name = grades(b)[id_], grade_name(b, day, id_)
    if name != g.name:
        return {**grade_dict(g), "name": name, "text": f"This area had a rule of its own then. The grade has the pressure of {g.name}.", "operator_grades": None}
    return {**grade_dict(g), "text": b.told(g.serves) or "", "operator_grades": _codes(b, id_, state)}


def _periods(b: Book, a: Area, year: int) -> list[dict]:
    """The year as a table, for each level. Here a change for 10 to 15% ethanol starts a new row too."""
    out = []
    for level in LEVELS:
        rows = []
        for s in stretches(b, a.place, year, level):
            key = s.day.limits, s.day.governing and (s.day.governing.program.id, s.day.governing.action)
            if rows and rows[-1][0] == key:
                rows[-1][1]["end"] = s.end
            else:
                g = s.day.governing
                rows.append((key, {"level": level, "start": s.start, "end": s.end, "class_id": class_of(s.day)[0], "limits": limits_dict(s.day.limits),
                                   "rule": g and capital(short(b, g.program)), "rule_id": g and g.program.id, "action": g and g.action}))
        out += [row for _, row in rows]
    return out


# ---------------------------------------------------------------------------
# The rules of an area, one line each
# ---------------------------------------------------------------------------
def _rule_lines(b: Book, a: Area, day: Day, d: date, level: str) -> list[dict]:
    """Every federal and state rule for an area, in season or not."""
    found = [_program_line(b, p, next((r for r in day.rulings if r.program is p), None), d, level) for p in programs_on(b, a.place, d)] if not day.exempt else []
    sulfur = b.raw["federal"]["sulfur"]
    if d.year >= sulfur["effective_year"]:
        text = (f"Each batch may leave the refinery with at most {sulfur['refinery_gate_cap_ppm']:g} ppm sulfur. After the refinery the cap is {sulfur['downstream_cap_ppm']:g} ppm. "
                f"A maker's yearly average may be at most {sulfur['average_ppm']:g} ppm.")
        found.append(_line("TIER_3", "federal", "sulfur", "Federal sulfur limit", text, sulfur["source_ids"], season="All year"))
    return sorted([*found, *_state_lines(b, a, d)], key=lambda x: (x["layer"] != "federal", x["now"] == "out_of_season"))


def _line(id_: str, layer: str, kind: str, name: str, text: str, source_ids, *, limit: str | None = None, season: str | None = None, now: str = "applies",
          warning: str | None = None, title: str | None = None) -> dict:
    return {"id": id_, "layer": layer, "kind": kind, "name": name, "title": title or name, "limit": limit, "season": season, "now": now, "text": text,
            "warning": warning, "source_ids": list(source_ids)}


def _season_text(p: Program) -> str:
    names = [("refineries", p.seasons[0]), ("terminals", p.seasons[1]), ("stations", p.seasons[2])]
    known = [(name, w) for name, w in names if w]
    if p.steps:
        return "; ".join(f"{window_text(s.window)}: {number(s.limits[0])} psi"
                         + (f" ({number(s.limits[1])} with 10% ethanol)" if s.limits[1] is not None and s.limits[1] != s.limits[0] else "")
                         + (" at stations" if s.at == "pump" else "") for s in p.steps)
    if not known:
        return "BARREL does not know the season."
    return capital(window_text(known[0][1])) if len({w for _, w in known}) == 1 else capital("; ".join(f"{name} {window_text(w)}" for name, w in known))


def _program_line(b: Book, p: Program, r: Ruling | None, d: date, level: str) -> dict:
    season = p.season(level)
    if r is not None:
        text, now = explain(b, r, d, None), r.action
    else:
        inside = not p.sets_limit and (season.holds(d) if season else any(n.window.holds(d) for n in p.needs))
        now, text = ("applies", "") if inside else ("out_of_season", "Out of season on this date.")
    for n in p.needs:
        unit = "ethanol by volume" if n.kind == "ethanol" else "oxygen by weight"
        text += f" Gasoline must hold at least {n.minimum:g}% {unit} from {window_text(n.window)}."
        if now == "lifted" and n.kind == "ethanol":                             # the delivery check says the same
            text += " That is set aside for now too, so a blend with less may be sold."
    said = next((x for x in b.raw["e15"]["state_rules"] if x.get("program_id") == p.id), None)
    if said:
        text += " " + _on_blends(b, said)
    limit = capital(limits_text(r.written)) if r and r.written[0].psi is not None else None
    if limit is None and p.base is not None and not p.steps:
        limit = f"{number(p.base)} psi" + (f", or {number(p.e10)} psi with 10% ethanol" if p.e10 is not None and p.e10 != p.base else "")
    ids = ruling_sources(r) if r else p.source_ids
    return _line(p.id, p.layer, "pressure" if p.sets_limit else "ethanol" if p.e15_rule else p.needs[0].kind if p.needs else "recipe",
                 capital(short(b, p)) if p.sets_limit else p.name, text.strip(), ids, limit=limit,
                 season=_season_text(p) if p.steps or any(p.seasons) or p.sets_limit else None, now=now, warning=b.caution(p, d), title=p.name)


def _on_blends(b: Book, said: dict) -> str:
    """What a state's rule means for ethanol blends in summer, in the words of the file."""
    return " ".join(filter(None, (b.told(b.raw["e15"]["summer_rule_meanings"][said["summer_rule"]]), b.told(said["summer_detail"]))))


def _state_lines(b: Book, a: Area, d: date) -> list[dict]:
    """State rules that cover a whole state and have no rows in the area file: ethanol, and the pressure classes outside summer."""
    found, name = [], b.state_name(a.state)
    for r in b.raw["state_ethanol_rules"]:
        since = date.fromisoformat(r["effective_from"]) if r["effective_from"] else None
        if r["state"] == a.state and r["in_force"] and (since is None or since <= d) and b.is_public(since):
            text = " ".join(filter(None, (r["rule"], r["exemptions"] and f"Exempt: {r['exemptions']}", b.told(r["notes"]))))
            found.append(_line(f"ETHANOL_{a.state}", "state", "ethanol", f"{name}'s ethanol rule", text, r["source_ids"], season="All year"))
    said = next((r for r in b.raw["e15"]["state_rules"] if r["state"] == a.state and not r.get("program_id")), None)
    narrow = {p.id for p in programs_on(b, a.place, d)} & set(b.raw["e15"]["no_allowance_for_any_blend"]["program_ids"])
    if said and (said["where"] == "Statewide" or not narrow):                   # "Outside Phoenix" and "Outside the RFG counties": there the narrower rule counts
        text = _on_blends(b, said) + (f" Outside summer: {said['winter_rule']}" if said.get("winter_rule") else "")
        if narrow:
            text = f"In summer a stricter rule holds in this area, and it gives no ethanol blend extra pressure. In the rest of {name}: {text}"
        found.append(_line(f"BLENDS_{a.state}", "state", "ethanol", f"{name}'s rule on extra pressure for ethanol blends", text, said["source_ids"]))
    if a.state not in b.exempt:
        table, since = winter_table(b, a.state), TABLE_SINCE.get(a.state, d)
        if table and d >= since:
            steps = "; ".join(f"{window_text(Window.read(s))}: {number(s['rvp_max_psi'])} psi ({number(s['rvp_max_psi_e10'])} with 10% ethanol)" for s in table["steps"])
            found.append(_line(f"CLASS_{a.state}", "state", "class", f"{name}'s own pressure classes", " ".join(filter(None, (f"{steps}.", b.told(table["notes"])))), table["source_ids"], season="All year"))
        else:
            text = (f"The table that BARREL has starts on {day_text(since)}. It has no number for an earlier date." if table else
                    "BARREL has no number for it. Most states adopt ASTM D4814, whose table by state and month is not public.")
            found.append(_line(f"CLASS_{a.state}", "state", "class", f"{name}'s pressure class outside summer", text, b.raw["winter"]["source_ids"], now="unknown"))
    return found


# ---------------------------------------------------------------------------
# Pipelines of an area
# ---------------------------------------------------------------------------
def _pipeline(b: Book, a: Area, document: dict, year: int) -> dict:
    """What one operator publishes for an area, with its dates in a year."""
    since, limits, lines = published(b, document), document["limits"], []
    if since is None and document["document_date"]:
        return {"id": document["id"], "name": OPERATORS[document["id"]], "operator": document["operator"], "public": False, "document_date": None, "sulfur_max_ppm": None, "benzene_max_pct": None,
                "text": "The document came out after the point in time that you look at.", "lines": [], "source_ids": []}
    for x in LANES if since else ():
        if x.pipeline == document["id"] and x.reaches(a) and in_file(document, x):
            dates = [{"start": g.start, "end": g.end, "psi": g.psi, "before_ethanol": g.neat, "codes": g.codes, "volatility_class": g.volatility_class, "unit": "psi",
                      "data_class": DataClass.ESTIMATED if g.estimated else DataClass.REPORTED} for g in legs(b, x, year)]
            lines.append({"product": x.product, "place": x.name or no_place(document, x), "codes": x.codes, "counts_at": WHERE.get(where(b, x) or ""), "steps": dates,
                          "note": None if dates else no_dates(b, document, [x], x.product, date(year, 7, 15))})
    return {"id": document["id"], "name": OPERATORS[document["id"]], "operator": document["operator"], "public": since is not None, "document_date": since,
            "sulfur_max_ppm": limits["sulfur_max_ppm"], "benzene_max_pct": limits["benzene_max_vol_pct"], "text": about(document), "lines": lines,
            "source_ids": document["source_ids"]}


# ---------------------------------------------------------------------------
# Can this blend be delivered?
# ---------------------------------------------------------------------------
CHECK_METHOD = ("Each federal and state rule gets its own check: type, vapor pressure, ethanol, oxygen and sulfur. One failed check makes the answer no. "
                "If none fails but one cannot be decided, the answer is unknown. If you give the pressure before ethanol, BARREL estimates the pressure after it as a range, "
                "and the reverse. The estimate comes from pressures that pipelines publish side by side.")
ANSWERS = {YES: "Yes", NO: "No", UNKNOWN: "Not known"}


def blend_text(blend: Blend) -> str:
    """Regular CBOB (8.8 psi before ethanol, blended with 10% ethanol)."""
    kind = KINDS[blend.kind]
    after = kind.after_ethanol if blend.after_ethanol is None else blend.after_ethanol
    at = [] if blend.rvp is None else [f"{number(blend.rvp)} psi" + ("" if blend.ethanol == 0 else " after ethanol" if after else " before ethanol")]
    held = "no ethanol" if blend.ethanol == 0 else f"{'blended with' if kind.base else 'with'} {blend.ethanol:g}% ethanol"
    sulfur = [] if blend.sulfur is None else [f"{blend.sulfur:g} ppm sulfur"]
    name = kind.name if kind.name[:2].isupper() or kind.family in {"california", "arizona"} else kind.name[0].lower() + kind.name[1:]          # inside the text: "Regular conventional gasoline"
    return f"{OCTANES[blend.octane]} {name} ({', '.join([*at, held, *sulfur])})"


def rule_name(b: Book, c: Check) -> str:
    """The name of the rule behind a check."""
    if c.program_id:
        return b.programs[c.program_id].name
    return {"area": "Two sets of rules in one county", "class": "State pressure classes outside summer", "pressure": "States outside the federal summer limit", "sulfur": "Federal sulfur limit" if c.layer == "federal" else "State sulfur limit",
            "ethanol": "State ethanol rule"}.get(c.id, "Federal rules on moving gasoline between grades")


def check_dict(b: Book, c: Check) -> dict:
    return {"id": c.id, "layer": c.layer, "answer": c.answer, "text": c.text, "rule_id": c.program_id, "rule": rule_name(b, c), "source_ids": list(c.source_ids)}


def check_blend(repo: Repo, id_: str, blend: Blend, d: date | None = None, level: str = "terminal") -> dict:
    """Can a blend be delivered to an area, or to one county, on a day? With the rule, the four layers, the year ahead and what would help."""
    b = book(repo)
    d = chosen(repo, b, d)
    check_level(level)
    validate(blend)
    a, use, county = find(b, id_, d.year), demand(repo, b), id_ if id_ in b.counties else None
    places = parts(b, county, d.year) if county else (a.place,)
    place, day = places[0], on_day(b, places[0], d, level)
    checks, (answer, first) = legal_checks(b, blend, a.state, place, d, level), joint(b, blend, a.state, places, d, level)
    if first.id == "area":                                                      # a county with two sets of rules that disagree
        checks = [first, *checks]
    end = min(d + YEAR, last_day(b))
    ahead = spells(b, blend, a.state, {y: parts(b, county, y) if county else parts(b, a.lead, y)[:1] for y in range(d.year, end.year + 1)}, d, end, level)
    pipes = offers(b, blend, a, d, day)
    label = f"{b.counties[county].long_name}, {a.state}" if county else a.label
    ids = [s for c in checks for s in c.source_ids] + [s for o in pipes for s in o.pipeline["source_ids"]]
    return {
        "date": d, "level": level, "level_name": LEVEL_NAMES[level], "area": {"id": a.id, "label": label, "state": a.state, "padd": a.padd, **of_area(use, a)},
        "blend": blend_text(blend), "answer": answer, "headline": f"{ANSWERS[answer]}. {blend_text(blend)} {_verb(answer)} {label} on {day_text(d)}.", "reason": first.text,
        "holds": _holds(ahead), "rule": check_dict(b, first), "limits": limits_dict(day.limits), "limit": _limit(day, blend),
        "pressure": _pressure_dict(pressure(b, blend, d), blend), "layers": _layers(b, blend, a, places, checks, d, level, pipes), "checks": [check_dict(b, c) for c in checks],
        "chain": [{"level": x, "name": capital(LEVEL_NAMES[x]), "answer": found, "text": check.text}
                  for x in LEVELS for found, check in [joint(b, blend, a.state, places, d, x)]],
        "pipelines": [{"id": o.pipeline["id"], "name": OPERATORS[o.pipeline["id"]], "answer": o.answer, "text": o.text, "public": published(b, o.pipeline) is not None,
                       "document_date": published(b, o.pipeline), "source_ids": o.pipeline["source_ids"]} for o in pipes],
        "windows": [{"start": s.start, "end": s.end, "answer": s.answer, "text": s.check.text} for s in ahead],
        "fixes": fixes(b, blend, a.state, place, d, level, checks, ahead) if len(places) == 1 else [], "elsewhere": _elsewhere(b, blend, d, level, use),
        "cautions": _blend_cautions(b, blend, a, place, day, d, level), "notices": [n for n in notices(b, d) if not n["states"] or a.state in n["states"]],
        "sources": source_dicts(b, ids), "method": CHECK_METHOD, "limitations": limitations(b, d), "checked_on": b.checked_on}


def _verb(answer: str) -> str:
    return {YES: "may be delivered to", NO: "may not be delivered to", UNKNOWN: "cannot be cleared for"}[answer]


def _holds(ahead: list[Spell]) -> dict | None:
    """How long the answer lasts, and what comes after it. ``None``: it lasts for the whole year ahead."""
    if len(ahead) == 1:
        return None
    then = ahead[1]
    return {"until": ahead[0].end, "next": then.answer,
            "text": f"This answer holds until {day_text(ahead[0].end)}. From {day_text(ahead[0].end + ONE_DAY)} it is {ANSWERS[then.answer].lower()}. {then.check.text}"}


def _limit(day: Day, blend: Blend) -> dict | None:
    """The limit that counts for this share of ethanol, and the limit for the base."""
    if day.limits is None or blend.ethanol > 15.0:
        return None
    whole = limits_dict(day.limits)
    return {**whole[("base", "e10", "e15")[blend.band]], "unit": "psi",
            "text": f"{('Without ethanol, or with less than 9%', 'With 9 to 10% ethanol', 'With more than 10 and up to 15% ethanol')[blend.band]}",
            "data_class": DataClass.REPORTED if day.limits[blend.band].psi is not None else DataClass.UNAVAILABLE}


def _pressure_dict(value: Pressure | None, blend: Blend) -> dict | None:
    if value is None:
        return None
    side = lambda x: {"low": round(x[0], 2) if x[0] else None, "high": round(x[1], 2)}                      # noqa: E731
    given = None if value.certified else "after" if value.after[0] == value.after[1] and value.before != value.after else "before"
    text = {None: "You gave no pressure, so this is the most that the type may have in this season.", "before": "You gave the pressure before ethanol. The pressure after it is an estimate.",
            "after": "You gave the pressure after ethanol. The pressure before it is an estimate."}[given]
    return {"before": side(value.before), "after": side(value.after), "given": given, "text": "This blend holds no ethanol." if blend.ethanol == 0 else text, "unit": "psi",
            "data_class": DataClass.ESTIMATED}


def _layers(b: Book, blend: Blend, a: Area, places: tuple[Place, ...], checks: list[Check], d: date, level: str, pipes: list) -> list[dict]:
    """Federal rule, state rule, dates along the chain, and commercial grades."""
    out = []
    for id_, name in (("federal", "Federal rules"), ("state", "State rules")):
        some = [c for c in checks if c.layer == id_]
        answer = worst(c.answer for c in some)
        shown = [c for c in some if c.id in ("type", "pressure")] or some if answer == YES else some[:1]
        text = " ".join(c.text for c in shown[:2]) or ("No federal pressure limit applies here on this date." if id_ == "federal" else
                                                       "BARREL knows of no state rule that is stricter than the federal limit here on this date.")
        out.append({"id": id_, "name": name, "answer": UNKNOWN if checks[0].id == "area" and id_ == "state" else answer, "text": text})
    chain, names = {x: joint(b, blend, a.state, places, d, x)[0] for x in LEVELS}, {"refinery": "refineries", "terminal": "terminals", "retail": "filling stations"}
    same = [f"At {listed([names[x] for x in LEVELS if chain[x] == answer])} the answer is {ANSWERS[answer].lower()}." for answer in dict.fromkeys(chain.values())]
    text = "The answer is the same at refineries, terminals and filling stations on this date." if len(same) == 1 else " ".join(same)
    season = summer(b, a, d.year)
    out.append({"id": "chain", "name": "Refinery, terminal and station dates", "answer": chain[level], "text": f"{text} {f'Summer limit: {season['text']}' if season else ''}".strip()})
    answer, text = overall(pipes)
    return [*out, {"id": "commercial", "name": "Pipeline and terminal grades", "answer": answer, "text": f"{text} This is commercial practice, not law."}]


def _elsewhere(b: Book, blend: Blend, d: date, level: str, use: Demand | None) -> dict:
    """Where else the same blend may go on the same day, with the demand behind it."""
    found = {a.id: (a, verdict(b, blend, a.state, a.place, d, level)[0]) for a in areas(b, d.year).values()}
    weight = lambda x: use.of(x) if use else 0.0                                # noqa: E731
    regions = []
    for r in ("US", *PADDS):
        some = [(a, answer) for a, answer in found.values() if r in ("US", a.padd)]
        total = sum(weight(a) for a, _ in some)
        regions.append({"id": r, "name": REGIONS[r].name, "unit": "%", "data_class": DataClass.ESTIMATED if use else DataClass.UNAVAILABLE,
                        **{x: round(100 * sum(weight(a) for a, answer in some if answer == x) / total, 1) if total else None for x in (YES, NO, UNKNOWN)}})
    best = sorted((a for a, answer in found.values() if answer == YES), key=lambda a: -weight(a))
    text = f"On this date the blend is legal in {len(best) or 'none'} of {len(found)} areas" + (f", with {percent(regions[0][YES])} of US demand" if use and best else "") + "."
    if use and regions[0][UNKNOWN]:
        text += f" For {percent(regions[0][UNKNOWN])} of demand the answer is not known."
    return {"text": text, "regions": regions, "areas": [{"id": a.id, "label": a.label, "padd": a.padd, "share": demand_dicts(use, weight(a))["share"]} for a in best],
            "answers": {id_: answer for id_, (_, answer) in found.items()}}


def _blend_cautions(b: Book, blend: Blend, a: Area, place: Place, day: Day, d: date, level: str) -> list[str]:
    found = _cautions(b, a, place, day, d, level)
    if blend.band == E15:
        answer = e15(b, a.state, day, d)
        found += [*([answer["text"]] if answer["open_question"] else []), *e15_cautions(b, a.state, day, d), b.raw["federal"]["e15_vehicle_limit"]["rule"]]
    if d > b.checked_on:
        found.append(f"The rules were last checked on {day_text(b.checked_on)}. A new waiver or rule can change this answer.")
    return [x for x in dict.fromkeys(found) if not any(x != other and x in other for other in found)]


__all__ = ["area_on", "blend_text", "check_blend", "rule_name"]
