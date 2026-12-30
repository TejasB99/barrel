"""Sensible calls for every endpoint of the API, found in the server's own description.

``backend/tests/test_data_classes.py`` and ``tools/measure_api.py`` use them. A new GET endpoint is found by itself.
If it has a required input without a value here, the error names the input: add a few values to ``INPUTS``.

Nothing here calls an endpoint that saves a file or starts a download. A new POST endpoint is therefore called only
after somebody has named it in ``CALCULATES``.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Callable, Iterator
from urllib.parse import quote, urlencode

#: These save a file or start a download. No call is made for them.
WRITES = {
    "PUT /api/watchlist", "POST /api/data/refresh", "POST /api/prices/import", "DELETE /api/prices/imports/{id}", "POST /api/replay/decisions",
    "POST /api/replay/decisions/{decision_id}/reveal", "POST /api/scenario/saved", "PUT /api/scenario/saved/{id}", "DELETE /api/scenario/saved/{id}",
}
#: These take a body, work something out and save nothing.
CALCULATES = {
    "POST /api/assistant/ask", "POST /api/marginal/run", "POST /api/network/optimize", "POST /api/prices/arbitrage", "POST /api/refining/run", "POST /api/refining/compare",
    "POST /api/refining/economics", "POST /api/scenario/run", "POST /api/scenario/compare", "POST /api/scenario/reverse", "POST /api/specs/compatibility",
}

#: Values by the name of an input. The first one is what the screens ask for first. The dates in ``at`` and ``as_of`` fit together, place by place.
INPUTS: dict[str, tuple] = {
    "product": ("DISTILLATE", "GASOLINE", "CRUDE", "JET", "ULSD", "RESID", "ETHANOL", "RBOB", "GASOLINE_FIN", "TOTAL"),
    "region": ("US", "P1", "P3", "P2", "P5", "P4", "P1A", "P1B", "P1C"),
    "at": (None, "2026-06-30", None, "2020-04-30", "2015-09-30", "2022-06-10"),
    "as_of": (None, None, "2022-10-14", None, "2017-09-15", None),
    "date": (None, "2026-07-01", "2022-06-10"), "year": (None, 2026, 2022), "month": (None, "2026-06", "2022-06"),
    "start": (None, "2018-01-05", "2012-01-06"), "end": (None, "2024-12-27"), "since": (None, "2026-10-02"),
    "first": ("2026-04-15", "2026-01-15", "2025-08-31"), "last": ("2026-06-15", "2026-09-30", "2027-05-02"),
    "key": ("W.stocks_end.DISTILLATE.US", "W.refinery_production.JET.P3", "M.imports.CRUDE.US", "W.stocks_commercial.CRUDE.P2", "D.price_spot.WTI.Cushing, OK"),
    "keys": ("W.stocks_end.DISTILLATE.US", "W.stocks_end.GASOLINE.P1,W.stocks_end.GASOLINE.P3", "M.net_receipts.DISTILLATE.P1", "D.price_spot.WTI.Cushing, OK"),
    "ref": ("series:W.stocks_end.DISTILLATE.P1@2026-06-26", "balance:M.GASOLINE.P1.refinery_production@2026-06-30", "balance:M.DISTILLATE.US.days_supply@2026-06-30~vs_avg",
            "balance:W.DISTILLATE.P3.implied_outflow@2026-06-26~avg", "balance:M.CRUDE.US.residual@2026-06-30", "balance:W.JET.P2.days_cover@2020-04-24"),
    "row": ("stocks_end", "imports", "net_receipts", "refinery_production", "exports"),
    "origin": ("P3", "P3", "P2", "Canada", "P3"), "destination": ("P1", "P2", "P3", "P2", "Netherlands"),
    "products": (None, "DISTILLATE,GASOLINE"), "weights": (None, "inventories:50,cover:20,momentum:30"),
    "horizon": (4, 1, 8, 12), "text": (None, "hurricane"), "category": (None, "hurricane"),
}
#: Values for one endpoint, where the same name means something else.
ONLY: dict[tuple[str, str], tuple] = {
    ("/api/forecast/fan", "measure"): ("stocks", "production", "imports", "exports", "product_supplied", "refinery_inputs", "utilization"),
    ("/api/forecast/validation", "measure"): ("stocks", "production", "imports"),
    ("/api/nowcast/history", "measure"): ("stocks", "utilization"),
    ("/api/signals/anomalies/chart", "measure"): ("stocks", "production", "imports", "outflow", "cover"),
    ("/api/prices/arbitrage/tariffs", "origin"): (None, "ULSD_USGC"),
    ("/api/prices/arbitrage/tariffs", "destination"): (None, "ULSD_NYH"),
    ("/api/prices/average", "id"): ("ULSD", "CRUDE", "GASOLINE", "JET"),
}
QUESTIONS = ("Why are East Coast distillate inventories declining?", "Show me the largest seasonal inventory deviations.", "Compare Gulf Coast gasoline production with exports.",
             "What happens if East Coast receipts fall by 100 kb/d?", "Find historical periods similar to current conditions.", "How tight is Midwest gasoline?",
             "How much replacement supply is required to hold East Coast distillate stocks?", "What is the forecast for Gulf Coast jet fuel stocks?")


@dataclass(frozen=True)
class Call:
    endpoint: str                   # as in the description: "GET /api/events/{event_id}"
    path: str                       # ready to send
    body: Any = None

    def __str__(self) -> str:
        return f"{self.endpoint.split()[0]} {self.path}"


class Calls:
    """Calls for one running server. ``get`` fetches a path from it and returns the parsed answer."""

    def __init__(self, get: Callable[[str], Any]):
        self.get, self.spec, self._found = get, get("/api/openapi.json"), {}

    # -- endpoints ------------------------------------------------------------
    def endpoints(self) -> list[str]:
        """Every endpoint that reads or calculates and saves nothing."""
        return [e for e in self._all() if e.startswith("GET ") or e in CALCULATES]

    def unknown(self) -> list[str]:
        """Endpoints that may save something. Name each one in ``WRITES`` or in ``CALCULATES``."""
        return [e for e in self._all() if not e.startswith("GET ") and e not in WRITES | CALCULATES]

    def _all(self) -> list[str]:
        return [f"{method.upper()} {path}" for path, methods in self.spec["paths"].items() for method in methods]

    # -- calls ----------------------------------------------------------------
    def few(self, endpoint: str, count: int) -> list[Call]:
        """The first call that a screen makes, then calls that change every input at once, so that a few of them reach most cases."""
        out: list[Call] = []
        for i in range(count):
            call = self._call(endpoint, lambda name, values: values[i % len(values)], i)
            if call not in out:
                out.append(call)
        return out

    def varied(self, count: int, seed: int = 1) -> Iterator[Call]:
        """Calls as a team makes them over a day: every endpoint in turn, with other products, regions, dates and points in time."""
        chance, endpoints = random.Random(seed), self.endpoints()
        for i in range(count):
            as_of = None if chance.random() < 0.6 else _day(chance, date(2015, 1, 2), date(2026, 12, 18))
            at = None if chance.random() < 0.5 else _day(chance, date(2013, 1, 4), date.fromisoformat(as_of) if as_of else date(2026, 12, 18))
            fixed = {"as_of": as_of, "at": at}
            yield self._call(endpoints[i % len(endpoints)], lambda name, values: fixed[name] if name in fixed else chance.choice(values), chance.randrange(1000))

    def _call(self, endpoint: str, pick: Callable[[str, tuple], Any], i: int) -> Call:
        method, path = endpoint.split(" ", 1)
        query, address = {}, path
        for p in self.spec["paths"][path][method.lower()].get("parameters", []):
            value = pick(p["name"], self.values(path, p))
            if p["in"] == "path":
                address = address.replace("{" + p["name"] + "}", quote(str(value), safe=""))
            elif value is not None:
                query[p["name"]] = value
        bodies = self._bodies(path) if method == "POST" else (None,)
        return Call(endpoint, address + (f"?{urlencode(query)}" if query else ""), bodies[i % len(bodies)])

    # -- values ---------------------------------------------------------------
    def values(self, path: str, parameter: dict) -> tuple:
        """Values for one input: the ones named above, else what the description allows, else none for an input that may be left out."""
        name, schema, optional = parameter["name"], parameter["schema"], not parameter.get("required")
        kinds = [s for s in schema.get("anyOf", [schema]) if s.get("type") != "null"]
        if (path, name) in ONLY:
            return ONLY[path, name]
        if parameter["in"] == "path" or path.startswith("/api/prices/") and name in {"id", "ids"}:
            return self._ids(path)
        if allowed := next((s["enum"] for s in kinds if "enum" in s), None):
            usual = schema.get("default")
            return ((usual,) if optional else ()) + tuple(v for v in allowed if v != usual)
        if name in INPUTS:
            return INPUTS[name] if optional else tuple(v for v in INPUTS[name] if v is not None)
        if kinds[0].get("type") == "boolean":
            return False, True
        if kinds[0].get("type") == "integer" and isinstance(schema.get("default"), int):
            usual = schema["default"]
            return usual, kinds[0].get("minimum", 1), min(3 * usual, kinds[0].get("maximum", 3 * usual))
        if optional:
            return (None,)
        raise LookupError(f"{path} needs the input {name}. Add a few sensible values for it to INPUTS in tools/api_calls.py.")

    def _ids(self, path: str) -> tuple:
        """Ids that only the running server knows, from the list that leads to them. Cases with a full story come first."""
        lists = {
            "/api/prices/": ("/api/prices/board", "/api/prices/spreads"), "/api/autopsy/": ("/api/events/moves?limit=200", "/api/events?limit=500"),
            "/api/events/": ("/api/events?limit=500",), "/api/specs/": ("/api/specs/options",),
        }
        pages = next((v for k, v in lists.items() if path.startswith(k)), (path.split("/{")[0],))
        if pages not in self._found:
            rows = [_rows(self.get(page)) for page in pages]
            longest = max(map(len, rows), default=0)
            self._found[pages] = tuple(dict.fromkeys(r[i]["id"] for i in range(longest) for r in rows if i < len(r)))      # from each list in turn
        return self._found[pages] or ("none",)

    def _bodies(self, path: str) -> tuple:
        if path not in self._found:
            self._found[path] = self._make_bodies(path)
        return self._found[path]

    def _make_bodies(self, path: str) -> tuple:
        part, _, action = path.removeprefix("/api/").partition("/")
        if part == "assistant":
            return tuple({"question": q} for q in QUESTIONS)
        if part == "prices":
            pairs = (("ULSD_USGC", "ULSD_NYH"), ("GASOLINE_USGC", "GASOLINE_NYH"), ("GASOLINE_USGC", "GASOLINE_LA"))
            return tuple({"origin": {"series": a}, "destination": {"series": b}, "volume_bbl": 25000, **more} for more in ({}, {"date": "2022-06-10"}) for a, b in pairs)
        if part == "network":
            return tuple({"product": p, **more} for more in ({}, {"month": "2022-06"}) for p in ("DISTILLATE", "GASOLINE", "JET", "CRUDE"))
        if part == "marginal":
            return tuple({"destination": to, "grade": grade} for grade in ("ULSD", "JET") for to in ("new_york_harbor", "los_angeles", "boston"))
        if part == "refining":
            plants = self._ids("/api/refineries/{id}")
            large, small = plants[0], plants[len(plants) * 4 // 5]
            if action == "compare":
                return {}, {"region": "P1", "refinery": large, "gas": 4.5}, {"region": "P5", "types": ["simple", "complex"], "utilization_pct": 80.0}
            own = {"prices": {"CRUDE": 71.5}, "transport": 2.25} if action == "economics" else {"shift_pct": 40.0}
            return {"region": "P3"}, {"refinery": large, "running_pct": {"FCC": 0}}, {"type": "simple", "size_kbd": 150.0, **own}, {"refinery": small}, {"region": "RD_3B", "utilization_pct": 82.5}
        if path == "/api/scenario/reverse":
            return tuple({"question": q, "region": r, "product": p} for r, p in (("P1", "DISTILLATE"), ("P3", "GASOLINE")) for q in ("loss", "supply", "demand", "imports", "production"))
        if part == "specs":
            blends = ({}, {"date": "2026-07-01", "rvp": 9.0}, {"date": "2026-07-01", "type": "RBOB", "rvp": 7.4, "sulfur": 8.0})
            return tuple({"area": area, **more} for more in blends for area in self._ids("/api/specs/area/{id}")[::9])
        if part == "scenario":
            ready = [t["scenarios"][0] for t in self.get("/api/scenario/templates")["templates"] if t["available"]]
            return tuple(ready) if action == "run" else tuple({"scenarios": [a, b]} for a, b in zip(ready, ready[1:]))
        shape = next(iter(self.spec["paths"][path]["post"]["requestBody"]["content"].values()))["schema"]
        model = self.spec["components"]["schemas"].get(shape.get("$ref", "").split("/")[-1], {})
        if not model.get("examples") and model.get("required"):
            raise LookupError(f"POST {path} needs {', '.join(model['required'])}. Give its model an example, or add a body to tools/api_calls.py.")
        return tuple(model.get("examples") or ({},))


def _rows(answer: Any) -> list[dict]:
    """The first list in an answer whose items have an id, or the items of all its groups. Items marked as a case come first.

    ``columns`` describes a table, so its ids are not those of the rows.
    """
    if isinstance(answer, list):
        found = [x for x in answer if isinstance(x, dict) and "id" in x]
        return sorted(found, key=lambda x: not x.get("case"))
    if "groups" in answer:
        return [r for g in answer["groups"] for r in g["rows"]]
    return next((rows for name, v in answer.items() if name != "columns" and isinstance(v, list) and (rows := _rows(v))), [])


def _day(chance: random.Random, first: date, last: date) -> str:
    return (first + timedelta(days=chance.randrange(max((last - first).days, 1)))).isoformat()
