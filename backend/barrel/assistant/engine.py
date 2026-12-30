"""From a question to an answer: read it, choose a tool, fill in its inputs, run it.

The question is only ever read. What reaches a tool is an identifier from a fixed list, a number,
a date or a yes-or-no value, checked by the tool's own input model. A language model, when the user
turns one on, goes through the same check.
"""

from __future__ import annotations

import logging
from dataclasses import replace
from datetime import date
from typing import Annotated, Any, Literal

from pydantic import BeforeValidator, Field, ValidationError

from ..api.deps import memo
from ..api.schemas import Model
from ..core.taxonomy import PRODUCTS, REGIONS
from ..store.repo import Repo, get_repo
from . import model, reader
from .answer import (MINUS, PLACE_TEXT, AssistantChart, AssistantFigure, AssistantLink, AssistantPart, AssistantPassage, AssistantReference, AssistantTable, CannotAnswer, Findings, as_typed, day, listed, place_text,
                     product_text, upper, with_unit)
from .choose import CANNOT, about_gasoline, choose, closest, follower, follows_on, no_prices_in_scenarios
from .endpoints import NotThere
from .lexicon import BASIN_TEXT, state_name
from .names import gasoline_vocabulary, vocabulary
from .registry import tool as tool_of
from .registry import tools
from .tool import Context, Draft, Inputs, Origin, ProductChoice, RegionChoice, Tool
from .tracks import MEASURES

log = logging.getLogger("barrel.assistant")
LONGEST = 4000                      # characters accepted in a request. The reader keeps the first 400
BROKEN = "That part of BARREL did not finish. The other questions still work."


# ---------------------------------------------------------------------------
# What a request and an answer are made of
# ---------------------------------------------------------------------------
def _blank(value: Any) -> Any:
    return None if value == "" else value


class AssistantContext(Model):
    """What the user is looking at. It fills gaps in a question, and the answer says so."""

    product: Annotated[ProductChoice | None, BeforeValidator(_blank)] = None
    region: Annotated[RegionChoice | None, BeforeValidator(_blank)] = None
    at: Annotated[date | None, BeforeValidator(_blank)] = None


class AssistantPrevious(Model):
    """The tool behind the last answer. Send it back so that "and for gasoline?" works."""

    tool: str = Field(max_length=40)
    inputs: dict[str, Any] = {}


class AssistantAsk(Model):
    question: str = Field(max_length=LONGEST)
    context: AssistantContext | None = None
    previous: AssistantPrevious | None = None
    choices: dict[str, str] = Field(default={}, max_length=12)     # buttons pressed so far, such as {"product": "DISTILLATE"}


class AssistantOption(Model):
    value: str
    label: str


class AssistantChoice(Model):
    """A question back to the user. Send the pressed value in ``choices`` under ``input``."""

    input: str
    question: str
    options: list[AssistantOption]
    required: bool                          # false means the answer is there and this only changes it
    part: bool = False                      # the question names these options too, and the answer leaves them out


class AssistantInput(Model):
    name: str
    label: str
    text: str
    origin: Origin


class AssistantRun(Model):
    """The tool that ran, and what it was given."""

    id: str
    title: str
    about: str
    inputs: list[AssistantInput]


class AssistantCorrection(Model):
    typed: str
    read: str


class AssistantModelState(Model):
    """Whether a language model may help to choose a tool. Off unless the user turns it on."""

    on: bool
    name: str | None
    text: str


class AssistantDataset(Model):
    version: str
    as_of: str | None
    week: str
    month: str


class AssistantAnswer(Model):
    status: Literal["answered", "needs_choice", "cannot_answer"]
    question: str
    headline: AssistantPassage
    caveats: list[str]                      # what of the question the answer does not cover. Show it with the headline
    text: str                               # the whole answer in plain words, to copy
    evidence: list[AssistantPassage]
    figures: list[AssistantFigure]
    table: AssistantTable | None
    charts: list[AssistantChart]
    tool: AssistantRun | None
    chosen_by: Literal["rules", "model"]
    choices: list[AssistantChoice]
    links: list[AssistantLink]              # the first one is the screen that shows the answer
    references: list[AssistantReference]
    assumptions: list[str]
    limits: list[str]
    suggestions: list[str]
    spelling: list[AssistantCorrection]
    previous: AssistantPrevious | None      # send this back with the next question
    dataset: AssistantDataset
    model: AssistantModelState


