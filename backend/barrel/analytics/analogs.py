"""When have we seen this market before?

Each week is a row of features, every one a comparison with the five years before it. So a
row does not depend on later data. That includes the weather: the 1991 to 2020 normal of
``connectors/weather`` would let a week in 2015 know the winters up to 2020, and that made
the test below look better than it was. The engine measures how far today is from every
earlier week, keeps the closest ones, and shows what followed.

Distance
    *Mahalanobis* (default) allows for features that move together, so one story told by two
    measures counts once. The covariance is shrunk towards a simple one (Ledoit and Wolf,
    2004), because a few hundred overlapping weeks cannot pin it down. *Euclidean* treats the
    standardised features as separate and equal.

Rules that keep it honest
    * Only weeks more than 26 weeks before the query can match.
    * Chosen weeks are at least 13 weeks apart, so one episode cannot fill the list.
    * Prices are measured from the day the report came out, not from the week it describes.
    * What followed the matches is always shown beside what followed all earlier weeks.
    * ``train_signals.py`` replays the method through history. The result is shown as it is.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pandas as pd

from ..core.calendar import release_for, season_week
from ..core.taxonomy import CORE_PRODUCTS, PRODUCTS, REGIONS
from ..store.repo import Repo
from . import signal_features as F
from .seasonality import Spec

HORIZONS: tuple[int, ...] = (1, 2, 4, 8)
EMBARGO_WEEKS, SPACING_WEEKS = 26, 13
PAIR_STEP, PAIR_WEEKS = 4, 16           # ordinary pairs come from every fourth week and lie at least this far apart
MIN_CANDIDATES = 156                    # three years of weeks to choose from
DATA_START = pd.Timestamp("2008-01-04")
FIRST_WEEK = DATA_START + pd.Timedelta(weeks=MIN_CANDIDATES + EMBARGO_WEEKS)     # the first one with enough earlier weeks to search
LIMIT = 5.0
MISSING = 0.15                          # share of the features a week may lack: more than one missing feature is too many to judge
#: Regions that import almost none of the product, so imports tell weeks apart by noise alone.
NO_IMPORTS = {("JET", "P2"), ("JET", "P3"), ("JET", "P4"), ("DISTILLATE", "P3"), ("GASOLINE", "P4")}

METHOD = (
    "Every week is described by z-scores against the five years before it: stocks, stock change, supply, imports, outflow, refinery utilization and prices. Time of year counts too. "
    "BARREL ranks earlier weeks by their distance from the chosen week and keeps the closest ones, at least 13 weeks apart. The latest 26 weeks cannot match.")
LIMITATIONS = [
    "Analogs are history, not a forecast. A close match does not mean the same thing follows.",
    "A few matches are a small sample. Look at the spread of what followed, not only the middle.",
    "Prices also depend on things these features do not see, such as crude supply news and other regions.",
    "EIA publishes movements between regions monthly, about two months late. They enter only through the weekly implied net outflow.",
    "Futures prices from EIA stop in April 2024, so the shape of the forward curve is not a feature.",
]
#: The public edition has no prices, so it compares weeks without them. The test ran with them.
PUBLIC_METHOD = METHOD.replace(", refinery utilization and prices.", " and refinery utilization.")
PUBLIC_LIMIT = ("This public edition has no spot prices, so it compares weeks without them and cannot say what prices did afterwards. The full edition also compares the price and a price spread, "
                "and the test results come from there.")
WEATHER_METHOD = " Distillate also uses heating degree days over four weeks, less the average of the same weeks in the five years before."
WEATHER_LIMIT = ("The weather record turned colder in the West in 2020 and everywhere in 2022, without an explanation. BARREL does not correct this feature for it. "
                 "So in the five years after each break, the weather looks slightly colder than it was.")


@dataclass(frozen=True)
class Price:
    key: str
    label: str
    versus: str                         # other leg of the spread
    spread: str


_GASOLINE, _ULSD = "GASOLINE_CONV", "ULSD"


def price_of(product: str, region: str) -> Price:
    """The spot price and the spread that best match a region. EIA has spot prices for New York Harbor, the Gulf Coast and Los Angeles only."""
    if product == "CRUDE":
        return Price("price_spot.WTI.Cushing, OK", "WTI at Cushing", "price_spot.BRENT.Europe", "WTI less Brent")
    if product == "JET":
        return Price("price_spot.JET.USGC", "Gulf Coast jet fuel", "price_spot.WTI.Cushing, OK", "Gulf Coast jet fuel less WTI")
    name = "conventional gasoline" if product == "GASOLINE" else "ULSD"
    code = _GASOLINE if product == "GASOLINE" else _ULSD
    if region == "P1":
        return Price(f"price_spot.{code}.NYH", f"New York Harbor {name}", f"price_spot.{code}.USGC", f"New York Harbor less Gulf Coast {name}")
    if region == "P5":
        local = ("RBOB", "Los Angeles RBOB") if product == "GASOLINE" else ("ULSD_CARB", "Los Angeles CARB diesel")
        return Price(f"price_spot.{local[0]}.LA", local[1], f"price_spot.{code}.USGC", f"{local[1]} less Gulf Coast {name}")
    return Price(f"price_spot.{code}.USGC", f"Gulf Coast {name}", "price_spot.WTI.Cushing, OK", f"Gulf Coast {name} less WTI")


def _dollars_per_barrel(repo: Repo, freq: str, key: str) -> pd.Series:
    info = repo.info(f"{freq}.{key}")
    s = repo.get(f"{freq}.{key}", start="2002-01-01")
    return s * 42.0 if info is not None and info.unit == "$/gal" else s


# ---------------------------------------------------------------------------
# Features and outcomes
# ---------------------------------------------------------------------------
LABELS: dict[str, tuple[str, str]] = {
    "stocks": ("Inventories against normal", "MMbbl"), "momentum": ("Four-week stock change", "MMbbl"), "supply": ("Supply, four-week average", "kb/d"),
    "imports": ("Imports, four-week average", "kb/d"), "outflow": ("Outflow, four-week average", "kb/d"), "exports": ("Exports, four-week average", "kb/d"),
    "utilization": ("Refinery utilization, four-week average", "%"), "price": ("Price change over four weeks", "%"), "spread": ("Price spread", "$/bbl"),
    "weather": ("Heating degree days against the last five years, four weeks", "degree days"), "season_sin": ("Time of year", ""), "season_cos": ("Time of year", ""),
}


def check(product: str, region: str) -> None:
    """Refuse a market without the weekly flows that a comparison needs."""
    if product not in CORE_PRODUCTS or region not in F.FULL_REGIONS:
        raise ValueError(f"No analogs for {F.product_name(product)} in {F.place(region)}. "
                         "They cover gasoline, distillate, jet fuel and crude, for the United States and each PADD.")


def features(repo: Repo, product: str, region: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(z-scores, raw values) for every week since 2008. Weeks are rows."""
    check(product, region)

    def build() -> tuple[pd.DataFrame, pd.DataFrame]:
        d = F.lines(repo, product, region)
        four = d.drop(columns="stocks").rolling(4, min_periods=4).mean()
        raw = pd.DataFrame({"stocks": d["stocks"], "momentum": d["stocks"].diff(4), "supply": four["supply"], "imports": four["imports"], "outflow": four["outflow"]})
        if "exports" in four:
            raw["exports"] = four["exports"]
        raw["utilization"] = four["utilization"]
        if (product, region) in NO_IMPORTS:
            raw = raw.drop(columns="imports")
        if repo.edition != "public":
            p = price_of(product, region)
            price, other = (_dollars_per_barrel(repo, "W", k).reindex(raw.index) for k in (p.key, p.versus))
            raw["price"], raw["spread"] = 100 * (price / price.shift(4) - 1), price - other
        z = F.SeasonalPanel(raw, Spec(), start=DATA_START).robust()["z"].clip(-LIMIT, LIMIT)
        # The forecasts of US distillate use East Coast weather. Here that gave no better matches: METHODOLOGY.md, "Weather".
        weather = _weather(repo, region, z.index) if product == "DISTILLATE" else None
        if weather is not None:
            z["weather"], raw["weather"] = weather[0], weather[1]
        angle = 2 * np.pi * (season_week(z.index) - 1) / 52
        z["season_sin"], z["season_cos"] = np.sin(angle) * np.sqrt(2), np.cos(angle) * np.sqrt(2)
        return z, raw.reindex(z.index)

    return F.cached(repo, ("analog features", product, region), build)


