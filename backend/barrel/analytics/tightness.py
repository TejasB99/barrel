"""Physical market tightness, 0 to 100, for each product and region, every week.

The score is a weighted average of five seasonal percentiles. Each one asks where this week
stands against comparable weeks in the last five years, and is turned so that 100 is always
the tight end. Nothing is fitted, so a trader can check any score by hand.

Why these weights
    Levels carry 60% and flows carry 40%. A low level leaves no buffer whatever the flows do
    next. Among the flows, the stock change gets half, because it is what supply and outflow
    add up to. BARREL does not learn the weights: nobody publishes a true tightness to learn
    from. It shows how far the score moves under other weights instead.

What it leaves out
    ``tightness_context.py`` holds four readings that stand beside the score, with the reasons.

What it is not
    The score describes conditions now. It does not predict prices. ``test_tightness`` in
    ``train_signals.py`` checks that against real spot prices, and every score shows the result.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from ..core.taxonomy import CORE_PRODUCTS, PRODUCTS, REGIONS, SUBPADDS, DataClass
from ..store.repo import Repo
from . import signal_features as F
from .lineage import series_ref
from .seasonality import Spec

#: Weekly regional flows begin in 2004 and percentiles need three earlier years.
HISTORY_START = "2010-01-01"
#: A score needs at least this share of its weight to have data.
MIN_COVERAGE = 0.5
RANDOM_SETS = 1000


@dataclass(frozen=True)
class Component:
    id: str
    label: str
    weight: float
    tight: int              # +1 when high is tight, -1 when low is tight
    unit: str
    why: str                # why this direction is tight
    low: str                # how to say the value is low or high for the season
    high: str


COMPONENTS: tuple[Component, ...] = (
    Component("inventories", "Inventories", 0.35, -1, "MMbbl", "Low stocks for the time of year leave less to draw on.", "Stocks are lower", "Stocks are higher"),
    Component("cover", "Days of cover", 0.25, -1, "days", "Fewer days of cover mean a shorter buffer if supply stops.", "Cover is shorter", "Cover is longer"),
    Component("momentum", "Four-week stock change", 0.20, -1, "MMbbl", "Stocks that draw more, or build less, than usual are tightening.",
              "The four-week stock change is lower", "The four-week stock change is higher"),
    Component("supply", "Supply, four-week average", 0.10, -1, "kb/d", "Less production and fewer imports than usual tighten a market.", "Supply is lower", "Supply is higher"),
    Component("outflow", "Outflow, four-week average", 0.10, +1, "kb/d", "More oil leaving than usual tightens a market.", "Outflow is lower", "Outflow is higher"),
)
IDS: tuple[str, ...] = tuple(c.id for c in COMPONENTS)
DEFAULT_WEIGHTS: dict[str, float] = {c.id: c.weight for c in COMPONENTS}
ALTERNATIVES: dict[str, tuple[str, dict[str, float]]] = {
    "equal": ("Equal weights", {c: 0.2 for c in IDS}),
    "levels": ("Levels only", {"inventories": 0.6, "cover": 0.4, "momentum": 0.0, "supply": 0.0, "outflow": 0.0}),
    "flows": ("Flows only", {"inventories": 0.0, "cover": 0.0, "momentum": 0.4, "supply": 0.3, "outflow": 0.3}),
}
#: The parts inside a sentence, where the full labels read badly.
SHORT: dict[str, str] = {"inventories": "inventories", "cover": "days of cover", "momentum": "the four-week stock change", "supply": "supply", "outflow": "outflow"}
#: Upper edge and name of each band.
BANDS: tuple[tuple[float, str, str], ...] = (
    (20.0, "very_loose", "Very loose"), (40.0, "loose", "Loose"), (60.0, "balanced", "Balanced"), (80.0, "tight", "Tight"), (100.0, "very_tight", "Very tight"),
)

METHOD = (
    "Each component is a seasonal percentile: the share of comparable weeks in the last five years, two weeks either side, that this week beats. "
    "It is turned so that 100 is tight. The score is the weighted average of the components that have data. "
    "Supply, outflow and the outflow in days of cover are four-week averages, because single weeks in EIA's sample survey are noisy. "
    "Refinery utilization, dependence on other regions, disruptions and the regional price stand beside the score, with the reason why each one is left out.")
LIMITATIONS = [
    "The score describes conditions now. It does not predict prices.",
    "The weights are a judgement, not an estimate. Use the range from other weights to see how much they matter.",
    "It is relative to the last five years. A steady trend, such as rising crude output, holds a component near one end.",
    "Each percentile rests on about 25 earlier weeks, so it moves in steps of about 4 points. Compare a change in the score with its usual weekly move.",
    "For a PADD, EIA publishes no weekly demand, exports or receipts from other regions. So the outflow of a product is implied: supply minus stock change. "
    "For crude, supply is implied: refinery runs plus stock change. Either way, supply, outflow and the four-week stock change are not three independent facts.",
    "Weekly figures come from a sample survey and are revised. Past scores use today's revised data.",
]


def band(score: float | None) -> tuple[str | None, str]:
    if score is None or math.isnan(score):
        return None, "Not available"
    return next((key, name) for edge, key, name in BANDS if score < edge or edge == 100.0)


def parse_weights(text: str | None) -> dict[str, float]:
    """Read ``inventories:50,cover:20,momentum:30``. Components left out get no weight."""
    if not text:
        return dict(DEFAULT_WEIGHTS)
    out = dict.fromkeys(IDS, 0.0)
    for part in text.split(","):
        name, _, number = part.partition(":")
        name = name.strip()
        if name not in out:
            raise ValueError(f"Unknown weight: {name or part}. Choose from {', '.join(IDS)}.")
        try:
            value = float(number)
        except ValueError:
            raise ValueError(f"The weight for {name} is not a number.") from None
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"The weight for {name} must be zero or more.")
        out[name] = value
    total = sum(out.values())
    if total <= 0:
        raise ValueError("At least one weight must be above zero.")
    return {k: v / total for k, v in out.items()}


# ---------------------------------------------------------------------------
# Measures and percentiles
# ---------------------------------------------------------------------------
def raw(repo: Repo, product: str, region: str) -> pd.DataFrame:
    """The five measures in their own units, one column per component."""
    d = F.lines(repo, product, region)
    four = lambda c: d[c].rolling(4, min_periods=4).mean() if c in d else pd.Series(np.nan, index=d.index)
    return pd.DataFrame({"inventories": d["stocks"], "cover": F.cover(repo, product, region), "momentum": d["stocks"].diff(4),
                         "supply": four("supply"), "outflow": four("outflow")})


def _product_panel(repo: Repo, product: str, spec: Spec) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(measures, tight-side percentiles) for every region of one product. Columns are (region, component)."""

    def build() -> tuple[pd.DataFrame, pd.DataFrame]:
        measures = pd.concat({r: raw(repo, product, r) for r in F.MAP_REGIONS if F.supported(product, r)}, axis=1)
        pct = F.SeasonalPanel(measures, spec).percentile()
        direction = {c.id: c.tight for c in COMPONENTS}
        high_is_tight = np.array([direction[name] > 0 for _, name in pct.columns])
        return measures, pct.where(np.broadcast_to(high_is_tight, pct.shape), 100.0 - pct)

    return F.cached(repo, ("tightness", product, spec), build)