class AssistantToolCard(Model):
    id: str
    title: str
    about: str
    kind: str
    subject: str                            # the heading for its examples, such as "Prices"
    available: bool
    reason: str | None                      # why it is not available
    examples: list[str]


class AssistantExamples(Model):
    title: str
    examples: list[str]                     # the questions to start with
    more: list[str]
    tools: list[AssistantToolCard]
    model: AssistantModelState


# ---------------------------------------------------------------------------
# Showing inputs
# ---------------------------------------------------------------------------
_LABELS = {"product": "Product", "products": "Products", "region": "Region", "regions": "Regions", "measure": "Figure", "measures": "Figures", "at": "Date", "freq": "Data", "start": "From", "end": "To",
           "look_for": "Look for", "reason": "Asked why", "four_weeks": "Over four weeks", "over": "Average from", "asked": "Asked about", "side": "Direction", "count": "How many", "supply": "Source of supply", "least": "Rank from the lowest", "direction": "Direction",
           "origin": "From", "destination": "To", "id": "Price", "weeks": "Weeks ahead", "change": "Change", "size": "Size", "unit": "Unit", "days": "Length", "recovery_days": "Recovery", "week": "Report for the week ending", "process_unit": "Refinery unit", "refinery": "Refinery",
           "state": "State", "ask": "Show", "word": "Word", "second": "Second word", "rank": "Rank by", "arbitrage": "Asked about the arb",
           "also": "In the same scenario", "other": "Second price", "question": "Question", "target": "Level to reach", "value": "Size of that level", "event": "Event", "category": "Kind of event",
           "part": "Part of the story", "moves_of": "Moves of", "month": "Month", "eia": "EIA's own outlook", "of": "Record of", "show": "Show", "place": "Delivered to", "grade": "Grade", "volume": "Volume, thousand barrels", "needed_by": "Needed by", "mode": "Moved by", "demand": "Change in demand, kb/d",
           "area": "Place", "kind": "Type of gasoline", "rvp": "Vapor pressure", "after_ethanol": "Pressure counts with the ethanol in it", "ethanol": "Ethanol", "sulfur": "Sulfur", "octane": "Octane", "level": "Who has to meet it", "threshold": "Level", "average": "Average over that time", "against": "Compared with, from", "against_to": "Compared with, to",
           "needs": "Areas that need", "turn": "End of the season", "company": "Company", "only": "Refineries", "net": "Net of the two", "plant": "Kind of refinery", "crude": "Crude", "utilization": "Crude run", "out": "Unit that is out", "freight": "Your freight", "amount": "Amount",
           "cover": "Asked about days of cover", "one_week": "That week only", "record": "Asked about a record low", "basins": "Producing areas", "capacity": "Asked about the capacity", "changes": "Scenarios", "judge": "Asked whether it is", "lasts": "Asked how long stocks last", "manages": "Asked whether stocks can cover it", "trip": "Asked what the trip costs", "transit": "Asked how long the trip takes", "full": "Asked how full the pipelines are", "back": "Both ways", "far_from": "Compared with", "turn_at": "Asked for", "yes_no": "Asked whether it is",
           "by": "Moved by", "asks": "Asked", "same_for": "The same for", "keep": "Keep", "than": "Compared with", "than_product": "Compared with", "beside": "Compared with"}
_WORDS = {"W": "weekly", "M": "monthly", "trend": "the trend", "last_low": "the last time it was this low", "last_high": "the last time it was this high", "record_low": "the record low", "record_high": "the record high", "lowest": "the lowest figure of that time", "highest": "the highest figure of that time", "last_below": "the last time below a level", "last_above": "the last time above a level", "largest_fall": "the largest falls in one week", "largest_rise": "the largest rises in one week", "largest_move": "the largest changes in one week",
          "last_fall": "the last fall of that size in one week", "last_rise": "the last rise of that size in one week", "both": "both ways", "low": "low", "high": "high",
          "receipts": "receipts from other regions", "late_imports": "late import cargoes", "unit_outage": "outage of one unit", "transition": "change to summer gasoline", "cold": "cold snap",
          "saving": "what the month cost against the cheapest pattern", "limits": "the limits that bind", "one_more": "what one more barrel would save", "marine": "tanker or barge", "ULSD_CARB": "CARB diesel", "GASOLINE_CONV": "conventional gasoline",
          "HEATING_OIL": "heating oil", "five_year_low": "the five-year low", "five_year_average": "the five-year average", "level": "a level in MMbbl", "cover": "days of cover", "start": "the level it starts from"}