def first_week(repo: Repo, product: str, region: str) -> pd.Timestamp:
    """The first week that has an earlier one to be compared with. Gasoline by PADD starts years after the rest: EIA began those weekly figures in 2010, and a normal needs three years of them."""
    z = features(repo, product, region)[0]
    whole = np.flatnonzero(np.isnan(z.to_numpy(dtype=float)).mean(axis=1) <= MISSING)
    return max(FIRST_WEEK, z.index[0] + pd.Timedelta(weeks=int(whole[0]) + EMBARGO_WEEKS + 1)) if len(whole) else FIRST_WEEK


def _weather(repo: Repo, region: str, index: pd.DatetimeIndex) -> tuple[pd.Series, pd.Series] | None:
    """Heating degree days over four weeks, less the average of the same weeks in the five years before, if the weather tables have been built.

    The table's own normal is not used here, because it knows later years (see ``connectors/weather``).
    """
    has = getattr(repo.store, "has", None)
    if has is None or not has("degree_days", repo.version):
        return None
    t = repo.table("degree_days", freq=["W"], basis=["observed"])
    t = t[(t["freq"] == "W") & (t["region"] == region) & (t["basis"] == "observed") & t["complete"]]
    if repo.as_of is not None:
        t = t[pd.to_datetime(t["known_at"], utc=True) <= pd.Timestamp(repo.as_of).tz_convert("UTC")]
    s = pd.Series(t["hdd"].to_numpy(dtype=float), index=pd.DatetimeIndex(t["period"])).sort_index()
    s = s.asfreq("7D")                                        # a missing week must not join two distant ones
    if s.count() < 260:
        return None
    four = s.rolling(4, min_periods=4).sum().to_frame("hdd")
    raw = (four["hdd"] - F.SeasonalPanel(four, Spec()).average()["hdd"]).reindex(index)
    spread = raw.expanding(min_periods=104).std()             # earlier weeks only
    return (raw / spread).clip(-LIMIT, LIMIT), raw


