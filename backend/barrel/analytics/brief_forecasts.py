"""What BARREL expects, next to what the report says.

* ``upcoming``: the main figures of the next weekly report. The nowcast gives them. It uses the last
  report, and the weather and prices that came out after it. Until the nowcast is trained, the
  one-week forecasts take its place.
* ``moved``: forecasts that moved in four weeks, and figures that came out far from their one-week
  forecast. Both are ranked like the rest of the brief, by how unusual they are.

All of this comes from models. When a new report arrives, they need several seconds. So the brief
gives the facts first and loads this part on its own.

Earlier forecasts are walk-forward tests: BARREL worked them out later, with only the data that was
public at the time. So a sentence says what BARREL "would have" forecast. One thing did come from later
data: BARREL chose its models on the results of 2015 to 2021. A brief from those years says so.
"""

from __future__ import annotations

from datetime import datetime, timezone

import numpy as np
import pandas as pd

from ..core.calendar import EASTERN
from ..core.taxonomy import DataClass
from ..store.repo import Repo
from . import brief_measures as M
from . import brief_text as X
from . import signal_features as F
from .brief import WORTH_LISTING, attempt
from .brief_sections import link, quantity, unusual
from .lineage import series_ref

WEEK = pd.Timedelta(days=7)
MEASURES = ("stocks", "product_supplied", "utilization")
#: What traders look for first in the report, in this order.
HEADLINES = ("W.stocks_commercial.CRUDE.US", "W.stocks_end.GASOLINE.US", "W.stocks_end.DISTILLATE.US", "W.stocks_end.JET.US", "W.utilization.CRUDE.US")
#: A smaller difference between two forecasts is not worth a line.
FLOORS = {"MMbbl": 0.5, "kb/d": 50.0, "%": 1.0}
#: Weeks behind an average miss in a brief for an earlier week, and the fewest that say anything.
MISS_WEEKS, FEWEST_MISSES = 260, 52
TESTED = "The average miss comes from BARREL's test on every report since 2022."
LATER = "BARREL worked these out later, with only the data that was public at the time."
CHOSEN = "But it chose its models on results up to the end of 2021, so hindsight may flatter these figures."
_UNTRAINED = "The weekly forecasts have not been trained on this computer yet."


def later(week: pd.Timestamp) -> str:
    """What a reader should know about a forecast that BARREL made for the past."""
    from ..forecasting.validation import CHOOSE_END

    return LATER if week > CHOOSE_END else f"{LATER} {CHOSEN}"


def so_far(misses: int) -> str:
    """Which reports an average miss covers, for the largest number of misses behind any of the figures."""
    if misses < FEWEST_MISSES:
        return f"There is no average miss yet. BARREL's tests hold {misses or 'no'} earlier estimates of these figures, and an average needs at least {FEWEST_MISSES}."
    return f"The average miss covers the {misses} reports up to this one."


# ---------------------------------------------------------------------------
# The next report
# ---------------------------------------------------------------------------
def upcoming(repo: Repo, now: datetime | None = None) -> dict:
    """The main figures of the next weekly report, as ``next``. If there are none, ``left_out`` has the reason."""
    left_out: list[dict] = []
    for source in (_nowcast, _one_week):
        found = attempt(left_out, "Next report", lambda: source(repo, now), None)
        if found:
            return {"next": found, "left_out": []}
    return {"next": None, "left_out": left_out[:1] or [{"section": "Next report", "reason": "The last report lacks the figures that an estimate starts from."}]}


