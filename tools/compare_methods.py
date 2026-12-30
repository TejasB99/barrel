"""The evidence for leaving out methods and a source that the project brief names. It changes nothing: it only prints.

    ./.venv/Scripts/python.exe -X utf8 tools/compare_methods.py                  all of them, some minutes
    ./.venv/Scripts/python.exe -X utf8 tools/compare_methods.py shifts states    one or more of them

    shifts    the change-point test against a Bayesian change-point method (Adams and MacKay, 2007)
    states    the hidden Markov model against clustering, in the form of a Gaussian mixture
    similar   the Mahalanobis distance against dimension reduction, and against a match of 13-week paths with and without time warping
    annual    the monthly figures that BARREL loads against the annual ones of EIA's Petroleum Supply Annual
    weather   how many months of the official climate record should set the level of the weather normal that the models use

The first three judge weeks that a method had not seen. METHODOLOGY.md, sections 10 to 12 and 21, gives the results, and DATA_SOURCES.md that of ``annual``.
"""

from __future__ import annotations

import dataclasses
import json
import sys
import warnings
import zipfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import barrel  # noqa: E402, F401  First: it limits the memory that numpy and pandas reserve
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy.special import gammaln, logsumexp  # noqa: E402

from barrel.analytics import analogs as N  # noqa: E402
from barrel.analytics import anomalies as A  # noqa: E402
from barrel.analytics import regimes as G  # noqa: E402
from barrel.analytics import signal_features as F  # noqa: E402
from barrel.analytics import train_signals as T  # noqa: E402
from barrel.analytics.seasonality import _positions  # noqa: E402
from barrel.config import get_settings  # noqa: E402
from barrel.core.taxonomy import CORE_PRODUCTS  # noqa: E402
from barrel.store.repo import Repo, get_repo  # noqa: E402

MARKETS = [(p, r) for p in CORE_PRODUCTS for r in F.FULL_REGIONS]


# ---------------------------------------------------------------------------
# Lasting steps
# ---------------------------------------------------------------------------
LATER = 13          # weeks after an alert that decide whether the new level held
HAZARD = 1 / 104    # the Bayesian method expects a step every two years


def recent_change(y: np.ndarray, first: int, whiten: bool, most: int = 300) -> tuple[np.ndarray, np.ndarray]:
    """(probability that the level changed 6 to 26 weeks ago, the likeliest number of weeks since then) for every week.

    Bayesian online change-point detection with a Student predictive density. The weeks before
    ``first`` set the scale and, with ``whiten``, how much one week carries over to the next.
    """
    before = y[:first]
    carry = pd.Series(before).autocorr() if whiten else 0.0
    e = y - carry * np.r_[np.nan, y[:-1]] if whiten else y.copy()
    e = (e - np.nanmean(e[:first])) / np.nanstd(e[:first])
    run, kappa, mean, alpha, beta = np.zeros(1), np.array([0.1]), np.zeros(1), np.array([2.0]), np.array([1.0])
    chance, length = np.zeros(len(y)), np.zeros(len(y), dtype=int)
    for t, x in enumerate(e):
        if np.isnan(x):
            continue
        scale = beta * (kappa + 1) / (alpha * kappa)
        like = gammaln(alpha + 0.5) - gammaln(alpha) - 0.5 * np.log(2 * np.pi * alpha * scale) - (alpha + 0.5) * np.log1p((x - mean) ** 2 / (2 * alpha * scale))
        run = np.r_[logsumexp(run + like + np.log(HAZARD)), run + like + np.log(1 - HAZARD)]
        run -= logsumexp(run)
        beta = np.r_[1.0, beta + kappa * (x - mean) ** 2 / (2 * (kappa + 1))]
        mean, kappa, alpha = np.r_[0.0, (kappa * mean + x) / (kappa + 1)], np.r_[0.1, kappa + 1], np.r_[2.0, alpha + 0.5]
        run, kappa, mean, alpha, beta = (a[:most] for a in (run, kappa, mean, alpha, beta))
        near = run[A.SHIFT_MIN:A.SHIFT_MAX + 1]
        if len(near):
            chance[t], length[t] = float(np.exp(logsumexp(near))), A.SHIFT_MIN + int(np.argmax(near))
    return chance, length


