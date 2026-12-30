"""Fit, test and store the fair-value models for the NYH - USGC ULSD spread.

    cd backend && ../.venv/Scripts/python.exe -m barrel.analytics.train_fairvalue

A refresh runs it when EIA's figures or the weather are new. It takes under a minute and writes two files to ``data/models/fairvalue/``:
a report (settings, coefficients, tests) and one row for every weekly report since the first estimate.

The order of work is what keeps the test honest:

1. Choose each model's settings, the model to show and the kind of range on weeks up to the end of 2019.
2. Freeze them, then walk forward through every week. The weeks from 2020 are the test.
3. Fit one regression on all weeks for the statistical checks. Its results describe the
   relationship. They are not used for any estimate.
"""

from __future__ import annotations

import argparse
import logging
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import get_settings
from ..core.provenance import made_with
from ..store.raw import atomic_write_bytes, atomic_write_json
from ..store.repo import Repo, get_repo
from . import fairvalue as V

log = logging.getLogger("barrel.fairvalue")
HAC_LAGS = 13                       # weeks of overlap allowed for in standard errors: one quarter


# ---------------------------------------------------------------------------
# Choosing settings
# ---------------------------------------------------------------------------
def tune(data: pd.DataFrame, inputs: list[str]) -> list[dict]:
    """Try each setting on the tuning years only, refitting once a quarter. Lowest root mean squared error wins."""
    out = []
    for c in V.candidates(inputs):
        tried = []
        for s in c.settings:
            estimate = V.walk_forward(data, inputs, lambda: c.make(**s), every=13, until=V.TUNING_END)["estimate"]
            tried.append({"settings": s, **V.score(data["spread"].reindex(estimate.index), estimate)})
        best = min(tried, key=lambda r: r["rmse"])
        out.append({"id": c.id, "name": c.name, "description": c.description, "settings": best["settings"], "tuning_rmse": best["rmse"], "tried": tried})
    return out


def choose_range(weeks: pd.DataFrame, model: str) -> tuple[dict, list[dict]]:
    """Try each kind of range on the tuning years only. The lowest average score over both levels wins.

    All kinds are rated on the same weeks: those for which every one of them has a range. A kind
    that starts later would otherwise be judged on calmer or wilder weeks than the others.
    """
    past = weeks[weeks.index <= V.TUNING_END]
    known = V.published_outcomes(past)
    found = [V.ranges(past, model, kind, known) for kind in V.RANGES]
    rated = past["spread"].notna() & np.logical_and.reduce([f.notna().all(axis=1) for f in found])
    actual, tried = past["spread"][rated], []
    for kind, f in zip(V.RANGES, found):
        row = {**kind, "rated_weeks": int(rated.sum())}
        for level in V.LEVELS:
            low, high = f.loc[rated, f"low{level}"], f.loc[rated, f"high{level}"]
            row[f"score{level}"], row[f"inside{level}"] = V.range_score(actual, low, high, level), float(100 * actual.between(low, high).mean())
        tried.append(row)
    best = min(tried, key=lambda r: sum(r[f"score{level}"] for level in V.LEVELS))
    return {k: best[k] for k in V.RANGES[0]}, tried


# ---------------------------------------------------------------------------
# Statistical checks on the regression
# ---------------------------------------------------------------------------
def regression(data: pd.DataFrame, inputs: list[str]) -> tuple[dict, np.ndarray, pd.Series]:
    """Least squares on every week, with standard errors that allow for persistent errors (Newey-West)."""
    import statsmodels.api as sm

    rows = data.dropna(subset=["spread", *inputs])
    x, y = rows[inputs], rows["spread"]
    z = (x - x.mean()) / x.std()
    fit = sm.OLS(y.to_numpy(), sm.add_constant(z.to_numpy())).fit(cov_type="HAC", cov_kwds={"maxlags": HAC_LAGS, "use_correction": True})
    plain = sm.OLS(y.to_numpy(), sm.add_constant(z.to_numpy())).fit()
    lines = []
    for n, i in enumerate(inputs, start=1):
        d, sd = V.INPUTS[i], float(x[i].std())
        lines.append({"id": i, "label": d.label, "unit": d.unit, "typical_move": sd, "effect": float(fit.params[n]), "per_unit": float(fit.params[n]) / sd,
                      "se": float(fit.bse[n]), "se_naive": float(plain.bse[n]), "t": float(fit.tvalues[n]), "p": float(fit.pvalues[n]),
                      "low": float(fit.conf_int()[n][0]), "high": float(fit.conf_int()[n][1]), "expected_sign": d.sign,
                      "sign_agrees": None if d.sign == 0 else bool(np.sign(fit.params[n]) == d.sign)})
    summary = {"weeks": int(len(rows)), "start": f"{rows.index[0]:%Y-%m-%d}", "end": f"{rows.index[-1]:%Y-%m-%d}", "r2": float(fit.rsquared), "average": float(y.mean()), "coefficients": lines}
    return summary, np.column_stack([np.ones(len(z)), z.to_numpy()]), pd.Series(fit.resid, index=rows.index)


