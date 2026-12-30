"""Fit and test everything behind the signals that is too slow for a web request.

    python -m barrel.analytics.train_signals                         everything, about half an hour
    python -m barrel.analytics.train_signals --only combinations     one stage
    python -m barrel.analytics.train_signals --only regimes --product JET --region P5

Stages
    combinations   Isolation Forest for each region, refitted every year on earlier weeks only
    regimes        hidden Markov models, refitted every year, with stability tests
    analogs        walk-forward test: do the closest weeks tell more than all earlier weeks?
    tightness      does the tightness score say anything about later prices, and would the readings beside it add anything?

Results are plain JSON and NumPy arrays in ``data/models/signals/``. No pickles. Each result
records the last week it used. A partial run updates only its part. The new files go live
together at the end of the run. If it fails, the earlier ones stay in use.

Run it once a year, in January, so the yearly refits stay yearly. Between runs the
application applies the stored models to every new week.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import warnings
from datetime import datetime, timezone
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "2")                 # keep the laptop usable while this runs

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from ..core.taxonomy import CORE_PRODUCTS  # noqa: E402
from ..store.raw import all_or_nothing, atomic_write_json  # noqa: E402
from ..store.repo import Repo, get_repo  # noqa: E402
from . import analogs, anomalies, regimes, tightness, tightness_context  # noqa: E402
from . import signal_features as F  # noqa: E402

log = logging.getLogger("barrel.signals")
MIN_TRAINING_WEEKS = 260                # five years before the first model
TREES = 100
REFERENCE_WEEKS = 156                   # three years of fresh scores before the first percentile
STATE_COUNTS = (2, 3, 4)
MIN_STATE_SHARE = 0.05
STARTS = regimes.STARTS                 # random starts for each fit
VARIANCE_FLOOR = 0.1                    # least variance of a measure within a state. Over all weeks it is 1
STAY = 0.95                             # chance to stay in a state for another week, as a first guess


def _stamp(repo: Repo) -> dict:
    return {"created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "dataset": repo.version, "trained_to": f"{repo.latest_period('W'):%Y-%m-%d}"}


def year_ends(index: pd.DatetimeIndex, minimum: int = MIN_TRAINING_WEEKS) -> list[pd.Timestamp]:
    """The last week of each year that has enough weeks before it. These are the refit dates."""
    last = pd.Series(index, index=index).groupby(index.year).max()
    return [d for d in last if (index <= d).sum() >= minimum and d < index[-1]]


# ---------------------------------------------------------------------------
# Unusual combinations
# ---------------------------------------------------------------------------
def train_combinations(repo: Repo, folder: Path) -> dict:
    """Yearly Isolation Forests for each region.

    Keeps three things: past scores, the reasons for every week that can be part of an alert,
    and the newest forest. Scores and reasons come from the model in force that week.
    """
    from sklearn.ensemble import IsolationForest

    report, arrays = {**_stamp(repo), "regions": {}, "settings": {"trees": TREES, "sample": 256, "first_training_week": "2008-01-04", "reference_weeks": REFERENCE_WEEKS}}, {}
    for region in F.FULL_REGIONS:
        x = anomalies.mix_features(repo, region)
        data, cutoffs = x.to_numpy(), year_ends(x.index)
        fit = lambda rows, seed=0: anomalies.Forest.from_sklearn(
            IsolationForest(n_estimators=TREES, max_samples=min(256, len(rows)), random_state=seed, n_jobs=1).fit(rows.astype(np.float32)))
        fresh, agreement, previous, in_force = pd.Series(np.nan, index=x.index), [], None, {}
        for i, cutoff in enumerate(cutoffs):
            seen = np.asarray(x.index <= cutoff)
            following = np.asarray((x.index > cutoff) & (x.index <= (cutoffs[i + 1] if i + 1 < len(cutoffs) else x.index[-1])))
            model = fit(data[seen])
            scores = model.score(data)
            fresh[following] = scores[following]              # judged by a model that had never seen these weeks
            in_force.update(dict.fromkeys(x.index[following], model))
            if previous is not None:
                agreement.append(float(pd.Series(scores[seen]).corr(pd.Series(previous[seen]), method="spearman")))
            previous = scores
        newest = fit(data)
        seed_agreement = float(pd.Series(newest.score(data)).corr(pd.Series(fit(data, 1).score(data)), method="spearman"))
        # A score means little alone. Compare it with the scores earlier weeks got when they were new,
        # not with the model's own training weeks: those always look more ordinary than they were.
        fresh = fresh.dropna()
        scored = pd.Series([F.percentile_of(fresh.iloc[:i], v) if i >= REFERENCE_WEEKS else np.nan for i, v in enumerate(fresh)], index=fresh.index).dropna()
        near = scored.index[scored.rolling(anomalies.QUIET_WEEKS, min_periods=1).max() >= anomalies.MIX_EXIT]      # every week an alert can be on
        drivers = {f"{d:%Y-%m-%d}": [[r["product"], r["measure"], round(r["share"], 1)] for r in in_force[d].drivers(x.loc[d].to_numpy(), anomalies.mix_columns(region))] for d in near}
        newest.a["reference"] = np.sort(fresh.to_numpy())
        report["regions"][region] = {
            "dates": [f"{d:%Y-%m-%d}" for d in scored.index], "percentile": [round(float(v), 2) for v in scored], "drivers": drivers, "features": len(x.columns), "refits": len(cutoffs),
            "refit_agreement": float(np.mean(agreement)) if agreement else None, "seed_agreement": seed_agreement,
            "share_above_entry": 100 * float((scored >= anomalies.MIX_ENTER).mean())}
        arrays.update({f"{region}/{k}": v for k, v in newest.a.items()})
        log.info("combinations %-3s refits %d, agreement %.2f, weeks above entry %.1f%%", region, len(cutoffs), np.mean(agreement), report["regions"][region]["share_above_entry"])
    np.savez_compressed(folder / "combinations.npz", **arrays)
    atomic_write_json(folder / "combinations.json", report)
    return report


# ---------------------------------------------------------------------------
# Regimes
# ---------------------------------------------------------------------------
def _blank(count: int):
    """An untrained Gaussian hidden Markov model whose variances keep a floor in every step.

    Without the floor, a state can shrink onto a few weeks that share almost one value.
    """
    from hmmlearn.hmm import GaussianHMM

    class Floored(GaussianHMM):
        def _do_mstep(self, stats: dict) -> None:
            super()._do_mstep(stats)
            self._covars_ = np.maximum(self._covars_, VARIANCE_FLOOR)

    return Floored(count, covariance_type="diag", n_iter=200, tol=1e-2, implementation="scaling", init_params="")


def fit_states(z: np.ndarray, count: int, warm: dict | None = None, starts: int = STARTS) -> tuple[dict, float, float, float | None]:
    """Best model of many starts: (parameters, log likelihood, share of random starts that agree, log likelihood of the best start that does not).

    Each start takes a few random weeks as its first guess of the states. Averages of similar
    weeks (k-means) look like a better guess, but they lead nearly every start to the same
    place, and often not to the best one. Such starts agree without proving anything.
    Two starts agree when their adjusted Rand index is at least 0.8.
    """
    from sklearn.metrics import adjusted_rand_score

    tried = []
    for seed in range(starts):
        m, weeks = _blank(count), np.random.default_rng(seed).choice(len(z), count, replace=False)
        m.startprob_, m.means_, m.covars_ = np.full(count, 1 / count), z[weeks], np.ones((count, z.shape[1]))
        m.transmat_ = np.where(np.eye(count, dtype=bool), STAY, (1 - STAY) / (count - 1))
        _try_fit(m, z, tried)
    drawn = len(tried)
    if warm is not None:                                      # last year's states, which can be the best without any luck
        m = _blank(count)
        m.startprob_, m.transmat_, m.means_, m.covars_ = (np.array(warm[k]) for k in ("start", "transitions", "means", "variances"))
        _try_fit(m, z, tried)
    if not tried:
        raise RuntimeError(f"No hidden Markov model with {count} states could be fitted.")
    value, m = max(tried, key=lambda t: t[0])
    labels = m.predict(z)
    same = [other is m or adjusted_rand_score(labels, other.predict(z)) >= 0.8 for _, other in tried]
    model = {"means": m.means_.tolist(), "variances": np.array([np.diag(c) for c in m.covars_]).tolist(), "transitions": m.transmat_.tolist(), "start": m.startprob_.tolist()}
    return model, value, sum(same[:drawn]) / starts, max((v for (v, _), agrees in zip(tried, same) if not agrees), default=None)


def _try_fit(m, z: np.ndarray, tried: list) -> None:
    try:
        m.fit(z)
        value = float(m.score(z))
    except (ValueError, FloatingPointError, np.linalg.LinAlgError) as e:  # a start can collapse onto a few weeks; the others carry on
        log.debug("a start failed: %s", e)
        return
    if np.isfinite(value) and np.allclose(m.transmat_.sum(axis=1), 1):
        tried.append((value, m))


def parameters(count: int, features: int) -> int:
    return count * (count - 1) + (count - 1) + 2 * count * features


def carry_over(z: np.ndarray, model: dict) -> float:
    """How many weeks carry one week's worth of new information, from what each state leaves unexplained."""
    p = regimes.filtered({**model, "center": np.zeros(z.shape[1]), "scale": np.ones(z.shape[1])}, z)
    rest = z - p @ np.array(model["means"])
    rho = float(np.clip(np.mean([np.corrcoef(rest[1:, j], rest[:-1, j])[0, 1] for j in range(z.shape[1])]), 0.0, 0.95))
    return (1 + rho) / (1 - rho)


