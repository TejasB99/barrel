"""Train and test the nowcast of the next weekly report.

    python -m barrel.forecasting.nowcast_train                 both parts, one after the other
    python -m barrel.forecasting.nowcast_train --only stocks   one part: stocks or utilization

Run it from the ``backend`` folder. It takes two to three minutes. The result goes to
``data/models/nowcast/``, in the same form as the weekly forecasts (see ``registry.py``).
Both parts go live together at the end. If one fails, the earlier models stay in use.
``python -m barrel.training --only nowcast`` does the same, then records the next estimate and
checks every forecast model.

An estimate that is already in the ledger stands. If the ledger has one for the next report, the
new models start with the report after it, and the ones before them serve until then. The card
says so in ``first_report`` and ``before``.

What happens
------------
1. For every week from 2015 to 2021, make an estimate one hour before the report with every
   model of the weekly forecasts. The models are fitted again each January, on outcomes that
   were already public.
2. On those years only, choose the ridge penalty and the three best models, and fit the
   weights of their average. The weights are the same for every series of one measure. They
   are not negative and add up to 1.
3. A series uses the average if it beat the best simple rule by at least 2% in those years.
   Otherwise it uses the rule. The simple rules are: no change, the five-year average change
   and last year's change.
4. Make the regions add up to the US.
5. Do the same for every week since 2022, once, with those choices fixed. That is the test.
6. Fit the chosen models on all data, for live use. Where a simple rule beat the average in
   the test, the live estimate uses the rule and says so.

Settled on 2015 to 2021, by choosing on 2015 to 2018 and checking on 2019 to 2021, and then
the other way round: fitted weights held up at least as well as a plain average of three
models in both directions, for both measures. Making the regions add up cost no accuracy.

Every step is repeated with only what was public when the earlier report came out. A replay
shows that estimate for dates between two reports, and the comparison shows what the extra
week of weather and prices is worth.
"""

from __future__ import annotations

import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "4")          # must be set before NumPy loads
os.environ.setdefault("OMP_NUM_THREADS", "4")

import argparse  # noqa: E402
import logging  # noqa: E402
import time  # noqa: E402
import warnings  # noqa: E402
from dataclasses import dataclass  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from ..core.provenance import made_with  # noqa: E402
from ..store.repo import Repo, get_repo  # noqa: E402
from . import models as M  # noqa: E402
from . import nowcast as N  # noqa: E402
from . import validation as V  # noqa: E402
from . import weekly as W  # noqa: E402
from .features import FEATURES, WEATHER_NORMAL, WEEK, FeatureBuilder, release_fingerprint  # noqa: E402
from .ledger import PROSPECTIVE, Ledger  # noqa: E402
from .registry import Batch, NotTrained, Registry  # noqa: E402
from .targets import MEASURES, groups  # noqa: E402
from .train import average_errors  # noqa: E402

log = logging.getLogger("barrel.nowcast")
SMALLEST_WEIGHT = 0.05                          # a model with less than this adds work and no accuracy
#: Chance of the direction called, for the table that checks how often such calls came true.
SURENESS = (0.5, 0.6, 0.7, 0.8, 0.9, 1.0)


@dataclass(frozen=True)
class Method:
    """Everything chosen on 2015 to 2021."""

    alpha: float                                # ridge penalty
    weights: dict[str, float]                   # model -> weight
    ranking: dict[str, float]                   # model -> average miss divided by that of the best simple rule
    use: list[str]                              # for each series, the average or a simple rule


@dataclass
class Track:
    """Walk-forward estimates, one row for each origin week and one column for each series. Moves are in typical surprises."""

    run: V.Run
    base: np.ndarray
    moves: np.ndarray
    radii: dict[float, np.ndarray]
    chance: np.ndarray

    def level(self, moves: np.ndarray) -> np.ndarray:
        return _stack(self.run, "anchor") + _stack(self.run, "scale") * moves


def _stack(run: V.Run, name: str) -> np.ndarray:
    return np.column_stack([getattr(d, name).to_numpy() for d in run.designs])


