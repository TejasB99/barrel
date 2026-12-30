"""Two editions of one program, and what the public one leaves out.

BARREL shows some figures that it may not pass on, such as spot prices. On your own computer that is no problem: the *full*
edition has everything. The *public* edition is a website that everybody can open, so those figures must not be in it.

``data/reference/redistribution.json`` names the owner of every series, table and file and says who may have it. This module is
the only reader of that list:

* ``rule_for(item)`` is the rule for one item, such as ``series/price/D.price_spot.WTI.Cushing, OK``. No rule means: leave it out.
* ``tools/site/public_data.py`` makes the public dataset with it, and ``tools/site/check_public.py`` searches a finished site.
* ``left_out(rule)`` gives the words for a screen that has to do without: one sentence, and the page where the reader finds the figure.

The program behaves the same in both editions. It works out what it can from the figures it has, and the public dataset simply
holds fewer. ``Repo.edition`` says to which edition a dataset belongs, so that code can choose its words: a price is missing for
another reason here than on a computer without data.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

from ..config import Settings, get_settings

if TYPE_CHECKING:
    from .repo import Repo

FILE = "redistribution.json"
YES, FORECAST, WITHOUT_PRICES, NO = "yes", "forecast", "without prices", "no"


@dataclass(frozen=True)
class Link:
    text: str
    url: str


@dataclass(frozen=True)
class Proof:
    """The page that a rule rests on, with the sentence that counts."""

    title: str
    url: str
    quote: str


@dataclass(frozen=True)
class Rule:
    """Who owns a group of items, and who may have them."""

    id: str
    name: str
    covers: str
    owner: str
    public: str                         # YES, FORECAST, WITHOUT_PRICES or NO
    reason: str
    proof: tuple[Proof, ...]
    match: tuple[str, ...] = field(repr=False)
    see: Link | None = None             # where the reader can look at what is missing

    def fits(self, item: str) -> bool:
        return any(fnmatchcase(item, pattern) for pattern in self.match)


class LeftOut(LookupError):
    """The public edition does not have this. The message says why, and ``see`` names the page that shows it."""

    def __init__(self, text: str, see: Link | None = None):
        super().__init__(text)
        self.see = see


# ---------------------------------------------------------------------------
# The list
# ---------------------------------------------------------------------------
def rules(settings: Settings | None = None) -> tuple[Rule, ...]:
    """Every rule, in the order in which they count."""
    path = (settings or get_settings()).reference_dir / FILE
    return _read(path, path.stat().st_mtime_ns)


@lru_cache(maxsize=4)
def _read(path: Path, changed: int) -> tuple[Rule, ...]:
    listed = json.loads(path.read_text(encoding="utf-8"))
    proofs = {k: Proof(p["title"], p["url"], p["quote"]) for k, p in listed["proofs"].items()}
    return tuple(Rule(r["id"], r["name"], r["covers"], r["owner"], r["public"], r["reason"], tuple(proofs[p] for p in r["proof"]), tuple(r["match"]),
                      Link(**r["see"]) if "see" in r else None) for r in listed["rules"])


def rule_for(item: str, settings: Settings | None = None) -> Rule | None:
    """The first rule that fits. None if nobody has decided about this item yet."""
    return next((r for r in rules(settings) if r.fits(item)), None)


def rule(id: str, settings: Settings | None = None) -> Rule:
    found = next((r for r in rules(settings) if r.id == id), None)
    if found is None:
        raise LookupError(f"No rule is called {id}.")
    return found


def series_item(key: str, kind: str) -> str:
    """The name of a petroleum series in the list, for example ``series/price/D.price_spot.WTI.Cushing, OK``."""
    return f"series/{kind}/{key}"


# ---------------------------------------------------------------------------
# Words for the screens
# ---------------------------------------------------------------------------
#: Why the public edition does not have something, in one sentence each. The reader also gets the page that shows it.
WORDS = {
    "spot_prices": "This public edition has no spot prices: they belong to Refinitiv, an LSEG business, and EIA shows them only with permission.",
    "futures_prices": "This public edition has no futures prices: they belong to CME Group, and EIA showed them only with permission.",
    "fair_value": "This public edition has no fair value: it compares two spot prices, and those belong to Refinitiv, an LSEG business.",
}
#: What the reader can do where a calculation needs a price.
TYPE_ONE = "Type your own price, or load a CSV file with prices. Nothing leaves your browser."
#: What stands in for the prices.
INSTEAD = [
    "EIA's own monthly averages: US wholesale gasoline, diesel, heating oil, jet fuel and residual fuel oil, and what refiners pay for crude. They come from EIA's outlook, with its forecast for the months ahead.",
    "What the first buyer pays for ten US crude streams at the place of production, by month.",
    "Pump prices of gasoline and diesel by region, every week.",
    "Your own prices: type one, or load a CSV file. Nothing leaves your browser.",
]


def left_out(id: str = "spot_prices", settings: Settings | None = None) -> LeftOut:
    """Why the public edition does not have these figures. Raise it, or show its words and its link."""
    r = rule(id, settings)
    return LeftOut(WORDS.get(id, f"This public edition leaves this out. {r.reason}"), r.see)


def no_series(repo: Repo, key: str, words: str = "No series called {}.") -> LookupError:
    """Why somebody gets no figures for a series: the public edition may not pass it on, or there is no such series."""
    r = rule_for(series_item(key, "price")) if repo.edition == "public" else None
    return left_out(r.id) if r is not None and r.public == NO else LookupError(words.format(key))


def checked_on(settings: Settings | None = None) -> str:
    """The day on which somebody last read the pages that the rules rest on."""
    return json.loads(((settings or get_settings()).reference_dir / FILE).read_text(encoding="utf-8"))["checked_on"]
