"""Reads other parts of BARREL through their own endpoints.

A tool that reports a forecast or a tightness score does not work it out again. It asks the
endpoint that owns the number, inside this process and with no network call, and it records the
field each figure came from. So a figure in an answer cannot differ from the same figure on its
screen. Each part is loaded when a tool runs, so a part that is missing or broken only takes away
the tools that need it.
"""

from __future__ import annotations

import importlib
import inspect
import re
from dataclasses import dataclass
from enum import Enum
from typing import Annotated, Any, Callable, get_args, get_origin, get_type_hints
from urllib.parse import quote, urlencode

from fastapi import Request, Response
from fastapi.params import Depends
from pydantic import BaseModel, TypeAdapter
from pydantic.fields import FieldInfo

from ..core.taxonomy import DataClass
from ..store.repo import Repo
from . import links
from .answer import AssistantSource, CannotAnswer, Shown, Writer

ROUTERS = "barrel.api.routers"
_STEP = re.compile(r"\.?([A-Za-z_][A-Za-z0-9_]*)|\[([^\]]+)\]")


# ---------------------------------------------------------------------------
# Finding a value inside a response
# ---------------------------------------------------------------------------
class NotThere(LookupError):
    """An answer has no such field or item. A tool that did not expect this has a bug, so the message is for the log, not for the user."""


def pick(data: Any, field: str) -> Any:
    """The value at a field path, in JSON or in the model behind it.

    ``stats.value`` goes into an object. ``[0]`` and ``[-1]`` count along a list. ``cells[region=P1,product=JET]``
    takes the first item of a list that matches.
    """
    end = 0
    for m in _STEP.finditer(field):
        if m.start() != end:
            break
        data, end = _child(data, m[1]) if m[1] else _item(data, m[2]), m.end()
    if end != len(field):
        raise NotThere(f"{field} is not a field path.")
    return data


def class_at(data: Any, field: str | None) -> DataClass | None:
    """The class that an answer gives to one of its fields: on the field itself, or on the nearest object around it."""
    around, names = [data], []
    for m in _STEP.finditer(field or ""):
        names.append(m[1] or "")
        around.append(_child(around[-1], m[1]) if m[1] else _item(around[-1], m[2]))
    for depth in range(len(around) - 1, -1, -1):
        thing = around[depth]
        for name in reversed([n for n in names[depth:] if n]):
            if found := (getattr(thing, "other_classes", None) or {}).get(name) or getattr(thing, f"{name}_class", None):
                return found
        if found := getattr(thing, "data_class", None):
            return found
    return None


def _child(data: Any, name: str) -> Any:
    if isinstance(data, dict):
        if name not in data:
            raise NotThere(f"There is no field called {name}.")
        return data[name]
    if not isinstance(data, BaseModel) or name not in type(data).model_fields:
        raise NotThere(f"There is no field called {name}.")
    return getattr(data, name)


def _item(data: Any, which: str) -> Any:
    if "=" not in which:
        try:
            return data[int(which)]
        except (IndexError, ValueError) as e:
            raise NotThere(f"There is no item {which}.") from e
    wanted = [pair.split("=", 1) for pair in which.split(",")]
    for item in data:
        if all(_text(_child(item, k)) == v for k, v in wanted):
            return item
    raise NotThere(f"Nothing matches {which}.")


def _text(value: Any) -> str:
    return str(value.value if isinstance(value, Enum) else value)


# ---------------------------------------------------------------------------
# Calling an endpoint
# ---------------------------------------------------------------------------
def _route(router: str, path: str, method: str) -> Any:
    """The route as its router declares it: the function to call, and the model it answers with."""
    module = importlib.import_module(f"{ROUTERS}.{router}")
    return next((r for r in module.router.routes if getattr(r, "path", None) == path and method in getattr(r, "methods", ())), None)


def offered(router: str, path: str, method: str = "GET") -> bool:
    """Is this part of BARREL installed and working?"""
    try:
        return _route(router, path, method) is not None
    except Exception:  # a part that does not load is a part that is not offered
        return False


def installed(module: str) -> bool:
    """Can this module be loaded?"""
    try:
        importlib.import_module(module)
        return True
    except Exception:  # as above
        return False