def stationarity(s: pd.Series) -> dict:
    """Two tests that ask opposite questions. ADF starts from "it wanders without limit". KPSS starts from "it returns to a mean"."""
    from statsmodels.tsa.stattools import adfuller, kpss

    v = s.dropna().to_numpy(dtype=float)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")       # KPSS warns when its p-value is outside its table
        adf_p, kpss_p = float(adfuller(v, autolag="AIC")[1]), float(kpss(v, regression="c", nlags="auto")[1])
    if adf_p < 0.05 and kpss_p >= 0.05:
        verdict = "returns to a mean"
    elif adf_p >= 0.05 and kpss_p < 0.05:
        verdict = "wanders"
    else:
        verdict = "returns to a mean, but the mean has shifted" if adf_p < 0.05 else "unclear"
    return {"adf_p": adf_p, "kpss_p": kpss_p, "verdict": verdict}


def autocorrelation(residual: pd.Series) -> dict:
    from statsmodels.stats.diagnostic import acorr_ljungbox
    from statsmodels.stats.stattools import durbin_watson

    e = residual.to_numpy()
    rho = float(np.corrcoef(e[1:], e[:-1])[0, 1])
    return {"lag1": rho, "durbin_watson": float(durbin_watson(e)), "ljung_box_p": float(acorr_ljungbox(e, lags=[13])["lb_pvalue"].iloc[0]),
            "weeks": int(len(e)), "effective_weeks": float(len(e) * (1 - rho) / (1 + rho))}


def collinearity(x: pd.DataFrame) -> dict:
    """Variance inflation: how many times larger a coefficient's variance is because the inputs overlap."""
    corr = x.corr().to_numpy()
    vif = np.diag(np.linalg.inv(corr))
    pairs = np.abs(corr - np.eye(len(corr)))
    a, b = np.unravel_index(int(pairs.argmax()), pairs.shape)
    eigen = np.linalg.eigvalsh(corr)
    return {"vif": {c: float(v) for c, v in zip(x.columns, vif)}, "largest": float(vif.max()), "condition_number": float(np.sqrt(eigen.max() / eigen.min())),
            "closest_pair": [x.columns[min(a, b)], x.columns[max(a, b)]], "closest_correlation": float(corr[a, b])}


def break_test(z: np.ndarray, y: np.ndarray, index: pd.DatetimeIndex, trim: float = 0.15, step: int = 4, draws: int = 399, block: int = 26, seed: int = 11) -> dict:
    """Did the relationship change at some unknown date?

    For every possible date in the middle of the sample, compare one regression with two. The
    largest gain is the statistic. Ordinary tables would find a break almost every time here, because
    errors last for weeks. So the bar comes from simulated histories that have no break and the
    same run of errors, resampled in half-year blocks.
    """
    n, k = z.shape
    cuts = np.arange(int(n * trim), int(n * (1 - trim)), step)
    beta = np.linalg.lstsq(z, y, rcond=None)[0]
    fitted, errors = z @ beta, y - z @ beta
    rng = np.random.default_rng(seed)
    starts = rng.integers(0, n - block + 1, size=(draws, int(np.ceil(n / block))))
    drawn = np.stack([np.concatenate([errors[s:s + block] for s in row])[:n] for row in starts], axis=1)
    many = np.column_stack([y, fitted[:, None] + drawn])                       # the real history, then the simulated ones
    a = np.cumsum(z[:, :, None] * z[:, None, :], axis=0)
    b = np.cumsum(z[:, :, None] * many[:, None, :], axis=0)
    c = np.cumsum(many**2, axis=0)
    left = lambda aa, bb, cc: cc - np.einsum("kd,kd->d", bb, np.linalg.solve(aa, bb))
    whole = left(a[-1], b[-1], c[-1])
    gain = np.empty((len(cuts), many.shape[1]))
    for i, cut in enumerate(cuts):
        split = left(a[cut - 1], b[cut - 1], c[cut - 1]) + left(a[-1] - a[cut - 1], b[-1] - b[cut - 1], c[-1] - c[cut - 1])
        gain[i] = ((whole - split) / k) / (split / (n - 2 * k))
    best = gain.max(axis=0)
    return {"statistic": float(best[0]), "p": float((1 + np.sum(best[1:] >= best[0])) / (draws + 1)), "date": f"{index[cuts[int(gain[:, 0].argmax())]]:%Y-%m-%d}",
            "bar_95": float(np.quantile(best[1:], 0.95)), "simulations": draws}