# ---------------------------------------------------------------------------
# Choosing, on 2015 to 2021 only
# ---------------------------------------------------------------------------
def choose_method(run: V.Run, rows: np.ndarray) -> Method:
    miss = average_errors(run, rows)
    relative = (miss / miss.loc[list(N.RULES)].min()).drop(index=[m for m in M.BASELINES if m not in N.RULES])
    ridge = relative.loc[[f"ridge@{a}" for a in V.ALPHAS]].mean(axis=1)
    alpha = float(ridge.idxmin().split("@")[1])
    run.moves["ridge"] = run.moves[f"ridge@{alpha}"]
    ranking = relative.drop(index=[f"ridge@{a}" for a in V.ALPHAS if a != alpha]).rename(index={f"ridge@{alpha}": "ridge"}).mean(axis=1).sort_values()
    best = [m for m in ranking.index if m not in N.RULES][: V.BLEND_SIZE]
    weights = fit_weights(np.stack([run.moves[m][rows] for m in best]), _stack(run, "y")[rows])
    weights = {m: float(w) for m, w in zip(best, weights) if w > 0}
    average = sum(w * run.moves[m] for m, w in weights.items())
    size = _stack(run, "scale")[rows]
    own = np.nanmean(np.abs(average[rows] - _stack(run, "y")[rows]) * size, axis=0)
    rules, bar = miss.loc[list(N.RULES)], 1 - V.MIN_GAIN
    use = [N.AVERAGE if own[j] <= bar * rules[key].min() else str(rules[key].idxmin()) for j, key in enumerate(miss.columns)]
    return Method(alpha, weights, {m: float(x) for m, x in ranking.items()}, use)