def choose_states(z: np.ndarray, warm: dict[int, dict] | None = None, last: int | None = None) -> tuple[int, dict[int, dict], list[dict]]:
    """Fit every state count and pick one: (count, model of each count, table of the trials). ``warm`` and ``last`` are the models and the count of the year before.

    Weekly readings overlap and carry over, so a thousand weeks hold far fewer independent
    facts. Plain BIC then keeps adding states. The corrected version divides the log
    likelihood and the sample size by the carry-over left by the largest model (the
    quasi-likelihood correction of Burnham and Anderson, 2002). Both are reported.
    """
    n, d = z.shape
    fits = {k: fit_states(z, k, (warm or {}).get(k)) for k in STATE_COUNTS}
    c = carry_over(z, fits[max(STATE_COUNTS)][0])
    table = []
    for k, (model, value, agree, rival) in fits.items():
        p = regimes.filtered({**model, "center": np.zeros(d), "scale": np.ones(d)}, z)
        smallest, gap = float(p.mean(axis=0).min()), None if rival is None else 2 * (value - rival) / c
        table.append({"states": k, "bic": -2 * value + parameters(k, d) * np.log(n), "corrected_bic": -2 * value / c + parameters(k, d) * np.log(n / c), "smallest_state": 100 * smallest,
                      "starts_that_agree": 100 * agree, "gap": gap, "allowed": smallest >= MIN_STATE_SHARE and regimes.settled(gap, 100 * agree), "carry_over_weeks": c})
    best = pick_count(table, last)
    for t in table:
        t["chosen"] = t["states"] == best
    return best, {k: fit[0] for k, fit in fits.items()}, table


