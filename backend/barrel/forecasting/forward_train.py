"""Backtest the forward balance, choose how each line moves, and store the result.

Run it with ``python -m barrel.forecasting.train --only forward``, after "stocks".

The backtest makes two forecasts in every month since 2010: one with the first weekly report
from the 15th onwards, and one with the last report of the month. Each uses only what had been
released by then. As in the weekly models, 2015 to 2021 decide and the years since 2022 test.

If a simple rule wins that test for a line, the live forecast uses the rule. The same goes for
closing stocks in months 4 to 6, which lie beyond the weekly forecasts. The stored accuracy stays
that of the pattern that was tested, because a rule picked for winning the test has not been
tested itself.
"""

from __future__ import annotations

import logging
import time
import zlib

import numpy as np
import pandas as pd

from ..core.calendar import EASTERN
from ..core.provenance import made_with
from ..store.repo import Repo
from . import forward as F
from . import validation as V
from .features import FeatureBuilder, release_fingerprint
from .registry import Batch, Bundle, Registry
from .targets import FORECAST_PRODUCTS, FORECAST_REGIONS, HORIZONS

log = logging.getLogger("barrel.train")
FIRST_FORECAST = pd.Timestamp("2010-01-01")


def origins(p: F.Panel) -> list[tuple[int, bool, int, int]]:
    """Week, whether it is late in the month, latest published month, and month of the report."""
    local = p.releases.tz_convert(EASTERN).tz_localize(None)
    reports = pd.Series(np.arange(len(local)), index=local).sort_index()                  # EIA has published out of order a few times
    out = []
    for _, weeks in reports[FIRST_FORECAST:].groupby(pd.Grouper(freq="ME")):
        middle = weeks[weeks.index.day >= 15].iloc[:1]
        end = weeks[weeks.index.day >= 23].iloc[-1:]
        out += [(int(w), F.is_late(p.releases[w]), *p.origin(int(w))) for w in dict.fromkeys([*middle, *end])]
    return out


def _stored_forecasts(stocks: Bundle, p: F.Panel) -> np.ndarray:
    """The weekly models' walk-forward stock forecasts, by origin week, region and horizon."""
    out = np.full((len(p.weeks), len(FORECAST_REGIONS), len(HORIZONS)), np.nan)
    table = stocks.table("backtest")
    for (key, horizon), rows in table.groupby(["key", "horizon"], observed=True):
        _, _, product, region = key.split(".")
        if product == p.product:
            at = p.weeks.get_indexer(rows["week"])
            out[at, FORECAST_REGIONS.index(region), HORIZONS.index(horizon)] = rows[stocks.entry(key, int(horizon))["chosen"]]
    return out


def _outcomes(p: F.Panel, last: int, month: int) -> np.ndarray:
    """What happened, by region, item and lead. Months already published at the time are left out, and so is a line that EIA had not yet shown."""
    ahead = month + F.LEADS
    change, close, commercial = (a[:, ahead][:, None] for a in (p.change, p.close, p.commercial))
    out = np.concatenate([p.x[..., ahead], change, close, commercial], axis=1)
    out[..., ahead <= last] = np.nan
    for line, first in p.new.items():
        if last < first:
            out[:, line] = np.nan
    return out


def switch_if_beaten(choice: np.ndarray, choose: np.ndarray, test: np.ndarray) -> np.ndarray:
    """The live pattern of each region and line: the chosen one, or a simple rule that has done better since 2022.

    The rule is the one that did best from 2015 to 2021. Only months 1 to 6 count, because
    weekly reports decide the months before. ``choose`` and ``test`` hold the average miss by
    pattern, region, line and lead.
    """
    names, ahead = list(F.PATTERNS), F.LEADS >= 1
    choose, test = _mean(choose[..., ahead], -1), _mean(test[..., ahead], -1)
    rules = np.array([names.index(r) for r in F.RULES])
    rule = rules[np.argmin(np.nan_to_num(choose[rules], nan=np.inf), axis=0)]
    missed = lambda pick: np.take_along_axis(test, pick[None], axis=0)[0]
    return np.where(missed(rule) < missed(choice) - 1e-9, rule, choice)


def stock_rules_that_won(choose_rules: np.ndarray, test_rules: np.ndarray, test_path: np.ndarray) -> np.ndarray:
    """For each region, the simple rule that takes over closing stocks from month ``F.STOCK_RULE_FROM``, as a position in ``F.RULES``. -1 where the path stays.

    The rule is the one that did best from 2015 to 2021 in those months, and it has to have beaten the path since
    2022. The arrays hold the average miss by rule, region and lead, and that of the path by region and lead.
    """
    later = F.LEADS >= F.STOCK_RULE_FROM
    rule = np.argmin(_mean(choose_rules[..., later], -1), axis=0)
    missed = np.take_along_axis(_mean(test_rules[..., later], -1), rule[None], axis=0)[0]
    return np.where(missed < _mean(test_path[..., later], -1) - 1e-9, rule, -1)


