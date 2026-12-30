"""Addresses: the screen that shows an answer, and the endpoint that shows a figure.

Screen addresses follow ``frontend/src/app/url.ts``: shared state in short names, defaults left
out, then the screen's own parameters in alphabetical order. The names of those parameters are
kept in this file only, so one edit here follows a change on a screen.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote_plus, urlencode

import pandas as pd

from ..store.repo import Repo

#: Shared state: name in the address, and the default that is left out.
SHARED = {"product": ("p", "DISTILLATE"), "region": ("r", "P1"), "freq": ("f", "M"), "at": ("at", None), "as_of": ("asof", None), "mode": ("mode", "historical"),
          "refinery": ("refinery", None), "scenario": ("scenario", None)}
SCREENS = {
    "overview": "Overview", "map": "Map", "balance": "Supply and demand", "refineries": "Refineries", "inventories": "Inventories", "flows": "Flows", "prices": "Prices",
    "forecasts": "Forecasts", "scenarios": "Scenarios", "marginal": "Marginal barrel", "signals": "Signals", "specs": "Gasoline specifications", "replay": "Replay", "assistant": "Assistant",
    "data": "Data",
}


#: Names of the parameters that belong to one screen: an event, a price, a tab, a line of the balance, a corridor, imports or exports, the measure on a chart, and the weeks of a replay.
EVENT, PRICE, TAB, LINE, CORRIDOR, TRADE, MEASURE, FROM, TO = "event", "row", "tab", "line", "corridor", "trade", "measure", "from", "to"
#: What the marginal barrel is asked for: the place, the grade, thousand barrels, days to lift them, the date they are needed, and the way they move.
PLACE, GRADE, VOLUME, DAYS, NEED, BY = "to", "grade", "kb", "days", "need", "by"
#: The place on the screen for gasoline rules: a state by its two letters, or a county by its five digits. Then who has to meet the limit.
AREA, LEVEL = "area", "level"
#: One view of a screen, one alert, how many weeks a forecast looks ahead, the month of a balance, a list beside the network, and a refinery that stops.
VIEW, ALERT, AHEAD, MONTH, LIST, OUTAGE = "view", "alert", "ahead", "month", "list", "outage"
#: The plant in the refinery model with its settings ("pct-80*crude-heavy_canadian*on.FCC-0"), and the costs of a trip ("freight-5c_pipe-LINE").
PLANT, RUN, DEAL = "plant", "run", "deal"
#: What a stress test looks for, the level to reach and its size.
QUESTION, TARGET, VALUE = "q", "target", "value"


def screen(workspace: str, *, as_of: Any = None, at: Any = None, params: dict[str, str] | None = None, **state: str | None) -> str:
    """The address of a screen, in the form the browser writes itself."""
    if workspace not in SCREENS:
        raise ValueError(f"There is no screen called {workspace}.")
    values = {**state, "at": _date(at), "as_of": _date(as_of)}
    pairs = [(short, values[name]) for name, (short, default) in SHARED.items() if values.get(name) not in (None, default)]
    pairs += [(k, v) for k, v in sorted((params or {}).items()) if v]
    text = urlencode(pairs, quote_via=_browser)
    return f"/{workspace}{'?' + text if text else ''}"


def _browser(text: str, safe: str = "", encoding: str | None = None, errors: str | None = None) -> str:
    """Encode the way URLSearchParams does, so the address does not change when the page opens."""
    return quote_plus(text, safe="*").replace("~", "%7E")


def _date(value: Any) -> str | None:
    return None if value is None else f"{pd.Timestamp(value):%Y-%m-%d}"


def api(repo: Repo, path: str, **query: Any) -> str:
    """The address of an endpoint, at the same point in time as the dataset in use."""
    pairs = [(k, plain(v)) for k, v in query.items() if v is not None]
    if repo.as_of is not None:
        pairs.append(("as_of", repo.as_of.isoformat()))
    return f"/api{path}{'?' + urlencode(pairs) if pairs else ''}"


def plain(value: Any) -> str:
    """A value as it stands in an address."""
    if isinstance(value, bool):
        return "true" if value else "false"
    return f"{value:%Y-%m-%d}" if hasattr(value, "strftime") else str(value)