def pick_count(table: list[dict], last: int | None = None) -> int:
    """The allowed count with the lowest corrected BIC. Where nothing is allowed, two states claim the least.

    The count of the year before stays while no other set of its states fits as well and no
    other count is clearly better. Otherwise regimes would come and go every January.
    """
    best = min([t for t in table if t["allowed"]] or table[:1], key=lambda t: t["corrected_bic"])
    for t in table:
        if (t["states"] == last and t["smallest_state"] >= 100 * MIN_STATE_SHARE and (t["gap"] is None or t["gap"] >= regimes.SLIGHT)
                and best["corrected_bic"] > t["corrected_bic"] - regimes.CLEAR):
            return last
    return best["states"]


def match_states(old: np.ndarray, new: np.ndarray, old_ids: list[int], count: int, next_id: int) -> tuple[list[int], int]:
    """Give each new state the id of the old state it shares most weeks with. A state with no partner gets a new id."""
    from scipy.optimize import linear_sum_assignment

    shared = np.array([[np.sum((old == i) & (new == j)) for j in range(count)] for i in range(len(old_ids))])
    ids: list[int | None] = [None] * count
    for i, j in zip(*linear_sum_assignment(-shared)):
        if shared[i, j] > 0:
            ids[j] = old_ids[i]
    for j in range(count):
        if ids[j] is None:
            ids[j], next_id = next_id, next_id + 1
    return ids, next_id


