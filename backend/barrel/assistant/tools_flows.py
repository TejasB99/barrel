"""Tools about movements: what a region depends on, trade by country, one corridor, and the movements that stand out."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, Field

from ..core.taxonomy import CORE_PRODUCTS, PADDS, REGIONS, SUBPADDS, DataClass
from ..store.repo import Repo
from . import lexicon as L
from . import links
from .answer import (AssistantBarChart, AssistantBars, AssistantCell, AssistantColumn, AssistantRow, AssistantSeasonalChart, AssistantTable, CannotAnswer, Findings, Shown, Writer, listed, market_text, place_text,
                     product_text, region_text, upper, when)
from .endpoints import Page, offered, read
from .phrases import is_nil, rose
from .tool import MAIN_REGIONS, PART_OF, CoreProduct, Draft, Inputs, MainRegion, Padd, ProductChoice, Tool, not_yet_published
from .tracks import find

ROUTER = "flows"
#: EIA publishes trade by country for these products.
TRADED = ("GASOLINE", "DISTILLATE", "JET", "CRUDE", "RESID", "ETHANOL", "RENEWABLE_DIESEL", "BIODIESEL")


def _known_place(value: str) -> str:
    """A region, a country or a trade region that BARREL has in its own tables. Nothing else is accepted."""
    from ..analytics.flow_data import TRADE_REGIONS, partner_table

    if value in REGIONS or value in TRADE_REGIONS or any(value in (name, p.name) for (name, _), p in partner_table().items()):
        return value
    raise ValueError("That is not a region or a country BARREL knows.")


Place = Annotated[str, AfterValidator(_known_place)]


def place_name(place: str) -> str:
    return place_text(place) if place in REGIONS else f"the {place}" if place in {"Netherlands", "United Kingdom", "Bahamas", "Philippines", "Dominican Republic", "Middle East", "Mediterranean", "Caribbean"} else place


def _ready(path: str):
    return lambda: None if offered(ROUTER, path) else "The flows part of BARREL is not available."


# ---------------------------------------------------------------------------
# What a region depends on
# ---------------------------------------------------------------------------
Supply = Literal["receipts", "imports", "production"]
SUPPLY_WORDS: dict[str, str] = {"receipts": "other US regions", "imports": "imports", "production": "its own production"}
SUPPLY_LABELS: dict[str, str] = {"receipts": "From other US regions", "imports": "Imports", "production": "Own production"}


class DependencyInputs(Inputs):
    supply: Supply = "receipts"
    product: CoreProduct | None = None          # none means the four main products
    region: MainRegion | None = None            # none means a ranking of all five
    least: bool = False
    at: date | None = None


def fill_dependency(d: Draft) -> None:
    r = d.r
    supply = "imports" if "imports" in r.measures or r.countries else "production" if r.has("own_supply") or "production" in r.measures else "receipts"
    d.put("supply", d.chosen("supply", tuple(SUPPLY_WORDS)) or supply, "question")
    d.product(optional=True, what="This ranking")
    asks_which = r.has("which", "all_regions") or r.has("rank") and not r.has("source", "supplier") or not r.regions or r.regions == ["US"] and supply == "receipts"        # receipts cancel out for the whole country
    if not asks_which:
        d.region(PADDS if supply == "receipts" else MAIN_REGIONS, what="This breakdown")
    if r.has("small"):
        d.put("least", True)
    if "product" not in d.values:
        d.ask("product", "Only one product?", [(p, upper(product_text(p))) for p in CORE_PRODUCTS], required=False)
    d.at()


def dependency(repo: Repo, q: DependencyInputs) -> Findings:
    if q.region == "US" and q.supply == "receipts":
        raise CannotAnswer("Movements between regions cancel out for the country as a whole. Ask about its imports, or about one region.", ["Which region is most dependent on domestic receipts?"])
    if q.region:
        return _one_region(repo, q)
    return _rank_one(repo, q) if q.product else _rank_all(repo, q)


def _page(repo: Repo, product: str, region: str, at: date | None) -> Page:
    return read(repo, ROUTER, "/flows/dependency", product=product, region=region, at=at)


def _ranked(page: Page, supply: str, least: bool = False) -> list[Any]:
    rows = [r for r in page.get("regions") if r.region != "US" and getattr(r, f"{supply}_share") is not None]
    return sorted(rows, key=lambda r: getattr(r, f"{supply}_share") * (1 if least else -1))


def _share(w: Writer, page: Page, product: str, region: str, supply: str) -> Shown:
    label = f"{market_text(product, region)}, share of supply from {SUPPLY_WORDS[supply]}"
    return page.figure(w, label, f"regions[region={region}].{supply}_share", "%", period=page.get("period"), freq="M")


def _rank_all(repo: Repo, q: DependencyInputs) -> Findings:
    """No product was named, so the answer is the region that leads for the most products."""
    w = Writer(repo)
    pages = {p: _page(repo, p, "US", q.at) for p in CORE_PRODUCTS}
    leaders = {p: _ranked(page, q.supply, q.least)[0].region for p, page in pages.items()}
    count = {r: list(leaders.values()).count(r) for r in leaders.values()}
    top = max(count, key=lambda r: (count[r], -list(leaders.values()).index(r)))
    wins = [p for p in CORE_PRODUCTS if leaders[p] == top]
    month = when(pages["GASOLINE"].get("period"), "M")
    late = not_yet_published(repo, "M", q.at)
    shares = listed([f"{_share(w, pages[p], p, top, q.supply)} of its {product_text(p)}" for p in wins])
    how = "least" if q.least else "most"
    what = {"receipts": "domestic receipts", "imports": "imports", "production": "its own production"}[q.supply]
    w.lead((f"{late} " if late else "") + f"{upper(place_text(top))} depends {how} on {what}: in {month}, {SUPPLY_WORDS[q.supply]} supplied {shares}.")
    for p, r in leaders.items():
        if r != top:
            w.say(f"For {product_text(p)}, {place_text(r)} depends {how}: {_share(w, pages[p], p, r, q.supply)} of its supply. {upper(place_text(top))} is at {_share(w, pages[p], p, top, q.supply)}.")
    if q.supply == "receipts" and top == "P1" and "DISTILLATE" in wins:
        _gulf_link(w, repo, "DISTILLATE", q.at)
    columns = [AssistantColumn(id="product", label="Product", kind="text"), *[AssistantColumn(id=r, label=region_text(r), unit="%") for r in PADDS]]
    rows = []
    for p, page in pages.items():
        have = {r.region: getattr(r, f"{q.supply}_share") for r in page.get("regions")}
        cells = [AssistantCell(value=have[r], data_class=None if have[r] is None else "DERIVED", field=f"regions[region={r}].{q.supply}_share") for r in PADDS]
        rows.append(AssistantRow(id=p, cells=[AssistantCell(text=upper(product_text(p))), *cells], source=page.source(), to=links.screen("flows", as_of=repo.as_of, product=p, region=top)))
    w.table = AssistantTable(title=f"{SUPPLY_LABELS[q.supply]}, share of supply, {month}", columns=columns, rows=rows)
    w.charts.append(AssistantBarChart(title=f"{SUPPLY_LABELS[q.supply]}, share of supply, {month}", unit="%", categories=[region_text(r) for r in PADDS],
                                      series=[AssistantBars(id=p, name=upper(product_text(p)), values=[c.value for c in row.cells[1:]]) for p, row in zip(pages, rows)]))
    _close(w, repo, pages[wins[0]], wins[0], top, q)
    return w.done()


def _rank_one(repo: Repo, q: DependencyInputs) -> Findings:
    w, page = Writer(repo), _page(repo, q.product, "US", q.at)
    rows = _ranked(page, q.supply, q.least)
    first, second = rows[0].region, rows[1].region
    month, late = when(page.get("period"), "M"), not_yet_published(repo, "M", q.at)
    w.lead((f"{late} " if late else "") + f"{upper(place_text(first))}: {SUPPLY_WORDS[q.supply]} supplied {_share(w, page, q.product, first, q.supply)} of its {product_text(q.product)} in {month}"
           f"{', the smallest share of the five regions' if q.least else ', the largest share of the five regions'}.")
    w.say(f"Next is {place_text(second)}, at {_share(w, page, q.product, second, q.supply)}.")
    if rows[0].largest and rows[0].largest.kind != "production":
        w.say(f"The largest outside source for {place_text(first)} was {_source_name(rows[0].largest)}, with "
              f"{page.figure(w, f'{market_text(q.product, first)}, largest source', f'regions[region={first}].largest.share', '%', period=page.get('period'), freq='M')} of supply.")
    _region_table(w, repo, page, q)
    _close(w, repo, page, q.product, first, q)
    return w.done()


def _one_region(repo: Repo, q: DependencyInputs) -> Findings:
    w, product = Writer(repo), q.product or "DISTILLATE"
    page = _page(repo, product, q.region, q.at)
    month, late = when(page.get("period"), "M"), not_yet_published(repo, "M", q.at)
    if q.product is None:
        w.assumptions.append("The question did not name a product, so this uses distillate.")
    share = _share(w, page, product, q.region, q.supply)
    own = page.figure(w, f"{market_text(product, q.region)}, own production as a share of demand", "production_cover.value", "%", period=page.get("period"), freq="M")
    lead = f"{late} " if late else ""
    parts = [x for x in page.get("shares") if x.share.value]
    part = {x.id: page.figure(w, f"{market_text(product, q.region)}, {x.name.lower()}", f"shares[id={x.id}].share", freq="M") for x in parts}
    name = {x.id: "its own wells" if (x.id, product) == ("production", "CRUDE") else _supply_name(x.id) for x in parts}
    if q.supply == "production":
        enough = own.value is not None and own.value >= 100
        need = "refineries" if product == "CRUDE" else "demand"
        w.lead(f"{lead}{upper(place_text(q.region))} {'made more' if enough else 'did not make enough'} {product_text(product)} {'than' if enough else 'for'} its own {need} {'use ' if enough and product == 'CRUDE' else ''}in {month}: "
               f"its production was {own} of {'what they ran' if product == 'CRUDE' else 'demand'}.")
    else:
        most = max(parts, key=lambda x: x.share.value, default=None)             # a small part must not pass for the main source
        rest = f" {'Most' if most.share.value > 50 else 'The largest part'} came from {name[most.id]} ({part[most.id]})." if most and most.id != q.supply else ""
        w.lead(f"{lead}{upper(place_text(q.region))} got {share} of its {product_text(product)} supply from {SUPPLY_WORDS[q.supply]} in {month}.{rest}")
        w.say(f"Its own production would cover {own} of {'what its refineries run' if product == 'CRUDE' else 'demand'}.")
    w.say("Its supply came from " + listed([f"{name[id]} ({share})" for id, share in part.items()]) + ".")
    largest = page.get("largest")
    if largest:
        w.say(f"The largest outside source was {_source_name(largest)}, with {page.figure(w, f'{market_text(product, q.region)}, largest outside source', 'largest.share', '%', period=page.get('period'), freq='M')} of supply.")
        if largest.kind == "imports" and page.get("notes"):
            w.limits.append(page.get("notes[0]"))                                 # why no country is named
    before = page.get(f"shares[id={q.supply}].share")
    if before.avg is not None and before.value is not None:
        usual = page.figure(w, f"{market_text(product, q.region)}, usual share", f"shares[id={q.supply}].share.avg", "%", period=page.get("period"), freq="M")
        w.say(f"The five-year average share from {SUPPLY_WORDS[q.supply]} for the month is {usual}.")
    _region_table(w, repo, page, q.model_copy(update={"product": product}))
    _close(w, repo, page, product, q.region, q)
    return w.done()


def _supply_name(id: str) -> str:
    return {"production": "its own plants", "ethanol": "ethanol blended in", "imports": "imports", "receipts": "other US regions"}[id]


def _source_name(largest: Any) -> str:
    if largest.kind == "imports":                               # all of them where BARREL has no list of countries, or those that EIA's list leaves out
        return "imports from countries that EIA does not list" if "listed" in largest.name else "imports"
    return f"the {largest.name}" if largest.kind == "region" else largest.name


def _region_table(w: Writer, repo: Repo, page: Page, q: DependencyInputs) -> None:
    month = when(page.get("period"), "M")
    columns = [AssistantColumn(id="region", label="Region", kind="text"), AssistantColumn(id="receipts_share", label="From other US regions", unit="%"), AssistantColumn(id="imports_share", label="Imports", unit="%"),
               AssistantColumn(id="production_share", label="Own production", unit="%"), AssistantColumn(id="production_cover", label="Own production against demand", unit="%"),
               AssistantColumn(id="largest", label="Largest outside source", kind="text")]
    order = [r.region for r in _ranked(page, q.supply, q.least)]
    rows = []
    for region in order:
        r = page.get(f"regions[region={region}]")
        cells = [AssistantCell(text=upper(place_text(region).removeprefix("the ")))]
        cells += [AssistantCell(value=getattr(r, c.id), data_class=None if getattr(r, c.id) is None else "DERIVED", field=f"regions[region={region}].{c.id}") for c in columns[1:5]]
        rows.append(AssistantRow(id=region, cells=[*cells, AssistantCell(text=r.largest.name if r.largest else None)], to=links.screen("flows", as_of=repo.as_of, product=q.product, region=region)))
    w.table = AssistantTable(title=f"Where each region gets its {product_text(q.product)}, {month}", columns=columns, rows=rows, source=page.source())
    parts = [(p, label) for p, label in (("production_share", "Own production"), ("ethanol_share", "Ethanol"), ("imports_share", "Imports"), ("receipts_share", "From other US regions"))
             if any(getattr(page.get(f"regions[region={r}]"), p) for r in order)]
    w.charts.append(AssistantBarChart(title=f"Share of {product_text(q.product)} supply, {month}", unit="%", categories=[region_text(r) for r in order], horizontal=True, stacked=True, source=page.source(),
                                      series=[AssistantBars(id=p, name=label, values=[getattr(page.get(f"regions[region={r}]"), p) for r in order]) for p, label in parts]))


def _gulf_link(w: Writer, repo: Repo, product: str, at: date | None) -> None:
    """How much of the East Coast's receipts come up from the Gulf Coast."""
    page = read(repo, ROUTER, "/flows/corridor", product=product, origin="P3", destination="P1", at=at)
    share = page.figure(w, f"Gulf Coast to East Coast {product_text(product)}, share of East Coast supply", "share", freq="M")
    w.say(f"The Gulf Coast is the main source. It alone supplied {share} of East Coast {product_text(product)}.")


