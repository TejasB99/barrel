"""Forecasts: the weekly fan, how the models were tested, and the monthly forward balance."""

from __future__ import annotations

from datetime import date
from functools import lru_cache

import numpy as np
import pandas as pd
from fastapi import APIRouter, Query

from ...analytics import balances as B
from ...analytics.lineage import balance_ref, forecast_ref, month_ref, series_ref
from ...analytics.seasonality import Spec
from ...core.taxonomy import PRODUCTS, REGIONS, DataClass
from ...forecasting import forward as F
from ...forecasting import models as M
from ...forecasting import shared as X
from ...forecasting import steo as S
from ...forecasting import validation as V
from ...forecasting import weekly as W
from ...forecasting.features import FEATURES, FeatureBuilder, _release_times
from ...forecasting.registry import Registry
from ...forecasting.targets import FORECAST_PRODUCTS, FORECAST_REGIONS, HORIZONS, MEASURES, TARGETS, Target, find_target, why_not
from ...store.repo import Repo
from ..deps import ProductId, RegionId, RepoAt, answer
from ..schemas import Line, Model, Number, OtherClasses, Quantity, line_from

router = APIRouter(tags=["forecasts"])

#: Shown with every past date, because the test record cannot be cut off there without hiding most of it.
WHOLE_TEST = "The average misses quoted cover every forecast since 2022, including later ones."


# ---------------------------------------------------------------------------
# What can be forecast
# ---------------------------------------------------------------------------
class ForecastTarget(Model):
    measure: str
    measure_name: str
    product: str
    region: str
    name: str
    unit: str | None
    key: str | None
    available: bool
    reason: str | None              # why there is no forecast


class ForecastTargets(Model):
    horizons: list[int]
    measures: dict[str, str]
    targets: list[ForecastTarget]


@router.get("/forecast/targets", response_model=ForecastTargets)
def targets() -> ForecastTargets:
    """Every measure, product and region, with the reason where a forecast is not possible."""
    return _targets(Registry().stamp())


@lru_cache(maxsize=2)                   # depends on the models only, and ``memo`` needs a dataset
def _targets(stamp: tuple[str, ...]) -> ForecastTargets:
    registry, out = Registry(), []
    trained = set(registry.names())
    by_choice = {(t.measure, t.product, t.region): t for t in TARGETS.values()}
    for measure, label in MEASURES.items():
        missing = registry.current(measure).card["unavailable"] if measure in trained else {}
        for product in FORECAST_PRODUCTS:
            for region in FORECAST_REGIONS:
                t = by_choice.get((measure, product, region))
                reason = why_not(measure, product, region) if t is None else missing.get(t.key)
                out.append(ForecastTarget(measure=measure, measure_name=label, product=product, region=region, name=t.name if t else f"{label}, {PRODUCTS[product].name}, {REGIONS[region].name}",
                                          unit=t.unit if t else None, key=t.key if t else None, available=reason is None, reason=reason))
    return ForecastTargets(horizons=list(HORIZONS), measures=MEASURES, targets=out)


# ---------------------------------------------------------------------------
# Fan chart
# ---------------------------------------------------------------------------
class ForecastRule(Model):
    id: str
    name: str
    how: str
    value: Number
    average_miss: Number = None     # mean absolute error since 2022, this many weeks ahead


class ForecastDriver(Model):
    id: str
    name: str
    effect: Number                  # in the unit of the forecast. All effects add up to the change.


class FanPoint(Model):
    horizon: int                    # weeks after the last report
    date: str
    value: Quantity
    change: Number                  # against the latest reported value
    low80: Number
    high80: Number
    low95: Number
    high95: Number
    normal: Number                  # five-year average for that week
    model: str
    model_how: str
    is_rule: bool                   # True when a simple rule is used because no model was better
    verdict: str
    average_miss: Number            # mean absolute error since 2022 of the method in use
    rules: list[ForecastRule]
    drivers: list[ForecastDriver]
    actual: Number                  # only when it was public at the date of the view
    data_class: DataClass = DataClass.FORECAST
    other_classes: OtherClasses = {"normal": DataClass.DERIVED, "average_miss": DataClass.DERIVED, "actual": DataClass.REPORTED}


class FanResponse(Model):
    available: bool
    reason: str | None = None       # why there is no forecast, when ``available`` is False
    measure: str
    product: str
    region: str
    name: str
    key: str | None = None
    unit: str | None = None
    last: Quantity | None = None
    made_at: str | None = None      # when the report behind the forecast came out
    live: bool = False              # False for a past date: the forecast is a stored walk-forward one
    basis: str = ""
    summary: str = ""
    points: list[FanPoint] = []
    history: Line | None = None
    normal: Line | None = None
    normal_low: Line | None = None
    normal_high: Line | None = None
    outcome: Line | None = None     # for a past date: what EIA reported afterwards, starting at the last report before the forecast
    model_version: str | None = None
    trained_through: str | None = None
    method: str = W.METHOD
    intervals: str = W.INTERVALS
    limitations: list[str] = list(W.LIMITATIONS)