def train_regime(repo: Repo, product: str, region: str) -> dict:
    """Yearly refits for one market, with ids that carry across refits, and a stability report."""
    from sklearn.metrics import adjusted_rand_score

    x = regimes.inputs(repo, product, region)[list(regimes.FEATURES)].dropna()
    refits, warm, count, labels, next_id, selection = [], None, None, None, 0, []
    agree, rand = [], []
    for cutoff in year_ends(x.index):
        train = x.loc[:cutoff]
        center, scale = train.mean().to_numpy(), train.std().to_numpy()
        z = (train.to_numpy() - center) / scale
        count, warm, selection = choose_states(z, warm, count)
        full, trial = {**warm[count], "center": center.tolist(), "scale": scale.tolist()}, next(t for t in selection if t["chosen"])
        now = regimes.filtered(full, train.to_numpy()).argmax(axis=1)
        if labels is None:
            order = np.argsort([m[0] for m in full["means"]])   # ids run from low stocks to high stocks in the first model
            ids = [int(np.flatnonzero(order == j)[0]) for j in range(count)]
            next_id = count
        else:
            before = labels
            ids, next_id = match_states(before, now[: len(before)], refits[-1]["ids"], count, next_id)
            same = np.array(refits[-1]["ids"])[before] == np.array(ids)[now[: len(before)]]
            agree.append(float(same.mean()))
            rand.append(float(adjusted_rand_score(before, now[: len(before)])))
        refits.append({"cutoff": f"{cutoff:%Y-%m-%d}", "ids": ids, "weeks": len(train), "search": {"starts": STARTS, "starts_that_agree": trial["starts_that_agree"], "gap": trial["gap"]}, **full})
        labels = now
    if not refits:
        raise LookupError("Too little history for a regime model.")
    counts = [len(r["ids"]) for r in refits]
    typical, worst = (100 * float(np.median(agree)), 100 * min(agree)) if agree else (None, None)
    stability = {
        "verdict": regimes.rating(typical, worst, trial["gap"], trial["starts_that_agree"]), "same_state_median": typical, "same_state_worst": worst,
        "rand_index_median": float(np.median(rand)) if rand else None, "states_by_refit": counts, "refit_dates": [r["cutoff"] for r in refits],
        "same_state_by_refit": [round(100 * a, 1) for a in agree]}
    return {"refits": refits, "stability": stability, "selection": selection}


def train_regimes(repo: Repo, products: list[str], regions: list[str], folder: Path) -> None:
    for p in products:
        name = f"regimes_{p.lower()}.json"
        models = _in_use(name).get("models", {})
        for r in regions:
            try:
                models[r] = {**_stamp(repo), **train_regime(repo, p, r)}
            except LookupError as e:
                log.warning("regimes %s %s: %s", p, r, e)
                continue
            s = models[r]["stability"]
            log.info("regimes %-10s %-3s states %s, same state %.0f%% (worst %.0f%%), %s", p, r, s["states_by_refit"], s["same_state_median"] or 0, s["same_state_worst"] or 0, s["verdict"])
        atomic_write_json(folder / name, {"models": models})


def _in_use(name: str) -> dict:
    """The results that are live now. A partial run adds to them."""
    path = F.model_dir() / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