def _close(w: Writer, repo: Repo, page: Page, product: str, region: str, q: DependencyInputs) -> None:
    w.limits.append("Supply here is own production, imports and receipts from other regions. Draws from stock are left out. EIA measures pipelines, tankers, barges and rail, but not trucks.")
    w.link("Flows", "flows", product=product, region=region, at=q.at and page.get("period"), params={links.TAB: "dependence"})
    w.suggestions += [f"What happens if {region_text('P1' if region == 'US' else region)} {product_text(product)} receipts fall by 100 kb/d?", f"How much {product_text(product)} moves from the Gulf Coast to the East Coast?"]


# ---------------------------------------------------------------------------
# Trade by country
# ---------------------------------------------------------------------------
class TradeInputs(Inputs):
    product: ProductChoice
    region: MainRegion
    direction: Literal["imports", "exports"]
    at: date | None = None


def fill_trade(d: Draft) -> None:
    way = d.chosen("direction", ("imports", "exports")) or next((m for m in d.r.measures if m in {"imports", "exports"}), None) or ("imports" if d.r.has("supplier") else "exports" if d.r.has("buyer") else None)
    if way:
        d.put("direction", way, "choice" if "direction" in d.choices else "question")
    elif d.context.previous.get("direction"):
        d.put("direction", d.context.previous["direction"], "previous")
    else:
        d.put("direction", "imports", "default")
        d.assume("The question did not say which way, so this shows imports.")
    d.product(TRADED, what="Trade by country")
    d.region(MAIN_REGIONS, default="US", what="Trade by country")
    d.at()


