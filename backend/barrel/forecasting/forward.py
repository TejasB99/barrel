"""The monthly forward balance: every line for the US and each PADD, six months ahead.

EIA's monthly figures come out two months late, so the forecast starts with months that are
already over. It has four steps.

1. **Months the weekly report has covered.** Average the weekly figures over the days of the
   month, then add the usual gap between the weekly and the monthly survey (the average of the
   last 12 months). These months are ESTIMATED. Later months are FORECAST.
2. **Later months, and lines with no weekly figure.** Each line follows one simple pattern,
   such as its five-year average for the month plus half of the recent gap. Errors from 2015
   to 2021 decide which pattern each line uses, and which of the three plain ``RULES`` it has
   to beat. Where that rule has done better than the pattern since 2022, the live forecast uses
   the rule and says so. A past date shows the pattern chosen first, because the switch was not
   known then.
3. **Stocks.** For the next 12 weeks, use the weekly stock forecasts. After that, the gap to the
   five-year average carries on or fades slowly. Where a plain rule has done better than this
   path in months 4 to 6 since 2022, it takes over in those months: a third in month 4, two
   thirds in month 5 and all of it in month 6. In 2015 to 2021 this missed by less than a change
   at once for 23 of the 24 stock series, and stocks do not jump from one month to the next.
4. **Make it add up.** First make the regions' stocks sum to the United States. Then move the
   flows by the least amount, so that supply minus disposition equals the stock change in
   every region, net receipts sum to zero and the regions sum to the United States. A line
   that has been hard to forecast moves more than one that has not. Stocks lead because they
   have been the most accurate part: letting the flows push them made them worse in trials.

``forecast_at`` does steps 1 to 3 for one moment and ``reconcile`` does step 4. The backtest in
``forward_train.py`` and the live forecast both use them, so they cannot drift apart.

A blank month counts as zero barrels here, because EIA's balance closes without it. The one
exception is a line that EIA has only lately shown on its own (``NEW_LINES``). The Strategic
Petroleum Reserve is held at its last weekly level: its moves are policy decisions, and BARREL
does not forecast those.
"""

from __future__ import annotations

import zlib
from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..analytics import balances as B
from ..core.calendar import EASTERN
from ..store.repo import Repo
from . import validation as V
from . import weekly as W
from .features import FeatureBuilder, _nanmean, _release_times, _stock_key
from .registry import Bundle, Registry
from .targets import FORECAST_PRODUCTS, FORECAST_REGIONS, HORIZONS, find_target

AHEAD = 6
#: Months, counted from the month of the latest weekly report. EIA has normally published the first one already.
LEADS = np.arange(-3, AHEAD + 1)
FIRST_MONTH = pd.Timestamp("1993-01-31")
GAP_MONTHS = 12                                     # window for the usual gap between the weekly and the monthly survey
LAST_WEEK = 46                                      # weeks ahead needed to reach the end of the last month
WEEKS_IN_MONTH = 365.25 / 12 / 7
ERRORS = 60                                         # past forecasts behind the weights and the bands: five years
MIN_ERRORS = 24
FADES = (1.0, 0.95, 0.9, 0.8)                       # share of the stock gap that is left after another month
STOCK_RULE_FROM = 4                                 # first month in which a plain rule can take over closing stocks. The weekly forecasts carry the months before
RULE_SHARE = np.clip((LEADS - STOCK_RULE_FROM + 1) / (AHEAD - STOCK_RULE_FROM + 1), 0.0, 1.0)      # how much of the rule each month holds
EXTRA = ("stock_change", "stocks_end", "stocks_commercial")
RESERVE = np.array([r in {"US", "P3"} for r in FORECAST_REGIONS], dtype=float)      # every reserve site is on the Gulf Coast

#: Weekly lines that hold only part of the monthly line. EIA's weekly supply adjustment is for finished gasoline, without the blending
#: components. When it filled the months already over, the US line missed by 28% more since 2022 than its monthly pattern did, and demand by 5% more.
PARTIAL_WEEKLY = {("GASOLINE", "adjustments")}

#: Lines that EIA shows on their own only from this month on. Until then another line held their barrels: the supply adjustment held the crude
#: transfers. So the months before are unknown and not zero, and no forecast made before EIA published the line counts in the test.
NEW_LINES = {("CRUDE", "transfers"): pd.Timestamp("2022-01-31")}

#: How a line can move beyond the weekly data.
PATTERNS: dict[str, str] = {
    "recent": "The average of the last three months.",
    "last_year": "The same month last year.",
    "average": "The five-year average for the month.",
    "average_gap": "The five-year average for the month, plus the gap to it over the last three months.",
    "average_half": "The five-year average for the month, plus half of the gap to it over the last three months.",
    "average_year": "The five-year average for the month, plus the gap to it over the last 12 months.",
    "average_mix": "The five-year average for the month, plus half of the three-month gap and half of the 12-month gap.",
    "last_year_gap": "The same month last year, plus the change from a year ago over the last three months.",
    "last_year_half": "The same month last year, plus half of the change from a year ago over the last three months.",
    "mix": "The average of three patterns: recent level, five-year average plus gap, and last year plus the change.",
    "last_value": "The latest month that EIA has published.",
}
CANDIDATES = len(PATTERNS) - 1                      # the last pattern is there only for a line that switches to a simple rule
#: What a trader could do with the monthly report alone. For stocks, all three start from the latest weekly level.
RULES: dict[str, str] = {"last_value": "Latest value", "last_year": "Same as last year", "average": "Five-year average"}