# ---------------------------------------------------------------------------
# Do analogs help?
# ---------------------------------------------------------------------------
def fair_crps(sample: np.ndarray, actual: float) -> float:
    """Distance between a set of outcomes and what happened, in the outcome's own units. Lower is better.

    This is the continuous ranked probability score with the correction for small samples,
    so ten analogs and hundreds of ordinary weeks are judged on equal terms.
    """
    m = len(sample)
    s = np.sort(sample)
    spread = 2.0 * np.sum((2 * np.arange(1, m + 1) - m - 1) * s) / (m * (m - 1))      # mean gap between pairs
    return float(np.mean(np.abs(s - actual)) - 0.5 * spread)


def compare(a: np.ndarray, b: np.ndarray, lags: int) -> tuple[float, float]:
    """(skill of a over b in percent, two-sided p-value). Diebold-Mariano with Newey-West errors, judged against Student's t."""
    from scipy.stats import t as student

    d = a - b
    n, centred = len(d), d - d.mean()
    variance = np.mean(centred**2) + 2 * sum((1 - k / (lags + 1)) * np.mean(centred[k:] * centred[:-k]) for k in range(1, lags + 1))
    skill = 100 * (1 - a.mean() / b.mean())
    if variance <= 0:
        return skill, 1.0
    return skill, float(2 * student.sf(abs(d.mean() / np.sqrt(variance / n)), n - 1))


def test_analogs(repo: Repo, product: str, region: str, count: int = 10, metric: str = "mahalanobis", step: int = 2) -> list[dict]:
    """Replay the method every second week, using at each date only outcomes already known by then."""
    z, _ = analogs.features(repo, product, region)
    after, values = analogs.outcomes(repo, product, region), z.to_numpy(dtype=float)
    gap = regimes.inputs(repo, product, region)["stocks_pct"].reindex(z.index).to_numpy()
    losses: dict[tuple[str, int], list[tuple[float, float, float, float]]] = {}
    for q in range(analogs.EMBARGO_WEEKS + analogs.MIN_CANDIDATES + 104, len(z), step):
        if np.isnan(values[q]).mean() > 0.15:
            continue
        try:
            rows, distance, _space = analogs.matches(values, q, count, metric)
        except LookupError:
            continue
        pool = np.flatnonzero(np.isfinite(distance))
        if len(rows) < count or len(pool) < analogs.MIN_CANDIDATES:
            continue
        for name, table in after.items():
            for h in analogs.HORIZONS:
                y = table[h].to_numpy()
                actual, everything = y[q], y[pool]
                everything, chosen = everything[~np.isnan(everything)], y[rows]
                chosen = chosen[~np.isnan(chosen)]
                if np.isnan(actual) or len(chosen) < 0.8 * count:
                    continue
                if name == "stocks":                          # simple rule: the gap to normal closes at its past average speed
                    ok = ~np.isnan(y[pool]) & ~np.isnan(gap[pool])
                    slope, base = np.polyfit(gap[pool][ok], y[pool][ok], 1)
                    rule = base + slope * gap[q]
                else:                                         # simple rule: no change
                    rule = 0.0
                losses.setdefault((name, h), []).append((fair_crps(chosen, actual), fair_crps(everything, actual), abs(np.median(chosen) - actual), abs(rule - actual)))
    out = []
    for (name, h), rows in losses.items():
        a = np.array(rows)
        lags = max(int(np.ceil(h / step)), int(np.floor(4 * (len(a) / 100) ** (2 / 9))))
        skill, p = compare(a[:, 0], a[:, 1], lags)
        rule_skill, rule_p = compare(a[:, 2], a[:, 3], lags)
        out.append({"product": product, "region": region, "measure": name, "weeks": h, "tests": len(a), "analog_error": float(a[:, 0].mean()), "all_weeks_error": float(a[:, 1].mean()),
                    "skill": skill, "p": p, "rule_skill": rule_skill, "rule_p": rule_p})
    return out