def judge(signal: np.ndarray, length: np.ndarray, enter: float, y: np.ndarray, floor: np.ndarray, first: int) -> list[tuple[bool, int]]:
    """(did the new level hold for the next quarter, weeks until the alert) for each alert. One alert closes a series for 26 weeks."""
    out, free = [], -1
    for t in np.flatnonzero(signal >= enter):
        begin = t - length[t] + 1
        if t < first or t <= free or t + LATER >= len(y) or begin < 52:
            continue
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)       # an empty stretch has no average
            old, new, then = np.nanmean(y[begin - 52:begin]), np.nanmean(y[begin:t + 1]), np.nanmean(y[t + 1:t + 1 + LATER])
        if not abs(new - old) >= floor[t] or np.isnan(then):
            continue
        out.append((abs(then - new) < abs(then - old), int(length[t])))
        free = t + A.SHIFT_KEEP
    return out


def shifts(repo: Repo) -> None:
    """Each method raises about the same number of alerts on the same series. The better one finds steps that last."""
    frame = pd.DataFrame({(p, r, m): F.lines(repo, p, r)[m] for p, r in MARKETS for m in A._flows(p, r)})
    level = A.remove_season(frame.to_numpy(dtype=float), _positions(frame.index, "W"))
    start = int(frame.index.searchsorted(A.HISTORY_START)) - 156       # three years to set the scale
    level, index, first = level[start:], frame.index[start:], 156
    base = A.offtake(repo).reindex(index)
    floors = [np.full(len(index), A.MATERIAL["utilization"]) if m == "utilization" else A.MATERIAL["flow"] / 100 * base[p, r].to_numpy() for p, r, m in frame.columns]
    usable = [i for i in range(level.shape[1]) if np.isfinite(level[:first, i]).sum() >= 100]
    found = A.scan_shifts(level)
    ways = {"in use": ([found["size"][:, i] for i in usable], [found["length"][:, i] for i in usable])}
    for name, whiten in (("Bayesian, weeks independent", False), ("Bayesian, carry-over removed", True)):
        ways[name] = tuple(zip(*(recent_change(level[:, i], first, whiten) for i in usable)))
    alerts = lambda way, enter: [x for s, n, i in zip(*ways[way], usable) for x in judge(s, n, enter, level[:, i], floors[i], first)]
    target, years = len(alerts("in use", A.SHIFT_ENTER)), (index[-1] - index[first]).days / 365.25
    print(f"\nLASTING STEPS in {len(usable)} weekly flows, {years:.0f} years")
    for way in ways:
        enter = A.SHIFT_ENTER if way == "in use" else min(np.linspace(0.02, 0.999, 60), key=lambda e: abs(len(alerts(way, e)) - target))      # the level that gives the same number of alerts
        rows = alerts(way, enter)
        print(f"  {way:30s} enters at {enter:5.2f}: {len(rows)} alerts, {len(rows) / years:.1f} a year. The new level held for the next quarter in {100 * np.mean([h for h, _ in rows]):.0f}%. Typical delay {np.median([n for _, n in rows]):.0f} weeks")


# ---------------------------------------------------------------------------
# Regimes
# ---------------------------------------------------------------------------
def states(repo: Repo) -> None:
    """Both models learn from the same weeks and have the same number of states. The better one gives the weeks of the next year a higher density before it sees them."""
    from sklearn.mixture import GaussianMixture

    print("\nREGIMES: average log density of each week of the following year, before it is seen, and changes of state in a year")
    wins, gaps, moves = 0, [], {"model": [], "mixture": []}
    for p, r in MARKETS:
        x, refits = G.inputs(repo, p, r)[list(G.FEATURES)].dropna(), G._entry(p, r)["refits"]
        density, change = {"model": [], "mixture": []}, {"model": 0, "mixture": 0}
        for refit, following in zip(refits, [*refits[1:], None]):
            z = (x.to_numpy() - np.array(refit["center"])) / np.array(refit["scale"])
            seen = np.asarray(x.index <= refit["cutoff"])
            new = np.flatnonzero(~seen & (np.asarray(x.index <= following["cutoff"]) if following else True))
            part = {**refit, "center": np.zeros(3), "scale": np.ones(3)}
            p_now, like = G.filtered(part, z), G.log_density(part, z)
            ahead = p_now[new - 1] @ np.array(refit["transitions"])
            density["model"].extend(logsumexp(np.log(np.maximum(ahead, 1e-300)) + like[new], axis=1))
            mixture = GaussianMixture(len(refit["ids"]), covariance_type="diag", n_init=T.STARTS, init_params="random_from_data", reg_covar=1e-3, random_state=0).fit(z[seen])
            density["mixture"].extend(mixture.score_samples(z[new]))
            for name, label in (("model", p_now.argmax(axis=1)), ("mixture", mixture.predict(z))):
                change[name] += int(np.sum(np.diff(label[new[0] - 1:new[-1] + 1]) != 0))
        gap, years = np.mean(density["model"]) - np.mean(density["mixture"]), len(density["model"]) / 52
        wins += gap > 0
        gaps.append(gap)
        for name in moves:
            moves[name].append(change[name] / years)
    print(f"  The hidden Markov model did better than the mixture in {wins} of {len(MARKETS)} markets, by {np.median(gaps):.2f} a week in the typical one. "
          f"Changes a year: {np.median(moves['model']):.1f} with the model and {np.median(moves['mixture']):.1f} with the mixture")