def _without_countries(w: Writer, repo: Repo, page: Page, q: TradeInputs, said: str, into: str) -> Findings:
    """The total of one region. The countries are known for the whole country only, so the largest of those stands beside it."""
    w.lead(f"{said} BARREL cannot say which countries they {'came from' if into == 'source' else 'went to'}.")
    if q.region != "US":
        whole = read(repo, ROUTER, "/flows/trade", product=q.product, region="US", direction=q.direction, at=q.at)
        known = sorted((i for i, p in enumerate(whole.get("partners")) if p.volume.value), key=lambda i: -whole.get("partners")[i].volume.value)[:3]
        parts = [f"{place_name(p.name)} ({whole.figure(w, f'{market_text(q.product, 'US')} {q.direction}, {p.name}', f'partners[{i}].volume', period=whole.get('period'), freq='M')})" for i in known for p in [whole.get("partners")[i]]]
        if parts:
            w.say(f"For the United States as a whole, the largest {into}{'s were' if len(parts) > 1 else ' was'} {listed(parts)}.")
    w.limits += page.get("notes")
    w.link("Flows", "flows", product=q.product, region=q.region, at=q.at and page.get("period"), params={links.TAB: "trade", links.TRADE: q.direction})
    w.suggestions += [f"Where do US {product_text(q.product)} {q.direction} {'come from' if into == 'source' else 'go'}?", f"Who supplies {product_text(q.product)} to {place_text(q.region)}?"]
    return w.done()


def trade(repo: Repo, q: TradeInputs) -> Findings:
    w = Writer(repo)
    page = read(repo, ROUTER, "/flows/trade", product=q.product, region=q.region, direction=q.direction, at=q.at)
    month, late, partners = when(page.get("period"), "M"), not_yet_published(repo, "M", q.at), page.get("partners")
    name = f"{market_text(q.product, q.region)} {q.direction}"
    total = page.figure(w, name, "total", freq="M")
    lead = f"{late} " if late else ""
    if is_nil(total):
        w.lead(f"{lead}EIA reported no {name} in {month}.")
        return w.done()
    into = "source" if q.direction == "imports" else "destination"
    if not any(p.volume.value for p in partners):               # EIA has the total, and BARREL no list of countries behind it. "No imports" would be false
        return _without_countries(w, repo, page, q, f"{lead}{upper(name)} were {total} in {month}.", into)

    def fig(i: int, field: str, unit: str = "", what: str = "") -> Shown:
        return page.figure(w, f"{partners[i].name}, {what or 'volume'}", f"partners[{i}].{field}", unit, period=page.get("period"), freq="M")

    order = sorted((i for i, p in enumerate(partners) if p.volume.value), key=lambda i: -partners[i].volume.value)      # the endpoint ranks by the last 12 months
    top, others = order[0], order[1:4]
    w.lead(f"{lead}{upper(place_name(partners[top].name))} was the largest {into} of {name} in {month}: {fig(top, 'volume')}, which is {fig(top, 'share', '%', 'share')} of the total.")
    if others:
        w.say(f"Next {'were' if len(others) > 1 else 'was'} {listed([f'{place_name(partners[i].name)} ({fig(i, 'volume')})' for i in others])}. The total was {total}.")
    regions = page.get("trade_regions")
    if regions:
        i = max(range(len(regions)), key=lambda n: regions[n].share_12 or 0)
        w.say(f"Over the last 12 months, the largest trade region was {place_name(regions[i].name)}, with {page.figure(w, f'{regions[i].name}, share over 12 months', f'trade_regions[{i}].share_12', '%', period=page.get('period'), freq='M')}.")
    seasonal = page.get("total")
    if seasonal.deviation_pct is not None:
        gap = page.figure(w, f"{name}, against the five-year average", "total.deviation_pct", "%", period=page.get("period"), freq="M")
        w.say(f"The total was {'in line with' if is_nil(gap) else f'{gap.size} ' + ('above' if gap.value > 0 else 'below')} the five-year average for the month.")
    columns = [AssistantColumn(id="partner", label="Country", kind="text"), AssistantColumn(id="volume", label="Volume", unit="kb/d"), AssistantColumn(id="share", label="Share", unit="%"),
               AssistantColumn(id="average_12", label="12-month average", unit="kb/d"), AssistantColumn(id="share_12", label="12-month share", unit="%"), AssistantColumn(id="trade_region", label="Trade region", kind="text")]
    rows, shown = [], order[:10]
    for i in shown:
        p = partners[i]
        cells = [AssistantCell(text=p.name), _quantity(p.volume, f"partners[{i}].volume.value"), _plain(p.share, f"partners[{i}].share"), _quantity(p.average_12, f"partners[{i}].average_12.value"),
                 _plain(p.share_12, f"partners[{i}].share_12"), AssistantCell(text=p.trade_region)]
        rows.append(AssistantRow(id=p.id, cells=cells))
    w.table = AssistantTable(title=f"{upper(name)} by country, {month}", columns=columns, rows=rows, source=page.source())
    w.charts.append(AssistantBarChart(title=f"{upper(name)} by country, {month}", unit="kb/d", categories=[partners[i].name for i in shown[:8]], horizontal=True, source=page.source(),
                                      series=[AssistantBars(id="volume", name=month, values=[partners[i].volume.value for i in shown[:8]]),
                                              AssistantBars(id="average", name="12-month average", values=[partners[i].average_12.value for i in shown[:8]])]))
    if any(p.name in {"Eastern Canada", "Western Canada"} for p in partners):
        w.limits.append("EIA does not name the Canadian province. BARREL places trade with Canada in the east or the west by the US region that borders it.")
    w.limits.append("Trade by country is monthly. EIA publishes it about two months after the month ends.")
    w.link("Flows", "flows", product=q.product, region=q.region, at=q.at and page.get("period"), params={links.TAB: "trade", links.TRADE: q.direction})
    w.suggestions += [f"How have {name} changed over the last five years?", f"What happens if {region_text(q.region if q.region != 'US' else 'P1')} {product_text(q.product)} imports fall by 100 kb/d?"]
    return w.done()


def _quantity(x: Any, field: str) -> AssistantCell:
    return AssistantCell(value=x.value, data_class=x.data_class, ref=x.ref, field=field)


def _plain(value: float | None, field: str) -> AssistantCell:
    return AssistantCell(value=value, data_class=None if value is None else "DERIVED", field=field)


# ---------------------------------------------------------------------------
# One corridor
# ---------------------------------------------------------------------------
Mode = Literal["pipeline", "marine", "rail"]
MODE_TEXT = {"pipeline": "by pipeline", "marine": "by tanker and barge", "rail": "by rail"}


#: What moves through a pipeline for refined products.
IN_THE_LINE = ("GASOLINE", "DISTILLATE", "JET")