def benjamini_hochberg(p: np.ndarray) -> np.ndarray:
    """P-values adjusted for the number of tests, so a long table does not produce false discoveries."""
    order = np.argsort(p)
    ranked = p[order] * len(p) / np.arange(1, len(p) + 1)
    out = np.empty_like(ranked)
    out[order] = np.minimum(np.minimum.accumulate(ranked[::-1])[::-1], 1.0)
    return out


def train_analogs(repo: Repo, products: list[str], regions: list[str], folder: Path) -> dict:
    """Walk-forward test for the chosen markets. Adjusted p-values cover every market tested so far."""
    markets = _in_use("analogs_test.json").get("markets", {})
    for p in products:
        for r in regions:
            markets[f"{p}.{r}"] = [{**t, "tested_to": f"{repo.latest_period('W'):%Y-%m-%d}"} for t in test_analogs(repo, p, r)]
            shown = ", ".join(f"{t['measure']} {t['weeks']}w {t['skill']:+.1f}%" for t in markets[f"{p}.{r}"])
            log.info("analogs %-10s %-3s against all weeks: %s", p, r, shown)
    rows = [t for market in markets.values() for t in market]
    for key, target in (("p", "result"), ("rule_p", "rule_result")):
        for t, q in zip(rows, benjamini_hochberg(np.array([t[key] for t in rows]))):
            t[f"{key}_adjusted"] = float(q)
            skill = t["skill" if key == "p" else "rule_skill"]
            t[target] = "no clear difference" if q >= 0.05 else "better" if skill > 0 else "worse"
    report = {**_stamp(repo), "settings": {"analogs": 10, "metric": "mahalanobis", "step_weeks": 2}, "markets": markets, "summary": _analog_summary(rows)}
    atomic_write_json(folder / "analogs_test.json", report)
    return report


def _analog_summary(rows: list[dict]) -> list[dict]:
    out = []
    for name in ("stocks", "price", "spread"):
        for h in analogs.HORIZONS:
            part = [t for t in rows if t["measure"] == name and t["weeks"] == h]
            if part:
                out.append({"measure": name, "weeks": h, "markets": len(part), "median_skill": float(np.median([t["skill"] for t in part])), "better": sum(t["result"] == "better" for t in part),
                            "worse": sum(t["result"] == "worse" for t in part), "median_rule_skill": float(np.median([t["rule_skill"] for t in part])),
                            "rule_better": sum(t["rule_result"] == "better" for t in part), "rule_worse": sum(t["rule_result"] == "worse" for t in part)})
    return out


# ---------------------------------------------------------------------------
# Does tightness predict prices?
# ---------------------------------------------------------------------------
def rank_link(x: np.ndarray, y: np.ndarray, block: int, draws: int = 1000, seed: int = 11) -> dict:
    """Rank correlation with a 95% range from a moving-block bootstrap, which respects overlap between weeks."""
    ok = ~np.isnan(x) & ~np.isnan(y)
    x, y = x[ok], y[ok]
    n = len(x)
    if n < 150:
        return {"weeks": n, "correlation": None, "low": None, "high": None}
    a, b = (pd.Series(v).rank().to_numpy() for v in (x, y))
    rng, blocks = np.random.default_rng(seed), int(np.ceil(n / block))
    starts = rng.integers(0, n - block + 1, size=(draws, blocks))
    rows = (starts[:, :, None] + np.arange(block)).reshape(draws, -1)[:, :n]
    p, q = a[rows], b[rows]
    p, q = p - p.mean(axis=1, keepdims=True), q - q.mean(axis=1, keepdims=True)
    drawn = np.sum(p * q, axis=1) / np.sqrt(np.sum(p**2, axis=1) * np.sum(q**2, axis=1))
    return {"weeks": n, "correlation": float(np.corrcoef(a, b)[0, 1]), "low": float(np.percentile(drawn, 2.5)), "high": float(np.percentile(drawn, 97.5))}


