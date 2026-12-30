"""Where an estimate came from.

``lineage`` explains published figures and sums of them. This module explains figures that a
model or a formula produced:

    forecast:W.stocks_end.DISTILLATE.US@2027-01-15~4w               a weekly forecast, four weeks ahead
    forecast:M.DISTILLATE.US.stocks_end@2027-06-30~20261218         one month of the forward balance
    nowcast:W.stocks_end.DISTILLATE.US@2026-12-25                   the next weekly report
    score:tightness.DISTILLATE.US@2026-12-18                        the tightness score
    score:tightness.DISTILLATE.US.20-20-20-20-20@2026-12-18         the same with other weights

The part after ``~`` ties a forecast to the weekly report it started from. A reference therefore
always means the figure that was on screen, also after newer reports have changed the forecast.

Each answer names the method, its version, the last data it learned from, the last data it used,
what pushed the figure up or down, and how far such figures have missed.
"""

from __future__ import annotations

import pandas as pd

from ..core.calendar import release_for
from ..core.taxonomy import CLASS_DESCRIPTIONS, PRODUCTS, REGIONS, DataClass
from ..store.repo import Repo
from . import balances as B
from . import lineage as L

WEEK = pd.Timedelta(weeks=1)


def explain(repo: Repo, kind: str, body: str, period: pd.Timestamp, made: str | None) -> dict:
    """The provenance of one estimate, in the form that ``lineage.explain`` returns."""
    parts = body.split(".")
    if kind == "score":
        return _score(repo, parts, period)
    if kind == "nowcast":
        return _next_report(repo, body, period)
    if parts[0] == "W" and made and made.endswith("w") and made[:-1].isdigit():
        return _weekly(repo, body, period, int(made[:-1]))
    if parts[0] == "M" and len(parts) == 4 and made and made.isdigit() and len(made) == 8:
        return _monthly(repo, *parts[1:], period, pd.Timestamp(made))
    raise ValueError("This reference is not valid.")


def _day(t) -> str:
    t = pd.Timestamp(t)
    return f"{t.day} {t:%B %Y}"


def _iso(t) -> str:
    return f"{pd.Timestamp(t):%Y-%m-%d}"


def _known(x) -> float | None:
    return None if x is None or pd.isna(x) else float(x)


def _input(id: str, label: str, value, unit: str, cls: DataClass, ref: str | None = None, change: bool = False, note: str = "") -> dict:
    return {"id": id, "label": label, "value": _known(value), "unit": unit, "class": cls.value, "ref": ref, "change": change, "note": note}


def _answer(repo: Repo, title: str, value, unit: str, cls: DataClass, freq: str, period: pd.Timestamp, origin: pd.Timestamp, **rest) -> dict:
    release, value = release_for(freq, period.date()), _known(value)
    cls = DataClass.UNAVAILABLE if value is None else cls
    return {"title": title, "value": value, "unit": unit, "class": cls.value, "class_meaning": CLASS_DESCRIPTIONS[cls], "period": _iso(period), "freq": freq,
            "released_at": release.at.isoformat(), "release_basis": release.basis, "freshness": L._freshness(repo, freq, period, repo.latest_period(freq)), **L._retrieved(repo, "W", origin), **rest}


def _bands(low: dict, high: dict) -> dict:
    return {"low80": _known(low.get(0.80)), "high80": _known(high.get(0.80)), "low95": _known(low.get(0.95)), "high95": _known(high.get(0.95))}