class CorridorInputs(Inputs):
    product: CoreProduct
    origin: Place
    destination: Place
    mode: Mode | None = None                                            # the mode that the question asks about
    at: date | None = None
    trip: bool = False                                                  # what a trip costs and how long it takes, instead of how much moved
    beside: Place | None = None                                         # a second place, for "more to the East Coast than to the Midwest"
    vary: Literal["origin", "destination"] | None = None                # the end of the movement that the second place stands for
    back: bool = False                                                  # the way back beside it, for "which way does it flow"
    full: bool = False                                                  # every fuel in the pipelines against their published capacity
    capacity: bool = False                                              # the question asks for that capacity, not for its use


def fill_corridor(d: Draft) -> None:
    r = d.r
    if r.has("full"):                                                   # the space in a pipeline is shared by every fuel, so no product is missing
        d.put("full", True)
        if r.has("line_capacity"):
            d.put("capacity", True)
        d.put("product", next((x for p in r.products if (x := PART_OF.get(p, p)) in IN_THE_LINE), "GASOLINE"), "default")
        d.put("origin", r.origin[1] if r.origin and r.origin[0] == "region" and not r.has("colonial") else "P3")
        d.put("destination", r.destination[1] if r.destination and r.destination[0] == "region" and not r.has("colonial") else "P1")
        d.covers |= {*PADDS}
        d.at()
        return
    trip = r.has("pipeline_tariff", "trip_time")
    d.product(default="GASOLINE" if trip else None, what="Movements between places")          # "what is the Colonial tariff": it hardly depends on the fuel
    ends = {"origin": r.origin, "destination": r.destination}
    if r.rivals and _side_by_side(d):
        return
    if r.has("both_ways") and len({L.padd_of(x) for x in r.regions} & {*PADDS}) == 2:
        one, two = list(dict.fromkeys(L.padd_of(x) for x in r.regions))[:2]
        d.put("origin", one)
        d.put("destination", two)
        d.put("back", True)
        d.at()
        return
    if r.has("colonial"):
        ends = {"origin": ("region", "P3"), "destination": ("region", "P1")}
        d.assume("EIA does not publish the flow of one pipeline. This covers every pipeline from the Gulf Coast to the East Coast.")
    whole = [("region", REGIONS[x].parent if x in SUBPADDS else x) for x in r.regions]
    if trip:
        d.put("trip", True)
        if r.has("pipeline_tariff", "colonial"):
            d.put("mode", "pipeline")
        to = ends["destination"] or next((x for x in whole if x[1] != "P3"), ("region", "P1"))
        if not (ends["origin"] or r.countries) and len(whole) < 2 and to[1] != "P3":        # "Plantation tariff to Greensboro": the lines on file start on the Gulf Coast
            ends = {"origin": ("region", "P3"), "destination": to}
            d.assume("The question did not say where the trip starts, so this uses the Gulf Coast.")
    if r.has("depend") and len(whole) == 2:                             # "how much does the Midwest depend on the Gulf Coast": the first one receives
        ends = {"origin": whole[1], "destination": whole[0]}
        r.origin, r.destination = ends["origin"], ends["destination"]
    if r.countries and not (r.origin and r.destination):                # "crude imports from Canada", "gasoline exports to Mexico"
        country, home = ("country", r.countries[0]), whole[0] if whole else ("region", "US")
        out = r.destination == country or r.origin != country and ("exports" in r.measures or r.has("goes_where", "buyer"))
        ends = {"origin": home, "destination": country} if out else {"origin": country, "destination": home}
        if not whole:
            d.assume("BARREL has the trade of other countries with the United States only, so this covers the trade with the whole United States.")
    elif len(whole) >= 2 and not (r.origin and r.destination) and not r.has("colonial"):
        ends = {"origin": r.origin or whole[0], "destination": r.destination or whole[1]}
        if ends["origin"] == ends["destination"]:
            ends["destination"] = next(x for x in whole if x != ends["origin"])
    buttons = [(p, upper(place_text(p).removeprefix("the "))) for p in PADDS]
    for name, end in ends.items():
        if picked := d.chosen(name, tuple(PADDS)):
            d.put(name, picked, "choice")
        elif end:
            place = REGIONS[end[1]].parent if end[1] in SUBPADDS else end[1]
            if place != end[1]:
                d.assume(f"EIA gives movements for whole regions only, so {place_text(end[1])} is read as {place_text(place)}.")
            d.put(name, place)
        elif d.context.previous.get(name):
            d.put(name, d.context.previous[name], "previous")
        else:
            other = d.values.get("origin") or (r.destination or (None, None))[1]
            d.ask(name, "Where does it start?" if name == "origin" else "Where does it go?", [b for b in buttons if b[0] != other])
    modes = [m for m in r.names.get("mode", []) if m in MODE_TEXT]
    if len(modes) == 1 and not r.has("rank", "which"):                  # "by pipeline or by barge" asks for the split
        if {d.values.get("origin"), d.values.get("destination")} <= {*PADDS, None}:
            d.put("mode", modes[0])
        else:
            d.assume("EIA does not split trade with other countries by mode, so this covers all of it.")
    d.at()


def _side_by_side(d: Draft) -> bool:
    """Two movements that share one end. False when the question names one place twice."""
    vary, places = d.r.rivals                                                                               # type: ignore[misc]
    whole = lambda end: end[1] if end[0] == "country" else L.padd_of(end[1])
    one, two = whole(places[0]), whole(places[1])
    fixed = d.r.origin if vary == "destination" else d.r.destination
    shared = whole(fixed) if fixed else d.context.region and L.padd_of(d.context.region) if {one, two} & {*PADDS} else "US"
    if one == two or not shared or shared in {one, two}:
        return False
    d.put(vary, one)
    d.put("destination" if vary == "origin" else "origin", shared, "question" if fixed else "screen")
    d.put("beside", two)
    d.put("vary", vary)
    d.covers |= {x[1] for x in places}
    d.at()
    return True


