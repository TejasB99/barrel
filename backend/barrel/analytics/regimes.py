"""Market regimes: long spells when a market behaves in a similar way.

A hidden Markov model reads three weekly measures and sorts weeks into a few states:

* **stocks**: inventories against comparable weeks in the last five years (robust z-score)
* **trend**: how much that z-score moved over 13 weeks
* **outflow**: four-week average outflow against comparable weeks (robust z-score)

Supply is left out on purpose. Outflow is supply minus stock change, so adding it would count
the same fact twice.

How many states
    As many as the data can tell apart, from two to four. Each fit starts from many random
    points. A number of states counts only if enough starts find the same states and every
    other set that a start finds fits clearly worse. ``rating`` says how far to trust the result.

How look-ahead is kept out
    The model is refitted once a year on all earlier weeks. Each week is judged by the model
    in force at the time, with probabilities that use only weeks up to that date (filtered,
    not smoothed). Fitting runs in ``train_signals.py``. This module applies stored
    parameters to live data, so it needs no machine-learning package.

How states get names
    Names come from each state's own averages after fitting, by the fixed rules in ``name``.
    They describe the averages. They are not causes. A refit can change a state's averages, so
    the history shows the name that was in force each week and marks changes that a refit caused.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from ..core.taxonomy import CORE_PRODUCTS, PRODUCTS, REGIONS
from ..store.repo import Repo
from . import signal_features as F
from .seasonality import Spec

FEATURES: tuple[str, ...] = ("stocks", "trend", "outflow")
DATA_START = pd.Timestamp("2008-01-04")
TREND_WEEKS = 13
BEND = 2.0                  # beyond this a z-score counts for less and less, so one freak week cannot own a state
CONFIRM_WEEKS = 2           # a new regime must lead for this many weeks before BARREL reports a switch
NOTABLE = 0.5               # an average z-score this far from zero earns a word in the name and the reading
#: How much better a set of states must fit than any other set, in points of the corrected BIC.
#: On the scale of Kass and Raftery (1995), 6 is strong evidence and 2 is the least that counts.
CLEAR, SLIGHT = 6.0, 2.0
FOUND = 20.0                # percent of random starts that must find the same states. If fewer do, the search may have missed better ones
#: Random starts of each fit. Too few miss the best states or their closest rival, and then the number of regimes is luck.
#: With 20 starts, two of the 24 newest models had another number of regimes (US gasoline and US crude). From 60 to 100, none changed.
STARTS = 60
#: The search behind a model that was stored before BARREL compared its starts.
NO_SEARCH = {"starts": None, "starts_that_agree": None, "gap": None}

METHOD = (
    "A hidden Markov model sorts weeks by inventories against normal, their 13-week trend and the four-week average outflow against normal. It is refitted each year on earlier weeks only. "
    f"Each fit starts from {STARTS} random points. A number of states counts only if at least a fifth of the starts find the same states and every other set that a start finds fits clearly worse. "
    "Of these numbers, BARREL takes the one with the lowest Bayesian information criterion (BIC), corrected because weekly readings overlap and carry over. "
    "Each week shows the probability as it stood then, not with hindsight. A switch is reported once the new state has led for two weeks in a row.")
LIMITATIONS = [
    "Regimes are descriptions, not causes and not forecasts.",
    "Names come from each state's averages, so a week can look different from its name. BARREL says so when stocks do.",
    "When the model is refitted each year, states can move or split. In some markets, another set of states fits the same weeks about as well. The rating counts both.",
    "Some markets change regime only every few years. There the regime says little about recent weeks, and the tightness score says more.",
    "The model assumes that weeks within a state are independent. They are not, so its probabilities look more certain than they should.",
    "A region's outflow has receipts from other regions taken off. Its percentages are shares of all that usually leaves, with average receipts added back.",
]
#: Joins the headline of an unstable market. There, a probability of 99% would claim too much.
UNRELIABLE = "BARREL rates these regimes as unstable, so do not rely on them."


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------
def check(product: str, region: str) -> None:
    """Refuse a market that has no regime model."""
    if product not in CORE_PRODUCTS or region not in F.FULL_REGIONS:
        raise ValueError(f"No regimes for {F.product_name(product)} in {F.place(region)}. "
                         "They cover gasoline, distillate, jet fuel and crude, for the United States and each PADD.")


def soften(z):
    """Z-scores that grow more slowly beyond ``BEND``: 3 becomes 2.7 and 10 becomes 4.2.

    A hard limit would also hold back extreme weeks. But it puts all of them on one value, and
    the model takes such a heap for a state of its own: "a measure at its limit".
    """
    size = np.abs(z)
    return np.sign(z) * np.where(size > BEND, BEND + np.log1p(np.maximum(size, BEND) - BEND), size)


def inputs(repo: Repo, product: str, region: str) -> pd.DataFrame:
    """The three features, plus columns used only to describe the states."""
    check(product, region)

    def build() -> pd.DataFrame:
        d = F.lines(repo, product, region)
        four = d[["supply", "outflow"]].rolling(4, min_periods=4).mean()
        frame = pd.DataFrame({"stocks": d["stocks"], "supply": four["supply"], "outflow": four["outflow"]})
        panel = F.SeasonalPanel(frame, Spec(), start=DATA_START - pd.Timedelta(weeks=TREND_WEEKS))
        z, average = soften(panel.robust()["z"]), panel.average()
        out = pd.DataFrame({"stocks": z["stocks"], "trend": z["stocks"].diff(TREND_WEEKS), "outflow": z["outflow"], "supply": z["supply"]})
        usual = average.abs()
        if region != "US" and product != "CRUDE":             # a net outflow is a small remainder where receipts are large, so count all that leaves
            usual["outflow"] = average["outflow"] + F.receipts_12m(repo, product, region).reindex(usual.index).fillna(0.0)
        for c in frame:
            out[f"{c}_pct"] = 100 * (frame[c].reindex(out.index) - average[c]) / usual[c]
        return out.loc[DATA_START:]

    return F.cached(repo, ("regime inputs", product, region), build)


# ---------------------------------------------------------------------------
# Applying a stored model
# ---------------------------------------------------------------------------
def log_density(model: dict, x: np.ndarray) -> np.ndarray:
    """Log density of each week under each state. A missing feature adds nothing."""
    z = (x - np.asarray(model["center"])) / np.asarray(model["scale"])
    means, variances = np.asarray(model["means"]), np.asarray(model["variances"])
    part = -0.5 * ((z[:, None, :] - means) ** 2 / variances + np.log(2 * np.pi * variances))
    return np.nansum(part, axis=2)


def filtered(model: dict, x: np.ndarray) -> np.ndarray:
    """Probability of each state in each week, given that week and earlier ones only."""
    return filtered_all([model], x)[0]


def filtered_all(models: list[dict], x: np.ndarray) -> list[np.ndarray]:
    """``filtered`` for several models in one pass over the weeks."""
    counts = [len(m["means"]) for m in models]
    size = (len(models), max(counts))
    real = np.arange(size[1]) < np.array(counts)[:, None]      # models with fewer states are padded with empty ones
    like, move, p = np.zeros((len(x), *size)), np.zeros((*size, size[1])), np.zeros(size)
    for k, (m, n) in enumerate(zip(models, counts)):
        log = log_density(m, x)
        like[:, k, :n] = np.exp(log - log.max(axis=1, keepdims=True))
        move[k, :n, :n], p[k, :n] = m["transitions"], m["start"]
    out, even = np.empty_like(like), real / real.sum(axis=1, keepdims=True)
    for t in range(len(x)):
        p = ((p[:, None, :] @ move)[:, 0, :] if t else p) * like[t]
        total = p.sum(axis=1, keepdims=True)
        p = p / total if (total > 0).all() else np.where(total > 0, p / np.where(total > 0, total, 1.0), even)
        out[t] = p
    return [out[:, k, :n] for k, n in enumerate(counts)]


@lru_cache(maxsize=8)
def _load(path: str, stamp: float) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def stored(product: str) -> dict:
    path = F.model_dir() / f"regimes_{product.lower()}.json"
    if not path.exists():
        raise LookupError(f"Regime models have not been trained yet. Run {F.COMMAND}.")
    return _load(str(path), path.stat().st_mtime)


def in_force(refits: list[dict], index: pd.DatetimeIndex) -> np.ndarray:
    """Which refit judged each week: the latest one trained on earlier weeks only. -1 before the first."""
    cutoffs = np.array([np.datetime64(r["cutoff"]) for r in refits])
    return np.searchsorted(cutoffs, index.to_numpy().astype("datetime64[D]"), side="left") - 1


def _paths(repo: Repo, product: str, region: str) -> list[np.ndarray]:
    """Filtered probabilities for every week under every refit that had been made by the latest week."""

    def build() -> list[np.ndarray]:
        x = inputs(repo, product, region)
        made = [r for r in _entry(product, region)["refits"] if len(x) and pd.Timestamp(r["cutoff"]) < x.index[-1]]
        return filtered_all(made, x[list(FEATURES)].to_numpy()) if made else []

    return F.cached(repo, ("regime paths", product, region, _entry(product, region)["created_at"]), build)


def history(repo: Repo, product: str, region: str) -> pd.DataFrame:
    """State and probability for every week, each judged by the model in force at the time.

    Columns: state (the confirmed one, as an id that lasts across refits), probability of that
    state, weeks (how long it had held by that model), leading (the most likely state that week,
    confirmed or not), refit, and one column per id with its probability.
    """

    def build() -> pd.DataFrame:
        entry = _entry(product, region)
        x, paths = inputs(repo, product, region), _paths(repo, product, region)
        refits = entry["refits"]
        which = in_force(refits, x.index)
        ids = sorted({i for r in refits for i in r["ids"]})
        table = np.zeros((len(x), len(ids)))
        state, leading, weeks = (np.zeros(len(x), dtype=int) for _ in range(3))
        for k in np.unique(which[which >= 0]):
            rows, own = np.flatnonzero(which == k), np.array(refits[k]["ids"])
            p = paths[k][: rows[-1] + 1]                          # from the first week, so one model judges the whole path
            lead = p.argmax(axis=1)
            held = confirm(lead)
            state[rows], leading[rows], weeks[rows] = own[held[rows]], own[lead[rows]], _run_length(held)[rows]
            for j, i in enumerate(own):
                table[rows, ids.index(i)] = p[rows, j]
        out = pd.DataFrame(table, index=x.index, columns=[f"p{i}" for i in ids])
        chosen = table[np.arange(len(x)), np.searchsorted(ids, state)] if len(ids) else np.zeros(len(x))
        for column, data in (("refit", which), ("leading", leading), ("weeks", weeks), ("probability", chosen), ("state", state)):
            out.insert(0, column, data)
        return out[(which >= 0) & x[list(FEATURES)].notna().any(axis=1).to_numpy()]

    return F.cached(repo, ("regime history", product, region, _entry(product, region)["created_at"]), build)


def confirm(leading: np.ndarray, weeks: int = CONFIRM_WEEKS) -> np.ndarray:
    """Hold the reported state until another one has led for two weeks in a row. Uses no later week."""
    out = leading.copy()
    for t in range(1, len(out)):
        if leading[t] != out[t - 1] and not np.all(leading[max(t - weeks + 1, 0): t + 1] == leading[t]):
            out[t] = out[t - 1]
    return out


def _run_length(state: np.ndarray) -> np.ndarray:
    """How many weeks in a row the state has been the same, counting this one."""
    start = np.r_[True, state[1:] != state[:-1]]
    return np.arange(len(state)) - np.maximum.accumulate(np.where(start, np.arange(len(state)), 0)) + 1


def _entry(product: str, region: str) -> dict:
    entry = stored(product)["models"].get(region)
    if entry is None:
        raise LookupError(f"There is no regime model for {F.product_name(product)} in {F.place(region)}.")
    return entry


def trained(product: str, region: str) -> tuple[str, str, bool, str]:
    """(when the models of a market were fitted, the newest week at the time, True because they are fitted models, the last week that the newest one learned from).
    ``signal_features.training_age`` reads it."""
    entry = _entry(product, region)
    return entry["created_at"], entry["trained_to"], True, entry["refits"][-1]["cutoff"]


def first_week(product: str, region: str) -> pd.Timestamp:
    """The first week with a regime: the one after the weeks that the first model was trained on."""
    return pd.Timestamp(_entry(product, region)["refits"][0]["cutoff"]) + pd.offsets.Week(weekday=4)


# ---------------------------------------------------------------------------
# Names and descriptions, from averages after fitting
# ---------------------------------------------------------------------------
def steps(stocks: float, trend: float, outflow: float) -> dict[str, int]:
    """A state's average z-scores as steps, so that a chart can colour what the name says: stocks from
    -2 (very low) to 2 (very high), trend and outflow from -1 to 1. The cut-offs are fixed and shown in the methodology."""
    return {"stocks": -2 if stocks <= -1.5 else 2 if stocks >= 2.5 else _side(stocks), "trend": _side(trend), "outflow": _side(outflow)}


def name(stocks: float, trend: float, outflow: float) -> str:
    """Describe a state from its average z-scores."""
    s = steps(stocks, trend, outflow)
    words = [w for w in ({-1: "falling", 1: "rising"}.get(s["trend"]), {-1: "weak outflow", 1: "strong outflow"}.get(s["outflow"])) if w]
    return ", ".join([_LEVELS[s["stocks"]], *(words or ["steady"])])


_LEVELS = {-2: "Very low stocks", -1: "Low stocks", 0: "Normal stocks", 1: "High stocks", 2: "Very high stocks"}


def reading(stocks: float, trend: float, outflow: float, supply: float) -> str:
    """What the averages are consistent with. Several causes can produce the same averages."""
    if abs(trend) < NOTABLE and abs(outflow) < NOTABLE:
        return {-1: "Stocks sit below normal without moving much.", 1: "Stocks sit above normal without moving much."}.get(
            -1 if stocks <= -NOTABLE else 1 if stocks >= NOTABLE else 0, "Stocks and flows are close to normal.")
    if outflow <= -NOTABLE and supply <= -NOTABLE:
        return ("Less oil arrives and less leaves than normal, and stocks fall against normal. That fits short supply." if trend <= -NOTABLE else
                "Less oil arrives and less leaves than normal, while stocks rise against normal. That fits weak demand." if trend >= NOTABLE else
                "Less oil arrives and less leaves than normal. That fits weak demand, short supply or both.")
    if outflow >= NOTABLE and supply >= NOTABLE:
        return ("More oil arrives and more leaves than normal, and stocks fall against normal. That fits a strong pull from demand, exports or other regions." if trend <= -NOTABLE else
                "More oil arrives and more leaves than normal, while stocks rise against normal. That fits ample supply." if trend >= NOTABLE else
                "More oil arrives and more leaves than normal. That fits a busy market in balance.")
    leaving = "" if abs(outflow) < NOTABLE else " More oil leaves than normal." if outflow > 0 else " Less oil leaves than normal."
    if abs(trend) >= NOTABLE:
        return f"Stocks are {'falling' if trend < 0 else 'rising'} against normal.{leaving}"
    return leaving.strip()


def _states(repo: Repo, product: str, region: str, k: int) -> list[dict]:
    """Every state of one refit with its averages, how long it lasts and where it leads."""
    refit = _entry(product, region)["refits"][k]
    x = inputs(repo, product, region).loc[: refit["cutoff"]]
    weight = _paths(repo, product, region)[k][: len(x)]
    move, values = np.asarray(refit["transitions"]), x.to_numpy()
    out = []
    for j, state in enumerate(refit["ids"]):
        average = dict(zip(x.columns, _means(values, weight[:, j])))
        z = {f: average[f] for f in FEATURES}
        if z["outflow"] * average["outflow_pct"] < 0:         # below the middle of comparable weeks but above their average, or the reverse: neither weak nor strong
            z["outflow"] = 0.0
        stay = float(move[j, j])
        others = sorted(((float(move[j, i] / max(1 - stay, 1e-9)), refit["ids"][i]) for i in range(len(refit["ids"])) if i != j), reverse=True)
        out.append({
            "id": int(state), "name": name(**z), "reading": reading(**z, supply=average["supply"]),
            "steps": steps(**z), "averages": {c: average[c] for c in ("stocks", "trend", "outflow", "supply")},
            "stocks_pct": average["stocks_pct"], "outflow_pct": average["outflow_pct"], "supply_pct": average["supply_pct"],
            "share_of_weeks": 100 * float(weight[:, j].mean()), "typical_weeks": 1 / max(1 - stay, 1e-3),
            "next": [{"id": int(i), "probability": 100 * p} for p, i in others if p >= 0.01],
        })
    same: dict[str, list[dict]] = {}
    for s in out:
        same.setdefault(s["name"], []).append(s)
    for group in same.values():                               # two states can earn the same words; the stock level tells them apart
        if len(group) > 1:
            for s in group:
                s["name"] += f" ({s['stocks_pct']:+.0f}%)"
    return sorted(out, key=lambda s: s["averages"]["stocks"])


def _means(values: np.ndarray, weight: np.ndarray) -> list[float]:
    """Weighted average of each column. Missing values are left out."""
    ok, w = ~np.isnan(values), weight[:, None] + 1e-12
    total = np.sum(ok * w, axis=0)
    return [float(v) for v in np.where(total > 0, np.nansum(values * w, axis=0) / np.where(total > 0, total, 1.0), np.nan)]


def misfit(state: dict, today: pd.Series) -> str | None:
    """A warning when stocks now stand clearly elsewhere than the regime's name suggests. A name that says "very" needs stocks at that level."""
    z, usual, gap = today["stocks"], state["averages"]["stocks"], today["stocks_pct"]
    very = lambda v: abs(steps(v, 0.0, 0.0)["stocks"]) == 2
    if pd.isna(z) or abs(z - usual) < 2 * NOTABLE or _side(z) == _side(usual) and (very(z) or not very(usual)):
        return None
    clear = _side(z) and gap * z > 0 and abs(gap) >= 0.5
    where = f"{abs(gap):.0f}% {'above' if z > 0 else 'below'} normal" if clear else "close to normal"
    return f"The name does not fit stocks now: they are {where}."