def fit_weights(moves: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Non-negative weights that add up to 1, fitted on every series together. ``moves`` is [model, week, series].

    The largest 1% of moves are left out, so that the spring of 2020 does not decide the weights.
    """
    from scipy.optimize import nnls                         # only training needs it, so the server never loads it

    X, target = moves.reshape(len(moves), -1).T, y.ravel()
    ok = np.isfinite(X).all(axis=1) & np.isfinite(target)
    ok &= np.abs(target) <= np.quantile(np.abs(target[ok]), 0.99)
    weights = nnls(X[ok], target[ok])[0]
    weights = np.where(weights >= SMALLEST_WEIGHT * weights.sum(), weights, 0.0)
    return weights / weights.sum()


# ---------------------------------------------------------------------------
# Walk-forward estimates
# ---------------------------------------------------------------------------
def track(run: V.Run, method: Method, use: list[str], share: np.ndarray) -> Track:
    """The estimates that would have been made each week. Every band and adjustment uses only misses that were known by then."""
    y, average = _stack(run, "y"), sum(w * run.moves[m] for m, w in method.weights.items())
    base = np.column_stack([average[:, j] if u == N.AVERAGE else np.where(np.isfinite(average[:, j]), run.moves[u][:, j], np.nan) for j, u in enumerate(use)])
    mse = np.column_stack([_mean_square(known_misses(y[:, j] - base[:, j], d.known_by, d.outcome_known)) for j, d in enumerate(run.designs)])
    moves = N.add_up(base, _stack(run, "scale"), mse, share, N.blocks([d.target for d in run.designs]))
    radii = {level: np.full(y.shape, np.nan) for level in V.LEVELS}
    chance = np.full(y.shape, np.nan)
    for j, d in enumerate(run.designs):
        misses = y[:, j] - moves[:, j]
        for level, r in V.walk_forward_radii(misses, d.known_by, d.outcome_known).items():
            radii[level][:, j] = np.where(np.isfinite(moves[:, j]), r, np.nan)
        for t, window in enumerate(known_misses(misses, d.known_by, d.outcome_known)):
            value = N.chance_of_rise(moves[t, j], window)
            chance[t, j] = np.nan if value is None else value
    return Track(run, base, moves, radii, chance)


def known_misses(misses: np.ndarray, known_by: pd.DatetimeIndex, outcome_known: pd.DatetimeIndex) -> np.ndarray:
    """The last five years of misses that were public when each estimate was made. One row for each origin week."""
    n = len(misses)
    newest = np.searchsorted(np.maximum.accumulate(outcome_known.asi8), known_by.asi8, side="right") - 1
    padded = np.r_[np.full(V.ERROR_WEEKS, np.nan), misses]
    return np.lib.stride_tricks.sliding_window_view(padded, V.ERROR_WEEKS)[np.minimum(newest, np.arange(n) - 1) + 1]


def _mean_square(windows: np.ndarray) -> np.ndarray:
    """Average squared miss. 1 while there are too few, which is about the square of a typical surprise."""
    count = np.sum(~np.isnan(windows), axis=1)
    return np.where(count >= V.MIN_ERRORS, np.nansum(windows**2, axis=1) / np.maximum(count, 1), 1.0)


def add_rules(run: V.Run) -> None:
    for name in N.RULES:
        run.moves[name] = np.column_stack([N.rule_moves(d)[name] for d in run.designs])


# ---------------------------------------------------------------------------
# One measure
# ---------------------------------------------------------------------------
def periods(run: V.Run) -> dict[str, np.ndarray]:
    target = run.designs[0].target_weeks
    return {"choose": np.asarray((run.weeks.year >= V.CHOOSE_YEARS[0]) & (target <= V.CHOOSE_END)), "test": np.asarray(target > V.CHOOSE_END)}


def choose(repo: Repo, measure: str, fb: FeatureBuilder) -> tuple[V.Run, Method, np.ndarray]:
    """Everything that uses 2015 to 2021. Returns the run so that the test can continue it."""
    run = V.Run([fb.build(t, 1, fb.eve()) for t in groups()[measure]], {})
    # SARIMAX covers a few series only, so it could not be part of an average for all of them.
    V.walk_forward(run, fb, V.CHOOSE_YEARS, V.CHOOSE_END, sarimax=False)
    add_rules(run)
    return run, choose_method(run, periods(run)["choose"]), N.shares(fb, measure)


def first_report(repo: Repo, ledger: Ledger) -> pd.Timestamp:
    """The week of the first report that new models estimate: the next one that has no estimate in the ledger yet."""
    recorded, week = {r.line["week"] for r in ledger.records() if r.line["kind"] == PROSPECTIVE}, repo.latest_period("W") + WEEK
    while f"{week:%Y-%m-%d}" in recorded:
        week += WEEK
    return week


def serves_until_then(registry: Registry, measure: str, first: pd.Timestamp, newest: pd.Timestamp) -> str | None:
    """The version that estimates the reports before ``first``. None if the new models start with the next report, or if there is none."""
    if first <= newest + WEEK:
        return None
    try:
        return registry.serving(measure, newest + WEEK).version
    except NotTrained:
        return None


def train_measure(repo: Repo, measure: str, registry: Registry, begin: pd.Timestamp | None = None) -> str:
    """``begin`` is the week of the first report that the new models estimate. Without it, that is the next one."""
    started = time.monotonic()
    fb = FeatureBuilder(repo)
    run, method, share = choose(repo, measure, fb)
    log.info("%s: ridge penalty %s, weights %s, simple rule for %s of %s series", measure, method.alpha, {m: round(w, 2) for m, w in method.weights.items()},
             sum(u != N.AVERAGE for u in method.use), len(method.use))
    fixed = {"alphas": (method.alpha,), "trees": tuple(m for m in method.weights if m in M.TREE_SETTINGS), "sarimax": False}
    years = range(V.CHOOSE_YEARS[-1], run.weeks[-1].year + 1)           # 2021 again, for the week whose report came out in 2022
    V.walk_forward(run, fb, years, **fixed)
    early = V.Run([fb.build(t, 1) for t in groups()[measure]], {})
    V.walk_forward(early, fb, range(V.CHOOSE_YEARS[0], run.weeks[-1].year + 1), **fixed)
    for r in (run, early):
        r.moves["ridge"] = r.moves[f"ridge@{method.alpha}"]
        add_rules(r)
    chosen, first = track(run, method, method.use, share), track(early, method, method.use, share)
    rows = periods(run)
    entries, metrics = zip(*(_judge(chosen, first, j, method, rows) for j in range(len(run.designs))))
    use = [e["model"] for e in entries]
    live = chosen if use == method.use else track(run, method, use, share)
    params = _live_fits(run, method)
    for j, e in enumerate(entries):
        misses = _stack(run, "y")[:, j] - live.moves[:, j]
        params[f"misses/{e['key']}"] = {"values": misses[~np.isnan(misses)][-V.ERROR_WEEKS:].astype("float32")}
        base = _stack(run, "y")[:, j] - live.base[:, j]
        e["base_mse"] = float(np.mean(base[~np.isnan(base)][-V.ERROR_WEEKS:] ** 2))
    card = {
        "measure": measure, "label": f"Next report: {MEASURES[measure].lower()}", "dataset_version": repo.version, "data_fingerprint": W.fingerprint(repo, measure),
        "trained_through": f"{fb.weeks[-1]:%Y-%m-%d}", "fitted_at": fb.releases[-1].isoformat(), "release_times": release_fingerprint(fb.weeks), "train_start": f"{V.TRAIN_START:%Y-%m-%d}", "choose_years": [V.CHOOSE_YEARS[0], V.CHOOSE_YEARS[-1]],
        "test_start": f"{V.TEST_START:%Y-%m-%d}", "horizons": [1], "made": "one hour before the report", "weather": fb.has_weather, "features": list(FEATURES), "ridge_alpha": method.alpha,
        "weights": method.weights, "ranking": method.ranking, "calibration": calibration(chosen, rows["test"]), "calibration_choose": calibration(chosen, rows["choose"]),
        "min_gain_pct": 100 * V.MIN_GAIN, "error_weeks": V.ERROR_WEEKS, "tree_settings": {k: M.TREE_SETTINGS[k] for k in fixed["trees"]}, "weather_normal": fb.weather_normal,
        "first_report": f"{begin or fb.weeks[-1] + WEEK:%Y-%m-%d}", "before": None if begin is None else serves_until_then(registry, measure, begin, fb.weeks[-1]),
        **made_with(N.KIND, "numpy", "pandas", "lightgbm", "scipy"), "seconds": round(time.monotonic() - started, 1), "unavailable": {}, "models": list(entries),
    }
    version = registry.save(measure, card, params, {"metrics": pd.DataFrame([m for part in metrics for m in part]), "backtest": _history(chosen, first, live, method)})
    log.info("%s saved as %s in %.0f seconds", measure, version, time.monotonic() - started)
    return version


def _judge(t: Track, early: Track, j: int, method: Method, rows: dict[str, np.ndarray]) -> tuple[dict, list[dict]]:
    """Measure the estimate and every simple rule for one series in both periods."""
    d, run = t.run.designs[j], t.run
    target, scale, last, actual = d.target, d.scale.to_numpy(), d.last.to_numpy(), np.where(d.y.notna(), d.actual, np.nan)
    levels = {name: run.moves[name][:, j] for name in N.RULES} | {m: run.moves[m][:, j] for m in method.weights} | {"base": t.base[:, j], "estimate": t.moves[:, j]}
    levels = {name: last + scale * moves for name, moves in levels.items()} | {"early": early.level(early.moves)[:, j]}
    chosen, stats, table = method.use[j], {}, []
    for name, level in levels.items():
        for period, mask in rows.items():
            m = V.measures(actual[mask], level[mask], last[mask])
            if name in ("estimate", "early"):
                radii = (t if name == "estimate" else early).radii
                for k in V.LEVELS:
                    m[f"cover{100 * k:.0f}"], m[f"width{100 * k:.0f}"] = V.coverage(actual[mask], level[mask], (radii[k][:, j] * scale)[mask])
            stats[name, period] = m
            table.append({"key": target.key, "product": target.product, "region": target.region, "horizon": 1, "period": period, "model": name, **m})
    rule = min(N.RULES, key=lambda r: stats[r, "choose"]["mae"])
    against, miss = {}, lambda name: (levels[name] - actual)[rows["test"]]
    for name in N.RULES:
        mae = stats[name, "test"]["mae"]
        against[name] = {"mae": mae, "gain_pct": 100 * (1 - stats["estimate", "test"]["mae"] / mae), "p_value": V.diebold_mariano(miss("estimate"), miss(name), 1)[1]}
    beaten = chosen == N.AVERAGE and stats["estimate", "test"]["mae"] > stats[rule, "test"]["mae"]
    entry = {
        "key": target.key, "name": target.name, "measure": target.measure, "product": target.product, "region": target.region, "unit": target.unit, "horizon": 1,
        "model": rule if beaten else chosen, "chosen": chosen, "rule": rule, "switched": beaten, "members": list(method.weights) if chosen == N.AVERAGE else [],
        **{period: {**stats["estimate", period], "rule_mae": stats[rule, period]["mae"], "early_mae": stats["early", period]["mae"]} for period in rows}, "against": against,
        "trained_rows": int(V.training_rows(d, d.known_by[-1]).sum()),
    }
    return entry, table


def calibration(t: Track, rows: np.ndarray) -> list[dict]:
    """How often the direction was right, by how sure the nowcast was. Every series together."""
    y, chance = _stack(t.run, "y")[rows].ravel(), t.chance[rows].ravel()
    ok = np.isfinite(y) & np.isfinite(chance) & (y != 0)
    sure, right = np.maximum(chance, 1 - chance)[ok], ((chance >= 0.5) == (y > 0))[ok]
    out = []
    for low, high in zip(SURENESS, SURENESS[1:]):
        inside = (sure >= low) & ((sure < high) | (high == 1.0))
        out.append({"from": low, "to": high, "n": int(inside.sum()), "said": float(sure[inside].mean()) if inside.any() else None, "right": float(right[inside].mean()) if inside.any() else None})
    return out


def _live_fits(run: V.Run, method: Method) -> dict[str, dict]:
    """Fit the models in the average again on every outcome published so far."""
    params: dict[str, dict] = {}
    now = run.designs[0].known_by[-1]
    masks, inputs = [V.training_rows(d, now) for d in run.designs], [M.tree_inputs(d) for d in run.designs]
    for d, mask, X in zip(run.designs, masks, inputs):
        key, y = d.target.key, d.y.to_numpy()
        if "ridge" in method.weights:
            params[f"h1/ridge/{key}"] = M.fit_ridge(X[mask][:, : len(FEATURES)], y[mask], (method.alpha,))[method.alpha]
        if "seasonal_regression" in method.weights:
            params[f"h1/seasonal_regression/{key}"] = M.fit_ridge(X[mask][:, : len(FEATURES)], y[mask], (V.SEASON_ALPHA,), M.SEASON_FEATURES)[V.SEASON_ALPHA]
        if "ets" in method.weights:
            params[f"h1/ets/{key}"] = {"weights": M._ETS_GRID[M.fit_ets(M.ets_moves(d, M.ets_states(M.ets_gap(d))), y, mask)]}
    X, y = np.vstack([x[m] for x, m in zip(inputs, masks)]), np.concatenate([d.y.to_numpy()[m] for d, m in zip(run.designs, masks)])
    for kind in [m for m in method.weights if m in M.TREE_SETTINGS]:
        params[f"h1/{kind}"] = M.pack_trees(M.fit_trees(kind, X, y))
    return params


def _history(t: Track, early: Track, live: Track, method: Method) -> pd.DataFrame:
    """Every walk-forward estimate as a level, with its bands. Rows are origin weeks."""
    rows, frames = np.asarray(t.run.weeks.year >= V.CHOOSE_YEARS[0]), []
    for j, d in enumerate(t.run.designs):
        last, scale = d.last.to_numpy(), d.scale.to_numpy()
        out = {"key": d.target.key, "week": d.weeks[rows], "target_week": d.target_weeks[rows], "actual": np.where(d.y.notna(), d.actual, np.nan)[rows], "last": last[rows], "scale": scale[rows]}
        level = lambda moves: (last + scale * moves)[rows]
        out |= {name: level(t.run.moves[name][:, j]) for name in (*N.RULES, *method.weights)}
        for prefix, source in (("", t), ("early_", early)):
            value = level(source.moves[:, j])
            out[f"{prefix}estimate"], out[f"{prefix}chance"] = value, source.chance[rows, j]
            for k, radius in source.radii.items():
                half = (radius[:, j] * scale)[rows]
                out[f"{prefix}low{100 * k:.0f}"], out[f"{prefix}high{100 * k:.0f}"] = np.maximum(value - half, 0.0), value + half
        out["in_use"] = level(live.moves[:, j])                     # the same unless a simple rule took over after the test
        frames.append(pd.DataFrame(out))
    return pd.concat(frames, ignore_index=True).astype({"key": "category"})


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Train and test the nowcast of the next weekly report.")
    p.add_argument("--only", choices=N.MEASURES, help="train one part")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    warnings.filterwarnings("ignore", message="The 'generic' unit for NumPy timedelta")      # raised inside pandas
    started, repo = time.monotonic(), get_repo()
    begin = first_report(repo, Ledger())
    with Batch() as batch:
        versions = [train_measure(repo, m, Registry(N.KIND, batch=batch), begin) for m in ([args.only] if args.only else N.MEASURES)]
    print(f"Trained {' and '.join(versions)} in {time.monotonic() - started:.0f} seconds.")
    if begin > repo.latest_period("W") + WEEK:
        print(f"The estimates of the next report are in the ledger and stand. So these models start with the report for the week ending {begin.day} {begin:%B %Y}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