def replay(p: F.Panel, starts: list, raws: list[F.Raw], truth: np.ndarray, choice: np.ndarray, fade: int, stock_rule: np.ndarray | None = None) -> tuple[F.Past, dict[float, np.ndarray]]:
    """Balance every forecast in turn, with weights and bands from errors that were public by then. Also returns which bands held."""
    before = np.stack([F.before_balancing(p, raw, choice, fade, last, m, stock_rule) for raw, (_, _, last, m) in zip(raws, starts)])
    past = F.Past(np.array([m for *_, m in starts]), np.array([late for _, late, *_ in starts]), before - truth, np.full(truth.shape, np.nan))
    inside = {level: np.full(past.final.shape, np.nan) for level in V.LEVELS}
    for o, (_, late, last, m) in enumerate(starts):
        radius = {level: past.radius(late, last, level) for level in V.LEVELS}
        past.final[o] = F.balanced(p, raws[o], before[o], past, late, last, m) - truth[o]
        for level, r in radius.items():
            inside[level][o] = np.where(np.isfinite(r) & np.isfinite(past.final[o]), np.abs(past.final[o]) <= r, np.nan)
    return past, inside


def backtest(p: F.Panel, stock_forecasts: np.ndarray) -> tuple[dict, list[dict]]:
    """Choices, past errors and accuracy for one product."""
    starts = origins(p)
    raws = [F.forecast_at(p, w, last, month, stock_forecasts[w]) for w, _, last, month in starts]
    truth = np.stack([_outcomes(p, last, month) for _, _, last, month in starts])                 # [forecast, region, item, lead]
    month = np.array([m for *_, m in starts])
    lines, calendar = len(p.rows), p.months.year.to_numpy()
    target = calendar[month[:, None] + F.LEADS]                                                   # year of the month being forecast
    years = {"choose": (target >= V.CHOOSE_YEARS[0]) & (target <= V.CHOOSE_YEARS[-1]),
             "test": np.broadcast_to((calendar[month] >= V.TEST_START.year)[:, None], target.shape)}

    def miss(forecast: np.ndarray, actual: np.ndarray, period: str) -> np.ndarray:
        """Average absolute error over forecasts, keeping the other axes."""
        error = np.abs(forecast - actual)
        error = np.where(years[period].reshape(len(starts), *[1] * (error.ndim - 2), len(F.LEADS)), error, np.nan)
        return _mean(error, 0)

    # Choices, on 2015 to 2021 only.
    patterns = np.stack([r.patterns for r in raws])                                               # [forecast, pattern, region, line, lead]
    by_pattern = miss(patterns, truth[:, None, :, :lines], "choose")
    choice = np.argmin(np.nan_to_num(_mean(by_pattern[: F.CANDIDATES], -1), nan=0.0), axis=0)
    stocks = np.stack([r.stocks for r in raws])                                                   # [forecast, fade, region, lead]
    level = _mean(miss(stocks, truth[:, None, :, lines + 1], "choose")[..., -4:], -1)             # leads 3 to 6, where fading matters
    fade = int(np.argmin((level / level[0]).mean(axis=1)))

    past, inside = replay(p, starts, raws, truth, choice, fade)

    # After the test: which lines should use a simple rule from now on? Their weights and bands need that rule's own errors.
    live_choice, end = switch_if_beaten(choice, by_pattern, miss(patterns, truth[:, None, :, :lines], "test")), truth[:, None, :, lines + 1]
    by_rule = np.stack([r.stock_rules for r in raws])                                             # [forecast, rule, region, lead]
    stock_rule = stock_rules_that_won(miss(by_rule, end, "choose"), miss(by_rule, end, "test"), miss(stocks[:, fade], end[:, 0], "test"))
    live = past if (live_choice == choice).all() and (stock_rule < 0).all() else replay(p, starts, raws, truth, live_choice, fade, stock_rule)[0]

    # Accuracy, next to simple rules that use the monthly report (for lines) or the latest weekly level (for stocks).
    reserve = F.RESERVE[:, None] * np.stack([r.reserve for r in raws])[:, None, :]                # [forecast, region, lead]
    simple = []
    for k in range(len(F.RULES)):
        levels = np.stack([r.stock_rules[k] for r in raws])
        change = np.stack([F.to_change(p, levels[o], last, m) for o, (_, _, last, m) in enumerate(starts)])
        simple.append(np.concatenate([np.stack([r.rules[k] for r in raws]), change[:, :, None], levels[:, :, None], (levels - reserve)[:, :, None]], axis=2))
    table = []
    results = {period: {"after": miss(past.final, 0.0, period), "before": miss(past.raw, 0.0, period), "rules": np.stack([miss(s, truth, period) for s in simple]),
                        "bias": _period_mean(past.final, years[period]), "n": _period_count(past.final, years[period]),
                        **{level: _period_mean(inside[level], years[period]) for level in V.LEVELS}} for period in years}
    names = list(F.RULES)
    for r, region in enumerate(FORECAST_REGIONS):
        for i, item in enumerate([*p.lines, *F.EXTRA]):
            for j, lead in enumerate(F.LEADS):
                chosen_on = results["choose"]["rules"][:, r, i, j]
                if not np.isfinite(chosen_on).any() and i not in p.new:
                    continue
                rule = 0 if i in p.new else int(np.nanargmin(chosen_on))                      # a new line has no earlier years, so its latest value is the rule to beat
                for period, res in results.items():
                    if res["n"][r, i, j]:
                        table.append({"product": p.product, "region": region, "item": item, "lead": int(lead), "period": period, "n": int(res["n"][r, i, j]), "mae": res["after"][r, i, j],
                                      "mae_before": res["before"][r, i, j], "bias": res["bias"][r, i, j], "rule": names[rule], "mae_rule": res["rules"][rule, r, i, j],
                                      **{f"mae_{n}": res["rules"][k, r, i, j] for k, n in enumerate(names)}, "cover80": res[0.80][r, i, j], "cover95": res[0.95][r, i, j]})
    # Half precision is ample for errors and keeps the file small.
    stored = {"month": month, "late": past.late, "fade": fade, "tested_stock_rule": np.full(len(FORECAST_REGIONS), -1), "live_stock_rule": stock_rule}
    for name, pick, errors in (("tested", choice, past), ("live", live_choice, live)):
        stored |= {f"{name}_choice": pick, f"{name}_raw": errors.raw.astype("float16"), f"{name}_final": errors.final.astype("float16")}
    return stored, table