@dataclass
class Page:
    """One response, and the address that gives the same response again."""

    repo: Repo
    data: Any
    path: str
    method: str = "GET"
    body: dict[str, Any] | None = None

    def get(self, field: str) -> Any:
        return pick(self.data, field)

    def source(self, field: str | None = None) -> AssistantSource:
        return AssistantSource(method=self.method, path=self.path, body=self.body, field=field, data_class=class_at(self.data, field))            # type: ignore[arg-type]

    def figure(self, w: Writer, label: str, field: str, unit: str = "", cls: DataClass | str = DataClass.DERIVED, *, period: Any = None, freq: str | None = None, digits: int | None = None) -> Shown:
        """One number from the response. A field that holds a whole quantity brings its own unit and class."""
        found = self.get(field)
        if isinstance(found, BaseModel) and "data_class" in type(found).model_fields:
            field, unit, cls, period = f"{field}.value", unit or found.unit, found.data_class, period or found.period                 # type: ignore[attr-defined]
            found = found.value                                                                                                      # type: ignore[attr-defined]
        return w.figure(label, found, unit, cls, period=period, freq=freq, source=self.source(field), digits=digits)

    def quote(self, w: Writer, field: str, lead: bool = False) -> None:
        """A sentence that another part of BARREL wrote, word for word, with its address. Only the unit of cents a gallon is written as in the figures beside it."""
        text = (self.get(field) or "").replace(" c/gal", " \u00a2/gal")
        if text:
            (w.lead if lead else w.say)(text, self.source(field))


def read(repo: Repo, router: str, path: str, *, body: dict[str, Any] | None = None, **query: Any) -> Page:
    """Ask one endpoint. ``path`` is written as the router declares it, such as ``/signals/tightness``."""
    method = "GET" if body is None else "POST"
    try:
        route = _route(router, path, method)
    except ImportError as e:
        raise CannotAnswer("This installation of BARREL does not have that part.") from e
    if route is None:
        raise CannotAnswer("This installation of BARREL does not have that part.")
    query, taken = {k: v for k, v in query.items() if v is not None}, set()
    arguments = _arguments(route.endpoint, repo, query, body, taken)
    if unknown := query.keys() - taken:                     # the endpoint would answer another question without a word
        raise NotThere(f"{path} takes no {', '.join(sorted(unknown))}.")
    data = route.endpoint(**arguments)
    if isinstance(data, Response):                          # an endpoint may answer with text that is ready to send, which is faster on the web
        data = route.response_model.model_validate_json(data.body)
    inside = {k: quote(links.plain(v), safe="") for k, v in query.items() if f"{{{k}}}" in path}             # "/events/{event_id}" takes the event in the path
    return Page(repo, data, links.api(repo, path.format(**inside), **{k: v for k, v in query.items() if k not in inside}), method, body)


def _arguments(call: Callable[..., Any], repo: Repo, query: dict[str, Any], body: dict[str, Any] | None, taken: set[str]) -> dict[str, Any]:
    """The arguments that the web server would pass: checked the same way, with the same defaults, and with whatever the endpoint depends on.

    ``taken`` collects the parts of the query that found their place.
    """
    from ..api.deps import repo_at

    hints, out = get_type_hints(call, include_extras=True), {}
    for name, p in inspect.signature(call).parameters.items():
        hint = hints.get(name, Any)
        marks = (*(get_args(hint)[1:] if get_origin(hint) is Annotated else ()), p.default)
        needs = next((m for m in marks if isinstance(m, Depends)), None)
        public = next((m.alias for m in marks if isinstance(m, FieldInfo) and m.alias), name)          # "date" on the web can be "on" in the code
        kind = get_args(hint)[0] if get_origin(hint) is Annotated else hint
        if needs and needs.dependency is repo_at:
            out[name] = repo
        elif kind is Request:                               # an endpoint that puts the date of the view into its own links reads it from the request
            out[name] = Request({"type": "http", "method": "GET", "path": "/", "headers": [], "query_string": urlencode({"as_of": repo.as_of.isoformat()} if repo.as_of is not None else {}).encode()})
        elif needs and needs.dependency:
            out[name] = needs.dependency(**_arguments(needs.dependency, repo, query, None, taken))
        elif body is not None and isinstance(kind, type) and issubclass(kind, BaseModel):
            out[name] = kind.model_validate(body)
        elif public in query:
            taken.add(public)
            value = links.plain(query[public])
            out[name] = TypeAdapter(hint).validate_python([value] if get_origin(kind) is list else value)
        elif p.default is not inspect.Parameter.empty:
            out[name] = p.default.get_default(call_default_factory=True) if isinstance(p.default, FieldInfo) else p.default
    return out
