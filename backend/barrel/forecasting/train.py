"""Train, test and store every forecast model.

    python -m barrel.forecasting.train                 everything, one part after another
    python -m barrel.forecasting.train --only stocks   one part: a measure, a series key, or "forward"
    python -m barrel.forecasting.train --quick         no trees and no SARIMAX. Quicker, but the live forecasts get weaker.
    python -m barrel.forecasting.train --list          what is trained now

Run it from the ``backend`` folder. The new models go live together at the end of the run.
If it fails or is stopped, the earlier models stay in use. A series key trains its whole
measure, because the tree models learn from all of its series together. The monthly balance
uses the weekly stock forecasts, so train "stocks" before "forward".

What happens for each measure and horizon
-----------------------------------------
1. Forecast 2015 to 2021 with every model, refitting each January.
2. On those years only, pick the ridge penalty and the three models that did best, and
   average those three.
3. Forecast 2022 to the latest week once, with those choices fixed. Record the results.
4. Fit the three models again on all data, for live use.

Then each series gets one method for all four horizons, so that its path cannot jump between
the models and a simple rule. A series uses the average if it beat the best simple rule by at
least 2% in 2015 to 2021, over the four horizons together. Otherwise it uses the simple rule,
which is the best one for each horizon. If the simple rule then beat the average in the test,
the live forecast uses the rule and says so.

Trials that chose on 2015 to 2018 and checked on 2019 to 2021 settled both points. Averaging
three models held up better than picking one winner for each series, and one method for each
series did slightly better than one for each horizon, with a much smaller worst case.

For the record: an earlier version chose a method for each horizon, and its stock results
since 2022 had been seen once before that rule was replaced. The trials above, on 2015 to
2021 only, decided the change. The models themselves stayed the same.
"""

from __future__ import annotations

import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "4")          # must be set before NumPy loads
os.environ.setdefault("OMP_NUM_THREADS", "4")

import argparse  # noqa: E402
import logging  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
import warnings  # noqa: E402
from types import SimpleNamespace  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from ..core.provenance import made_with  # noqa: E402
from ..store.repo import Repo, get_repo  # noqa: E402
from . import models as M  # noqa: E402
from . import validation as V  # noqa: E402
from . import weekly as W  # noqa: E402
from .features import FEATURES, FeatureBuilder, release_fingerprint  # noqa: E402
from .registry import Batch, Registry, utc_now  # noqa: E402
from .targets import HORIZONS, MEASURES, TARGETS, groups  # noqa: E402

log = logging.getLogger("barrel.train")
PERIODS = ("choose", "test")


# ---------------------------------------------------------------------------
# Choosing, on 2015 to 2021 only
# ---------------------------------------------------------------------------
def average_errors(run: V.Run, rows: np.ndarray) -> pd.DataFrame:
    """Average absolute error of every model (rows) for every series (columns), in the series' own unit."""
    out = {}
    for name, moves in run.moves.items():
        errors = []
        for j, d in enumerate(run.designs):
            miss = np.abs(moves[rows, j] - d.y.to_numpy()[rows]) * d.scale.to_numpy()[rows]
            errors.append(float(np.nanmean(miss)) if np.isfinite(miss).any() else np.nan)
        out[name] = errors
    return pd.DataFrame(out, index=[d.target.key for d in run.designs]).T


def tune(run: V.Run, rows: np.ndarray) -> tuple[float, list[str]]:
    """The ridge penalty and the models to average. Series count equally, whatever their size."""
    table = average_errors(run, rows)
    relative = table / table.loc[list(M.BASELINES)].min()
    ridge = relative.loc[[f"ridge@{a}" for a in V.ALPHAS]].mean(axis=1)
    alpha = float(ridge.idxmin().split("@")[1])
    run.moves["ridge"] = run.moves[f"ridge@{alpha}"]
    complete = relative.dropna().mean(axis=1)                        # SARIMAX covers only some series, so it is not averaged
    ranked = complete.drop([n for n in complete.index if n.startswith("ridge@") and n != f"ridge@{alpha}"]).rename({f"ridge@{alpha}": "ridge"}).sort_values()
    return alpha, list(ranked.index[: V.BLEND_SIZE])


