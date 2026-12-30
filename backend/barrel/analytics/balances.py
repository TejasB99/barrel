"""The supply and demand engine.

Each product's balance is a list of rows, and each row is a signed sum of EIA
series. The same definition drives the calculation, the workbook and the lineage
panel, so what the screen explains is always what the code did.

Identity (all flows in kb/d, supply positive):

    field production + refinery net production + ethanol blended + biofuel production
    + imports + net domestic receipts + adjustments + transfers
    - refinery inputs - exports - product supplied  =  net stock change

Monthly balances are complete for every PADD. Weekly balances are complete only for
the United States: EIA does not publish weekly exports, demand or inter-PADD
movements by region. For a PADD the weekly view reports what is known and derives one
combined line, the implied net outflow (demand plus exports minus net receipts).

EIA follows RBOB and CBOB only in part, in every month and week, and blending components as a
whole only in part by week. One implied line closes those balances too. A line that is solved
for is always labelled "implied".

Two rows stand beside the identity and never enter it: gross receipts and gross shipments
between PADDs. Their difference is net receipts, which does enter it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache

import numpy as np
import pandas as pd

from ..core.calendar import season_week
from ..core.taxonomy import COMPONENTS, PADDS, PRODUCTS, REGIONS, SUBPADDS, DataClass, Kind
from ..store.repo import Repo, per_dataset
from . import signal_features as F
from .definitions import average_note
from .seasonality import Spec

TOLERANCE_KB = 10.0          # EIA rounds each component to a whole thousand barrels
SUPPLY, DISPOSITION, POSITION, CONTEXT = "supply", "disposition", "position", "context"


@dataclass(frozen=True)
class Term:
    sign: int
    component: str
    product: str


@dataclass(frozen=True)
class Row:
    id: str
    label: str
    side: str                       # supply | disposition | position | context
    kind: Kind
    sign: int                       # contribution to stock change
    terms: tuple[Term, ...] = ()    # empty for rows computed from other rows
    parent: str | None = None       # row it expands from
    formula: str = ""               # shown for computed rows
    note: str = ""
    estimated: bool = False         # leans on older figures or a proxy

    @property
    def data_class(self) -> DataClass:
        if self.estimated:
            return DataClass.ESTIMATED
        single = len(self.terms) == 1 and self.terms[0].sign == 1
        return DataClass.REPORTED if single else DataClass.DERIVED


@dataclass
class Balance:
    product: str
    region: str
    freq: str
    rows: list[Row]
    values: pd.DataFrame            # index period, one column per row id, normalised units
    status: pd.DataFrame            # same shape: reported | derived | partial | incomplete | not_reported
    notes: list[str] = field(default_factory=list)

    def row(self, row_id: str) -> Row:
        return next(r for r in self.rows if r.id == row_id)

    def unit(self, row_id: str) -> str:
        return {Kind.STOCK: "MMbbl", Kind.DAYS: "days"}.get(self.row(row_id).kind, "kb/d")


def _flow(component: str, products: tuple[str, ...], label: str | None = None, **kw) -> Row:
    c = COMPONENTS[component]
    side = kw.pop("side", c.side)
    return Row(component, label or c.name, side, c.kind, kw.pop("sign", c.sign), tuple(Term(1, component, p) for p in products), note=kw.pop("note", c.note), **kw)


#: What a line of one product holds besides what its name says.
_ALSO = {("adjustments", "ETHANOL"): " Until December 2008 it also holds the output of ethanol plants."}


def _simple(product: str, components: tuple[str, ...]) -> list[Row]:
    return [_flow(c, (product,), note=COMPONENTS[c].note + _ALSO.get((c, product), "")) for c in components]


_REFINED = ("refinery_production", "biofuel_production", "imports", "net_receipts", "adjustments", "exports", "product_supplied")
_GAS = ("GASOLINE_FIN", "GASOLINE_BC")
#: Grades that EIA follows only in part. It publishes no exports, product supplied or supply adjustment for them.
GRADES = ("RBOB", "CBOB")
#: Products whose net inputs are what blenders use less what refineries make. Use alone is not known, so no days of supply can be worked out.
_NETTED = ("GASOLINE_BC", *GRADES)
#: The two sides of net receipts. They stand above it for information and carry no sign, so no barrel counts twice.
_GROSS = {"receipts": "Receipts from other PADDs", "shipments": "Shipments to other PADDs"}

#: Monthly row definitions. Order is the order on screen.
MONTHLY: dict[str, list[Row]] = {
    "CRUDE": _simple("CRUDE", ("field_production", "imports", "net_receipts", "adjustments", "transfers", "refinery_inputs", "exports", "product_supplied")),
    "GASOLINE": [
        Row("refinery_production", "Gasoline output without ethanol", SUPPLY, Kind.FLOW, +1,
            (Term(1, "refinery_production", "GASOLINE_FIN"), Term(-1, "refinery_inputs", "GASOLINE_BC"), Term(-1, "refinery_inputs", "ETHANOL")),
            note="Finished gasoline production minus the blending components and ethanol that went into it, so no barrel is counted twice."),
        Row("ethanol_blended", "Ethanol blended", SUPPLY, Kind.FLOW, +1, (Term(1, "refinery_inputs", "ETHANOL"),),
            note="Fuel ethanol blended into gasoline. It adds volume to the gasoline pool."),
        *[_flow(c, _GAS) for c in ("biofuel_production", "imports", "net_receipts", "adjustments", "exports", "product_supplied")],
    ],
    **{p: _simple(p, _REFINED) for p in ("DISTILLATE", "ULSD", "DIST_LS", "DIST_HS", "JET", "RESID", "GASOLINE_FIN", "GASOLINE_RFG", "GASOLINE_CONV")},
    "GASOLINE_BC": _simple("GASOLINE_BC", ("biofuel_production", "imports", "net_receipts", "adjustments", "refinery_inputs", "exports", "product_supplied")),
    **{p: _simple(p, ("biofuel_production", "imports", "net_receipts", "adjustments", "refinery_inputs", "exports", "product_supplied"))
       for p in ("ETHANOL", "RENEWABLE_DIESEL", "BIODIESEL", "OTHER_BIOFUELS")},
    **{p: _simple(p, ("imports", "net_receipts", "refinery_inputs")) for p in GRADES},
    "TOTAL": _simple("TOTAL", ("field_production", "refinery_production", "biofuel_production", "imports", "net_receipts", "adjustments", "transfers",
                               "refinery_inputs", "exports", "product_supplied")),
}

_WEEKLY_NOTE = "Weekly estimate from EIA's sample survey. It is less precise than the monthly figure."
WEEKLY_US: dict[str, list[Row]] = {
    **{p: _simple(p, ("refinery_production", "imports", "exports", "product_supplied")) for p in ("DISTILLATE", "JET", "RESID")},
    "GASOLINE": [
        MONTHLY["GASOLINE"][0],
        MONTHLY["GASOLINE"][1],
        _flow("imports", ("GASOLINE",)),
        _flow("adjustments", ("GASOLINE_FIN",), "Supply adjustment, finished gasoline",
              note=COMPONENTS["adjustments"].note + " Every week EIA publishes the part for finished gasoline only, from June 2010."),
        _flow("exports", ("GASOLINE",)),
        Row("product_supplied", COMPONENTS["product_supplied"].name, DISPOSITION, Kind.FLOW, -1, (Term(1, "product_supplied", "GASOLINE_FIN"),),
            note=COMPONENTS["product_supplied"].note),
    ],
    "CRUDE": _simple("CRUDE", ("field_production", "imports", "refinery_inputs", "exports")),
    "ETHANOL": _simple("ETHANOL", ("biofuel_production", "imports", "refinery_inputs", "exports")),
    "ULSD": _simple("ULSD", ("refinery_production", "imports")),
    **{p: _simple(p, ("imports", "refinery_inputs")) for p in _NETTED},
}
WEEKLY_PADD: dict[str, list[Row]] = {
    **{p: _simple(p, ("refinery_production", "imports")) for p in ("DISTILLATE", "ULSD", "JET", "RESID")},
    "GASOLINE": [MONTHLY["GASOLINE"][0], MONTHLY["GASOLINE"][1], _flow("imports", ("GASOLINE",))],
    "CRUDE": [_flow("commercial_imports", ("CRUDE",), "Imports", side=SUPPLY, sign=+1), _flow("refinery_inputs", ("CRUDE",))],
    "ETHANOL": _simple("ETHANOL", ("biofuel_production", "imports", "refinery_inputs")),
    **{p: _simple(p, ("imports", "refinery_inputs")) for p in _NETTED},
}


# ---------------------------------------------------------------------------
# The line that closes a balance where EIA leaves one out
# ---------------------------------------------------------------------------
def _implied(id_: str, label: str, side: str, note: str, formula: str = "Net stock change minus all reported supply plus all reported disposition") -> Row:
    return Row(id_, label, side, Kind.FLOW, +1 if side == SUPPLY else -1, formula=formula, note=note)


_IMPLIED_OUTFLOW = _implied("implied_outflow", "Implied net outflow", DISPOSITION,
                            "EIA does not publish weekly regional exports, demand or movements between PADDs. This line is what they must sum to: "
                            "demand plus exports minus net receipts.", "Supply shown above minus known disposition minus net stock change")
_IMPLIED_RECEIPTS = {
    "CRUDE": _implied("implied_outflow", "Implied receipts and field production", SUPPLY,
                      "Crude the region must have received from its own fields and from other regions, net of exports. EIA does not publish these weekly by region.",
                      "Refinery inputs plus net stock change minus imports"),
    **{p: _implied("implied_outflow", "Implied net receipts and adjustment", SUPPLY,
                   f"Solved for as the balancing line. It is what must have come from other regions{' and from other grades' if p in GRADES else ''}, less what was shipped and exported.",
                   "Refinery and blender net inputs plus net stock change minus imports") for p in _NETTED},
}
_IMPLIED_ADJUSTMENT = {
    "CRUDE": _implied("implied_adjustment", "Adjustment and transfers (implied)", SUPPLY,
                      "Solved for as the balancing line. It covers unaccounted-for crude and liquids blended into crude."),
    "GASOLINE": _implied("implied_adjustment", "Component adjustment (implied)", SUPPLY,
                         "Solved for as the balancing line. It is the adjustment of blending components, which EIA publishes monthly but not weekly. The part for finished gasoline is a line of its own. "
                         "Before June 2010 this line also holds that part, less exports, because EIA published neither by week."),
    "ETHANOL": _implied("implied_adjustment", "Adjustment and other use (implied)", SUPPLY,
                        "Solved for as the balancing line. EIA does not publish weekly ethanol adjustments or ethanol sold outside gasoline."),
    **{p: _implied("implied_adjustment", "Adjustment less exports (implied)", SUPPLY,
                   "Solved for as the balancing line. EIA publishes neither for this grade. Above zero, other components became this grade. Below zero, barrels were exported or became another grade.")
       for p in GRADES},
    "GASOLINE_BC": _implied("implied_adjustment", "Adjustment less exports (implied)", SUPPLY, "Solved for as the balancing line. EIA publishes both by month, but neither by week."),
}


def closing_row(product: str, region: str, freq: str) -> Row | None:
    """The line that is solved for so that the balance closes, or None where EIA publishes every line.

    With no implied line the gap is a real test of the data, and the balance shows it as its residual.
    With one, the balance closes by construction and proves nothing, and the screen says so.
    """
    if freq == "W" and (region != "US" or product == "ULSD"):
        return _IMPLIED_RECEIPTS.get(product, _IMPLIED_OUTFLOW)
    return _IMPLIED_ADJUSTMENT.get(product) if freq == "W" or product in GRADES else None


def closing_line(product: str, region: str, freq: str) -> str:
    """The id of the line that closes the balance: ``residual``, ``implied_outflow`` or ``implied_adjustment``."""
    row = closing_row(product, region, freq)
    return row.id if row else "residual"


def supported(product: str, region: str, freq: str) -> bool:
    if region in SUBPADDS:
        return False
    if freq == "M":
        return product in MONTHLY
    return product in (WEEKLY_US if region == "US" else WEEKLY_PADD)


def _line(repo: Repo, row: Row, region: str, freq: str, index: pd.DatetimeIndex) -> tuple[np.ndarray, np.ndarray]:
    """One line of the balance: the signed sum of its terms, and how complete each period is. Missing stays missing."""
    parts = np.column_stack([t.sign * repo.series(freq, t.component, t.product, region).reindex(index).to_numpy(dtype=float) for t in row.terms])
    known = ~np.isnan(parts)
    have = known.sum(axis=1)
    ever = max(int(known.any(axis=0).sum()), 1)               # terms that exist at all for this region
    whole = "reported" if row.data_class is DataClass.REPORTED else "derived"
    return np.where(have > 0, np.nansum(parts, axis=1), np.nan), np.where(have == 0, "not_reported", np.where(have < ever, "partial", whole))


def stock_series(repo: Repo, product: str, region: str, freq: str) -> pd.Series:
    """Ending stocks used in the balance. Weekly regional crude excludes the SPR."""
    if product == "CRUDE" and freq == "W" and region != "US":
        return repo.series(freq, "stocks_commercial", product, region)
    return repo.series(freq, "stocks_end", product, region)


def cover_key(product: str, region: str, freq: str) -> str:
    """Stocks that days of supply counts. Crude leaves out the Strategic Petroleum Reserve, as EIA does."""
    return f"{freq}.{'stocks_commercial' if product == 'CRUDE' else 'stocks_end'}.{product}.{region}"


def cover_demand(product: str) -> str | None:
    """The line that uses up a product. Refineries take in crude and blend ethanol. None where EIA publishes use only net of output."""
    return None if product in _NETTED else "refinery_inputs" if product in {"CRUDE", "ETHANOL"} else "product_supplied"


@lru_cache(maxsize=16)
def _calendar(days: bytes) -> pd.DatetimeIndex:
    return pd.DatetimeIndex(np.frombuffer(days, dtype="datetime64[ns]").copy(), name="period")


def calendar(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """The one copy of a list of weeks or months, for everybody who keeps figures by week or month.

    Nearly all of them share a few lists. With the table that pandas makes to find a date in it, a copy would take a quarter of each balance.
    """
    return _calendar(index.asi8.tobytes())


def compute(repo: Repo, product: str, region: str, freq: str = "M") -> Balance:
    """Build the balance for one product and region."""
    if not supported(product, region, freq):
        raise ValueError(
            f"No {'weekly' if freq == 'W' else 'monthly'} balance for {PRODUCTS[product].in_text if product in PRODUCTS else product} "
            f"in {REGIONS[region].name if region in REGIONS else region}. "
            + ("For this part of the East Coast, EIA publishes only stocks, prices and what arrives each month by tanker and barge from the Gulf Coast." if region in SUBPADDS else "BARREL balances this product by month." if supported(product, region, "M") else ""))
    rows = list((MONTHLY if freq == "M" else WEEKLY_US if region == "US" else WEEKLY_PADD)[product])
    if region == "US":
        rows = [r for r in rows if r.id != "net_receipts"]      # zero by definition for the whole country
    stocks = stock_series(repo, product, region, freq)
    if stocks.empty:
        raise LookupError(f"No inventory data for {product} in {region}.")
    index = calendar(stocks.index)
    stocks = stocks.set_axis(index)
    days = index.days_in_month.to_numpy(dtype=float) if freq == "M" else np.full(len(index), 7.0)

    gross = [_flow(c, tuple(t.product for t in r.terms), label) for r in rows if r.id == "net_receipts" for c, label in _GROSS.items()]
    lines, status = {}, {}
    for row in (*rows, *gross):
        lines[row.id], status[row.id] = _line(repo, row, region, freq, index)

    begin = stocks.shift(1)
    gap_ok = (pd.Series(index, index=index).diff().dt.days <= (32 if freq == "M" else 8)).to_numpy()
    begin[~gap_ok] = np.nan                                    # do not bridge a hole in the series
    values = pd.DataFrame({**lines, "stocks_begin": begin.to_numpy(), "stocks_end": stocks.to_numpy()}, index=index)

    supply_ids = [r.id for r in rows if r.sign > 0]
    disp_ids = [r.id for r in rows if r.sign < 0]
    values["total_supply"] = values[supply_ids].sum(axis=1, min_count=1)
    reported_change = repo.series(freq, "stock_change", product, region) if freq == "M" else pd.Series(dtype=float)
    if product == "GASOLINE" and freq == "M":
        reported_change = sum(repo.series("M", "stock_change", p, region).reindex(index) for p in _GAS)
    measured_change = (stocks - begin) * 1000.0 / days
    values["stock_change"] = reported_change.reindex(index) if len(reported_change) else measured_change

    implied = closing_row(product, region, freq)
    disposition = values[disp_ids].sum(axis=1, min_count=1)
    known = values["total_supply"] - (disposition if disp_ids else 0.0) - values["stock_change"]
    values["total_disposition"] = disposition
    if implied is None:
        values["residual"] = known
    elif implied.sign > 0:
        values[implied.id], values["total_supply"] = -known, values["total_supply"] - known
    else:
        values[implied.id], values["total_disposition"] = known, disposition + known if disp_ids else known

    cover = repo.get(cover_key(product, region, freq)).reindex(index) if product == "CRUDE" else stocks
    demand_id = cover_demand(product)
    if demand_id in values:
        demand = values[demand_id]
        if freq == "W":
            demand = demand.rolling(4, min_periods=4).mean()   # EIA's own definition for the weekly report
        values["days_supply"] = F.days(cover, demand)
    whole = _days_cover(repo, product, region, freq, cover, values)
    if whole is not None:
        values["days_cover"] = whole

    all_rows = _assemble(rows, gross, implied, values, freq, product, region, published_change=len(reported_change) > 0)
    for r in all_rows:
        if r.id not in status:
            status[r.id] = np.where(values[r.id].isna(), "not_reported", "reported" if r.data_class is DataClass.REPORTED else "derived")
    if "residual" in values:
        volume = values["residual"].abs() * days          # kb over the period
        gaps = values[[r.id for r in rows]].isna().any(axis=1)
        status["residual"] = np.where((volume > TOLERANCE_KB) & gaps, "incomplete", status["residual"])
    ids = [r.id for r in all_rows]
    return Balance(product, region, freq, all_rows, values[ids], _status_table(status, ids, index), [*_reference_note(repo), *_notes(product, region, freq)])


#: What is known about a cell of a balance, in the order of the alphabet.
_STATUS = pd.CategoricalDtype(["derived", "incomplete", "not_reported", "partial", "reported"])


def _status_table(status: dict[str, np.ndarray], ids: list[str], index: pd.DatetimeIndex) -> pd.DataFrame:
    """The status of every cell, one byte each. As texts they would take as much memory as the figures themselves, and BARREL keeps many balances."""
    words = _STATUS.categories.to_numpy(dtype=str)
    return pd.DataFrame({i: pd.Categorical.from_codes(np.searchsorted(words, status[i]), dtype=_STATUS) for i in ids}, index=index)


def _days_cover(repo: Repo, product: str, region: str, freq: str, stocks: pd.Series, values: pd.DataFrame) -> pd.Series | None:
    """Days that stocks last if everything that leaves counts: use in the region, exports, and shipments to other PADDs.

    None where EIA publishes too little to say so. Use of gasoline blending components is not known, and a PADD has no weekly exports
    or shipments of crude. Of the other products a PADD's week shows only the net outflow, so ``signal_features.cover`` adds receipts back.
    """
    if cover_demand(product) is None:
        return None
    if freq == "W":
        if not F.supported(product, region) or (product == "CRUDE" and region != "US"):
            return None
        try:
            return F.cover(repo, product, region).reindex(stocks.index)
        except LookupError:                                    # a view from before the weekly measures begin
            return None
    leaving = values["total_disposition"]
    if product == "TOTAL":
        leaving = leaving - values["refinery_inputs"]          # refineries turn this oil into products, so it does not leave the total
    return F.days(stocks, leaving + values["shipments"] if "shipments" in values else leaving)


def days_meaning(row_id: str, region: str) -> str:
    """What ``days_supply`` or ``days_cover`` counts, in one sentence. The workbook, the map and the region panel all show this text."""
    use = "domestic use" if region == "US" else "local use"
    if row_id == "days_supply":
        return f"How long stocks would last at {use} alone, with no new supply."
    return f"How long stocks would last if exports{'' if region == 'US' else ' and shipments to other regions'} went on as well as {use}, with no new supply."


def _cover_row(product: str, region: str, freq: str) -> Row:
    leaving, notes = "total disposition" if freq == "M" else "the four-week average of total disposition", []
    if region != "US" and freq == "M":
        leaving = f"({leaving} + shipments to other PADDs)"
    elif region != "US":
        leaving = f"({leaving} + receipts from other PADDs, averaged over the latest 12 published months)"
        notes.append("The implied outflow is net of receipts, so they are added back. It is an estimate, because EIA publishes them about two months late.")
    if product == "TOTAL":
        leaving = leaving.replace("total disposition", "total disposition less refinery and blender net inputs", 1)
        notes.append("Oil that refineries take in comes back as products, so it does not count as outflow.")
    if product == "CRUDE":
        notes.append("The Strategic Petroleum Reserve is not counted.")
    return Row("days_cover", "Days of cover, all outflow", POSITION, Kind.DAYS, 0, formula=f"{'Commercial' if product == 'CRUDE' else 'Ending'} stocks / {leaving}",
               note=" ".join([days_meaning("days_cover", region), *notes]), estimated=freq == "W" and F.cover_class(product, region) is DataClass.ESTIMATED)


def _assemble(rows: list[Row], gross: list[Row], implied: Row | None, values: pd.DataFrame, freq: str, product: str, region: str, published_change: bool) -> list[Row]:
    """Put computed rows around the reported ones, in workbook order."""
    period = "month" if freq == "M" else "week"
    stock_product = "Commercial crude, excluding the SPR." if product == "CRUDE" and freq == "W" and region != "US" else COMPONENTS["stocks_end"].note
    stock_component = "stocks_commercial" if product == "CRUDE" and freq == "W" and region != "US" else "stocks_end"
    out = [Row("stocks_begin", "Beginning stocks", POSITION, Kind.STOCK, 0, formula=f"Ending stocks of the previous {period}")]
    signed = [*rows, implied] if implied else rows
    supply = [r for r in signed if r.sign > 0]
    disposition = [r for r in signed if r.sign < 0]
    for r in supply:
        out += [*gross, r] if r.id == "net_receipts" else [r]
    out.append(Row("total_supply", "Total supply", SUPPLY, Kind.FLOW, 0, formula=" + ".join(r.label for r in supply)))
    out += disposition
    out.append(Row("total_disposition", "Total disposition", DISPOSITION, Kind.FLOW, 0, formula=" + ".join(r.label for r in disposition)))
    change_terms = tuple(Term(1, "stock_change", p) for p in (_GAS if product == "GASOLINE" else (product,))) if published_change else ()
    out.append(Row("stock_change", "Net stock change", POSITION, Kind.FLOW, 0, change_terms,
                   formula="" if change_terms else f"(Ending stocks minus beginning stocks) / {'days in the month' if freq == 'M' else '7 days'}", note=COMPONENTS["stock_change"].note))
    out.append(Row("stocks_end", "Ending stocks", POSITION, Kind.STOCK, 0, (Term(1, stock_component, product),), note=stock_product))
    if "days_supply" in values:
        basis = COMPONENTS[cover_demand(product)].name.lower()
        window = "the four-week average of " if freq == "W" else ""
        counted, reserve = ("Commercial stocks", " The Strategic Petroleum Reserve is not counted.") if product == "CRUDE" else ("Ending stocks", "")
        alone = " EIA publishes no weekly exports or shipments of crude by region, so they are not counted either." if product == "CRUDE" and freq == "W" and region != "US" else ""
        out.append(Row("days_supply", "Days of supply", POSITION, Kind.DAYS, 0, formula=f"{counted} / {window}{basis}",
                       note=days_meaning("days_supply", region) + reserve + alone))
    if "days_cover" in values:
        out.append(_cover_row(product, region, freq))
    if "residual" in values:
        out.append(Row("residual", "Reconciliation residual", POSITION, Kind.FLOW, 0, formula="Total supply minus total disposition minus net stock change",
                       note="Should be near zero. EIA rounds every component separately, so small values are expected."))
    return out


def _reference_note(repo: Repo) -> list[str]:
    return [f"This is BARREL's small reference set, {repo.reference_set}. EIA published these figures, but they are not current. Run refresh.ps1 to download the full data."] if repo.reference_set else []


def _notes(product: str, region: str, freq: str) -> list[str]:
    notes, implied = [], closing_row(product, region, freq)
    if PRODUCTS[product].note:
        notes.append(PRODUCTS[product].note)
    if freq == "W":
        notes.append(_WEEKLY_NOTE)
    if region == "US" and freq == "M":
        notes.append("Movements between PADDs cancel out for the country as a whole, so net receipts are not shown.")
    if product in GRADES:
        weekly = ", and no weekly movements between PADDs" if freq == "W" and region != "US" else ""
        notes.append(f"EIA publishes no exports, product supplied or supply adjustment for this grade{weekly}. They appear here as one implied line.")
    elif implied and implied.id == "implied_outflow":
        notes.append("EIA does not publish weekly regional demand, exports or movements between PADDs. They appear here as one implied line.")
    if product in _NETTED:
        notes.append("EIA publishes only these net inputs, not use alone, so days of supply cannot be worked out.")
    if implied:                                                 # last, because the balance strip shows the last note beside "Closes with an implied line"
        notes.append("This balance closes by construction because one line is implied. There is no independent residual to test.")
    return notes


# ---------------------------------------------------------------------------
# Comparison columns
# ---------------------------------------------------------------------------
def _same_season(v: pd.DataFrame, freq: str, at: pd.Timestamp, years: int) -> pd.DataFrame:
    """Every column at the same point in the season in each of the previous ``years`` years: one row a year. A blank stays blank."""
    before = v[(v.index.year < at.year) & (v.index.year >= at.year - years)]
    pos = before.index.month if freq == "M" else season_week(before.index)
    here = at.month if freq == "M" else int(season_week(pd.DatetimeIndex([at]))[0])
    same = before[pos == here]
    return same.groupby(same.index.year).mean()


def seasonal_history(s: pd.Series, freq: str, at: pd.Timestamp, years: int = 5) -> pd.Series:
    """Values for the same point in the season in each of the previous ``years`` years."""
    return _same_season(s.to_frame("value"), freq, at, years)["value"].dropna()


def series_behind(balance: Balance, row: Row) -> list[str]:
    """The published series whose definition decides what a line means. Days of supply rest on the line for demand."""
    if row.id in {"days_supply", "days_cover"}:
        row = next((r for r in balance.rows if r.id == cover_demand(balance.product)), row)
    return [f"{balance.freq}.{t.component}.{t.product}.{balance.region}" for t in row.terms]


def summarise(balance: Balance, at: pd.Timestamp | None = None, years: int = 5) -> dict[str, dict[str, float | str | None]]:
    """Current, previous, year-ago and five-year comparison for every row. ``avg_note`` says so if EIA redefined the line within those years."""
    v = balance.values
    at = pd.Timestamp(at) if at is not None else v.index[-1]
    if at not in v.index:
        raise KeyError(f"No data for {at:%Y-%m-%d}.")
    pos = v.index.get_loc(at)
    prev = v.index[pos - 1] if pos > 0 else None
    step = pd.DateOffset(years=1)
    target = at - step
    near = v.index[np.abs((v.index - target).days) <= (3 if balance.freq == "W" else 3)]
    year_ago = near[0] if len(near) else None
    history, out = _same_season(v, balance.freq, at, years), {}
    for row in balance.rows:
        s = v[row.id]
        cur = _num(s.loc[at])
        p = _num(s.loc[prev]) if prev is not None else None
        y = _num(s.loc[year_ago]) if year_ago is not None else None
        hist = history[row.id].dropna()
        enough = len(hist) >= Spec(years=years).min_years
        avg = _num(hist.mean()) if enough else None
        out[row.id] = {
            "current": cur, "previous": p, "change": _sub(cur, p), "year_ago": y, "yoy": _sub(cur, y),
            "avg": avg, "vs_avg": _sub(cur, avg), "min": _num(hist.min()) if enough else None, "max": _num(hist.max()) if enough else None,
            "history_years": int(len(hist)), "avg_note": average_note(series_behind(balance, row), at, s.first_valid_index(), years) if enough else None,
        }
    return out


def _num(x) -> float | None:
    return None if x is None or pd.isna(x) else float(x)


def _sub(a: float | None, b: float | None) -> float | None:
    return None if a is None or b is None else a - b


# ---------------------------------------------------------------------------
# Waterfalls
# ---------------------------------------------------------------------------
def period_days(freq: str, at: pd.Timestamp) -> float:
    return float(at.days_in_month) if freq == "M" else 7.0


def waterfall(balance: Balance, at: pd.Timestamp) -> list[dict]:
    """How each component moves opening stocks to closing stocks, in MMbbl over the period."""
    v, days = balance.values.loc[at], period_days(balance.freq, at)
    steps = [{"id": "stocks_begin", "label": "Beginning stocks", "value": _num(v["stocks_begin"]), "type": "total"}]
    explained = 0.0
    for row in balance.rows:
        if row.sign == 0 or pd.isna(v[row.id]):
            continue
        volume = row.sign * float(v[row.id]) * days / 1000.0
        explained += volume
        steps.append({"id": row.id, "label": row.label, "value": volume, "rate_kbd": row.sign * float(v[row.id]), "type": "step"})
    begin, end = _num(v["stocks_begin"]), _num(v["stocks_end"])
    if begin is not None and end is not None:
        gap = end - begin - explained
        if abs(gap) >= 0.0005:
            steps.append({"id": "residual", "label": "Rounding and residual", "value": gap, "rate_kbd": gap * 1000 / days, "type": "residual"})
    steps.append({"id": "stocks_end", "label": "Ending stocks", "value": end, "type": "total"})
    return steps


def attribution(balance: Balance, at: pd.Timestamp, versus: pd.Timestamp | str = "previous", years: int = 5) -> dict:
    """Arithmetic reasons the stock change differs from a reference period.

    Each contribution is the change in that component's daily rate. Rates are compared
    rather than volumes so months of different length are comparable. This is
    accounting, not causation: it says which lines moved, not why they moved.
    """
    v = balance.values
    pos = v.index.get_loc(at)
    if versus == "previous":
        if pos == 0:
            raise ValueError("There is no earlier period to compare with.")
        base, label = v.iloc[pos - 1], f"{v.index[pos - 1]:%Y-%m-%d}"
    elif versus == "year_ago":
        near = v.index[np.abs((v.index - (at - pd.DateOffset(years=1))).days) <= 3]
        if not len(near):
            raise ValueError("There is no matching period a year earlier.")
        base, label = v.loc[near[0]], f"{near[0]:%Y-%m-%d}"
    elif versus == "average":
        # Every line averages the same years. Otherwise a line with a short history would explain a change that is not there.
        need = Spec(years=years).min_years
        history = _same_season(v, balance.freq, at, years)
        history = history.loc[:, history.notna().sum() >= need].reindex(columns=v.columns)          # a line with less stays unknown
        lines = [r.id for r in balance.rows if r.sign and pd.notna(v.loc[at, r.id]) and history[r.id].notna().any()] + ["stock_change"]
        whole = history.dropna(subset=lines)
        if len(whole) < need:
            raise ValueError(f"Fewer than {need} of the last {years} years have every line of this balance, so there is no average to compare with.")
        base, label = whole.mean(), f"{years}-year average for this point in the season"
        if len(whole) < years:
            label = f"Average of {', '.join(str(int(y)) for y in whole.index)} for this point in the season"
    else:
        base, label = v.loc[pd.Timestamp(versus)], f"{pd.Timestamp(versus):%Y-%m-%d}"
    now = v.loc[at]
    items, explained = [], 0.0
    for row in balance.rows:
        if row.sign == 0:
            continue
        a, b = now[row.id], base[row.id]
        if pd.isna(a) and pd.isna(b):
            continue
        # A line that is not reported in one period contributes only what is known.
        delta = row.sign * (np.nan_to_num(a) - np.nan_to_num(b))
        explained += delta
        items.append({"id": row.id, "label": row.label, "now": _num(a), "reference": _num(b), "contribution_kbd": float(delta),
                      "incomplete": bool(pd.isna(a) != pd.isna(b))})
    total = float(now["stock_change"] - base["stock_change"])
    items.sort(key=lambda i: -abs(i["contribution_kbd"]))
    return {"at": f"{at:%Y-%m-%d}", "reference": label, "stock_change_now": _num(now["stock_change"]), "stock_change_reference": _num(base["stock_change"]),
            "difference_kbd": total, "unexplained_kbd": total - explained, "contributions": items}


@per_dataset(maxsize=144)             # 0.1 MB each on average. All balances of one view are about 130
def _cached(dataset: Repo, as_of: datetime | None, product: str, region: str, freq: str) -> Balance:
    return compute(dataset if as_of is None else dataset.view(as_of), product, region, freq)


def get_balance(repo: Repo, product: str, region: str, freq: str = "M") -> Balance:
    """Cached :func:`compute`. Treat the result as read-only."""
    return _cached(repo._base(), repo.as_of, product, region, freq)


# ---------------------------------------------------------------------------
# Detail under a row (expandable rows in the workbook)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Detail:
    id: str
    label: str
    key: str | None         # series key, or None for a computed remainder
    values: pd.Series       # same unit as the parent row
    data_class: DataClass
    note: str = ""


def detail(repo: Repo, balance: Balance, row_id: str, at: pd.Timestamp | None = None, top: int = 6) -> list[Detail]:
    """What sits underneath one balance row, where EIA publishes it. The parts add up to the row, at every date.

    Of the countries it lists those that moved most in the 12 months to ``at``, the last period if it is left out.
    """
    row, index, f, region = balance.row(row_id), balance.values.index, balance.freq, balance.region
    parent = balance.values[row_id]
    out: list[Detail] = []

    def add(id_: str, label: str, key: str | None, values: pd.Series, cls: DataClass = DataClass.REPORTED, note: str = "") -> None:
        out.append(Detail(id_, label, key, values.reindex(index) + 0.0, cls, note))                       # no "minus zero" where nothing was shipped

    def leave(rest: pd.Series, label: str, note: str, within: float) -> None:
        """A part for what the others leave open. It is zero where they add up to within EIA's rounding, and left out if they always do."""
        rest = rest.mask(rest.abs() <= within, 0.0)
        if rest.fillna(0.0).any():
            add("rest", label, None, rest, DataClass.DERIVED, note)

    if row_id in {"stocks_end", "stocks_begin"} and region in {"US", "P1"}:
        parts = ["P1A", "P1B", "P1C"] if region == "P1" else ["P1", "P2", "P3", "P4", "P5"]
        for part in parts:
            series = stock_series(repo, balance.product, part, f)
            if len(series):
                add(part, REGIONS[part].name, _stock_key(balance.product, part, f), series if row_id == "stocks_end" else series.shift(1))
        if balance.product == "CRUDE" and region == "US" and f == "W":
            spr = parent - sum(d.values for d in out)
            add("SPR", "Strategic Petroleum Reserve", None, spr, DataClass.DERIVED, "Total crude stocks minus commercial stocks in the five regions.")
        return out
    if row_id in {"receipts", "shipments", "net_receipts"} and f == "M" and region in PADDS:
        products, net = [t.product for t in row.terms], row_id == "net_receipts"
        total, rail = pd.Series(0.0, index=index), " EIA has itemised ethanol moved by rail since January 2010." if {"ETHANOL", "TOTAL"} & set(products) else ""
        for other in PADDS:
            if other == region:
                continue
            inward = _sum(repo, "move_all", products, region, other, index) if row_id != "shipments" else None
            outward = _sum(repo, "move_all", products, other, region, index) if row_id != "receipts" else None
            if inward is not None:
                add(f"from_{other}", f"Received from {REGIONS[other].name}", _single_key("move_all", products, region, other), inward,
                    DataClass.REPORTED if len(products) == 1 else DataClass.DERIVED)
                total = total.add(inward, fill_value=0.0)
            if outward is not None:
                outward = -outward if net else outward
                add(f"to_{other}", f"Shipped to {REGIONS[other].name}", _single_key("move_all", products, other, region), outward,
                    DataClass.DERIVED if net or len(products) > 1 else DataClass.REPORTED)
                total = total.add(outward, fill_value=0.0)
        leave(parent - total, "Not itemised by EIA", f"{row.label} minus the itemised movements.{rail}", 1.0)
        return out
    if row_id in {"imports", "exports"} and f == "M":
        component = "imports_from" if row_id == "imports" else "exports_to"
        products = [t.product for t in row.terms]
        found: dict[str, pd.Series] = {}
        for product in products:
            for info in repo.find(freq="M", component=component, product=product, region=region, trade=True):
                series = repo.get(info.key).reindex(index)
                found[info.partner] = series if info.partner not in found else found[info.partner].add(series, fill_value=0.0)
        recent = {name: float(np.nansum(series.loc[:at].tail(12))) for name, series in found.items()}
        leaders = [n for n in sorted(recent, key=recent.get, reverse=True) if recent[n] > 0][:top]
        for name in leaders:
            add(name, name, _single_key(component, products, region, name), found[name], DataClass.REPORTED if len(products) == 1 else DataClass.DERIVED)
        if leaders:
            shown = pd.DataFrame({n: found[n] for n in leaders}).sum(axis=1, min_count=1).fillna(0.0)
            add("rest", "All other countries", None, parent - shown, DataClass.DERIVED, "The total minus the countries listed.")
        return out
    if len(row.terms) > 1 or any(is_split(repo, t, region, f) for t in row.terms):
        alike = len({t.component for t in row.terms}) == 1        # the row above names the component, so its parts need only the product
        for t in row.terms:
            series, what = t.sign * repo.series(f, t.component, t.product, region), PRODUCTS[t.product].short
            if is_split(repo, t, region, f):
                of, makers = f", {what.lower()}" if len(row.terms) > 1 else "", {c: repo.series(f, c, t.product, region) for c in _MAKERS}
                for c, made in makers.items():
                    add(f"{c}.{t.product}", COMPONENTS[c].name + of, f"{f}.{c}.{t.product}.{region}", made)
                leave(series.reindex(index) - pd.DataFrame(makers).reindex(index).sum(axis=1), f"Not itemised by EIA{of}",
                      "The published total minus refineries and blenders. EIA has reported the two apart since January 2005 by month and June 2010 by week.", 1.5)
            elif len(series):
                name = what if alike else f"less net inputs of {what.lower()}" if t.sign < 0 else f"{COMPONENTS[t.component].name}, {what.lower()}"
                add(f"{t.component}.{t.product}", name, f"{f}.{t.component}.{t.product}.{region}", series, DataClass.REPORTED if t.sign > 0 else DataClass.DERIVED)
    return out