def _nowcast(repo: Repo, now: datetime | None) -> dict | None:
    """The same figures as the nowcast's own screen. Only a brief for an earlier week judges them differently: by the misses known at the time."""
    from ..forecasting import nowcast as N
    from ..forecasting.registry import Registry

    registry, week = Registry(N.KIND), repo.latest_period("W")
    n = N.nowcast(repo, registry, now=now)
    clock = pd.Timestamp(repo.as_of or now or datetime.now(timezone.utc)).tz_convert(EASTERN).tz_localize(None)
    cls = DataClass.ESTIMATED if clock >= week + WEEK + pd.Timedelta(days=1) else DataClass.FORECAST         # an estimate once the week it covers has ended
    if n.live:
        average = lambda e: e.entry["test"]["mae" if e.method == e.entry["chosen"] else "rule_mae"]
    else:
        column = "estimate" if n.eve else "early_estimate"                                                   # the same kind of estimate as the one shown
        past = pd.concat([registry.current(m).table("backtest", columns=["key", "target_week", "actual", column]) for m in N.MEASURES])
        past = past[past["key"].isin(HEADLINES) & (past["target_week"] <= week)]
        misses = {key: _recent(m) for key, m in (past["actual"] - past[column]).groupby(past["key"].astype(str))}
        average = lambda e: _average(misses.get(e.target.key))
    rows = [_row(repo, e.target, week, e.value, average(e), cls, f"{X.capital(N.product_words(e.target))} in the next report, by the nowcast.", "Open the estimate", e.low[0.80], e.high[0.80], e.chance_up)
            for e in (n.estimates.get(key) for key in HEADLINES) if e is not None and e.value is not None]
    return _next(week, "nowcast", rows, N.based_on(n), n.live, TESTED if n.live else so_far(max(map(len, misses.values()), default=0)), N.summary(n) or None)


def _one_week(repo: Repo, now: datetime | None) -> dict | None:
    """The forecast one week ahead. It uses only what was public when the last report came out."""
    from ..forecasting.registry import Registry
    from ..forecasting.targets import TARGETS

    registry, inputs, week, rows, longest = Registry(), _Inputs(repo), repo.latest_period("W"), [], 0
    names = [n for n in dict.fromkeys(TARGETS[k].measure for k in HEADLINES) if n in registry.names()]
    if not names:
        raise LookupError(_UNTRAINED)
    for name in names:
        bundle = registry.current(name)
        past = _stored(bundle, week)
        for key, value in _now(repo, name, bundle, past, inputs, 1, HEADLINES).items():
            made = past.get(key, {}).get(1)
            misses = None if made is None else _recent(repo.get(key, end=week) - _later(made, 1))
            longest = max(longest, 0 if misses is None else len(misses))
            rows.append(_row(repo, TARGETS[key], week, value, _average(misses), DataClass.FORECAST, f"Made with the report for the week ending {X.day(week)}.", "Open the forecast", tab="outlook"))
    return _next(week, "forecast", rows, f"Based on the report for the week ending {X.day(week)}.", repo.as_of is None, so_far(longest))


def _next(week: pd.Timestamp, kind: str, rows: list[dict | None], based_on: str, live: bool, note: str, summary: str | None = None) -> dict | None:
    rows = sorted((r for r in rows if r), key=lambda r: HEADLINES.index(r["key"]))
    return {"week": f"{week + WEEK:%Y-%m-%d}", "kind": kind, "summary": summary, "rows": rows, "based_on": based_on if live else f"{based_on} {later(week)}", "note": note} if rows else None


def _recent(misses: pd.Series) -> pd.Series:
    """The misses that an average counts."""
    return misses.dropna().iloc[-MISS_WEEKS:]


def _average(misses: pd.Series | None) -> float | None:
    return float(misses.abs().mean()) if misses is not None and len(misses) >= FEWEST_MISSES else None


def _row(repo: Repo, target, week: pd.Timestamp, value: float, average_miss: float | None, cls: DataClass, note: str, label: str,
         low: float | None = None, high: float | None = None, chance_up: float | None = None, **screen: str) -> dict | None:
    """One figure beside the last report and the usual change. None if the last report left the figure out."""
    known, due, unit = repo.get(target.key, end=week), week + WEEK, target.unit
    if not len(known) or known.index[-1] != week or not np.isfinite(value):
        return None
    name, id_ = _name(target)
    moves = known.reindex(pd.date_range(end=due, periods=52 * M.SPEC.years + 8, freq="7D")).diff().to_frame(id_)
    usual, now = float(F.SeasonalPanel(moves, M.SPEC, start=due).robust()["median"].iloc[-1, 0]), float(known[week])
    return {
        "key": target.key, "id": id_, "name": name, "product": target.product, "region": target.region, "unit": unit,
        "latest": quantity(now, unit, DataClass.REPORTED, series_ref(target.key, week), week), "expected": quantity(value, unit, cls, None, due, note),
        "change": value - now, "low": low, "high": high, "chance_up": chance_up, "usual_change": usual if np.isfinite(usual) else None, "average_miss": average_miss, "data_class": cls,
        "link": link("forecasts", label, target.product, target.region, "W", week, measure=target.measure, **screen),
    }