def _side(z: float) -> int:
    """-1 for low, 0 for normal and 1 for high, by the cut-off that names use."""
    return int(z >= NOTABLE) - int(z <= -NOTABLE)


def settled(gap: float | None, agree: float) -> bool:
    """Whether the data settles on one set of states: enough random starts find it and every other set fits clearly worse. ``gap`` is None when no start found another set."""
    return agree >= FOUND and (gap is None or gap >= CLEAR)


def rating(typical: float | None, worst: float | None, gap: float | None = None, agree: float | None = None) -> str:
    """How far to trust a set of regimes. It must pass two tests.

    Through time: the percent of earlier weeks that keep their regime in a typical and in the worst yearly refit.
    Against other sets: how much better it fits than the best different set, in BIC points, and the percent of random
    starts that find it. Models stored before this second test have no ``agree``.
    """
    if typical is None or worst is None:
        return "not tested"
    if typical >= 85 and worst >= 60 and (agree is None or settled(gap, agree)):
        return "stable"
    return "fairly stable" if typical >= 70 and (gap is None or gap >= SLIGHT) else "unstable"


def stability_at(entry: dict, refit: int) -> dict:
    """The stability test as it stood when one yearly model was in force. Later refits were not known then, so they do not count."""
    s, search = entry["stability"], NO_SEARCH | entry["refits"][refit].get("search", {})
    if refit >= len(entry["refits"]) - 1:
        return s | search
    kept = s["same_state_by_refit"][:refit]                   # the first model has no earlier one to compare with
    typical, worst = (float(np.median(kept)), min(kept)) if kept else (None, None)
    return {"verdict": rating(typical, worst, search["gap"], search["starts_that_agree"]), "same_state_median": typical, "same_state_worst": worst, "rand_index_median": None,      # stored only for all refits together
            "states_by_refit": s["states_by_refit"][: refit + 1], "refit_dates": s["refit_dates"][: refit + 1], "same_state_by_refit": kept, **search}