def _how_full(repo: Repo, q: CorridorInputs) -> Findings:
    """What the pipelines of a corridor carried in a month, against their published capacity. EIA does not split it by pipeline."""
    w, pages = Writer(repo), [read(repo, ROUTER, "/flows/corridor", product=p, origin=q.origin, destination=q.destination, at=q.at) for p in IN_THE_LINE]
    month, late = when(pages[0].get("period"), "M"), not_yet_published(repo, "M", q.at)
    ways = next((i for i, x in enumerate(pages[0].get("routes") or []) if x.mode == "pipeline" and x.capacity), None)
    names = place_name(q.origin), place_name(q.destination)
    parts = [p.figure(w, f"{upper(product_text(f))} from {names[0]} to {names[1]}, by pipeline", "modes[mode=pipeline].volume", freq="M") for p, f in zip(pages, IN_THE_LINE) if any(m.mode == "pipeline" and m.volume.value for m in p.get("modes"))]
    if ways is None or not parts:
        raise CannotAnswer(f"BARREL has no published capacity for the pipelines from {names[0]} to {names[1]}.", ["How much gasoline moves from the Gulf Coast to the East Coast?"])
    total = w.work(f"Products from {names[0]} to {names[1]}, by pipeline", "sum", parts, "kb/d", "Gasoline, distillate and jet fuel that moved by pipeline, added up")
    way = pages[0].get(f"routes[{ways}]")
    room = pages[0].figure(w, f"Published capacity of the pipelines from {names[0]} to {names[1]}", f"routes[{ways}].capacity.value", "kb/d", DataClass.DERIVED)
    share = w.work("Share of the published capacity that was used", "percent_of", [total, room], "%", "The volume divided by the capacity")
    fuels = {p.figure.id: product_text(f) for p, f in zip(parts, IN_THE_LINE)}
    used = (f"{late} " if late else "") + f"The pipelines from {names[0]} to {names[1]} carried {total} of gasoline, distillate and jet fuel in {month}, {share} of their published capacity of {room}."
    own = _colonial_lines(w, repo) if (q.origin, q.destination) == ("P3", "P1") else None
    if q.capacity:
        w.lead(f"The pipelines from {names[0]} to {names[1]} can carry {room} of refined products together, by published figures.")
        if own:
            w.say(f"The two main lines of Colonial make up {own} of that.")
        w.say(used)
    else:
        w.lead(used)
    w.say("That is " + listed([f"{p} of {fuels[p.figure.id]}" for p in parts]) + ".")
    w.say(f"EIA does not publish the volume of one pipeline, so this counts {listed(way.lines)} together.")
    w.say("EIA counts what crosses into the region. Barrels that leave the line before the border, such as in Alabama and Mississippi, are not in this figure, so the lines run fuller than it says.")
    w.table = AssistantTable(title=f"By pipeline from {names[0]} to {names[1]}, {month}", columns=[AssistantColumn(id="fuel", label="Product", kind="text"), AssistantColumn(id="value", label=month, unit="kb/d"), AssistantColumn(id="avg", label="Five-year average", unit="kb/d"),
                             AssistantColumn(id="yoy", label="On the year", unit="kb/d", kind="change")], rows=[AssistantRow(id=f, source=p.source(), cells=[AssistantCell(text=upper(product_text(f))), _quantity(m.volume, "modes[mode=pipeline].volume.value"),
                             _plain(m.volume.avg, "modes[mode=pipeline].volume.avg"), _plain(m.volume.yoy, "modes[mode=pipeline].volume.yoy")]) for p, f in zip(pages, IN_THE_LINE) if (m := next((m for m in p.get("modes") if m.mode == "pipeline"), None))])
    w.limits += [x for x in (way.capacity.how, way.capacity.dated and f"These capacities date from {way.capacity.dated}.") if x]
    w.link("Flows", "flows", product=q.product, region=q.destination, at=q.at and pages[0].get("period"), params={links.CORRIDOR: f"{q.origin}>{q.destination}"})
    w.suggestions += ["What if Colonial goes down for 10 days?", "What does it cost to ship diesel up Colonial?"]
    return w.done()


def _colonial_lines(w: Writer, repo: Repo) -> Shown | None:
    """What Lines 1 and 2 of Colonial can carry, by the figure that EIA published. An earlier view does not know a later figure."""
    from ..scenario import logistics

    b = logistics.book()
    x = next((x for x in b.systems["colonial"]["capacity"] if x["segment"] == "Lines 1 and 2 together" and x["unit"] == "kb/d"), None)
    if x is None or repo.as_of is not None and f"{repo.as_of:%Y-%m}" < x["as_of"]:
        return None
    for s in b.cite(x["source_ids"]):
        w.refer(f"{s['publisher']}, {s['title']}", url=s["url"])
    return w.given("Capacity of the two main lines of Colonial", float(x["value"]), "kb/d", "Published by EIA, for Line 1 and Line 2 from Houston to Greensboro", DataClass.REPORTED)


def _two_corridors(repo: Repo, q: CorridorInputs) -> Findings:
    """The larger of two movements that share one end, with the other beside it. Or both ways between two places."""
    w = Writer(repo)
    routes = [(q.origin, q.destination), (q.destination, q.origin) if q.back else (q.beside, q.destination) if q.vary == "origin" else (q.origin, q.beside)]
    pages = [read(repo, ROUTER, "/flows/corridor", product=q.product, origin=a, destination=b, at=q.at) for a, b in routes]
    if pages[0].get("period") != pages[1].get("period"):
        pages = [read(repo, ROUTER, "/flows/corridor", product=q.product, origin=a, destination=b, at=min(p.get("period") for p in pages)) for a, b in routes]
    month, late, fuel = when(pages[0].get("period"), "M"), not_yet_published(repo, "M", q.at), product_text(q.product)
    label = lambda i: f"{upper(fuel)} from {place_name(routes[i][0])} to {place_name(routes[i][1])}"
    volumes = [p.figure(w, label(i), "modes[0].volume", freq="M") for i, p in enumerate(pages)]
    own = [place_name(x) for x in ((q.destination, q.origin) if q.back else (q.origin, q.beside) if q.vary == "origin" else (q.destination, q.beside))]
    first, second = (0, 1) if (volumes[0].value or 0) >= (volumes[1].value or 0) else (1, 0)
    shared = place_name(q.destination if q.vary == "origin" else q.origin)
    way = lambda i: f"from {own[i]}" if q.vary == "origin" else f"to {own[i]}"
    lead, moved = f"{late} " if late else "", f"moved from {own[second]}" if q.back else f"reached {shared}" if q.vary == "origin" else f"moved from {shared}"
    if volumes[first].value is None:
        w.lead(f"{lead}EIA reported neither movement of {fuel} in {month}.")
    elif volumes[second].value is None:
        w.lead(f"{lead}More {fuel} {moved} {way(first)}: {volumes[first]} in {month}. EIA reported none {'the other way' if q.back else way(second)}.")
    else:
        w.lead(f"{lead}More {fuel} {moved} {way(first)} than {'the other way' if q.back else way(second)}: {volumes[first]} against {volumes[second]} in {month}.")
    for i in (first, second):
        v = pages[i].get("modes[0].volume")
        if v.deviation_pct is not None:
            gap = pages[i].figure(w, f"{label(i)}, against the five-year average", "modes[0].volume.deviation_pct", "%", period=pages[i].get("period"), freq="M")
            change = pages[i].figure(w, f"{label(i)}, change on the month", "modes[0].volume.change", "kb/d", period=pages[i].get("period"), freq="M")
            w.say(f"The volume {way(i)} is {'in line with' if is_nil(gap) else f'{gap.size} ' + ('above' if gap.value > 0 else 'below')} the five-year average for the month. It {rose(change)} from the month before.")
        high = pages[i].get("modes[0].high")
        if high and high.value is not None and high.month:
            w.say(f"The highest month {way(i)} in five years was {when(high.month, 'M')}, at {pages[i].figure(w, f'{label(i)}, highest month', 'modes[0].high.value', 'kb/d', period=high.month, freq='M')}. This is not a capacity.")
    columns = [AssistantColumn(id="route", label="Movement", kind="text"), AssistantColumn(id="value", label=month, unit="kb/d"), AssistantColumn(id="avg", label="Five-year average", unit="kb/d"), AssistantColumn(id="yoy", label="On the year", unit="kb/d", kind="change")]
    v = lambda i: pages[i].get("modes[0].volume")
    w.table = AssistantTable(title=f"{upper(fuel)}, two movements side by side", columns=columns, rows=[AssistantRow(id=f"{routes[i][0]}>{routes[i][1]}", source=pages[i].source(), cells=[
        AssistantCell(text=f"{upper(place_name(routes[i][0]).removeprefix('the '))} to {place_name(routes[i][1])}"), _quantity(v(i), "modes[0].volume.value"), _plain(v(i).avg, "modes[0].volume.avg"), _plain(v(i).yoy, "modes[0].volume.yoy")]) for i in (first, second)])
    i = first
    if season := pages[i].get("seasonal"):
        fields = ("year", "slots", "dates", "current", "previous", "avg", "min", "max", "min10", "max10", "history_years")
        w.charts.append(AssistantSeasonalChart(title=label(i), unit="kb/d", freq="M", source=pages[i].source("seasonal"), **{f: getattr(season, f) for f in fields}))
    w.limits += list(dict.fromkeys(n for p in pages for n in p.get("notes")))
    region = q.destination if q.destination in REGIONS else q.origin
    w.link("Flows", "flows", product=q.product, region=region, at=q.at and pages[0].get("period"), params={links.CORRIDOR: f"{routes[first][0]}>{routes[first][1]}"})
    w.suggestions += [f"Where does {place_text(q.destination)} get its {fuel}?" if q.vary == "origin" and q.destination in PADDS else f"Where does {region_text(q.origin)} {fuel} go?" if q.origin in PADDS else "What are the largest flows between regions?"]
    return w.done()


