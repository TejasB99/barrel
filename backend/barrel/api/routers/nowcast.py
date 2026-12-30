"""The next weekly report: the estimate, the record of past estimates, and the health of the models."""

from __future__ import annotations

from datetime import date, datetime

import numpy as np
import pandas as pd
from fastapi import APIRouter, Query

from ...analytics.lineage import nowcast_ref, series_ref
from ...core.calendar import EASTERN, Release, wpsr_release
from ...core.taxonomy import REGIONS, DataClass
from ...forecasting import ledger as L
from ...forecasting import models as M
from ...forecasting import monitoring as Q
from ...forecasting import nowcast as N
from ...forecasting import shared as X
from ...forecasting import validation as V
from ...forecasting import weekly as W
from ...forecasting.features import WEEK
from ...forecasting.registry import NotTrained, Registry, utc_now
from ...forecasting.targets import Target, find_target
from ...store.repo import Repo
from ..deps import ProductId, RegionId, RepoAt, answer, memo
from ..schemas import Line, Model, Number, OtherClasses, Quantity, line_from

router = APIRouter(tags=["nowcast"])

#: One command in BARREL's folder records the next estimate and checks the models. A refresh does both by itself.
RECORD = CHECK = r".\train.ps1 -Check"
ENOUGH = 13                         # reports with an outcome before the ledger says much about the models: a quarter of a year
WHOLE_TEST = "The average misses quoted cover every estimate since 2022, including later ones."


# ---------------------------------------------------------------------------
# Shared
# ---------------------------------------------------------------------------
def _ledger_stamp() -> tuple:
    """Changes with every line added to the ledger."""
    files = [L.Ledger().folder / f"{name}.jsonl" for name in L.FILES]
    return tuple((f.stat().st_size, f.stat().st_mtime_ns) if f.exists() else 0 for f in files)


@memo(4)
def _past(repo: Repo, measure: str, stamp: tuple[str, ...]) -> pd.DataFrame:
    """Every past estimate of one measure with its outcome: walk-forward up to the training date, then the models in use."""
    bundle = Registry(N.KIND).current(measure)
    stored = bundle.table("backtest").astype({"key": str})
    newest = repo.latest_period("W")
    together = pd.MultiIndex.from_frame(stored.loc[stored["actual"].isna() & (stored["target_week"] <= stored["week"].max()), ["key", "week"]])
    parts = [stored]
    if repo.as_of is None and newest > pd.Timestamp(bundle.card["trained_through"]):
        parts.append(N.since_training(bundle, X.recent(repo)))
    table = pd.concat(parts, ignore_index=True) if len(parts) > 1 else stored
    table = table[table["target_week"] <= newest].reset_index(drop=True)
    for key, at in table.groupby("key", sort=False).indices.items():
        table.loc[at, "actual"] = table["target_week"].iloc[at].map(repo.get(key)).to_numpy(dtype=float)
    table.loc[pd.MultiIndex.from_frame(table[["key", "week"]]).isin(together), "actual"] = np.nan             # EIA published two weeks at once, so nobody could estimate the second
    return table.sort_values(["key", "week"], ignore_index=True)


def _day(t) -> str:
    return f"{pd.Timestamp(t):%Y-%m-%d}"


def _long_day(t) -> str:
    t = pd.Timestamp(t)
    return f"{t.day} {t:%B %Y}"


def _error_words(error: float | None, unit: str) -> str:
    """For example "0.7 MMbbl too high"."""
    if error is None:
        return "no result"
    size = f"{abs(error):.1f} points" if unit == "%" else W.size(abs(error), unit)
    return "exactly right" if abs(error) < 0.005 else f"{size} too {'high' if error > 0 else 'low'}"


# ---------------------------------------------------------------------------
# The next report
# ---------------------------------------------------------------------------
class NowcastRule(Model):
    id: str
    name: str
    how: str
    value: Number                   # what the rule says for the next report
    average_miss: Number            # since 2022


class NowcastMember(Model):
    id: str
    name: str
    value: Number


class NowcastDriver(Model):
    id: str
    name: str
    effect: Number                  # in the unit of the estimate. All effects add up to the change


class NowcastConfidence(Model):
    level: str                      # high, medium or low
    sure: Number                    # chance that the direction is right, from 0.5 to 1
    right: Number                   # how often such calls came true since 2022
    calls: int                      # number of past calls behind ``right``
    agree: int                      # models that point to the likelier direction
    models: int
    text: str
    other_classes: OtherClasses = {"right": DataClass.DERIVED}


class NowcastLast(Model):
    """How the estimate for the last report turned out."""

    week: str
    estimate: Number
    low80: Number
    high80: Number
    actual: Quantity
    error: Number                   # estimate minus actual
    inside80: bool | None
    recorded: bool                  # True: written to the ledger before the report. False: worked out afterwards from the data of that time
    ref: str | None = None          # only for an estimate worked out afterwards. A recorded one is explained by its line in the ledger
    made_at: str
    text: str