def percentiles(repo: Repo, product: str, region: str, spec: Spec = Spec()) -> pd.DataFrame:
    """Each component's percentile, turned so that 100 is tight."""
    check(product, region)
    return _product_panel(repo, product, spec)[1][region]


def _arrays(repo: Repo, product: str, spec: Spec) -> dict[str, np.ndarray]:
    """The same percentiles as plain arrays, weeks by components, for each region. New weights need only these, so an answer takes milliseconds."""

    def build() -> dict[str, np.ndarray]:
        pct = _product_panel(repo, product, spec)[1]
        return {r: pct[r][list(IDS)].to_numpy() for r in pct.columns.unique(0)}

    return F.cached(repo, ("tightness arrays", product, spec), build)


def check(product: str, region: str) -> None:
    """Refuse a market without weekly stocks."""
    if not F.supported(product, region):
        reason = (f"EIA publishes no weekly {F.product_name(product)} stocks at this level." if product in F.SIGNAL_PRODUCTS else
                  f"Scores cover {_join([F.product_name(p) for p in F.SIGNAL_PRODUCTS])}.")
        raise ValueError(f"No tightness score for {F.product_name(product)} in {F.place(region)}. {reason}")


# ---------------------------------------------------------------------------
# Scores
# ---------------------------------------------------------------------------
def combine(pct: np.ndarray, weights: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(scores, share of weight with data). ``pct`` is weeks by components, ``weights`` is components by sets."""
    weights = weights.reshape(pct.shape[1], -1)
    have = ~np.isnan(pct)
    used = have.astype(float) @ weights
    with np.errstate(invalid="ignore", divide="ignore"):
        score = np.where(have, pct, 0.0) @ weights / used
    share = used / weights.sum(axis=0)
    return np.where(share >= MIN_COVERAGE - 1e-9, score, np.nan), share


def _vector(weights: dict[str, float]) -> np.ndarray:
    return np.array([weights[c] for c in IDS])


def history(repo: Repo, product: str, region: str, weights: dict[str, float] | None = None, spec: Spec = Spec()) -> pd.DataFrame:
    """Weekly score, coverage and points from each component. The points and 50 add up to the score."""
    w = _vector(weights or DEFAULT_WEIGHTS)
    pct = percentiles(repo, product, region, spec).loc[HISTORY_START:]
    score, share = combine(pct.to_numpy(), w)
    out = pd.DataFrame({"score": score[:, 0], "coverage": share[:, 0]}, index=pct.index)
    have = pct.notna().to_numpy()
    used = np.where(have, w, 0.0)
    with np.errstate(invalid="ignore", divide="ignore"):
        points = used / used.sum(axis=1, keepdims=True) * (pct.to_numpy() - 50.0)
    for i, c in enumerate(IDS):
        out[c] = np.where(have[:, i] & out["score"].notna(), points[:, i], np.nan)
    return out


def path(repo: Repo, product: str, region: str, weights: dict[str, float] | None = None, spec: Spec = Spec(), until: str | pd.Timestamp | None = None) -> dict:
    """The score every week since 2010 for a chart: its range under other weights, and the points from each component."""
    scores = history(repo, product, region, weights, spec)
    scores = scores.loc[:pd.Timestamp(until)] if until is not None else scores
    # The range covers every mix of weights, so it does not depend on the ones chosen here.
    spread = F.cached(repo, ("tightness range", product, region, spec), lambda: weight_range(percentiles(repo, product, region, spec).loc[HISTORY_START:, list(IDS)].to_numpy()))[: len(scores)]
    return {"dates": [f"{d:%Y-%m-%d}" for d in scores.index], "score": F.rounded(scores["score"]), "low": F.rounded(spread[:, 0]), "high": F.rounded(spread[:, 1]),
            "coverage": F.rounded(100 * scores["coverage"], 0), "points": {c: F.rounded(scores[c]) for c in IDS}}


def random_weights(sets: int = RANDOM_SETS, seed: int = 7) -> np.ndarray:
    """Weight sets drawn evenly from every possible mix (components by sets)."""
    return np.random.default_rng(seed).dirichlet(np.ones(len(IDS)), sets).T


def weight_range(pct: np.ndarray, sets: np.ndarray | None = None, block: int = 512) -> np.ndarray:
    """5th and 95th percentile of the score over random weight sets, one row per week."""
    sets = random_weights() if sets is None else sets
    out = np.full((len(pct), 2), np.nan)
    for a in range(0, len(pct), block):
        scores = combine(pct[a:a + block], sets)[0]
        scores = np.sort(scores, axis=1)                       # missing scores sort to the end
        n = np.sum(~np.isnan(scores), axis=1)
        rows = np.arange(len(scores))
        for j, q in enumerate((0.05, 0.95)):
            at = np.clip(np.round(q * (n - 1)).astype(int), 0, scores.shape[1] - 1)
            out[a:a + block, j] = np.where(n >= 0.5 * scores.shape[1], scores[rows, at], np.nan)
    return out


def sensitivity(pct: pd.Series, weights: dict[str, float]) -> dict:
    """How much one week's score depends on the choice of weights."""
    row = pct[list(IDS)].to_numpy(dtype=float)[None, :]
    base = combine(row, _vector(weights))[0][0, 0]
    drawn = combine(row, random_weights())[0][0]
    drawn = drawn[~np.isnan(drawn)]
    if math.isnan(base) or not len(drawn):
        return {"low": None, "high": None, "minimum": None, "maximum": None, "same_band": None, "same_side": None, "sets": 0, "without": [], "alternatives": []}
    without = []
    for c in COMPONENTS:
        left = {k: (0.0 if k == c.id else v) for k, v in weights.items()}
        if weights[c.id] > 0 and not math.isnan(row[0, IDS.index(c.id)]) and sum(left.values()) > 0:
            score = combine(row, _vector(left))[0][0, 0]
            without.append({"id": c.id, "label": f"Without {SHORT[c.id]}", "score": None if math.isnan(score) else float(score), "weights": {k: 100 * v for k, v in left.items()}})
    others = [{"id": key, "label": label, "score": _num(combine(row, _vector(w))[0][0, 0]), "weights": {k: 100 * v for k, v in w.items()}} for key, (label, w) in ALTERNATIVES.items()]
    return {"low": float(np.percentile(drawn, 5)), "high": float(np.percentile(drawn, 95)), "minimum": float(drawn.min()), "maximum": float(drawn.max()),
            "same_band": 100 * float(np.mean([band(x)[0] == band(base)[0] for x in drawn])), "same_side": 100 * float(np.mean((drawn >= 50) == (base >= 50))),
            "sets": int(len(drawn)), "without": without, "alternatives": others}


# ---------------------------------------------------------------------------
# Everything about one market
# ---------------------------------------------------------------------------
def explain(repo: Repo, product: str, region: str, at: str | pd.Timestamp | None = None, weights: dict[str, float] | None = None, spec: Spec = Spec()) -> dict:
    """The score for one product and region on one date, and every reason behind it."""
    check(product, region)
    weights = weights or dict(DEFAULT_WEIGHTS)
    measures, pct = (frame[region] for frame in _product_panel(repo, product, spec))
    scores = history(repo, product, region, weights, spec)
    if at is not None:
        scores = scores.loc[:pd.Timestamp(at)]
    if scores.empty:
        raise LookupError(f"Tightness scores start in {HISTORY_START[:4]}. " + (f"There is none on or before {F.day(pd.Timestamp(at))}." if at is not None else "This view ends before that."))
    when = scores.index[-1]
    now, row = scores.iloc[-1], pct.loc[when]
    past = scores["score"].dropna()
    score = _num(now["score"])
    key, label = band(score)
    average = F.SeasonalPanel(measures.loc[:when].tail(52 * (spec.years + 1) + 10), spec, start=when).average().iloc[-1]
    step = lambda weeks: _num(now["score"] - scores["score"].iloc[-1 - weeks]) if len(scores) > weeks else None
    components = [_component(c, product, region, when, measures, row, average, weights, now, scores) for c in COMPONENTS]
    counts, edges = np.histogram(past.round(9), bins=np.arange(0, 101, 10))         # a score of exactly 20 is a little less on some computers
    title = f"{PRODUCTS[product].short}, {REGIONS[region].short}"
    return {
        "product": product, "region": region, "title": title, "at": f"{when:%Y-%m-%d}", "score": score, "band": key, "band_label": label,
        "headline": _headline(product, region, score, label, components), "change_1w": step(1), "change_4w": step(4), "change_52w": step(52),
        "coverage": 100 * float(now["coverage"]), "coverage_note": _coverage_note(region, components, score),
        "components": components, "sensitivity": sensitivity(row, weights),
        "distribution": {
            "edges": [float(e) for e in edges], "counts": [int(n) for n in counts], "weeks": int(len(past)), "start": f"{past.index[0]:%Y-%m-%d}" if len(past) else None,
            "percentile": _num(F.percentile_of(past, score)) if score is not None else None,
            "highest": _num(past.max()), "highest_at": f"{past.idxmax():%Y-%m-%d}" if len(past) else None,
            "lowest": _num(past.min()), "lowest_at": f"{past.idxmin():%Y-%m-%d}" if len(past) else None},
        "usual_change_1w": _num(past.diff().abs().median()), "usual_change_4w": _num(past.diff(4).abs().median()),
        "weights": {k: 100 * v for k, v in weights.items()}, "price_test": price_test(repo, product, region),
    }


# ---------------------------------------------------------------------------
# What the score has said about prices
# ---------------------------------------------------------------------------
@lru_cache(maxsize=2)
def _load_test(path: str, stamp: float) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def stored_test() -> dict:
    """What ``train_signals.py`` found, or nothing before its first run."""
    path = F.model_dir() / "tightness_test.json"
    return _load_test(str(path), path.stat().st_mtime) if path.exists() else {}


def price_test(repo: Repo, product: str, region: str) -> dict | None:
    """The stored test of this market's score against spot prices, in words. None where there is no test."""
    report = stored_test()
    found = report.get("markets", {}).get(f"{product}.{region}")
    if found is None:
        return None
    return {**found, "horizon_weeks": report["horizon_weeks"], "tested_to": report["trained_to"],
            "later_sentence": _later(found["next_price"], found["price"], report["horizon_weeks"]) + F.hindsight(repo, report["trained_to"]), "now_sentence": _same_time(found["spread_now"], found["spread"])}


def _later(link: dict, price: str, weeks: int) -> str:
    ahead = f"over the next {'four' if weeks == 4 else weeks} weeks"
    if link["correlation"] is None:
        return f"There is too little history to test the score against {price}."
    if _clear(link) < 0:
        return f"Tighter scores were followed by weaker prices, not stronger ones: {price} {ahead} ({_figures(link)}). Do not read a high score as a call for higher prices."
    if _clear(link) > 0:
        return f"Tighter scores were followed by firmer prices: {price} {ahead} ({_figures(link)}). The link is weak, so it is not a forecast."
    return f"The score said nothing reliable about {price} {ahead} ({_figures(link)})."


def _same_time(link: dict, spread: str) -> str:
    if link["correlation"] is None:
        return f"There is too little history to compare the score with this spread: {spread}."
    if _clear(link):
        return f"When the score was tight, this spread was usually {'high' if _clear(link) > 0 else 'low'} for the season: {spread} ({_figures(link)})."
    return f"The score had no clear link with this spread at the same time: {spread} ({_figures(link)})."


def _clear(link: dict) -> int:
    """1 or -1 when the likely range, as shown, lies on one side of zero. Otherwise 0, so the words never claim more than the figures."""
    return int(round(link["low"], 2) > 0) - int(round(link["high"], 2) < 0)


def _figures(link: dict) -> str:
    at = {k: f"{round(link[k], 2) + 0.0:.2f}".replace("-", "\u2212") for k in ("correlation", "low", "high")}         # adding zero turns -0.00 into 0.00
    return f"rank correlation {at['correlation']}, likely range {at['low']} to {at['high']}"


def _component(c: Component, product: str, region: str, when: pd.Timestamp, measures: pd.DataFrame, row: pd.Series, average: pd.Series,
               weights: dict[str, float], now: pd.Series, scores: pd.DataFrame) -> dict:
    value, tight = _num(measures[c.id].get(when)), _num(row[c.id])
    usual = _num(average[c.id])
    percentile = None if tight is None else tight if c.tight > 0 else 100 - tight
    points = _num(now[c.id]) if tight is not None else None
    earlier = _num(scores[c.id].iloc[-5]) if len(scores) > 4 else None
    keys = F.series_keys(product, region)
    key = keys["stocks"] if c.id in {"inventories", "momentum"} else keys.get("runs") if c.id == "outflow" and region != "US" else None
    cls = DataClass.UNAVAILABLE if value is None else {
        "inventories": DataClass.REPORTED, "cover": F.cover_class(product, region)}.get(c.id, DataClass.DERIVED)
    used = sum(weights[k] for k in IDS if _num(row[k]) is not None)
    return {
        "id": c.id, "label": c.label, "unit": c.unit, "value": value, "data_class": cls, "average": usual,
        "difference": None if value is None or usual is None else value - usual, "percentile": percentile, "tightness": tight,
        "weight": 100 * weights[c.id], "effective_weight": 100 * weights[c.id] / used if tight is not None and used > 0 else 0.0,
        "points": points, "points_change_4w": None if points is None or earlier is None else points - earlier,
        "definition": definition(c.id, product, region), "why": c.why, "sentence": _sentence(c, value, percentile, region, product), "key": key,
        "ref": series_ref(key, when) if key and c.id == "inventories" and value is not None else None,
    }


def definition(component: str, product: str, region: str) -> str:
    """What the measure is made of, in plain words. It differs between the country and a PADD."""
    national, crude = region == "US", product == "CRUDE"
    if component == "inventories":
        return "Commercial crude stocks, without the Strategic Petroleum Reserve." if crude else "Ending stocks, as published."
    if component == "momentum":
        return "Stocks now minus stocks four weeks earlier."
    if region in SUBPADDS:
        return "EIA publishes no weekly supply or demand at this level, only stocks."
    if component == "cover":
        if crude:
            return "Commercial stocks divided by the four-week average of refinery runs plus exports." if national else \
                "Commercial stocks divided by the four-week average of refinery runs. It leaves out crude that is exported or shipped to other regions, because EIA does not publish that weekly for a region."
        if national:
            return "Stocks divided by the four-week average of implied demand plus exports."
        return ("Stocks divided by an estimate of everything that leaves the region: the four-week average implied net outflow, "
                "plus average receipts from other regions over the latest 12 published months.")
    if component == "supply":
        if crude:
            return "Field production, imports and oil released from the Strategic Petroleum Reserve." if national else \
                "Crude that arrived, less crude that was exported or shipped to other regions. It equals refinery runs plus the stock change. EIA publishes only the imports weekly."
        return "Production in the region plus imports. Receipts from other regions are not published weekly." if not national else "Production plus imports."
    if crude:
        return "Refinery runs plus exports." if national else "Refinery runs. Crude that is exported or shipped to other regions lowers supply instead, because EIA does not publish it weekly for a region."
    if national:
        return "Implied demand (product supplied) plus exports." if product != "ULSD" else "Implied outflow: supply minus stock change. EIA publishes no weekly ULSD demand."
    return "Implied net outflow: demand plus exports minus receipts from other regions. EIA does not publish these weekly, so it is supply minus stock change."


def _sentence(c: Component, value: float | None, percentile: float | None, region: str, product: str) -> str:
    if value is None or percentile is None:
        if region in SUBPADDS and c.id in {"cover", "supply", "outflow"}:
            return "Not available. EIA publishes no weekly supply or demand at this level, only stocks."
        if value is not None:
            return "Not counted: fewer than three earlier years to compare with."
        return "Not available. There is no outflow to divide stocks by." if c.id == "cover" else "Not available. EIA did not report every week that it needs."
    share = percentile if percentile >= 50 else 100 - percentile
    verb = c.high if percentile >= 50 else c.low
    if 45 <= percentile <= 55:
        return "Stocks are close to the middle of comparable weeks." if c.id == "inventories" else f"{c.label}: close to the middle of comparable weeks."
    if share >= 99.5:
        return f"{verb} than in every comparable week of the last five years."
    return f"{verb} than in {share:.0f}% of comparable weeks."


def _headline(product: str, region: str, score: float | None, label: str, components: list[dict]) -> str:
    name = f"{REGIONS[region].short} {F.product_name(product)}"
    name = name if region != "US" else name.replace("US ", "National ", 1)
    if score is None:
        return f"There is not enough data to score {name}."
    known = [c for c in components if c["points"] is not None]
    lead = max(known, key=lambda c: abs(c["points"]))
    side = "tight" if lead["points"] > 0 else "loose"
    text = f"{name} is {label.lower()}: {score:.0f} out of 100."
    return text if abs(lead["points"]) < 2 else f"{text} {_upper(SHORT[lead['id']])} {'pull' if lead['id'] in {'inventories', 'cover'} else 'pulls'} hardest towards the {side} side."


def _coverage_note(region: str, components: list[dict], score: float | None) -> str:
    missing = [SHORT[c["id"]] for c in components if c["tightness"] is None and c["weight"] > 0]
    if not missing:
        return "Every component has data."
    reason = "Below PADD level, EIA publishes no weekly supply or demand, only stocks." if region in SUBPADDS else "They have too little history, or EIA did not report them."
    text = f"No data for {_join(missing)}. {reason}"
    return text + (" The other weights are scaled up to fill the gap." if score is not None else f" A score needs at least {100 * MIN_COVERAGE:.0f}% of the weight.")


# ---------------------------------------------------------------------------
# Every market at once
# ---------------------------------------------------------------------------
def panel(repo: Repo, products: tuple[str, ...] = CORE_PRODUCTS, weights: dict[str, float] | None = None, spec: Spec = Spec()) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(scores, share of weight with data) for every product and region. Columns are (product, region)."""
    w = _vector(weights or DEFAULT_WEIGHTS)
    scores, shares = {}, {}
    for p in products:
        for r, pct in _arrays(repo, p, spec).items():
            score, share = combine(pct, w)
            scores[p, r], shares[p, r] = score[:, 0], share[:, 0]
    index = _product_panel(repo, products[0], spec)[1].index
    return pd.DataFrame(scores, index=index).loc[HISTORY_START:], pd.DataFrame(shares, index=index).loc[HISTORY_START:]


def board(repo: Repo, products: tuple[str, ...] = CORE_PRODUCTS, at: str | pd.Timestamp | None = None, weights: dict[str, float] | None = None,
          spec: Spec = Spec()) -> list[dict]:
    """Every market on one date: score, change, main reason and the range under other weights. Tightest first."""
    weights = weights or dict(DEFAULT_WEIGHTS)
    scores, shares = panel(repo, products, weights, spec)
    if at is not None:
        scores, shares = scores.loc[:pd.Timestamp(at)], shares.loc[:pd.Timestamp(at)]
    if scores.empty:
        raise LookupError(f"Tightness scores start in {HISTORY_START[:4]}. " + (f"There is none on or before {F.day(pd.Timestamp(at))}." if at is not None else "This view ends before that."))
    when, w, sets, out = scores.index[-1], _vector(weights), random_weights(), []
    week = _product_panel(repo, products[0], spec)[1].index.get_loc(when)
    values, share = scores.to_numpy(), shares.to_numpy()[-1]
    for k, (p, r) in enumerate(scores.columns):
        s, row = values[:, k], _arrays(repo, p, spec)[r][week]
        score = _num(s[-1])
        drawn = combine(row[None, :], sets)[0][0] if score is not None else np.array([np.nan])
        used = np.where(np.isnan(row), 0.0, w)
        points = used / used.sum() * (np.nan_to_num(row, nan=50.0) - 50.0) if score is not None else None
        lead = COMPONENTS[int(np.argmax(np.abs(points)))] if points is not None else None
        past, (low, high) = s[~np.isnan(s)], np.nanpercentile(drawn, (5, 95)) if score is not None else (None, None)
        out.append({
            "at": f"{when:%Y-%m-%d}", "product": p, "region": r, "score": score, "band": band(score)[0], "band_label": band(score)[1],
            "change_1w": _num(s[-1] - s[-2]) if len(s) > 1 else None, "change_4w": _num(s[-1] - s[-5]) if len(s) > 4 else None,
            "coverage": 100 * float(share[k]), "low": _num(low), "high": _num(high),
            "percentile": _num(F.percentile_of(past, score)) if score is not None else None,
            "lead": lead.id if lead else None, "lead_label": lead.label if lead else None, "lead_points": float(points[IDS.index(lead.id)]) if lead else None,
        })
    return sorted(out, key=lambda c: -(c["score"] if c["score"] is not None else -1.0))


def tracks(repo: Repo, products: tuple[str, ...] = CORE_PRODUCTS, weights: dict[str, float] | None = None, start: str | pd.Timestamp | None = None, spec: Spec = Spec()) -> dict:
    """Whole-number scores for every market and week, small enough to drive a map that moves through time.

    ``gaps`` lists only the weeks when part of the weight had no data.
    """
    scores, shares = panel(repo, products, weights, spec)
    if start is not None:
        scores, shares = scores.loc[pd.Timestamp(start):], shares.loc[pd.Timestamp(start):]
    if scores.empty:
        raise LookupError(f"There is no tightness score after {F.day(pd.Timestamp(start))}." if start is not None else f"Tightness scores start in {HISTORY_START[:4]}. This view ends before that.")
    dates, lines, gaps = [f"{d:%Y-%m-%d}" for d in scores.index], [], []
    for p, r in scores.columns:
        lines.append({"product": p, "region": r, "scores": [None if v != v else round(v) for v in scores[p, r].round(9).tolist()]})
        share = np.round((100 * shares[p, r]).round(9).to_numpy()).astype(int)
        edges = [0, *(np.flatnonzero(np.diff(share)) + 1).tolist(), len(share)]
        gaps += [{"product": p, "region": r, "start": dates[a], "end": dates[b - 1], "coverage": int(share[a])} for a, b in zip(edges, edges[1:]) if share[a] < 100]
    return {"dates": dates, "tracks": lines, "gaps": gaps}


def _num(x) -> float | None:
    return None if x is None or pd.isna(x) else float(x)


def _upper(text: str) -> str:
    return text[:1].upper() + text[1:]


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]