def rule_name(rule: str, item: str) -> str:
    """A plain rule in words. For stocks the last one is the latest level plus the average change, and not the average itself."""
    return "Five-year average change" if rule == "average" and item in EXTRA else RULES[rule]


#: The same rules for closing stocks, as the end of a sentence.
STOCK_RULES: dict[str, str] = {"last_value": "stocks stay at their latest weekly level", "last_year": "stocks move from their latest weekly level as they did last year",
                               "average": "stocks move from their latest weekly level by the average change of the last five years"}

SWITCHED = " This simple rule has done better since 2022 than the pattern BARREL chose on 2015 to 2021, so BARREL uses it now. The accuracy shown is for the pattern it replaced."

METHOD = (
    "EIA's monthly balance comes out two months late. For months that are already over, BARREL uses the weekly reports and adds the usual gap between the two surveys. "
    "Some lines have no weekly figure, such as regional demand. A pattern from earlier months fills those. "
    "After that, each line follows the pattern that did best from 2015 to 2021. Each line also has a plain rule to beat, such as the same month last year: the one that did best in those years. "
    "If that rule has done better since 2022, BARREL uses it and says so. "
    "Stocks come from the weekly stock forecasts for 12 weeks, "
    "and then their gap to the five-year average carries on or fades. Where a plain rule has done better in months 4 to 6 since 2022, it takes over closing stocks there, step by step. "
    "Last, BARREL moves the lines by the least amount that makes everything add up: "
    "each region balances, movements between regions cancel out, and the regions sum to the United States. Lines that are hard to forecast move most.")
LIMITATIONS = (
    "The ranges come from past errors of the same kind of forecast. They describe each line on its own, so they do not add up across lines.",
    "The Strategic Petroleum Reserve is held at its latest weekly level. BARREL does not forecast policy decisions.",
    "The forecast does not know about planned refinery work, new pipelines or changes in trade policy.",
    "The tests use EIA's revised figures, because the original releases are not available.",
    "A month that EIA left blank counts as zero barrels in the forecast, because the published balance closes without it.",
)


def hardest_rule(tested) -> tuple[str, float]:
    """The plain rule with the smallest average miss in one row of the metrics table, and that miss.

    The column ``rule`` has the one that looked best from 2015 to 2021. Since then another rule can have
    done better, and a line that loses to it must not claim to beat the best simple rule.
    """
    misses = {name: miss for name in RULES if pd.notna(miss := getattr(tested, f"mae_{name}"))}
    best = min(misses, key=misses.get, default=tested.rule)
    return best, misses.get(best, tested.mae_rule)


def can_be_negative(product: str, line: str) -> bool:
    """Net flows can go below zero. So can gasoline production, because blending components used are taken off."""
    return line in {"net_receipts", "adjustments", "transfers", "stock_change"} or (product, line) == ("GASOLINE", "refinery_production")