# ---------------------------------------------------------------------------
# One measure
# ---------------------------------------------------------------------------
def uses_average(errors: list[pd.Series]) -> bool:
    """Did the average of three models clearly beat the best simple rule in 2015 to 2021? Takes one table of errors for each horizon."""
    ratio = np.mean([np.log(e["blend"] / e[list(M.BASELINES)].min()) for e in errors])
    return bool(np.exp(ratio) <= 1 - V.MIN_GAIN)


def switch_if_beaten(entries: list[dict]) -> None:
    """Use the simple rule live, at every horizon, if it beat the chosen average in the test over the four horizons together."""
    if entries[0]["chosen"] == "blend" and np.mean([np.log(e["test"]["mae"] / e["test"]["rule_mae"]) for e in entries]) > 0:
        for e in entries:
            e |= {"model": e["rule"], "switched": True}


def train_measure(repo: Repo, measure: str, registry: Registry, quick: bool = False) -> str:
    started = time.monotonic()
    fb = FeatureBuilder(repo)
    targets, unavailable = groups()[measure], {}
    runs, rows, errors, settings, trained, params = {}, {}, {}, {}, {}, {}
    for h in HORIZONS:
        designs = [fb.build(t, h) for t in targets]
        for d in [d for d in designs if not V.usable(d)]:
            unavailable[d.target.key] = _sparse_reason(d)
        run = V.Run([d for d in designs if V.usable(d)], {})
        options = {"trees": () if quick else ("boosting", "forest"), "sarimax": not quick}
        V.walk_forward(run, fb, V.CHOOSE_YEARS, V.CHOOSE_END, **options)
        choose_rows = np.asarray((run.weeks.year >= V.CHOOSE_YEARS[0]) & (run.weeks + pd.Timedelta(weeks=h) <= V.CHOOSE_END))
        alpha, members = tune(run, choose_rows)
        # 2021 again, because the run above left out the forecasts of that year whose outcome came in 2022. They count in neither period, but a replay shows them.
        V.walk_forward(run, fb, range(V.CHOOSE_YEARS[-1], run.weeks[-1].year + 1), alphas=(alpha,), **options)
        run.moves["ridge"] = run.moves[f"ridge@{alpha}"]
        run.moves = {n: m for n, m in run.moves.items() if "@" not in n}
        run.moves["blend"] = V.blend(run.moves, members)
        test_rows = np.asarray(run.weeks >= V.TEST_START)
        runs[h], rows[h], errors[h] = run, {"choose": choose_rows, "test": test_rows}, average_errors(run, choose_rows)
        settings[h], trained[h] = {"ridge_alpha": alpha, "blend": members}, _live_fits(run, h, alpha, members, params)
        log.info("%s, %s weeks ahead: penalty %s, average of %s", measure, h, alpha, ", ".join(members))

    entries, metric_rows, histories = [], [], []
    fitted = SimpleNamespace(params=lambda name: params.get(name, {}))
    for j, target in enumerate([d.target for d in runs[HORIZONS[0]].designs]):
        average, series = uses_average([errors[h][target.key] for h in HORIZONS]), []
        for h in HORIZONS:
            entry, table = _judge(runs[h], j, h, rows[h], errors[h][target.key], settings[h]["blend"], average)
            series.append(entry | {"settings": settings[h], "trained_rows": trained[h][j]})
            metric_rows += table
            histories.append(_history(runs[h], j, h))
        switch_if_beaten(series)
        for entry in series:
            d = runs[entry["horizon"]].designs[j]
            move = W.predict_move(fitted, entry["model"], d, fb.grid(target.key), entry["members"])
            entry["latest"] = float(d.anchor.iloc[-1] + d.scale.iloc[-1] * move)
        entries += series
    card = {
        "measure": measure, "label": MEASURES[measure], "quick": quick, "dataset_version": repo.version, "data_fingerprint": W.fingerprint(repo, measure), "trained_through": f"{fb.weeks[-1]:%Y-%m-%d}",
        "fitted_at": fb.releases[-1].isoformat(), "release_times": release_fingerprint(fb.weeks), "train_start": f"{V.TRAIN_START:%Y-%m-%d}", "choose_years": [V.CHOOSE_YEARS[0], V.CHOOSE_YEARS[-1]],
        "test_start": f"{V.TEST_START:%Y-%m-%d}", "horizons": list(HORIZONS), "weather": fb.has_weather, "weather_normal": fb.weather_normal, "features": list(FEATURES),
        "tree_settings": M.TREE_SETTINGS, "ridge_penalties": list(V.ALPHAS), "min_gain_pct": 100 * V.MIN_GAIN, "sarimax_order": list(M.SARIMAX_ORDER), "error_weeks": V.ERROR_WEEKS,
        **made_with("weekly", "numpy", "pandas", "scipy", "lightgbm", "statsmodels"),
        "seconds": round(time.monotonic() - started, 1), "unavailable": unavailable, "models": entries,
    }
    version = registry.save(measure, card, params, {"metrics": pd.DataFrame(metric_rows), "backtest": pd.concat(histories, ignore_index=True)})
    log.info("%s saved as %s in %.0f seconds", measure, version, time.monotonic() - started)
    return version