def outcomes(repo: Repo, product: str, region: str) -> dict[str, pd.DataFrame]:
    """What happened after each week, by horizon. Missing where it has not happened yet.

    ``stocks`` is the change in inventories against normal, in percent of normal.
    ``price`` is the percent change in the spot price from the day the report came out.
    ``spread`` is the change in the spread, in dollars per barrel, from the same day.
    """

    def build() -> dict[str, pd.DataFrame]:
        z, raw = features(repo, product, region)
        stocks = F.lines(repo, product, region)[["stocks"]]
        average = F.SeasonalPanel(stocks, Spec(), start=DATA_START).average()["stocks"]
        gap = 100 * (stocks["stocks"].reindex(average.index) / average - 1)
        out = {"stocks": pd.DataFrame({h: gap.shift(-h) - gap for h in HORIZONS})}
        if repo.edition == "public":
            return out
        p = price_of(product, region)
        price, other = _dollars_per_barrel(repo, "D", p.key), _dollars_per_barrel(repo, "D", p.versus)
        spread = (price - other).dropna()
        days = pd.DatetimeIndex([pd.Timestamp(release_for("W", w.date()).at.date()) for w in average.index])
        moves, widths = {}, {}
        for h in HORIZONS:
            later = days + pd.Timedelta(weeks=h)
            moves[h] = 100 * (_price_on(price, later, positive=True) / _price_on(price, days, positive=True) - 1)
            widths[h] = _price_on(spread, later) - _price_on(spread, days)
        out["price"], out["spread"] = pd.DataFrame(moves, index=average.index), pd.DataFrame(widths, index=average.index)
        return out

    return F.cached(repo, ("analog outcomes", product, region), build)