class NowcastRow(Model):
    key: str
    name: str
    short_name: str
    measure: str
    product: str
    region: str
    region_name: str
    unit: str
    headline: bool                  # one of the five US figures that traders look for first
    previous: Quantity | None
    estimate: Quantity | None       # None if EIA left the last figure out
    change: Number
    movement: str                   # build, draw, rise, fall, little change or no estimate
    low80: Number
    high80: Number
    low95: Number
    high95: Number
    chance_up: Number               # chance that the figure rises, from 0 to 1
    confidence: NowcastConfidence | None
    average_miss: Number            # since 2022, for the method in use
    is_rule: bool                   # True if a simple rule is in use because the models were not clearly better
    method: str
    verdict: str
    rules: list[NowcastRule]
    models: list[NowcastMember]     # what each model behind the average says
    drivers: list[NowcastDriver]
    last: NowcastLast | None
    actual: Quantity | None = None  # what EIA published, for a past report
    error: Number = None            # estimate minus actual
    inside80: bool | None = None
    data_class: DataClass           # of the estimate: ESTIMATED once its week is over, FORECAST before
    other_classes: OtherClasses = {"average_miss": DataClass.DERIVED, "error": DataClass.DERIVED}


class NowcastResponse(Model):
    available: bool
    reason: str | None = None       # why there is no estimate, when ``available`` is False
    week: str
    release_at: str
    release_text: str
    release_confirmed: bool         # False: EIA does not state both the day and the hour
    status: str                     # waiting, out (published, but not in BARREL yet), known (an earlier report, with its figures) or past (a point in time)
    status_text: str
    live: bool = False              # False: a stored walk-forward estimate, for a date before the models in use were trained
    known_by: str | None = None     # nothing published after this was used
    based_on: str = ""
    basis: str = ""
    summary: str = ""
    last_week: str | None = None
    last_text: str = ""             # how the last report compared with its estimates
    rows: list[NowcastRow] = []
    model_versions: dict[str, str] = {}
    trained_through: str | None = None
    method: str = N.METHOD
    intervals: str = N.INTERVALS
    limitations: list[str] = list(N.LIMITATIONS)


@router.get("/nowcast", response_model=NowcastResponse)
def nowcast(repo: RepoAt, at: date | None = Query(None, description="Estimate the report after the one for this week, and show how it turned out")) -> NowcastResponse:
    """What the next weekly report is likely to show, and how the last estimates turned out."""
    origin = X.origin_for(repo, at)
    then, week = X.when_newest(repo, origin), origin + WEEK
    release, clock, stamp = wpsr_release(week.date()), pd.Timestamp(then.as_of or utc_now()), Registry(N.KIND).stamp()
    status = "known" if then is not repo else "past" if repo.as_of else "out" if clock >= release.at else "waiting"
    about = {"week": _day(week), "release_at": release.at.isoformat(), "release_text": N.release_words(release), "release_confirmed": release.basis == "confirmed", "status": status, "status_text": _status_words(status, week, release)}
    try:
        N.trained(Registry(N.KIND))
        out = _nowcast(then, X.step(then, clock), stamp, _ledger_stamp())
        return out.model_copy(update=about | ({"rows": [_outcome(repo, r, week) for r in out.rows]} if then is not repo else {}))
    except LookupError as problem:
        if isinstance(problem, (KeyError, IndexError)):                 # a bug, not a missing estimate
            raise
        return NowcastResponse(available=False, reason=str(problem.args[0]), **about)


def _status_words(status: str, week: pd.Timestamp, release: Release) -> str:
    report = f"the report for the week ending {_long_day(week)}"
    if status == "past":
        return f"This is what BARREL would have said about {report} on the date you chose."
    if status == "known":
        return f"This is what BARREL would have said about {report} one hour before it came out, and what EIA then published."
    if status == "out":
        return f"EIA published {report} on {N.release_words(release)}, but BARREL does not have it yet. Refresh the data to see how the estimates did."
    return f"EIA publishes {report} on {N.release_words(release)}." + (" This time follows EIA's usual pattern." if release.basis == "rule" else "")