#: Who makes finished gasoline. EIA adds the two together in "refinery and blender net production".
_MAKERS = ("refinery_only_production", "blender_production")


def is_split(repo: Repo, term: Term, region: str, freq: str) -> bool:
    """Whether EIA publishes refineries and blenders apart for this line. It does so for gasoline."""
    return term.component == "refinery_production" and all(repo.has(f"{freq}.{c}.{term.product}.{region}") for c in _MAKERS)


def inventory_key(product: str, region: str, freq: str = "W") -> str:
    """The stock series to compare with earlier years.

    For crude that is commercial stocks everywhere. The Strategic Petroleum Reserve moves
    by policy, not by the market, so it belongs in the US accounting balance but not in a
    judgement of whether stocks are high or low.
    """
    return f"{freq}.{'stocks_commercial' if product == 'CRUDE' else 'stocks_end'}.{product}.{region}"


def _stock_key(product: str, region: str, freq: str) -> str:
    """The stock series that closes the balance. For US weekly crude it includes the reserve."""
    component = "stocks_commercial" if product == "CRUDE" and freq == "W" and region != "US" else "stocks_end"
    return f"{freq}.{component}.{product}.{region}"


def _single_key(component: str, products: list[str], region: str, partner: str) -> str | None:
    return f"M.{component}.{products[0]}.{region}.{partner}" if len(products) == 1 else None


def _sum(repo: Repo, component: str, products: list[str], region: str, partner: str, index: pd.Index) -> pd.Series | None:
    parts = [repo.series("M", component, p, region, partner).reindex(index) for p in products]
    frame = pd.concat(parts, axis=1)
    return None if frame.isna().all(axis=None) else frame.sum(axis=1, min_count=1)
