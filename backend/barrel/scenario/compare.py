"""Puts two to four scenarios side by side.

All of them run over the same dates and are measured on the same region and product, so every row of
the comparison means the same thing in every column. The response also holds the paths of every region
and product that changes, so the screen can switch between them without another run.
"""

from __future__ import annotations

import numpy as np

from ..core.taxonomy import PADDS, PRODUCTS, REGIONS, DataClass
from ..store.repo import Repo
from . import engine as N
from . import evidence as E
from . import results as O
from .baseline import get_baseline, model_stamp, once
from .shocks import FUEL, FUELS, Scenario, ScenarioFocus, area_name, describe

FEWEST, MOST = 2, 4
LETTERS = "ABCD"
MINOR = 0.02                    # a product with less than this share of the lost crude shares a line with the others like it

#: Rows of the table: id, label, unit, and what each value is.
ROWS = (
    ("gap", "Largest gap to baseline", "MMbbl", "number"), ("gap_date", "Date of the largest gap", "", "date"), ("gap_level", "Stocks on that date", "MMbbl", "number"),
    ("cover", "Days of supply on that date", "days", "number"), ("gap_no_response", "Largest gap with no response", "MMbbl", "number"), ("lost", "Barrels lost with no response", "MMbbl", "number"),
    ("unmet", "Unmet demand", "MMbbl", "number"), ("days_below_range", "Days below the five-year range", "days", "number"), ("recovery_date", "Back at baseline", "", "date"),
    ("last_change", "Gap when the scenario ends", "MMbbl", "number"),
)


def compare(repo: Repo, scenarios: list[Scenario], focus: ScenarioFocus | None = None) -> dict:
    """Run each scenario and line the results up."""
    if not FEWEST <= len(scenarios) <= MOST:
        raise ValueError(f"Choose {FEWEST} to {MOST} scenarios to compare. You sent {len(scenarios)}.")
    horizon = max(s.horizon_days for s in scenarios)
    columns = []
    for letter, scenario in zip(LETTERS, scenarios):
        one = scenario.model_copy(update={"horizon_days": horizon, "focus": None})
        try:                                                # each one is kept, so another region, product or partner does not repeat it
            columns.append({"letter": letter, **once(repo, "compared scenario", (one.model_dump_json(), E.has_process_model(), model_stamp()), lambda: _column(repo, one), keep=6)})
        except (ValueError, LookupError) as exc:
            if isinstance(exc, (KeyError, IndexError)):
                raise                                       # a fault in the program, not in the request
            raise type(exc)(f"{letter} ({scenario.name}): {exc.args[0] if exc.args else exc}") from exc
    region, product = (focus.region, focus.product) if focus else _pick(columns)
    base, cell = get_baseline(repo), (region, product)
    changed = [c for c in columns[0]["cells"] if any(x["cells"][c]["changed"] for x in columns) or c == cell]
    table = [{"id": id, "label": label, "unit": unit, "kind": kind, "numbers": [x["cells"][cell][id] if kind == "number" else None for x in columns], "dates": [x["cells"][cell][id] if kind == "date" else None for x in columns]}
             for id, label, unit, kind in ROWS]
    production = _production(columns)
    return {
        "focus": {"region": region, "product": product, "region_name": REGIONS[region].name, "product_name": PRODUCTS[product].name},
        "origin": O.day_text(base.origin), "dates": [O.day_text(d) for d in base.dates[: horizon + 1]],
        "baseline": [{"region": r, "product": p, "values": columns[0]["levels"][r, p]} for r, p in changed],
        "scenarios": [{"letter": x["letter"], "name": x["name"], "shocks": x["shocks"], "headline": _headline(x, region, product), "window": x["window"], "responses": x["responses"], "scenario": x["scenario"],
                       "cells": [x["cells"][c] for c in changed], "paths": [{"region": r, "product": p, **x["paths"][r, p]} for r, p in changed], "closes": x["closes"], "largest_error": x["largest_error"], "warnings": x["warnings"]}
                      for x in columns],
        "table": table, "production": production, "sentences": _sentences(columns, region, product, production),
        "note": f"All scenarios run to {E.plain_date(base.dates[horizon])} from the same baseline, so their numbers can be compared directly.", "data_class": DataClass.SCENARIO.value,
    }


def _column(repo: Repo, scenario: Scenario) -> dict:
    """Everything the comparison needs from the central case of one run. The run itself is dropped, because it is large."""
    run = N.central(repo, scenario)
    views = O.views(repo, run)
    spans = O.periods(run)[0]
    return {
        "name": run.scenario.name, "scenario": run.scenario.model_dump(mode="json"), "shocks": [describe(s) for s in run.shocks if s.enabled],
        "window": {k: spans[k] for k in ("start", "end", "days")} if run.shocked else None, "responses": sum(r.enabled for r in run.responses),
        "cells": {c: O.cell_numbers(run, v) for c, v in views.items()}, "levels": {c: O.rounded(v.level) for c, v in views.items()},
        "paths": {c: {"scenario": O.rounded(v.level + v.gap), "no_response": O.rounded(v.level + v.quiet)} for c, v in views.items()},
        "production": O.production_effects(run, O.shock_moves(run)), "closes": run.accounting.closes, "largest_error": run.accounting.stocks_mmbbl, "warnings": run.ctx.warnings,
    }