# ---------------------------------------------------------------------------
# Similar weeks
# ---------------------------------------------------------------------------
PATH, BAND = 13, 3          # weeks that a path covers, and how far the warping may bend it


def distances(z: np.ndarray, q: int) -> dict[str, np.ndarray]:
    """Distance from week ``q`` to every candidate, by each way of measuring it."""
    history = z[:q - N.EMBARGO_WEEKS]
    space, plain = N.Space.fit(history, "mahalanobis"), N.Space.fit(history, "euclidean")
    away = lambda s: np.sqrt(np.sum((s.place(history) - s.place(z[q][None, :])) ** 2, axis=1))
    out = {"in use": away(space), "plain distance": away(plain)}
    thin = plain.place(history)[::4]
    _, size, axes = np.linalg.svd(thin - thin.mean(axis=0), full_matrices=False)
    keep = int(np.searchsorted(np.cumsum(size**2) / np.sum(size**2), 0.8)) + 1
    out["principal components"] = np.sqrt(np.sum(((plain.place(history) - plain.place(z[q][None, :])) @ axes[:keep].T) ** 2, axis=1))
    points, query = space.place(history), space.place(z[q - PATH + 1:q + 1])
    cost = np.sum((query[:, None, :] - points[None, :, :]) ** 2, axis=2)                    # week of the path by candidate week
    n = len(points) - PATH + 1
    cell = lambda a, b: cost[a, b:b + n]                                                    # week b of the paths that begin at each candidate
    out["13-week path"] = np.r_[np.full(PATH - 1, np.nan), np.sqrt(sum(cell(a, a) for a in range(PATH)))]
    total: dict[tuple[int, int], np.ndarray] = {}
    for a in range(PATH):
        for b in range(max(0, a - BAND), min(PATH, a + BAND + 1)):
            before = [total[k] for k in ((a - 1, b), (a, b - 1), (a - 1, b - 1)) if k in total]
            total[a, b] = cell(a, b) + (np.minimum.reduce(before) if before else 0.0)
    out["13-week path, time warping"] = np.r_[np.full(PATH - 1, np.nan), np.sqrt(total[PATH - 1, PATH - 1])]
    gone = np.isnan(history).mean(axis=1) > 0.15
    return {k: np.where(gone, np.nan, d) for k, d in out.items()}


def similar(repo: Repo, count: int = 10, step: int = 2) -> None:
    """The walk-forward test of ``train_signals.test_analogs``, with every way of measuring judged on the same weeks."""
    rows: dict[str, list[tuple[float, float]]] = {}
    for p, r in MARKETS:
        z, after = N.features(repo, p, r)[0].to_numpy(dtype=float), N.outcomes(repo, p, r)
        losses: dict[tuple[str, int], list[list[float]]] = {}
        for q in range(N.EMBARGO_WEEKS + N.MIN_CANDIDATES + 104, len(z), step):
            if np.isnan(z[q]).mean() > 0.15:
                continue
            chosen = {k: N.choose(d, count) for k, d in distances(z, q).items()}
            for name, table in after.items():
                for h in N.HORIZONS:
                    y = table[h].to_numpy()
                    sets = [y[c][~np.isnan(y[c])] for c in chosen.values()]
                    if not np.isnan(y[q]) and all(len(s) >= 0.8 * count for s in sets):
                        losses.setdefault((name, h), []).append([T.fair_crps(s, y[q]) for s in sets])
        for (_, h), found in losses.items():
            a = np.array(found)
            lags = max(int(np.ceil(h / step)), int(np.floor(4 * (len(a) / 100) ** (2 / 9))))
            for k, way in enumerate(chosen):
                if k:
                    rows.setdefault(way, []).append(T.compare(a[:, k], a[:, 0], lags))
    print("\nSIMILAR WEEKS: error of what followed, against the distance in use")
    for way, found in rows.items():
        skill, p = np.array(found).T
        sure = T.benjamini_hochberg(p) < 0.05
        print(f"  {way:28s} {len(found)} tests: clearly better in {int(np.sum(sure & (skill > 0)))}, clearly worse in {int(np.sum(sure & (skill < 0)))}. In the typical one the error was {-np.median(skill):+.1f}%")