# ---------------------------------------------------------------------------
# Weekly forecasts
# ---------------------------------------------------------------------------
def _weekly(repo: Repo, key: str, week: pd.Timestamp, ahead: int) -> dict:
    from ..forecasting import models as M
    from ..forecasting import shared as X
    from ..forecasting import weekly as W
    from ..forecasting.targets import TARGETS

    if key not in TARGETS:
        raise LookupError(f"BARREL makes no weekly forecast of {key}.")
    target, origin = TARGETS[key], week - ahead * WEEK
    then = X.when_newest(repo, origin)
    f = X.fan(then, target)
    p = next((p for p in f.points if p.horizon == ahead), None)
    if p is None or f.origin != origin:
        raise LookupError(f"BARREL has no forecast for the week ending {_day(week)}, made {ahead} weeks before.")
    entry, model, card = f.entry(ahead), M.MODELS[p.model], f.bundle.card
    test, chosen, unit, hardest = entry["test"], p.model == entry["chosen"], target.unit, W.hardest_rule(entry)
    ahead_words = f"{ahead} week{'s' if ahead > 1 else ''}"
    members = [M.MODELS[m].name.lower() for m in entry["members"]] if p.model == "blend" else []
    inputs = [_input("last", f"Latest report, week ending {_day(origin)}", f.last, unit, DataClass.REPORTED, L.series_ref(key, origin))]
    inputs += [_input(k, W.GROUP_NAMES[k], v, unit, DataClass.FORECAST, change=True) for k, v in p.drivers.items()] or [_input("change", f"Expected change over {ahead_words}", p.value - f.last, unit, DataClass.FORECAST, change=True)]
    learned = f"The models learned from reports up to the week ending {_day(card['trained_through'])}." if f.live else f"The model behind it had seen nothing published after the first report of {origin.year}."
    return _answer(
        repo, f"{target.name}, forecast {ahead_words} ahead", p.value, unit, DataClass.FORECAST, "W", week, origin,
        formula=f"Latest report + expected change over {ahead_words}", terms=[L._observation(then, key, origin)], inputs=inputs, note=f"{learned} {W.LIMITATIONS[0]}",
        model={"name": model.name, "how": model.how + (f" Here they are {', '.join(members[:-1])} and {members[-1]}." if len(members) > 1 else ""), "is_rule": model.baseline, "version": f.bundle.version,
               "trained_from": card["train_start"], "trained_through": card["trained_through"] if f.live else None, "trained_at": card["created_at"], "live": f.live, "horizon": f"{ahead_words} ahead",
               "made_from": f"The weekly report for the week ending {_day(origin)}", "known_by": f.made_at.isoformat(), **_bands(p.low, p.high), "average_miss": test["mae"] if chosen else test["rule_mae"],
               "rule": M.MODELS[hardest.rule].name, "rule_miss": hardest.miss, "tests": test["n"], "cover80": test["cover80"] if chosen else None, "record": W.verdict(entry, X.corrected().get((key, ahead))), "actual": _known(repo.get(key).get(week))})


# ---------------------------------------------------------------------------
# The monthly forward balance
# ---------------------------------------------------------------------------
#: Rows of the forward balance that the workbook does not have.
_EXTRA = {"stocks_commercial": ("Commercial stocks", "MMbbl"), "net_imports": ("Net imports", "kb/d")}