_HUBS = {"USGC": "Gulf Coast", "NYH": "New York Harbor", "LA": "Los Angeles"}
#: Words that belong to one input only.
_WORDS_OF = {"level": {"refinery": "refineries and importers", "terminal": "terminals", "retail": "filling stations"}, "turn": {"start": "its first day", "end": "its last day"},
             "asks": {"recovery": "when stocks are back", "worst": "where it hurts most"},
             "look_for": {"often": "how often it is open", "change": "how far it moved", "estimate": "the estimate", "chance": "the chance of a rise or a fall", "drivers": "what moves the estimate", "freight": "the freight that leaves no loss", "level": "the price", "volatility": "how much it moves", "correlation": "how closely two prices move together", "moves": "its largest moves over five trading days", "margin": "the margin", "crudes": "what each crude is worth", "kinds": "kinds of refinery side by side",
                          "prices": "which price matters most", "limits": "the limits that bind", "limit": "the pressure limit", "season": "the summer season", "grades": "how many grades are needed", "waivers": "waivers in force"},
             "kind": {"CONVENTIONAL": "conventional gasoline", "RFG": "reformulated gasoline", "CALIFORNIA": "California gasoline", "ARIZONA": "Arizona cleaner burning gasoline"},
             "rank": {"volume": "size", "above": "furthest above normal", "below": "furthest below normal", "gap": "furthest from normal", "change": "the largest change"},
             "ask": {"size": "size and units", "owner": "the owner", "status": "what public reports say about its status", "owners": "companies by capacity", "rate": "how hard it runs", "output": "what it makes", "nearby": "what stands nearby", "events": "events there"},
             "origin": _HUBS, "destination": _HUBS, "basin": {k: upper(v.removeprefix("the ")) for k, v in BASIN_TEXT.items()},
             "plant": {"complex": "coking", "conversion": "cracking", "simple": "simple", "topping": "topping", "us_average": "US average"},
             "crude": {"light_sweet": "Bakken, light and sweet", "medium_sweet": "Liza, medium and sweet", "medium_sour": "Mars, medium and sour", "alaska_north_slope": "Alaska North Slope", "heavy_canadian": "Cold Lake Blend, heavy and sour",
                       "heavy_latin_american_maya": "Maya, heavy and sour"},
             "far_from": {"high": "its five-year high", "low": "its five-year low"},
             "turn_at": {"lowest": "the lowest month ahead", "highest": "the highest month ahead"},
             "keep": {"below": "what lies below the level", "above": "what lies above the level"},
             "octane": {"REGULAR": "regular", "MIDGRADE": "midgrade", "PREMIUM": "premium"}}
#: Inputs that hold a plain number, and the unit behind it.
_PLAIN = {"value": "", "volume": "", "demand": "", "rvp": " psi", "ethanol": "%", "sulfur": " ppm", "utilization": "%", "freight": " c/gal"}
#: Inputs that only add a sentence. They are not worth showing when they are off.
_QUIET = {"basins", "one_week", "capacity", "lasts", "manages", "trip", "transit", "full", "back", "yes_no", "record", "net", "only", "reason", "four_weeks", "least", "average", "eia", "also", "same_for", "recovery_days", "cover", "judge"}
#: Which record of past results a question is about.
_RECORDS = {"forecast": "the weekly forecasts", "report": "the estimates before each report", "ledger": "the ledger of the estimates", "refining": "the refinery model", "checks": "the checks on the data", "revisions": "what EIA revised", "weekly": "weekly figures against monthly ones"}


_ASKED = {"down": "a fall", "up": "a rise", "low": "a low level", "high": "a high level", "change": "the change", "year": "the year before", "year_up": "a rise on the year", "year_down": "a fall on the year"}


#: What a reverse question looks for.
_SOUGHT = {"loss": "how much supply it can lose", "supply": "how much extra supply it needs", "demand": "how much extra demand it can meet", "imports": "the import rate it needs", "production": "the refinery production it needs"}