def spells(h: pd.DataFrame, names: dict[tuple[int, int], str]) -> list[dict]:
    """Consecutive weeks under one label, as BARREL would have shown them at the time.

    ``from_refit`` marks a change in the first week of a new yearly model. The new model can
    draw the line between regimes elsewhere, so the market itself may not have changed.
    """
    label = pd.Series([names[k, s] for k, s in zip(h["refit"], h["state"])], index=h.index)
    change = (h["state"] != h["state"].shift()) | (label != label.shift())
    refitted = (h["refit"] != h["refit"].shift()) & h["refit"].shift().notna()
    out = []
    for _, part in h.groupby(change.cumsum()):
        first = part.index[0]
        out.append({"state": int(part["state"].iloc[0]), "name": label[first], "start": f"{first:%Y-%m-%d}", "end": f"{part.index[-1]:%Y-%m-%d}", "weeks": int(len(part)),
                    "probability": 100 * float(part["probability"].mean()), "from_refit": bool(refitted[first])})
    return out


def explain(repo: Repo, product: str, region: str, at: str | pd.Timestamp | None = None) -> dict:
    """The regime on one date, the states it was chosen from, and the path to it."""
    x, entry = inputs(repo, product, region), _entry(product, region)
    h = history(repo, product, region)
    if at is not None:
        h = h.loc[: pd.Timestamp(at)]
    if h.empty:
        raise LookupError(f"Regimes for this market start with the week ending {F.day(first_week(product, region))}, once the first model had enough earlier weeks.")
    when, row = h.index[-1], h.iloc[-1]

    def build() -> dict[int, list[dict]]:
        return {k: _states(repo, product, region, k) for k in range(len(_paths(repo, product, region)))}

    described = F.cached(repo, ("regime states", product, region, entry["created_at"]), build)
    names = {(k, s["id"]): s["name"] for k, states in described.items() for s in states}
    marks = {s["name"]: s["steps"] for states in described.values() for s in states}
    refit = int(row["refit"])
    states = described[refit]
    current = next(s for s in states if s["id"] == int(row["state"]))
    weeks, probability = int(row["weeks"]), 100 * float(row["probability"])
    leaning = next((s for s in states if s["id"] == int(row["leading"])), None) if row["leading"] != row["state"] else None
    runs, warning, stability = spells(h, names), misfit(current, x.loc[when]), stability_at(entry, refit)
    return {
        "product": product, "region": region, "title": f"{PRODUCTS[product].short}, {REGIONS[region].short}", "at": f"{when:%Y-%m-%d}",
        "state": current["id"], "name": current["name"], "probability": probability, "weeks_in_state": weeks,
        "leaning_to": leaning["name"] if leaning else None,
        "headline": _headline(product, region, current["name"], probability, weeks, leaning["name"] if leaning else None, 100 * float(row.get(f"p{leaning['id']}", 0.0)) if leaning else 0.0,
                              runs[-1]["weeks"]) + (f" {warning}" if warning else "") + (f" {UNRELIABLE}" if stability["verdict"] == "unstable" else ""),
        "caution": f"{warning} The model also weighs their trend and the outflow, and it changes regime slowly." if warning else None,
        "today": {c: _num(x[c].get(when)) for c in ("stocks", "trend", "outflow", "supply", "stocks_pct", "outflow_pct", "supply_pct")},
        "states": [{**s, "probability": 100 * float(row.get(f"p{s['id']}", 0.0))} for s in states],
        "spells": [{**run, "steps": marks[run["name"]]} for run in runs], "dates": [f"{d:%Y-%m-%d}" for d in h.index], "state_by_week": [int(s) for s in h["state"]], "probability_by_week": F.rounded(100 * h["probability"]),
        "stocks_pct_by_week": F.rounded(x["stocks_pct"].reindex(h.index)),
        "model": {"cutoff": entry["refits"][refit]["cutoff"], "refits": refit + 1, "states": len(states), "trained_at": entry["created_at"], "trained_to": entry["trained_to"]},
        "stability": stability, "selection": entry["selection"] if refit == len(entry["refits"]) - 1 else [],      # kept for the newest model only
    }


