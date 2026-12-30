"""Every figure says what it is: reported, derived, estimated, forecast, scenario or unavailable.

The test finds the endpoints in the server's own description, so a new one is checked without a change here. It calls each
one with a few sensible inputs (``tools/api_calls.py``) and looks at every decimal number in the answer. A whole number is
a count, a year or a position, so it needs no class.

The answer names the class on the object that holds the number or on one around it. The nearest one counts:

* ``data_class`` holds for the whole object. A change, an average, a range or a rank beside a value is worked out from it;
* ``other_classes``, or a field such as ``units_class``, names a field of another class, in this object or below it;
* a list of ``columns`` with an ``id`` and a ``data_class`` holds for the rows beside it.
"""

from __future__ import annotations

import csv
import io
import json
import re
import sys
from collections import defaultdict
from typing import Any, Iterator

import pytest
from fastapi.testclient import TestClient

from barrel.api.main import create_app
from barrel.config import PROJECT_ROOT
from barrel.core.taxonomy import DataClass

sys.path.insert(0, str(PROJECT_ROOT / "tools"))
api_calls = pytest.importorskip("api_calls", reason="This copy came without the developer's tools.")

CLASSES = {c.value for c in DataClass}
#: Decimal numbers that are not figures of the market. Keep this list short.
NOT_A_FIGURE = {
    "lat": "a place on the map", "lon": "a place on the map", "centroid": "a place on the map", "coordinates": "a place on the map",
    "megabytes": "the size of a file", "seconds": "how long a step took", "usual_seconds": "how long a step takes", "solve_ms": "how long the solver took",
    "weight": "the recipe of a spread, such as two barrels of gasoline for each barrel of diesel",
}
#: Parts of an answer that repeat the question, so that the reader can ask it again.
REPEATS_THE_QUESTION = {("POST /api/assistant/ask", "body"), ("POST /api/assistant/ask", "inputs")}


#: Endpoints that have nothing to answer on a new computer. Keep this list short, and say why.
NOTHING_YET = {"GET /api/scenario/saved/{id}": "nobody has saved a scenario"}


@pytest.fixture(scope="module")
def asked() -> list[tuple]:
    """Two calls to every endpoint that saves nothing: the one a screen makes first, and one with other inputs.

    The assistant writes about every kind of figure, so it gets all its questions.
    """
    client = TestClient(create_app(), raise_server_exceptions=False)
    calls, out = api_calls.Calls(lambda path: client.get(path).json()), []
    assert not calls.unknown(), "Say in tools/api_calls.py whether these endpoints save something (WRITES) or only work something out (CALCULATES)"
    for endpoint in calls.endpoints():
        for call in calls.few(endpoint, len(api_calls.QUESTIONS) if endpoint == "POST /api/assistant/ask" else 2):
            answer = client.request(endpoint.split()[0], call.path, json=call.body)
            assert answer.status_code < 500, f"{call} failed: {answer.text[:300]}"
            out.append((call, answer))
    return out


@pytest.fixture(scope="module")
def answers(asked) -> list[tuple]:
    return [(call, r) for call, r in asked if r.status_code == 200]


def class_of(around: list[tuple[dict, int]], path: list[str]) -> str | None:
    """The class that an answer gives to a number. ``around`` holds the objects around it with their depth in ``path``."""
    for thing, depth in reversed(around):
        columns = {c["id"]: c.get("data_class") for c in thing.get("columns") or [] if isinstance(c, dict) and "id" in c}
        for name in reversed(path[depth:]):
            if found := (thing.get("other_classes") or {}).get(name) or thing.get(f"{name}_class") or columns.get(name):
                return found
        if found := thing.get("data_class") or thing.get("class"):
            return found
    return None


def figures(x: Any, endpoint: str = "", around: list | None = None, path: list | None = None) -> Iterator[tuple[str, str | None]]:
    """(path of the field, its class) for every decimal number. A list of numbers has one class, so it comes once."""
    around, path = around or [], path or []
    if isinstance(x, dict):
        for name, value in x.items():
            if name not in NOT_A_FIGURE and (endpoint, name) not in REPEATS_THE_QUESTION:
                yield from figures(value, endpoint, [*around, (x, len(path))], [*path, name])
    elif isinstance(x, list):
        if any(isinstance(v, float) for v in x):
            yield ".".join(path), class_of(around, path)
        for v in x:
            if isinstance(v, (dict, list)):
                yield from figures(v, endpoint, around, path)
    elif isinstance(x, float):
        yield ".".join(path), class_of(around, path)