#: The ten steps of an autopsy.
_PARTS = {"before": "before the event", "shock": "the first changes", "movements": "imports, exports and routes", "comparison": "other regions", "order": "what moved first", "signals": "signals at the time"}
#: Tools that can share all of their inputs, because the second speaks about the same event or scenario.
_SAME_SUBJECT = ({"run_scenario", "replacement"}, {"events", "autopsy"}, {"forecast", "accuracy"}, {"next_report", "accuracy"}, {"gasoline_rules", "blend_check"},
                 {"refinery", "refinery_run", "refinery_margin", "run_scenario"}, {"refinery_run", "refinery_margin", "accuracy"})


#: Tools that always speak about the latest data. With an earlier date on screen, the answer says so.
_OF_NOW = {"run_scenario", "compare_scenarios", "replacement", "reverse", "next_report", "forecast", "forward_balance", "price", "price_moves", "fair_value", "arbitrage", "next_barrel", "alerts", "brief", "refinery_margin"}


def _named(name: str, id: str) -> str:
    """The name behind an id in BARREL's own tables."""
    if name in {"refinery", "only"}:
        return get_repo().table("refineries").set_index("refinery_id").name.get(id, id)
    if name == "event":
        from ..analytics.events import library

        return next((e.name for e in library().events if e.id == id), id)
    if name == "area":
        from .tools_specs import area_text

        return area_text(id)
    from .tools_supply import places

    return places().get(id, (id,))[0]


def _shown(name: str, value: Any, others: dict[str, Any]) -> str:
    """One input in words. ``others`` are the inputs beside it, because a size needs its unit."""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (tuple, list)):
        return listed([_shown(name.rstrip("s"), v, others) for v in value])
    if isinstance(value, (dict, Inputs)):           # one change of a scenario that holds several, in one line
        x = value if isinstance(value, dict) else _all(value)
        return ", ".join(_shown(k, x[k], x) for k in ("change", "refinery", "region", "origin", "product", "same_for", "size", "days") if x.get(k) not in (None, ()))
    if isinstance(value, date):
        return f"{value:%B %Y}" if name == "month" else day(value)
    if name in {"of", "show"}:
        return _RECORDS[value]
    if name in {"id", "other"}:
        from .tools_markets import price_name

        return upper(price_name(value).removeprefix("the "))
    if name == "size":
        return ("+" if value > 0 else MINUS if value < 0 else "") + as_typed(value, others.get("unit") or "kb/d")
    if name == "amount":
        return as_typed(value, others.get("unit") or "")
    if name == "target" and value in {"level", "cover"} and others.get("value") is not None:
        return f"{others['value']:g} {'MMbbl' if value == 'level' else 'days of cover'}"
    if name == "threshold":
        return as_typed(value, MEASURES[others["measure"] if "measure" in others else others["measures"][0]].unit)
    if name in _PLAIN:
        return f"{value:,g}{_PLAIN[name]}"
    if value in _WORDS_OF.get(name, ()):
        return _WORDS_OF[name][value]
    if name in {"place", "event", "refinery", "only", "area"}:
        return _named(name, value)
    if name == "question":
        return _SOUGHT[value]
    if name == "part":
        return _PARTS.get(value, value)
    if name in {"days", "recovery_days"}:
        return with_unit(value, "days")
    if name in {"weeks", "count"}:
        return str(value)
    if name == "asked":
        return _ASKED[value]
    kind, _, id = str(value).partition(".") if name in {"word", "second"} else (name, "", value)          # a word to explain names its kind, such as "region.P1"
    if kind in {"process_unit", "out", "unit"}:
        from .tools_refining import UNIT_TEXT

        return UNIT_TEXT.get(id, id)
    if kind == "state":
        return state_name(id)
    if name in {"word", "second"}:
        return product_text(id) if kind == "product" else upper(place_text(id).removeprefix("the ")) if kind == "region" else id.replace("_", " ")
    if name == "measure" and value in MEASURES:
        return MEASURES[value].noun
    if value in PRODUCTS:
        return product_text(value)
    if value in REGIONS or value in PLACE_TEXT:
        return upper(place_text(value).removeprefix("the "))
    return _WORDS.get(str(value), str(value).replace("_", " "))