@memo(8)  # 0.5 MB each
def _nowcast(repo: Repo, step: int, stamp: tuple[str, ...], ledger: tuple) -> NowcastResponse:
    n, last = X.next_report(repo, step), _last(repo)
    order = [*N.HEADLINES, *(k for k in n.estimates if k not in N.HEADLINES)]
    rows = [_row(n, n.estimates[k], X.nowcast_class(repo, n), last.get(k)) for k in order]
    basis = ("Live estimate with everything that is public now." if n.live and repo.as_of is None else
             "Made with the models in use now, and only with what was public on the date you chose." if n.live else
             f"The models behind this estimate had seen nothing published after the first reports of {n.inputs.report.year}. {WHOLE_TEST}"
             + ("" if n.eve else " It uses only what was public when the report before it came out.")
             + ("" if n.week >= V.TEST_START else " This date is in the years used to choose the method, so the estimate may look a little better than it should."))
    waiting = [b.card["first_report"] for b in N.trained(Registry(N.KIND)).values() if b.version not in n.versions.values()] if n.live and repo.as_of is None else []
    basis += f" BARREL has newer models. They start with the report for the week ending {_long_day(min(waiting))}, because the ledger already holds the estimates for this one." if waiting else ""
    return NowcastResponse(
        available=True, week="", release_at="", release_text="", release_confirmed=False, status="", status_text="", live=n.live, known_by=n.known_by.isoformat(timespec="seconds"), based_on=N.based_on(n), basis=basis,
        summary=N.summary(n), last_week=next((x.week for x in last.values()), None), last_text=_last_words(last), rows=rows, model_versions=n.versions, trained_through=min(c["trained_through"] for c in n.cards.values()), intervals=N.intervals(n.cards))


def _outcome(repo: Repo, r: NowcastRow, week: pd.Timestamp) -> NowcastRow:
    """The row of a past report, with the figure that EIA published."""
    actual = repo.get(r.key).get(week)
    if actual is None:
        return r
    found = Quantity(value=actual, unit=r.unit, data_class=DataClass.REPORTED, ref=series_ref(r.key, week), period=_day(week))
    if r.estimate is None:
        return r.model_copy(update={"actual": found})
    known = r.low80 is not None and r.high80 is not None
    return r.model_copy(update={"actual": found, "error": r.estimate.value - float(actual), "inside80": bool(r.low80 <= actual <= r.high80) if known else None})


def _row(n: N.Nowcast, e: N.Estimate, cls: DataClass, last: NowcastLast | None) -> NowcastRow:
    t, entry, card = e.target, e.entry, n.cards[e.target.measure]
    sure, known, average = N.confidence(e, card), e.value is not None, e.method == N.AVERAGE
    chosen = e.method == entry["chosen"]
    name = N.product_words(t)
    return NowcastRow(
        key=t.key, name=t.name, short_name=f"{name[0].upper()}{name[1:]}", measure=t.measure, product=t.product, region=t.region, region_name=REGIONS[t.region].name, unit=t.unit, headline=t.key in N.HEADLINES,
        previous=Quantity(value=e.previous, unit=t.unit, data_class=DataClass.REPORTED, ref=series_ref(t.key, n.week - WEEK), period=_day(n.week - WEEK)) if e.previous is not None else None,
        estimate=Quantity(value=e.value, unit=t.unit, data_class=cls, ref=nowcast_ref(t.key, n.week), period=_day(n.week), note="Weighted average of models" if average else N.RULES[e.method].name) if known else None,
        change=e.change, movement=N.movement(e), low80=e.low[0.80], high80=e.high[0.80], low95=e.low[0.95], high95=e.high[0.95], chance_up=e.chance_up,
        confidence=NowcastConfidence(**vars(sure)) if sure else None, average_miss=entry["test"]["mae"] if chosen else entry["test"]["rule_mae"], is_rule=not average,
        method="Weighted average of models" if average else N.RULES[e.method].name, verdict=N.verdict(entry, X.corrected(N.KIND, n.cards).get((t.key, 1))),
        rules=[NowcastRule(id=k, name=r.name, how=r.how, value=e.rules.get(k), average_miss=entry["against"][k]["mae"]) for k, r in N.RULES.items()],
        models=[NowcastMember(id=m, name=M.MODELS[m].name, value=v) for m, v in e.models.items()], drivers=[NowcastDriver(id=d.id, name=d.name, effect=d.effect) for d in e.drivers], last=last, data_class=cls)


def _last(repo: Repo) -> dict[str, NowcastLast]:
    """The estimates for the newest report: those in the ledger, and otherwise what BARREL would have said an hour before it."""
    week = repo.latest_period("W")
    recorded = {r.line["target"]: r for r in _recorded(repo) if r.line["week"] == _day(week)}
    before, out = X.before_last_report(repo), {}
    estimates = before.estimates if before else {}
    for key in dict.fromkeys([*N.HEADLINES, *estimates, *recorded]):
        r, e = recorded.get(key), estimates.get(key)
        line = r.line if r else None
        value, low, high = (line["estimate"], line["low80"], line["high80"]) if line else (e.value, e.low[0.80], e.high[0.80]) if e else (None, None, None)
        actual = r.actual if r and r.outcome else repo.get(key).get(week)           # the figure that EIA published first, if the ledger has it
        if value is None or actual is None:
            continue
        error, unit = value - float(actual), repo.info(key).unit
        out[key] = NowcastLast(
            week=_day(week), estimate=value, low80=low, high80=high, actual=Quantity(value=actual, unit=unit, data_class=DataClass.REPORTED, ref=series_ref(key, week), period=_day(week)), error=error,
            inside80=None if low is None or high is None else bool(low <= actual <= high), recorded=line is not None, ref=None if line else nowcast_ref(key, week), made_at=line["created_at"] if line else before.known_by.isoformat(timespec="seconds"),
            text=f"{'BARREL recorded this estimate before the report' if line else 'BARREL worked this estimate out afterwards, with the data of that time'}. It was {_error_words(error, unit)}.")
    return out


