"""What the screen needs to draw its forms: every field with its limits, and the baseline flows beside them.

The fields come from the same models that check a request, so a form can never offer a value that the
engine refuses.
"""

from __future__ import annotations

import inspect
import json
from datetime import date, timedelta
from typing import Any

import numpy as np

from ..config import get_settings
from ..core.taxonomy import CORE_PRODUCTS, PADDS, PRODUCTS, REGIONS
from ..store.repo import Repo
from . import evidence as E
from .baseline import MAX_DAYS, get_baseline
from .responses import TIMING
from .reverse import QUESTIONS, TARGETS, USUAL_COVER, VALUES, ReverseQuestion
from .shocks import MAX_SHOCKS, REFINING, RESPONSE_NAMES, SHOCK_NAMES, SHOCK_TYPES, MarketResponse, P, R, Scenario, SpecTransition, UnitOutage, default_start
from .templates import next_time

AHEAD = 90                      # days of baseline behind the average flows
WORDS = {
    "ANY": "Every region", "US": "United States", "all": "All", "pipeline": "Pipeline", "marine": "Tanker and barge", "rail": "Rail", "production": "Production", "imports": "Imports",
    "receipts": "Receipts from other regions", "immediate": "At once", "linear": "Same amount each day", "gradual": "Fast, then slow", "kb/d": "kb/d", "%": "% of the baseline flow",
}


def _choice(value: str) -> dict:
    name = WORDS.get(value) or next((table[value].name for table in (REGIONS, PRODUCTS, TARGETS) if value in table), value)
    return {"id": value, "label": name}


def fields(model: type, leave_out: tuple[str, ...] = ()) -> list[dict]:
    """The inputs of a model, in order, as plain facts about each one."""
    schema, out = model.model_json_schema(), []
    for name, info in model.model_fields.items():
        if name in {"type", *leave_out}:
            continue
        spec = schema["properties"][name]
        kinds = [x for x in spec.get("anyOf", [spec]) if x.get("type") != "null"]
        kind, optional = kinds[0], len(kinds) < len(spec.get("anyOf", [spec]))
        limits = info.json_schema_extra if isinstance(info.json_schema_extra, dict) else {}
        choices = [_choice(x) for x in kind.get("enum", [])]
        if model is UnitOutage and name == "unit":
            choices = [{"id": id, "label": unit.capitalize()} for id, unit in E.UNIT_NAMES.items()]
        what = ("choice" if choices else "date" if kind.get("format") == "date" else "refinery" if name == "refinery_id" else "refineries" if name == "refinery_ids"
                else {"boolean": "switch", "number": "number", "integer": "whole number", "string": "text"}.get(kind.get("type", ""), "list"))
        default = None if info.is_required() or info.default_factory else info.default
        out.append({"name": name, "title": info.title or name.replace("_", " ").capitalize(), "about": info.description, "kind": what, "optional": optional, "default": default, "unit": limits.get("unit"),
                    "low": limits.get("low"), "high": limits.get("high"), "pct_low": limits.get("pct_low"), "pct_high": limits.get("pct_high"), "choices": choices})
    return out


def starts(base: Any) -> dict[str, date]:
    """First days that a kind of shock has by the calendar. A grade switch takes the two weeks before terminals must hold summer gasoline."""
    book = json.loads((get_settings().reference_dir / "gasoline_specs.json").read_text(encoding="utf-8"))
    month, day = (int(x) for x in book["federal"]["summer_season"]["terminals_and_everyone_upstream"]["start_mmdd"].split("-"))
    length = SpecTransition.model_fields["days"].default
    before = date(2001, month, day) - timedelta(days=length)
    return {"spec_transition": next_time(base, before.month, before.day, length)}