def _sparse_reason(d) -> str:
    weeks = d.last["2010-06-01":]
    return (f"EIA reported no barrels in {100 * (weeks == 0).mean():.0f}% of weeks since June 2010. "
            "A model has too little to learn from, so there is no forecast.")


def _live_fits(run: V.Run, h: int, alpha: float, members: list[str], params: dict) -> list[int]:
    """Fit the averaged models again on all outcomes published so far. Returns the training rows of each series."""
    now = run.designs[0].known_by[-1]
    masks = [V.training_rows(d, now) for d in run.designs]
    inputs = [M.tree_inputs(d) for d in run.designs]
    for d, mask, X in zip(run.designs, masks, inputs):
        key, y = d.target.key, d.y.to_numpy()
        if "ridge" in members:
            params[f"h{h}/ridge/{key}"] = M.fit_ridge(X[mask][:, : len(FEATURES)], y[mask], (alpha,))[alpha]
        if "seasonal_regression" in members:
            params[f"h{h}/seasonal_regression/{key}"] = M.fit_ridge(X[mask][:, : len(FEATURES)], y[mask], (V.SEASON_ALPHA,), M.SEASON_FEATURES)[V.SEASON_ALPHA]
        if "ets" in members:
            best = M.fit_ets(M.ets_moves(d, M.ets_states(M.ets_gap(d))), y, mask)
            if best is not None:
                params[f"h{h}/ets/{key}"] = {"weights": M._ETS_GRID[best]}
    for kind in [m for m in members if m in M.TREE_SETTINGS]:
        X = np.vstack([x[mask] for x, mask in zip(inputs, masks)])
        y = np.concatenate([d.y.to_numpy()[mask] for d, mask in zip(run.designs, masks)])
        params[f"h{h}/{kind}"] = M.pack_trees(M.fit_trees(kind, X, y))
    return [int(m.sum()) for m in masks]