def _recorded(repo: Repo) -> list[L.Record]:
    """The estimates in the ledger that count as forecasts, as far as they were known at this point in time."""
    return [r for r in L.Ledger().records(repo.as_of) if r.counts and r.line["kind"] == L.PROSPECTIVE]


def _last_words(last: dict[str, NowcastLast]) -> str:
    judged = [x for x in last.values() if x.inside80 is not None]
    known = [x for x in judged if x.recorded] or judged              # what was said before the report and what was worked out later never share a count
    if not known:
        return ""
    heads = [(k, last[k]) for k in N.HEADLINES if last.get(k) in known]
    worst = max((x for x in heads if x[1].low80 is not None), key=lambda x: abs(x[1].error) / max(x[1].high80 - x[1].low80, 1e-9), default=None)
    week = pd.Timestamp(known[0].week)
    text = f"{'Recorded before' if known[0].recorded else 'Backtest of'} the report for the week ending {week.day} {week:%B}: {sum(x.inside80 for x in known)} of {len(known)} figures were inside the 80% range."
    if worst:
        text += f" Largest miss for its usual size, among the main US figures: {N.product_words(N.TARGETS[worst[0]])}, {_error_words(worst[1].error, worst[1].actual.unit)}."
    return text


# ---------------------------------------------------------------------------
# Past estimates of one series
# ---------------------------------------------------------------------------
class NowcastScore(Model):
    period: str                     # test or choose
    years: str
    reports: int
    average_miss: Number
    bias: Number                    # positive: the estimates were too high
    right_way: Number               # share of rises and falls called correctly
    cover80: Number
    cover95: Number
    rule_miss: Number               # average miss of the best simple rule in the same years
    data_class: DataClass = DataClass.DERIVED


class NowcastAgainst(Model):
    id: str
    name: str
    average_miss: Number            # since 2022
    gain_pct: Number                # how much smaller the average miss of the nowcast is
    p_value: Number                 # Diebold-Mariano test. Below 0.05, the difference is unlikely to be luck
    data_class: DataClass = DataClass.DERIVED


class NowcastRecorded(Model):
    """An estimate that is in the ledger. It was made before the report."""

    week: str
    made_at: str
    estimate: Number
    low80: Number
    high80: Number
    actual: Number
    error: Number
    data_class: DataClass = DataClass.ESTIMATED
    other_classes: OtherClasses = {"actual": DataClass.REPORTED, "error": DataClass.DERIVED}


class NowcastHistoryResponse(Model):
    available: bool
    reason: str | None = None
    key: str | None = None
    name: str = ""
    unit: str | None = None
    actual: Line | None = None
    estimate: Line | None = None
    low80: Line | None = None
    high80: Line | None = None
    rule: Line | None = None        # the simple rule that was hardest to beat since 2022
    error: Line | None = None       # estimate minus actual
    recorded: list[NowcastRecorded] = []
    scores: list[NowcastScore] = []
    against: list[NowcastAgainst] = []          # every simple rule since 2022
    verdict: str = ""
    note: str = ""
    model_version: str | None = None


@router.get("/nowcast/history", response_model=NowcastHistoryResponse)
def history(repo: RepoAt, product: ProductId, region: RegionId, measure: str = Query("stocks", description="stocks or utilization"),
            weeks: int = Query(104, ge=8, le=700, description="Number of reports to return")) -> NowcastHistoryResponse:
    """Past estimates of one figure against what EIA published. These are backtests. ``recorded`` holds the estimates from the ledger."""
    if measure not in N.MEASURES:
        raise LookupError(f"The nowcast covers stocks and refinery utilization. It has no estimate for {measure}.")
    try:
        target = find_target(measure, product, region)
    except LookupError as problem:
        return NowcastHistoryResponse(available=False, reason=str(problem.args[0]))
    registry = Registry(N.KIND)
    try:
        N.trained(registry)
    except NotTrained as problem:
        return NowcastHistoryResponse(available=False, reason=str(problem.args[0]), key=target.key, name=target.name, unit=target.unit)
    return _history(repo, target, weeks, registry.stamp(), _ledger_stamp())