def halves(data: pd.DataFrame, inputs: list[str], split: pd.Timestamp) -> list[dict]:
    """The effect of a typical move in each input before and after a date, on the same scale."""
    rows = data.dropna(subset=["spread", *inputs])
    z = (rows[inputs] - rows[inputs].mean()) / rows[inputs].std()
    fit = lambda mask: np.linalg.lstsq(np.column_stack([np.ones(int(mask.sum())), z[mask]]), rows["spread"][mask], rcond=None)[0][1:]
    before, after = fit(rows.index <= split), fit(rows.index > split)
    return [{"id": i, "label": V.INPUTS[i].label, "before": float(b), "after": float(a), "flipped": bool(np.sign(a) != np.sign(b))} for i, b, a in zip(inputs, before, after)]


def drift(data: pd.DataFrame, inputs: list[str], errors: pd.Series) -> dict:
    """Is the last year unlike the years the model learned from, and are the errors larger?"""
    last, before = data.iloc[-52:], data.iloc[:-52]
    moved = []
    for i in inputs:
        low, high = before[i].quantile([0.01, 0.99])
        moved.append({"id": i, "label": V.INPUTS[i].label, "shift": float((last[i].mean() - before[i].mean()) / before[i].std()),
                      "outside": float(100 * ((last[i] < low) | (last[i] > high)).mean())})
    known = errors.dropna()
    tuning, recent = known[known.index <= V.TUNING_END].abs().mean(), known.iloc[-52:].abs().mean()
    return {"inputs": moved, "tuning_mae": float(tuning), "recent_mae": float(recent), "ratio": float(recent / tuning), "recent_bias": float(-known.iloc[-52:].mean()),
            "recent_start": f"{known.index[-52]:%Y-%m-%d}"}


def leak_check(repo: Repo, data: pd.DataFrame, inputs: list[str], checks: int, seed: int = 5) -> dict:
    """Rebuild the inputs for random past reports from only the data published by that minute, and compare."""
    rng = np.random.default_rng(seed)
    rows = sorted(rng.choice(np.arange(52, len(data)), size=min(checks, len(data) - 52), replace=False))
    worst, same = 0.0, 0
    for r in rows:
        week = data.index[r]
        then, _ = V.dataset(repo.view(data["released_at"].iloc[r].to_pydatetime()))
        if then.index[-1] != week:
            raise AssertionError(f"The view for {week:%Y-%m-%d} ends at {then.index[-1]:%Y-%m-%d}.")
        a, b = (d.loc[week, [*inputs, "swing"]].to_numpy(dtype=float) for d in (then, data))
        if (np.isnan(a) != np.isnan(b)).any():
            raise AssertionError(f"An input for {week:%Y-%m-%d} was missing at the time but is present now, or the other way round.")
        gap = float(np.nanmax(np.abs(a - b) / np.maximum(np.abs(b), 1.0)))
        worst, same = max(worst, gap), same + (gap < 1e-9)
    return {"dates": len(rows), "identical": int(same), "largest_difference": worst}


