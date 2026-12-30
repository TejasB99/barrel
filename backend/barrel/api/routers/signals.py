"""Market signals: tightness, alerts, regimes and similar periods.

The analytics do the work. This file checks the request, caches the answer and gives every
number its unit and class.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

import pandas as pd
from fastapi import APIRouter, Depends, Query, Response
from pydantic import Field

from ...analytics import analogs as N
from ...analytics import anomalies as A
from ...analytics import regimes as G
from ...analytics import signal_features as F
from ...analytics import tightness as T
from ...analytics import tightness_context as TC
from ...analytics.lineage import score_ref
from ...core.calendar import release_for
from ...core.taxonomy import CORE_PRODUCTS, PRODUCTS, REGIONS, DataClass
from ...store.repo import Repo
from ..deps import ProductId, RegionId, RepoAt, answer, memo
from ..schemas import Model, Number, OtherClasses, Quantity

router = APIRouter(prefix="/signals", tags=["signals"])

SCORE = "score, 0 to 100"
At = Annotated[date | None, Query(description="Week to look at (YYYY-MM-DD). The latest week on or before it is used.")]
Weights = Annotated[str | None, Query(description="Weights such as inventories:50,cover:20,momentum:30. Leave out for the documented weights.", max_length=200)]


def with_history(repo: RepoAt) -> Repo:
    """The dataset, refused while it is the small reference set. Six weeks have no normal range, so an empty list of alerts would read as a calm market."""
    if repo.reference_set:
        raise LookupError(f"BARREL shows its small reference set, {repo.reference_set}. A signal compares a week with earlier years, so it needs the full data. Run refresh.ps1 first.")
    return repo


Full = Annotated[Repo, Depends(with_history)]


# ---------------------------------------------------------------------------
# What exists for a market
# ---------------------------------------------------------------------------
class SignalTraining(Model):
    """How old the stored models or the stored test behind a signal are. Always show ``note``. Make it stand out unless ``state`` is "up to date"."""

    fitted: Annotated[bool, Field(description="False where nothing is fitted and only a test is stored: the tightness score and similar periods")]
    state: Literal["up to date", "due", "overdue"]
    trained_at: str
    trained_to: Annotated[str, Field(description="The last week that the training or the test used")]
    note: str
    command: Annotated[str, Field(description="What the user runs to renew it. BARREL never does so by itself")]


class SignalView(Model):
    """Whether one kind of signal exists for a market, and how old what is stored for it is."""

    id: Literal["tightness", "anomalies", "regimes", "analogs"]
    available: bool
    reason: str | None                      # why it does not exist
    product: str                            # the nearest market that has it, which is this one if it exists
    region: str
    start: date                             # the first week it can answer for in that market
    training: Annotated[SignalTraining | None, Field(description="None where nothing is stored for that market")] = None


class SignalCoverage(Model):
    product: str
    region: str
    views: list[SignalView]


@router.get("/coverage", response_model=SignalCoverage)
def coverage(repo: RepoAt, product: ProductId, region: RegionId) -> SignalCoverage:
    """Which signals exist for one market, why the others do not, and where to look instead."""
    views, short = [], _why_not(with_history, repo)
    for name, check, start in (("tightness", T.check, lambda p, r: T.HISTORY_START), ("anomalies", A.check, lambda p, r: A.HISTORY_START),
                               ("regimes", G.check, G.first_week), ("analogs", N.check, lambda p, r: N.FIRST_WEEK if short else N.first_week(repo, p, r))):
        reason = short or _why_not(check, product, region)
        # The wider region first, then the wider product, then the main products.
        near = next((p, r) for p in dict.fromkeys([*_chain(PRODUCTS, product), *CORE_PRODUCTS]) for r in _chain(REGIONS, region) if _why_not(check, p, r) is None)
        stored = _stored(name, *near)
        views.append(SignalView(id=name, available=reason is None, reason=reason, product=near[0], region=near[1], start=start(*near), training=SignalTraining(**F.training_age(repo, *stored)) if stored else None))
    return SignalCoverage(product=product, region=region, views=views)


def _stored(view: str, product: str, region: str) -> tuple | None:
    """(when it was made, the newest week at the time, whether models were fitted) for what one signal keeps on disk. Regimes add the last week that they learned from."""
    if view == "regimes":
        return G.trained(product, region)
    if view == "anomalies":
        model = A.mix_model()
        return (model["created_at"], model["trained_to"], True) if model else None
    test = N.tests() if view == "analogs" else T.stored_test()
    if not test or f"{product}.{region}" not in test["markets"]:
        return None
    return test["created_at"], N.validation(product, region)[0]["tested_to"] if view == "analogs" else test["trained_to"], False


def _why_not(check, *about) -> str | None:
    try:
        check(*about)
    except (ValueError, LookupError) as e:
        return str(e)
    return None


def _chain(table: dict, key: str) -> list[str]:
    """An id and everything it belongs to, nearest first."""
    out = [key]
    while parent := table[out[-1]].parent:
        out.append(parent)
    return out


# ---------------------------------------------------------------------------
# Tightness
# ---------------------------------------------------------------------------
class TightnessBand(Model):
    id: str
    label: str
    upper: float                            # scores below this edge fall in the band


class TightnessPart(Model):
    id: str
    label: str
    value: Quantity
    average: Number                         # same week in the last five years, in the unit of the value
    difference: Number
    percentile: Number                      # percent of comparable weeks below this one
    tightness: Number                       # the same percentile, turned so that 100 is tight
    weight: Number                          # percent, as chosen
    effective_weight: Number                # percent, after parts without data drop out
    points: Number                          # added to 50 when positive, taken away when negative
    points_change_4w: Number
    definition: str
    why: str
    sentence: str
    key: str | None                         # published series to chart, if there is one


class TightnessTrial(Model):
    id: str
    label: str
    score: Number
    weights: dict[str, float]               # percent, so that a reader can apply the trial to every market


class TightnessSensitivity(Model):
    """How far the score moves under other weights."""

    low: Number                             # 5th percentile over random weight sets
    high: Number                            # 95th percentile
    minimum: Number
    maximum: Number
    same_band: Number                       # percent of random weight sets that give the same band
    same_side: Number                       # percent that stay on the same side of 50
    sets: int
    without: list[TightnessTrial]           # the score when one part is left out
    alternatives: list[TightnessTrial]


class TightnessSpread(Model):
    """Every weekly score since 2010, and where this week stands."""

    edges: list[float]
    counts: list[int]
    weeks: int
    start: str | None
    percentile: Number
    highest: Number
    highest_at: str | None
    lowest: Number
    lowest_at: str | None


class TightnessLink(Model):
    weeks: int
    correlation: Number                     # rank correlation, -1 to 1
    low: Number                             # 95% range from a block bootstrap
    high: Number


class TightnessPriceTest(Model):
    """What the score has said about prices. It shows why the score is not a price signal."""

    price: str
    spread: str
    horizon_weeks: int
    tested_to: str
    next_price: TightnessLink               # score against the percent price change over the horizon
    next_spread: TightnessLink              # score against the change in the spread over the horizon
    spread_now: TightnessLink               # score against the spread in the same week, both seasonal
    later_sentence: str
    now_sentence: str


class ReadingInput(Model):
    """A figure behind a reading."""

    label: str
    value: Number
    unit: str
    data_class: DataClass
    ref: str | None


class TightnessReading(Model):
    """A reading that stands beside the score and not inside it. Show its percentile, and ``left_out`` with ``test`` as the reason."""

    id: Literal["utilization", "dependence", "disruptions", "price"]
    label: str
    value: Quantity
    average: Number                         # same week in the last five years, in the unit of the value
    percentile: Annotated[Number, Field(description="Percent of comparable weeks below this one")]
    tightness: Annotated[Number, Field(description="The same percentile, turned so that 100 is tight")]
    score_with: Annotated[Number, Field(description="This week's score if the reading had a tenth of the weight")]
    sentence: str
    why: Annotated[str, Field(description="Why this end is tight")]
    left_out: Annotated[str, Field(description="Why it is not in the score")]
    test: Annotated[str | None, Field(description="What a tenth of the weight would have changed since 2010. None where there is no test")]
    definition: Annotated[str, Field(description="How the value is made")]
    inputs: Annotated[list[ReadingInput], Field(description="What it is made of. Empty where there is no value, and for disruptions, which ``sentence`` names")]


class TightnessInput(Model):
    """One of the twelve inputs that were considered for the score, and what became of it."""

    id: str
    label: str
    part: Annotated[str | None, Field(description="The part of the score that holds it. None when it stands beside the score, in ``context``")]
    note: str


class TightnessPath(Model):
    dates: list[str]
    score: list[Number]
    low: list[Number]                       # range under random weight sets
    high: list[Number]
    coverage: list[Number]                  # percent of the weight that has data
    points: dict[str, list[Number]]         # by part. The points and 50 add up to the score


class TightnessDetail(Model):
    product: str
    region: str
    title: str
    at: str
    score: Quantity
    band: str | None
    band_label: str
    headline: str
    change_1w: Number                       # points
    change_4w: Number
    change_52w: Number
    usual_change_1w: Number                 # typical size of a move, in points
    usual_change_4w: Number
    coverage: Number
    coverage_note: str
    parts: list[TightnessPart]
    weights: dict[str, float]               # percent
    default_weights: dict[str, float]
    sensitivity: TightnessSensitivity
    distribution: TightnessSpread
    price_test: TightnessPriceTest | None
    context: Annotated[list[TightnessReading], Field(description="Refinery utilization, dependence on other regions, disruptions and the regional price: beside the score, with the reason why each is left out")]
    inputs: Annotated[list[TightnessInput], Field(description="All twelve inputs that were considered for the score")]
    history: TightnessPath
    bands: list[TightnessBand]
    method: str
    limitations: list[str]
    data_class: DataClass = DataClass.DERIVED


@router.get("/tightness", response_model=TightnessDetail)
def tightness(repo: Full, product: ProductId, region: RegionId, at: At = None, weights: Weights = None) -> TightnessDetail:
    """The tightness score for one market, every reason behind it and its history."""
    return _tightness(repo, product, region, at, _tidy(weights), F.trained())


def _score_ref(product: str, region: str, e: dict, weights: dict[str, float]) -> str | None:
    usual = all(abs(weights[c] - T.DEFAULT_WEIGHTS[c]) < 1e-9 for c in T.IDS)
    return None if e["score"] is None else score_ref(product, region, e["at"], None if usual else [weights[c] for c in T.IDS])


@answer(64)
def _tightness(repo: Repo, product: str, region: str, at: date | None, weights: tuple, trained: tuple) -> TightnessDetail:
    chosen = dict(weights)
    e = T.explain(repo, product, region, at, chosen)
    parts = [TightnessPart(value=Quantity(value=c.pop("value"), unit=c.pop("unit"), data_class=c.pop("data_class"), ref=c.pop("ref"), period=e["at"]), **c) for c in e.pop("components")]
    beside = [TightnessReading(value=Quantity(value=c.pop("value"), unit=c.pop("unit"), data_class=c.pop("data_class"), period=e["at"]), **c) for c in TC.context(repo, product, region, e["at"], chosen)]
    return TightnessDetail(
        **{**e, "score": Quantity(value=e["score"], unit=SCORE, data_class=DataClass.DERIVED, period=e["at"], ref=_score_ref(product, region, e, chosen))}, parts=parts, default_weights=_percent(T.DEFAULT_WEIGHTS), bands=_bands(),
        context=beside, inputs=[TightnessInput(id=i.id, label=i.label, part=i.part, note=i.note) for i in TC.INPUTS],
        history=TightnessPath(**T.path(repo, product, region, chosen, until=e["at"])), method=T.METHOD, limitations=T.LIMITATIONS)


class TightnessCell(Model):
    product: str
    region: str
    score: Number
    band: str | None
    band_label: str
    change_1w: Number                       # points
    change_4w: Number
    coverage: Number                        # percent of the weight that has data
    low: Number                             # range under random weight sets
    high: Number
    percentile: Number                      # where this score stands among all weeks since 2010, ties counted half, as in the detail
    lead: str | None                        # the part that moves the score furthest from 50
    lead_label: str | None
    lead_points: Number


class TightnessBoard(Model):
    at: str
    unit: str
    data_class: DataClass
    cells: list[TightnessCell]              # tightest first
    products: list[str]
    regions: list[str]
    weights: dict[str, float]
    bands: list[TightnessBand]
    method: str
    limitations: list[str]


@router.get("/tightness/board", response_model=TightnessBoard)
def tightness_board(repo: Full, at: At = None, weights: Weights = None, products: str | None = None) -> TightnessBoard:
    """Every market in one week: score, change, main reason and range."""
    return _board(repo, at, _tidy(weights), _products(products))


@answer(64)
def _board(repo: Repo, at: date | None, weights: tuple, products: tuple[str, ...]) -> TightnessBoard:
    rows = T.board(repo, products, at, dict(weights))
    cells = [TightnessCell(**{k: v for k, v in c.items() if k != "at"}) for c in rows]
    return TightnessBoard(at=rows[0]["at"], unit=SCORE, data_class=DataClass.DERIVED, cells=cells, products=list(products), regions=_regions(cells), weights=_percent(dict(weights)),
                          bands=_bands(), method=T.METHOD, limitations=T.LIMITATIONS)


class TightnessTrack(Model):
    product: str
    region: str
    scores: list[int | None]                # one per date, whole numbers


class TightnessGap(Model):
    """Weeks when some of the weight had no data. All other weeks have full coverage."""

    product: str
    region: str
    start: str
    end: str
    coverage: int                           # percent


class TightnessHistory(Model):
    """Every market and every week in one small response, for a map that moves through time."""

    unit: str
    data_class: DataClass
    dates: list[str]
    products: list[str]
    regions: list[str]
    tracks: list[TightnessTrack]
    gaps: list[TightnessGap]
    weights: dict[str, float]
    bands: list[TightnessBand]
    method: str
    limitations: list[str]


@router.get("/tightness/history", response_model=TightnessHistory)
def tightness_history(repo: Full, weights: Weights = None, start: date | None = None, products: str | None = None) -> Response:
    """Weekly scores since 2010 for all products and regions, in one compact response."""
    return Response(_history(repo, _tidy(weights), start, _products(products)), media_type="application/json")


@memo(32)
def _history(repo: Repo, weights: tuple, start: date | None, products: tuple[str, ...]) -> bytes:
    h = T.tracks(repo, products, dict(weights), start)
    body = TightnessHistory(unit=SCORE, data_class=DataClass.DERIVED, products=list(products), regions=_regions([TightnessTrack(**t) for t in h["tracks"]]), weights=_percent(dict(weights)),
                            bands=_bands(), method=T.METHOD, limitations=T.LIMITATIONS, **h)
    return body.model_dump_json().encode()          # kept as text, because checking 26,000 numbers on every request is slow


def _tidy(text: str | None) -> tuple:
    return tuple(T.parse_weights(text).items())


def _percent(weights: dict[str, float]) -> dict[str, float]:
    return {k: round(100 * v, 2) for k, v in weights.items()}


def _bands() -> list[TightnessBand]:
    return [TightnessBand(id=key, label=label, upper=upper) for upper, key, label in T.BANDS]


def _regions(cells: list) -> list[str]:
    return [r for r in F.MAP_REGIONS if any(c.region == r for c in cells)]


def _products(text: str | None) -> tuple[str, ...]:
    """A comma-separated list, or the four main products."""
    if not text:
        return CORE_PRODUCTS
    chosen = tuple(dict.fromkeys(p.strip().upper() for p in text.split(",") if p.strip()))
    wrong = [p for p in chosen if p not in F.SIGNAL_PRODUCTS]
    if wrong or not chosen:
        raise ValueError(f"No tightness scores for {', '.join(wrong) or text}. Choose from {', '.join(F.SIGNAL_PRODUCTS)}.")
    return chosen


# ---------------------------------------------------------------------------
# Alerts
# ---------------------------------------------------------------------------
class AlertLine(Model):
    """One balance line behind an alert: a four-week average against the same weeks in the last five years."""

    id: str
    label: str
    unit: str
    data_class: DataClass
    value: Number
    normal: Number
    difference: Number
    effect: Number                          # on stocks, in kb/d. Positive builds stocks against normal, negative draws them
    key: str | None


class AlertDriver(Model):
    """One measure that makes a combination unusual."""

    product: str
    region: str
    measure: str
    label: str
    z: Number                               # robust z-score that week
    share: Number                           # percent of what sets the week apart
    key: str | None


class MarketAlert(Model):
    id: str
    kind: Literal["seasonal", "level_shift", "combination"]
    also: list[str]                         # other methods that agree
    product: str                            # ALL for a combination
    region: str
    measure: str
    measure_label: str
    direction: Literal["high", "low"]
    active: bool
    fading: bool                            # still on, but the latest week is back inside the exit level. One more such week ends it
    headline: str
    start: str
    detected_at: str                        # when EIA published the first week of the alert
    last: str                               # latest week beyond the exit level
    weeks: int                              # from the start to that week
    at: str                                 # the week the numbers describe: the latest while the alert is on, otherwise the peak
    score: Number                           # size, in the unit that score_label names
    strength: Annotated[Number, Field(description="The size against the level that raises an alert, which is 1. It compares alerts of every kind, so sort by it")]
    score_label: str
    peak_score: Number
    peak_at: str
    confidence: Literal["high", "medium", "low"]
    confidence_reason: str
    rarity: Number                          # percent of earlier weeks at least this far from normal
    value: Quantity
    normal: Number
    low: Number                             # lowest and highest comparable week
    high: Number
    difference: Number
    difference_pct: Number                  # none for a net outflow where much of the oil comes from other regions
    compared_with: str
    since: str | None                       # level shift: the first week at the new level
    contributors: list[AlertLine]
    drivers: list[AlertDriver]
    key: str | None                         # published series to chart. Use /signals/anomalies/chart for calculated lines
    data_class: DataClass                   # of the score and the comparison: estimated where a trained model gives the score


class AlertRate(Model):
    alerts_per_year: Number
    median_weeks: Number
    one_week_share: Number                  # percent of alerts that lasted one week


class AlertThreshold(AlertRate):
    enter: float
    exit: float
    used: bool


class AlertQuality(Model):
    """How the alert rules behaved since 2010, across every watched series."""

    start: str
    years: Number
    series_watched: int
    all: AlertRate
    by_kind: dict[str, AlertRate]
    by_year: dict[str, int]                 # alerts that began in each year
    simple_rule: AlertRate                  # the same entry level without exit, range, size and merge rules
    thresholds: list[AlertThreshold]        # the seasonal rule under other entry and exit levels
    sentence: str


class AlertModel(Model):
    """The Isolation Forest behind the combination alerts."""

    region: str
    refits: int
    refit_agreement: Number                 # rank agreement between one yearly model and the next, 0 to 1
    seed_agreement: Number                  # rank agreement between two random starts
    share_above_entry: Number               # percent of weeks above the entry level


class AlertsResponse(Model):
    at: str
    total: int                              # alerts that fit the filters, before the limit
    alerts: list[MarketAlert]
    quality: AlertQuality
    models: list[AlertModel]
    trained_to: str | None                  # last week the combination models learned from
    lines_note: str                         # why the balance lines and the alert can show different normals
    methods: dict[str, str]
    limitations: list[str]
    data_class: DataClass = DataClass.DERIVED


SCORE_LABELS = {"seasonal": "robust z-score", "level_shift": "standard errors", "combination": "percentile of earlier weeks"}


def _week_of(repo: Repo, at: date | None) -> Repo:
    """The dataset as it stood when EIA published the chosen week. An alert describes one moment, so a past week needs the whole list as it was then."""
    if at is None:
        return repo
    week = pd.Timestamp(at) - pd.Timedelta(days=(at.weekday() - 4) % 7)
    if week < A.HISTORY_START:
        raise LookupError(f"Alerts start in {A.HISTORY_START.year}. There is none on or before {F.day(pd.Timestamp(at))}.")
    return repo if week >= repo.latest_period("W") else repo.view(release_for("W", week.date()).at)


@router.get("/anomalies", response_model=AlertsResponse)
def anomalies(repo: Full, product: str | None = None, region: str | None = None, status: Literal["active", "ended", "all"] = "active", at: At = None,
              since: Annotated[date | None, Query(description="Only alerts still on at or after this date")] = None, limit: Annotated[int, Query(ge=1, le=500)] = 100) -> AlertsResponse:
    """Unusual conditions: what moved, against what, for how long and how sure BARREL is."""
    if product is not None and product not in PRODUCTS:
        raise LookupError(f"Unknown product: {product}. Choose from {', '.join(CORE_PRODUCTS)}.")
    if region is not None and region not in REGIONS and region != "CUSHING":
        raise LookupError(f"Unknown region: {region}. Choose from {', '.join(REGIONS)}, CUSHING.")
    A.check(product, region)
    return _anomalies(_week_of(repo, at), product, region, status, since, limit, F.trained())


@answer(64)
def _anomalies(repo: Repo, product: str | None, region: str | None, status: str, since: date | None, limit: int, trained: tuple) -> AlertsResponse:
    found = A.matching(repo, product=product, region=region, status=status, since=since)
    q, model = A.quality(repo), A.mix_model() or {}
    all_, simple = q["all"], q["simple_rule"]
    seasonal = q["by_kind"]["seasonal"]
    sentence = (f"BARREL watches {q['series_watched']} weekly measures and raised about {all_['alerts_per_year']:.0f} alerts a year since {q['start'][:4]}. "
                f"The seasonal rule gives {seasonal['alerts_per_year']:.0f} a year, and {seasonal['one_week_share']:.0f}% of them last one week. "
                f"A plain cut-off at the same level would give {simple['alerts_per_year']:.0f} a year, and {simple['one_week_share']:.0f}% would last one week."
                if q["years"] >= 1 and None not in (seasonal["one_week_share"], simple["one_week_share"]) else f"BARREL watches {q['series_watched']} weekly measures. This view holds less than a year of alerts, so there is no yearly rate.")
    return AlertsResponse(
        at=f"{repo.latest_period('W'):%Y-%m-%d}", total=len(found), alerts=[_alert(A.describe(repo, a)) for a in found[:limit]], quality=AlertQuality(**q, sentence=sentence),
        models=[AlertModel(region=r, **{k: m[k] for k in ("refits", "refit_agreement", "seed_agreement", "share_above_entry")}) for r, m in model.get("regions", {}).items()],
        trained_to=model.get("trained_to"), lines_note=A.LINES_NOTE, methods=A.METHODS, limitations=A.LIMITATIONS)


def _alert(d: dict) -> MarketAlert:
    period = d["last"] if d["kind"] == "level_shift" else d["at"]          # a level shift shows an average up to its last week
    value = Quantity(value=d.pop("value"), unit=d.pop("unit"), data_class=d.pop("data_class"), ref=d.pop("ref"), period=period, note=d.pop("note"))
    lines = [AlertLine(data_class=DataClass.DERIVED, **c) for c in d.pop("contributors")]
    return MarketAlert(value=value, contributors=lines, score_label=SCORE_LABELS[d["kind"]], data_class=DataClass.ESTIMATED if d["kind"] == "combination" else DataClass.DERIVED, **d)


class AlertSpan(Model):
    id: str
    kind: str
    direction: str
    start: str
    last: str
    active: bool
    weeks: int
    peak_score: Number
    since: str | None
    before: Number                          # level shift: average before and since
    after: Number


class AlertMeasure(Model):
    """One figure that BARREL watches in a market, in the latest week of the view."""

    id: str
    label: str
    unit: str
    value: Number
    normal: Number
    score: Number                           # robust z-score
    alert: str | None                       # the alert that is on for it


class AlertChart(Model):
    """One watched measure with its normal band, for the chart beside an alert."""

    product: str
    region: str
    measure: str
    label: str
    unit: str
    data_class: DataClass
    note: str | None
    key: str | None
    dates: list[str]
    value: list[Number]
    median: list[Number]                    # comparable weeks in the last five years
    low: list[Number]
    high: list[Number]
    z: list[Number]                         # robust z-score
    alerts: list[AlertSpan]
    enter: float
    exit: float
    measures: list[AlertMeasure]            # every figure watched in this market
    method: str


@router.get("/anomalies/chart", response_model=AlertChart)
def anomaly_chart(repo: Full, product: ProductId, region: str = "US", measure: str = "stocks", at: At = None,
                  start: Annotated[date | None, Query(description="First date to show. Leave out for 2015, or for five years when the view ends early.")] = None) -> AlertChart:
    """The history of one watched measure with its normal band and every alert on it."""
    return _anomaly_chart(_week_of(repo, at), product, region, measure, start, F.trained())


@answer(64)
def _anomaly_chart(repo: Repo, product: str, region: str, measure: str, start: date | None, trained: tuple) -> AlertChart:
    return AlertChart(**A.chart(repo, product, region, measure, start), method=A.METHODS["seasonal"])


# ---------------------------------------------------------------------------
# Regimes
# ---------------------------------------------------------------------------
class RegimeSteps(Model):
    """What the name of a regime says, as steps to colour a chart with."""

    stocks: int                             # -2 very low to 2 very high
    trend: int                              # -1 falling, 0 steady, 1 rising against normal
    outflow: int                            # -1 weak, 0 normal, 1 strong


class RegimeNext(Model):
    id: int
    probability: Number                     # percent, once the market leaves the regime


class RegimeState(Model):
    id: int                                 # keeps its number across yearly refits
    name: str
    reading: str
    steps: RegimeSteps
    averages: dict[str, Number]             # robust z-scores for stocks, trend, outflow and supply
    stocks_pct: Number                      # percent above or below normal, on average
    outflow_pct: Number                     # for a region, percent of all that usually leaves, receipts from other regions included
    supply_pct: Number
    share_of_weeks: Number
    typical_weeks: Number
    next: list[RegimeNext]
    probability: Number                     # percent, now


class RegimeSpell(Model):
    state: int
    name: str
    steps: RegimeSteps
    start: str
    end: str
    weeks: int
    probability: Number
    from_refit: bool                        # the change came in the first week of a new yearly model


class RegimeModel(Model):
    cutoff: str                             # last week the model in force had learned from
    refits: int
    states: int
    trained_at: str
    trained_to: str                         # last week of data at the time of training


class RegimeStability(Model):
    """How well the regimes held through the yearly refits made by the date shown, and whether another set of regimes fits the same weeks about as well."""

    verdict: str
    same_state_median: Number               # percent of earlier weeks that keep their state after a yearly refit
    same_state_worst: Number
    rand_index_median: Number               # adjusted Rand index, 1 is identical. Only for the newest model
    states_by_refit: list[int]
    refit_dates: list[str]
    same_state_by_refit: list[Number]
    starts: Annotated[int | None, Field(description="Random starts of the model in force. None for a model stored before BARREL compared its starts")]
    starts_that_agree: Annotated[Number, Field(description="Percent of those starts that found the same regimes")]
    gap: Annotated[Number, Field(description="How much better these regimes fit than the best different set that a start found, in BIC points. From 6 it is clear, below 2 the other set fits about as well. None when every start found the same regimes")]
    sentence: str


class RegimeChoice(Model):
    """One state count that was tried."""

    states: int
    bic: Number
    corrected_bic: Number
    smallest_state: Number                  # percent of weeks in the rarest state
    starts_that_agree: Number               # percent of random starts that find the same regimes
    gap: Annotated[Number, Field(description="How much better these regimes fit than the best different set of the same size, in BIC points. None when every start found the same regimes")] = None
    allowed: bool                           # every regime holds at least 5% of the weeks, a fifth of the starts agree and the gap is at least 6
    carry_over_weeks: Number                # weeks that carry one week's worth of new information
    chosen: bool


class RegimeResponse(Model):
    product: str
    region: str
    title: str
    at: str
    state: int
    name: str
    headline: str
    caution: str | None                     # set when stocks now stand clearly elsewhere than the name suggests
    probability: Number
    data_class: DataClass
    weeks_in_state: int
    leaning_to: str | None                  # another regime led in the latest week, but not yet for two weeks
    today: dict[str, Number]                # z-scores, and percent against normal for the fields ending in _pct
    states: list[RegimeState]
    spells: list[RegimeSpell]
    dates: list[str]
    state_by_week: list[int]
    probability_by_week: list[Number]
    stocks_pct_by_week: list[Number]        # stocks against normal, percent
    model: RegimeModel
    stability: RegimeStability
    selection: list[RegimeChoice]
    method: str
    limitations: list[str]
    other_classes: OtherClasses = {"today": DataClass.DERIVED, "stocks_pct_by_week": DataClass.DERIVED}


@router.get("/regimes", response_model=RegimeResponse)
def regimes(repo: Full, product: ProductId, region: RegionId, at: At = None) -> RegimeResponse:
    """The market regime now, what the regimes mean, the path so far and how stable they are."""
    return _regimes(repo, product, region, at, F.trained())


@answer(64)
def _regimes(repo: Repo, product: str, region: str, at: date | None, trained: tuple) -> RegimeResponse:
    e = G.explain(repo, product, region, at)
    s = e["stability"]
    return RegimeResponse(**{**e, "stability": RegimeStability(**s, sentence=G.stability_sentence(s))}, data_class=DataClass.ESTIMATED, method=G.METHOD, limitations=G.LIMITATIONS)


class RegimeCell(Model):
    product: str
    region: str
    at: str
    state: int
    name: str
    caution: str | None                     # show it beside the name
    probability: Number
    weeks_in_state: int
    leaning_to: str | None
    stocks_pct: Number
    stability: str


class RegimeBoard(Model):
    product: str
    data_class: DataClass
    cells: list[RegimeCell]
    limitations: list[str]
    other_classes: OtherClasses = {"stocks_pct": DataClass.DERIVED}


@router.get("/regimes/board", response_model=RegimeBoard)
def regime_board(repo: Full, product: ProductId, at: At = None) -> RegimeBoard:
    """The regime of every region for one product."""
    return _regime_board(repo, product, at, F.trained())


@answer(64)
def _regime_board(repo: Repo, product: str, at: date | None, trained: tuple) -> RegimeBoard:
    return RegimeBoard(product=product, data_class=DataClass.ESTIMATED, cells=[RegimeCell(**c) for c in G.board(repo, product, at)], limitations=G.LIMITATIONS)


# ---------------------------------------------------------------------------
# Similar periods
# ---------------------------------------------------------------------------
class AnalogFeature(Model):
    id: str
    label: str
    unit: str
    z: Number                               # distance from normal in standard deviations
    value: Number


class AnalogReading(Model):
    id: str
    z: Number
    value: Number


class AnalogMatch(Model):
    rank: int
    week: str
    distance: Number
    similarity: Number                      # percent of ordinary pairs of weeks that are further apart
    features: list[AnalogReading]
    outcomes: dict[str, list[Number]]       # stocks, price and spread, one value per horizon


class AnalogRange(Model):
    count: int
    median: Number
    low: Number                             # 10th percentile
    high: Number                            # 90th percentile
    up_share: Number                        # percent of cases with a rise


class AnalogOutcome(Model):
    measure: Literal["stocks", "price", "spread"]
    label: str
    unit: str
    weeks: int
    analogs: AnalogRange
    all_weeks: AnalogRange


class AnalogTest(Model):
    """One walk-forward test: did the analogs beat all earlier weeks, and a simple rule?"""

    measure: str
    weeks: int
    tests: int
    analog_error: Number                    # average ranked probability score, in the unit of the outcome. Lower is better
    all_weeks_error: Number
    skill: Number                           # percent less error than all earlier weeks
    p_adjusted: Number                      # adjusted for the number of tests
    result: str
    rule_skill: Number                      # percent less error than the simple rule, for a single best guess
    rule_p_adjusted: Number
    rule_result: str


class AnalogOverall(Model):
    """The same test across every market."""

    measure: str
    weeks: int
    markets: int
    median_skill: Number
    better: int
    worse: int
    median_rule_skill: Number
    rule_better: int
    rule_worse: int


class AnalogResponse(Model):
    product: str
    region: str
    title: str
    at: str
    metric: str
    headline: str
    data_class: DataClass
    match_quality: Number                   # percent of past weeks whose best match was no closer than this one
    candidates: int
    first_week: str
    last_week: str                          # the latest week allowed to match
    shrinkage: Number                       # percent, how far the covariance was pulled to a simple one
    features: list[AnalogFeature]
    price_label: str
    spread_label: str
    horizons: list[int]                     # weeks
    analogs: list[AnalogMatch]
    summary: list[AnalogOutcome]
    verdict: str
    validation: list[AnalogTest]
    overall: list[AnalogOverall]
    tested_to: str | None
    test_note: str
    method: str
    limitations: list[str]


@router.get("/analogs", response_model=AnalogResponse)
def analogs(repo: Full, product: ProductId, region: RegionId, at: At = None, count: Annotated[int, Query(ge=5, le=25, description="How many similar weeks to return")] = 10,
            metric: Literal["mahalanobis", "euclidean"] = "mahalanobis") -> AnalogResponse:
    """The most similar earlier weeks, how they compare and what followed. History, not a forecast."""
    return _analogs(repo, product, region, at, count, metric, F.trained())


@answer(64)
def _analogs(repo: Repo, product: str, region: str, at: date | None, count: int, metric: str, trained: tuple) -> AnalogResponse:
    e = N.explain(repo, product, region, at, count, metric)
    keep = AnalogTest.model_fields
    return AnalogResponse(**{**e, "validation": [AnalogTest(**{k: v for k, v in r.items() if k in keep}) for r in e["validation"]]}, data_class=DataClass.DERIVED)