def _inputs(values: dict[str, Any], origins: dict[str, Origin]) -> list[AssistantInput]:
    """The inputs of a run, one line each. A unit stands with its size, and the size of a level with the level."""
    out = []
    if values.get("of") in {"ledger", "refining"}:              # these two records have no product, region or distance
        values = {"of": values["of"]}
    for name, value in values.items():
        part_of_another = name == "unit" and (value in {"kb/d", "%", "points", "degrees", "days"} or "amount" in values) or name == "value" and "target" in values or name == "vary"
        if name in _QUIET and not value or value is None and name != "at" or part_of_another:
            continue
        out.append(AssistantInput(name=name, label=_LABELS.get(name, upper(name.replace("_", " "))), text="latest" if value is None else _shown(name, value, values), origin=origins.get(name, "default")))
    return out


def _all(inputs: Any) -> dict[str, Any]:
    """Every input of a checked model by name, with the defaults."""
    return {name: getattr(inputs, name) for name in type(inputs).model_fields}


# ---------------------------------------------------------------------------
# Running a tool
# ---------------------------------------------------------------------------
@memo(48)
def _run(repo: Repo, id: str, inputs: str, stamp: str) -> Findings:
    """One tool on checked inputs. The stamp changes when a file the tool reads changes."""
    t = tool_of(id)
    return t.run(repo, t.inputs.model_validate_json(inputs))


def run(repo: Repo, t: Tool, inputs: Any) -> Findings:
    """Run a tool, or raise ``CannotAnswer`` with a plain reason."""
    if missing := t.missing():
        raise CannotAnswer(missing)
    try:
        return _run(repo, t.id, inputs.model_dump_json(), t.stamp())
    except CannotAnswer:
        raise
    except Exception as e:                          # one broken part must not take the assistant down
        if said := _sentence(e):
            raise CannotAnswer(said) from e
        log.exception("the %s tool failed", t.id)
        raise CannotAnswer(BROKEN) from e


def _fill(t: Tool, d: Draft) -> None:
    """Fill in the inputs. Some of them are looked up in another part of BARREL, and that part can break as well."""
    try:
        t.fill(d)
    except (CannotAnswer, ValidationError):
        raise
    except Exception as e:
        if said := _sentence(e):                    # "The gasoline rules cover 1 January 2015 to 31 December 2031."
            raise CannotAnswer(said) from e
        log.exception("the %s tool failed while it read the question", t.id)
        raise CannotAnswer(BROKEN) from e


def _sentence(e: Exception) -> str | None:
    """The message of an expected error. BARREL writes those as sentences. Any other text, such as "negative dimensions are not allowed", comes from a library and means a fault."""
    if isinstance(e, ValidationError):              # its message is long and not for reading
        return "Those inputs do not fit the tool."
    expected = isinstance(e, (LookupError, ValueError)) and not isinstance(e, (KeyError, IndexError, NotThere))          # to Python these three are lookup errors, but here they mean a bug
    text = str(e.args[0]) if expected and e.args else ""
    return text if text.endswith((".", "?", "!")) and not text[0].islower() else None


# ---------------------------------------------------------------------------
# One question
# ---------------------------------------------------------------------------
def _context(ask: AssistantAsk) -> Context:
    """The screen and the answer before. Inputs that no longer fit their tool are ignored."""
    c, previous = ask.context or AssistantContext(), {}
    before = tool_of(ask.previous.tool) if ask.previous else None
    if before:
        try:
            previous = before.inputs.model_validate(ask.previous.inputs).model_dump(exclude_none=True)
        except ValidationError:
            before = None
    return Context(product=c.product, region=c.region, at=c.at, previous_tool=before.id if before else None, previous=previous)


def _today(repo: Repo) -> date:
    """The day the question is asked: the replay date when one is set."""
    return repo.as_of.date() if repo.as_of else date.today()


def read_question(repo: Repo, text: str, before: str | None = None, today: date | None = None) -> reader.Reading:
    """Read a question. One about gasoline rules is read again, with the towns, types and seasons that only those rules use. ``before`` is the tool of the answer before."""
    today = today or _today(repo)
    r = reader.read(text, today, vocabulary(repo))
    if about_gasoline(r, before) and tool_of("gasoline_rules").missing() is None:
        return reader.read(text, today, gasoline_vocabulary(repo), gasoline=True)
    return r


def answer(repo: Repo, ask: AssistantAsk) -> AssistantAnswer:
    found = _reply(repo, ask)
    if not reader.too_long(ask.question):
        return found
    note = f"BARREL reads the first {reader.MAX_LENGTH} characters of a question. It left out the rest of yours."
    return found.model_copy(update={"caveats": [note, *found.caveats], "text": f"{found.text} {note}"})