def in_json(answers: list[tuple]) -> Iterator[tuple[Any, Any]]:
    return ((call, r.json()) for call, r in answers if r.headers["content-type"].startswith("application/json"))


@pytest.mark.data
def test_no_endpoint_refuses_all_its_calls(asked):
    """An endpoint that only ever says no shows no figure, so the tests below would pass without a look at it."""
    answered = {call.endpoint for call, r in asked if r.status_code == 200}
    refused = {call.endpoint: f"{call}: {r.text[:200]}" for call, r in asked if call.endpoint not in answered and call.endpoint not in NOTHING_YET}
    assert not refused, "Give tools/api_calls.py inputs that these endpoints accept"


@pytest.mark.data
def test_every_figure_has_a_class(answers):
    missing, wrong = defaultdict(set), set()
    for call, body in in_json(answers):
        for path, cls in figures(body, call.endpoint):
            path = re.sub(r"\b\d{4}\b", "YEAR", path)
            if cls is None:
                missing[call.endpoint].add(path)
            elif cls not in CLASSES:
                wrong.add((call.endpoint, path, cls))
    assert not wrong, "These are not data classes"
    assert not missing, "These figures do not say whether they are reported, derived, estimated, forecast or a scenario:\n" + "\n".join(
        f"  {endpoint}: {', '.join(sorted(paths))}" for endpoint, paths in sorted(missing.items()))


def test_a_figure_that_no_sample_shows_has_a_class_too():
    """Some figures appear only later: revisions after the next report, or the score of a decision. The models already name their fields."""
    spec, missing = create_app().openapi(), set()
    models = spec["components"]["schemas"]

    def has_class(around: list[tuple[dict, int]], path: list[str]) -> bool:
        return any({"data_class", "class", "columns"} & set(fields) or any(name in (fields.get("other_classes", {}).get("default") or {}) or f"{name}_class" in fields for name in path[depth:])
                   for fields, depth in around)

    def walk(x: dict, endpoint: str, around: list, path: list, inside: frozenset) -> None:
        if "$ref" in x:
            name = x["$ref"].rsplit("/", 1)[1]
            return None if name in inside else walk(models[name], endpoint, around, path, inside | {name})
        if x.get("type") == "number" and not has_class(around, path):
            missing.add(f"{endpoint}: {'.'.join(path)}")
        for part in (*x.get("anyOf", ()), x.get("items"), x.get("additionalProperties")):
            if isinstance(part, dict):
                walk(part, endpoint, around, path, inside)
        for name, field in x.get("properties", {}).items():
            if name not in NOT_A_FIGURE:
                walk(field, endpoint, [*around, (x["properties"], len(path))], [*path, name], inside)

    for path, methods in spec["paths"].items():
        for method, about in methods.items():
            answer = about["responses"].get("200", {}).get("content", {}).get("application/json", {}).get("schema") or {}
            walk(answer, f"{method.upper()} {path}", [], [], frozenset())
    assert not missing, "Give the models of these figures a data_class:\n" + "\n".join(sorted(missing))


def test_a_number_takes_the_nearest_class():
    answer = {"data_class": "DERIVED", "columns": [{"id": "price", "data_class": "REPORTED"}], "rows": [{"price": 2.5, "margin": 0.5}],
              "path": {"other_classes": {"actual": "REPORTED", "normal": "DERIVED"}, "data_class": "FORECAST", "actual": 1.0, "low": [0.5, 0.7], "normal": {"P1": 0.6}}, "days": 2.5, "days_class": "SCENARIO"}
    assert dict(figures(answer)) == {"rows.price": "REPORTED", "rows.margin": "DERIVED", "path.actual": "REPORTED", "path.low": "FORECAST", "path.normal.P1": "DERIVED", "days": "SCENARIO"}
    assert dict(figures({"rows": [{"value": 1.5, "unit": "kb/d", "count": 3, "lat": 29.7}]})) == {"rows.value": None}