# ---------------------------------------------------------------------------
# The annual publication
# ---------------------------------------------------------------------------
def annual(repo: Repo, first: int = 2010) -> None:
    """Do the 12 months add up to EIA's figure for the year? Reads the petroleum file as it was downloaded, where a series that ends in .A holds the years."""
    table = repo.table("series")
    kept = table[(table["freq"] == "M") & table["source_series_id"].astype(str).str.match(r"^PET\..*\.M$") & (table["unit_native"] == "kb")]
    names = dict(zip(kept["source_series_id"].str[:-1], kept["component"]))
    found: dict[str, dict[str, float]] = {}
    with zipfile.ZipFile(ROOT / "data" / "raw" / "eia_bulk" / "PET.zip") as z, z.open(z.namelist()[0]) as lines:
        for line in lines:
            id = line[14:line.find(b'"', 14)].decode() if line.startswith(b'{"series_id":"') else ""
            if id[-2:] in {".M", ".A"} and id[:-1] in names:
                found[id] = {k: float(v) for k, v in json.loads(line)["data"] if isinstance(v, (int, float))}
    same, cases = {"flows": 0, "stocks": 0}, {"flows": 0, "stocks": 0}
    for id, component in names.items():
        kind = "stocks" if component.startswith("stocks") else "flows"
        for year, value in found.get(id + "A", {}).items():
            months = [found.get(id + "M", {}).get(f"{year}{k:02d}") for k in range(1, 13)]
            if int(year) >= first and None not in months:
                cases[kind] += 1
                same[kind] += months[-1] == value if kind == "stocks" else abs(sum(months) - value) <= 6       # twelve roundings
    print(f"\nANNUAL FIGURES since {first}: the 12 months of a flow add up to EIA's year in {100 * same['flows'] / cases['flows']:.2f}% of {cases['flows']:,} cases. "
          f"Stocks at the end of December equal those of the year in {100 * same['stocks'] / cases['stocks']:.2f}% of {cases['stocks']:,}")


# ---------------------------------------------------------------------------
# The weather normal
# ---------------------------------------------------------------------------
def weather(repo: Repo) -> None:
    """The best normal gives departures that agree with those of NCEI's own record. Both are measured from the same earlier years. Reads the files as they were downloaded."""
    from barrel.connectors import weather as X
    from barrel.store.raw import RawStore

    settings = dataclasses.replace(get_settings(), offline=True)
    ctx = SimpleNamespace(raw=RawStore(settings), used=lambda *files: None)
    weights = X.load_weights(json.loads((settings.reference_dir / "padd_weather_weights.json").read_text(encoding="utf-8")))
    observed = X.load_observed(ctx, repo.table("degree_days")["period"].max().date())
    found, days = X.compare_with_ncei(observed, X.load_ncei(ctx), weights), observed["hdd"].index
    regions = {m: X.regional_means(t, weights).mask(found.wrong.loc[days.to_period("M")].to_numpy()) for m, t in observed.items()}
    theirs = {m: t - t.groupby(t.index.month).transform(lambda years: years.expanding().mean().shift(1)) for m, t in found.ncei.items()}
    print("\nWEATHER NORMAL: typical gap between a month's departure from normal and NCEI's own, degree days a day, all regions, heating and cooling")
    for count in (0, 2, 4, 6, 8, X.LEVEL_MONTHS, 18, 24):
        X.LEVEL_MONTHS = count or 10_000                    # with 0 months nothing is corrected
        normal = X.normals_then(days, regions, found)
        gaps = pd.concat([(X.monthly_means(regions[m] - normal[m]) - theirs[m]).loc["2005":] for m in X.KINDS], axis=1)
        rms = lambda part: float(np.sqrt((part**2).mean()).mean())
        print(f"  {count:2d} months: {rms(gaps.loc[:'2021']):.3f} from 2005 to 2021, {rms(gaps.loc['2022':]):.3f} since 2022")


JOBS = {"shifts": shifts, "states": states, "similar": similar, "annual": annual, "weather": weather}

if __name__ == "__main__":
    live = get_repo()
    for job in sys.argv[1:] or list(JOBS):
        JOBS[job](live)