def corridor(repo: Repo, q: CorridorInputs) -> Findings:
    if q.beside and q.vary or q.back:
        return _two_corridors(repo, q)
    if q.full:
        return _how_full(repo, q)
    if q.trip and q.origin != q.destination:
        return _trip(repo, q)
    w = Writer(repo)
    if q.origin == q.destination:
        raise CannotAnswer("A movement needs two different places.", ["How much distillate moves from the Gulf Coast to the East Coast?"])
    page = read(repo, ROUTER, "/flows/corridor", product=q.product, origin=q.origin, destination=q.destination, at=q.at)
    month, late = when(page.get("period"), "M"), not_yet_published(repo, "M", q.at)
    names = place_name(q.origin), place_name(q.destination)
    label = f"{upper(product_text(q.product))} from {names[0]} to {names[1]}"
    volume = page.figure(w, label, "modes[0].volume", freq="M")                     # the first line is the whole movement
    whole = page.get("modes[0].volume")
    share = page.figure(w, f"{label}, share of {page.get('share_of')}", "share", freq="M") if page.get("share") else None
    tail = f", or {share} of {page.get('share_of').replace('United States', 'US')}" if share and share.value is not None else ""
    late = f"{late} " if late else ""
    one = next((m for m in page.get("modes")[1:] if m.mode == q.mode), None) if q.mode else None
    if q.mode:                                                          # the question names a mode, so that figure comes first
        part = page.figure(w, f"{label}, {MODE_TEXT[q.mode]}", f"modes[mode={q.mode}].volume", freq="M") if one and one.volume.value else None
        if part is None:
            w.lead(f"{late}EIA reported no {product_text(q.product)} moving from {names[0]} to {names[1]} {MODE_TEXT[q.mode]} in {month}.")
        else:
            of_all = w.work(f"{label}, share that went {MODE_TEXT[q.mode]}", "percent_of", [part, volume], "%", "This mode divided by all modes") if volume.value else None
            w.lead(f"{late}{part} of {product_text(q.product)} moved from {names[0]} to {names[1]} {MODE_TEXT[q.mode]} in {month}{f', which is {of_all} of everything that moved between them' if of_all else ''}.")
    if whole.value is None:
        (w.say if q.mode else w.lead)(f"{late}EIA reported no {product_text(q.product)} moving from {names[0]} to {names[1]} in {month}.")
    elif q.mode:
        w.say(f"By every mode together, {volume} moved{tail}.")
    elif is_nil(volume):
        w.lead(f"{late}Next to no {product_text(q.product)} moved from {names[0]} to {names[1]} in {month}.")
    else:
        w.lead(f"{late}{volume} of {product_text(q.product)} moved from {names[0]} to {names[1]} in {month}{tail}.")
    if q.origin not in REGIONS and q.destination in MAIN_REGIONS and whole.value:
        _share_of_imports(w, repo, q, volume, page.get("period"))
    if whole.deviation_pct is not None:
        gap = page.figure(w, f"{label}, against the five-year average", "modes[0].volume.deviation_pct", "%", period=page.get("period"), freq="M")
        change = page.figure(w, f"{label}, change on the month", "modes[0].volume.change", "kb/d", period=page.get("period"), freq="M")
        w.say(f"{'All modes together are' if q.mode else 'That is'} {'in line with' if is_nil(gap) else f'{gap.size} ' + ('above' if gap.value > 0 else 'below')} the five-year average for the month. {'They' if q.mode else 'It'} {rose(change)} from the month before.")
    split = [m for m in page.get("modes")[1:] if m.volume.value]
    if split:
        w.say("By mode: " + listed([f"{m.name.lower()} {page.figure(w, f'{label}, {m.name.lower()}', f'modes[mode={m.mode}].volume', freq='M')}" for m in split]) + ".")
    high = page.get("modes[0].high")
    if high and high.value is not None and high.month:
        w.say(f"The highest month of the last five years was {when(high.month, 'M')}, at {page.figure(w, f'{label}, highest month', 'modes[0].high.value', 'kb/d', period=high.month, freq='M')}. This is not a capacity.")
    season = page.get("seasonal")
    if season:
        fields = ("year", "slots", "dates", "current", "previous", "avg", "min", "max", "min10", "max10", "history_years")
        w.charts.append(AssistantSeasonalChart(title=label, unit="kb/d", freq="M", source=page.source("seasonal"), **{f: getattr(season, f) for f in fields}))
    columns = [AssistantColumn(id="mode", label="Mode", kind="text"), AssistantColumn(id="value", label=month, unit="kb/d"), AssistantColumn(id="avg", label="Five-year average", unit="kb/d"),
               AssistantColumn(id="yoy", label="On the year", unit="kb/d", kind="change")]
    w.table = AssistantTable(title=f"{label}, by mode", columns=columns, source=page.source(), rows=[
        AssistantRow(id=m.mode, cells=[AssistantCell(text=m.name), _quantity(m.volume, f"modes[mode={m.mode}].volume.value"), _plain(m.volume.avg, f"modes[mode={m.mode}].volume.avg"),
                                       _plain(m.volume.yoy, f"modes[mode={m.mode}].volume.yoy")]) for m in page.get("modes")])
    w.limits += list(page.get("notes"))
    region = q.destination if q.destination in REGIONS else q.origin
    w.link("Flows", "flows", product=q.product, region=region, at=q.at and page.get("period"), params={links.CORRIDOR: f"{q.origin}>{q.destination}"})
    if q.origin in PADDS and q.destination in PADDS:
        w.suggestions.append(f"What happens if {product_text(q.product)} from {place_text(q.origin)} to {place_text(q.destination)} falls by 100 kb/d?")
    elif q.destination in MAIN_REGIONS:
        w.suggestions.append(f"Where do {market_text(q.product, q.destination)} imports come from?")
    elif q.origin in MAIN_REGIONS:
        w.suggestions.append(f"Where do {market_text(q.product, q.origin)} exports go?")
    return w.done()