@answer(128)
def _history(repo: Repo, target: Target, weeks: int, stamp: tuple[str, ...], ledger: tuple) -> NowcastHistoryResponse:
    bundle = Registry(N.KIND).current(target.measure)
    entry, table = bundle.entry(target.key, 1), _past(repo, target.measure, stamp)
    t = table[table["key"] == target.key].tail(weeks).set_index("target_week")
    if t.empty:
        return NowcastHistoryResponse(available=False, reason="The first test estimate is for January 2015. The models need the years before that to learn from.", key=target.key, name=target.name, unit=target.unit)
    line = lambda column, name, cls, **kw: line_from(t[column], column, name, target.unit, cls, **kw)
    rule = N.hardest_rule(entry)
    records = [r for r in _recorded(repo) if r.line["target"] == target.key]
    trained = pd.Timestamp(bundle.card["trained_through"])
    note = "These are backtests: BARREL worked them out later, with models that had only seen earlier reports. The estimates in the ledger were made before the report."
    if t["week"].max() > trained:
        note += f" The estimates after {_long_day(trained)} come from the models in use."
    if repo.as_of is not None:
        note += f" {WHOLE_TEST}"
    return NowcastHistoryResponse(
        available=True, key=target.key, name=target.name, unit=target.unit, actual=line("actual", "Published by EIA", DataClass.REPORTED, key=target.key), estimate=line("estimate", "Estimate before the report", DataClass.ESTIMATED),
        low80=line("low80", "80% range, low", DataClass.ESTIMATED), high80=line("high80", "80% range, high", DataClass.ESTIMATED), rule=line_from(t[rule], "rule", N.RULES[rule].name, target.unit, DataClass.DERIVED),
        error=line_from(t["estimate"] - t["actual"], "error", "Estimate minus actual", target.unit, DataClass.ESTIMATED),
        recorded=[NowcastRecorded(week=r.line["week"], made_at=r.line["created_at"], estimate=r.line["estimate"], low80=r.line["low80"], high80=r.line["high80"], actual=r.actual, error=r.error) for r in records],
        scores=[_score(entry, period, years) for period, years in (("test", "Since 2022"), ("choose", "2015 to 2021"))],
        against=[NowcastAgainst(id=k, name=N.RULES[k].name, average_miss=a["mae"], gain_pct=a["gain_pct"], p_value=a["p_value"]) for k, a in entry["against"].items()], verdict=N.verdict(entry, X.corrected(N.KIND).get((target.key, 1))), note=note, model_version=bundle.version)


def _score(entry: dict, period: str, years: str) -> NowcastScore:
    """The estimate and the best simple rule in the same years. Since 2022 that can be another rule than the one that was best before."""
    m = entry[period]
    rule = entry["against"][N.hardest_rule(entry)]["mae"] if period == "test" else m["rule_mae"]
    return NowcastScore(period=period, years=years, reports=m["n"], average_miss=m["mae"], bias=m["bias"], right_way=m["direction"], cover80=m["cover80"], cover95=m["cover95"], rule_miss=rule)


# ---------------------------------------------------------------------------
# The ledger
# ---------------------------------------------------------------------------
class LedgerCheck(Model):
    ok: bool
    text: str
    problems: list[str]
    notes: list[str]
    forecasts: int
    outcomes: int
    last_write: str | None
    fingerprint: str | None         # note it somewhere else. It proves later that nobody rewrote the ledger
    checked_at: str


class LedgerRecord(Model):
    n: int                          # line number in the ledger
    created_at: str
    target: str
    name: str
    week: str
    release_at: str
    model: str
    dataset: str
    inputs: str                     # how far the data went
    previous: Number
    estimate: Quantity
    low80: Number
    high80: Number
    counts: bool                    # False if a later estimate for the same report replaced it
    actual: Quantity | None         # the figure that EIA published first
    error: Number                   # estimate minus actual
    inside80: bool | None
    hash: str
    data_class: DataClass           # the same as that of ``estimate``
    other_classes: OtherClasses = {"previous": DataClass.REPORTED, "error": DataClass.DERIVED}


class LedgerRule(Model):
    id: str
    name: str
    average_miss: Number


class LedgerAccuracy(Model):
    target: str
    name: str
    unit: str
    reports: int
    average_miss: Number
    bias: Number
    inside80: Number
    right_way: Number
    rules: list[LedgerRule]         # the simple rules on the same reports
    data_class: DataClass = DataClass.DERIVED


class LedgerBacktest(Model):
    """An estimate that BARREL worked out later. It is not in the ledger."""

    target: str
    name: str
    unit: str
    week: str
    data_until: str                 # the data that the estimate could use
    model: str
    estimate: Number
    low80: Number
    high80: Number
    actual: Number
    error: Number
    inside80: bool | None
    data_class: DataClass = DataClass.ESTIMATED
    other_classes: OtherClasses = {"actual": DataClass.REPORTED, "error": DataClass.DERIVED}


class LedgerResponse(Model):
    check: LedgerCheck
    summary: str
    records: list[LedgerRecord]                     # made before the report, newest first
    accuracy: list[LedgerAccuracy]
    late_records: list[LedgerRecord]                # made after the report. They never count as forecasts
    late_accuracy: list[LedgerAccuracy]
    backtests: list[LedgerBacktest]
    backtest_note: str
    rules: list[str]
    command: str = RECORD