@router.get("/forecast/fan", response_model=FanResponse)
def fan(repo: RepoAt, product: ProductId, region: RegionId, measure: str = Query("stocks", description=f"One of {', '.join(MEASURES)}"),
        weeks: int = Query(78, ge=13, le=520, description="Weeks of history to return"),
        at: date | None = Query(None, description="Start from the last weekly report on or before this date, and show what happened since")) -> FanResponse:
    """Forecasts 1, 4, 8 and 12 weeks ahead with 80% and 95% bands, the simple rules they compete with, and what drives them."""
    if measure not in MEASURES:
        raise LookupError(f"Unknown measure: {measure}. Choose from {', '.join(MEASURES)}.")
    return _fan(repo, measure, product, region, weeks, X.origin_for(repo, at), Registry().stamp())


@answer(256)
def _fan(repo: Repo, measure: str, product: str, region: str, weeks: int, origin: pd.Timestamp, stamp: tuple[str, ...]) -> FanResponse:
    try:
        target = find_target(measure, product, region)
    except LookupError as problem:
        return _no_fan(measure, product, region, None, str(problem))
    registry = Registry()
    bundle = registry.current(measure)
    if target.key in bundle.card["unavailable"]:
        return _no_fan(measure, product, region, target, bundle.card["unavailable"][target.key])
    if origin < pd.Timestamp(bundle.card["choose_years"][0], 1, 1):
        return _no_fan(measure, product, region, target, f"The first test forecast is from January {bundle.card['choose_years'][0]}. The models need the years before that to learn from.")
    then = X.when_newest(repo, origin)
    try:
        f, unit, now = X.fan(then, target), target.unit, then.as_of is None
    except LookupError as problem:
        if isinstance(problem, (KeyError, IndexError)):                 # a bug, not a missing forecast
            raise
        return _no_fan(measure, product, region, target, str(problem))
    history, low, high, normal = then.get(target.key).tail(weeks), *_seasonal_band(X.builder(then), target, weeks)
    after = repo.get(target.key).loc[origin: origin + pd.Timedelta(weeks=max(HORIZONS))]
    entries = {p.horizon: f.entry(p.horizon) for p in f.points}
    basis = (f"Made from the newest weekly report, for the week ending {f.origin.day} {f.origin:%B %Y}." if now else
             "Made with the models in use now, and only with what was public on this date." if f.live else
             f"What BARREL would have said on this date. The model behind it had seen nothing published after the first report of {f.origin.year}. {WHOLE_TEST}"
             + ("" if f.origin >= V.TEST_START else " This date is in the years used to choose the model, so the forecast may look a little better than it should."))
    return FanResponse(
        available=True, measure=measure, product=product, region=region, name=target.name, key=target.key, unit=unit,
        last=Quantity(value=f.last, unit=unit, data_class=DataClass.REPORTED, ref=series_ref(target.key, f.origin), period=f"{f.origin:%Y-%m-%d}"),
        made_at=f.made_at.isoformat(), live=f.live and now, basis=basis, summary=W.summary(f), outcome=line_from(after, "outcome", "Reported afterwards", unit, DataClass.REPORTED, key=target.key) if len(after) > 1 else None, points=[_fan_point(f, p, entries[p.horizon], after.get(p.week)) for p in f.points],
        history=line_from(history, "history", "Reported", unit, DataClass.REPORTED, key=target.key),
        normal=line_from(normal, "normal", "Five-year average", unit, DataClass.DERIVED), normal_low=line_from(low, "normal_low", "Five-year low", unit, DataClass.DERIVED),
        normal_high=line_from(high, "normal_high", "Five-year high", unit, DataClass.DERIVED), model_version=bundle.version, trained_through=bundle.card["trained_through"],
        intervals=W.intervals({p.horizon: [entries[p.horizon]["test"]] for p in f.points if p.model == entries[p.horizon]["chosen"]}))      # the card has no coverage for a rule that took over


def _no_fan(measure: str, product: str, region: str, target: Target | None, reason: str) -> FanResponse:
    return FanResponse(available=False, reason=reason, measure=measure, product=product, region=region, key=target.key if target else None, unit=target.unit if target else None,
                       name=target.name if target else f"{MEASURES[measure]}, {PRODUCTS[product].name}, {REGIONS[region].name}")