def _pick(columns: list[dict]) -> tuple[str, str]:
    """The fuel with the largest shortfall in any of the scenarios, before responses."""
    return max(((r, p) for r in PADDS for p in FUELS), key=lambda c: (-min(x["cells"][c]["gap_no_response"] for x in columns), max(abs(x["cells"][c]["gap"]) for x in columns)))


def _headline(x: dict, region: str, product: str) -> str:
    n = x["cells"][region, product]
    if abs(n["gap"]) < 0.005:
        return f"{area_name(region)} {FUEL[product]} stocks stay at baseline."
    return f"{area_name(region)} {FUEL[product]} stocks reach {O.volume(n['gap_level'])}, {O.volume(n['gap'])} {'below' if n['gap'] < 0 else 'above'} baseline."


def _production(columns: list[dict]) -> list[dict]:
    """Barrels that refineries do not make in each scenario, by product. A negative number means that they make more."""
    totals: dict[str, list[float]] = {}
    if not any(x["production"] for x in columns):
        return []
    for i, x in enumerate(columns):
        for entry in x["production"]:
            for product, amount in [("CRUDE", entry["crude"]), *((r["product"], r["volume"]) for r in entry["rows"])]:
                totals.setdefault(product, [0.0] * len(columns))[i] += amount
    first, size = ["CRUDE", *(E.YIELD_OF[p] for p in FUELS)], lambda p: max(map(abs, totals[p]))
    small = [p for p in totals if p not in first and size(p) < MINOR * size("CRUDE")]
    if len(small) > 1:                                      # one line for the many that hardly count, so that the lines still add up
        totals["OTHERS"] = [sum(totals[p][i] for p in small) for i in range(len(columns))]
        totals = {p: v for p, v in totals.items() if p not in small}
    last = {"OTHERS": 1, "PROCESSING_GAIN": 2}
    order = sorted((p for p in totals if size(p) > 0.0005), key=lambda p: (first.index(p) if p in first else len(first) + last.get(p, 0), -size(p)))
    names = {"CRUDE": "Crude not refined", "OTHERS": "Other products"}
    return [{"product": p, "name": names.get(p) or E.product_name(p), "unit": "MMbbl", "values": totals[p]} for p in order]


def _sentences(columns: list[dict], region: str, product: str, production: list[dict]) -> list[str]:
    """The main differences, in words."""
    name, out = f"{area_name(region)} {FUEL[product]} stocks", []
    gaps = [x["cells"][region, product]["gap"] for x in columns]
    low, high = int(np.argmin(gaps)), int(np.argmax(gaps))
    side = lambda g: f"{O.volume(g)} {'below' if g < 0 else 'above'} baseline"
    if gaps[high] - gaps[low] < 0.005:
        out.append(f"All of these scenarios have the same effect on {name}.")
    elif len(columns) == 2:
        there = "stay at it" if abs(gaps[high]) < O.TINY else f"{'fall' if gaps[high] < 0 else 'rise'} {O.volume(gaps[high])} {'below' if gaps[high] < 0 else 'above'} it"
        out.append(f"{name} fall further in {columns[low]['letter']}: {side(gaps[low])}. In {columns[high]['letter']} they {there}." if gaps[low] <= -O.TINY else
                   f"{name} rise further in {columns[high]['letter']}: {side(gaps[high])}. In {columns[low]['letter']} they {'stay at it' if gaps[low] < O.TINY else f'rise {O.volume(gaps[low])} above it'}.")
    else:
        out.append(f"{name} fall furthest in {columns[low]['letter']}: {side(gaps[low])}. They hold up best in {columns[high]['letter']}: {side(gaps[high])}.")
    rows = {r["product"]: r["values"] for r in production}
    lost = {fuel: rows[E.YIELD_OF[fuel]] for fuel in FUELS if E.YIELD_OF[fuel] in rows}
    if any(max(v) - min(v) >= 0.01 for v in lost.values()):
        idle = []
        for i, x in enumerate(columns):
            parts = [f"{O.volume(v[i])} {'less' if v[i] > 0 else 'more'} {FUEL[fuel]}" for fuel, v in lost.items() if abs(v[i]) > 0.005]
            if parts:
                out.append(f"In {x['letter']}, refineries make {O.listed(parts)}.")
            else:
                idle.append(x["letter"])
        if idle:
            out.append(f"In {O.listed(idle)}, they lose nothing.")
    return out