@router.get("/ledger", response_model=LedgerResponse)
def ledger(repo: RepoAt, limit: int = Query(300, ge=1, le=5000, description="Most lines to return"), reports: int = Query(12, ge=1, le=200, description="Number of past reports in the backtest table"),
           seen: str | None = Query(None, description="A fingerprint you noted earlier. The check then also looks for it.")) -> LedgerResponse:
    """What BARREL said before each report, how it turned out, and whether anybody changed the record."""
    book = L.Ledger()
    found, checked, kept = book.verify(seen), utc_now(), book.records(repo.as_of)
    by_kind = {kind: [r for r in kept if r.line["kind"] == kind] for kind in (L.PROSPECTIVE, L.RETROSPECTIVE)}
    lines = lambda kind: [_record(r) for r in reversed(by_kind[kind][-limit:])]
    accuracy = lambda kind: [_accuracy(a) for a in L.accuracy(kept, kind)]
    said, done = ({r.line["week"] for r in by_kind[L.PROSPECTIVE] if r.outcome or not known} for known in (False, True))
    nothing = "BARREL has not recorded an estimate yet" if repo.as_of is None else "BARREL had not recorded an estimate by the date you chose"
    summary = f"{nothing}, so there is no real track record. The backtests below show how the method would have done."
    if said:
        summary = f"BARREL has recorded estimates for {len(said)} {'report before it' if len(said) == 1 else 'reports before they'} came out."
        if not done:
            summary += " No outcome is known yet. To judge the models, use the backtests."
        else:
            summary += " That report is out." if len(said) == 1 else f" {len(done)} of those reports {'is' if len(done) == 1 else 'are'} out."
            summary += " That is too few to judge the models. Use the backtests for that." if len(done) < ENOUGH else ""
    try:
        backtests, stamp = [], Registry(N.KIND).stamp()
        N.trained(Registry(N.KIND))
        backtests = _backtests(repo, reports, stamp)
    except LookupError as problem:
        note = str(problem.args[0])
    else:
        note = "BARREL worked these out later, with only the data of that time and models that had only seen earlier reports. They are not in the ledger and do not count as a track record."
    return LedgerResponse(
        check=LedgerCheck(**{k: v for k, v in vars(found).items() if k != "problems"}, problems=found.problems[:20], checked_at=checked.isoformat()), summary=summary, records=lines(L.PROSPECTIVE), accuracy=accuracy(L.PROSPECTIVE),
        late_records=lines(L.RETROSPECTIVE), late_accuracy=accuracy(L.RETROSPECTIVE), backtests=backtests, backtest_note=note, rules=[
            "The ledger only grows. A newer estimate for the same report is a new line, and the last one before the report counts.",
            "The ledger sets the time of each line itself. An estimate made after the report is kept apart and never counts as a forecast.",
            "The outcome is the figure that EIA published first, not a later revision.",
            "Each line holds the hash of the line before it, so a change to one file shows up. Only a fingerprint kept elsewhere can show that somebody rewrote every file."])


def _record(r: L.Record) -> LedgerRecord:
    x, unit = r.line, r.line["unit"]
    inputs = x["inputs"]
    text = f"Report to {inputs['report']}" + (f", prices to {inputs['prices_to']}" if inputs.get("prices_to") else "") + (f", weather to {inputs['weather_to']}" if inputs.get("weather_to") else "")
    cls = DataClass.ESTIMATED if datetime.fromisoformat(x["created_at"]).astimezone(EASTERN).date() > pd.Timestamp(x["week"]).date() else DataClass.FORECAST      # the week was over, or not yet
    return LedgerRecord(
        n=x["n"], created_at=x["created_at"], target=x["target"], name=x["name"], week=x["week"], release_at=x["release_at"], model=x["model"], dataset=x["dataset"], inputs=text, previous=x["previous"],
        estimate=Quantity(value=x["estimate"], unit=unit, data_class=cls, period=x["week"]), low80=x["low80"], high80=x["high80"], counts=r.counts,
        actual=Quantity(value=r.actual, unit=unit, data_class=DataClass.REPORTED, ref=series_ref(x["target"], x["week"]), period=x["week"], note=f"First published figure, from {r.outcome['source']}") if r.outcome else None,
        error=r.error, inside80=r.inside(80), hash=x["hash"], data_class=cls)


def _accuracy(a: L.Accuracy) -> LedgerAccuracy:
    return LedgerAccuracy(target=a.target, name=a.name, unit=a.unit, reports=a.reports, average_miss=a.miss, bias=a.bias, inside80=a.inside80, right_way=a.right_way,
                          rules=[LedgerRule(id=k, name=N.RULES[k].name if k in N.RULES else k, average_miss=v) for k, v in a.rules.items()])