def _mean(a: np.ndarray, axis: int) -> np.ndarray:
    count = np.isfinite(a).sum(axis=axis)
    return np.where(count > 0, np.nansum(a, axis=axis) / np.maximum(count, 1), np.nan)


def _period_mean(a: np.ndarray, rows: np.ndarray) -> np.ndarray:
    return _mean(np.where(rows[:, None, None], a, np.nan), 0)


def _period_count(a: np.ndarray, rows: np.ndarray) -> np.ndarray:
    return (np.isfinite(a) & rows[:, None, None]).sum(axis=0)


def train_forward(repo: Repo, settings=None, batch: Batch | None = None) -> str:
    """Backtest every product, then save. Returns the version."""
    started = time.monotonic()
    stocks = Registry("weekly", settings, batch).current("stocks")
    fb = FeatureBuilder(repo)
    params, table, patterns, switched, stock_rules, fades, figures, last = {}, [], {}, {}, {}, {}, {}, None
    for product in FORECAST_PRODUCTS:
        p = F.Panel(repo, product, fb)
        params[product], rows = backtest(p, _stored_forecasts(stocks, p))
        table += rows
        names = list(F.PATTERNS)
        tested, live = params[product]["tested_choice"], params[product]["live_choice"]
        patterns[product] = {r: {line: names[tested[i, k]] for k, line in enumerate(p.lines)} for i, r in enumerate(FORECAST_REGIONS)}
        switched[product] = {r: {p.lines[k]: names[live[i, k]] for k in np.flatnonzero(live[i] != tested[i])} for i, r in enumerate(FORECAST_REGIONS)}
        stock_rules[product] = {r: list(F.RULES)[k] for r, k in zip(FORECAST_REGIONS, params[product]["live_stock_rule"]) if k >= 0}
        fades[product], last = F.FADES[params[product]["fade"]], p.months[p.last]
        figures[product] = F.fingerprints(p, last, fb.weeks[-1])
        log.info("forward balance, %s: %s forecasts tested, %s of %s lines switch to a simple rule, and closing stocks from month %s in %s", product, len(params[product]["month"]), sum(map(len, switched[product].values())), live.size,
                 F.STOCK_RULE_FROM, ", ".join(stock_rules[product]) or "no region")
    card = {
        "measure": "forward", "label": "Monthly forward balance", "dataset_version": repo.version, "trained_through": f"{fb.weeks[-1]:%Y-%m-%d}", "last_month": f"{last:%Y-%m-%d}",
        "fitted_at": fb.releases[-1].isoformat(), "weekly_models": stocks.version, "choose_years": [V.CHOOSE_YEARS[0], V.CHOOSE_YEARS[-1]], "test_start": f"{V.TEST_START:%Y-%m-%d}",
        "data_fingerprint": f"{zlib.crc32(repr(figures).encode()):08x}", "figures": figures, "release_times": release_fingerprint(fb.weeks), **made_with("forward", "numpy", "pandas"),
        "first_forecast": f"{FIRST_FORECAST:%Y-%m-%d}", "leads": F.LEADS.tolist(), "patterns": patterns, "switched": switched, "stock_rules": stock_rules, "stock_rule_from_month": F.STOCK_RULE_FROM, "stock_gap_kept_each_month": fades, "error_forecasts": F.ERRORS,
        "seconds": round(time.monotonic() - started, 1), "models": [],
    }
    return Registry("forward", settings, batch).save("balance", card, params, {"metrics": pd.DataFrame(table)})