def _seasonal_band(fb: FeatureBuilder, target: Target, weeks: int) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Five-year low, high and average for the weeks on the chart and the weeks being forecast."""
    values, last = fb.grid(target.key), max(HORIZONS)
    now, ahead = fb._earlier(target.key, values), fb._earlier(target.key, values, last)
    dates = fb.weeks[-weeks:].append(pd.DatetimeIndex(fb.weeks[-last:] + pd.Timedelta(weeks=last)))
    years = np.vstack([now[-weeks:], ahead[-last:]])
    enough = np.sum(~np.isnan(years), axis=1) >= 3
    filled = np.where(enough[:, None], years, 0.0)
    pick = lambda fn: pd.Series(np.where(enough, fn(filled, axis=1), np.nan), index=dates)
    return pick(np.nanmin), pick(np.nanmax), pick(np.nanmean)


def _fan_point(f: W.Fan, p: W.Point, entry: dict, actual: float | None) -> FanPoint:
    model, test = M.MODELS[p.model], entry["test"]
    in_use_miss = test["mae"] if p.model == entry["chosen"] else test["rule_mae"]
    misses = {k: a["mae"] for k, a in entry["against"].items()} | {entry["chosen"]: test["mae"]}
    return FanPoint(
        horizon=p.horizon, date=f"{p.week:%Y-%m-%d}", value=Quantity(value=p.value, unit=f.target.unit, data_class=DataClass.FORECAST, ref=forecast_ref(f.target.key, p.week, p.horizon), period=f"{p.week:%Y-%m-%d}", note=model.name),
        change=p.value - f.last, low80=p.low[0.80], high80=p.high[0.80], low95=p.low[0.95], high95=p.high[0.95], normal=p.normal, model=model.name, model_how=model.how, is_rule=model.baseline,
        verdict=W.verdict(entry, X.corrected().get((entry["key"], entry["horizon"]))), average_miss=in_use_miss, rules=[ForecastRule(id=k, name=M.MODELS[k].name, how=M.MODELS[k].how, value=v, average_miss=misses.get(k)) for k, v in p.rules.items()],
        drivers=[ForecastDriver(id=k, name=W.GROUP_NAMES[k], effect=v) for k, v in p.drivers.items()], actual=actual)


# ---------------------------------------------------------------------------
# How the forecasts were tested
# ---------------------------------------------------------------------------
class RuleComparison(Model):
    id: str
    name: str
    average_miss: Number
    gain_pct: Number                # how much smaller the forecast's average miss is. Negative: the rule did better.
    p_value: Number                 # Diebold-Mariano test of this one comparison, not corrected for the number of forecasts


class ValidationRow(Model):
    key: str
    name: str
    product: str
    region: str
    unit: str
    horizon: int
    model: str                      # the method in use now
    tested: str                     # the method chosen on 2015 to 2021. Every error below is for this one.
    members: list[str]              # the models behind an average
    is_rule: bool
    switched: bool                  # True when the live forecast now uses the simple rule, because it did better in the test
    n: int
    average_miss: Number            # mean absolute error
    rmse: Number
    bias: Number                    # positive: forecasts were too high
    direction: Number               # share of rises and falls called correctly
    cover80: Number
    cover95: Number
    width80: Number
    rule: str                       # the simple rule that was hardest to beat since 2022
    rule_miss: Number
    gain_pct: Number                # how much smaller the average miss is than that of this rule
    p_value: Number                 # of this one comparison
    p_corrected: Number             # the same, corrected for the number of weekly forecasts tested (Benjamini and Hochberg)
    clear: bool                     # better than every simple rule, and by more than luck after that correction
    choose_miss: Number             # average miss in 2015 to 2021: of the method, and of the rule that was best in those years
    choose_rule_miss: Number
    against: list[RuleComparison]
    verdict: str


class ValidationGroup(Model):
    id: str
    name: str
    forecasts: int                  # series and horizons in the group
    gain_pct: Number                # typical gain over the simple rule that was hardest to beat since 2022
    better: int                     # beat every simple rule
    clearly_better: int             # and by more than luck, after the correction for the number of forecasts tested
    rules_in_use: int
    direction: Number
    cover80: Number
    cover95: Number


class ModelScore(Model):
    id: str
    name: str
    how: str
    is_rule: bool
    horizon: int
    period: str                     # choose or test
    n: int
    average_miss: Number
    rmse: Number
    bias: Number
    direction: Number
    cover80: Number
    cover95: Number


class Score(Model):
    """How one model did at one horizon since 2022, over every series asked for."""

    id: str
    name: str
    is_rule: bool
    horizon: int
    series: int
    relative_miss: Number           # its average miss divided by that of the best simple rule since 2022. Below 1 is better.
    wins: int                       # series on which it had the smallest average miss
    best: bool                      # smallest relative miss among models that cover every series


class ValidationHistory(Model):
    """Every forecast for one series at one horizon, by the week it was for."""

    horizon: int
    unit: str
    actual: Line
    forecast: Line
    low80: Line
    high80: Line
    rule: Line


class ValidationResponse(Model):
    measure: str
    measure_name: str
    summary: str
    choose_years: list[int]
    test_start: str
    test_end: str
    trained_at: str
    model_version: str
    dataset_version: str
    features: list[str]
    rows: list[ValidationRow]
    by_horizon: list[ValidationGroup]
    by_product: list[ValidationGroup]
    by_region: list[ValidationGroup]
    scoreboard: list[Score]
    models: list[ModelScore]        # every model, for the series asked for
    history: ValidationHistory | None = None
    unavailable: dict[str, str]     # series without a forecast, with the reason
    note: str | None = None
    method: str = W.METHOD
    intervals: str = W.INTERVALS
    limitations: list[str] = list(W.LIMITATIONS)
    data_class: DataClass = DataClass.DERIVED  # of every score. The lines of the history bring their own


@router.get("/forecast/validation", response_model=ValidationResponse)
def validation(repo: RepoAt, measure: str = Query("stocks", description=f"One of {', '.join(MEASURES)}"),
               product: str | None = Query(None, description="Give a product and a region to see every model for one series"), region: str | None = Query(None),
               horizon: int = Query(4, description="Horizon of the history, in weeks: 1, 4, 8 or 12")) -> ValidationResponse:
    """How good each forecast has been since 2022, against every simple rule."""
    if measure not in MEASURES:
        raise LookupError(f"Unknown measure: {measure}. Choose from {', '.join(MEASURES)}.")
    if horizon not in HORIZONS:
        raise ValueError(f"Choose a horizon of {', '.join(map(str, HORIZONS))} weeks.")
    if product and product not in PRODUCTS or region and region not in REGIONS:
        raise LookupError(f"Unknown product or region: {product or region}.")
    return _validation(repo, measure, product, region, horizon, Registry().stamp())


@answer(32)
def _validation(repo: Repo, measure: str, product: str | None, region: str | None, horizon: int, stamp: tuple[str, ...]) -> ValidationResponse:
    bundle = Registry().current(measure)
    card = bundle.card
    entries = [e for e in card["models"] if product in (None, e["product"]) and region in (None, e["region"])]
    rows = [_validation_row(e) for e in entries]
    one = find_target(measure, product, region) if product and region else None
    known = one is not None and one.key not in card["unavailable"]
    last = pd.Timestamp(card["trained_through"])
    replay = None if repo.as_of is None or repo.latest_period("W") >= last else WHOLE_TEST
    return ValidationResponse(
        measure=measure, measure_name=MEASURES[measure], summary=_validation_summary(measure, rows), choose_years=card["choose_years"], test_start=card["test_start"],
        test_end=card["trained_through"], trained_at=card["created_at"], model_version=bundle.version, dataset_version=card["dataset_version"], features=list(dict.fromkeys(FEATURES[f][0] for f in card["features"])),
        rows=rows, by_horizon=_grouped(rows, "horizon", lambda h: f"{h} week{'s' if h > 1 else ''} ahead"), by_product=_grouped(rows, "product", lambda p: PRODUCTS[p].name),
        by_region=_grouped(rows, "region", lambda r: REGIONS[r].name), scoreboard=_scoreboard(bundle, entries), models=_model_scores(bundle, one.key) if known else [], history=_validation_history(repo, bundle, one, horizon) if known else None,
        unavailable=card["unavailable"], note=replay, intervals=W.intervals({h: [e["test"] for e in entries if e["horizon"] == h] for h in HORIZONS}))


def _validation_row(e: dict) -> ValidationRow:
    t, name, hardest, corrected = e["test"], lambda m: M.MODELS[m].name, W.hardest_rule(e), X.corrected().get((e["key"], e["horizon"]))
    return ValidationRow(
        key=e["key"], name=e["name"], product=e["product"], region=e["region"], unit=e["unit"], horizon=e["horizon"], model=name(e["model"]), tested=name(e["chosen"]), members=[name(m) for m in e["members"]],
        is_rule=M.MODELS[e["model"]].baseline, switched=e["switched"], n=t["n"], average_miss=t["mae"], rmse=t["rmse"], bias=t["bias"], direction=t["direction"], cover80=t["cover80"], cover95=t["cover95"],
        width80=t["width80"], rule=name(hardest.rule), rule_miss=hardest.miss, gain_pct=hardest.gain_pct, p_value=hardest.p_value, p_corrected=corrected, clear=hardest.clear(corrected),
        choose_miss=e["choose"]["mae"], choose_rule_miss=e["choose"]["rule_mae"], verdict=W.verdict(e, corrected),
        against=[RuleComparison(id=k, name=name(k), average_miss=a["mae"], gain_pct=a["gain_pct"], p_value=a["p_value"]) for k, a in e["against"].items()])


def _grouped(rows: list[ValidationRow], field: str, label) -> list[ValidationGroup]:
    out = []
    for value in dict.fromkeys(getattr(r, field) for r in rows):
        part = [r for r in rows if getattr(r, field) == value]
        mean = lambda name: float(np.nanmean([np.nan if getattr(r, name) is None else getattr(r, name) for r in part])) if any(getattr(r, name) is not None for r in part) else None
        # Ratios are averaged on a log scale, so that half and double cancel out.
        gain = 100 * (1 - float(np.exp(np.mean([np.log(r.average_miss / r.rule_miss) for r in part]))))
        better = [r for r in part if r.gain_pct > 0]
        out.append(ValidationGroup(id=str(value), name=label(value), forecasts=len(part), gain_pct=gain, better=len(better), clearly_better=sum(r.clear for r in better),
                                   rules_in_use=sum(r.is_rule for r in part), direction=mean("direction"), cover80=mean("cover80"), cover95=mean("cover95")))
    return out


def _scoreboard(bundle, entries: list[dict]) -> list[Score]:
    """Every model against the best simple rule, by horizon. Ratios are averaged on a log scale."""
    table = bundle.table("metrics", filters=[("period", "==", "test")])
    miss = table.pivot(index=["horizon", "key"], columns="model", values="mae")
    out = []
    for h in dict.fromkeys(e["horizon"] for e in entries):
        part = [e for e in entries if e["horizon"] == h]
        scores = miss.loc[[(h, e["key"]) for e in part]].dropna(axis=1, how="all")
        ratio = np.exp(np.log(scores.div([W.hardest_rule(e).miss for e in part], axis=0)).mean())
        winner = ratio[scores.notna().all()].idxmin()
        wins = scores.idxmin(axis=1).value_counts()
        out += [Score(id=m, name=M.MODELS[m].name, is_rule=M.MODELS[m].baseline, horizon=h, series=int(scores[m].notna().sum()), relative_miss=ratio[m], wins=int(wins.get(m, 0)), best=m == winner) for m in ratio.sort_values().index]
    return out


def _validation_summary(measure: str, rows: list[ValidationRow]) -> str:
    if not rows:
        return "There is no forecast for this choice."
    better, clear, rules = sum(r.gain_pct > 0 for r in rows), sum(r.clear for r in rows), sum(r.is_rule for r in rows)
    cover = [r.cover80 for r in rows if r.cover80 is not None]
    text = f"{MEASURES[measure]}: since 2022, {better or 'none'} of {len(rows)} forecasts {'has' if better < 2 else 'have'} beaten every simple rule."
    if better and not clear:
        text += f" The gain{'s' if better > 1 else ''} on the best of those rules {'are' if better > 1 else 'is'} small enough to be luck."
    if clear:
        # The test compares with one rule, the one with the smallest miss. It does not say that the gain on each of the others is clear too.
        text += f" In {clear} of them, the gain on the best of those rules is unlikely to be luck."
        # Many comparisons let some lucky ones through, so the count is corrected. The reader must be able to look the method up.
        text += f" This count allows for all {sum(p is not None for p in X.corrected().values())} weekly forecasts tested, by the method of Benjamini and Hochberg."
    text += f" {rules} now use{'s' if rules == 1 else ''} a simple rule." if rules else ""
    return text + (f" The 80% range held the outcome {100 * np.mean(cover):.0f}% of the time." if cover else "")


def _model_scores(bundle, key: str) -> list[ModelScore]:
    table = bundle.table("metrics", filters=[("key", "==", key)])
    return [ModelScore(id=r.model, name=M.MODELS[r.model].name, how=M.MODELS[r.model].how, is_rule=M.MODELS[r.model].baseline, horizon=r.horizon, period=r.period, n=r.n, average_miss=r.mae, rmse=r.rmse,
                       bias=r.bias, direction=r.direction, cover80=r.cover80, cover95=r.cover95) for r in table.sort_values(["horizon", "period", "mae"]).itertuples()]


def _validation_history(repo: Repo, bundle, target: Target, horizon: int) -> ValidationHistory | None:
    entry = bundle.entry(target.key, horizon)
    if entry is None:
        return None
    t = W.past_forecasts(repo, bundle, target.key, horizon)
    model, scale, hardest = t[entry["chosen"]].astype(float), t["scale"], W.hardest_rule(entry).rule
    weeks = pd.DatetimeIndex(t["week"])
    radius = V.walk_forward_radii(((model - t["actual"]) / scale).to_numpy(), _release_times("W", weeks), _release_times("W", weeks + pd.Timedelta(weeks=horizon)))[0.80] * scale
    at = pd.DatetimeIndex(t["target_week"])
    line = lambda values, id, name, cls: line_from(pd.Series(np.asarray(values, dtype=float), index=at), id, name, target.unit, cls)
    return ValidationHistory(horizon=horizon, unit=target.unit, actual=line(t["actual"], "actual", "Reported", DataClass.REPORTED), forecast=line(model, "forecast", f"Forecast made {horizon} weeks before", DataClass.FORECAST),
                             low80=line((model - radius).clip(lower=0), "low80", "80% range, low", DataClass.FORECAST), high80=line(model + radius, "high80", "80% range, high", DataClass.FORECAST),
                             rule=line(t[hardest], "rule", M.MODELS[hardest].name, DataClass.FORECAST))


# ---------------------------------------------------------------------------
# Forward balance
# ---------------------------------------------------------------------------
class ForwardMonth(Model):
    month: str
    kind: str                       # reported, estimated (already over, from weekly data) or forecast
    lead: int | None = None         # months after the month of the latest weekly report
    covered: Number = None          # share of the month's days that weekly reports cover
    data_class: DataClass = DataClass.DERIVED


class ForwardCell(Model):
    value: Number
    data_class: DataClass
    ref: str | None = None
    low80: Number = None
    high80: Number = None
    low95: Number = None
    high95: Number = None
    before: Number = None           # the line's own forecast, before the balance was made to add up
    normal: Number = None           # five-year average for the month
    steo: Number = None             # EIA's outlook, where it publishes the same line
    other_classes: OtherClasses = {"normal": DataClass.DERIVED, "steo": DataClass.FORECAST}


class ForwardAccuracy(Model):
    """Errors since 2022 of the pattern chosen on 2015 to 2021, also where the live forecast has since switched to a rule."""

    lead: int
    n: int
    average_miss: Number
    miss_before: Number             # before balancing
    rule: str                       # the simple rule that was hardest to beat since 2022
    rule_miss: Number
    gain_pct: Number                # how much smaller the average miss is than that of this rule. Negative: the rule did better.
    cover80: Number
    data_class: DataClass = DataClass.DERIVED


class ForwardRow(Model):
    id: str
    label: str
    side: str                       # supply, disposition, position or context
    sign: int
    unit: str
    how: str | None = None          # how the line moves beyond the weekly data
    switched: bool = False          # True when a simple rule took over, because it has done better since 2022
    rule_from: str | None = None    # closing stocks: the month from which the rule applies. The weekly forecasts carry the months before
    note: str = ""
    cells: list[ForwardCell]        # one for each month, in the order of ``months``
    accuracy: list[ForwardAccuracy] = []


class ForwardChecks(Model):
    """The largest gap left in the balance, in kb/d. All should be zero."""

    balance: Number
    net_receipts: Number
    regions: Number
    data_class: DataClass = DataClass.DERIVED


class ForwardResponse(Model):
    available: bool
    reason: str | None = None
    product: str
    region: str
    name: str
    made_at: str | None = None
    last_week: str | None = None
    last_month: str | None = None
    live: bool = False              # False for a past date
    basis: str = ""
    summary: str = ""
    months: list[ForwardMonth] = []
    rows: list[ForwardRow] = []
    checks: ForwardChecks | None = None
    stocks: list[Line] = []         # chart: reported, forecast, bands, five-year average and EIA's outlook
    left_out: list[str] = []        # lines with no barrels in the last year
    steo_issued: str | None = None
    steo_note: str | None = None
    model_version: str | None = None
    trained_through: str | None = None
    method: str = F.METHOD
    limitations: list[str] = list(F.LIMITATIONS)


@router.get("/forecast/forward-balance", response_model=ForwardResponse)
def forward_balance(repo: RepoAt, product: ProductId, region: RegionId) -> ForwardResponse:
    """The monthly balance six months ahead. Every line adds up, and EIA's own outlook is beside it where one exists."""
    return _forward(repo, product, region, (*Registry("forward").stamp(), *Registry().stamp()))