@memo(8)
def _backtests(repo: Repo, reports: int, stamp: tuple[str, ...]) -> list[LedgerBacktest]:
    """The main US figures in the newest reports, newest first."""
    registry, out = Registry(N.KIND), []
    for key in N.HEADLINES:
        target = N.TARGETS[key]
        table = _past(repo, target.measure, stamp)
        for r in table[(table["key"] == key) & table["actual"].notna()].tail(reports).to_dict("records"):
            until = pd.Timestamp(wpsr_release(r["target_week"].date()).at).tz_convert("UTC") - N.LEAD
            known = np.isfinite(r["low80"]) and np.isfinite(r["high80"])
            out.append(LedgerBacktest(target=key, name=target.name, unit=target.unit, week=_day(r["target_week"]), data_until=until.isoformat(), model=registry.current(target.measure).version, estimate=r["estimate"], low80=r["low80"], high80=r["high80"],
                                      actual=r["actual"], error=r["estimate"] - r["actual"], inside80=bool(r["low80"] <= r["actual"] <= r["high80"]) if known else None))
    return sorted(out, key=lambda b: b.week, reverse=True)


# ---------------------------------------------------------------------------
# Monitoring
# ---------------------------------------------------------------------------
class MonitorHorizon(Model):
    horizon: int                    # weeks ahead
    series: int
    ratio: Number                   # recent average miss divided by the average from 2022 until then
    percentile: Number              # share of earlier stretches with a smaller average miss
    unusual: bool
    series_unusual: int
    against_rule: Number            # recent average miss divided by that of the simple rule. Below 1 is better
    cover80: Number                 # share of the last 52 outcomes inside the 80% band
    cover_unusual: int              # series outside the range that luck would explain


class MonitorSeries(Model):
    key: str
    name: str
    product: str
    region: str
    unit: str
    horizon: int
    model: str                      # the method in use
    rule: str
    reports: int
    recent_miss: Number
    test_miss: Number
    ratio: Number
    percentile: Number
    unusual: bool
    rule_miss: Number
    cover80: Number
    cover_reports: int
    cover_low: Number
    cover_high: Number
    cover_unusual: bool
    latest_week: str | None         # the newest forecast. Empty for the nowcast, which has its own page
    latest: Number
    last_week: str | None           # the newest report with an outcome
    last_estimate: Number
    last_actual: Number


class MonitorInput(Model):
    id: str
    name: str
    group: str
    psi: Number                     # population stability index of the last 52 weeks against the training years
    usual: Number                   # its middle value since 2010
    percentile: Number              # share of earlier weeks with a lower index
    above_limit: Number             # share of earlier weeks above the usual limit of 0.25
    shift: Number                   # change of the average, in standard deviations
    missing: Number                 # share of series without this input in the newest report
    unusual: bool


class MonitorReading(Model):
    """What a set says about one market now."""

    product: str | None             # None: all four products together
    region: str
    name: str
    text: str
    value: Number                   # None for a result in words, such as a regime
    unit: str
    period: str


class MonitorGroup(Model):
    """One set of models that is trained together."""

    id: str
    kind: str                       # nowcast, weekly, forward, fairvalue or signals
    name: str
    version: str
    trained_from: str | None
    trained_through: str
    trained_at: str
    test_start: str
    reach: list[int]                # weeks ahead. For the monthly balance, months ahead
    series: int | None
    state: str                      # good, watch or retrain
    text: str
    reasons: list[str]
    command: str                    # trains these models again
    horizons: list[MonitorHorizon]
    rows: list[MonitorSeries]
    inputs: list[MonitorInput]
    target: str = ""                # what the models say
    horizon: str = ""               # how far ahead, in words
    uses: list[str] = []            # ids in ``data``
    trained: bool = True            # False: a fixed method, with nothing learned from data
    readings: list[MonitorReading] = []         # the latest result for each market, for sets without ``rows``
    gaps: dict[str, str] = {}       # why a figure is missing: version, training, recent, baseline or inputs
    other_classes: OtherClasses = {}  # of what the models say, and of the outcomes. Every other figure is a score


class MonitorData(Model):
    """How far the data behind the forecasts go."""

    id: str
    name: str
    until: str | None
    age_days: int | None
    text: str


class MonitoringResponse(Model):
    available: bool
    reason: str | None = None
    summary: str = ""
    made_at: str | None = None
    outdated: bool = False          # True if the data or the models have changed since the check
    outdated_text: str = ""
    latest_week: str | None = None
    groups: list[MonitorGroup] = []
    data: list[MonitorData] = []
    notes: list[str] = []
    command: str = CHECK            # runs the check again
    data_class: DataClass = DataClass.DERIVED