def _monthly(repo: Repo, product: str, region: str, line: str, month: pd.Timestamp, origin: pd.Timestamp) -> dict:
    from ..forecasting import forward as F
    from ..forecasting import shared as X
    from ..forecasting import steo as S
    from ..forecasting import weekly as W
    from ..forecasting.targets import FORECAST_REGIONS

    then = X.when_newest(repo, origin)
    f = X.forward(then, product)
    if region not in FORECAST_REGIONS or f.origin != origin or month not in f.months:
        raise LookupError(f"BARREL has no forward balance for {PRODUCTS[product].name.lower()} in {month:%B %Y}, made from the report of {_day(origin)}.")
    k, balance, value = f.months.get_loc(month), B.get_balance(then, product, region, "M"), f.row(region, line)
    row = None if line in _EXTRA else balance.row(line)
    label, unit = _EXTRA[line] if row is None else (row.label, balance.unit(line))
    lead, cls, card = int(f.leads[k]), DataClass.ESTIMATED if f.over[k] else DataClass.FORECAST, f.bundle.card
    ref = lambda id, at=k: L.month_ref(product, region, id, f.months[at], origin)
    named = lambda id, at=k, **kw: _input(id, _EXTRA[id][0] if id in _EXTRA else balance.row(id).label, f.row(region, id)[at], "MMbbl" if id.startswith("stocks") else "kb/d", cls, ref(id, at), **kw)
    days, formula = month.days_in_month, ""
    if line in {r.id for r in f.rows}:
        own = f.series(region, line, f.before)[k]
        inputs = [_input("own", "What this line would do on its own", own, unit, cls), _input("moved", "Moved so that everything adds up", value[k] - own, unit, cls, change=True)]
        formula = "Own forecast + the smallest change that balances every region"
    elif line in {"total_supply", "total_disposition"}:
        idle = f.idle[FORECAST_REGIONS.index(region)]
        inputs = [named(r.id) for i, r in enumerate(f.rows) if r.sign == (1 if line == "total_supply" else -1) and not idle[i]]
        formula = " + ".join(balance.row(i["id"]).label for i in inputs)
    elif line == "stock_change":
        inputs, formula = [named("stocks_end"), named("stocks_begin")], f"(Ending stocks − beginning stocks) × 1,000 / {days} days"
    elif line == "stocks_begin":
        inputs = [named("stocks_end", k - 1)] if k else [_input("stocks_end", f"Ending stocks, {f.last_month:%B %Y}", value[0], unit, DataClass.REPORTED, L.balance_ref(balance, "stocks_end", f.last_month))]
        formula = "Ending stocks of the month before"
    elif line == "stocks_end":
        inputs = [named("stocks_begin"), _input("stock_change", "Net stock change over the month", value[k] - f.row(region, "stocks_begin")[k], unit, cls, ref("stock_change"), change=True)]
        formula = "Beginning stocks + net stock change"
    elif line == "stocks_commercial":
        inputs = [named("stocks_end"), _input("reserve", "Strategic Petroleum Reserve, held at its latest weekly level", value[k] - f.series(region, "stocks_end")[k], unit, cls, change=True)]
        formula = "Ending stocks − Strategic Petroleum Reserve"
    elif line == "net_imports":
        inputs, formula = [named("imports"), named("exports")], "Imports − exports"
    else:
        inputs, formula = [named(i) for i in f.days_of_supply], f"Stocks × 1,000 / {balance.row(f.days_of_supply[1]).label.lower()}"
    keys = [(f"M.stocks_commercial.CRUDE.{region}", 1)] if line == "stocks_commercial" else [(f"M.{t.component}.{t.product}.{region}", t.sign) for t in row.terms] if row else []
    past = f.bundle.table("metrics", filters=[("product", "==", product), ("region", "==", region), ("period", "==", "test"), ("lead", "==", lead)])
    past = next(past[past["item"] == line].itertuples(), None) if line in f.items else None
    rule, rule_miss = F.hardest_rule(past) if past else (None, None)
    months = f"{lead} month{'s' if lead > 1 else ''} ahead"
    when, made = (months, f"made {months}") if lead > 0 else ("The current month", "made during the month") if lead == 0 else ("Already over, but EIA has not published it yet", "made after the month had ended")
    record = "BARREL tests each line, not the figures that follow from them." if past is None else (
        f"Since 2022, figures for this line {made} have missed by {W.size(past.mae, unit)} on average. The best simple rule in those years, {F.rule_name(rule, line).lower()}, missed by {W.size(rule_miss, unit)}.")
    look = S.outlook(then, product, region)
    steo = look.values.get(line, pd.Series(dtype=float)).get(month)
    note = f"EIA's own outlook of {_day(look.issued)} has {W.size(steo, unit)}. " if steo is not None and pd.notna(steo) else ""
    covered = f"Weekly reports cover {100 * f.covered[k]:.0f}% of this month." if f.covered[k] > 0 else ""
    return _answer(
        repo, f"{label}, {PRODUCTS[product].name.lower()}, {REGIONS[region].name}", value[k], unit, cls, "M", month, origin, formula=formula,
        terms=[L._observation(then, key, f.last_month, sign) for key, sign in keys if then.info(key)], inputs=inputs, note=note + F.LIMITATIONS[0],
        model={"name": "Monthly forward balance", "how": " ".join(filter(None, [f.how(region, line), covered])) or "Follows from the other lines of the balance.", "is_rule": f.uses_rule(region, line, lead), "version": f.bundle.version,
               "trained_from": card.get("first_forecast"), "trained_through": card["trained_through"], "trained_at": card["created_at"], "live": f.live, "horizon": when,
               "made_from": f"The weekly report for the week ending {_day(origin)} and the monthly balance for {f.last_month:%B %Y}", "known_by": f.made_at.isoformat(),
               **_bands({q: f.series(region, line, f.low[q])[k] for q in f.low} if line in f.items else {}, {q: f.series(region, line, f.high[q])[k] for q in f.high} if line in f.items else {}),
               "average_miss": _known(past.mae) if past else None, "rule": F.rule_name(rule, line) if past else None, "rule_miss": _known(rule_miss), "tests": int(past.n) if past else None,
               "cover80": _known(past.cover80) if past else None, "record": record, "actual": None})