@answer(128)
def _forward(repo: Repo, product: str, region: str, stamp: tuple[str, ...]) -> ForwardResponse:
    name = f"{PRODUCTS[product].name}, {REGIONS[region].name}"
    first = Registry("forward").current("balance").card["choose_years"][0]
    reason = None
    if product not in FORECAST_PRODUCTS:
        *names, last = (PRODUCTS[p].name.lower() for p in FORECAST_PRODUCTS)
        reason = f"BARREL has a forward balance for {', '.join(names)} and {last}. It has none for {PRODUCTS[product].in_text}."
    elif region not in FORECAST_REGIONS:
        reason = f"BARREL has a forward balance for the United States and the five PADDs. EIA does not publish a full balance for {REGIONS[region].name}."
    elif repo.latest_period("W") < pd.Timestamp(first, 1, 1):
        reason = f"The first forward balance is from January {first}. The test needs the years before that."
    if reason:
        return ForwardResponse(available=False, reason=reason, product=product, region=region, name=name)
    f, balance, look = X.forward(repo, product), B.get_balance(repo, product, region, "M"), S.outlook(repo, product, region)
    past = balance.values.index[balance.values.index <= f.last_month][-REPORTED_MONTHS:]
    months = [ForwardMonth(month=f"{m:%Y-%m-%d}", kind="reported") for m in past]
    months += [ForwardMonth(month=f"{m:%Y-%m-%d}", kind="estimated" if o else "forecast", lead=int(lead), covered=c) for m, o, lead, c in zip(f.months, f.over, f.leads, f.covered)]
    history = _forward_history(repo, balance, region)
    rows, left_out = _forward_rows(f, balance, history, look, region, past)
    headline = "stocks_commercial" if product == "CRUDE" else "stocks_end"
    week, bundle = f.origin, f.bundle
    done = [f"{m:%B}" for m, o in zip(f.months, f.over) if o]
    basis = f"Built from the weekly report to {week.day} {week:%B %Y} and the monthly balance for {f.last_month:%B %Y}."
    basis += f" {' and '.join(done)} {'are over and come' if len(done) > 1 else 'is over and comes'} from weekly reports, or from the usual pattern of a line without one." if done else ""
    basis += "" if f.live else f" {WHOLE_TEST}"
    basis += "" if week >= V.TEST_START else " This date is in the years used to choose the pattern for each line, so the forecast may look a little better than it should."
    return ForwardResponse(
        available=True, product=product, region=region, name=name, made_at=f.made_at.isoformat(), last_week=f"{week:%Y-%m-%d}", last_month=f"{f.last_month:%Y-%m-%d}", live=f.live, basis=basis,
        summary=_forward_summary(f, history[headline], look, region, headline, next(r.accuracy for r in rows if r.id == headline)), months=months, rows=rows, checks=ForwardChecks(**f.checks), stocks=_forward_chart(f, history[headline], look, region, headline),
        left_out=left_out, steo_issued=None if look.issued is None else look.issued.isoformat(), steo_note=look.reason, model_version=bundle.version, trained_through=bundle.card["trained_through"])