# ---------------------------------------------------------------------------
# Forecasts that moved, and figures that missed theirs
# ---------------------------------------------------------------------------
def moved(repo: Repo) -> dict:
    """``changed`` and ``missed``, the most unusual first."""
    left_out: list[dict] = []
    changed, missed = attempt(left_out, "Forecast changes", lambda: revisions(repo), ([], []))
    return {"changed": _worth(changed, 6), "missed": _worth(missed, 4), "left_out": left_out}


def _worth(found: list[dict], limit: int, fewest: int = 2) -> list[dict]:
    """The first rows of a ranked list, without ordinary ones unless little else is left."""
    return [r for i, r in enumerate(found[:limit]) if r["unusual"]["percent"] <= WORTH_LISTING or i < fewest]


def revisions(repo: Repo) -> tuple[list[dict], list[dict]]:
    """(how the forecast for the same future week moved in four weeks, how far the latest figures were from their one-week forecast)."""
    from ..forecasting.registry import Registry
    from ..forecasting.targets import TARGETS

    registry, inputs, week, changed, missed = Registry(), _Inputs(repo), repo.latest_period("W"), [], []
    names = [n for n in registry.names() if n in MEASURES]
    if not names:
        raise LookupError(_UNTRAINED)
    for name in names:
        bundle = registry.current(name)
        past = _stored(bundle, week)
        ahead = _now(repo, name, bundle, past, inputs, 4)
        for target in (t for t in TARGETS.values() if t.measure == name and t.key in past):
            if target.key in ahead:
                changed += _revision(target, past[target.key], ahead[target.key], week)
            missed += _miss(repo, target, past[target.key], week)
    if not changed and not missed:
        first = min(s.index[0] for by_horizon in past.values() for s in by_horizon.values())
        raise LookupError(f"BARREL's test forecasts begin with the report for the week ending {X.day(first)}. It takes about three years of them to say how unusual a change is.")
    order = lambda r: (r["unusual"]["percent"], -abs(r["difference"]))
    return sorted(changed, key=order), sorted(missed, key=order)


def _stored(bundle, week: pd.Timestamp) -> dict[str, dict[int, pd.Series]]:
    """Every stored walk-forward forecast as {series: {horizon: values by origin week}}, in the model that BARREL uses for ``week``.

    A few series switched to a simple rule after the test. A live brief compares that rule with itself, or the change of model would look like news.
    """
    use = "model" if week >= pd.Timestamp(bundle.card["trained_through"]) else "chosen"
    chosen = {(m["key"], m["horizon"]): m[use] for m in bundle.card["models"] if m["horizon"] in (1, 4, 8)}
    table = bundle.table("backtest", columns=["key", "horizon", "week", *sorted(set(chosen.values()))])
    weeks, out = pd.DatetimeIndex(table["week"]), {}
    for (key, h), at in table.groupby(["key", "horizon"], sort=False).indices.items():
        model = chosen.get((key, int(h)))
        if model:
            out.setdefault(key, {})[int(h)] = pd.Series(table[model].to_numpy(dtype=float)[at], index=weeks[at]).sort_index()
    return out


def _now(repo: Repo, measure: str, bundle, past: dict[str, dict[int, pd.Series]], inputs: _Inputs, horizon: int, keys: tuple[str, ...] | None = None) -> dict[str, float]:
    """The forecast that belongs to this report, ``horizon`` weeks ahead, by series. The same rules as ``weekly.levels``, for one horizon."""
    from ..forecasting import weekly as W
    from ..forecasting.targets import TARGETS

    card, week = bundle.card, repo.latest_period("W")
    entries = {m["key"]: m for m in card["models"] if m["horizon"] == horizon and (keys is None or m["key"] in keys)}
    if week < pd.Timestamp(card["trained_through"]):
        return {key: float(past[key][horizon][week]) for key in entries if horizon in past.get(key, {}) and week in past[key][horizon].index}
    if W.fingerprint(repo, measure) == card.get("data_fingerprint"):
        return {key: e["latest"] for key, e in entries.items()}
    builder, out = inputs.for_models(entries.values()), {}
    for key, e in entries.items():
        d = builder.build(TARGETS[key], horizon)
        out[key] = float(d.anchor.iloc[-1] + d.scale.iloc[-1] * W.predict_move(bundle, e["model"], d, builder.grid(key), e["members"]))
    return out