# ---------------------------------------------------------------------------
# History on one calendar
# ---------------------------------------------------------------------------
class Panel:
    """Monthly and weekly history for one product. Arrays run over region, line and time, with regions in ``FORECAST_REGIONS`` order."""

    def __init__(self, repo: Repo, product: str, fb: FeatureBuilder):
        self.product, self.weeks, self.releases = product, fb.weeks, fb.releases
        self.rows = B.MONTHLY[product]
        self.lines = [r.id for r in self.rows]
        stocks = [B.stock_series(repo, product, r, "M") for r in FORECAST_REGIONS]
        last = stocks[0].index[-1]
        self.months = pd.date_range(FIRST_MONTH, last + pd.offsets.MonthEnd(15), freq="ME")
        self.last = int(self.months.get_loc(last))
        self.days = self.months.days_in_month.to_numpy(dtype=float)

        def reported(region: str, freq: str, index: pd.DatetimeIndex) -> np.ndarray:
            """The lines of a balance as EIA reports them, with the definitions of the workbook. A whole balance also has the figures that follow from them, and takes several times as long."""
            rows = {r.id: r for r in (B.MONTHLY if freq == "M" else B.WEEKLY_US if region == "US" else B.WEEKLY_PADD)[product]}
            rows.pop("net_receipts" if region == "US" else "", None)                             # zero by definition for the whole country
            pick = lambda line: rows.get("commercial_imports" if line == "imports" else "") or rows.get(line)
            return np.stack([B._line(repo, row, region, freq, index)[0] if (row := pick(line)) else np.full(len(index), np.nan) for line in self.lines])

        self.x = np.stack([reported(r, "M", self.months) for r in FORECAST_REGIONS])
        known = self.x[..., : self.last + 1]
        self.x[..., : self.last + 1] = np.nan_to_num(known)
        self.new = {self.lines.index(line): int(self.months.searchsorted(first)) for (p, line), first in NEW_LINES.items() if p == product}      # line -> its first month
        for line, first in self.new.items():
            self.x[:, line, :first] = np.nan
        parts = ("GASOLINE_FIN", "GASOLINE_BC") if product == "GASOLINE" else (product,)
        self.change = np.stack([sum(repo.series("M", "stock_change", p, r).reindex(self.months).to_numpy(dtype=float) for p in parts) for r in FORECAST_REGIONS])
        self.close = np.stack([s.reindex(self.months).to_numpy(dtype=float) for s in stocks])
        self.w = np.stack([reported(r, "W", self.weeks) for r in FORECAST_REGIONS])
        self.w[:, [(product, line) in PARTIAL_WEEKLY for line in self.lines]] = np.nan

        # Days that each week shares with each month. A week covers the seven days up to its Friday.
        self.share = np.zeros((len(self.weeks), len(self.months)), dtype="float32")
        covered, total = np.zeros(self.x.shape), np.zeros(self.x.shape)
        have, filled = np.isfinite(self.w), np.nan_to_num(self.w)
        end = _month_position(self.weeks)
        in_end = np.minimum(self.weeks.day.to_numpy(), 7)
        for at, days in ((end, in_end), (end - 1, 7 - in_end)):
            ok = np.flatnonzero((at >= 0) & (at < len(self.months)))
            self.share[ok, at[ok]] = days[ok]
            for place in np.ndindex(self.w.shape[:2]):
                covered[place] += np.bincount(at[ok], weights=days[ok] * have[place][ok], minlength=len(self.months))
                total[place] += np.bincount(at[ok], weights=days[ok] * filled[place][ok], minlength=len(self.months))
        self.survey_gap = self.x - np.where(covered > self.days - 0.5, total / np.maximum(covered, 1), np.nan)

        # Same month in the five years before.
        back = np.stack([_shift(self.x, 12 * y) for y in range(1, 6)], axis=-1)
        self.average = np.where(np.isfinite(back).all(axis=-1), back.mean(axis=-1), np.nan)
        self.year_ago = back[..., 0]

        # Stocks: weekly level, what is normal in the weeks ahead, and what happened a year earlier.
        keys = [_stock_key(product, r) for r in FORECAST_REGIONS]
        self.stock = np.stack([fb.grid(k) for k in keys])
        earlier = [[fb._earlier(k, fb.grid(k), h) for h in range(LAST_WEEK + 1)] for k in keys]
        self.normal = np.stack([[_nanmean(e) for e in per] for per in earlier])                  # [region, weeks ahead, week]
        self.stock_year_ago = np.stack([[e[:, 0] for e in per] for per in earlier])
        self.reserve = fb.grid("W.stocks_spr.CRUDE.US") if product == "CRUDE" else np.zeros(len(self.weeks))
        reserve_month = repo.get("M.stocks_spr.CRUDE.US").reindex(self.months).to_numpy() if product == "CRUDE" else np.zeros(len(self.months))
        self.commercial = self.close - RESERVE[:, None] * reserve_month
        self.at = ((self.months - self.weeks[0]).days / 7).to_numpy()                            # month ends, counted in weeks
        seen = self.at <= len(self.weeks) - 1
        self.stock_gap = np.where(seen, self.commercial - self.between(self.stock, np.where(seen, self.at, 0.0)), np.nan)

    @staticmethod
    def between(values: np.ndarray, at: np.ndarray) -> np.ndarray:
        """Straight line between weekly points. ``at`` counts weeks along the last axis."""
        lo = np.floor(at).astype(int)
        hi = np.minimum(lo + 1, values.shape[-1] - 1)
        return values[..., lo] + (values[..., hi] - values[..., lo]) * (at - lo)

    def origin(self, week: int) -> tuple[int, int]:
        """The latest monthly report that was out when this weekly report came out, and the month it came out in."""
        released = _release_times("M", self.months)
        at = self.releases[week]
        last = min(int(np.searchsorted(released.asi8, at.value, side="right")) - 1, self.last)
        return last, int(_month_position(pd.DatetimeIndex([at.tz_convert(EASTERN).tz_localize(None)]))[0])


def fingerprints(p: Panel, month: pd.Timestamp, week: pd.Timestamp) -> dict[str, str]:
    """A short code for each line of each region, from its monthly figures up to ``month`` and its weekly ones up to ``week``. It changes when EIA revises one of them."""
    seen, then = np.asarray(p.months <= month), np.asarray(p.weeks <= week)
    code = lambda *series: f"{zlib.crc32(b''.join((np.nan_to_num(np.round(s, 4), nan=-9e9) + 0.0).tobytes() for s in series)):08x}"        # the sum turns -0 into 0
    out = {f"{region}.{line}": code(p.x[r, k][seen], p.w[r, k][then]) for r, region in enumerate(FORECAST_REGIONS) for k, line in enumerate(p.lines)}
    return out | {f"{region}.stocks_end": code(p.close[r][seen], p.stock[r][then]) for r, region in enumerate(FORECAST_REGIONS)}