@router.get("/monitoring", response_model=MonitoringResponse)
def monitoring(repo: RepoAt) -> MonitoringResponse:
    """Whether the forecast models still work as they did in the test, and whether they need training again."""
    # A reader of the public site cannot run anything. The daily update checks the models there.
    path, public = Q.saved_at(), repo.edition == "public"
    run = "The next update checks them." if public else f"Run: {CHECK}"
    if not path.exists():
        return MonitoringResponse(available=False, reason=f"BARREL has not checked its models {'yet' if public else 'on this computer yet'}. {run}", data=_data(repo))
    try:
        result, models = _monitoring(repo._base(), path.stat().st_mtime_ns), Q.stamp()        # one check for the present and for every past date
    except (KeyError, TypeError, ValueError):                           # the file has other fields than this version writes
        return MonitoringResponse(available=False, reason=f"Another version of BARREL saved the last check of the models. {run}", data=_data(repo))
    old = []
    # Some models are known by the time of their file, and that time does not survive the way to the public site. The others have a version in their name.
    if [m for m in result.models if ":" in m or not public] != [m for m in models if ":" in m or not public]:
        old.append("models have been trained again")
    if result.response.latest_week != _day(repo.latest_period("W")) and repo.as_of is None:
        old.append("a new weekly report has arrived")
    text = f"Since this check, {' and '.join(old)}. {run}" if old else ""
    if repo.as_of is not None:
        text = "This check describes the models today, not on the date you chose."
    return result.response.model_copy(update={"outdated": bool(old), "outdated_text": text, "data": _data(repo)})


def _said(kind: str) -> dict[str, DataClass]:
    """The class of what a set of models says about a market, and of the outcomes beside it."""
    says = DataClass.FORECAST if kind in {"weekly", "forward"} else DataClass.ESTIMATED
    return {"latest": says, "last_estimate": says, "value": says, "last_actual": DataClass.REPORTED}


class _Saved:
    def __init__(self, response: MonitoringResponse, models: list[str]):
        self.response, self.models = response, models


@memo(1)  # 2 MB
def _monitoring(repo: Repo, changed: int) -> _Saved:
    r = Q.load()
    due = [g["name"] for g in r["groups"] if g["state"] == Q.RETRAIN]
    measured = [h for g in r["groups"] for h in g["horizons"] if h["ratio"] is not None]
    unusual, total = sum(h["series_unusual"] for h in measured), sum(h["series"] for h in measured)
    summary = (f"{len(due)} of {len(r['groups'])} sets of models need training again: {', '.join(d[0].lower() + d[1:] for d in due)}." if due else f"BARREL checked {len(r['groups'])} sets of models, and none needs training again.")
    summary += f" Recent misses are unusually large for {unusual} of {total} forecasts." if total else ""
    limits = [i["above_limit"] for g in r["groups"] for i in g["inputs"] if i["above_limit"] is not None]
    often = f" On average, an input here was above 0.25 in {100 * np.mean(limits):.0f}% of the weeks since 2010." if limits else ""
    return _Saved(MonitoringResponse(available=True, summary=summary, made_at=r["made_at"], latest_week=r["latest_week"], groups=[MonitorGroup(**g, other_classes=_said(g["kind"])) for g in r["groups"]], notes=[
        "Recent means the last 26 reports with an outcome. A miss is unusual if it is at least 15% larger than before and larger than in 95% of the earlier stretches of 26 reports.",
        "With this many forecasts, a few look unusual by luck alone. That is why retraining depends on all series of a kind together.",
        f"The usual limits for the stability index (0.10 and 0.25) do not suit a year of weekly data.{often} BARREL compares each input with its own past instead.",
        "The misses are backtests. Only the ledger shows estimates that were made before the report."]), r["models"])


def _data(repo: Repo) -> list[MonitorData]:
    now = pd.Timestamp(repo.as_of or utc_now()).tz_convert(EASTERN).tz_localize(None).normalize()
    prices, weather = _reach(repo)
    rows = (("report", "Weekly report", repo.latest_period("W"), "Week ending"), ("prices", "Daily spot prices", prices, "Prices to"), ("weather", "Observed weather", weather, "Weather to"),
            ("monthly", "Monthly balance", repo.latest_period("M"), "Month ending"))
    ago = lambda at: {0: "today", 1: "yesterday"}.get((now - at).days, f"{(now - at).days} days ago")
    also = {"prices": " The forecasts use them. This public edition does not show them."} if repo.edition == "public" else {}
    return [MonitorData(id=i, name=name, until=None if at is None else _day(at), age_days=None if at is None else (now - at).days, text="BARREL has no data of this kind." if at is None else f"{word} {_long_day(at)}, {ago(at)}.{also.get(i, '')}")
            for i, name, at, word in rows]


@memo(8)
def _reach(repo: Repo) -> tuple[pd.Timestamp | None, pd.Timestamp | None]:
    known = N.inputs_known(N.RecentFeatures(repo), pd.Timestamp(repo.as_of or utc_now()).tz_convert("UTC"))
    return known.prices_to, known.weather_to