# ---------------------------------------------------------------------------
# The next weekly report
# ---------------------------------------------------------------------------
def _next_report(repo: Repo, key: str, week: pd.Timestamp) -> dict:
    from ..forecasting import models as M
    from ..forecasting import nowcast as N
    from ..forecasting import shared as X

    then = X.when_newest(repo, week - WEEK)
    n = X.next_report(then)
    e = n.estimates.get(key)
    if e is None or n.week != week:
        raise LookupError(f"BARREL has no estimate of {key} for the week ending {_day(week)}.")
    if e.value is None:
        raise LookupError("EIA left this figure out of the last report, so there is no estimate for the next one.")
    card, unit, cls, average = n.cards[e.target.measure], e.target.unit, X.nowcast_class(then, n), e.method == N.AVERAGE
    test, chosen, sure, hardest = e.entry["test"], e.method == e.entry["chosen"], N.confidence(e, card), N.hardest_rule(e.entry)
    weights = sorted(card["weights"].items(), key=lambda kv: -kv[1])
    how = f"A weighted average of {' and '.join(f'{M.MODELS[m].name.lower()} ({100 * w:.0f}%)' for m, w in weights)}. The weights come from 2015 to 2021." if average else N.RULES[e.method].how
    inputs = [_input("last", f"Last report, week ending {_day(week - WEEK)}", e.previous, unit, DataClass.REPORTED, L.series_ref(key, week - WEEK))]
    inputs += [_input(d.id, d.name, d.effect, unit, cls, change=True) for d in e.drivers] or [_input("change", "Expected change", e.change, unit, cls, change=True)]
    actual = repo.get(key).get(week)
    return _answer(
        repo, f"{e.target.name}, estimate for the next weekly report", e.value, unit, cls, "W", week, week - WEEK, formula="Last report + expected change", terms=[L._observation(then, key, week - WEEK)],
        inputs=inputs, note=" ".join(filter(None, [sure.text if sure else "", N.LIMITATIONS[1]])),
        model={"name": "Weighted average of models" if average else N.RULES[e.method].name, "how": how, "is_rule": not average, "version": n.versions[e.target.measure], "trained_from": card["train_start"],
               "trained_through": card["trained_through"] if n.live else None, "trained_at": card["created_at"], "live": n.live, "horizon": "The next weekly report",
               "made_from": N.based_on(n).removeprefix("Based on ").removesuffix(".").replace("the report", "The report", 1), "known_by": n.known_by.isoformat(timespec="seconds"), **_bands(e.low, e.high),
               "average_miss": test["mae"] if chosen else test["rule_mae"], "rule": N.RULES[hardest].name, "rule_miss": e.entry["against"][hardest]["mae"], "tests": test["n"], "cover80": test["cover80"] if chosen else None,
               "record": N.verdict(e.entry, X.corrected(N.KIND, n.cards).get((key, 1))), "actual": _known(actual)})


# ---------------------------------------------------------------------------
# The tightness score
# ---------------------------------------------------------------------------
def _score(repo: Repo, parts: list[str], at: pd.Timestamp) -> dict:
    from . import signal_features as F
    from . import tightness as T

    mix = parts[3].split("-") if len(parts) == 4 else []
    if parts[0] != "tightness" or len(parts) not in (3, 4) or mix and len(mix) != len(T.IDS):
        raise ValueError("This reference is not valid.")
    product, region = parts[1:3]
    weights = T.parse_weights(",".join(f"{c}:{w}" for c, w in zip(T.IDS, mix)))
    e = T.explain(repo, product, region, at, weights)
    if e["at"] != _iso(at) or e["score"] is None:
        raise LookupError(f"There is no tightness score for {e['title']} in the week ending {_day(at)}. {e['coverage_note']}")
    inputs = [_input("middle", "The middle of the scale", 50.0, "points", DataClass.DERIVED)]
    inputs += [_input(c["id"], f"{c['label']}, {c['effective_weight']:.0f}% of the weight", c["points"], "points", c["data_class"], c["ref"], change=True, note=c["sentence"]) for c in e["components"] if c["points"] is not None]
    stocks, test, other = F.series_keys(product, region)["stocks"], e["price_test"], e["sensitivity"]
    return _answer(
        repo, f"Tightness score, {e['title']}", e["score"], "of 100", DataClass.DERIVED, "W", at, at, formula="50 + the points of each part. Points are the weight times the distance from 50.",
        terms=[L._observation(repo, stocks, at)], inputs=inputs, note=" ".join(filter(None, [e["coverage_note"], T.LIMITATIONS[1]])),
        model={"name": "Weighted average of five seasonal percentiles", "how": T.METHOD, "is_rule": True, "version": None, "trained_from": None, "trained_through": None, "trained_at": None, "live": True,
               "horizon": "The current week", "made_from": f"The weekly report for the week ending {_day(at)} and the same weeks of the five years before", "known_by": release_for("W", at.date()).at.isoformat(),
               "low80": None, "high80": None, "low95": None, "high95": None, "average_miss": None, "rule": None, "rule_miss": None, "tests": None, "cover80": None, "actual": None,
               "record": "The score states a condition, so it cannot be right or wrong. " + (f"{'This test used the documented weights, not yours. ' if mix else ''}{test['later_sentence']}" if test else "BARREL has not tested this market against prices.")
                         + (f" Other weights would give {other['low']:.0f} to {other['high']:.0f}." if other.get("low") is not None and other.get("high") is not None else "")})