def test_other_classes_name_fields_that_exist():
    """A slip in a name would leave the field under the class of the object, and nobody would notice."""
    models = create_app().openapi()["components"]["schemas"]

    def below(name: str, seen: set) -> set:
        if name in seen:
            return set()
        seen.add(name)
        inside = re.findall(r'"#/components/schemas/(\w+)"', json.dumps(models[name]))
        return set(models[name].get("properties", {})).union(*(below(n, seen) for n in inside))

    for name, model in models.items():
        named = (model.get("properties", {}).get("other_classes") or {}).get("default") or {}
        assert set(named) <= below(name, set()), f"{name} has no field {', '.join(set(named) - below(name, set()))}"


@pytest.mark.data
def test_a_reported_figure_is_the_one_that_its_source_published(answers):
    """The label is a promise. The lineage goes back to the published series, so it must say the same class and the same number."""
    client, seen = TestClient(create_app()), {}

    def collect(x: Any, call: Any, around: list, path: list) -> None:
        if isinstance(x, dict):
            around = [*around, (x, len(path))]
            if isinstance(x.get("value"), float) and str(x.get("ref") or "").startswith(("series:", "balance:")):
                seen.setdefault((call.endpoint, x["ref"]), (x, class_of(around, [*path, "value"]), call))
            for name, v in x.items():
                collect(v, call, around, [*path, name])
        elif isinstance(x, list):
            for v in x:
                collect(v, call, around, path)

    for call, body in in_json(answers):
        if "as_of" not in call.path:
            collect(body, call, [], [])
    few = defaultdict(list)
    for (endpoint, ref), found in seen.items():
        few[endpoint].append((ref, *found))
    wrong = []
    for rows in few.values():
        for ref, figure, cls, call in rows[:: max(1, len(rows) // 8)]:
            source = client.get("/api/lineage", params={"ref": ref}).json()
            if source["class"] != cls and (source["class"], cls) != ("REPORTED", "ESTIMATED"):              # a regional figure that stands in for one plant is an estimate there
                wrong.append(f"{call} calls {ref} {cls}, and its lineage calls it {source['class']}")
            elif source["unit"] == figure.get("unit") and abs(source["value"]) != pytest.approx(abs(figure["value"]), rel=1e-3, abs=0.02):        # a flow drawn the other way changes its sign
                wrong.append(f"{call} shows {figure['value']} for {ref}, and its lineage {source['value']}")
    assert len(few) > 15 and not wrong, "\n".join(wrong)


@pytest.mark.data
def test_a_scenario_never_looks_like_a_report(answers):
    """The result of a scenario, the path without it and earlier years stand side by side. Each one keeps its own class."""
    bodies = [body for call, body in in_json(answers) if call.endpoint == "POST /api/scenario/run"]
    assert bodies
    for body in bodies:
        found = dict(figures(body))
        for path in ("paths.scenario", "paths.no_response", "paths.change", "cells.gap", "balances.rows.scenario"):
            assert found[path] == "SCENARIO", path
        for path in ("paths.baseline", "cells.gap_baseline", "balances.rows.baseline"):
            assert found[path] == "FORECAST", path
        assert found["paths.normal"] == "DERIVED"
        assert not [path for path, cls in found.items() if cls == "REPORTED" and not path.startswith("assumptions.")]
    outages = [dict(figures(body)) for call, body in in_json(answers) if call.endpoint == "POST /api/refining/run" and "running_pct" in call.body]
    assert outages
    for found in outages:
        assert found["products.kbd"] == found["balance.crude_kbd"] == "SCENARIO" and found["products.base_kbd"] == found["base_balance.crude_kbd"] == "ESTIMATED"
    for endpoint in ("POST /api/marginal/run", "POST /api/network/optimize", "POST /api/prices/arbitrage"):
        for call, body in in_json(answers):
            if call.endpoint == endpoint:
                assert body["data_class"] == "SCENARIO", call


@pytest.mark.data
def test_every_line_of_a_csv_file_names_its_class(answers):
    files = [(call, r.content.decode("utf-8-sig")) for call, r in answers if r.headers["content-type"].startswith("text/csv")]
    assert files
    for call, text in files:
        rows = list(csv.reader(io.StringIO(text)))
        top = next(i for i, row in enumerate(rows) if "Classification" in row)
        at = rows[top].index("Classification")
        assert len(rows) > top + 1 and all(row[at] in CLASSES for row in rows[top + 1:] if row), call