def _trip(repo: Repo, q: CorridorInputs) -> Findings:
    """What public sources say about the ways along a corridor: the cost, the days and the lines. The volumes are another answer."""
    w, page, trip = Writer(repo), read(repo, ROUTER, "/flows/corridor", product=q.product, origin=q.origin, destination=q.destination, at=q.at), f"{place_name(q.origin)} to {place_name(q.destination)}"
    ways = [x for x in page.get("routes") if q.mode in (None, x.mode)]
    if not any(x.cost or x.days for x in ways):
        raise CannotAnswer(f"BARREL found no public cost or travel time for {product_text(q.product)} from {trip}{f' {MODE_TEXT[q.mode]}' if q.mode else ''}.", ["What is the cheapest way to bring ULSD to New York Harbor?"])
    figure = lambda x, part, end, label: page.figure(w, f"{label} {x.name.lower()}, {trip}", f"routes[mode={x.mode}].{part}.{end}", getattr(x, part).unit, getattr(x, part).data_class)
    lead = w.lead
    span = lambda x, part, label: f" (between {figure(x, part, 'low', f'{label} at least,')} and {figure(x, part, 'high', f'{label} at most,')})" if getattr(x, part).low < getattr(x, part).high else ""
    for x in ways:
        said = [f"{verb} {figure(x, part, 'value', label)}{span(x, part, label)}"
                for part, verb, label in (("cost", "costs about", "Cost"), ("days", "takes about", "Travel time")) if getattr(x, part)]
        if said:
            lead(f"{x.name}: a typical trip from {trip} {' and '.join(said)}.")
            lead = w.say
        page.quote(w, f"routes[mode={x.mode}].about")
        for part in ("cost", "days"):
            if f := getattr(x, part):
                w.say(f"{'Cost' if part == 'cost' else 'Travel time'}, {x.name.lower()}: {f.basis[:1].lower()}{f.basis[1:]}{f', {f.dated}' if f.dated else ''}. Here is how BARREL got it.")
                page.quote(w, f"routes[mode={x.mode}].{part}.how")
                for s in f.sources[:3]:
                    w.refer(f"{s.publisher}, {s.title}", url=s.url)
    cell = lambda x, part, end: AssistantCell(value=getattr(getattr(x, part), end, None), data_class=getattr(getattr(x, part), "data_class", None), field=f"routes[mode={x.mode}].{part}.{end}" if getattr(x, part) else None)
    w.table = AssistantTable(title=f"Ways to move {product_text(q.product)} from {trip}", source=page.source("routes"), note="Tariff or freight of a typical trip. Terminal fees, losses, duty and insurance are not in it.", columns=[
        AssistantColumn(id="way", label="Way", kind="text"), AssistantColumn(id="cost", label="Cost", unit="$/bbl"), AssistantColumn(id="low", label="Low", unit="$/bbl"), AssistantColumn(id="high", label="High", unit="$/bbl"),
        AssistantColumn(id="days", label="Travel time", unit="days"), AssistantColumn(id="capacity", label="Capacity, all products", unit="kb/d")],
        rows=[AssistantRow(id=x.mode, cells=[AssistantCell(text=x.name), cell(x, "cost", "value"), cell(x, "cost", "low"), cell(x, "cost", "high"), cell(x, "days", "value"), cell(x, "capacity", "value")]) for x in ways])
    w.limits.append("A tariff does not mean that the pipeline has room for your barrels, and nobody has offered a ship at this freight. BARREL has no live freight market.")
    region = q.destination if q.destination in REGIONS else q.origin
    w.link("Flows", "flows", product=q.product, region=region, params={links.CORRIDOR: f"{q.origin}>{q.destination}", "chart": "route"})
    w.suggestions += ["What is the cheapest way to bring ULSD to New York Harbor?", "Is the ULSD arb from the Gulf Coast to New York Harbor open?"]
    return w.done()


def _share_of_imports(w: Writer, repo: Repo, q: CorridorInputs, volume: Shown, period: str) -> None:
    """One country's part of everything the region imports."""
    try:
        t = find(repo, q.product, q.destination, "imports", "M")
        total = t.figure(w, "value", t.on(period))
    except CannotAnswer:
        return
    if total.value and total.figure.period == volume.figure.period:
        w.say(f"It was {w.work(f'Share of {t.name}', 'percent_of', [volume, total], '%', f'This movement divided by all {t.name}')} of all {t.name}.")


# ---------------------------------------------------------------------------
# Where a region's product goes
# ---------------------------------------------------------------------------
class DestinationInputs(Inputs):
    product: CoreProduct
    region: Padd
    at: date | None = None


def fill_destinations(d: Draft) -> None:
    d.product(what="Movements between places")
    d.region(PADDS, what="Movements between places")
    d.at()


def destinations(repo: Repo, q: DestinationInputs) -> Findings:
    """Every place that a region sends a product to, at home and abroad, largest first."""
    w, page = Writer(repo), read(repo, ROUTER, "/flows/network", product=q.product, at=q.at)
    month, late, name = when(page.get("period"), "M"), not_yet_published(repo, "M", q.at), market_text(q.product, q.region)
    edges = sorted((e for e in page.get("edges") if e.origin == q.region and e.volume.value), key=lambda e: -e.volume.value)
    lead = f"{late} " if late else ""
    if not edges:
        w.lead(f"{lead}EIA reported no {product_text(q.product)} leaving {place_text(q.region)} in {month}.")
        return w.done()
    fig = lambda e: page.figure(w, f"{name} to {e.destination_name}", f"edges[id={e.id}].volume", freq="M")
    figures = [fig(e) for e in edges]
    total = w.work(f"{name} sent to other places", "sum", figures, "kb/d", "Every movement in this list, added up")
    share = w.work(f"{edges[0].destination_name}, share of what leaves", "percent_of", [figures[0], total], "%", "The largest movement divided by all of them")
    w.lead(f"{lead}Most {name} that leaves the region goes to {_end(edges[0])}: {figures[0]} in {month}, or {share} of the total." if (share.value or 0) >= 50 else
           f"{lead}The largest destination for {name} is {_end(edges[0])}: {figures[0]} in {month}, or {share} of what leaves the region.")
    if len(edges) > 1:
        w.say(f"Next {'come' if len(edges) > 2 else 'comes'} {listed([f'{_end(e)} ({x})' for e, x in zip(edges[1:4], figures[1:4])])}. In all, {total} left the region.")
    columns = [AssistantColumn(id="place", label="Destination", kind="text"), AssistantColumn(id="kind", label="Kind", kind="text"), AssistantColumn(id="volume", label=month, unit="kb/d"),
               AssistantColumn(id="avg", label="Five-year average", unit="kb/d"), AssistantColumn(id="yoy", label="On the year", unit="kb/d", kind="change")]
    at = lambda e, f: f"edges[id={e.id}].volume.{f}"
    w.table = AssistantTable(title=f"Where {name} goes, {month}", columns=columns, source=page.source(), rows=[AssistantRow(id=e.id, cells=[
        AssistantCell(text=e.destination_name), AssistantCell(text="US region" if e.kind == "domestic" else "Export"), _quantity(e.volume, at(e, "value")), _plain(e.volume.avg, at(e, "avg")), _plain(e.volume.yoy, at(e, "yoy"))])
        for e in edges[:12]])
    w.charts.append(AssistantBarChart(title=f"Where {name} goes, {month}", unit="kb/d", categories=[e.destination_name for e in edges[:10]], horizontal=True, source=page.source(),
                                      series=[AssistantBars(id="volume", name=month, values=[e.volume.value for e in edges[:10]])]))
    w.limits.append("This leaves out what the region uses itself, and what trucks carry across its borders.")
    w.link("Flows", "flows", product=q.product, region=q.region, at=q.at and page.get("period"))
    w.suggestions += [f"Where do {name} exports go?", f"What is {name} production compared with demand?"]
    return w.done()


def _end(e: Any) -> str:
    return place_text(e.destination) if e.destination in REGIONS else place_name(e.destination_name)


# ---------------------------------------------------------------------------
# Which movements stand out
# ---------------------------------------------------------------------------
Rank = Literal["volume", "above", "below", "gap", "change"]


class MovementInputs(Inputs):
    products: tuple[CoreProduct, ...] = tuple(CORE_PRODUCTS)
    rank: Rank = "volume"
    mode: Mode | None = None
    count: Annotated[int, Field(ge=1, le=30)] = 10
    at: date | None = None


def fill_movements(d: Draft) -> None:
    r = d.r
    said = list(dict.fromkeys(p for x in r.products if (p := PART_OF.get(x, x)) in CORE_PRODUCTS))
    if pressed := d.chosen("product", tuple(CORE_PRODUCTS)):
        d.put("products", (pressed,), "choice")
    elif said:
        d.put("products", tuple(said))
    else:
        d.put("products", tuple(CORE_PRODUCTS), "default")
        d.ask("product", "Only one product?", [(p, upper(product_text(p))) for p in CORE_PRODUCTS], required=False)
    side = {"high": "above", "low": "below"}.get(r.standing or "")
    if side or r.has("seasonal", "deviation"):
        d.put("rank", side or "gap")
    elif r.has("change") or r.direction:
        d.put("rank", "change")
    modes = [m for m in r.names.get("mode", []) if m in MODE_TEXT]
    if len(modes) == 1:
        d.put("mode", modes[0])
    if r.count:
        d.put("count", max(1, min(30, r.count)))
    d.at()


