"""Can this grade be delivered to this place on this day?

The rules live in ``analytics/specs.py``. This module only asks the question and passes the answer on.
If the rules are missing, or do not cover the product, the answer is "not checked". It is never a guess.

What it asks of ``analytics/specs.py``::

    delivery_check(repo, grade="CBOB", place="Chicago, IL", lat=41.84, lon=-87.68, on=date(2027, 5, 3), rvp_psi=8.8)
        -> {"status": "passed" | "failed" | "not_checked", "text": the reason, "rule": its name, "date": the last day with the same limit,
            "sources": the documents behind the rule}

``grade`` is a gasoline id from ``marginal.GRADES``. ``on`` is the day the barrel lands. ``rvp_psi`` is None
when the user did not give a vapor pressure. A ``LookupError`` means that no rule covers the place.

``check`` leaves ``date`` empty. The rules give the last day of the current limit, and beside the name of a rule a
bare date reads as its first day. Their text already names the day where it matters.
"""

from __future__ import annotations

import importlib
import threading
from datetime import date

from ..core import host
from ..store.repo import Repo
from . import logistics as L

NOT_GASOLINE = "Not checked. BARREL has the rules for gasoline only. For diesel, heating oil and jet fuel, check the sulfur limit and any state grade yourself."
NO_MODULE = "Not checked. BARREL's gasoline rules are not available, so check the grade, vapor pressure and season yourself."
#: California may sell no other RBOB, so a buyer there who asks for RBOB means this one. Without it, every gasoline grade would fail there all year.
CALIFORNIA = "In California this checks CARBOB, the RBOB made to the state's own recipe, because the state takes no other."


def _rules():
    """The function that knows the rules, or ``None`` if it is not installed."""
    try:
        return getattr(importlib.import_module("barrel.analytics.specs"), "delivery_check", None)
    except ImportError:
        return None


def not_checked(text: str) -> dict:
    return {"status": "not_checked", "text": text, "rule": None, "date": None, "sources": []}


def check(repo: Repo, grade: str, product: str, place: str, on: date, rvp_psi: float | None = None) -> dict:
    """``status`` is passed, failed or not_checked, with the reason and the rule behind it."""
    if product != "GASOLINE":
        return not_checked(NOT_GASOLINE)
    ask = _rules()
    if ask is None:
        return not_checked(NO_MODULE)
    where = L.book().places[place]
    own = grade == "RBOB" and where["name"].endswith(", CA")
    try:
        found = ask(repo, grade="CARBOB" if own else grade, place=where["name"], lat=where["lat"], lon=where["lon"], on=on, rvp_psi=rvp_psi)
    except LookupError as e:
        return not_checked(f"Not checked. {e.args[0] if e.args else NO_MODULE}")
    sources = [{k: s[k] for k in ("id", "publisher", "title", "url", "date")} for s in found.get("sources", [])]
    return {"status": found["status"], "text": found["text"] + (f" {CALIFORNIA}" if own else ""), "rule": found.get("rule"), "date": None, "sources": sources}


def prepare(repo: Repo) -> None:
    """Load the gasoline rules in the background, so that the first question about gasoline does not wait a second or two for them."""
    host.ahead(threading.Thread(target=check, args=(repo, "CBOB", "GASOLINE", "new_york_harbor", date(2026, 7, 1)), name="gasoline rules").start)