def _price_on(s: pd.Series, days: pd.DatetimeIndex, positive: bool = False) -> np.ndarray:
    """The price on each day, or the first one within the next four days. Missing if there is none.

    ``positive`` drops prices at or below zero, such as WTI on 20 April 2020: a percent change from them means nothing.
    """
    if s.empty:
        return np.full(len(days), np.nan)
    at = np.searchsorted(s.index.to_numpy(), days.to_numpy())
    ok = at < len(s)
    safe = np.minimum(at, len(s) - 1)
    ok &= (s.index.to_numpy()[safe] - days.to_numpy()) <= np.timedelta64(4, "D")
    values = s.to_numpy()[safe]
    return np.where(ok & (values > 0) if positive else ok, values, np.nan)


# ---------------------------------------------------------------------------
# Distance
# ---------------------------------------------------------------------------
def shrunk_covariance(x: np.ndarray) -> tuple[np.ndarray, float]:
    """Ledoit-Wolf covariance and how far it was shrunk (0 none, 1 fully)."""
    x = x - x.mean(axis=0)
    n, p = x.shape
    sample = x.T @ x / n
    target = np.trace(sample) / p * np.eye(p)
    distance = np.sum((sample - target) ** 2)
    noise = (np.sum((x**2).T @ (x**2)) / n - np.sum(sample**2)) / n
    shrink = float(min(max(noise / distance, 0.0), 1.0)) if distance > 0 else 1.0
    return (1 - shrink) * sample + shrink * target, shrink


@dataclass
class Space:
    """Standardised features and the matrix that turns differences into distances."""

    center: np.ndarray
    scale: np.ndarray
    whiten: np.ndarray                  # distance is the length of ``difference @ whiten``
    precision: np.ndarray
    shrink: float

    @classmethod
    def fit(cls, history: np.ndarray, metric: str) -> "Space":
        """Learn from earlier weeks only. Every fourth week is used, because neighbouring weeks overlap."""
        thin = history[::4]
        weeks = np.maximum((~np.isnan(thin)).sum(axis=0), 1)  # a measure that starts later can be empty here
        center = np.nansum(thin, axis=0) / weeks
        scale = np.sqrt(np.nansum((thin - center) ** 2, axis=0) / weeks)
        scale = np.where(scale > 1e-9, scale, 1.0)
        z = np.nan_to_num((thin - center) / scale)
        if metric == "euclidean":
            eye = np.eye(z.shape[1])
            return cls(center, scale, eye, eye, 0.0)
        covariance, shrink = shrunk_covariance(z)
        precision = np.linalg.inv(covariance)
        return cls(center, scale, np.linalg.cholesky(precision), precision, shrink)

    def place(self, x: np.ndarray) -> np.ndarray:
        """Coordinates in which plain distance is the chosen distance. A missing feature counts as average."""
        return np.nan_to_num((x - self.center) / self.scale) @ self.whiten


def choose(distance: np.ndarray, count: int, spacing: int = SPACING_WEEKS) -> list[int]:
    """The closest rows, each at least ``spacing`` weeks from every other one chosen."""
    chosen: list[int] = []
    for i in np.argsort(distance, kind="stable"):
        if np.isfinite(distance[i]) and all(abs(int(i) - j) >= spacing for j in chosen):
            chosen.append(int(i))
            if len(chosen) == count:
                break
    return chosen


def matches(z: np.ndarray, query: int, count: int, metric: str) -> tuple[list[int], np.ndarray, Space]:
    """(rows chosen, distance of every candidate, the space used). Candidates end 26 weeks before the query."""
    last = query - EMBARGO_WEEKS                              # rows are consecutive weeks; this one is excluded
    history = z[:max(last, 0)]
    if len(history) < MIN_CANDIDATES:
        raise LookupError("There are fewer than three years of earlier weeks to compare with.")
    space = Space.fit(history, metric)
    points = space.place(history)
    distance = np.sqrt(np.sum((points - space.place(z[query][None, :])) ** 2, axis=1))
    distance[np.isnan(history).mean(axis=1) > MISSING] = np.nan
    return choose(distance, count), distance, space