def _headline(product: str, region: str, name: str, probability: float, weeks: int, leaning: str | None, lean: float, shown: int) -> str:
    """``shown`` is how long the path has shown this regime. A refit can redraw earlier weeks, so the model may count more."""
    place = REGIONS[region].short if region != "US" else "National"
    text = f"{place} {F.product_name(product)}: {_lower(name)}. This regime has held for {weeks} {'week' if weeks == 1 else 'weeks'}{'' if weeks == shown else ' by the latest yearly model'}"
    if leaning:
        return f"{text}, but the latest week looks more like another one: {_lower(leaning)} ({_share(lean)}). BARREL reports a switch after two weeks in a row."
    return f"{text}, and the model gives it {_share(probability)}."


def _share(p: float) -> str:
    return "more than 99%" if p > 99 else f"{p:.0f}%"


def _num(v) -> float | None:
    return None if v is None or pd.isna(v) else float(v)


def _lower(text: str) -> str:
    return text[:1].lower() + text[1:]


def stability_sentence(s: dict) -> str:
    """Both stability tests in words."""
    if s["same_state_median"] is None:
        return "There are too few yearly refits to test how stable these regimes are."
    low, high = min(s["states_by_refit"]), max(s["states_by_refit"])
    counts = f"The model always found {low} regimes." if low == high else f"The number of regimes moved between {low} and {high}."
    return (f"The model was refitted {len(s['states_by_refit'])} times, once a year. In a typical refit {s['same_state_median']:.0f}% of earlier weeks kept their regime, "
            f"and {s['same_state_worst']:.0f}% in the worst one. {counts} {_search(s)}BARREL rates this as {s['verdict']}{', so do not rely on these regimes' if s['verdict'] == 'unstable' else ''}.")


def _search(s: dict) -> str:
    """How many random starts found the regimes, and how close the best other set came."""
    if s["starts"] is None:
        return ""
    count = round(s["starts"] * s["starts_that_agree"] / 100)
    rival = ("" if s["gap"] is None else ", and every other set that a start found fits clearly worse" if s["gap"] >= CLEAR else
             ", and the next best set fits only a little worse" if s["gap"] >= SLIGHT else ", but another set fits the same weeks about as well")
    return f"{f'All {count}' if count == s['starts'] else f'{count} of {s['starts']}'} random starts found these regimes{rival}. "


def board(repo: Repo, product: str, at: str | pd.Timestamp | None = None) -> list[dict]:
    """The regime of every region for one product, for a table or a map."""
    out = []
    for r in F.FULL_REGIONS:
        e = explain(repo, product, r, at)
        out.append({k: e[k] for k in ("product", "region", "at", "state", "name", "caution", "probability", "weeks_in_state", "leaning_to")}
                   | {"stocks_pct": e["today"]["stocks_pct"], "stability": e["stability"]["verdict"]})
    return out