def _judge(run: V.Run, j: int, h: int, rows: dict[str, np.ndarray], errors: pd.Series, members: list[str], average: bool) -> tuple[dict, list[dict]]:
    """Measure every model for one series and horizon in both periods, and compare the chosen one with each simple rule."""
    d = run.designs[j]
    t, scale, last, actual = d.target, d.scale.to_numpy(), d.last.to_numpy(), np.where(d.y.notna(), d.actual, np.nan)
    rule = str(errors[list(M.BASELINES)].idxmin())
    chosen = "blend" if average else rule
    table, stats, levels = [], {}, {n: d.to_level(m[:, j]) for n, m in run.moves.items()}
    for name, moves in run.moves.items():
        radii = V.walk_forward_radii(moves[:, j] - d.y.to_numpy(), d.known_by, d.outcome_known)
        for period, mask in rows.items():
            m = V.measures(actual[mask], levels[name][mask], last[mask])
            if not m["n"]:
                continue
            for level in V.LEVELS:
                m[f"cover{level * 100:.0f}"], m[f"width{level * 100:.0f}"] = V.coverage(actual[mask], levels[name][mask], (radii[level] * scale)[mask])
            stats[name, period] = m
            table.append({"key": t.key, "product": t.product, "region": t.region, "horizon": h, "period": period, "model": name, "chosen": name == chosen, **m})
    test, base = stats[chosen, "test"], stats[rule, "test"]
    against = {}
    for name in M.BASELINES:
        if name != chosen and (name, "test") in stats:
            miss = lambda n: (levels[n] - actual)[rows["test"]]
            _, p = V.diebold_mariano(miss(chosen), miss(name), h)
            against[name] = {"mae": stats[name, "test"]["mae"], "gain_pct": 100 * (1 - test["mae"] / stats[name, "test"]["mae"]), "p_value": p}
    entry = {
        "key": t.key, "name": t.name, "measure": t.measure, "product": t.product, "region": t.region, "unit": t.unit, "horizon": h,
        "model": chosen, "chosen": chosen, "rule": rule, "switched": False, "members": members if chosen == "blend" else [],
        "choose": {**stats[chosen, "choose"], "rule_mae": stats[rule, "choose"]["mae"]}, "test": {**test, "rule_mae": base["mae"]}, "against": against,
    }
    return entry, table


def _history(run: V.Run, j: int, h: int) -> pd.DataFrame:
    """Every walk-forward forecast for one series, as levels."""
    d = run.designs[j]
    rows = np.asarray(d.weeks.year >= V.CHOOSE_YEARS[0])
    frame = pd.DataFrame({"key": d.target.key, "horizon": h, "week": d.weeks[rows], "actual": np.where(d.y.notna(), d.actual, np.nan)[rows],
                          "last": d.last.to_numpy()[rows], "scale": d.scale.to_numpy()[rows], "normal": d.normal_level.to_numpy()[rows]})
    for name in M.MODELS:
        frame[name] = d.to_level(run.moves[name][:, j])[rows].astype("float32") if name in run.moves else np.float32("nan")
    return frame.astype({"key": "category", "horizon": "int16"})


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------
def parts_for(only: str | None) -> list[str]:
    everything = [*MEASURES, "forward"]
    if only is None:
        return everything
    part = TARGETS[only].measure if only in TARGETS else only
    if part not in everything:
        raise ValueError(f"Unknown target: {only}. Use a series key such as W.stocks_end.DISTILLATE.P1, or one of: {', '.join(everything)}.")
    return [part]


def run(repo: Repo, only: str | None = None, quick: bool = False, settings=None) -> list[str]:
    """Train the parts asked for, then switch to all of them at once. Returns the new versions."""
    out = []
    with Batch() as batch:
        for part in parts_for(only):
            if part == "forward":
                from .forward_train import train_forward

                out.append(train_forward(repo, settings, batch))
            else:
                out.append(train_measure(repo, part, Registry("weekly", settings, batch), quick))
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Train BARREL's forecasts.")
    p.add_argument("--only", metavar="TARGET", help=f"one measure ({', '.join(MEASURES)}), a series key, or forward")
    p.add_argument("--quick", action="store_true", help="leave out trees and SARIMAX. The weaker models become the live ones.")
    p.add_argument("--list", action="store_true", help="show what is trained now")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    warnings.filterwarnings("ignore", message="The 'generic' unit for NumPy timedelta")      # raised inside pandas
    if args.list:
        for kind in ("weekly", "forward"):
            registry = Registry(kind)
            for name in registry.names():
                card = registry.current(name).card
                print(f"{name:18} {card['version']:44} through {card['trained_through']}  dataset {card['dataset_version']}  {card['seconds']:.0f}s")
        return 0
    started = time.monotonic()
    try:
        versions = run(get_repo(), args.only, args.quick)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    print(f"Trained {len(versions)} part{'s' if len(versions) != 1 else ''} in {time.monotonic() - started:.0f} seconds, finished {utc_now():%Y-%m-%d %H:%M} UTC:")
    print("\n".join(f"  {v}" for v in versions))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
