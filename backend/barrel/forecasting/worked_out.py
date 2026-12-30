"""What the models say, worked out beforehand for the public edition.

Some models read spot prices, and the public edition has none. A model that misses an input gives another answer. So the public
build lets these models run on the full data and stores what they say: the expected move, and what each input adds to it. The
public edition reads these results instead of running the models, and both editions show the same forecast.

Nobody can read a price from the table. The four inputs about prices are added up into one effect, ``prices``, and an effect
says how far a forecast of stocks or flows moves and not what the price was.

``data/models/public/moves.parquet`` has one row for each model, series, horizon, weekly report and moment:

    kind        "weekly" for the forecasts, "nowcast" for the next report
    version     version of the trained models
    model, key, horizon
    week        last week of the report that the forecast starts from
    known_by    nothing published after this moment was used
    start       the average move that the model starts from
    ...         the effect of each input. ``start`` and the effects add up to the expected move

``price_days.parquet`` holds the days on which there was a spot price, without the price. The next report's estimate changes
when a new price comes out, and BARREL says up to which day it knew them.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Iterator

import numpy as np
import pandas as pd

from ..config import get_settings
from ..store.frames import has_table, read_table, table_file
from ..store.repo import Repo

if TYPE_CHECKING:
    from .features import Design, FeatureBuilder

FOLDER, MOVES, DAYS = "public", "moves.parquet", "price_days.parquet"
PRICES = "prices"                       # the inputs about prices, added up
#: The models that read prices. The others work the same way in both editions.
READS_PRICES = frozenset({"ridge", "boosting", "forest"})
WANTED = ("kind", "version", "model", "key", "horizon", "week", "known_by", "start")


class Results:
    """The stored results. ``find`` gives the one that belongs to a forecast."""

    def __init__(self, moves: pd.DataFrame, days: pd.DatetimeIndex):
        self.days = days
        self._effects = [c for c in moves.columns if c not in WANTED]
        self._start, self._values = moves["start"].to_numpy(dtype=float), moves[self._effects].to_numpy(dtype=float)
        self._known = pd.DatetimeIndex(moves["known_by"]).tz_convert("UTC").as_unit("ns").asi8
        names = zip(*(moves[c].astype(str) for c in ("version", "model", "key")), moves["horizon"].astype(int), pd.DatetimeIndex(moves["week"]))
        self._rows: dict[tuple, list[int]] = {}
        for i, name in enumerate(names):
            self._rows.setdefault(name, []).append(i)
        for rows in self._rows.values():
            rows.sort(key=lambda i: self._known[i])

    def find(self, version: str, model: str, d: Design, row: int) -> tuple[float, dict[str, float]]:
        """The expected move and the effect of each input, for one origin week of a design. The effects and the start add up to the move."""
        week, moment = d.weeks[row], d.known_by[row].as_unit("ns").value
        rows = [i for i in self._rows.get((version, model, d.target.key, d.horizon, week), ()) if self._known[i] <= moment]
        if not rows:
            raise LookupError(f"This public edition has no forecast from the report for the week ending {week.day} {week:%B %Y}. It holds the forecasts made since its models were trained.")
        i = rows[-1]
        effects = {name.removeprefix("group."): float(x) for name, x in zip(self._effects, self._values[i]) if x}
        return float(self._start[i] + self._values[i].sum()), effects | {"season": effects.get("season", 0.0) + float(self._start[i])}

    def moves(self, version: str, model: str, d: Design, rows: np.ndarray) -> np.ndarray:
        return np.array([self.find(version, model, d, int(i))[0] for i in np.arange(len(d.weeks))[rows]])


def of(repo: Repo) -> Results | None:
    """The stored results if this dataset has no prices of its own, else None: then the models run."""
    if repo.edition != "public":
        return None
    folder = get_settings().models_dir / FOLDER
    if not has_table(folder / MOVES):
        return None
    return _load(folder, table_file(folder / MOVES).stat().st_mtime_ns)


@lru_cache(maxsize=2)
def _load(folder: Path, changed: int) -> Results:
    return Results(read_table(folder / MOVES), pd.DatetimeIndex(read_table(folder / DAYS)["day"]))


# ---------------------------------------------------------------------------
# Working them out, with the full data
# ---------------------------------------------------------------------------
def collect(repo: Repo) -> dict[str, pd.DataFrame]:
    """Run every model that reads prices for each report since its training. ``tools/site/public_data.py`` stores the tables."""
    from .features import _SPOT, _WTI, _BRENT

    if repo.edition == "public":
        raise ValueError("The public dataset has no prices, so the models cannot run on it.")
    rows = [*_weekly(repo), *_nowcast(repo)]
    days = pd.DatetimeIndex([])
    for key in {_WTI, _BRENT, *(k for pair in _SPOT.values() for k in pair if k)}:
        days = days.union(repo.get(key, start="2004-01-01").index)
    return {MOVES: pd.DataFrame(rows).fillna(0.0), DAYS: pd.DataFrame({"day": days})}


def _effects(bundle, model: str, d: Design, inputs: np.ndarray) -> tuple[float, dict[str, float]]:
    """What the model starts from, and what each input adds, for one row of inputs. The inputs about prices are one."""
    from . import models as M
    from .features import FEATURES

    if model in M.TREE_SETTINGS:
        start, found = M.tree_contributions(bundle.params(f"h{d.horizon}/{model}"), inputs[0])
        effects = dict(zip(M.TREE_COLUMNS, map(float, found)))
    else:
        p = bundle.params(f"h{d.horizon}/{model}/{d.target.key}")
        start, effects = float(p["intercept"]), dict(zip(p["columns"], map(float, M.ridge_contributions(p, inputs[:, : len(FEATURES)])[0])))
    about_prices = sum(x for name, x in effects.items() if name in FEATURES and FEATURES[name][1] == "prices")
    return start, {name: x for name, x in effects.items() if not (name in FEATURES and FEATURES[name][1] == "prices")} | {PRICES: about_prices}


def _weekly(repo: Repo) -> Iterator[dict]:
    from . import models as M
    from .features import FeatureBuilder
    from .registry import Registry
    from .targets import HORIZONS, TARGETS

    registry, fb = Registry(), FeatureBuilder(repo)
    for name in registry.names():
        bundle = registry.current(name)
        first = pd.Timestamp(bundle.card["trained_through"])
        for key in {m["key"] for m in bundle.card["models"]} - set(bundle.card["unavailable"]):
            for h in HORIZONS:
                entry = bundle.entry(key, h)
                used = [m for m in dict.fromkeys([entry["model"], *(entry["members"] or ())]) if m in READS_PRICES] if entry else []
                if used:
                    d = fb.build(TARGETS[key], h)
                    inputs = M.tree_inputs(d)
                    for i in map(int, np.flatnonzero(d.weeks >= first)):
                        for model in used:
                            yield _row("weekly", bundle.version, model, d, i, *_grouped(*_effects(bundle, model, d, inputs[i:i + 1])))


def _grouped(start: float, effects: dict[str, float]) -> tuple[float, dict[str, float]]:
    """The forecast screen shows effects by kind of input, so the table keeps no more than that."""
    from .weekly import grouped

    return start, {f"group.{k}": v for k, v in grouped(effects).items()}


def _nowcast(repo: Repo) -> Iterator[dict]:
    from . import models as M
    from . import nowcast as N
    from .features import WEEK, FeatureBuilder
    from .registry import Registry
    from .targets import TARGETS

    registry, fb = Registry(N.KIND), FeatureBuilder(repo)
    # Until new models start, the ones before them make the next estimate, with the inputs that they learned with.
    bundles = {b.version: b for some in (N.trained(registry), N.trained(registry, fb.weeks[-1] + WEEK)) for b in some.values()}
    builders = {normal: FeatureBuilder(repo, normal) for normal in {b.card.get("weather_normal") for b in bundles.values()}}
    out, eve = fb.releases, fb.eve()
    # The newest report: every moment at which a new price or a new day of weather came out. Earlier reports: the day they came out, and the hour before the next one.
    between = [m for m in N.moments(fb) if out[-1] < m < eve[-1]]
    for bundle in bundles.values():
        fb = builders[bundle.card.get("weather_normal")]
        first = np.flatnonzero(fb.weeks >= pd.Timestamp(bundle.card["trained_through"]))
        for entry in bundle.card["models"]:
            target, used = TARGETS[entry["key"]], [m for m in bundle.card["weights"] if m in READS_PRICES]
            for times, rows in ((out, first), (eve, first), *((eve[:-1].append(pd.DatetimeIndex([m])), first[-1:]) for m in between)):
                d = fb.build(target, 1, times)
                inputs = M.tree_inputs(d)
                for i in map(int, rows):
                    for model in used:
                        yield _row("nowcast", bundle.version, model, d, i, *_effects(bundle, model, d, inputs[i:i + 1]))


def _row(kind: str, version: str, model: str, d: Design, row: int, start: float, effects: dict[str, float]) -> dict:
    return {"kind": kind, "version": version, "model": model, "key": d.target.key, "horizon": d.horizon, "week": d.weeks[row], "known_by": d.known_by[row], "start": start, **effects}