def options(repo: Repo) -> dict:
    """Every choice the scenario screen offers, for this dataset and point in time."""
    base = get_baseline(repo)
    reasons = {"unit_outage": None if E.has_process_model() else E.NO_MODEL,
               "cold_snap": None if E._degree_days(repo) is not None else "The weather table is not in this dataset, so BARREL cannot measure how cold changes demand. Use a demand change instead."}
    about = lambda x: " ".join(inspect.getdoc(x).split("\n\n")[0].split())
    limits = {name: f for name in ("horizon_days", "draws", "share_loss") for f in fields(Scenario) if f["name"] == name}
    return {
        "origin": f"{base.origin:%Y-%m-%d}", "first_start": f"{base.dates[1]:%Y-%m-%d}", "last_day": f"{base.dates[MAX_DAYS]:%Y-%m-%d}", "default_start": f"{default_start(base):%Y-%m-%d}",
        "starts": {kind: f"{day:%Y-%m-%d}" for kind, day in starts(base).items()},
        "horizon": limits["horizon_days"], "draws": limits["draws"], "share": limits["share_loss"], "refining": list(REFINING), "max_shocks": MAX_SHOCKS, "refineries": E.refinery_table(repo) is not None,
        "shocks": [{"type": (t := cls.model_fields["type"].default), "name": SHOCK_NAMES[t], "about": about(cls), "available": reasons.get(t) is None, "reason": reasons.get(t), "fields": fields(cls, ("id",))} for cls in SHOCK_TYPES],
        "responses": [{"type": t, "name": name, "delay": list(TIMING[t][0]), "ramp": list(TIMING[t][1]), "basis": TIMING[t][2]} for t, name in RESPONSE_NAMES.items()],
        "response_fields": fields(MarketResponse, ("id",)),
        "questions": [{"id": id, "name": k.name, "about": k.about, "target": k.target, "days": k.days, "adds": k.adds} for id, k in QUESTIONS.items()],
        "targets": [{"id": id, "name": g.name, "about": g.about, "unit": VALUES[id][2] if id in VALUES else None, "low": VALUES[id][0] if id in VALUES else None, "high": VALUES[id][1] if id in VALUES else None,
                     "default": USUAL_COVER if id == "cover" else None} for id, g in TARGETS.items()],
        "question_fields": fields(ReverseQuestion, ("question", "scenario", "overrides")),
        "utilization": {r: float(x) for r, x in base.utilization["now"].items() if np.isfinite(x)}, "flows": _flows(base), "corridors": _corridors(base), "note": f"Flows are baseline averages over the {AHEAD} days after the latest stocks.",
    }


def _flows(base: Any) -> list[dict]:
    """Baseline flows by region and product, so that a form can say what a size means."""
    average = lambda line: base.flow(line, AHEAD).mean(axis=0)
    made, crude, bought, sold, used, runs = (average(x) for x in ("refinery_production", "field_production", "imports", "exports", "product_supplied", "refinery_inputs"))
    moves = base.corridor(AHEAD).mean(axis=0)
    received, shipped, out = moves.sum(axis=0), moves.sum(axis=1), []
    for region in PADDS:
        for product in CORE_PRODUCTS:
            r, p = R[region], P[product]
            demand = float((runs if product == "CRUDE" else used)[r, p])
            stocks = float(base.stocks[0, r, p])
            out.append({"region": region, "product": product, "stocks": stocks, "production": float((crude if product == "CRUDE" else made)[r, p]), "imports": float(bought[r, p]), "exports": float(sold[r, p]),
                        "receipts": float(received[r, p]), "shipments": float(shipped[r, p]), "demand": demand, "cover": 1000 * stocks / demand if demand > 0 else None, "lowest_on_record": float(base.floor[r, p])})
    return out


def _corridors(base: Any) -> list[dict]:
    """Every movement between two regions that carries something, with the share of each mode."""
    moves, out = base.corridor(AHEAD).mean(axis=0), []
    for o, d, p in np.argwhere(moves > 0.05):
        out.append({"origin": PADDS[o], "destination": PADDS[d], "product": CORE_PRODUCTS[p], "rate": float(moves[o, d, p]), **{mode: float(100 * share[o, d, p]) for mode, share in base.modes.items()}})
    return sorted(out, key=lambda x: (x["product"], -x["rate"]))