def movements(repo: Repo, q: MovementInputs) -> Findings:
    """Every movement between two regions in one month, ranked by size, by its gap to normal or by its change."""
    w = Writer(repo)
    pages = {p: read(repo, ROUTER, "/flows/network", product=p, scope="domestic", mode=q.mode or "all", at=q.at) for p in q.products}
    field = {"volume": "value", "above": "deviation", "below": "deviation", "gap": "deviation", "change": "change"}[q.rank]
    size = lambda x: getattr(x[1].volume, field)
    found = [(p, e) for p, page in pages.items() for e in page.get("edges") if e.volume.value is not None and size((p, e)) is not None and (e.volume.value or e.volume.avg)]
    known = [x for x in found if x[1].volume.deviation is not None]
    if q.rank in {"above", "below"}:
        found = [x for x in found if (size(x) > 0) == (q.rank == "above") and size(x)]
    found.sort(key=lambda x: -size(x) if q.rank in {"volume", "above"} else size(x) if q.rank == "below" else -abs(size(x)))
    if not found:
        raise CannotAnswer("No movement between regions fits that question.", ["What are the largest flows between regions?"])
    month, how = when(next(iter(pages.values())).get("period"), "M"), f" {MODE_TEXT[q.mode]}" if q.mode else ""
    name = lambda x: f"{product_text(x[0])} from {place_text(x[1].origin)} to {place_text(x[1].destination)}"
    fig = lambda x, f, label, unit="kb/d": pages[x[0]].figure(w, f"{upper(name(x))}{how}, {label}", f"edges[id={x[1].id}].volume.{f}", unit, DataClass.DERIVED, period=x[1].volume.period, freq="M")
    top = found[0]
    volume = fig(top, "value", "volume")
    if q.rank == "volume":
        w.lead(f"The largest movement between regions{how} in {month} was {name(top)}: {volume}.")
        if len(found) > 1:
            w.say(f"Next {'come' if len(found) > 2 else 'comes'} {listed([f'{name(x)} ({fig(x, 'value', 'volume')})' for x in found[1:4]])}.")
    elif q.rank == "change":
        w.lead(f"The largest change between {month} and the month before was in {name(top)}{how}: it {rose(fig(top, 'change', 'change on the month'))} to {volume}.")
        w.say(f"Next: {listed([f'{name(x)} ({fig(x, 'change', 'change on the month').signed})' for x in found[1:4]])}.")
    else:
        gap = fig(top, "deviation", "against the five-year average")
        share = fig(top, "deviation_pct", "percent from the five-year average", "%") if top[1].volume.deviation_pct is not None else None
        w.lead(f"{upper(name(top))}{how} ran furthest {'above' if gap.value > 0 else 'below'} normal in {month}: {volume}, {gap.size}{f' ({share.signed})' if share else ''} {'above' if gap.value > 0 else 'below'} the five-year average.")
        w.say(f"Next: {listed([f'{name(x)} ({fig(x, 'deviation', 'against the five-year average').signed})' for x in found[1:4]])}.")
    if known and q.rank != "volume":
        above = [fig(x, "deviation", "against the five-year average") for x in known if x[1].volume.deviation > 0]
        every = [fig(x, "deviation", "against the five-year average") for x in known]
        w.say(f"{upper(str(w.count('Movements above the five-year average', above, '', 'Movements above their average for the month')))} of {w.count('Movements with a five-year average', every, '', 'Movements with a five-year average')} movements were above their average for the month.")
    if len(pages) == 1 and not q.mode:
        next(iter(pages.values())).quote(w, "headline")
    shown = found[:q.count]
    cells = (("value", "Volume", "kb/d", "number"), ("avg", "Five-year average", "kb/d", "number"), ("deviation", "Against average", "kb/d", "change"), ("deviation_pct", "Against average", "%", "change"), ("change", "On the month", "kb/d", "change"))
    w.table = AssistantTable(title=f"Movements between regions{how}, {month}", note="A movement is ranked by barrels, because a small one can show a large percentage.", columns=[
        AssistantColumn(id="name", label="Movement", kind="text"), *(AssistantColumn(id=f, label=label, unit=unit, kind=kind) for f, label, unit, kind in cells)],                                       # type: ignore[arg-type]
        rows=[AssistantRow(id=f"{p}.{e.id}", source=pages[p].source(), to=links.screen("flows", as_of=repo.as_of, product=p, region=e.destination, at=q.at and e.volume.period, params={links.CORRIDOR: f"{e.origin}>{e.destination}"}), cells=[
            AssistantCell(text=upper(name((p, e)))), *(_plain(getattr(e.volume, f), f"edges[id={e.id}].volume.{f}") for f, *_ in cells)]) for p, e in shown])
    w.charts.append(AssistantBarChart(title=f"Movements between regions{how}, {month}" + ("" if q.rank == "volume" else ", against the month before" if q.rank == "change" else ", against the five-year average"), unit="kb/d", categories=[upper(name(x)) for x in shown],
                                      horizontal=True, diverging=q.rank != "volume", series=[AssistantBars(id="size", name={"volume": "Volume", "change": "Change on the month"}.get(q.rank, "Against average"), values=[size(x) for x in shown])]))
    first = next(iter(pages.values()))
    w.limits += list(first.get("limitations")[:3])
    w.link("Flows", "flows", product=top[0], region=top[1].destination, at=q.at and top[1].volume.period, params={links.CORRIDOR: f"{top[1].origin}>{top[1].destination}"})
    w.suggestions += ["Which region is most dependent on domestic receipts?", "Which flows between regions are furthest above normal?" if q.rank == "volume" else "What are the largest flows between regions?", "Where are the bottlenecks for gasoline?"]
    return w.done()


TOOLS = (
    Tool("movements", "Rank movements between regions", "The largest movements between regions in a month, or the ones furthest from normal, by product and mode.", "query", MovementInputs, fill_movements, movements,
         needs=("barrel.analytics.flows",), ready=_ready("/flows/network"), examples=("What are the largest flows between regions?", "Which flows between regions are furthest above normal?")),
    Tool("destinations", "Show where a region's product goes", "The regions and countries that take a product from one US region, largest first.", "query", DestinationInputs, fill_destinations, destinations,
         needs=("barrel.analytics.flows",), ready=_ready("/flows/network"), examples=("Where does Gulf Coast gasoline go?",)),
    Tool("dependency", "Rank what regions depend on", "How much of each region's supply comes from other regions, imports or its own plants.", "query", DependencyInputs, fill_dependency, dependency,
         needs=("barrel.analytics.flows",), ready=_ready("/flows/dependency"), examples=("Which region is most dependent on domestic receipts?", "Is the West Coast self-sufficient in jet fuel?")),
    Tool("trade", "Show trade by country", "The countries that supply or buy a product, with volumes and shares.", "query", TradeInputs, fill_trade, trade,
         needs=("barrel.analytics.flows",), ready=_ready("/flows/trade"), examples=("Where do East Coast gasoline imports come from?", "Who buys US crude?")),
    Tool("corridor", "Show one movement", "How much moves from one place to another, by mode, and how that compares with normal.", "series", CorridorInputs, fill_corridor, corridor,
         needs=("barrel.analytics.flows",), ready=_ready("/flows/corridor"), examples=("How much distillate moves from the Gulf Coast to the East Coast?", "How full is Colonial?", "How much crude does the US import from Canada?")),
)