# ---------------------------------------------------------------------------
# Answer for the screen
# ---------------------------------------------------------------------------
def explain(repo: Repo, product: str, region: str, at: str | pd.Timestamp | None = None, count: int = 10, metric: str = "mahalanobis") -> dict:
    """The closest earlier weeks to one date, how they compare and what followed."""
    if metric not in {"mahalanobis", "euclidean"}:
        raise ValueError("The distance must be mahalanobis or euclidean.")
    z, raw = features(repo, product, region)
    if at is not None:
        z = z.loc[: pd.Timestamp(at)]
    if z.empty:
        raise LookupError(f"Analogs start in {DATA_START.year}. " + (f"There is no data on or before {F.day(pd.Timestamp(at))}." if at is not None else "This view ends before that."))
    values, when = z.to_numpy(dtype=float), z.index[-1]
    rows, distance, space = matches(values, len(z) - 1, count, metric)
    after = outcomes(repo, product, region)
    pool = np.arange(len(distance))
    typical = _pair_distances(space, values[: len(distance)])
    best = _closest_ever(space, values)
    columns = [c for c in z if not c.startswith("season_")]
    p = price_of(product, region)
    found = []
    for rank, i in enumerate(rows, start=1):
        week = z.index[i]
        found.append({
            "rank": rank, "week": f"{week:%Y-%m-%d}", "distance": float(distance[i]), "similarity": 100 * float(np.mean(typical > distance[i])),
            "features": [{"id": c, "z": _num(z[c].iloc[i]), "value": _num(raw.at[week, c])} for c in columns],
            "outcomes": {name: [_num(after[name].at[week, h]) for h in HORIZONS] for name in after},
        })
    summary, words = [], {"stocks": ("Change in stocks against normal", "% of normal"), "price": (f"{p.label}, from the day the report came out", "%"),
                      "spread": (f"{p.spread}, from the day the report came out", "$/bbl")}
    for name in after:
        table = after[name].iloc[pool]
        for h in HORIZONS:
            chosen, everything = table[h].iloc[rows].dropna().to_numpy(), table[h].dropna().to_numpy()
            summary.append({"measure": name, "label": words[name][0], "unit": words[name][1], "weeks": h, "analogs": _spread(chosen), "all_weeks": _spread(everything)})
    nearest = float(distance[rows[0]]) if rows else float("nan")
    quality = 100 * float(np.mean(best >= nearest)) if len(best) else None
    word = "an ordinary" if quality is None or 25 <= quality <= 75 else "a close" if quality > 75 else "a weak"
    title = f"{PRODUCTS[product].short}, {REGIONS[region].short}"
    public, report = repo.edition == "public", tests() or {}
    test = [t for t in validation(product, region) if t["measure"] in after]
    place = "National" if region == "US" else REGIONS[region].short
    return {
        "product": product, "region": region, "title": title, "at": f"{when:%Y-%m-%d}", "metric": metric, "candidates": int(np.isfinite(distance).sum()),
        "first_week": f"{z.index[0]:%Y-%m-%d}", "last_week": f"{z.index[len(distance) - 1]:%Y-%m-%d}", "shrinkage": 100 * space.shrink if metric == "mahalanobis" else None,
        "headline": f"{place} {F.product_name(product)} most resembles the week ending {F.day(z.index[rows[0]])}. That is {word} match by past standards." if rows else "No earlier week is comparable.",
        "match_quality": quality, "features": [{"id": c, "label": LABELS[c][0], "unit": LABELS[c][1], "z": _num(z[c].iloc[-1]), "value": _num(raw.at[when, c])} for c in columns],
        "price_label": p.label, "spread_label": p.spread, "horizons": list(HORIZONS), "analogs": found, "summary": summary, "validation": test,
        "verdict": verdict(test) + F.hindsight(repo, test[0]["tested_to"] if test else None), "overall": [x for x in report.get("summary", []) if x["measure"] in after], "tested_to": test[0]["tested_to"] if test else None, "test_note": _test_note(report, count, metric),
        "method": (PUBLIC_METHOD if public else METHOD) + (WEATHER_METHOD if "weather" in columns else ""),
        "limitations": [*([PUBLIC_LIMIT, *LIMITATIONS[:2], LIMITATIONS[3]] if public else LIMITATIONS), *([WEATHER_LIMIT] if "weather" in columns else [])],
    }


def _test_note(report: dict, count: int, metric: str) -> str:
    if not report:
        return f"Run {F.COMMAND} to test the method."
    used, markets = report["settings"], len(report["markets"])
    text = (f"The test replayed the method every second week in {markets} markets, with {used['analogs']} analogs and only what was known at the time. "
            f"A result counts as better or worse only if it holds after allowing for all {sum(len(m) for m in report['markets'].values())} tests.")
    return text if (count, metric) == (used["analogs"], used["metric"]) else f"{text} You chose other settings, so the test does not cover this exact list."