# ---------------------------------------------------------------------------
# The whole run
# ---------------------------------------------------------------------------
def train(repo: Repo, checks: int = 24) -> tuple[dict, pd.DataFrame]:
    started = time.monotonic()
    frame, missing = V.dataset(repo)
    data, inputs = V.usable(frame, missing)
    log.info("%d reports from %s with %d inputs", len(data), f"{data.index[0]:%Y-%m-%d}", len(inputs))

    models = tune(data, inputs)
    chosen = min(models, key=lambda m: m["tuning_rmse"])["id"]
    log.info("tuned in %.0fs; showing %s", time.monotonic() - started, chosen)

    weeks = data[["released_at", "start", "end", "days", "last_day", "spread", *V.BASELINES, "swing", *inputs]].copy()
    recipes = {c.id: c for c in V.candidates(inputs)}
    for m in models:
        result = V.walk_forward(data, inputs, lambda: recipes[m["id"]].make(**m["settings"]))
        weeks[m["id"]] = result["estimate"]
        if m["id"] == chosen:
            weeks["base"] = result["base"]
            weeks[[f"part_{i}" for i in inputs]] = result[inputs].to_numpy()
    posted = [pd.Timestamp(V.release_for("D", (e if n else s).date()).at).tz_convert("UTC") for s, e, n in zip(weeks["start"], weeks["end"], weeks["days"])]
    weeks["outcome_known_at"] = pd.DatetimeIndex(posted)
    kind, ranges_tried = choose_range(weeks, chosen)
    weeks = weeks.join(V.ranges(weeks, chosen, kind, V.published_outcomes(weeks)))
    for ahead in V.AHEAD:
        for anchor in V.ANCHORS:
            weeks[f"pull{ahead}_{anchor}"] = V.pull(data, weeks[chosen if anchor == "fair" else anchor], ahead)
    weeks = weeks.loc[weeks[chosen].first_valid_index():]
    log.info("walked forward in %.0fs", time.monotonic() - started)

    summary, z, residual = regression(data, inputs)
    y = data.dropna(subset=["spread", *inputs])["spread"]
    breaks = break_test(z, y.to_numpy(), y.index)
    report = {
        "spread": V.SPREAD, "unit": V.UNIT, "dataset_version": repo.version, "trained_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "last_week": f"{data.index[-1]:%Y-%m-%d}", "data": V.fingerprint(data), **made_with("fairvalue", "numpy", "pandas", "scipy", "lightgbm", "statsmodels"), "inputs": inputs, "missing": missing, "model": chosen, "models": models,
        "design": {"first_train_weeks": V.MIN_TRAIN, "gap_weeks": V.GAP, "refit_weeks": V.REFIT, "tuning_end": f"{V.TUNING_END:%Y-%m-%d}",
                   "first_estimate": f"{weeks.index[0]:%Y-%m-%d}", "range": kind, "ranges_tried": ranges_tried},
        "regression": summary,
        "stationarity": {"spread": stationarity(data["spread"]), "residual": stationarity(residual), "inputs": {i: stationarity(data[i]) for i in inputs if i not in V.SEASON}},
        "autocorrelation": autocorrelation(residual), "collinearity": collinearity(data[inputs].dropna()),
        "breaks": {**breaks, "effects": halves(data, inputs, pd.Timestamp(breaks["date"]))},
        "drift": drift(data, inputs, weeks["spread"] - weeks[chosen]), "leak_check": leak_check(repo, data, inputs, checks),
    }
    report["seconds"] = round(time.monotonic() - started, 1)
    log.info("done in %.0fs", report["seconds"])
    return report, weeks


def store(report: dict, weeks: pd.DataFrame, models_dir: Path) -> None:
    import io

    where, table = V.paths(models_dir)
    buffer = io.BytesIO()
    weeks.to_parquet(buffer, compression="zstd")
    atomic_write_bytes(table, buffer.getvalue())
    atomic_write_json(where, report)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Fit and test the fair-value models.")
    p.add_argument("--checks", type=int, default=24, help="past dates to rebuild for the look-ahead check (default 24)")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)-7s %(message)s")
    report, weeks = train(get_repo(), args.checks)
    store(report, weeks, get_settings().models_dir)
    for row in V.scores(weeks, [*V.BASELINES, *(m["id"] for m in report["models"])]):
        print(f"{row['period']:7} {row['id']:10} weeks {row['weeks']:4}  average error {row['mae']:6.2f}  rmse {row['rmse']:6.2f}  bias {row['bias']:+6.2f}")
    words = V.verdict(weeks, report)
    print(words["headline"], *words["points"], sep="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