REPORTED_MONTHS = 3
ACCURACY_LEADS = (1, 3, 6)
#: What a reader must know about the average of a line that has changed its meaning.
CHANGED = {("CRUDE", "adjustments"): " Until December 2021 this line also held the transfers to crude oil supply. A five-year average that reaches back that far is too high."}


def _forward_history(repo: Repo, balance: B.Balance, region: str) -> pd.DataFrame:
    """Published months for every row on screen, including two that the balance itself does not hold."""
    out = balance.values.copy()
    if balance.product == "CRUDE":
        out["stocks_commercial"] = repo.get(f"M.stocks_commercial.CRUDE.{region}").reindex(out.index)
    out[S.NET_IMPORTS] = out["imports"] - out["exports"]            # blank if either is, because a missing month is not a zero
    return out


def _forward_rows(f: F.Forward, balance: B.Balance, history: pd.DataFrame, look: S.Outlook, region: str, past: pd.DatetimeIndex) -> tuple[list[ForwardRow], list[str]]:
    """Workbook rows in balance order: reported months first, then the forecast."""
    product, idle = f.product, {r.id for i, r in enumerate(f.rows) if f.idle[FORECAST_REGIONS.index(region), i]}
    shown = {*f.items, "stocks_begin", "total_supply", "total_disposition", "days_supply"} - idle
    scores = f.bundle.table("metrics", filters=[("product", "==", product), ("region", "==", region), ("period", "==", "test"), ("lead", "in", list(ACCURACY_LEADS))])

    def row(id: str, label: str, side: str, sign: int, unit: str, note: str = "") -> ForwardRow:
        normal = _month_average(history[id], past.append(f.months))
        cells = [ForwardCell(value=history[id].get(m), data_class=_forward_class(balance, id), ref=_forward_ref(balance, id, m, region), normal=normal[k]) for k, m in enumerate(past)]
        steo, tested, values = look.values.get(id, pd.Series(dtype=float)), id in f.items, f.row(region, id)
        for k, m in enumerate(f.months):
            band = {f"{side_}{100 * level:.0f}": f.series(region, id, of[level])[k] for level in V.LEVELS for side_, of in (("low", f.low), ("high", f.high))} if tested else {}
            cells.append(ForwardCell(value=values[k], data_class=DataClass.ESTIMATED if f.over[k] else DataClass.FORECAST, ref=month_ref(product, region, id, m, f.origin), before=f.series(region, id, f.before)[k] if tested else None,
                                     normal=normal[len(past) + k], steo=steo.get(m), **band))
        tests = [(s, *F.hardest_rule(s)) for s in scores[scores["item"] == id].sort_values("lead").itertuples()]
        accuracy = [ForwardAccuracy(lead=s.lead, n=s.n, average_miss=s.mae, miss_before=s.mae_before, rule=F.rule_name(rule, id), rule_miss=miss, gain_pct=100 * (1 - s.mae / miss) if miss else None,
                                    cover80=s.cover80) for s, rule, miss in tests]
        switched = f.uses_rule(region, id)
        return ForwardRow(id=id, label=label, side=side, sign=sign, unit=unit, how=f.how(region, id), switched=switched, rule_from=f"{f.rule_month:%Y-%m-%d}" if switched and id in {"stocks_end", "stocks_commercial"} else None, note=note, cells=cells, accuracy=accuracy)

    rows = [row(r.id, r.label, r.side, r.sign, balance.unit(r.id), r.note + CHANGED.get((product, r.id), "")) for r in balance.rows if r.id in shown]
    if product == "CRUDE":
        total = next(i for i, r in enumerate(rows) if r.id == "stocks_end")          # "of which" has to stand under the figure that it is a part of
        rows.insert(total + 1, row("stocks_commercial", "of which commercial stocks", B.POSITION, 0, "MMbbl", "Ending stocks without the Strategic Petroleum Reserve."))
    if region == "US":
        rows.append(row(S.NET_IMPORTS, "Net imports", B.CONTEXT, 0, "kb/d", "Imports minus exports. EIA's outlook gives only this net figure."))
    return rows, [r.label for r in f.rows if r.id in idle and r.id in balance.values]