def _reply(repo: Repo, ask: AssistantAsk) -> AssistantAnswer:
    text, context, state = reader.clean(ask.question), _context(ask), model_state()
    r = read_question(repo, text, context.previous_tool)
    base = dict(question=text, dataset=_dataset(repo), model=state, chosen_by="rules", spelling=[AssistantCorrection(typed=a, read=b) for a, b in r.spelling])
    if not text:
        return _refusal(base, "Type a question first.", closest(r))
    _refer_back(r, context)
    _only_site(repo, r)
    try:
        no_prices_in_scenarios(r, context)
        if follows_on(r, context):
            id, borrows = follower(r, context)
            return _with_tool(repo, tool_of(id), r, borrows, ask.choices, base, follow=True)
        id = choose(r, context.previous_tool if context.previous else None)
    except CannotAnswer as e:
        return _refusal(base, e.reason, e.closest or _closest(r, context))
    if id is None:
        return _from_model(repo, text, base) or _refusal(base, CANNOT, _closest(r, context))
    # Only a question about the same subject may borrow inputs from the answer before.
    borrows = context if context.previous_tool == id or {id, context.previous_tool} in _SAME_SUBJECT else _forget(context, r, id)
    return _with_tool(repo, tool_of(id), r, borrows, ask.choices, base)


def _closest(r: reader.Reading, c: Context) -> list[str]:
    """Questions near the one that has no answer. After an answer about one market, they stay with that market."""
    product, region = c.previous.get("product"), c.previous.get("region")
    if product in PRODUCTS and region in REGIONS and not (r.products or r.regions or r.hubs):
        r = replace(r, products=[product], regions=[region])
    return closest(r)


def _refer_back(r: reader.Reading, c: Context) -> None:
    """"Who owns it?" after an answer about one refinery is about that refinery."""
    plant = c.previous.get("refinery")
    if plant and c.previous_tool in {"refinery", "refinery_run", "refinery_margin"} and r.has("it") and not (r.names.get("refinery") or r.regions or r.hubs or r.has("accurate", "source")):
        r.names["refinery"] = [plant]
        r.cues.add("refinery")
    named = r.measures or r.products or r.countries or r.names.get("refinery") or r.names.get("event") or r.shocks
    if c.previous_tool == "trade" and r.has("it") and r.has("stop") and not named:                                              # "what if they stop?" after an answer about imports
        r.measures, r.products = [c.previous.get("direction") or "imports"], [c.previous["product"]] if c.previous.get("product") else []
        r.regions = r.regions or [c.previous["region"]] if c.previous.get("region") else r.regions
        r.cues.discard("it")
    if c.previous_tool in {"run_scenario", "replacement"} and r.elsewhere and not (r.products or r.regions or r.sizes):          # "who else could supply it?" after a scenario
        r.cues.add("replace")
        r.measures = []
    if c.previous_tool in {"forecast", "next_report"} and r.has("accurate") and not (named or r.regions) and r.words <= 5:      # "how sure are you?"
        r.cues.add("it")
    if c.previous_tool == "price" and r.has("compare") and (r.regions or r.hubs) and not named:                                 # "versus the Gulf Coast?"
        from ..analytics import pricing

        if (p := pricing.PRICES.get(c.previous.get("id", ""))) and p.product != "CRUDE":
            r.products, r.hubs = [p.product], [*(["NYH"] if c.previous["id"].endswith("_NYH") else []), *r.hubs]
            r.regions = [*({"USGC": ["P3"], "LA": ["P5"]}.get(c.previous["id"].rsplit("_", 1)[-1], [])), *r.regions]
            r.cues.add("price")


def _only_site(repo: Repo, r: reader.Reading) -> None:
    """"What does Motiva's refinery make": a company with one open refinery means that one."""
    company = next(iter(r.names.get("company", [])), None)
    if company and not r.names.get("refinery") and r.has("refinery") and not r.has("how_many", "rank", "owner", "down_now", "refiners") and (r.has("configured") or not r.has("which")):          # "which units does Delta's refinery have"
        try:
            from ..refining import directory

            sites = [s.id for s in directory.sites(repo).values() if s.parent == company and s.open]
        except Exception:  # without the directory the question is about the company
            return
        if len(sites) == 1:
            r.names["refinery"] = r.names["site"] = sites
            del r.names["company"]                      # the list of a company's refineries would have one row