class _Inputs:
    """What the models need for the newest week. Built only when a model has to run, and shared, because every series uses the same weather and prices."""

    def __init__(self, repo: Repo):
        self.repo, self.built = repo, {}

    def for_models(self, entries):
        """The short version gives the same row in half the time. But exponential smoothing starts from the first week there is."""
        full = any("ets" in (e["model"], *(e["members"] or ())) for e in entries)
        if full not in self.built:
            self.built[full] = (_all_years() if full else _recent_years())(self.repo)
        return self.built[full]


def _all_years():
    from ..forecasting.features import FeatureBuilder

    return FeatureBuilder


def _recent_years():
    try:
        from ..forecasting.nowcast import RecentFeatures
    except ImportError:
        return _all_years()
    return RecentFeatures


def _later(made: pd.Series, weeks: int) -> pd.Series:
    """Forecasts by the week they were made, moved to a later week."""
    return made.set_axis(made.index + weeks * WEEK)


def _name(target) -> tuple[str, str]:
    """(how a sentence calls the series, the catalogue id behind it)."""
    subject = M.catalogue().get(f"{'demand' if target.measure == 'product_supplied' else target.measure}.{target.product}.{target.region}")
    return (subject.name if subject else target.name), (subject.id if subject else target.key)


def _revision(target, past: dict[int, pd.Series], now: float, week: pd.Timestamp) -> list[dict]:
    """Today's four-week forecast against the eight-week forecast on the data of four weeks ago. Both are for the same week."""
    if 4 not in past or 8 not in past:
        return []
    earlier = _later(past[8], 4)
    history = (past[4] - earlier).loc[:week - WEEK].dropna().iloc[-M.WINDOW:]
    before = earlier.get(week, np.nan)
    move = now - before
    if np.isnan(move) or len(history) < M.MIN_WEEKS or abs(move) < FLOORS[target.unit]:
        return []
    due, name = week + 4 * WEEK, _name(target)[0]
    text = (f"BARREL now expects {name} of {X.level(now, target.unit)} in the week ending {X.day(due)}, {X.amount(move, target.unit)} "
            f"{'more' if move > 0 else 'less'} than it would have four weeks ago.")
    return [_line(target, week, text, due, move, history.to_numpy(),
                  quantity(now, target.unit, DataClass.FORECAST, None, due, f"Made with the report for the week ending {X.day(week)}."),
                  quantity(before, target.unit, DataClass.FORECAST, None, due, f"Made with the report for the week ending {X.day(week - 4 * WEEK)}. {later(week - 4 * WEEK)}"))]


def _miss(repo: Repo, target, past: dict[int, pd.Series], week: pd.Timestamp) -> list[dict]:
    """The reported figure against the forecast on the data of the report before."""
    if 1 not in past:
        return []
    known, expected = repo.get(target.key, end=week), _later(past[1], 1)
    errors = (known - expected).dropna()
    if len(errors) < M.MIN_WEEKS or errors.index[-1] != week or abs(errors.iloc[-1]) < FLOORS[target.unit]:
        return []
    miss, name = float(errors.iloc[-1]), _name(target)[0]
    text = (f"{name} {'were' if target.is_stock else 'was'} {X.level(float(known[week]), target.unit)}, {X.amount(miss, target.unit)} {'above' if miss > 0 else 'below'} "
            f"what BARREL would have forecast a week earlier.")
    return [_line(target, week, text, week, miss, errors.iloc[-M.WINDOW - 1:-1].to_numpy(),
                  quantity(float(known[week]), target.unit, DataClass.REPORTED, series_ref(target.key, week), week),
                  quantity(float(expected[week]), target.unit, DataClass.FORECAST, None, week, f"Made with the report for the week ending {X.day(week - WEEK)}. {later(week - WEEK)}"))]


def _line(target, week: pd.Timestamp, sentence: str, due: pd.Timestamp, difference: float, history: np.ndarray, now: dict, before: dict) -> dict:
    percent, compared = M.share_at_least(np.abs(history), abs(difference))
    name, id_ = _name(target)
    return {"id": id_, "name": name, "product": target.product, "region": target.region, "unit": target.unit, "sentence": sentence, "target_week": f"{due:%Y-%m-%d}", "now": now, "before": before,
            "difference": float(difference), "unusual": unusual(percent, compared, None), "link": link("forecasts", "Open the forecast", target.product, target.region, "W", week, measure=target.measure, tab="outlook")}