def revised_lines(repo: Repo, card: dict, fb: FeatureBuilder | None = None) -> tuple[int, int]:
    """Lines of the balance in which EIA has changed a figure that the training knew, and the number of lines. Both are 0 if the card does not name its figures."""
    known = card.get("figures", {})
    if not known:
        return 0, 0
    fb, month, week = fb or FeatureBuilder(repo), pd.Timestamp(card["last_month"]), pd.Timestamp(card["trained_through"])
    now = {product: fingerprints(Panel(repo, product, fb), month, week) for product in known}
    return sum(now[product].get(line) != was for product, lines in known.items() for line, was in lines.items()), sum(map(len, known.values()))


def _month_position(dates: pd.DatetimeIndex) -> np.ndarray:
    return (dates.year.to_numpy() - FIRST_MONTH.year) * 12 + dates.month.to_numpy() - FIRST_MONTH.month


def _shift(a: np.ndarray, n: int) -> np.ndarray:
    return np.concatenate([np.full((*a.shape[:-1], n), np.nan), a[..., :-n]], axis=-1)


# ---------------------------------------------------------------------------
# Steps 1 to 3: what each line would do on its own
# ---------------------------------------------------------------------------
@dataclass
class Raw:
    """Forecasts before balancing. The last axis is ``LEADS``. Months that are already published are NaN."""

    patterns: np.ndarray            # [pattern, region, line, lead], kb/d
    rules: np.ndarray               # [rule, region, line, lead], kb/d
    stocks: np.ndarray              # [fade, region, lead], total stocks at month end, MMbbl
    stock_rules: np.ndarray         # [rule, region, lead]
    reserve: np.ndarray             # [lead], reserve at month end, MMbbl
    covered: np.ndarray             # [lead], share of the month's days covered by weekly reports
    idle: np.ndarray                # [region, line], True where EIA has reported no barrels for a year