def _forget(c: Context, r: reader.Reading, id: str) -> Context:
    """Keep only the market of the answer before, for "how tight is it?". "Where does that number come from?" is about that answer, so it needs all of it."""
    if id == "source" and not r.names_a_line:
        return c
    keep = {k: v for k, v in c.previous.items() if k in {"product", "region"}} if not (r.product or r.regions) else {}
    return Context(product=c.product, region=c.region, at=c.at, previous_tool=c.previous_tool, previous=keep)


def _with_tool(repo: Repo, t: Tool, r: reader.Reading, context: Context, choices: dict[str, str], base: dict[str, Any], follow: bool = False) -> AssistantAnswer:
    draft = Draft(r, context, choices, repo)
    if r.unknown:
        draft.caution(_unused(r.unknown))
    for text in r.cautions:
        draft.caution(text)
    if r.numbers:
        draft.caution(f"BARREL made no use of {'this number' if len(set(r.numbers)) == 1 else 'these numbers'} in the question: {listed(list(dict.fromkeys(r.numbers))[:5])}.")
    if context.at and t.id in _OF_NOW and not r.periods and r.since is None:
        draft.caution(f"{'A scenario starts from the latest stocks, not from' if t.kind == 'scenario' else 'This uses the latest figures, not those of'} the date on screen, {day(context.at)}.")
    try:
        if missing := t.missing():                      # a part that is not installed cannot help to fill in the inputs either
            raise CannotAnswer(missing)
        _fill(t, draft)
        if follow:
            draft.keep(t.inputs.model_fields)
        if draft.missing:
            return _ask_back(t, draft, base)
        inputs = t.inputs.model_validate(draft.values)
        if rest := draft.left_out(t.inputs.model_fields):
            draft.caution(f"This answer covers only a part of the question. It leaves out {listed(rest)}.")
        found = run(repo, t, inputs)
    except CannotAnswer as e:
        return _refusal(base, e.reason, e.closest or [*t.asks(), *closest(r)], _card(t, draft))
    except ValidationError:
        return _refusal(base, "I read the question, but its numbers or dates are outside what this tool takes.", list(t.asks()), _card(t, draft))
    return _answered(t, inputs, draft.origins, found, base, draft.assumptions, [_choice(a) for a in draft.asks], draft.caveats)


def _unused(words: list[str]) -> str:
    """Names the words that had no part in the answer, so nobody thinks they did."""
    shown = listed([f'"{w[:30]}"' for w in dict.fromkeys(words)][:5])
    return f"BARREL does not know {'this word' if len(set(words)) == 1 else 'these words'} and left {'it' if len(set(words)) == 1 else 'them'} out: {shown}."


#: What a limit says when an answer from an earlier view rests on something that nobody had then. It changes what the direct sentence means, so it stands beside it.
_CAME_LATER = ("after the date you chose", "so nobody had them on", "so they include EIA's later corrections")


def _answered(t: Tool, inputs: Any, origins: dict[str, Origin], f: Findings, base: dict[str, Any], assumed: list[str], choices: list[AssistantChoice], caveats: list[str] | None = None) -> AssistantAnswer:
    later = [x for x in f.limits if any(words in x for words in _CAME_LATER)]
    caveats, limits = [*(caveats or []), *later], [x for x in f.limits if x not in later]
    text = " ".join([f.headline.plain, *caveats, *(e.plain for e in f.evidence)])
    # Suggest only questions other than the one just asked.
    next_ones = [s for s in dict.fromkeys(f.suggestions) if s.rstrip("?.").lower() != base["question"].rstrip("?.").lower()]
    return AssistantAnswer(status="answered", headline=f.headline, caveats=caveats, text=text, evidence=f.evidence, figures=f.figures, table=f.table, charts=f.charts, choices=choices, links=f.links, references=f.references,
                           tool=AssistantRun(id=t.id, title=t.title, about=t.about, inputs=_inputs(_all(inputs), origins)), assumptions=list(dict.fromkeys([*assumed, *f.assumptions])),
                           limits=list(dict.fromkeys(x for x in limits if x)), suggestions=next_ones, previous=AssistantPrevious(tool=t.id, inputs=inputs.model_dump(mode="json", exclude_none=True, exclude_defaults=True)), **base)