def _pair_distances(space: Space, history: np.ndarray) -> np.ndarray:
    """Distances between ordinary pairs of earlier weeks at least 16 weeks apart. They give a distance its meaning."""
    points = space.place(history[::PAIR_STEP])
    gap = np.sqrt(np.maximum(np.sum(points**2, axis=1)[:, None] + np.sum(points**2, axis=1)[None, :] - 2 * points @ points.T, 0))
    return gap[np.triu_indices(len(points), k=PAIR_WEEKS // PAIR_STEP)]


def _closest_ever(space: Space, z: np.ndarray) -> np.ndarray:
    """For every fourth earlier week, how close its own best match was. Tells a good match from a poor one."""
    points = space.place(z)
    out = []
    for i in range(EMBARGO_WEEKS + MIN_CANDIDATES, len(points) - 1, 4):
        earlier = points[: i - EMBARGO_WEEKS]
        out.append(np.sqrt(np.min(np.sum((earlier - points[i]) ** 2, axis=1))))
    return np.array(out)


def _spread(x: np.ndarray) -> dict:
    if not len(x):
        return {"count": 0, "median": None, "low": None, "high": None, "up_share": None}
    return {"count": int(len(x)), "median": float(np.median(x)), "low": float(np.percentile(x, 10)), "high": float(np.percentile(x, 90)), "up_share": 100 * float(np.mean(x > 0))}


@lru_cache(maxsize=2)
def _tests(path: str, stamp: float) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def tests() -> dict | None:
    path = F.model_dir() / "analogs_test.json"
    return _tests(str(path), path.stat().st_mtime) if path.exists() else None


def validation(product: str, region: str) -> list[dict]:
    """Walk-forward results for one market, or an empty list before training."""
    t = tests()
    return t["markets"].get(f"{product}.{region}", []) if t else []


NAMES = {"stocks": "stocks against normal", "price": "the spot price", "spread": "the price spread"}


def verdict(rows: list[dict]) -> str:
    """The test result in plain words. First the range of outcomes, then the single best guess."""
    if not rows:
        return "The walk-forward test has not been run yet, so there is no evidence that analogs help."
    better, worse, beat, lost = (_where(rows, column, result) for column in ("result", "rule_result") for result in ("better", "worse"))
    tested = {r["measure"] for r in rows}                   # the public edition has no test of prices
    same = [label for measure, label in NAMES.items() if measure in tested and not any(r["result"] != "no clear difference" for r in rows if r["measure"] == measure)]
    text = "We replayed the method through history. "
    if better:
        text += f"What followed the analogs was a better guide than the record of all earlier weeks for {_join(better)}. "
    if worse:
        text += f"It was a worse guide for {_join(worse)}. "
    if same:
        text += f"{'It' if better or worse else 'What followed the analogs'} was no better a guide {'' if better or worse else 'than the record of all earlier weeks '}for {_join(same, 'or')}. "
    simple = f"a simple rule: stocks drift back to normal{' and prices stay where they are' if tested & {'price', 'spread'} else ''}"
    text += f"As a single best guess, the middle analog beat {simple}, but only for {_join(beat)}." if beat else f"As a single best guess, the middle analog never clearly beat {simple}."
    return text + (f" The simple rule was clearly better for {_join(lost)}." if lost else "")


def _where(rows: list[dict], column: str, result: str) -> list[str]:
    """Which outcomes had this result, and how far ahead."""
    out = []
    for measure, label in NAMES.items():
        weeks = [r["weeks"] for r in rows if r["measure"] == measure and r[column] == result]
        if weeks:
            out.append(f"{label} {_weeks(weeks)} ahead")
    return out


def _weeks(items: list[int]) -> str:
    return f"{_join([str(i) for i in items])} {'week' if items == [1] else 'weeks'}"


def _join(items: list[str], word: str = "and") -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + f" {word} " + items[-1]


def _num(x) -> float | None:
    return None if x is None or pd.isna(x) else float(x)