def forecast_at(p: Panel, week: int, last: int, month: int, stock_forecasts: np.ndarray) -> Raw:
    """Every pattern for every line, using only what was public with the weekly report of ``week``.

    ``last`` is the latest published month and ``month`` the month of the report, both as
    positions in ``p.months``. ``stock_forecasts`` holds the weekly model forecasts by region
    and horizon, with NaN where there is none.
    """
    ahead = month + LEADS
    # Months since the last monthly report, from the weekly figures.
    bridge = np.arange(last + 1, month + 1)
    share = p.share[: week + 1, bridge]
    use = np.flatnonzero(share.any(axis=1)) if len(bridge) else np.array([], dtype=int)
    share = share[use]
    covered = share.sum(axis=0) / p.days[bridge]
    with np.errstate(invalid="ignore", divide="ignore"):
        average = np.tensordot(p.w[..., use], share, axes=(2, 0)) / share.sum(axis=0)
    gaps = p.survey_gap[..., last - GAP_MONTHS + 1: last + 1]
    estimate = average + _mean_known(gaps, GAP_MONTHS // 2)[..., None]                  # [region, line, bridge month]
    weekly = np.isfinite(estimate[..., covered > 0]).all(axis=-1) if (covered > 0).any() else np.zeros(p.x.shape[:2], dtype=bool)

    # The last 24 known or estimated months, and how far they are from normal and from a year ago.
    window = np.arange(last - 23, month + 1)
    recent = np.concatenate([p.x[..., last - 23: last + 1], np.where(weekly[..., None], estimate, np.nan)], axis=-1)
    off_average, off_year = recent - p.average[..., window], recent - p.year_ago[..., window]
    newest = 23 + int(np.sum(covered >= 0.5))                                           # position of the newest month that counts, with weekly data

    def tail(a: np.ndarray, n: int) -> np.ndarray:
        with_weekly, without = a[..., newest - n + 1: newest + 1].mean(axis=-1), a[..., 24 - n: 24].mean(axis=-1)
        return np.where(weekly, with_weekly, without)[..., None]

    level, gap3, gap12, year3 = tail(recent, 3), tail(off_average, 3), tail(off_average, 12), tail(off_year, 3)
    normal, year_ago = p.average[..., ahead], p.year_ago[..., ahead]
    flat = np.broadcast_to(level, normal.shape)
    patterns = np.stack([flat, year_ago, normal, normal + gap3, normal + gap3 / 2, normal + gap12, normal + (gap3 + gap12) / 2,
                         year_ago + year3, year_ago + year3 / 2, (flat + normal + gap3 + year_ago + year3) / 3, np.broadcast_to(p.x[..., last][..., None], normal.shape)])
    # Weekly figures decide the part of a month they cover.
    for k, m in enumerate(bridge):
        j = m - month - LEADS[0]
        if 0 <= j < len(LEADS):
            mixed = covered[k] * estimate[..., k] + (1 - covered[k]) * patterns[..., j]
            patterns[..., j] = np.where(weekly & (covered[k] > 0), mixed, patterns[..., j])
    idle = np.abs(np.nan_to_num(p.x[..., last - 11: last + 1])).max(axis=-1) < 1.0      # nothing for a year: assume it stays that way
    rules = np.stack([np.broadcast_to(p.x[..., last][..., None], normal.shape), year_ago, normal])
    for line in p.new:                                                                  # too few years for some patterns yet: its latest month stands in for them
        for a in (patterns, rules):
            a[:, :, line] = np.where(np.isfinite(a[:, :, line]), a[:, :, line], p.x[:, line, last][:, None])
    patterns[:, idle] = 0.0

    # Stocks at each month end.
    steps = np.arange(LAST_WEEK + 1)
    usual, now = p.normal[..., week], p.stock[:, week]
    gap = np.column_stack([now - usual[:, 0], stock_forecasts - usual[:, list(HORIZONS)]])
    for j in range(1, gap.shape[1]):
        gap[:, j] = np.where(np.isnan(gap[:, j]), gap[:, j - 1], gap[:, j])             # no forecast: the gap stays as it was
    path = np.stack([np.interp(steps, (0, *HORIZONS), g) for g in gap])
    beyond = np.maximum(steps - HORIZONS[-1], 0) / WEEKS_IN_MONTH
    paths = np.stack([usual + path * fade**beyond for fade in FADES])
    keep = np.broadcast_to(now[:, None], usual.shape)
    rule_paths = np.stack([keep, keep + p.stock_year_ago[..., week] - p.stock_year_ago[:, :1, week], usual + (now - usual[:, 0])[:, None]])
    survey = usual_survey_gap(p, last)
    at = p.at[ahead]
    seen = at <= week
    reserve = np.where(seen, p.between(p.reserve, np.where(seen, at, 0.0)), p.reserve[week])

    def month_ends(path: np.ndarray) -> np.ndarray:
        actual = p.between(p.stock, np.where(seen, at, 0.0))
        future = p.between(path, np.where(seen, 0.0, at - week))
        return np.where(seen, actual, future) + survey[:, None] + RESERVE[:, None] * reserve

    out = Raw(patterns, rules, month_ends(paths), month_ends(rule_paths), reserve, np.zeros(len(LEADS)), idle)
    for k, m in enumerate(bridge):
        if 0 <= m - month - LEADS[0] < len(LEADS):
            out.covered[m - month - LEADS[0]] = covered[k]
    published = ahead <= last
    for a in (out.patterns, out.rules, out.stocks, out.stock_rules):
        a[..., published] = np.nan
    return out


def usual_survey_gap(p: Panel, last: int) -> np.ndarray:
    """How far month-end stocks in the monthly survey stood above the weekly ones, on average over the last year. By region, MMbbl."""
    return _mean_known(p.stock_gap[:, last - GAP_MONTHS + 1: last + 1], GAP_MONTHS // 2)


def _mean_known(a: np.ndarray, needed: int) -> np.ndarray:
    count = np.isfinite(a).sum(axis=-1)
    return np.where(count >= needed, np.nansum(a, axis=-1) / np.maximum(count, 1), np.nan)


def before_balancing(p: Panel, raw: Raw, choice: np.ndarray, fade: int, last: int, month: int, stock_rule: np.ndarray | None = None) -> np.ndarray:
    """The chosen patterns and the stock path, by region, item and lead. Items are the lines and then ``EXTRA``.

    ``stock_rule`` names a rule that takes over closing stocks from month ``STOCK_RULE_FROM``, as a position in ``RULES`` for each region, or -1 for none.
    """
    lines = np.take_along_axis(raw.patterns, choice[None, ..., None], axis=0)[0]
    stocks = raw.stocks[fade].copy()
    for r in () if stock_rule is None else np.flatnonzero(stock_rule >= 0):
        stocks[r] += RULE_SHARE * (raw.stock_rules[stock_rule[r], r] - stocks[r])
    return np.concatenate([lines, np.stack([to_change(p, stocks, last, month), stocks, stocks - RESERVE[:, None] * raw.reserve], axis=1)], axis=1)


def to_change(p: Panel, stocks: np.ndarray, last: int, month: int) -> np.ndarray:
    """Month-end stocks as a daily change, starting from the last published level."""
    ahead = month + LEADS
    before = np.concatenate([np.full((*stocks.shape[:-1], 1), np.nan), stocks[..., :-1]], axis=-1)
    before = np.where(ahead == last + 1, p.close[:, last][:, None], before)
    return (stocks - before) * 1000 / p.days[ahead]


# ---------------------------------------------------------------------------
# Step 4: make it add up
# ---------------------------------------------------------------------------
def constraints(rows: list[B.Row]) -> np.ndarray:
    """The rules a balance must obey, one in each row. Columns run over the regions, and within a region over the lines.

    The first five rows add up to the stock change of each PADD. All other rows add up to
    zero. The US balance is not listed because the others imply it.
    """
    n, regions = len(rows), len(FORECAST_REGIONS)
    receipts = [r.id for r in rows].index("net_receipts")
    out = []
    for r in range(1, regions):
        row = np.zeros((regions, n))
        row[r] = [line.sign for line in rows]
        out.append(row)
    row = np.zeros((regions, n))
    row[1:, receipts] = 1
    out.append(row)
    for line in range(n):
        if line != receipts:
            row = np.zeros((regions, n))
            row[0, line], row[1:, line] = 1, -1
            out.append(row)
    return np.stack(out).reshape(len(out), -1)


def reconcile(x: np.ndarray, variance: np.ndarray, rules: np.ndarray, totals: np.ndarray, signed: np.ndarray | None = None) -> np.ndarray:
    """The smallest change to ``x`` that makes every rule add up to its total.

    "Smallest" is the sum of squared changes, each divided by the line's error variance. A
    line that cannot be negative (``signed`` is False) is held at zero if the first answer
    would push it below.
    """
    x, weight = x.astype(float).copy(), variance.astype(float).copy()
    signed = np.ones(len(x), dtype=bool) if signed is None else signed
    for _ in range(8):
        weighted = rules * weight
        answer = x - weighted.T @ (np.linalg.pinv(weighted @ rules.T, hermitian=True) @ (rules @ x - totals))
        below = ~signed & (answer < -1e-6) & (weight > 0)
        if not below.any():
            break
        x[below], weight[below] = 0.0, 0.0
    return answer


@dataclass
class Past:
    """Errors of earlier forecasts (forecast minus outcome). They weight the lines and set the bands."""

    month: np.ndarray               # month of each forecast, as a position in Panel.months
    late: np.ndarray                # True for forecasts from the end of a month, False for the middle
    raw: np.ndarray                 # [forecast, region, item, lead] before balancing
    final: np.ndarray               # after balancing

    def known(self, errors: np.ndarray, late: bool, last: int, j: int) -> np.ndarray:
        """The newest errors at one lead whose outcomes were public when ``last`` was the latest month."""
        return errors[(self.late == late) & (self.month + LEADS[j] <= last)][-ERRORS:, ..., j]

    def variance(self, late: bool, last: int, level: np.ndarray) -> np.ndarray:
        """Average squared error by region, item and lead. With too few errors, assume a miss of 5% of the level."""
        out = np.empty_like(level)
        for j in range(len(LEADS)):
            e = self.known(self.raw, late, last, j).astype(float)
            enough = np.isfinite(e).sum(axis=0) >= MIN_ERRORS
            guess = (1 + 0.05 * np.abs(np.nan_to_num(level[..., j]))) ** 2
            out[..., j] = np.where(enough, np.nansum(e**2, axis=0) / np.maximum(np.isfinite(e).sum(axis=0), 1), guess)
        return np.maximum(out, 1e-4)

    def radius(self, late: bool, last: int, level: float) -> np.ndarray:
        """Half-width of the band by region, item and lead: the share ``level`` of past errors were smaller."""
        out = np.full((*self.final.shape[1:3], len(LEADS)), np.nan)
        for j in range(len(LEADS)):
            e = np.sort(np.abs(self.known(self.final, late, last, j).astype(float)), axis=0)
            n = np.isfinite(e).sum(axis=0)
            rank = np.minimum(np.ceil((n + 1) * level).astype(int), n) - 1
            picked = np.take_along_axis(e, np.maximum(rank, 0)[None], axis=0)[0] if len(e) else np.nan
            out[..., j] = np.where(n >= MIN_ERRORS, picked, np.nan)
        return out


def balanced(p: Panel, raw: Raw, before: np.ndarray, past: Past, late: bool, last: int, month: int) -> np.ndarray:
    """The forecast after balancing, in the same shape as ``before``."""
    n, change, total = len(p.rows), len(p.rows), len(p.rows) + 1                              # rows of the lines, the stock change and closing stocks
    variance = past.variance(late, last, before)
    variance[:, :n][raw.idle] = 0.0                                                            # a line with no barrels stays at zero
    rules, regions_add_up = constraints(p.rows), np.array([[1.0, -1, -1, -1, -1, -1]])
    signed = np.array([[can_be_negative(p.product, line) for line in p.lines]] * len(FORECAST_REGIONS)).ravel()
    leads = np.flatnonzero(month + LEADS > last)
    after = np.full_like(before, np.nan)
    for j in leads:
        after[:, total, j] = reconcile(before[:, total, j], variance[:, total, j], regions_add_up, np.zeros(1))
    after[:, change] = to_change(p, after[:, total], last, month)
    after[0, change] = after[1:, change].sum(axis=0)
    volume = np.nancumsum(after[:, change] * p.days[month + LEADS] / 1000, axis=1)
    after[:, total] = np.where(month + LEADS > last, p.close[:, last][:, None] + volume, np.nan)    # EIA rounds each region, so start from its own figure
    after[:, total + 1] = after[:, total] - RESERVE[:, None] * raw.reserve
    for j in leads:
        totals = np.r_[after[1:, change, j], np.zeros(len(rules) - len(FORECAST_REGIONS) + 1)]
        after[:, :n, j] = reconcile(before[:, :n, j].ravel(), variance[:, :n, j].ravel(), rules, totals, signed).reshape(-1, n)
    return after


def is_late(released: pd.Timestamp) -> bool:
    """Forecasts are compared with earlier ones from the same part of the month."""
    return released.tz_convert(EASTERN).day >= 23


# ---------------------------------------------------------------------------
# The forecast for one dataset or point in time
# ---------------------------------------------------------------------------
@dataclass
class Forward:
    """A balanced forecast for one product. Arrays run over region, item and month, where items are the lines and then ``EXTRA``."""

    product: str
    rows: list[B.Row]
    origin: pd.Timestamp                    # last week covered by the weekly report
    made_at: pd.Timestamp                   # when the newest report behind it came out
    last_month: pd.Timestamp                # last month published by EIA
    live: bool                              # False for a past date: no line has switched to a simple rule yet
    months: pd.DatetimeIndex
    leads: np.ndarray
    covered: np.ndarray                     # share of each month covered by weekly reports
    before: np.ndarray                      # before balancing
    value: np.ndarray
    low: dict[float, np.ndarray]
    high: dict[float, np.ndarray]
    patterns: np.ndarray                    # pattern of each region and line
    switched: np.ndarray                    # True where a simple rule took over because it has done better since 2022
    stock_rule: np.ndarray                  # for each region, the rule that takes over closing stocks from month ``STOCK_RULE_FROM`` as a position in ``RULES``, or -1
    step: np.ndarray                        # what those rules change on average in their months, by region and item, kb/d and MMbbl
    idle: np.ndarray                        # True for a region and line with no barrels in the last year
    checks: dict[str, float]                # largest gap left in each rule, kb/d
    bundle: Bundle
    survey_gap: np.ndarray                  # by region: how far the monthly survey has stood above the weekly one, MMbbl

    @property
    def items(self) -> list[str]:
        return [*(r.id for r in self.rows), *EXTRA]

    def series(self, region: str, item: str, of: np.ndarray | None = None) -> np.ndarray:
        return (self.value if of is None else of)[FORECAST_REGIONS.index(region), self.items.index(item)]

    def row(self, region: str, id: str) -> np.ndarray:
        """Any row of the balance on screen: a line, a stock, or a figure that follows from them."""
        if id in self.items:
            return self.series(region, id)
        if id in {"total_supply", "total_disposition"}:
            sign = 1 if id == "total_supply" else -1
            return sum((self.series(region, r.id) for r in self.rows if r.sign == sign), np.zeros(len(self.months)))
        if id == "stocks_begin":
            return self.series(region, "stocks_end") - self.series(region, "stock_change") * self.months.days_in_month.to_numpy() / 1000
        if id == "net_imports":
            return self.series(region, "imports") - self.series(region, "exports")
        if id == "days_supply":
            stocks, use = self.days_of_supply
            return 1000 * self.series(region, stocks) / np.where((x := self.series(region, use)) > 0, x, np.nan)
        raise LookupError(f"The forward balance has no row called {id}.")

    @property
    def days_of_supply(self) -> tuple[str, str]:
        """The stocks that days of supply counts, and the line that uses them up. The same as in the workbook."""
        return "stocks_commercial" if self.product == "CRUDE" else "stocks_end", B.cover_demand(self.product)

    @property
    def over(self) -> list[bool]:
        """True for each month that weekly reports cover in full. EIA has not published it yet, so the figures are estimates and no longer forecasts."""
        return [bool(lead < 0 and covered > 0.999) for lead, covered in zip(self.leads, self.covered)]

    def uses_rule(self, region: str, id: str, lead: int | None = None) -> bool:
        """True if a plain rule took over this line, because it has done better since 2022. Closing stocks change to it only from month ``STOCK_RULE_FROM``."""
        ids, r = [r.id for r in self.rows], FORECAST_REGIONS.index(region)
        if id in {"stocks_end", "stocks_commercial"}:
            return bool(self.stock_rule[r] >= 0) and (lead is None or lead >= STOCK_RULE_FROM)
        return id in ids and bool(self.switched[r, ids.index(id)])

    @property
    def rule_month(self) -> pd.Timestamp:
        """The first month in which a plain rule can set closing stocks."""
        return self.months[list(self.leads).index(STOCK_RULE_FROM)]

    def _stock_rule(self, region: str) -> str:
        """Which rule took over closing stocks, from when, and which lines take the difference between the old path and the rule."""
        r = FORECAST_REGIONS.index(region)
        if self.stock_rule[r] < 0:
            return ""
        text = (f" From {self.rule_month:%B %Y}, a simple rule takes over step by step, and in {self.months[-1]:%B} it decides alone: {list(STOCK_RULES.values())[self.stock_rule[r]]}. "
                f"It was the best simple rule from 2015 to 2021, and in months {STOCK_RULE_FROM} to {AHEAD} it has done better since 2022 than BARREL's own path. The accuracy shown is for that path.")
        change, flows = float(self.step[r, len(self.rows)]), self.step[r, : len(self.rows)]
        if abs(change) < 0.5:
            return text
        most = int(np.argmax(np.abs(flows)))
        size = lambda x: f"{'+' if x > 0 else '−'}{W.size(abs(x), 'kb/d')}"
        return f"{text} The difference goes into the stock changes of those months ({size(change)} on average). To keep the balance closed, the other lines move with it, and {self.rows[most].label.lower()} takes most ({size(flows[most])})."

    def how(self, region: str, id: str) -> str | None:
        """How a row moves beyond the weekly data. None for figures that only follow from other rows."""
        if id in {"stocks_end", "stocks_commercial"}:
            fade, gap = self.bundle.card["stock_gap_kept_each_month"][self.product], self.survey_gap[FORECAST_REGIONS.index(region)]
            # Without this, a reader who compares the month with the weekly forecasts finds two figures and no reason.
            survey = f", {'plus' if gap > 0 else 'minus'} {W.size(abs(gap), 'MMbbl')}: the monthly survey stood that far {'above' if gap > 0 else 'below'} the weekly one on average over the last {GAP_MONTHS} months" if abs(gap) >= 0.005 else ""
            return f"The weekly stock forecasts for 12 weeks, with the usual path of the season between them{survey}. After that, " + (
                "the gap to the five-year average stays as it is." if fade == 1 else f"{100 * fade:.0f}% of the gap to the five-year average is left after each month.") + self._stock_rule(region)
        ids, first = [r.id for r in self.rows], NEW_LINES.get((self.product, id))
        if id not in ids:
            return None
        text = list(PATTERNS.values())[self.patterns[FORECAST_REGIONS.index(region), ids.index(id)]] + (SWITCHED if self.uses_rule(region, id) else "")
        return text if first is None else f"{text} EIA has shown this line on its own only since {first:%B %Y}. So no earlier years could decide its pattern, and its test starts with the forecasts made after that."


def forward_balance(repo: Repo, product: str, registry: Registry | None = None, weekly: Registry | None = None, fb: FeatureBuilder | None = None) -> Forward:
    """The forward balance that belongs to this dataset or point in time."""
    if product not in FORECAST_PRODUCTS:
        raise LookupError(f"BARREL has no forward balance for {product}. Choose from {', '.join(FORECAST_PRODUCTS)}.")
    bundle = (registry or Registry("forward")).current("balance")
    fb = fb or FeatureBuilder(repo)
    p = Panel(repo, product, fb)
    week = len(p.weeks) - 1
    last, month = p.last, p.origin(week)[1]                     # a monthly report that came out after the weekly one counts too
    known = {r: W.levels(repo, find_target("stocks", product, r), weekly or Registry("weekly"), fb) for r in FORECAST_REGIONS}
    forecasts = np.array([[known[r].get(h, np.nan) for h in HORIZONS] for r in FORECAST_REGIONS])
    raw = forecast_at(p, week, last, month, forecasts)
    stored = bundle.params(product)                             # all products together take 8 MB, so the registry does not keep them
    version = "live" if p.weeks[week] >= pd.Timestamp(bundle.card["trained_through"]) else "tested"
    choice, no_rule = stored[f"{version}_choice"], np.full(len(FORECAST_REGIONS), -1)
    stock_rule = stored.get(f"{version}_stock_rule", no_rule)                   # models from before a rule could take over closing stocks have none
    past = Past(stored["month"], stored["late"], stored[f"{version}_raw"], stored[f"{version}_final"])
    late = is_late(p.releases[week])
    make = lambda rule: balanced(p, raw, before_balancing(p, raw, choice, int(stored["fade"]), last, month, rule), past, late, last, month)
    before, after = before_balancing(p, raw, choice, int(stored["fade"]), last, month, stock_rule), make(stock_rule)
    step = (after - make(no_rule))[..., RULE_SHARE > 0].mean(axis=-1) if (stock_rule >= 0).any() else np.zeros(after.shape[:2])
    ahead = month + LEADS
    use = ahead > last
    low, high = {}, {}
    floor = np.array([-np.inf if can_be_negative(product, n) else 0.0 for n in (*p.lines, *EXTRA)])[None, :, None]
    for level in V.LEVELS:
        radius = past.radius(late, last, level)
        low[level], high[level] = np.maximum(after - radius, floor)[..., use], (after + radius)[..., use]
    return Forward(product, p.rows, p.weeks[week], max(p.releases[week], _release_times("M", p.months[[last]])[0]), p.months[last], version == "live", p.months[ahead[use]], LEADS[use], raw.covered[use], before[..., use], after[..., use],
                   low, high, choice, choice != stored["tested_choice"], stock_rule, step, raw.idle, _checks(p, after[..., use], last), bundle, usual_survey_gap(p, last))


def _checks(p: Panel, value: np.ndarray, last: int) -> dict[str, float]:
    """The largest gap left after balancing, measured from the numbers shown and not from the solver."""
    signs, n = np.array([r.sign for r in p.rows]), len(p.rows)
    lines, change = value[:, :n], value[:, n]
    receipts = p.lines.index("net_receipts")
    others = [i for i in range(n + 1) if i != receipts]
    return {
        "balance": float(np.abs(np.einsum("rlm,l->rm", lines, signs) - change).max()),
        "net_receipts": float(np.abs(lines[1:, receipts].sum(axis=0)).max()),
        "regions": float(np.abs(value[0, others] - value[1:][:, others].sum(axis=0)).max()),
    }