def test_tightness(repo: Repo, folder: Path) -> dict:
    """Compare each score with the spot price over the next four weeks, and with the spread at the time. Then try the readings that the score leaves out."""
    scores, _ = tightness.panel(repo)
    markets, tried = {}, {}
    for p in CORE_PRODUCTS:
        for r in F.FULL_REGIONS:
            s = scores[p, r]
            after = analogs.outcomes(repo, p, r)
            _, raw = analogs.features(repo, p, r)
            spread = raw["spread"].rename("spread").to_frame()
            level = F.SeasonalPanel(spread).percentile()["spread"]          # needs three years, all of them earlier
            price = analogs.price_of(p, r)
            link = lambda other: rank_link(s.to_numpy(), other.reindex(s.index).to_numpy(), block=26)
            markets[f"{p}.{r}"] = {"price": price.label, "spread": price.spread, "next_price": link(after["price"][4]), "next_spread": link(after["spread"][4]), "spread_now": link(level)}
            for name, found in tightness_context.trial(repo, p, r, after["price"][4], level).items():
                tried.setdefault(name, {})[f"{p}.{r}"] = found
            log.info("tightness %-10s %-3s next price %s, spread now %s", p, r, _short(markets[f"{p}.{r}"]["next_price"]), _short(markets[f"{p}.{r}"]["spread_now"]))
    clear = lambda name, sign: sum(m[name]["low"] is not None and (m[name]["low"] > 0 if sign > 0 else m[name]["high"] < 0) for m in markets.values())
    report = {**_stamp(repo), "horizon_weeks": 4, "markets": markets,
              "summary": {name: {"markets": sum(m[name]["low"] is not None for m in markets.values()), "clearly_positive": clear(name, 1), "clearly_negative": clear(name, -1),
                                 "median": float(np.median([m[name]["correlation"] for m in markets.values() if m[name]["correlation"] is not None]))} for name in ("next_price", "next_spread", "spread_now")},
              "inputs": {name: {"weight": 100 * tightness_context.WEIGHT, **_tried(found), "markets": found} for name, found in tried.items()}}
    atomic_write_json(folder / "tightness_test.json", report)
    return report


def _tried(markets: dict[str, dict]) -> dict:
    """One reading across every market: how far a tenth of the weight moves the score, and how often a link with prices clearly changes."""
    def links(name: str) -> dict | None:
        found = [m[name] for m in markets.values() if m[name] and m[name]["change"] is not None]
        return {"tests": len(found), "firmer": sum(tightness._clear(x) > 0 for x in found), "weaker": sum(tightness._clear(x) < 0 for x in found), "median_change": float(np.median([x["change"] for x in found]))} if found else None

    return {"move": float(np.median([m["move"] for m in markets.values()])), "other_band": float(np.median([m["other_band"] for m in markets.values()])), "next_price": links("next_price"), "spread_now": links("spread_now")}


def _short(link: dict) -> str:
    return "n/a" if link["correlation"] is None else f"{link['correlation']:+.2f} ({link['low']:+.2f} to {link['high']:+.2f})"


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------
STAGES = ("combinations", "regimes", "analogs", "tightness")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Fit and test the models behind the market signals.")
    p.add_argument("--only", nargs="+", choices=STAGES, default=list(STAGES), help="stages to run (default: all)")
    p.add_argument("--product", nargs="+", choices=CORE_PRODUCTS, default=list(CORE_PRODUCTS), help="limit regimes and analogs to these products")
    p.add_argument("--region", nargs="+", choices=F.FULL_REGIONS, default=list(F.FULL_REGIONS), help="limit regimes and analogs to these regions")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("hmmlearn").setLevel(logging.CRITICAL)
    warnings.filterwarnings("ignore", category=RuntimeWarning)
    repo = get_repo()
    with all_or_nothing(F.model_dir()) as folder:
        if "combinations" in args.only:
            train_combinations(repo, folder)
        if "regimes" in args.only:
            train_regimes(repo, args.product, args.region, folder)
        if "analogs" in args.only:
            train_analogs(repo, args.product, args.region, folder)
        if "tightness" in args.only:
            test_tightness(repo, folder)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