def _forward_class(balance: B.Balance, id: str) -> DataClass:
    return balance.row(id).data_class if id in balance.values else DataClass.REPORTED if id == "stocks_commercial" else DataClass.DERIVED


def _forward_ref(balance: B.Balance, id: str, month: pd.Timestamp, region: str) -> str | None:
    if id in balance.values:
        return balance_ref(balance, id, month)
    return series_ref(f"M.stocks_commercial.CRUDE.{region}", month) if id == "stocks_commercial" else None


def _month_average(s: pd.Series, months: pd.DatetimeIndex) -> np.ndarray:
    """The average of the same month in the five years before. NaN where too few of them are published."""
    number = lambda dates: dates.year * 12 + dates.month
    known = pd.Series(s.to_numpy(dtype=float), index=number(s.index))
    years = np.stack([known.reindex(number(months) - 12 * y).to_numpy() for y in range(1, 6)])
    count = np.isfinite(years).sum(axis=0)
    return np.where(count >= Spec().min_years, np.nansum(years, axis=0) / np.maximum(count, 1), np.nan)


def _forward_summary(f: F.Forward, history: pd.Series, look: S.Outlook, region: str, item: str, accuracy: list[ForwardAccuracy]) -> str:
    end, value = f.months[-1], f.series(region, item)[-1]
    what = "commercial crude" if f.product == "CRUDE" else PRODUCTS[f.product].short.lower()
    text = f"BARREL {'expects' if f.live else 'expected'} {REGIONS[region].short} {what} stocks to end {end:%B %Y} at {W.size(value, 'MMbbl')}"
    normal = _month_average(history, f.months[-1:])[0]
    text += "." if np.isnan(normal) else f", {W.size(abs(value - normal), 'MMbbl')} {'above' if value > normal else 'below'} the five-year average."
    low, high = f.series(region, item, f.low[0.80])[-1], f.series(region, item, f.high[0.80])[-1]
    text += f" There {'is' if f.live else 'was'} an 80% chance of a figure between {W.size(low, 'MMbbl')} and {W.size(high, 'MMbbl')}." if np.isfinite(low) else ""
    steo = look.values.get(item, pd.Series(dtype=float)).get(end)
    text += f" EIA's own outlook has {W.size(steo, 'MMbbl')}." if steo is not None and pd.notna(steo) else ""
    tested = next((a for a in accuracy if a.lead == f.leads[-1] and a.gain_pct is not None and a.gain_pct < -0.5), None)
    if f.uses_rule(region, item):                                    # the rule that sets the figure did best from 2015 to 2021. Another one can have done better since, and a reader must not take that one for it
        used = list(F.STOCK_RULES)[f.stock_rule[FORECAST_REGIONS.index(region)]]
        text += f" A simple rule takes over from {f.rule_month:%B %Y} on, step by step: {F.STOCK_RULES[used]}. In months {F.STOCK_RULE_FROM} to {F.AHEAD} it has missed less since 2022 than BARREL's own path."
        if tested and tested.rule != F.rule_name(used, item):
            text += f" Another simple rule ({tested.rule.lower()}) has missed even less {tested.lead} months ahead: {W.size(tested.rule_miss, 'MMbbl')} on average, against {W.size(tested.average_miss, 'MMbbl')} for that path."
    elif tested and f.live:                                          # the headline must not hide that a rule anybody can apply did better. On a past date nobody knew that yet
        text += f" Since 2022 a simple rule (the {tested.rule.lower()}) has been closer {tested.lead} months ahead, with an average miss of {W.size(tested.rule_miss, 'MMbbl')} against {W.size(tested.average_miss, 'MMbbl')}."
    return text


def _forward_chart(f: F.Forward, history: pd.Series, look: S.Outlook, region: str, item: str) -> list[Line]:
    reported = history[: f.last_month].dropna().tail(60)
    joined = lambda of: pd.concat([reported.tail(1), pd.Series(f.series(region, item, of), index=f.months)])      # starts at the last reported point
    calendar = reported.index.append(f.months)
    out = [line_from(reported, "history", "Reported", "MMbbl", DataClass.REPORTED), line_from(joined(f.value), "forecast", "BARREL forecast", "MMbbl", DataClass.FORECAST)]
    out += [line_from(joined(of[level]), f"{side}{100 * level:.0f}", f"{100 * level:.0f}% range, {side}", "MMbbl", DataClass.FORECAST) for level in V.LEVELS for side, of in (("low", f.low), ("high", f.high))]
    out.append(line_from(pd.Series(_month_average(history, calendar), index=calendar), "normal", "Five-year average", "MMbbl", DataClass.DERIVED))
    if item in look.values:
        steo = look.values[item]
        out.append(line_from(steo[(steo.index > f.last_month) & (steo.index <= f.months[-1])], "steo", "EIA outlook (STEO)", "MMbbl", DataClass.FORECAST))
    return out