def _choice(a: Any) -> AssistantChoice:
    return AssistantChoice(input=a.input, question=a.question, options=[AssistantOption(value=v, label=label) for v, label in a.options], required=a.required, part=a.part)


def _card(t: Tool, d: Draft) -> AssistantRun:
    """The tool with the inputs it has so far."""
    return AssistantRun(id=t.id, title=t.title, about=t.about, inputs=_inputs({n: v for n, v in d.values.items() if v is not None}, d.origins))


def _plain(text: str) -> AssistantPassage:
    return AssistantPassage(parts=[AssistantPart(text=text)])


def _empty(base: dict[str, Any], status: str, text: str, **more: Any) -> AssistantAnswer:
    blank = dict(caveats=[], evidence=[], figures=[], table=None, charts=[], tool=None, choices=[], links=[], references=[], assumptions=[], limits=[], suggestions=[], previous=None)
    return AssistantAnswer(status=status, headline=_plain(text), text=text, **{**blank, **base, **more})                              # type: ignore[arg-type]


def _ask_back(t: Tool, d: Draft, base: dict[str, Any]) -> AssistantAnswer:
    """The question lacks a part. One question at a time, in the order the tool needs them."""
    first = d.missing[0]
    return _empty(base, "needs_choice", first.question, choices=[_choice(first)], tool=_card(t, d), assumptions=d.assumptions, caveats=d.caveats)


def _refusal(base: dict[str, Any], reason: str, near: list[str], card: AssistantRun | None = None) -> AssistantAnswer:
    text = reason if reason.startswith(("I ", "Type")) else f"{CANNOT} {reason}"
    return _empty(base, "cannot_answer", text, suggestions=list(dict.fromkeys(near))[:4], tool=card)


def _dataset(repo: Repo) -> AssistantDataset:
    return AssistantDataset(version=repo.version, as_of=repo.as_of.isoformat() if repo.as_of else None, week=f"{repo.latest_period('W'):%Y-%m-%d}", month=f"{repo.latest_period('M'):%Y-%m-%d}")


# ---------------------------------------------------------------------------
# The optional language model
# ---------------------------------------------------------------------------
def model_state() -> AssistantModelState:
    chooser = model.configured()
    if chooser is None:
        return AssistantModelState(on=False, name=None, text="No language model is on. BARREL reads your question with fixed rules, and nothing leaves this computer.")
    return AssistantModelState(on=True, name=chooser.name, text=f"The language model {chooser.name} is on. BARREL sends it your question only when its own rules find no tool. It can only pick a tool and its inputs. "
                                                               "It writes no part of the answer.")


def _from_model(repo: Repo, text: str, base: dict[str, Any]) -> AssistantAnswer | None:
    """Ask the language model for a tool, when one is on. Its choice passes the same checks as a question."""
    chooser = model.configured()
    if chooser is None:
        return None
    ready = [t for t in tools() if t.missing() is None]
    picked = model.ask(chooser, text, ready)
    if picked is None:
        return None
    t, inputs = picked
    base = {**base, "chosen_by": "model"}
    origins: dict[str, Origin] = {name: "question" for name in inputs.model_fields_set}
    try:
        return _answered(t, inputs, origins, run(repo, t, inputs), base, [], [], [f"The language model {chooser.name} chose this tool. Check that it fits your question."])
    except CannotAnswer as e:
        return _refusal(base, e.reason, e.closest or list(t.asks()), AssistantRun(id=t.id, title=t.title, about=t.about, inputs=_inputs(_all(inputs), origins)))


# ---------------------------------------------------------------------------
# What to ask
# ---------------------------------------------------------------------------
def examples() -> AssistantExamples:
    from .registry import EXAMPLES, SUBJECTS, subject_of

    cards, order = [], list(SUBJECTS)
    for t in sorted(tools(), key=lambda t: order.index(subject_of(t.id)) if subject_of(t.id) in order else len(order)):
        why = t.missing()
        cards.append(AssistantToolCard(id=t.id, title=t.title, about=t.about, kind=t.kind, subject=subject_of(t.id), available=why is None, reason=why, examples=list(t.asks())))
    more = [e for c in cards if c.available for e in c.examples if e not in EXAMPLES]
    return AssistantExamples(title="Ask about US petroleum markets", examples=list(EXAMPLES), more=more, tools=cards, model=model_state())


__all__ = ["AssistantAnswer", "AssistantAsk", "AssistantExamples", "answer", "examples"]
