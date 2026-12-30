"""Write MODEL_VALIDATION.md from the stored model cards and test results, so its figures never drift from them.

    ./.venv/Scripts/python.exe -X utf8 tools/build_validation_doc.py

Every training runs it at its end. It trains nothing. It reads ``data/models`` and the live dataset, judges
each model by the checks that the document states, and builds every sentence about a result from the
numbers. A model that is missing is reported as "Not trained on this computer".

    --models FOLDER    read the models in another folder
    --out FILE         write to another file

Do not edit the document by hand.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from barrel.analytics import analogs, anomalies, regimes  # noqa: E402
from barrel.analytics import fairvalue as FV  # noqa: E402
from barrel.config import get_settings  # noqa: E402
from barrel.core import taxonomy as tax  # noqa: E402
from barrel.forecasting import forward as F  # noqa: E402
from barrel.forecasting import models as M  # noqa: E402
from barrel.forecasting import monitoring as Q  # noqa: E402
from barrel.forecasting import nowcast as N  # noqa: E402
from barrel.forecasting import validation as V  # noqa: E402
from barrel.forecasting import weekly as W  # noqa: E402
from barrel.forecasting.features import FEATURES, WEEK, FeatureBuilder, _release_times  # noqa: E402
from barrel.forecasting.ledger import PROSPECTIVE, Ledger, accuracy  # noqa: E402
from barrel.forecasting.registry import Bundle, Registry  # noqa: E402
from barrel.forecasting.targets import HORIZONS, MEASURES  # noqa: E402
from barrel.store.curated import KEEP_VERSIONS, NoCuratedData  # noqa: E402
from barrel.store.repo import Repo, get_repo  # noqa: E402

MISSING = "Not trained on this computer"
#: The three checks behind a verdict: skill, skill against the rule that turned out best, and the share of gains that are clearly more than luck.
SKILL, HINDSIGHT, SHARE = 5.0, 2.0, 0.5
LUCK = 0.05
#: A monthly line that usually changes by less than this many kb/d is left out, because a percentage of so little says nothing.
SMALL = 2.0
REGIONS = ("US", *tax.PADDS)
FIRST, LAST = V.CHOOSE_YEARS[0], V.CHOOSE_YEARS[-1]
SINCE = V.TEST_START.year
SINCE_THE_TEST = ' "Since the test" means that BARREL changed to this rule afterwards. The figures in that row belong to the method that was tested.'

NOUNS = {"stocks": "closing stocks", "product_supplied": "product supplied", "production": "production", "imports": "imports", "exports": "exports",
         "refinery_inputs": "crude runs", "utilization": "refinery utilization"}
QUESTIONS = {
    "stocks": "Where will closing stocks stand?", "product_supplied": "How high will US implied demand be?", "production": "How much will refiners, blenders and US oil fields produce?",
    "imports": "How much will arrive from abroad?", "exports": "How much will leave the United States?", "refinery_inputs": "How much crude will refineries run?",
    "utilization": "How full will refineries run?"}
LINES = {
    "stocks_end": "Closing stocks", "stocks_commercial": "Closing stocks of crude without the reserve", "stock_change": "Stock change within one month", "refinery_production": "Refinery net production",
    "product_supplied": "Product supplied (implied demand)", "imports": "Imports", "exports": "Exports", "net_receipts": "Net domestic receipts", "refinery_inputs": "Crude runs",
    "field_production": "Crude field production", "adjustments": "Supply adjustment", "transfers": "Transfers to crude oil supply", "ethanol_blended": "Ethanol blended",
    "biofuel_production": "Biofuels plant net production"}
FLOWS = ("refinery_production", "product_supplied", "imports", "exports", "net_receipts", "refinery_inputs", "field_production")
TITLES = {"weekly": "Weekly forecasts", "monthly": "Monthly forward balance", "nowcast": "Nowcast of the next weekly report", "fairvalue": "Fair value of the New York to Gulf Coast ULSD spread",
          "regimes": "Market regimes", "analogs": "Historical analogs", "combinations": "Unusual combinations", "tightness": "Tightness score"}
COMMANDS = {"weekly": "./train.ps1 -Only forecasts", "forward": "./train.ps1 -Only forecasts", "nowcast": "./train.ps1 -Only nowcast", "fairvalue": "./train.ps1 -Only fairvalue", "signals": "./train.ps1 -Only signals"}

GUARDED = "Automated tests of the test design"
#: What each automated test checks. A test that no longer exists is left out, and the script says so.
GUARDS = [
    ("The inputs of a past forecast equal those built from public data alone", "test_forecasting_features.py", "test_features_match_those_built_from_public_data_alone"),
    ("A week whose outcome was already public is not tested", "test_forecasting_features.py", "test_outcome_is_blank_when_it_was_already_public"),
    ("The weather normal uses earlier years only", "test_forecasting_features.py", "test_weather_normals_use_earlier_years_only"),
    ("The weather normal follows a change at the source only as far as it could be known", "test_weather.py", "test_the_normal_of_the_time_uses_nothing_that_came_out_later"),
    ("Each yearly fit learns only from published outcomes", "test_forecasting_validation.py", "test_each_refit_trains_only_on_published_outcomes"),
    ("A range uses only errors that were already known", "test_forecasting_validation.py", "test_bands_use_only_errors_that_were_already_known"),
    ("The significance test separates skill from luck in made-up data", "test_forecasting_validation.py", "test_diebold_mariano_separates_skill_from_luck"),
    ("The correction for many comparisons gives the results of its authors' own example", "test_forecasting_validation.py", "test_a_long_table_of_tests_is_corrected_for_luck"),
    ("The monthly balance uses only what was public", "test_forecasting_forward.py", "test_forecast_uses_only_what_was_public"),
    ("Monthly balance: a rule takes over closing stocks only in the later months, and only where it won there", "test_forecasting_forward.py", "test_a_rule_takes_over_closing_stocks_only_where_it_won_the_later_months"),
    ("Nowcast: its inputs equal those built from public data alone", "test_nowcast.py", "test_inputs_match_those_built_from_public_data_alone"),
    ("Nowcast: a range uses only misses that were already known", "test_nowcast.py", "test_a_band_uses_only_misses_that_were_known"),
    ("Nowcast: the choice between models and simple rule follows from 2015 to 2021 alone", "test_nowcast.py", "test_the_method_was_chosen_on_2015_to_2021_alone"),
    ("Nowcast: new models leave an estimate that is already in the ledger alone", "test_nowcast.py", "test_new_models_start_with_the_report_after_the_one_in_the_ledger"),
    ("Fair value: inputs hold only what was public at the report", "test_fairvalue.py", "test_inputs_are_only_what_was_public_when_the_report_came_out"),
    ("Fair value: an estimate cannot see the four empty weeks or the future", "test_fairvalue.py", "test_an_estimate_cannot_see_the_gap_or_the_future"),
    ("Fair value: a range uses only errors that were already known", "test_fairvalue.py", "test_a_range_uses_published_errors_only"),
    ("Fair value: a range learns only from misses that were already known", "test_fairvalue.py", "test_a_range_learns_only_from_published_results"),
    ("Fair value: every kind of range is rated on the same weeks", "test_fairvalue.py", "test_every_kind_of_range_is_rated_on_the_same_weeks"),
    ("Regimes: a week is judged by a model that had not seen it", "test_regimes.py", "test_weeks_are_judged_by_a_model_that_had_not_seen_them"),
    ("Regimes: a probability never uses a later week", "test_regimes.py", "test_a_probability_never_uses_a_later_week"),
    ("Regimes: a market with an equally good second answer is not called stable", "test_regimes.py", "test_regimes_that_have_a_rival_are_not_called_stable"),
    ("Tightness: the readings beside the score use only what was public", "test_tightness_context.py", "test_a_reading_uses_only_what_was_public_that_week"),
    ("Analogs: a match never depends on later weeks", "test_analogs.py", "test_a_match_never_depends_on_later_weeks"),
    ("Analogs: the weather of a week knows no later year", "test_analogs.py", "test_the_weather_of_a_week_knows_no_later_year"),
    ("Unusual combinations: past scores stay the same when training adds a year", "test_anomalies.py", "test_past_scores_and_reasons_stay_the_same_when_training_adds_a_year"),
    ("Ledger: estimates made before and after a report never share an accuracy figure", "test_ledger.py", "test_accuracy_never_mixes_the_two_kinds"),
]


# ---------------------------------------------------------------------------
# Words and numbers
# ---------------------------------------------------------------------------
def table(head: list[str], rows: Iterable[list], text: int = 1) -> str:
    """A Markdown table. The first ``text`` columns hold words, the others numbers."""
    clean = [["" if c is None else str(c).replace("|", "\\|").replace("\n", " ") for c in r] for r in rows]
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * min(text, len(head)) + "---:|" * (len(head) - text), *("| " + " | ".join(r) + " |" for r in clean)]) + "\n"


def num(v: float | None, digits: int = 1) -> str:
    return "–" if v is None or not np.isfinite(v) else f"{round(v, digits) + 0.0:,.{digits}f}".replace("-", "−")


def pct(v: float | None, digits: int = 0) -> str:
    return "–" if v is None or not np.isfinite(v) else f"{num(v, digits)}%"


def size(v: float | None, unit: str) -> str:
    """A miss with sensible decimals and without its unit."""
    return num(v, 2 if unit in ("MMbbl", "%") else 0 if v is not None and abs(v) >= 10 else 1)


def day(t) -> str:
    t = pd.Timestamp(t)
    return f"{t.day} {t:%B %Y}"


def words(items: Iterable[str]) -> str:
    items = list(items)
    return "" if not items else items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def many(n: int, one: str, more: str | None = None) -> str:
    return f"{n:,} {one if n == 1 else more or one + 's'}"


def between(values: Iterable[float], show=pct) -> str:
    """For example "9% to 21%", or "9%" if all values look the same."""
    known = [v for v in values if np.isfinite(v)]
    low, high = show(min(known)), show(max(known))
    return low if low == high else f"{low} to {high}"


def whole(v: float) -> str:
    return num(v, 0)


def ahead(h: int) -> str:
    return f"{h} week{'' if h == 1 else 's'}"


def capital(text: str) -> str:
    return text[:1].upper() + text[1:]


def series(measure: str, product: str, region: str) -> str:
    """A short name, for example "East Coast distillate closing stocks"."""
    special = {("production", "CRUDE"): "crude field production", ("production", "GASOLINE"): "finished gasoline production", ("stocks", "CRUDE"): "commercial crude closing stocks"}
    plain = NOUNS[measure] if measure in ("refinery_inputs", "utilization") else f"{tax.PRODUCTS[product].short.lower()} {NOUNS[measure]}"
    return f"{tax.REGIONS[region].short} {special.get((measure, product), plain)}"


def market(product: str, region: str) -> str:
    return f"{tax.REGIONS[region].short} {tax.PRODUCTS[product].short.lower()}"


def anchor(title: str) -> str:
    return re.sub(r"[^a-z0-9 -]", "", title.lower()).replace(" ", "-")


def link(part: str) -> str:
    """A link to the section of one family of models. Section 1 explains the tests."""
    n = 2 + list(TITLES).index(part)
    return f"[section {n}](#{n}-{anchor(TITLES[part])})"


@cache
def explained(title: str) -> str:
    """A link to a section of METHODOLOGY.md. It is found by its title, because its number can change."""
    path = ROOT / "METHODOLOGY.md"
    for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else []:
        found = re.match(r"## (\d+)\. (.+)", line)
        if found and title.lower() in found[2].lower():
            return f"[METHODOLOGY.md, section {found[1]}](METHODOLOGY.md#{found[1]}-{anchor(found[2])})"
    return "`METHODOLOGY.md`"


def glance(question: str, rows: list[tuple[str, str]]) -> str:
    return table(["Question", question], [list(r) for r in rows], text=2)


# ---------------------------------------------------------------------------
# Measures of quality
# ---------------------------------------------------------------------------
def skill(error: pd.Series, other: pd.Series) -> float:
    """How much smaller the average miss is than another one, in percent. Every series counts the same, whatever its size."""
    ratio = (error / other).to_numpy(dtype=float)
    ratio = ratio[np.isfinite(ratio) & (ratio > 0)]
    return 100 * (1 - float(np.exp(np.log(ratio).mean()))) if len(ratio) else float("nan")


def adjusted(p: pd.Series) -> pd.Series:
    """p-values after the Benjamini-Hochberg correction for the number of comparisons."""
    known = p.dropna().sort_values()
    return (known * len(known) / np.arange(1, len(known) + 1))[::-1].cummin()[::-1].clip(upper=1).reindex(p.index)


def judge(gain: float, hindsight: float, clear: float | None) -> tuple[str, str]:
    """The verdict and its reason, by the three checks that the document states."""
    if gain >= SKILL and hindsight >= HINDSIGHT and (clear is None or clear >= SHARE):
        return "Use it", ""
    if gain >= SKILL or hindsight >= HINDSIGHT:
        return "Use with care", "the gain is small" if gain < SKILL else "another simple rule did about as well" if hindsight < HINDSIGHT else "for most series the gain could be luck"
    return "Context only", "it does not beat the best simple rule" if gain <= 0 else "it is hardly better than a simple rule"


def said(verdict: tuple[str, str], extra: str = "") -> str:
    return (f"**{verdict[0]}:** {verdict[1]}." if verdict[1] else f"**{verdict[0]}.**") + (f" {extra}" if extra else "")


def exact(gain: float, hindsight: float = np.nan) -> list[str]:
    """Skill, and skill against the rule that turned out best, in whole percent. Both get a decimal if rounding would lift one over the limit of its check."""
    lifted = any(np.isfinite(v) and round(v) >= limit > v for v, limit in ((gain, SKILL), (hindsight, HINDSIGHT)))
    return [pct(v, int(lifted)) for v in (gain, hindsight)]


def than(gain: float) -> str:
    """A skill in words: "9% smaller" or "1% larger" than the average miss of the rule."""
    return "about as large" if abs(gain) < 0.5 else f"{pct(abs(gain))} {'smaller' if gain > 0 else 'larger'}"


def fit(held: float) -> str:
    """What a measured share says about ranges that promise 80%."""
    return "too narrow" if held < 75 else "about right" if held <= 88 else "wider than they need to be"


# ---------------------------------------------------------------------------
# What each family of models adds to the document
# ---------------------------------------------------------------------------
@dataclass
class Part:
    title: str
    summary: list[list[str]] = field(default_factory=list)          # rows of the first table
    text: list[str] = field(default_factory=list)                   # its own section
    long: list[str] = field(default_factory=list)                   # long tables for the end
    versions: list[list[str]] = field(default_factory=list)
    brief: list[str] = field(default_factory=list)                  # the most important findings
    design: list[list[str]] = field(default_factory=list)           # which years did what
    facts: dict = field(default_factory=dict)                       # numbers that the section on testing quotes
    minutes: float | None = None                                    # how long the training took
    packages: bool | None = None                                    # whether its cards name the versions of the main packages
    coded: bool = False                                             # whether its cards name the version of the code

    def missing(self, question: str, reach: str, command: str, name: str | None = None) -> None:
        self.summary.append([name or self.title, question, reach, "–", "–", "–", MISSING])
        self.versions.append([name or self.title, MISSING, "–", "–", "–", f"Run `{command}`"])


@dataclass
class Live:
    """The dataset in use."""

    repo: Repo | None
    week: pd.Timestamp | None

    @property
    def version(self) -> str | None:
        return self.repo.version if self.repo else None

    def state(self, card: dict, through: str) -> str:
        """Whether a model still fits the code and the data."""
        if card.get("quick"):
            return "Quick version with weaker models. Train again without `-Quick`."
        if card.get("features") and card["features"] != list(FEATURES):
            return "The inputs have changed in the code. Train again."
        if self.week is None:
            return "There is no dataset to compare with"
        behind = (self.week - pd.Timestamp(through)).days // 7
        if behind > 0:
            return f"Trained {many(behind, 'week')} before the newest data"
        if card.get("data_fingerprint") and card["measure"] in MEASURES and W.fingerprint(self.repo, card["measure"]) != card["data_fingerprint"]:
            return "EIA has changed some figures since training"
        return "Up to date"


def names_code(card: dict) -> bool:
    """Whether a card says which version of the code made it."""
    return any("code" in key for key in card)


def forecast_rows(bundle: Bundle, average: str) -> pd.DataFrame:
    """One row for each series and horizon, with the test results of the method that was chosen before the test."""
    rows = []
    for e in bundle.card["models"]:
        t, c = e["test"], e["choose"]
        if not t.get("n") or not t.get("rule_mae"):
            continue
        rules = {e["rule"]: {"mae": t["rule_mae"]}} | e["against"]
        best = min(rules, key=lambda r: rules[r]["mae"])
        rows.append({
            "measure": bundle.card["measure"], "key": e["key"], "product": e["product"], "region": e["region"], "unit": e["unit"], "h": e["horizon"], "method": e["chosen"], "learned": e["chosen"] == average,
            "in_use": e["model"], "rule": e["rule"], "switched": e["switched"], "members": tuple(e["members"] or ()), "n": t["n"], "error": t["mae"], "rule_error": t["rule_mae"],
            "best": best, "best_error": rules[best]["mae"], "p": rules[e["rule"]].get("p_value"), "p_best": rules[best].get("p_value"), "direction": t["direction"], "bias": t["bias"],
            "held": t["cover80"], "held95": t["cover95"], "half": t["width80"] / 2 if t["width80"] else np.nan, "early_error": t.get("early_mae"),
            "earlier": c["mae"] / c["rule_mae"] if c.get("mae") and c.get("rule_mae") else np.nan})
    out = pd.DataFrame(rows)
    return out.astype({c: float for c in ("p", "p_best", "direction", "bias", "held", "held95", "half", "early_error", "earlier")}) if len(out) else out


def mark(f: pd.DataFrame) -> pd.DataFrame:
    """Add whether each gain or loss is clearly more than luck, after the correction for many comparisons."""
    f["p_adjusted"] = adjusted(f["p"].where(f["learned"]))
    f["better"], f["worse"] = f["learned"] & (f["error"] < f["rule_error"]), f["learned"] & (f["error"] > f["rule_error"])
    for side in ("better", "worse"):
        f[f"clearly_{side}"] = f[side] & (f["p_adjusted"] < LUCK)
    f["raw"] = f["better"] & (f["p"] < LUCK)
    return f


def judged(f: pd.DataFrame) -> tuple[tuple[str, str], float, float]:
    """Verdict, skill and skill against the rule that turned out best, for a set of forecasts."""
    gain, hindsight, models = skill(f["error"], f["rule_error"]), skill(f["error"], f["best_error"]), f[f["learned"]]
    return judge(gain, hindsight, float(models["clearly_better"].mean()) if len(models) else 0.0), gain, hindsight


# ---------------------------------------------------------------------------
# Weekly forecasts
# ---------------------------------------------------------------------------
def replay(bundle: Bundle, f: pd.DataFrame) -> tuple[pd.DataFrame, dict, pd.Series, list[dict]]:
    """Every stored walk-forward forecast again.

    Returns the results by year of origin, the misses in the test, p-values with about twice as many lags,
    and what the average of models did for the series that show a simple rule.
    """
    t = bundle.table("backtest", columns=["key", "horizon", "week", "actual", "scale", *sorted({"blend", *f["method"], *f["rule"]})])
    parts, made = t.astype({"key": str}).groupby(["key", "horizon"]), pd.DatetimeIndex(t["week"].unique())
    weeks = pd.DatetimeIndex(sorted({w for h in (0, *f["h"].unique()) for w in made + h * WEEK}))
    public = pd.Series(_release_times("W", weeks), index=weeks)
    years, misses, p, passed = [], {}, {}, {}
    for r in f.itertuples():
        x = parts.get_group((r.key, r.h))
        w, scale = pd.DatetimeIndex(x["week"]), x["scale"].to_numpy(dtype=float)
        own, rule = (((x[c] - x["actual"]) / x["scale"]).to_numpy(dtype=float) for c in (r.method, r.rule))
        half = V.walk_forward_radii(own, pd.DatetimeIndex(public.loc[w]), pd.DatetimeIndex(public.loc[w + r.h * WEEK]))[0.8]
        known = np.isfinite(own) & np.isfinite(half)
        by = pd.DataFrame({"year": w.year, "error": np.abs(own) * scale, "rule_error": np.abs(rule) * scale, "held": np.where(known, np.abs(own) <= half, np.nan), "half": np.where(known, half * scale, np.nan)})
        years.append(by.groupby("year", as_index=False).mean().assign(n=by.groupby("year")["error"].count().to_numpy(), measure=r.measure, key=r.key, h=r.h))
        late = np.asarray(w >= V.TEST_START)
        if r.in_use != "blend":
            models, early = ((x["blend"] - x["actual"]) / x["scale"]).to_numpy(dtype=float), np.asarray((w.year >= FIRST) & (w + r.h * WEEK <= V.CHOOSE_END))
            passed.setdefault(r.key, {"series": series(r.measure, r.product, r.region), "switched": r.switched, "rules": [], "tests": []})
            passed[r.key]["rules"].append(r.in_use), passed[r.key]["tests"].append(beside(models * scale, rule * scale, early, late, r.h))
        misses[r.key, r.h] = pd.Series(np.abs(own)[late], index=w[late]), pd.Series(np.abs(rule)[late], index=w[late])
        p[r.Index] = V.diebold_mariano((own * scale)[late], (rule * scale)[late], longer(r.h))[1] if r.learned else None
    return pd.concat(years, ignore_index=True), misses, pd.Series(p, dtype=float), list(passed.values())


def longer(h: int) -> int:
    """The horizon that makes the test look back over about twice as many weeks."""
    return max(2 * h, 5)


def beside(models: np.ndarray, rule: np.ndarray, early: np.ndarray, late: np.ndarray, h: int) -> dict:
    """The average of models against the rule that a series shows: error ratios before the test and in it, and the p-value of the test."""
    ratio = lambda rows: float(np.nanmean(np.abs(models[rows])) / np.nanmean(np.abs(rule[rows])))
    return {"before": ratio(early), "since": ratio(late), "p": V.diebold_mariano(models[late], rule[late], h)[1]}


def passed_over(rows: list[dict], name) -> str:
    """The series that show a simple rule, and how the average of models did against that rule."""
    gain = lambda tests, when: 100 * (1 - float(np.exp(np.mean([np.log(t[when]) for t in tests]))))
    clear = lambda tests: sum(t["since"] < 1 and t["p"] is not None and t["p"] < LUCK for t in tests)
    several = any(len(r["tests"]) > 1 for r in rows)
    return table(["Series", "Rule on show", f"Skill of the models, {FIRST} to {LAST}", f"Skill of the models since {SINCE}", f"Gain since {SINCE} with p < {LUCK:.2f}"], [
        [capital(r["series"]), capital(" or ".join(dict.fromkeys(map(name, r["rules"])))) + (", since the test" if r["switched"] else ""), pct(gain(r["tests"], "before"), 1), pct(gain(r["tests"], "since"), 1),
         f"at {clear(r['tests'])} of {len(r['tests'])} horizons" if several else "Yes" if clear(r["tests"]) else "No"] for r in rows], text=2)


def several_years(years: pd.DataFrame) -> dict[int, float]:
    """Skill at each horizon over several years. Each forecast counts once, as in the main table."""
    t = years.assign(error=years["error"] * years["n"], rule_error=years["rule_error"] * years["n"]).groupby(["h", "key"])[["error", "rule_error"]].sum()
    return {h: skill(x["error"], x["rule_error"]) for h, x in t.groupby("h")}


def regions_apart(bundle: Bundle, f: pd.DataFrame) -> pd.DataFrame:
    """How far the national stock forecast is from the sum of the five regional ones, and the average miss of both. ``earlier`` is the ratio of the misses before the test."""
    t = bundle.table("backtest", columns=["key", "horizon", "week", "actual", *sorted(set(f["in_use"]))])
    parts, rows = t.astype({"key": str}).groupby(["key", "horizon"]), []
    for (product, h), x in f.groupby(["product", "h"], sort=False):
        if set(x["region"]) != {"US", *tax.PADDS}:
            continue
        level = {r.region: parts.get_group((r.key, r.h)).set_index("week") for r in x.itertuples()}
        forecast = {r.region: level[r.region][r.in_use] for r in x.itertuples()}
        actual, total = level["US"]["actual"], sum(forecast[p] for p in tax.PADDS)
        known, w = actual.notna() & total.notna() & forecast["US"].notna(), actual.index
        miss = lambda a, b, rows_: float((a - b).abs()[known & rows_].mean())
        late, early = w >= V.TEST_START, (w.year >= FIRST) & (w + h * WEEK <= V.CHOOSE_END)
        rows.append({"product": product, "h": h, "gap": miss(total, forecast["US"], late), "own": miss(forecast["US"], actual, late), "total": miss(total, actual, late),
                     "earlier": miss(total, actual, early) / miss(forecast["US"], actual, early)})
    return pd.DataFrame(rows, columns=["product", "h", "gap", "own", "total", "earlier"])


def together(f: pd.DataFrame, misses: dict) -> dict[tuple[str, int], float | None]:
    """One test for each measure and horizon, on the average miss of all its series in each week. Related series then count once."""
    out = {}
    for (measure, h), part in f.groupby(["measure", "h"], sort=False):
        own, rule = (pd.concat([misses[k, h][i] for k in part["key"]], axis=1).mean(axis=1).to_numpy() for i in (0, 1))
        change, p = V.diebold_mariano(own, rule, h)
        out[measure, h] = p if change is not None and change < 0 else None
    return out


def single_models(bundle: Bundle, f: pd.DataFrame) -> tuple[dict[str, float], pd.Series]:
    """Skill of every kind of model on its own over all series and horizons, and where SARIMAX beat the average of three."""
    m = bundle.table("metrics", columns=["key", "horizon", "period", "model", "mae"])
    wide = m[m["period"] == "test"].astype({"key": str, "model": str}).pivot(index=["key", "horizon"], columns="model", values="mae")
    wide = wide.loc[[(r.key, r.h) for r in f.itertuples()]]
    rule = pd.Series([wide.at[(r.key, r.h), r.rule] for r in f.itertuples()], index=wide.index)
    some = wide[wide["sarimax"].notna()] if "sarimax" in wide else wide.iloc[:0]
    return {name: skill(wide[name], rule) for name in wide.columns if wide[name].notna().mean() >= 0.9}, some["sarimax"] < some["blend"] if len(some) else pd.Series(dtype=bool)


def instead(f: pd.DataFrame, average: str) -> str:
    """Which series show a simple rule and not the models."""
    keys = f[f["in_use"] != average].drop_duplicates("key")
    if keys.empty:
        return ""
    return f"BARREL shows a simple rule instead for {words(series(r.measure, r.product, r.region) for r in keys.itertuples()) if len(keys) <= 2 else f'{len(keys)} of ' + str(f['key'].nunique()) + ' series'}."


def national_stocks(f: pd.DataFrame) -> tuple[list[str], list[str]]:
    """National stock forecasts that need care: those without a clear gain at any horizon, and those that show a simple rule."""
    s = f[(f["measure"] == "stocks") & (f["region"] == "US")]
    unsure, ruled = (s[rows].drop_duplicates("key") for rows in (s["learned"] & ~s.groupby("key")["clearly_better"].transform("any"), s["in_use"] != "blend"))
    return tuple([series(r.measure, r.product, r.region) for r in x.itertuples()] for x in (unsure, ruled))


def weekly(registry: Registry, live: Live, near: float | None = None) -> Part:
    """``near`` is the skill of the nowcast on closing stocks, for the advice to use it for the next report."""
    part, names = Part(TITLES["weekly"]), registry.names()
    reach, command = f"{words(map(str, HORIZONS))} weeks", COMMANDS["weekly"]
    trained = [m for m in MEASURES if m in names]
    for m in MEASURES:
        if m not in trained:
            part.missing(QUESTIONS[m], reach, command, f"Weekly {NOUNS[m]}")
    if not trained:
        return part

    frames, years, misses, double, passed, alone, sarimax, cards = [], [], {}, [], [], {}, [], {}
    for m in trained:
        bundle = registry.current(m)
        f = forecast_rows(bundle, "blend")
        f.index = [(m, i) for i in range(len(f))]
        by, own, p, aside = replay(bundle, f)
        frames.append(f), years.append(by), misses.update(own), double.append(p), passed.extend(aside)
        (alone[m], wins), cards[m] = single_models(bundle, f), bundle.card
        sarimax.append(wins)
    f, years = mark(pd.concat(frames)), pd.concat(years, ignore_index=True)
    f["double"] = pd.concat(double).reindex(f.index)
    of = {m: f[f["measure"] == m] for m in trained}
    verdicts = {m: judged(of[m]) for m in trained}
    by_h = {m: {h: skill(x["error"], x["rule_error"]) for h, x in of[m].groupby("h")} for m in trained}
    first, last = HORIZONS[0], HORIZONS[-1]
    good, care, poor = ([NOUNS[m] for m in trained if verdicts[m][0][0] == v] for v in ("Use it", "Use with care", "Context only"))

    unsure, ruled = national_stocks(f)
    luck = f"For {words(unsure)}, the gain could be luck." if unsure else ""

    # Summary, versions and design
    rows = []
    for m in trained:
        gain, hard = exact(*verdicts[m][1:])
        rows.append([f"Weekly {NOUNS[m]}", QUESTIONS[m], reach, f"{gain} ({pct(by_h[m][first])} at {ahead(first)}, {pct(by_h[m][last])} at {last})", hard, pct(100 * of[m]["held"].mean()),
                     said(verdicts[m][0], " ".join(x for x in (instead(of[m], "blend"), luck if m == "stocks" else "") if x))])
        c = cards[m]
        part.versions.append([f"Weekly {NOUNS[m]}", f"`{c['version']}`", f"`{c['dataset_version']}`", c["trained_through"], c["created_at"][:16].replace("T", " "), live.state(c, c["trained_through"])])
    part.summary = rows + part.summary
    part.minutes, part.packages, part.coded = sum(c["seconds"] for c in cards.values()) / 60, all(c.get("packages") for c in cards.values()), all(map(names_code, cards.values()))
    part.design.append(["Weekly forecasts", min(c["train_start"][:4] for c in cards.values()), f"{FIRST} to {LAST}", f"Forecasts made since January {SINCE}: {between(f['n'], whole)} for each series", "Every January"])
    part.brief = _weekly_brief(f, years, verdicts, by_h, good, poor, passed)
    learned = f[f["learned"]]
    every = f["error"] < f["best_error"]
    part.facts = {
        "forecasts": len(f), "beat_all": int(every.sum()), "clear_all": int((every & (f["p_best"] < LUCK)).sum()), "left_all": int((every & (adjusted(f["p_best"]) < LUCK)).sum()),
        "tests": len(learned), "raw": int(learned["raw"].sum()), "clear": int(learned["clearly_better"].sum()), "double": int((learned["better"] & (adjusted(learned["double"]) < LUCK)).sum()),
        "pooled": together(f, misses), "dates": f.groupby("h")["n"].median().to_dict(), "switched": f.loc[f["switched"], "key"].nunique(), "years": years}

    # Its section
    out = part.text
    lead = [f"**Use it** for {words(good)}."] if good else []
    lead += [f"**Use with care** for {words(care)}."] if care else []
    lead += [f"**Context only** for {words(poor)}: a simple rule does about as well."] if poor else []
    lead += [luck] if luck else []
    lead += [f"For {words(ruled)}, BARREL shows a simple rule."] if ruled else []
    out.append(" ".join(lead) + "\n")
    if len(trained) < len(MEASURES):
        out.append(f"{MISSING}: {words(NOUNS[m] for m in MEASURES if m not in trained)}.\n")
    out.append(glance("Where will weekly stocks, trade, implied demand and refinery runs stand in the coming weeks?", [
        ("For whom", "Traders and analysts who need a starting point for the next three months, and a measure of how sure it is"),
        ("How far ahead", f"{reach} after the latest report week. That week ended five days before its report. So the forecast for 1 week is about the week that ends two days after the report."),
        ("What it covers", f"{len(f)} forecasts: {f['key'].nunique()} weekly series at {len(HORIZONS)} horizons. EIA publishes no weekly demand, exports, field production or movements for a region, so there are no such forecasts."),
        ("What it must beat", f"The best of {len(M.BASELINES)} simple rules: {words(M.MODELS[r].name.lower() for r in M.BASELINES)}"),
        ("How it works", explained("Weekly forecasts")), ("Train again", f"`{command}`")]))
    out.append("### How good it is\n")
    out.append(f"Skill since {SINCE}. \"All\" is the average over the horizons. The next column compares with the simple rule that turned out best, which nobody knew in advance. The last one shows the years used for choosing.\n")
    out.append(table(["What is forecast", *(ahead(h) for h in HORIZONS), "All", "All, against the rule that turned out best", f"{FIRST} to {LAST}"],
                     [[capital(NOUNS[m]), *(pct(by_h[m].get(h)) for h in HORIZONS), f"**{both[0]}**", both[1], pct(100 * (1 - np.exp(np.log(of[m]["earlier"]).mean())))] for m in trained for both in [exact(*verdicts[m][1:])]]))
    out.append("Is the gain more than luck? \"Clearly\" means after the correction for many comparisons ([section 1](#many-comparisons-give-false-alarms)).\n")
    out.append(table(["What is forecast", "Forecasts", "Simple rule chosen", "Models chosen", "Better than the rule", "Clearly better", "Clearly worse"],
                     [[capital(NOUNS[m]), len(x), int((~x["learned"]).sum()), int(x["learned"].sum()), int(x["better"].sum()), int(x["clearly_better"].sum()), int(x["clearly_worse"].sum())] for m, x in of.items()]))
    us = f[(f["region"] == "US") & f["measure"].isin(["stocks", "product_supplied", "refinery_inputs", "utilization"])]
    if len(us):
        plain = [series(r.measure, r.product, "US").removeprefix("US ") for r in us[~us["learned"]].drop_duplicates("key").itertuples()]
        out.append("How large are the misses? Here is the United States. Each cell gives the average miss and, in brackets, the skill." + (f" For {words(plain)} the skill is 0%, because BARREL uses the simple rule." if plain else "") + "\n")
        out.append(table(["Series", "Unit", *(ahead(h) for h in HORIZONS), "All", "All, against the rule that turned out best"], [
            [capital(series(x["measure"].iloc[0], x["product"].iloc[0], "US").removeprefix("US ")), "points" if x["unit"].iloc[0] == "%" else x["unit"].iloc[0], *(f"{size(r.error, r.unit)} ({pct(100 * (1 - r.error / r.rule_error))})" for r in x.sort_values("h").itertuples()),
             *(pct(skill(x["error"], x[other])) for other in ("rule_error", "best_error"))]
            for _, x in us.groupby("key", sort=False)], text=2))
        out += _harder_rule(us[us["measure"] == "stocks"])
    s = f[f["measure"] == "stocks"]
    if len(s):
        cut = lambda x: [*(pct(skill(y["error"], y["rule_error"])) for h in HORIZONS for y in [x[x["h"] == h]]), pct(skill(x["error"], x["rule_error"])), pct(100 * x["held"].mean())]
        out.append("Closing stocks by product and by region:\n")
        out.append(table(["Skill", *(ahead(h) for h in HORIZONS), "All", "80% range held"], [[tax.PRODUCTS[p].short, *cut(x)] for p, x in s.groupby("product", sort=False)] + [[tax.REGIONS[r].name, *cut(s[s["region"] == r])] for r in REGIONS if (s["region"] == r).any()]))
        gains = {r: skill(x["error"], x["rule_error"]) for r, x in s.groupby("region")}
        if len(gains) > 1 and gains.get("US", np.inf) < min(v for r, v in gains.items() if r != "US"):
            out.append(f"The national total gains least: {pct(gains['US'])}, against {between(v for r, v in gains.items() if r != 'US')} for the PADDs.\n")
        out += _every_year(years[years["measure"] == "stocks"])
    out.append(_other_measures(registry, of))
    best_alone, each_alone = _single_models(alone, trained, pd.concat(sarimax))
    out.append(best_alone)
    out.append("### Are the 80% ranges right?\n")
    crisis = 100 * years[(years["year"] == 2020) & (years["h"] == last)]["held"].mean()
    out.append(f"Since {SINCE} they are {fit(100 * f['held'].mean())}." + (" In 2020 they were not." if crisis < 75 else "") + f" Share of outcomes inside the range since {SINCE} (coverage):\n")
    out.append(table(["What is forecast", *(ahead(h) for h in HORIZONS), "Lowest and highest series", "95% range held", "Width against the rule's own range"],
                     [[capital(NOUNS[m]), *(pct(100 * x.loc[x["h"] == h, "held"].mean()) for h in HORIZONS), f"{pct(100 * x['held'].min())} to {pct(100 * x['held'].max())}", pct(100 * x["held95"].mean()), pct(_width_against_rule(registry.current(m), x))] for m, x in of.items()]))
    out.append("The last column compares with a range built in the same way around the simple rule. A negative figure means that the range of the forecast is narrower.\n")
    head = s[s["region"] == "US"]
    if len(head):
        out.append("What this means for closing stocks in the United States. Each cell gives half of the average range in MMbbl and, in brackets, the share it held:\n")
        out.append(table(["Series", *(ahead(h) for h in HORIZONS)], [[capital(series("stocks", p, "US").removeprefix("US ")), *(f"± {size(r.half, 'MMbbl')} ({pct(100 * r.held)})" for r in x.sort_values("h").itertuples())] for p, x in head.groupby("product", sort=False)]))
    out += _pandemic_ranges(years, trained)
    out.append("### Where it fails\n")
    out += _weekly_failures(f, passed, unsure)
    if len(s):
        out += _regions_text(regions_apart(registry.current("stocks"), s))
    out += _weekly_gaps(cards, trained, live.repo)
    out.append("\n### When to ignore it\n")
    out.append("* **Something has happened that the data does not show yet:** a storm, an outage, a strike, a sanction or a sale from the reserve. The inputs hold no news. Correct the forecast by hand or leave it.")
    out.append("* **The market moves outside everything seen in the last five years.** Then the range is too narrow, as in 2020.")
    if near is not None and "stocks" in by_h and near > by_h["stocks"][first]:
        out.append(f"* **Your question is only about the next report.** Use the nowcast ({link('nowcast')}). On closing stocks, its average miss was {pct(near)} smaller than that of the best simple rule. Here it is {pct(by_h['stocks'][first])}.")
    out.append("* **The screen names a simple rule as the method.** Then the figure is that rule and nothing more.\n")
    part.long = [*_weekly_tables(f, cards, trained, years), each_alone]
    return part


def _harder_rule(s: pd.DataFrame) -> list[str]:
    """National stock forecasts whose gain falls by half or more when they are compared with the rule that turned out best."""
    own, hard = (100 * (1 - s["error"] / s[c]) for c in ("rule_error", "best_error"))
    fell = s[s["learned"] & (own >= SKILL) & (hard < own / 2)]
    return [f"For {series(r.measure, r.product, r.region)} {ahead(r.h)} ahead, \"{M.MODELS[r.best].name.lower()}\" turned out to be the best rule. It missed by {size(r.best_error, r.unit)} {r.unit}. Against that, the gain is {pct(hard[r.Index])} and not {pct(own[r.Index])}.\n" for r in fell.itertuples()]


def _every_year(s: pd.DataFrame) -> list[str]:
    """In how many years the stock forecasts beat the rule."""
    by = pd.Series({k: skill(x["error"], x["rule_error"]) for k, x in s.groupby(["year", "h"])}).unstack()
    won, link_ = int((by > 0).all(axis=1).sum()), "[table](#closing-stocks-skill-by-year)"
    return [f"The gain on closing stocks did not come from one good year. It was there in {'every year' if won == len(by) else f'{won} of {len(by)} years'} from {by.index.min()} to {by.index.max()}, at every horizon ({link_}).\n"] if won > len(by) / 2 else []


def _regions_text(d: pd.DataFrame) -> list[str]:
    """The regional forecasts do not add up to the national one. Where the gap is widest, say which was better."""
    at = 4 if 4 in set(d["h"]) else HORIZONS[0]
    near = d[d["h"] == at].sort_values("gap")
    if near.empty:
        return []
    name = lambda p: tax.PRODUCTS[p].short.lower()
    text = f"* **The five regions do not add up to the United States.** Each series has its own forecast. For stocks {ahead(at)} ahead, the two differed on average by {words(f'{num(r.gap)}{" MMbbl" if i == 0 else ""} for {name(r.product)}' for i, r in enumerate(near.itertuples()))} since {SINCE}."
    x = d[d["product"] == near["product"].iloc[-1]].sort_values("h")
    if (x["total"] < 0.95 * x["own"]).all():
        fuel, before = name(x["product"].iloc[0]), 100 * (1 - float(np.exp(np.log(x["earlier"]).mean())))
        text += f" For {fuel}, the sum of the regions was the better national forecast: at {words(map(str, x['h']))} weeks it missed by {words(size(v, 'MMbbl') for v in x['total'])} MMbbl, the forecast on show by {words(size(v, 'MMbbl') for v in x['own'])}."
        text += f" In {FIRST} to {LAST}, the two were about equally good." if abs(before) < 2 else f" In {FIRST} to {LAST}, its average miss was {than(before)}."
    return [text]


def _weekly_brief(f: pd.DataFrame, years: pd.DataFrame, verdicts: dict, by_h: dict, good: list[str], poor: list[str], passed: list[dict]) -> list[str]:
    out, first, last = [], HORIZONS[0], HORIZONS[-1]
    if good:
        gains, harder = zip(*((g, h) for v, g, h in verdicts.values() if v[0] == "Use it"))
        text = f"**Use the weekly forecasts of {words(good)}.** Since {SINCE}, their average miss was {between(gains)} smaller than that of the simple rule that had done best before. It was {between(harder)} smaller than that of the rule that turned out best."
        stocks = by_h.get("stocks", {})
        if stocks and stocks[first] < stocks[last]:
            text += f" The gain grows with the horizon: for stocks it is {pct(stocks[first])} at {ahead(first)} and {pct(stocks[last])} at {ahead(last)}."
        out.append(text)
    stocks = f[f["measure"] == "stocks"]
    gains = {r: skill(x["error"], x["rule_error"]) for r, x in stocks.groupby("region")}
    if len(gains) > 1 and gains.get("US", np.inf) < min(v for r, v in gains.items() if r != "US"):
        text = f"**National stocks gain less than regional ones.** On closing stocks, the average miss was {than(gains['US'])} for the United States. For the PADDs, EIA's five regions, it was {between(v for r, v in gains.items() if r != 'US')} smaller."
        crude = stocks[(stocks["product"] == "CRUDE") & (stocks["region"] == "US") & (stocks["h"] == 4) & stocks["better"]]
        text += "".join(f" For US commercial crude 4 weeks ahead, that is {num(r.error)} million barrels instead of {num(r.rule_error)}." for r in crude.itertuples())
        unsure, ruled = national_stocks(f)
        text += f" For {words(unsure)}, the gain could be luck." if unsure else ""
        for name in ruled:
            tests = next(r["tests"] for r in passed if r["series"] == name)
            since = 100 * (1 - float(np.exp(np.mean([np.log(t["since"]) for t in tests]))))
            text += f" For {name}, BARREL shows a simple rule, because the models did not beat it by {100 * V.MIN_GAIN:.0f}% in {FIRST} to {LAST}." + (f" Since then, the models would have missed by {pct(since)} less." if since >= SKILL and all(t["p"] < LUCK for t in tests) else "")
        out.append(text)
    if poor:
        out.append(f"**Do not rely on the weekly forecast of {words(poor)}.** A simple rule does about as well.")
    held = 100 * f.groupby("measure")["held"].mean()
    bad = years[(years["year"] == 2020) & (years["h"] == last)].groupby("measure")["held"].mean().mul(100)
    text = f"Since {SINCE} they held {between(held)} of outcomes."
    if len(bad) and bad.min() < 75:
        low = bad.idxmin()
        named = f"{pct(bad['stocks'])} of stock levels and only {pct(bad[low])} of {NOUNS[low]}" if "stocks" in bad and low != "stocks" else f"only {pct(bad[low])} of {NOUNS[low]}"
        out.append(f"**The 80% ranges of the weekly forecasts are {fit(held.mean())} now, but they failed in the pandemic.** {text} In forecasts made in 2020 for {ahead(last)} ahead, they held {named}.")
    else:
        out.append(f"**The 80% ranges of the weekly forecasts are {fit(held.mean())}.** {text}")
    return out


def _width_against_rule(bundle: Bundle, f: pd.DataFrame) -> float:
    """How much wider the range is than one built in the same way around the simple rule, in percent."""
    m = bundle.table("metrics", columns=["key", "horizon", "period", "model", "width80"])
    width = m[m["period"] == "test"].astype({"key": str, "model": str}).set_index(["key", "horizon", "model"])["width80"]
    ratio = [width[r.key, r.h, r.method] / width[r.key, r.h, r.rule] for r in f[f["learned"]].itertuples()]
    return 100 * (float(np.exp(np.nanmean(np.log(ratio)))) - 1) if ratio else float("nan")


def _other_measures(registry: Registry, of: dict[str, pd.DataFrame]) -> str:
    """Squared errors, bias and direction, for the forecasts that use a model."""
    rows, apart, ahead_of_rule = [], [], []
    for m, f in of.items():
        t = registry.current(m).table("metrics", columns=["key", "horizon", "period", "model", "mae", "rmse", "bias", "direction"])
        t = t[t["period"] == "test"].astype({"key": str, "model": str}).set_index(["key", "horizon", "model"])
        f = f[f["learned"]]
        if f.empty:
            continue
        own, rule = (t.loc[[(r.key, r.h, getattr(r, which)) for r in f.itertuples()]].reset_index(drop=True) for which in ("method", "rule"))
        both = own["direction"].notna() & rule["direction"].notna()                             # "last value" never calls a direction
        plain, squared = skill(own["mae"], rule["mae"]), skill(own["rmse"], rule["rmse"])
        right, rule_right = 100 * own.loc[both, "direction"].mean(), 100 * rule.loc[both, "direction"].mean()
        apart.append(abs(plain - squared)), ahead_of_rule.append(right > rule_right)
        rows.append([capital(NOUNS[m]), pct(plain), pct(squared), pct(100 * (own["bias"].abs() / own["mae"]).mean()), pct(right), pct(rule_right)])
    same = "Yes. " if max(apart) < 2 and all(ahead_of_rule) else ""
    return (f"Do other measures agree? {same}This table covers the forecasts that use a model. The root mean squared error (RMSE) punishes large misses more. "
            "The bias is the size of the average error, as a share of the average miss. The direction is a rise or a fall from the latest value. The last two columns leave out forecasts whose rule never calls a direction.\n\n"
            + table(["What is forecast", "Skill by average miss", "Skill by RMSE", "Bias", "Direction right", "Direction right, simple rule"], rows))


def _single_models(alone: dict, trained: list[str], sarimax: pd.Series) -> tuple[str, str]:
    """Single models beside the average that BARREL uses: a short answer, and the table for the end."""
    kinds = [k for k in M.MODELS if k not in M.BASELINES and any(k in a for a in alone.values())]
    single = [k for k in kinds if k != "blend"]
    gap = {m: max(alone[m][k] for k in single if k in alone[m]) - alone[m]["blend"] for m in trained if "blend" in alone[m]}
    best = [m for m, g in gap.items() if g <= 0]
    text = f"Is the average of three models better than one model? It was the best choice for {words(NOUNS[m] for m in best) or 'none of them'}."
    text += f" Elsewhere one model alone was up to {num(max(gap.values()))} points better, but nobody could have known which one ([table](#each-weekly-model-on-its-own))." if max(gap.values()) > 0 else " The [table](#each-weekly-model-on-its-own) shows each one."
    long = f"\n### Each weekly model on its own\n\nSkill since {SINCE}, over all series and horizons. The table includes the series that show a simple rule, so its last column differs a little from the first table in {link('weekly')}.\n\n"
    long += table(["What is forecast", *("Average of three" if k == "blend" else M.MODELS[k].name for k in kinds)], [[capital(NOUNS[m]), *(pct(alone[m].get(k)) for k in kinds)] for m in trained])
    if len(sarimax):
        won = sarimax[sarimax].index.get_level_values(0)
        long += f"\nSARIMAX was fitted for {sarimax.index.get_level_values(0).nunique()} headline series only and is never part of an average. It beat the average in {len(won)} of {len(sarimax)} forecasts."
    return text + "\n", long + "\n"


def _pandemic_ranges(years: pd.DataFrame, trained: list[str]) -> list[str]:
    """How the ranges behaved before, in and after 2020, and why."""
    first, last = HORIZONS[0], HORIZONS[-1]
    far, near = years[years["h"] == last], years[years["h"] == first]
    cell = far.groupby(["measure", "year"])["held"].mean().mul(100)
    shown = [y for y in range(2018, int(far["year"].max()) + 1) if (far["year"] == y).any()]
    out = [f"The average since {SINCE} hides the pandemic. Here is the share held {ahead(last)} ahead, by the year in which the forecast was made. {FIRST} to {LAST} are the years used for choosing.\n",
           table(["What is forecast", *map(str, shown)], [[capital(NOUNS[m]), *(pct(cell.get((m, y))) for y in shown)] for m in trained])]
    if not {2019, 2020, 2022} <= set(shown):
        return out
    times = lambda t, column, year: np.exp(np.log(t[t["year"] == year].set_index(["measure", "key"])[column] / t[t["year"] == 2019].set_index(["measure", "key"])[column]).groupby("measure").mean())
    miss, close, width = times(far, "error", 2020), times(near, "error", 2020), times(far, "half", 2022)
    top, wide = miss.idxmax(), width.idxmax()
    held = near[near["year"] == 2020].groupby("measure")["held"].mean().mul(100)
    text = f"A range knows only the errors of the last five years, and before 2020 those were calm years. In 2020 the average miss {ahead(last)} ahead was {num(miss[top])} times that of 2019 for {NOUNS[top]}"
    text += f" and {num(miss['stocks'])} times for closing stocks." if "stocks" in miss and top != "stocks" else "."
    out.append(text + f" One week ahead, misses {f'grew less (at most {num(close.max())} times)' if close.max() > 1.05 else 'did not grow'} and the ranges held {between(held)}.\n")
    if width[wide] > 1.05:
        text = f"The errors of 2020 then stay in the ranges for five years. In 2022 the {last}-week ranges for {NOUNS[wide]} were {pct(100 * (width[wide] - 1))} wider than in 2019."
        if "stocks" in width and wide != "stocks":
            text += f" Those for closing stocks were {'as wide as before' if abs(width['stocks'] - 1) < 0.02 else pct(100 * abs(width['stocks'] - 1)) + (' wider' if width['stocks'] > 1 else ' narrower')}."
        out.append(text + " So a range that held 90% or more after 2021 was wider than it needed to be.\n")
    newest = {m: cell.get((m, shown[-1]), np.nan) for m in trained}
    low = [f"{pct(v)} for {NOUNS[m]}" for m, v in newest.items() if v < 75]
    if low and shown[-1] > 2020:
        out.append(f"Watch the newest year. In {shown[-1]} the {last}-week ranges held only {words(low)}. One year of overlapping forecasts is too short to tell a lasting change from bad luck.\n")
    return out


def _weekly_failures(f: pd.DataFrame, passed: list[dict], unsure: list[str]) -> list[str]:
    out = []
    if passed:
        out.append(f"{len(passed)} of {f['key'].nunique()} series show a simple rule. Either the models did not beat it by {100 * V.MIN_GAIN:.0f}% in {FIRST} to {LAST}, or they lost to it in the test. The table shows what the average of three models did there. Its last column is not corrected for the number of comparisons.\n")
        out.append(passed_over(passed, lambda r: M.MODELS[r].name.lower()))
        text = f"A good result since {SINCE} does not bring the models back. BARREL chooses on {FIRST} to {LAST}, and after the test it only changes from the models to a rule."
        price = [r["series"] for r in passed if all(t["since"] < 1 and t["p"] is not None and t["p"] < LUCK for t in r["tests"])]
        out.append(text + (f" For {words(price)}, the rule on show has therefore been the weaker forecast at every horizon since {SINCE}." if price else "") + "\n")
        out.append("Other weak points:\n")
    lost = f[f["worse"] & ~f["switched"]].assign(by=lambda x: 100 * (x["error"] / x["rule_error"] - 1)).sort_values("by", ascending=False)
    if len(lost):
        some = len(lost) > 1
        out.append(f"* **{many(len(lost), 'forecast')} did worse than the simple rule at one horizon:** {'; '.join(f'{series(r.measure, r.product, r.region)}, {ahead(r.h)} ({pct(r.by, 1)} worse)' for r in lost.itertuples())}. "
                   f"{'They stay' if some else 'It stays'} in use, because a series keeps one method for all horizons."
                   + ("" if f["clearly_worse"].any() else f" {'None of these losses is' if some else 'The loss is not'} clearly more than bad luck."))
    luck = f[f["learned"] & ~f["clearly_better"] & ~f["worse"]]
    if len(luck):
        named = [f"{name} at {words(str(r.h) for r in luck.itertuples() if series(r.measure, r.product, r.region) == name)} weeks" for name in unsure]
        out.append(f"* **For {many(len(luck), 'more forecast')} the gain could be luck.**" + (f" They include {words(named)}." if named else "") + " The [long table](#weekly-forecasts-every-series) marks the clear gains with a star.")
    return out


def _weather_seen(repo: Repo | None) -> list[str]:
    """Do the models see recent weather as it was against normal? Measured on US heating demand since the source changed in June 2022."""
    builder = FeatureBuilder(repo) if repo else None
    if builder is None or not builder.has_weather or (seen := builder._weather_region("US")) is None:
        return []
    t = repo.table("degree_days")
    t = t[(t["freq"] == "D") & (t["region"] == "US") & (t["basis"] == "observed") & t["complete"] & (t["period"] >= "2022-07-01")].dropna(subset=["hdd", "hdd_normal"])
    at, total = (t["period"] - seen["first"]).dt.days.to_numpy(), float(t["hdd"].sum())
    away = float((seen["hdd"][at + 1] - seen["hdd"][at]).sum())                                    # from the normal that the models use
    own, real = 100 * away / (total - away), 100 * (total / float(t["hdd_normal"].sum()) - 1)
    if abs(own - real) < 1:
        return []
    side = lambda v: f"{pct(abs(v), 1)} {'above' if v > 0 else 'below'} normal"
    return [f"* **The models see recent weather as {'colder' if own > real else 'warmer'} against normal than it was,** because of a change at the source ({explained('Weather')}). To them, US heating demand since July 2022 looks {side(own)}. "
            f"In fact it was {side(real)}. They were tested with the same input, so the results here include the effect."]


def _weekly_gaps(cards: dict, trained: list[str], repo: Repo | None) -> list[str]:
    out = _weather_seen(repo)
    none = [series(m, *k.split(".")[-2:]) for m in trained for k in cards[m].get("unavailable", {})]
    if none:
        out.append(f"* **There is no forecast for {words(none)}.** They were zero in more than half of the weeks from June 2010 to {LAST}.")
    return out


def _weekly_tables(f: pd.DataFrame, cards: dict, trained: list[str], years: pd.DataFrame) -> list[str]:
    out = [f"### Weekly forecasts, every series\n\nAverage miss since {SINCE}, with the skill in brackets. A star marks a gain that is clearly more than luck. \"Held\" is the share of outcomes inside the 80% range, averaged over the horizons.{SINCE_THE_TEST if f['switched'].any() else ''}\n"]
    for m in trained:
        x = f[f["measure"] == m]
        rows = []
        for _, s in x.groupby("key", sort=False):
            s = s.set_index("h")
            r = s.iloc[0]
            cells = [f"{size(s.at[h, 'error'], r['unit'])} ({pct(100 * (1 - s.at[h, 'error'] / s.at[h, 'rule_error']))}){'*' if s.at[h, 'clearly_better'] else ''}" if h in s.index else "–" for h in HORIZONS]
            use = "Average of three" if r["in_use"] == "blend" else capital(words(dict.fromkeys(M.MODELS[k].name.lower() for k in s["in_use"]))) + (", since the test" if r["switched"] else "")
            rows.append([tax.PRODUCTS[r["product"]].short, tax.REGIONS[r["region"]].name, use, *cells, pct(100 * s["held"].mean())])
        out.append(f"\n**{capital(NOUNS[m])}**, in {'percentage points' if x['unit'].iloc[0] == '%' else x['unit'].iloc[0]}\n\n" + table(["Product", "Region", "Method in use", *(ahead(h) for h in HORIZONS), "Held"], rows, text=3))
    rows = []
    for m in trained:
        x = f[(f["measure"] == m) & f["learned"]]
        rows.append([capital(NOUNS[m]), *(capital(words(M.MODELS[k].name.lower() for k in (x.loc[x["h"] == h, "members"].iloc[0] if (x["h"] == h).any() else ()))) or "–" for h in HORIZONS)])
    out.append(f"\n### Models inside each average\n\nChosen on {FIRST} to {LAST}, one set for each measure and horizon. A simple rule can be part of an average.\n\n" + table(["What is forecast", *(ahead(h) for h in HORIZONS)], rows, text=5))
    s = years[years["measure"] == "stocks"]
    if len(s):
        out.append(f"\n### Closing stocks, skill by year\n\nThe year is the one in which the forecast was made. {FIRST} to {LAST} are the years used for choosing.\n\n"
                   + table(["Year", *(ahead(h) for h in HORIZONS)], [[str(y), *(pct(skill(x.loc[x["h"] == h, "error"], x.loc[x["h"] == h, "rule_error"])) for h in HORIZONS)] for y, x in s.groupby("year")]))
    return out


# ---------------------------------------------------------------------------
# Monthly balance
# ---------------------------------------------------------------------------
def monthly(registry: Registry, live: Live) -> Part:
    part, command = Part(TITLES["monthly"]), COMMANDS["forward"]
    question, reach = "What will the monthly balance look like, with every line adding up?", "1 to 6 months"
    if "balance" not in registry.names():
        part.missing(question, reach, command)
        return part
    bundle = registry.current("balance")
    card, t = bundle.card, bundle.table("metrics")
    t = t[(t["period"] == "test") & ~((t["item"] == "stocks_commercial") & (t["product"] != "CRUDE"))].copy()       # for a product they equal the closing stocks
    level = t["item"].str.startswith("stocks")
    usual = t[t["lead"] >= 1].groupby(["product", "region", "item"])["mae_last_value"].mean()                         # how much the line changes from its latest value
    still = set(usual[(usual < SMALL) & ~usual.index.get_level_values("item").str.startswith("stocks")].index)
    t = t[level | ~pd.MultiIndex.from_frame(t[["product", "region", "item"]]).isin(still)]
    t["best"] = t[["mae_last_value", "mae_last_year", "mae_average"]].min(axis=1)
    coming = t[t["lead"] >= 1]

    def score(x: pd.DataFrame) -> tuple[float, float, float]:
        held = x.dropna(subset=["cover80"])
        return skill(x["mae"], x["mae_rule"]), skill(x["mae"], x["best"]), 100 * float(np.average(held["cover80"], weights=held["n"]))

    lines = {item: score(coming[coming["item"] == item]) for item in LINES if (coming["item"] == item).any()}
    groups = [("Monthly closing stocks", "Where will stocks stand at the end of each month?", coming[coming["item"] == "stocks_end"]),
              ("Monthly flows", "What will production, trade, demand and runs be?", coming[coming["item"].isin(FLOWS)]),
              ("Monthly stock change", "Will stocks build or draw in one given month?", coming[coming["item"] == "stock_change"])]
    ends, verdicts = coming[coming["item"] == "stocks_end"], {}
    late = pd.Series({key: skill(x["mae"], x["mae_rule"]) for key, x in ends[ends["lead"] >= 4].groupby(["product", "region"], sort=False)}, dtype=float).sort_values()
    late = late[late <= -1]
    for name, ask, x in groups:
        gain, hindsight, held = score(x)
        verdicts[name] = judge(gain, hindsight, None)
        ruled = {(p, r) for p, regions in card.get("stock_rules", {}).items() for r in regions}
        extra = f"From month 4, it does not beat the simple rule for {words(market(p, r) for p, r in late.index)}{', so the rule takes over there' if set(late.index) <= ruled else ''}." if len(late) and name == groups[0][0] else ""
        part.summary.append([name, ask, reach, *exact(gain, hindsight), pct(held), said(verdicts[name], extra)])
    state = live.state(card, card["trained_through"])
    if state == "Up to date" and live.repo and (changed := F.revised_lines(live.repo, card)[0]):
        state = f"EIA has changed figures in {many(changed, 'line')} since training"
    part.versions.append([part.title, f"`{card['version']}`", f"`{card['dataset_version']}`", card["trained_through"], card["created_at"][:16].replace("T", " "), state])
    part.minutes, part.packages, part.coded, part.facts = card["seconds"] / 60, bool(card.get("packages")), names_code(card), {"compared": "figures" in card}
    part.design.append([part.title, "The five years before each forecast", f"{FIRST} to {LAST}", f"Forecasts made since January {SINCE}, two a month: {between(t['n'], whole)} for each line and month", "Its patterns are fixed. Its weekly stock forecasts are fitted every January."])
    national, regional = (skill(x["mae"], x["mae_rule"]) for x in (ends[ends["region"] == "US"], ends[ends["region"] != "US"]))
    if lines["stocks_end"][0] >= SKILL > lines["stock_change"][0]:
        part.brief.append(f"**The monthly balance is useful for where stocks will stand, not for whether one month builds or draws.** Its average miss on closing stocks was {than(lines['stocks_end'][0])} than that of the best simple rule ({than(national)} for the United States). On the stock change within one month it was {than(lines['stock_change'][0])}.")

    out = part.text
    out.append(" ".join(f"**{v[0]}** for {name.lower()}{': ' + v[1] if v[1] else ''}." for name, v in verdicts.items()) + "\n")
    out.append(glance(question, [
        ("For whom", "Analysts who need a whole balance months before EIA publishes it"),
        ("How far ahead", "Six months after the month of the latest weekly report. It also estimates the months that are over but that EIA has not published yet, usually two."),
        ("What it covers", "Every line of the balance for gasoline, distillate, jet fuel and crude, in the United States and the five PADDs"),
        ("What it must beat", f"The best of {len(F.RULES)} simple rules: {words(r.lower() for r in F.RULES.values())}. For stocks, all three start from the latest weekly level."),
        ("How it works", explained("Forward balance")), ("Train again", f"`{command}`")]))
    out.append("### How good it is\n")
    out.append(f"Skill since {SINCE}. Month 0 is the month of the latest weekly report. The months before it are over, but EIA has not published their monthly figures yet. "
               f"Lines that usually change by less than {SMALL:.0f} kb/d are left out, because a percentage of so little says nothing.\n")
    spans = [("Months −2 and −1", (-2, -1)), ("Month 0", (0,)), ("Months 1 to 3", (1, 2, 3)), ("Months 4 to 6", (4, 5, 6))]
    rows = []
    for item, (gain, hindsight, held) in lines.items():
        x, both = t[t["item"] == item], exact(gain, hindsight)
        rows.append([LINES[item], *(pct(skill(y["mae"], y["mae_rule"])) for _, leads in spans for y in [x[x["lead"].isin(leads)]]), f"**{both[0]}**", both[1], pct(held)])
    out.append(table(["Line", *(name for name, _ in spans), "Months 1 to 6", "Months 1 to 6, against the rule that turned out best", "80% range held"], rows))
    flows = coming[coming["item"].isin(FLOWS)]
    adding = skill(flows["mae"], flows["mae_before"])
    out.append("These points explain the table:\n")
    out += _months_over(t, live.repo)
    out.append("* Closing stocks lead later on, because they start from the weekly stock forecasts.")
    out.append(f"* BARREL then moves the flows until every line adds up. That {'lowered' if adding > 0 else 'raised'} their average miss by {pct(abs(adding), 1)}.\n")
    cut = lambda x: [*(pct(skill(y["mae"], y["mae_rule"])) for leads in ((1, 2, 3), (4, 5, 6), range(1, 7)) for y in [x[x["lead"].isin(leads)]]), pct(score(x)[2])]
    out.append("Closing stocks by product and by region:\n")
    out.append(table(["Skill", "Months 1 to 3", "Months 4 to 6", "Months 1 to 6", "80% range held"], [[tax.PRODUCTS[p].short if p != "CRUDE" else "Crude with the reserve", *cut(x)] for p, x in ends.groupby("product", sort=False)] + [[tax.REGIONS[r].name, *cut(ends[ends["region"] == r])] for r in REGIONS if (ends["region"] == r).any()]))
    if national < regional:
        out.append(f"The national total gains less than the regions: {pct(national)}, against {pct(regional)} for the PADDs together. The [long table](#monthly-balance-united-states) gives the average miss of every line of the US balance.\n")
    out.append("**This test cannot say whether a gain is luck.** So the verdicts here rest on two of the three checks. The stored results hold only the average miss of each simple rule, not every single miss. Forecasts for six months that start twice a month also overlap heavily.\n")
    out.append("### Are the 80% ranges right?\n")
    narrow, sound = {i: v[2] for i, v in lines.items() if v[2] < 70}, [v[2] for v in lines.values() if v[2] >= 70]
    out.append(f"For most lines, yes: they held {between(sound)}." + (f" They are far too narrow for {words(f'{LINES[i].lower()} ({pct(v)})' for i, v in narrow.items())}." if narrow else "") + "\n")
    weak = coming[~coming["item"].isin(list(narrow))].groupby(["product", "region", "item"])["cover80"].mean().mul(100).sort_values()
    weak = weak[weak < 65].head(6)
    if len(weak):
        out.append(f"Within the other lines, these held less than 65%: {words(f'{tax.REGIONS[r].short} {line_of(p, i)} ({pct(v)})' for (p, r, i), v in weak.items())}.\n")
    out += _monthly_ranges(bundle, "transfers" in narrow)
    out.append("### Where it fails\n")
    replaced = lambda item: all(item in card["switched"].get(p, {}).get(r, {}) for p, regions in card["patterns"].items() for r, ls in regions.items() if item in ls) and any(item in ls for regions in card["patterns"].values() for ls in regions.values())
    lost = [f"{LINES[i].lower()} ({pct(v[0])}{', so BARREL now shows the simple rule' if replaced(i) else ''})" for i, v in lines.items() if v[0] <= 0]
    if lost:
        out.append(f"* **No skill:** {words(lost)}.")
    if len(late):
        out.append(f"* **From month 4, closing stocks lost to the simple rule** for {words(f'{market(p, r)} ({pct(v)})' for (p, r), v in late.items())}. The average over all series hides this.")
    out += _stock_rules(bundle)
    close = [short(i) for i, v in lines.items() if v[0] > 0 and v[1] < HINDSIGHT]
    if close:
        out.append(f"* **Another simple rule did about as well** for {words(close)}. The forecast beat the rule chosen in advance, but not clearly the one that turned out best.")
    switched, total = sum(len(ls) for regions in card["switched"].values() for ls in regions.values()), sum(len(ls) for regions in card["patterns"].values() for ls in regions.values())
    if switched:
        out.append(f"* **A simple rule has taken over {switched} of {total} lines,** because it did better since {SINCE}. The table shows the results before that change." + _after_the_change(bundle))
    kept = pd.Series({(p, r, i): skill(x["mae"], x["mae_rule"]) for (p, r, i), x in coming[~coming["item"].str.startswith("stock")].groupby(["product", "region", "item"], sort=False) if i not in card["switched"].get(p, {}).get(r, {})}, dtype=float)
    kept = kept[kept < 0].sort_values()
    if len(kept):
        worst = kept[kept <= -2]
        out.append(f"* **{capital(many(len(kept), 'more line'))} did worse than the rule and {'keeps its' if len(kept) == 1 else 'keep their'} pattern.**" + (f" The largest losses are {words(f'{tax.REGIONS[r].short} {line_of(p, i)} ({pct(v)})' for (p, r, i), v in worst.items())}." if len(worst) else "")
                   + " BARREL compares pattern and rule before it makes the lines add up, and with one rule for all six months.")
    out += _monthly_bias(coming, card)
    out.append("\n### When to ignore it\n")
    out.append("* **You ask whether stocks will build or draw in one given month.** Read the level at the end of the period instead.")
    out.append("* **A sale or purchase for the Strategic Petroleum Reserve is planned.** BARREL holds the reserve at its latest level.")
    out.append("* **You know about refinery work, a new pipeline or a change in trade policy.** The forecast does not.\n")
    part.long = _monthly_tables(t, card)
    return part


def _months_over(t: pd.DataFrame, repo: Repo | None) -> list[str]:
    """Why some lines gain so much in months that are over: the weekly report has them already."""
    over = t[t["lead"].isin((-2, -1)) & ~t["item"].str.startswith("stock")]
    gain = lambda x: skill(x["mae"], x["mae_rule"])
    if repo is None:
        out = ["* Many flows gain most in months that are over, because BARREL reads them from the weekly reports. The simple rules for flows know only the monthly report."]
    else:
        builder, read = FeatureBuilder(repo), {}
        for product in F.FORECAST_PRODUCTS:
            panel = F.Panel(repo, product, builder)
            have = np.isfinite(panel.w[..., -52:]).mean(axis=-1) > 0.9
            read |= {(product, region, line): bool(have[i, j]) for i, region in enumerate(F.FORECAST_REGIONS) for j, line in enumerate(panel.lines)}
        weekly_ = np.array([read.get(key, False) for key in zip(over["product"], over["region"], over["item"])])
        everywhere = [short(k) for k in LINES if (found := [yes for (_, _, line), yes in read.items() if line == k]) and all(found)]
        national = [short(k) for k in LINES if {r for (_, r, line), yes in read.items() if yes and line == k} == {"US"}]
        out = [f"* **In months that are over, the gain is large where BARREL has a weekly figure of the line.** The simple rules for flows know only the monthly report. The skill there was {pct(gain(over[weekly_]))}. For the other lines it was {pct(gain(over[~weekly_]))}.",
               f"* **Not every line has a weekly figure.** For every region, there is one for {words(everywhere)}. For {words(national)}, there is one for the United States only."]
    out.append("* The rules for closing stocks start from the weekly report too. So their skill in those months is close to zero.")
    padds = gain(over[(over["item"] == "field_production") & (over["region"] != "US")])
    if padds < 0:
        out.append(f"* For crude field production in the PADDs, BARREL did worse than the rule in those months ({pct(padds)}).")
    return out


def short(item: str) -> str:
    return LINES[item].lower().replace(" (implied demand)", "")


def line_of(product: str, item: str) -> str:
    """A line with its product, for example "jet fuel exports" or "crude runs"."""
    fuel = tax.PRODUCTS[product].short.lower()
    return short(item) if short(item).startswith(fuel) else f"{fuel} {short(item)}"


def _after_the_change(bundle: Bundle) -> str:
    """Would the lines that changed to a rule have missed by less with it since the test began, once all lines add up?"""
    months, gains = pd.date_range(F.FIRST_MONTH, periods=600, freq="ME"), []
    for product, regions in bundle.card["switched"].items():
        stored, items = bundle.params(product), list(bundle.card["patterns"][product]["US"])
        if not {"tested_final", "live_final"} <= set(stored):
            return ""
        test = np.asarray(months[stored["month"]] >= V.TEST_START)
        tested, live = (np.nanmean(np.abs(stored[k][test][:, :, : len(items)][..., F.LEADS >= 1].astype(float)), axis=0).mean(axis=-1) for k in ("tested_final", "live_final"))
        gains += [tested[r, i] - live[r, i] for region, lines in regions.items() for line in lines if line in items for r, i in [(F.FORECAST_REGIONS.index(region), items.index(line))]]
    return f" With the rule, the average miss since {SINCE} would have been smaller on {sum(g > 0 for g in gains)} of these lines. That is hindsight, because the same years decided the change."


def _stock_rules(bundle: Bundle) -> list[str]:
    """Where a simple rule takes over closing stocks after the test, and what the average miss would have been with it."""
    ruled, months = {(p, r): rule for p, regions in bundle.card.get("stock_rules", {}).items() for r, rule in regions.items()}, pd.date_range(F.FIRST_MONTH, periods=600, freq="ME")
    if not ruled:
        return []
    gains = []
    for (product, region), rule in ruled.items():
        stored, r, item = bundle.params(product), F.FORECAST_REGIONS.index(region), len(bundle.card["patterns"][product]["US"]) + F.EXTRA.index("stocks_end")
        test = np.asarray(months[stored["month"]] >= V.TEST_START)
        before, after = (np.nanmean(np.abs(stored[k][test][:, r, item][:, F.LEADS >= F.STOCK_RULE_FROM].astype(float))) for k in ("tested_final", "live_final"))
        gains.append(f"{market(product, region)} ({F.rule_name(rule, 'stocks_end').lower()}: {size(after, 'MMbbl')} instead of {size(before, 'MMbbl')} MMbbl)")
    return [f"* **A simple rule now takes over closing stocks from month {F.STOCK_RULE_FROM}, step by step,** for {words(gains)}. The figures are the average misses in months {F.STOCK_RULE_FROM} to {F.AHEAD} since {SINCE}, with the rule and without. "
            "That is hindsight, because the same years decided the change. The change in stocks takes the difference, and the flows that are hardest to forecast move with it, so that the balance still closes."]


def _monthly_ranges(bundle: Bundle, transfers: bool) -> list[str]:
    """How wide the ranges of the US lines were in the test. They are built again from the stored errors, as at the time."""
    frames, months, zeros = [], pd.date_range(F.FIRST_MONTH, periods=600, freq="ME"), False
    for product, regions in bundle.card["patterns"].items():
        stored, items = bundle.params(product), [*regions["US"], *F.EXTRA]
        if "tested_final" not in stored:
            return []
        raw, final = (stored[k][:, :1].astype(float) for k in ("tested_raw", "tested_final"))
        if "transfers" in items:                                                                                       # EIA did not report this line before 2022
            before = final[months[stored["month"]] < pd.Timestamp("2021-01-01"), 0, items.index("transfers")]
            zeros = np.isfinite(before).any() and np.nanmax(np.abs(before)) < 1
        past, known = F.Past(stored["month"], stored["late"], raw, final), np.isfinite(final[:, 0, items.index("stocks_end")])
        made = np.flatnonzero(known.any(axis=1) & (months[stored["month"]] >= V.TEST_START))
        newest = stored["month"][made] + F.LEADS[known[made].argmax(axis=1)] - 1                                      # the last month that EIA had published
        half = np.stack([past.radius(bool(stored["late"][o]), int(last), V.LEVELS[0])[0] for o, last in zip(made, newest)])
        miss = np.abs(final[made, 0])
        at = pd.MultiIndex.from_product([months[stored["month"][made]].year, items, F.LEADS], names=["year", "item", "lead"])
        frames.append(pd.DataFrame({"half": half.ravel(), "held": np.where(np.isfinite(half) & np.isfinite(miss), miss <= half, np.nan).ravel()}, index=at).dropna().reset_index().assign(product=product))
    d, leads, out = pd.concat(frames), (1, 3, 6), []
    if transfers and zeros:
        by = d[(d["product"] == "CRUDE") & (d["item"] == "transfers") & (d["lead"] >= 1)].groupby("year")["held"].mean().mul(100)
        out.append("The range of transfers has a known cause. EIA has reported this line on its own only since 2022. The data before that holds no barrels for it, so the first ranges were built on misses of zero. "
                   f"For the United States they held {pct(by.iloc[0])} in {by.index[0]} and {pct(by.iloc[-1])} in {by.index[-1]}.\n")
    cells = lambda x: [*(f"± {size(y['half'].mean(), 'MMbbl')} ({pct(100 * y['held'].mean())})" for k in leads for y in [x[x["lead"] == k]])]
    rows = [[tax.PRODUCTS[p].short if p != "CRUDE" else "Crude with the reserve", *cells(x)] for p, x in d[d["item"] == "stocks_end"].groupby("product", sort=False)]
    rows += [["Crude without the reserve", *cells(d[(d["product"] == "CRUDE") & (d["item"] == "stocks_commercial")])]] if "CRUDE" in bundle.card["patterns"] else []
    out.append("How wide are they? Here are closing stocks in the United States. Each cell gives half of the average range in MMbbl and, in brackets, the share it held:\n")
    out.append(table(["Closing stocks", *(f"Month {k}" for k in leads)], rows))
    out.append("Where the share is far above 80%, the range was wider than it needed to be.\n")
    return out


def _monthly_bias(coming: pd.DataFrame, card: dict) -> list[str]:
    """Lines of the US balance that were mostly wrong in one direction."""
    us = coming[coming["region"] == "US"].groupby(["product", "item"], sort=False).agg(bias=("bias", "mean"), mae=("mae", "mean"))
    way, out = lambda v: "too high" if v > 0 else "too low", []
    whole_, without = (us["bias"].get(("CRUDE", i), np.nan) for i in ("stocks_end", "stocks_commercial"))
    if abs(whole_) > 5 and abs(without) < abs(whole_) / 2:
        out.append(f"* **US crude stocks with the reserve were forecast {num(abs(whole_), 0)} MMbbl {way(whole_)} on average.** Without the reserve, they were {num(abs(without))} MMbbl {way(without)}. BARREL does not forecast sales from the reserve.")
    flows = us[(us["bias"].abs() > 0.7 * us["mae"]) & us.index.get_level_values("item").isin(FLOWS)]
    if len(flows):
        text = f"* **Some US lines were mostly wrong in the same direction:** {words(f'{line_of(p, i)} ({num(abs(r.bias), 0)} kb/d {way(r.bias)})' for (p, i), r in flows.iterrows())}."
        if (flows["bias"] < 0).all() and all(card["patterns"][p]["US"][i].startswith("average") for p, i in flows.index):
            text += " Their patterns start from the five-year average, which held the weak year 2020 until 2025."
        out.append(text)
    return out


def _monthly_tables(t: pd.DataFrame, card: dict) -> list[str]:
    shown, replaced = (1, 3, 6), {p: set(regions.get("US", {})) for p, regions in card["switched"].items()}

    def cells(x: pd.DataFrame, unit: str) -> list[str]:
        at = x.set_index("lead")
        return [*(f"{size(at.at[k, 'mae'], unit)} ({pct(100 * (1 - at.at[k, 'mae'] / at.at[k, 'mae_rule']))})" if k in at.index and at.at[k, "mae_rule"] > 0 else "–" for k in shown), pct(100 * x.loc[x["lead"] >= 1, "cover80"].mean())]

    head = [*(f"Month {k}" for k in shown), "Held"]
    unit = lambda item: "MMbbl" if item.startswith("stocks") else "kb/d"
    out = [f"\n### Monthly balance, United States\n\nAverage miss since {SINCE}, with the skill in brackets. \"Held\" is the share of outcomes inside the 80% range in months 1 to 6."
           + (' "Now a rule" means that BARREL changed to a simple rule after the test. The figures in that row belong to the pattern that was tested. Its skill can be above zero, because BARREL compares pattern and rule before it makes the lines add up.' if any(replaced.values()) else "") + "\n\n"
           + table(["Product", "Line", "Unit", *head], [[tax.PRODUCTS[p].short, LINES[i] + (", now a rule" if i in replaced.get(p, ()) else ""), unit(i), *cells(x, unit(i))] for (p, i), x in t[t["region"] == "US"].groupby(["product", "item"], sort=False)], text=3)]
    s = t[(t["item"] == "stocks_end") & (t["region"] != "US")]
    out.append("\n### Monthly closing stocks by region\n\nAverage miss in MMbbl, with the skill in brackets.\n\n"
               + table(["Product", "Region", *head], [[tax.PRODUCTS[p].short, tax.REGIONS[r].name, *cells(x, "MMbbl")] for (p, r), x in s.groupby(["product", "region"], sort=False)], text=2))
    return out


# ---------------------------------------------------------------------------
# Nowcast
# ---------------------------------------------------------------------------
def nowcast(registry: Registry, live: Live) -> Part:
    part, names, command = Part(TITLES["nowcast"]), registry.names(), COMMANDS["nowcast"]
    asks = {"stocks": "What closing stocks will the next report show?", "utilization": "What refinery utilization will the next report show?"}
    trained = [m for m in asks if m in names]
    for m in asks:
        if m not in trained:
            part.missing(asks[m], "Next report", command, f"Nowcast of {NOUNS[m]}")
    if not trained:
        return part
    cards, frames, past = {}, [], {}
    for m in trained:
        bundle = registry.current(m)
        cards[m], f = bundle.card, forecast_rows(bundle, N.AVERAGE)
        f.index = [(m, i) for i in range(len(f))]
        frames.append(f)
        past[m] = bundle.table("backtest", columns=["key", "target_week", "actual", "estimate", "low80", "high80", *N.RULES, *cards[m]["weights"]]).astype({"key": str})
    f = mark(pd.concat(frames))
    caller, called = _nowcast_directions(pd.concat(past.values()))
    f["rule_direction"] = f["key"].map(called)
    of = {m: f[f["measure"] == m] for m in trained}
    verdicts = {m: judged(of[m]) for m in trained}
    rule = lambda id_: N.RULES[id_].name[0].lower() + N.RULES[id_].name[1:]
    rows = []
    for m in trained:
        c = cards[m]
        rows.append([f"Nowcast of {NOUNS[m]}", asks[m], "Next report", *exact(*verdicts[m][1:]), pct(100 * of[m]["held"].mean()), said(verdicts[m][0], instead(of[m], N.AVERAGE))])
        part.versions.append([f"Nowcast of {NOUNS[m]}", f"`{c['version']}`", f"`{c['dataset_version']}`", c["trained_through"], c["created_at"][:16].replace("T", " "), live.state(c, c["trained_through"])])
    part.summary = rows + part.summary
    part.minutes, part.packages, part.coded = sum(c["seconds"] for c in cards.values()) / 60, all(c.get("packages") for c in cards.values()), all(map(names_code, cards.values()))
    part.design.append(["Nowcast", min(c["train_start"][:4] for c in cards.values()), f"{FIRST} to {LAST}", f"Reports on weeks since January {SINCE}: {between(f['n'], whole)} for each series", "Every January"])
    learned = f[f["learned"]]
    part.facts = {"tests": len(learned), "raw": int(learned["raw"].sum()), "clear": int(learned["clearly_better"].sum()), "stocks": verdicts["stocks"][1] if "stocks" in trained else None}
    if "stocks" in trained:
        gain = verdicts["stocks"][1]
        part.brief.append(f"**The nowcast of the next weekly report is {'no better than simple rules' if gain <= 0 else 'a little better than simple rules' if gain < 10 else 'better than simple rules'}.** Its average miss on stocks was {pct(abs(gain))} {'smaller' if gain > 0 else 'larger'} than that of the best simple rule. "
                          f"It called the direction right in {pct(100 * of['stocks']['direction'].mean())} of cases, against {pct(100 * of['stocks']['rule_direction'].mean())} for the {rule(caller)}.")

    out = part.text
    out.append(" ".join(f"**{v[0]}** for {NOUNS[m]}{': ' + v[1] if v[1] else ''}." for m, (v, _, _) in verdicts.items()) + "\n")
    out.append(glance("What will the next weekly report show?", [
        ("For whom", "Anyone with a position over the report, or who wants to know how surprising a reported figure is"),
        ("How far ahead", "One report. The test takes the estimate as it stood one hour before the report."),
        ("What it covers", f"{len(f)} series: " + words(f"{len(x)} of {NOUNS[m]}" for m, x in of.items())),
        ("What it must beat", f"The best of {len(N.RULES)} simple rules: {words(map(rule, N.RULES))}"),
        ("How it works", explained("Nowcast")), ("Train again", f"`{command}`")]))
    out.append("### How good it is\n")
    out.append(f"The headline figures for the United States since {SINCE}:\n")
    unit = lambda r: "points" if r.unit == "%" else r.unit
    figures = lambda r: [f"{size(r.error, r.unit)} {unit(r)}", size(r.rule_error, r.unit), pct(100 * (1 - r.error / r.rule_error)) + ("*" if r.clearly_better else ""), pct(100 * (1 - r.error / r.best_error)), f"{pct(100 * r.direction)} ({pct(100 * r.rule_direction)})", f"± {size(r.half, r.unit)} ({pct(100 * r.held)})"]
    head = ["Average miss", "The best simple rule misses by", "Skill", "Skill against the rule that turned out best", "Direction right (simple rule)", "80% range (held)"]
    order = {k: i for i, k in enumerate(N.HEADLINES)}
    out.append(table(["Series", *head], [[capital(series(r.measure, r.product, r.region).removeprefix("US ")), *figures(r)] for r in sorted(f[f["key"].isin(order)].itertuples(), key=lambda r: order[r.key])]))
    out.append(f"A star marks a gain that is clearly more than luck. The direction is a rise or a fall from the last report. Beside it, in brackets, is the {rule(caller)}, because it called the direction best in {FIRST} to {LAST}.\n")
    for r in f[f["key"].isin(order) & f["learned"]].itertuples():
        own, hard = (100 * (1 - r.error / v) for v in (r.rule_error, r.best_error))
        if own >= SKILL and hard < own / 2:
            out.append(f"For {series(r.measure, r.product, r.region)}, the harder comparison matters: \"{rule(r.best)}\" turned out to be the best rule and missed by {size(r.best_error, r.unit)} {unit(r)}. Against that, the gain is {pct(hard)} and not {pct(own)}.\n")
    out.append("All series together:\n")
    cut = lambda x: [*exact(skill(x["error"], x["rule_error"]), skill(x["error"], x["best_error"])), f"{int(x['clearly_better'].sum())} of {len(x)}", f"{pct(100 * x['direction'].mean())} ({pct(100 * x['rule_direction'].mean())})", pct(100 * x["held"].mean())]
    rows = []
    if "stocks" in trained:
        s = of["stocks"]
        rows = [["**All closing stocks**", *cut(s)], *([tax.PRODUCTS[p].short, *cut(x)] for p, x in s.groupby("product", sort=False)), *([tax.REGIONS[r].name, *cut(s[s["region"] == r])] for r in REGIONS if (s["region"] == r).any())]
    if "utilization" in trained:
        rows.append(["**All refinery utilization**", *cut(of["utilization"])])
    out.append(table(["Series", "Skill", "Skill against the rule that turned out best", "Clearly better", "Direction right (simple rule)", "80% range held"], rows))
    text, squared = [], []
    for m in trained:
        errors = _nowcast_errors(past[m], of[m])
        by, tested = _nowcast_years(errors), errors[errors["year"] >= SINCE].groupby("key")[["error", "rule_error"]].agg(lambda e: float(np.sqrt((e**2).mean())))
        squared.append(f"{pct(skill(tested['error'], tested['rule_error']))} for {NOUNS[m]}")
        text.append(f"The nowcast of {NOUNS[m]} beat the simple rule in {int((by['skill'] > 0).sum())} of {len(by)} years since {by.index.min()}. Its skill was {between(by['skill'])} a year, and the 80% range held {between(by['held'])}.")
    out.append(" ".join(text) + f" {FIRST} to {LAST} are the years used for choosing.\n")
    out.append(f"The root mean squared error (RMSE) punishes large misses more. By that measure the skill since {SINCE} is {words(squared)}.\n")
    x = of[trained[0]]
    now, early = skill(x["error"], x["rule_error"]), skill(x["early_error"], x["rule_error"])
    if np.isfinite(early):
        out.append(f"Waiting for the weather and prices of the week adds {'almost nothing' if now - early < 0.5 else 'little' if now - early < 2 else 'something'}. On {NOUNS[trained[0]]}, the same models already had a skill of {pct(early, 1)} right after the previous report, against {pct(now, 1)} one hour before the new one.\n")
    out.append("### Are the chances and the 80% ranges right?\n")
    calls = [r for r in cards[trained[0]].get("calibration") or [] if r.get("n")]
    held = 100 * f["held"]
    if calls:
        off = max(100 * abs(r["said"] - r["right"]) for r in calls if r["n"] >= 100)
        out.append(f"The ranges are {fit(held.mean())}, and so are the chances." if off < 5 and fit(held.mean()) == "about right" else f"The ranges are {fit(held.mean())}. The chances were off by up to {num(off)} points.")
        out.append(f"\nBARREL gives the chance of a rise. The table asks how often the more likely direction was right since {SINCE}, over all series of {NOUNS[trained[0]]}:\n")
        out.append(table(["BARREL was this sure", "It was right in", "Estimates"], [[pct(100 * r["said"]), pct(100 * r["right"]), f"{r['n']:,}"] for r in calls], text=0))
    out.append(f"The 80% ranges held {between(held)} of outcomes, depending on the series.\n")
    out.append("### Where it fails\n")
    named = lambda x, more=False: words(series(r.measure, r.product, r.region) + (f" ({rule(r.rule)})" if more else "") for r in x.itertuples())
    if len(x := f[f["in_use"] != N.AVERAGE]):
        out.append(f"{len(x)} of {len(f)} series show a simple rule. Either the models did not beat it by {100 * V.MIN_GAIN:.0f}% in {FIRST} to {LAST}, or they lost to it in the test. The table shows what the average of models did there, before the regions are made to add up.\n")
        out.append(passed_over(_nowcast_passed(past, cards, x), rule))
        out.append(f"As with the weekly forecasts, a good result since {SINCE} does not bring the models back.\n")
        out.append("Other weak points:\n")
    if len(x := learned[~learned["clearly_better"] & ~learned["worse"]]):
        out.append(f"* **The gain could be luck for {named(x)}.**")
    if len(x := f[(f["direction"] - f["rule_direction"] < 0.02) & f["learned"]]):
        out.append(f"* **For {many(len(x), 'series', 'series')}, the nowcast told a build from a draw hardly better than the {rule(caller)} did.** There it helps with the size of the change, not with its direction. "
                   f"The shares of weeks in which each was right: {words(f'{series(r.measure, r.product, r.region)} {pct(100 * r.direction)} against {pct(100 * r.rule_direction)}' for r in x.itertuples())}.")
    out.append("* **The weekly report is itself an estimate from a sample of companies.** Part of every miss is noise in the report. No model can remove it.")
    out.append("\n### When to ignore it\n")
    unsure = [r for r in calls if r["to"] <= 0.6 + 1e-9]
    if unsure:
        out.append(f"* **The chance of a rise is between 40% and 60%.** Then the direction was right in only {pct(100 * unsure[0]['right'])} of cases. Look at the range, not at the direction.")
    out.append("* **You know something the data does not show yet,** such as a delayed cargo, a closed port or a refinery fire.")
    out.append("* **You want to know what the market expects.** BARREL has no survey of analysts, because those are not public.\n")
    moved = ' Even "No change" moves a little, because BARREL adjusts the regions until they add up to the national figure.' if (f["in_use"] == "no_change").any() else ""
    moved += SINCE_THE_TEST if f["switched"].any() else ""
    part.long.append(f"\n### Nowcast, every series\n\nResults since {SINCE}. A star marks a gain that is clearly more than luck. The brackets hold the {rule(caller)} for the direction, and the share of outcomes inside for the range.{moved}\n\n"
                     + table(["Series", "Method in use", *head], [[capital(series(r.measure, r.product, r.region)), "Average of models" if r.in_use == N.AVERAGE else N.RULES[r.in_use].name + (", since the test" if r.switched else ""), *figures(r)] for r in f.itertuples()], text=2))
    return part


def _nowcast_passed(past: dict, cards: dict, f: pd.DataFrame) -> list[dict]:
    """What the average of models did for each series that shows a simple rule. The regions are not yet made to add up."""
    rows = []
    for r in f.itertuples():
        x = past[r.measure]
        x = x[(x["key"] == r.key) & x["actual"].notna()]
        models = sum(w * x[k] for k, w in cards[r.measure]["weights"].items()) - x["actual"]
        early, late = (np.asarray(rows_) for rows_ in ((x["target_week"].dt.year >= FIRST) & (x["target_week"] <= V.CHOOSE_END), x["target_week"] >= V.TEST_START))
        rows.append({"series": series(r.measure, r.product, r.region), "switched": r.switched, "rules": [r.in_use], "tests": [beside(models.to_numpy(float), (x[r.in_use] - x["actual"]).to_numpy(float), early, late, 1)]})
    return rows


def _nowcast_directions(t: pd.DataFrame) -> tuple[str, pd.Series]:
    """The simple rule that called rises and falls best in the years used for choosing, and how often it was right in the test."""
    t = t.dropna(subset=["actual", "estimate"])
    year = t["target_week"].dt.year
    right = lambda x: pd.DataFrame({r: {k: V.direction(*(g[c].to_numpy(float) for c in ("actual", r, "no_change"))) for k, g in x.groupby("key")} for r in N.RULES if r != "no_change"}, dtype=float)
    best = right(t[year.between(FIRST, LAST)]).mean().idxmax()
    return best, right(t[year >= SINCE])[best]


def _nowcast_errors(t: pd.DataFrame, f: pd.DataFrame) -> pd.DataFrame:
    """Every stored estimate with its error and that of the simple rule chosen for the series."""
    t = t.assign(rule=t["key"].map(f.set_index("key")["rule"]), year=t["target_week"].dt.year)
    t = t[t["rule"].notna() & t["actual"].notna() & t["estimate"].notna()]
    rule = np.select([t["rule"] == r for r in N.RULES], [t[r] for r in N.RULES], np.nan)
    inside = ((t["actual"] >= t["low80"]) & (t["actual"] <= t["high80"])).where(t["low80"].notna())
    return t.assign(error=t["estimate"] - t["actual"], rule_error=rule - t["actual"], held=inside.astype(float))


def _nowcast_years(t: pd.DataFrame) -> pd.DataFrame:
    """Skill and coverage of the nowcast by year of the report week."""
    by = t.assign(error=t["error"].abs(), rule_error=t["rule_error"].abs()).groupby(["year", "key"])[["error", "rule_error", "held"]].mean()
    return pd.DataFrame({y: {"skill": skill(x["error"], x["rule_error"]), "held": 100 * x["held"].mean()} for y, x in by.groupby("year")}).T


# ---------------------------------------------------------------------------
# Fair value
# ---------------------------------------------------------------------------
def fair_value(models: Path, live: Live) -> Part:
    part, command = Part(TITLES["fairvalue"]), COMMANDS["fairvalue"]
    question, reach = "What has ULSD in New York usually cost over the Gulf Coast in conditions like these?", "The week after the report"
    stored = FV.load(models)
    if stored is None:
        part.missing(question, reach, command)
        return part
    report, w = stored.report, stored.weeks
    names, shown, verdict = {m["id"]: m["name"] for m in report["models"]}, report["model"], FV.verdict(w, report)
    scores = {(r["id"], r["period"]): r for r in FV.scores(w, [*FV.BASELINES, *names])}
    held = {(c["period"], c["level"]): c["inside"] for c in FV.coverage(w)}
    test = lambda i: scores[i, "test"]["mae"]
    against = lambda i: 100 * (1 - test(i) / test("no_change")) if test("no_change") else float("nan")
    beats, narrow = verdict["beats_no_change"], held["test", 80] is not None and held["test", 80] < 75
    lead = "**Use with care.**" if beats else "**Context only:** it does not beat \"no change\"" + (", and its range is too narrow." if narrow else ".")
    part.summary.append([part.title, question, reach, f"{pct(against(shown))} (against no change)", pct(100 * (1 - test(shown) / min(map(test, FV.BASELINES)))), pct(held["test", 80]), lead])
    state = live.state({}, report["last_week"])
    if state == "Up to date" and "data" in report and report["data"] != FV.fingerprint(FV.usable(*FV.dataset(live.repo))[0]):
        state = "Some of its figures have changed since training"
    part.versions.append([part.title, f"{names[shown]}, one file", f"`{report['dataset_version']}`", report["last_week"], report["trained_at"][:16].replace("T", " "), state])
    part.packages, part.coded = bool(report.get("packages")), names_code(report)
    part.minutes, part.facts = report["seconds"] / 60, {"range": report["design"]["range"], "kinds": len(report["design"].get("ranges_tried", [])), "held": held["test", 80], "compared": "data" in report, "beats": beats}
    d, year = report["design"], FV.TUNING_END.year + 1
    part.design.append(["Fair value", f"{pd.Timestamp(report['regression']['start']):%B %Y}", f"{pd.Timestamp(d['first_estimate']):%B %Y} to {FV.TUNING_END:%B %Y}", f"{scores[shown, 'test']['weeks']} weeks since January {year}", f"Every {d['refit_weeks']} weeks, with {d['gap_weeks']} empty weeks before the first estimate"])
    if not beats:
        part.brief.append(f"**The price model does not beat the last known price.** Fair value of the New York to Gulf Coast ULSD spread missed by {num(test(shown))} cents a gallon on average. Assuming no change missed by {num(test('no_change'))} cents. "
                          "Use it to ask whether the spread looks normal, never as a forecast.")
    out = part.text
    out.append(f"{lead} It shows what was usual in similar conditions.\n")
    out.append(glance(question, [
        ("For whom", "Traders of the arbitrage from the Gulf Coast to New York who ask whether the spread looks normal"),
        ("How far ahead", "It estimates the average spread from the day of a weekly report to the day before the next one"),
        ("What it must beat", "\"No change\", the last daily spread before the report. Three plain averages stand beside it: past year, long run and season."),
        ("How it works", explained("Fair value")), ("Train again", f"`{command}`. A data refresh also does it, if it brings new EIA figures or weather.")]))
    out.append("### How good it is\n")
    out.append(f"**{verdict['headline']}** The table gives misses in cents a gallon. The root mean squared error (RMSE) punishes large misses more.\n")
    rows = []
    for i, name in [*((k, v[0]) for k, v in FV.BASELINES.items()), *names.items()]:
        rows.append([f"**{name}** (on show)" if i == shown else name, "Model" if i in names else "Simple rule", num(scores[i, "tuning"]["mae"]), num(test(i)), num(scores[i, "test"]["rmse"]), "–" if i == "no_change" else pct(against(i))])
    out.append(table(["Estimate", "Kind", f"Average miss up to {FV.TUNING_END.year}", f"Average miss since {year}, the test", "RMSE in the test", "Skill in the test, against no change"], rows, text=2))
    small, others = lambda name: name[0].lower() + name[1:], sorted((m for m in report["models"] if m["id"] != shown), key=lambda m: m["tuning_rmse"])
    if others:
        smaller = [small(m["name"]) for m in others if scores[m["id"], "tuning"]["mae"] < scores[shown, "tuning"]["mae"] - 0.05]
        out.append(f"{names[shown]} is on show because it had the lowest RMSE in the trials up to {FV.TUNING_END.year}: {num(next(m['tuning_rmse'] for m in report['models'] if m['id'] == shown))} cents, against {words(num(m['tuning_rmse']) + ' for ' + small(m['name']) for m in others)}."
                   + (f" {capital(words(smaller))} had a smaller average miss then, but larger misses at the extremes." if smaller else "") + "\n")
    out.append("\"No change\" has an advantage: a trader sees the last price at once, but EIA posts it days later, so the models do not have it. The plain averages also hold a few days that EIA had not posted, but that changes an average over a year or more very little. So they are the fairer comparison:\n")
    closing = [p for p in verdict["points"] if "aps to fair value" in p]
    out += [f"* {'The model on show' + p[2:] if p.startswith('It ') else p}" for p in verdict["points"][1:-1] if p not in closing and not p.startswith("The 80% range")]
    if closing:
        out.append("\n### Does the spread move back to fair value?\n")
        out += closing
    out.append("\n### Are the 80% ranges right?\n")
    inside = ((w["spread"] >= w["low80"]) & (w["spread"] <= w["high80"])).where(w["low80"].notna() & w["spread"].notna()).astype(float)
    by = {int(y): 100 * float(v) for y, v in inside.groupby(w.index.year).mean().dropna().items()}
    wide = {k: float((w["high80"] - w["low80"])[belongs(w.index)].mean()) for k, belongs in FV.PERIODS.items()}
    thin = held["test", 95] is not None and held["test", 95] < 92
    out.append(f"{'No, they are too narrow.' if narrow else 'Yes, about right. But the 95% range is too narrow.' if thin else 'Yes, about right.'} A range comes from the model's own errors in the last {d['range']['weeks']} weeks." + (" It widens when the spread has been moving more." if d["range"]["power"] else "")
               + (" It also learns from its misses: it widens a little after a week outside, and narrows slightly after a week inside." if d["range"].get("step") else "") + "\n")
    out.append(f"In the test, the 80% range held {pct(held['test', 80])} and the 95% range {pct(held['test', 95])}. On the years used for choosing, it was {pct(held['tuning', 80])} and {pct(held['tuning', 95])}. "
               f"The 80% range was {num(wide['test'])} cents wide on average in the test, from its low end to its high end, and {num(wide['tuning'])} cents before. By year:\n")
    errors = {y["year"]: y for y in FV.by_year(w, shown)}
    span = [y for y in by if y in errors]
    out.append(table(["Year", *map(str, span)], [["80% range held", *(pct(by[y]) for y in span)], ["Average miss of the model", *(num(errors[y]["model"]) for y in span)], ["Average miss of no change", *(num(errors[y]["no_change"]) for y in span)]]))
    out.append("### Where it fails\n")
    checks = [(c["ok"], f"* **{c['title']}** {c['text'].replace(' The ranges around the effects allow for this.', '').replace('We rebuilt', 'BARREL rebuilt')}") for c in FV.checks(report)]
    out += [text for ok, text in checks if not ok]
    if any(ok for ok, _ in checks):
        out.append("\nTwo more checks:\n" if sum(ok for ok, _ in checks) == 2 else "\nOther checks:\n")
        out += [text for ok, text in checks if ok]
    calm, wild = (f(errors[y]["model"] for y in span if y >= year) for f in (min, max))
    out.append("\n### When to ignore it\n")
    out.append("* **You want a forecast or a trading signal.** A gap to fair value is neither. It has not been tested as a trading rule.")
    out.append(f"* **Prices move fast.** The average miss was {num(calm)} cents in the calmest test year and {num(wild)} cents in the wildest.")
    out.append("* **Freight, pipeline space or a change of grade drives the spread.** The model has no input for them.\n")
    return part


# ---------------------------------------------------------------------------
# Signals: regimes, analogs, unusual combinations, tightness
# ---------------------------------------------------------------------------
def read_json(path: Path) -> dict | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def signal_version(part: Part, name: str, stamps: list[dict], live: Live, state: str | None = None) -> None:
    """Signals have no version name. The dataset and the training time identify them."""
    data, through, made = ({s[k] for s in stamps} for k in ("dataset", "trained_to", "created_at"))
    part.versions.append([name, "One file" if len(stamps) == 1 else f"{len(stamps)} models", ", ".join(f"`{d}`" for d in sorted(data)), min(through), max(made)[:16].replace("T", " "), state or live.state({}, min(through))])


def regime_part(folder: Path, live: Live) -> Part:
    part, command = Part(TITLES["regimes"]), COMMANDS["signals"]
    question = "Which kind of market is this, and how long do such spells last?"
    found = {p: read_json(folder / f"regimes_{p.lower()}.json") for p in tax.CORE_PRODUCTS}
    markets = {(p, r): j["models"][r] for p, j in found.items() if j for r in sorted(j["models"], key=REGIONS.index)}
    if not markets:
        part.missing(question, "The present", command)
        return part
    if any("search" not in m["refits"][-1] for m in markets.values()):
        part.summary.append([part.title, question, "The present", "–", "–", "–", "**Do not use it yet:** the method has changed since these models were trained."])
        signal_version(part, part.title, list(markets.values()), live, "The method has changed since. Train again.")
        part.text.append(f"The stored regimes come from an older method, which did not check whether another set of regimes fits as well. Run `{command}`.\n")
        return part
    total, rated = len(markets), Counter(m["stability"]["verdict"] for m in markets.values())
    named = lambda some: words(market(*k) for k in some)
    fair, unstable = ([k for k, m in markets.items() if m["stability"]["verdict"] == name] for name in ("fairly stable", "unstable"))
    part.facts = {"unstable": named(unstable)}
    part.summary.append([part.title, question, "The present", "Not a forecast, so there is nothing to beat", "–", "None given",
                         f"**Context only:** a description. Rated {words(f'{v} in {rated[v]}' for v in ('stable', 'fairly stable', 'unstable') if rated[v])} of {total} markets."
                         + (f" Do not rely on it for {named(unstable)}." if unstable else "")])
    newest = max(m["refits"][-1]["cutoff"] for m in markets.values())
    signal_version(part, part.title, list(markets.values()), live, f"Fitted once a year, last on weeks up to {day(newest)}")
    part.design.append([part.title, f"{regimes.DATA_START.year}", "The number of regimes, from the training weeks. The other settings are set by hand.",
                        f"{between((len(m['refits']) for m in markets.values()), whole)} yearly fits for each market", "Every year-end"])
    typical, worst = (np.array([m["stability"][k] or np.nan for m in markets.values()], dtype=float) for k in ("same_state_median", "same_state_worst"))
    low = min(markets, key=lambda k: markets[k]["stability"]["same_state_worst"] or 100)
    counts = [m["stability"]["states_by_refit"] for m in markets.values()]
    lasting = [k for k, m in markets.items() if (1 / (1 - np.diag(m["refits"][-1]["transitions"]))).min() > 52]          # expected length of every regime, in weeks
    search = {k: m["refits"][-1]["search"] for k, m in markets.items()}
    starts, clear = max(x["starts"] for x in search.values()), sum(regimes.settled(x["gap"], x["starts_that_agree"]) for x in search.values())
    behind = lambda least, most: [k for k, x in search.items() if x["gap"] is not None and least <= x["gap"] < most]
    rivals, close = behind(-np.inf, regimes.SLIGHT), behind(regimes.SLIGHT, regimes.CLEAR)

    out = part.text
    out.append("**Context only.** A regime is a name for the present, not a forecast. The true regime of a market is published nowhere, so nothing here can be right or wrong. "
               "The tests ask two smaller questions. Does the model tell the same story when it learns from one more year? Does the data point to one set of regimes, or does another set fit as well?\n")
    out.append(glance(question, [
        ("For whom", "Readers who want one label for the state of a market, and how long such spells have lasted"), ("How far ahead", "Not at all. It describes the latest week."),
        ("What it covers", f"{total} markets: gasoline, distillate, jet fuel and crude, in the United States and the five PADDs"),
        ("What it was compared with", f"Itself: each yearly fit against the one before, and {starts} fits from random starting points against each other"),
        ("How it works", explained("regimes") + ". It also reports a test against plain clustering."), ("Train again", f"`{command}`")]))
    out.append("### How far to trust it\n")
    out.append(f"BARREL rates {rated['stable']} of {total} markets as stable" + (f" and {len(fair)} as fairly stable: {named(fair)}" if fair else "") + "."
               + (f" It rates {len(unstable)} as unstable: {named(unstable)}. Do not rely on the regime there." if unstable else " None is unstable.") + " The [long table](#regimes-every-market) has every market.\n")
    out.append(_regime_rating(starts))
    out.append(f"**Through time.** In a typical fit, {between(typical)} of the earlier weeks kept their regime, depending on the market. In the worst single fit it was {pct(np.nanmin(worst))} ({market(*low)}).\n")
    out.append(f"**Against other sets.** {clear} of {total} markets pass this test in full." + (f" For {named(rivals)}, another set of regimes fits the same weeks about as well." if rivals else "") + (f" For {named(close)}, the next best set fits only a little worse." if close else "") + "\n")
    out.append("### Where it fails\n")
    out.append(f"* **Each new year can redraw the past.** In {sum(len(set(c)) > 1 for c in counts)} of {total} markets, the number of regimes changed at least once.")
    if two := sum(c[-1] == 2 for c in counts):
        out.append(f"* **The regimes are broad.** {two} of {total} markets have only two, because the data does not support more.")
    if lasting:
        out.append(f"* **Some markets change regime very rarely.** For {named(lasting)}, the model expects every regime to last more than a year. There the label says little about recent weeks.")
    out.append("* **The probabilities look surer than they should.** The model assumes that the weeks within a regime are independent, and they are not.")
    out.append("\n### When to ignore it\n")
    out.append("* **You want to know what comes next.** The usual length of a regime comes from a few past spells. It is not a forecast.")
    out.append("* **The market is rated unstable,** or BARREL says that the name does not fit today's stocks.")
    out.append("* **The regime changed at the turn of a year.** The new fit may have moved the border between regimes, not the market.\n")
    part.long.append(f"\n### Regimes, every market\n\n\"Kept\" is the share of earlier weeks that kept their regime in a yearly fit. \"Starts\" is the share of the {starts} random starts that found these regimes. "
                     "\"Lead\" is the distance to the next best set of the same size, in points of the BIC.\n\n" + table(
        ["Product", "Region", "Rating", "Regimes now", "Yearly fits", "Kept, typical fit", "Kept, worst fit", "Starts", "Lead"],
        [[tax.PRODUCTS[p].short, tax.REGIONS[r].name, capital(m["stability"]["verdict"]), len(m["refits"][-1]["ids"]), len(m["refits"]), pct(m["stability"]["same_state_median"]), pct(m["stability"]["same_state_worst"]),
          pct(search[p, r]["starts_that_agree"]), "No other set" if search[p, r]["gap"] is None else num(search[p, r]["gap"])] for (p, r), m in markets.items()], text=3))
    return part


def _regime_rating(starts: int) -> str:
    """What the rating asks for. The limits are read from the rule itself, so that the words cannot differ from it."""
    least = lambda passes: next(v for v in range(101) if passes(v))
    typical, worst, fair = least(lambda v: regimes.rating(v, 100) == "stable"), least(lambda v: regimes.rating(100, v) == "stable"), least(lambda v: regimes.rating(v, 0) != "unstable")
    return "The rating rests on two tests:\n\n" + table(["Test", "Stable", "Fairly stable"], [
        ["Through time: how many earlier weeks keep their regime in a yearly fit?", f"At least {typical}% in a typical fit and {worst}% in the worst one", f"At least {fair}% in a typical fit"],
        [f"Against other sets: how many of {starts} random starts find the same regimes, and how much better do these fit than any other set of the same size?", f"At least {regimes.FOUND:.0f}% of the starts, and a lead of {regimes.CLEAR:.0f} points", f"A lead of {regimes.SLIGHT:.0f} points"]], text=3
    ) + "\nThe points are those of the Bayesian information criterion (BIC), a measure of fit. A lead of 6 is strong evidence for one set. A lead of less than 2 says almost nothing.\n"


def analog_part(folder: Path, live: Live) -> Part:
    part, command, test = Part(TITLES["analogs"]), COMMANDS["signals"], read_json(folder / "analogs_test.json")
    question, reach = "When did this market last look like this, and what followed?", f"{words(map(str, analogs.HORIZONS))} weeks"
    if not test:
        part.missing(question, reach, command)
        return part
    t, s = pd.DataFrame([r for rows in test["markets"].values() for r in rows]), test["settings"]
    count = lambda x, column, value: int((x[column] == value).sum())
    good, rule_good, rule_bad = count(t, "result", "better"), count(t, "rule_result", "better"), count(t, "rule_result", "worse")
    part.summary.append([part.title, question, reach, f"Range of outcomes: better in {good} of {len(t)} tests. Single guess: better in {rule_good}, worse in {rule_bad}", "–", "Not measured", "**Context only:** history, not a forecast."])
    signal_version(part, "Test of the analogs", [test], live)
    part.design.append([part.title, f"{analogs.DATA_START.year}", "Nothing. The settings are set by hand.", f"Every {'second' if s['step_weeks'] == 2 else str(s['step_weeks']) + 'th'} week: {between(t['tests'], whole)} dates for each test", f"Nothing is fitted in advance. The last {analogs.EMBARGO_WEEKS} weeks cannot match."])
    part.facts = {"tests": len(t), "better": rule_good, "worse": rule_bad}
    name = {"stocks": "Stocks against normal", "price": "Spot price", "spread": "Price spread"}
    out = part.text
    out.append(f"**Context only.** Similar weeks give examples, not odds. The range of what followed them was a better guide than that of all earlier weeks in {good} of {len(t)} tests. The middle outcome (median) was a worse guess than a simple rule in {rule_bad}.\n")
    out.append(glance(question, [
        ("For whom", "Readers who want examples from the past beside the present"), ("How far ahead", f"What followed {reach} after each match"),
        ("What it covers", f"{len(test['markets'])} markets, and for each one stocks, a spot price and a price spread"),
        ("What it must beat", "For the range of outcomes: all earlier weeks. For a single guess: stocks drift back to normal and prices stay where they are."),
        ("How it works", explained("analogs") + ". It also reports tests of other ways to find similar weeks."), ("Test again", f"`{command}`")]))
    out.append("### How good it is\n")
    out.append(f"Each test covers one market, one result and one time span, with the {s['analogs']} closest weeks. \"Better\" and \"worse\" mean clearly so, after the correction for {len(t)} comparisons.\n")
    out.append(table(["What followed", "After", "Tests", "Range better", "Range worse", "Range, median skill", "Guess better", "Guess worse", "Guess, median skill"], [
        [name[measure], ahead(h), len(x), count(x, "result", "better"), count(x, "result", "worse"), pct(x["skill"].median()), count(x, "rule_result", "better"), count(x, "rule_result", "worse"), pct(x["rule_skill"].median())]
        for (measure, h), x in t.groupby(["measure", "weeks"], sort=False)], text=2))
    out.append("### Are the ranges right?\n")
    out.append("This was not measured. BARREL shows the 10th and 90th percentile of what followed. The test rates the whole range with one score, the continuous ranked probability score. It does not count how often the outcome fell between the two percentiles.\n")
    out.append("### Where it fails\n")
    out.append("* **As a forecast.** The table shows it.")
    out.append("* **When the present is new.** The method always returns its closest weeks, even if none is close. BARREL shows how close they are.")
    out.append("* **On news and on the forward curve.** The method sees neither. EIA's futures prices end in April 2024.")
    out.append("\n### When to ignore it\n")
    out.append("* **You need a number for a decision.** For stocks, use the weekly forecasts. BARREL has no price forecast.")
    out.append("* **The match quality is weak,** or most matches come from one unusual period.\n")
    cell = lambda x, column, value: " / ".join(str(count(x[x["measure"] == m], column, value)) for m in name)
    part.long.append(f"\n### Analogs, every market\n\nNumber of clear results out of {len(analogs.HORIZONS)}, in the order stocks / price / spread.\n\n" + table(["Product", "Region", "Range better", "Guess better", "Guess worse"], [
        [tax.PRODUCTS[p].short, tax.REGIONS[r].name, cell(x, "result", "better"), cell(x, "rule_result", "better"), cell(x, "rule_result", "worse")] for (p, r), x in t.groupby(["product", "region"], sort=False)], text=2))
    return part


def combination_part(folder: Path, live: Live) -> Part:
    part, command, test = Part(TITLES["combinations"]), COMMANDS["signals"], read_json(folder / "combinations.json")
    question = "In which weeks is the mix of all figures of a region odd?"
    if not test:
        part.missing(question, "The present", command)
        return part
    r = test["regions"]
    share = [x["share_above_entry"] for x in r.values()]
    part.summary.append([part.title, question, "The present", "Cannot be tested: no list of truly odd weeks exists", "–", "None given", "**Context only:** a prompt to look closer."])
    signal_version(part, part.title, [test], live)
    part.design.append([part.title, test["settings"]["first_training_week"][:4], "Nothing. The settings are set by hand.",
                        f"{between((len(x['dates']) for x in r.values()), whole)} weeks since {pd.Timestamp(min(x['dates'][0] for x in r.values())):%B %Y}, each scored by a model that had not seen it", "Every year-end"])
    out = part.text
    out.append("**Context only.** An alert of this kind is a prompt to look closer. No list of truly odd weeks exists, so right and wrong alerts cannot be counted. What can be tested is whether the method agrees with itself.\n")
    out.append(glance(question, [
        ("For whom", "Analysts who want to know where to look first after a report"), ("How far ahead", "Not at all. It judges the latest week."),
        ("What it covers", f"{len(r)} regions, with {between((x['features'] for x in r.values()), whole)} measures each"),
        ("What it was compared with", "Itself: the same weeks scored by the next yearly fit, and by a fit with another random start"),
        ("How it works", explained("Alerts") + ". The other two kinds of alert there are fixed rules, not trained models."), ("Train again", f"`{command}`")]))
    out.append("### How steady it is\n")
    out.append("Agreement is a rank correlation: 1 means the same order of weeks, from the most ordinary to the oddest.\n")
    out.append(table(["Region", "Weeks scored", "Weeks at the alert level", "Agreement between yearly fits", "Agreement between random starts"],
                     [[tax.REGIONS[k].name, len(x["dates"]), pct(x["share_above_entry"], 1), num(x["refit_agreement"], 2), num(x["seed_agreement"], 2)] for k, x in r.items()]))
    out.append(f"An alert opens at the {anomalies.MIX_ENTER:.0f}th percentile of earlier scores. If markets never changed, about {100 - anomalies.MIX_ENTER:.0f}% of weeks would reach it. In fact {between(share, lambda v: pct(v, 1))} did.\n")
    out.append("### Where it fails, and when to ignore it\n")
    out.append("* **It does not say why.** It names the measures that make the week odd, not the cause.")
    out.append("* **One odd week can be noise in a sample survey.** Wait for the next report before you act on it.")
    out.append("* **It learns from the past.** Something odd that lasts for years becomes ordinary after the next yearly fits.\n")
    return part


def tightness_part(folder: Path, live: Live) -> Part:
    part, command, test = Part(TITLES["tightness"]), COMMANDS["signals"], read_json(folder / "tightness_test.json")
    question = "How tight is this market against the last five years?"
    if not test:
        part.missing(question, "The present", command)
        return part
    s, h = test["summary"], test["horizon_weeks"]
    price, now = s["next_price"], s["spread_now"]
    part.summary.append([part.title, question, "The present", f"A high score came before higher prices over {h} weeks in {price['clearly_positive']} of {price['markets']} markets", "–", "None given", "**Context only:** a summary of today's figures."])
    signal_version(part, "Test of the tightness score", [test], live)
    links = [m[k]["weeks"] for m in test["markets"].values() for k in s if m[k]["low"] is not None]
    part.design.append([part.title, "The five years before each week", "Nothing. The weights are a judgement.", f"{between(links, whole)} weeks for each market", "Nothing to fit"])
    out = part.text
    out.append("**Context only.** The score is a weighted average of seasonal percentiles. Nothing in it is trained, so there is no model to validate. One question still deserves a test: does a tight market mean higher prices later?\n")
    out.append(glance(question, [
        ("For whom", "Readers who want one number for how tight a market is, and why"), ("How far ahead", "Not at all. It describes the latest week."),
        ("What it was compared with", f"Spot prices and price spreads, at the same time and over the next {h} weeks"), ("How it works", explained("Tightness")), ("Test again", f"`{command}`")]))
    out.append("### What the test says\n")
    out.append(f"{'No.' if price['clearly_positive'] <= price['clearly_negative'] else 'Sometimes.'} Clearly higher prices followed a high score in {price['clearly_positive']} of {price['markets']} markets, and clearly lower prices in {price['clearly_negative']}. Rank correlation with the score:\n")
    label = {"next_price": f"Change of the spot price over the next {h} weeks", "next_spread": f"Change of the price spread over the next {h} weeks", "spread_now": "Price spread at the same time, against its season"}
    out.append(table(["Compared with", "Markets", "Clearly positive", "Clearly negative", "Median correlation"], [[label[k], v["markets"], v["clearly_positive"], v["clearly_negative"], num(v["median"], 2)] for k, v in s.items()]))
    out.append(f"The score does go with the spread of the day in {now['clearly_positive']} of {now['markets']} markets, so it says something about conditions now. \"Clearly\" means that a 95% range leaves out zero. The range comes from resampling blocks of 26 weeks, because neighbouring weeks are alike. It is not corrected for the number of markets.\n")
    reverse = {key: m["spread"] for key, m in test["markets"].items() if m["spread_now"]["high"] is not None and m["spread_now"]["high"] < 0}
    if reverse:
        out.append(f"The link runs the other way for {words(market(*k.split('.')) for k in reverse)}." + (" There the spread is WTI less Brent, so a tight score went with a weaker WTI." if set(reverse.values()) == {"WTI less Brent"} else "") + "\n")
    out += _more_inputs(test.get("inputs") or {}, h)
    out.append("### When to ignore it\n")
    out.append("* **You want a price view.** The test finds none.")
    out.append("* **A trend has lasted for years.** The score compares with the last five years. Steadily rising crude output, for example, holds one part of the score near its end.")
    out.append("* **The score changes with the weights.** They are a judgement. BARREL shows the range under other weights.\n")
    cell = lambda x: "–" if x["correlation"] is None else f"{num(x['correlation'], 2)} ({num(x['low'], 2)} to {num(x['high'], 2)})"
    part.long.append("\n### Tightness score, every market\n\nRank correlation with a 95% range.\n\n" + table(["Product", "Region", f"Price, next {h} weeks", f"Spread, next {h} weeks", "Spread at the same time"], [
        [tax.PRODUCTS[p].short, tax.REGIONS[r].name, *(cell(m[k]) for k in label)] for key, m in test["markets"].items() for p, r in [key.split(".")]], text=2))
    return part


def _more_inputs(tried: dict, weeks: int) -> list[str]:
    """What changes if a reading that the score leaves out gets part of the weight."""
    if not tried:
        return []
    label = {"utilization": "Refinery utilization", "dependence": "Dependence on other regions", "disruptions": "Recent disruptions", "price": "Regional price spread"}
    cell = lambda x: "Not tested: it is the spread itself" if not x else f"{x['firmer']} up, {x['weaker']} down, of {x['tests']}"
    later = [x["next_price"] for x in tried.values() if x["next_price"]]
    up, tests = sum(x["firmer"] for x in later), sum(x["tests"] for x in later)
    largest = max(abs(m["next_price"]["change"]) for x in tried.values() for m in x["markets"].values() if m["next_price"]["change"] is not None)
    return ["### Would more inputs help?\n", f"BARREL shows {len(tried)} more readings beside the score. The test gave each one {next(iter(tried.values()))['weight']:.0f}% of the weight and looked at what changes. \"Up\" and \"down\" count the markets in which a correlation clearly rises or falls.\n",
            table(["Reading", "Typical change of the score", "Weeks in another band", f"Correlation with prices over the next {weeks} weeks", "Correlation with the spread of the day"], [
                [label.get(k, k), f"{num(x['move'])} points", pct(x["other_band"]), cell(x["next_price"]), cell(x["spread_now"])] for k, x in tried.items()]),
            f"A clearly higher correlation with later prices appeared in {up} of {tests} cases. Luck alone would give about {max(1, round(tests * LUCK / 2))}. The largest change in any market was {num(largest, 2)}. "
            + ("So none of them turns the score into a price signal. " if up <= tests * LUCK else "So some of them may be worth a closer look. ") + f"{explained('Tightness')} gives the reason for leaving out each one.\n"]


# ---------------------------------------------------------------------------
# How the tests work
# ---------------------------------------------------------------------------
def design(parts: dict[str, Part]) -> str:
    facts, near, last, out = parts["weekly"].facts, parts["nowcast"].facts, HORIZONS[-1], []
    out.append("### Only what was public counts\n")
    out.append("Every test walks through history (a walk-forward test). At each step a model learns from, and sees, only what was public at that moment. Then its result is compared with what was published later.\n")
    out.append(table(["Data", "Counts as public"], [
        ["Weekly report", f"At its release, normally Wednesday at 10:30 a.m. Eastern, five days after the week ends. Holidays move it ({explained('Rules that hold')})."],
        ["Monthly balance", "At EIA's monthly release, about two months after the month"],
        ["Daily spot prices", "On the third business day after the price, at 1 p.m. This is an assumption, because EIA does not say when it posts them."],
        ["Weather", "Two days after the day. In the forecasts, days that are not public yet count as normal."]], text=2))
    out.append("Three details matter:\n")
    out.append(f"* **No lesson from the future.** A model learns from a past week only if its outcome was public when the model was fitted. So a model for {last} weeks ahead never learns from the {last} weeks before the fit. Such a gap is called an embargo. Fair value leaves {FV.GAP} more weeks empty.")
    out.append("* **No outcome that was already known.** In June 2022 and in November 2023, EIA published two weekly reports together. The nowcast and the forecasts for 1 week ahead leave out the second week of each pair.")
    out.append(f"* **Ranges use old errors only.** The 80% range of a forecast comes from the method's own past errors at the same horizon. Only errors that were known when the forecast was made count. "
               f"The weekly forecasts and the nowcast use the last {V.ERROR_WEEKS} weeks, but at least {V.MIN_ERRORS}. The monthly balance uses the last {F.ERRORS} from the same part of the month, but at least {F.MIN_ERRORS}" + (f", and fair value the last {parts['fairvalue'].facts['range']['weeks']} weeks" if parts["fairvalue"].facts else "") + ".\n")
    out.append(f"Normal weather is the average of the years before, on the level that the source had at the time ({explained('Weather')}). Until 30 December 2026, fair value used a normal that knew later years.\n")
    if years := [r for p in parts.values() for r in p.design]:
        out.append("### Which years did what\n")
        out.append(table(["Model", "Learns from data since", "Settings chosen on", "Tested on", "Fitted again"], years, text=5))
    out.append("The results describe a method that is fitted again and again, not one fit. After the test, the weekly forecasts, the nowcast and the unusual combinations were fitted once more on all data for daily use. That last fit has no test of its own, because no later data exists.\n")
    out.append("### How a method is chosen before the test\n")
    out.append("For the weekly forecasts:\n")
    out.append(f"1. Every model and every simple rule forecasts {FIRST} to {LAST}. Those years choose the penalty of the ridge regression, and then the three best methods for each measure and horizon. The forecast is the average of these three. "
               "All other settings were fixed in advance or are learned in each yearly fit.")
    out.append(f"2. A series uses this average only if it beat the best simple rule by at least {100 * V.MIN_GAIN:.0f}% in those years, over all horizons together. Otherwise it uses the simple rule.")
    out.append(f"3. The years from {SINCE} are then forecast with these choices fixed. A forecast made in late {LAST} for a week in {SINCE} belongs to neither period.")
    n = facts.get("switched", 0)
    out.append(f"4. If the simple rule won in the test, the live forecast changes to the rule{f' ({n} of the weekly series)' if n else ''}. The tables here keep the result of the method chosen before the test.\n")
    out.append(f"The steps themselves were settled inside {FIRST} to {LAST}: trials chose on 2015 to 2018 and checked on 2019 to 2021. The average of three held up better than one winner for each series.\n")
    out.append(f"The nowcast works in the same way, with a weighted average of up to three models. The monthly balance picks one of {F.CANDIDATES} simple patterns for each line. Fair value picks the model with the lowest root mean squared error.\n")
    out.append("### \"Best simple rule\" means the one chosen before the test\n")
    out.append(f"For each series and horizon, it is the rule with the smallest average miss in {FIRST} to {LAST}. A trader could have picked it at the time. This document also shows the skill against the rule that turned out best since {SINCE}. "
               "That is a harder comparison, because nobody could have known the winner. BARREL's sentences on the screen use it. For fair value the rule is always \"no change\".\n")
    if facts:
        out.append("### Forecasts overlap, so there is less evidence than it seems\n")
        out.append(f"A new forecast starts every week. Two forecasts for {last} weeks ahead that start one week apart share {last - 1} of their {last} weeks. So they succeed or fail together.\n")
        rows = []
        for h, dates in facts["dates"].items():
            luck = 196 * np.sqrt(0.8 * 0.2 * h / dates)
            rows.append([ahead(h), whole(dates), whole(dates / h), f"{pct(80 - luck)} to {pct(min(80 + luck, 100))}"])
        out.append(table(["Horizon", "Forecasts for each series", "Periods that do not overlap", "What a sound 80% range can hold"], rows))
        out.append(f"The last column is for one series, in 95 cases out of 100. So one series that held 70% at {last} weeks proves little. An average over many series says more.\n")
        pooled = adjusted(pd.Series([1.0 if p is None else p for p in facts["pooled"].values()], index=pd.MultiIndex.from_tuples(facts["pooled"])))
        lost = [f"{NOUNS[m]} {ahead(h)} ahead" for (m, h), p in pooled.items() if p >= LUCK]
        lags = lambda show: words(str(show(h) - 1) for h in HORIZONS)
        out.append("The test for luck allows for this overlap. It is the Diebold-Mariano test on absolute errors, with Newey-West weights and the small-sample correction of Harvey, Leybourne and Newbold. Two further checks:\n")
        out.append(f"* **Longer memory.** The test normally looks back one week less than the horizon: {lags(lambda h: h)} weeks. With {lags(longer)} weeks, {facts['double']} weekly forecasts are clearly better than the rule, against {facts['clear']} before.")
        out.append(f"* **Related series.** Neighbouring regions share their surprises. For this check, all series of one measure are averaged in each week, so that they count once. The gain is then clear in {len(pooled) - len(lost)} of {len(pooled)} cases"
                   + (f". The exception{'s are' if len(lost) > 1 else ' is'} {words(lost)}" if lost else "") + ".\n")
        out.append("### Many comparisons give false alarms\n")
        out.append(f"The weekly forecasts alone make {facts['tests']} comparisons with a simple rule. If no model had any skill, about {max(1, round(facts['tests'] * LUCK / 2))} of them would still look better with p < {LUCK:.2f} in this two-sided test. "
                   f"So \"clearly better\" means p < {LUCK:.2f} after the correction of Benjamini and Hochberg, for the weekly forecasts, the nowcast and the analogs. It holds the expected share of false alarms among the clear results to {pct(100 * LUCK)}.\n")
        rows = [["Weekly forecasts", facts["tests"], facts["raw"], facts["clear"]]] + ([["Nowcast", near["tests"], near["raw"], near["clear"]]] if near else [])
        out.append(table(["Models", "Comparisons", f"Better with p < {LUCK:.2f}", "Still clear after the correction"], rows))
        out.append(f"The forecast screen uses the harder comparison, with the rule that turned out best, and the same correction. There, {facts['beat_all']} of {facts['forecasts']} weekly forecasts beat every simple rule, and {facts['left_all']} of them clearly. Without the correction, it would be {facts['clear_all']}.\n")
    out.append("### EIA revises its data, and the tests use today's figures\n")
    out.append("EIA corrects figures after it first publishes them. Its archive of past weekly reports is closed to automated tools, so BARREL cannot rebuild what a trader saw on the day. "
               "Every test therefore uses today's figures with the original release dates. In real time, some inputs and outcomes looked different. How much that changes the results is not known.\n")
    out.append(_vintages())
    out.append("### The pandemic\n")
    out.append(_pandemic(facts))
    out.append("### What was already known about the test years\n")
    out.append("A test is fully honest only the first time. These results had been seen before the final test:\n")
    out.append(f"* **Weekly stocks.** An earlier version chose a method for each horizon. Its stock results since {SINCE} had been seen once before that rule was replaced. Trials on {FIRST} to {LAST} alone decided the change.")
    out.append("* **Monthly balance.** Its first test results had been seen before the release calendar and the code were changed. The test was then run again. The skill was 17.6% both times for closing stocks, and 11.4% and then 11.1% for flows. "
               "Rules that take over a line after the test were picked on the test years, so the results here are those of the pattern before.")
    out.append(f"* **Nowcast.** The weekly forecasts use the same kinds of model, and their results since {SINCE} were known.")
    out.append(f"* **Weather normal.** On 30 December 2026, the weekly forecasts, the nowcast and fair value got a normal that follows a change at the source. Their test results had been seen with the old one, and both were compared. They hardly differ ({explained('Weather')}).")
    if fair := parts["fairvalue"].facts:
        before = "Three earlier kinds of 80% range held only 64% to 69%" if "step" in fair["range"] else "Two earlier kinds of 80% range held only 69% and 64%"
        out.append(f"* **Fair value.** {before} of the test weeks. The present one was then chosen from {fair['kinds']} kinds, on data up to {FV.TUNING_END.year}."
                   + ("" if fair["held"] is None else f" It held {pct(fair['held'])}, so it is no better." if fair["held"] < 72 else f" It held {pct(fair['held'])}. But those weeks were no longer new, so this is not independent proof."))
    if parts["regimes"].facts:
        out.append("* **Regimes.** The rules for the number of regimes and for the rating were settled after trials on the same weeks that the ratings describe. So a good rating is no independent proof.")
    out.append(f"\nThe trials that shaped the inputs, the tree settings and the averages of the weekly forecasts and the nowcast used only {FIRST} to {LAST}. Their scripts are not part of the project, so you cannot check that here.\n")
    out.append(f"Automated tests guard the rules in this section. The [list](#{anchor(GUARDED)}) is at the end.\n")
    return "\n".join(out)


def _vintages() -> str:
    copies = sorted(get_settings().vintages_dir.glob("weekly_*.parquet"))
    if not copies:
        return "BARREL keeps its own copy of each weekly report that it downloads. It holds none yet.\n"
    weeks = sorted({pd.Timestamp(p.stem.split("_")[1]) for p in copies})
    held = f"one copy, of the report for the week ending {day(weeks[0])}. Revisions can be measured from the second copy on" if len(copies) == 1 else f"{len(copies)} copies, for weeks ending {day(weeks[0])} to {day(weeks[-1])}"
    return f"BARREL now keeps its own copy of each weekly report that it downloads. It holds {held}.\n"


def _pandemic(facts: dict) -> str:
    out = ["No model leaves the pandemic out. It affects them in different ways:\n",
           "* **Weekly forecasts, nowcast and monthly balance:** 2020 and 2021 lie in the years used for choosing, not in the test. When the weekly models and the nowcast learn, extreme values are capped to limit their pull. The weights of the nowcast leave out the largest 1% of moves.",
           "* **Fair value:** 2020 and 2021 lie in the test.",
           "* **Regimes and unusual combinations:** each week is judged by a model fitted at the end of an earlier year. From the end of 2020, the pandemic is part of what the models learn from.",
           "* **Five-year averages** hold 2020 until 2025. That could make the simple rules look worse than usual, and the models better."]
    years = facts.get("years")
    s = years[years["measure"] == "stocks"] if years is not None else pd.DataFrame()
    if len(s):
        newest = int(s["year"].max())
        before, after = several_years(s[s["year"] < 2020]), several_years(s[s["year"] >= SINCE])
        clean = several_years(s[s["year"] == newest]) if newest >= 2026 else {}
        say = lambda x: words(pct(v) for v in x.values())
        text = f"The last point can be checked. For closing stocks, the skill at {words(map(str, before))} weeks was {say(before)} in {FIRST} to 2019, and {say(after)} since {SINCE}."
        text += f" In {newest}, when the five-year average no longer held 2020, it was {say(clean)}." if clean else ""
        text += " So the gain does not depend on a distorted average." if all(before[h] > 0.6 * after[h] for h in before) and all(v > 0 for v in clean.values()) else ""
        out.append(f"\n{text}")
    return "\n".join(out) + "\n"


def _guards() -> str:
    folder, rows = ROOT / "backend" / "tests", []
    for proves, file, name in GUARDS:
        path = folder / file
        if path.exists() and re.search(rf"^def {name}\(", path.read_text(encoding="utf-8"), re.M):
            rows.append([proves, f"`{file}::{name}`"])
        else:
            print(f"  A test named in the document no longer exists: {file}::{name}")
    return (f"\n### {GUARDED}\n\nRun them with `./test.ps1 -Only backend`. Some use made-up data. The others check samples of the real data or of the trained models, and are skipped without them.\n\n"
            + table(["What it checks", "Test in `backend/tests/`"], rows, text=2))


# ---------------------------------------------------------------------------
# Versions, live record, gaps
# ---------------------------------------------------------------------------
def versions(parts: dict[str, Part], live: Live, balance: Registry) -> str:
    out = [f"The live dataset is `{live.version}`. Its newest week ends on {day(live.week)}. Times are UTC.\n" if live.repo else "There is no dataset on this computer.\n"]
    rows = [r for p in parts.values() for r in p.versions]
    out.append(table(["Model", "Version", "Trained on dataset", "Data up to", "Trained at", "State"], rows, text=6))
    compared = ["weekly forecasts", *(["monthly balance"] if parts["monthly"].facts.get("compared") else []), "nowcast", *(["fair value"] if parts["fairvalue"].facts.get("compared") else [])]
    out.append(f"**Up to date** means that the training used data up to the newest week, and that those figures have not changed since. The second point is checked only for the {words(compared)}. A figure can change at the source, or because the code now prepares an input differently.\n")
    out.append("The dataset of a training can be older than the live one. A refresh writes a new version of every table, even if only one source has changed.\n")
    out.append("### How to repeat a training\n")
    out.append("Run one of these from the project folder. A training writes this document again at its end. The last line does only that:\n")
    time = lambda *names: "" if any(parts[n].minutes is None for n in names) else f"{'under a minute' if (t := sum(parts[n].minutes for n in names)) < 1 else f'about {many(round(t), "minute")}'} last time"
    lines = [("./train.ps1", "all models"), ("./train.ps1 -Only forecasts", ", ".join(x for x in ("weekly forecasts and monthly balance", time("weekly", "monthly")) if x)), ("./train.ps1 -Only nowcast", time("nowcast")),
             ("./train.ps1 -Only fairvalue", time("fairvalue")), ("./train.ps1 -Only signals", "regimes, unusual combinations, tests of analogs and tightness"),
             ("./train.ps1 -Check", "trains nothing: records the next estimate and checks the models"), ("./.venv/Scripts/python.exe -X utf8 tools/build_validation_doc.py", "")]
    out.append("```text\n" + "\n".join(f"{command:<30}{note}".rstrip() for command, note in lines) + "\n```\n")
    if any(p.minutes is not None for p in parts.values()):
        out.append("The times come from the last run here. A training takes longer while other programs use the computer.\n")
    out.append("What helps to repeat a result, and what is missing:\n")
    kept = {p.name for p in get_settings().curated_dir.glob("v*")}
    gone = sorted({name for r in rows for name in re.findall(r"v\d{8}T\d{6}Z", r[2])} - kept)
    out.append(f"* **Data.** A training always uses the live dataset, so a repeat gives other figures if the data has changed. BARREL keeps the {KEEP_VERSIONS} newest datasets and deletes older ones. "
               + (f"Of those in the table, {words(f'`{name}`' for name in gone)} {'is' if len(gone) == 1 else 'are'} no longer on this computer." if gone else "Those in the table are still on this computer."))
    called = {"weekly": "weekly forecasts", "monthly": "monthly balance", "nowcast": "nowcast"}
    listed = [name for k, name in called.items() if parts[k].packages]
    listed += ["fair value"] * bool(parts["fairvalue"].packages)
    silent = [*(name for k, name in called.items() if parts[k].packages is False), *(["fair value"] if parts["fairvalue"].packages is False else []), "signals"]
    out.append("* **Packages.** `requirements.lock.txt` fixes the version of every package." + (f" The cards of the {words(listed)} also list the main ones." if listed else "") + f" The files of the {words(silent)} do not.")
    coded = [name for k, name in (called | {"fairvalue": "fair value"}).items() if parts[k].coded]
    out.append("* **Code.** " + (f"The cards of the {words(coded)} hold a fingerprint of every file of code that shapes their figures. The model check says when one has changed. No other stored result has this." if coded else "No stored result names the version of the code that made it." + _other_code(balance)))
    out.append(f"* **Chance.** Random seeds are fixed. {_repeated(balance.root.parent)}")
    out.append("* **Old versions.** New models go live only when their training has finished. If it fails, the old ones stay in use. BARREL keeps the two newest versions of each forecast, but only the newest fair value and signals.\n")
    out.append("### Where the full results are\n")
    out.append(table(["Place", "What it holds"], [
        ["`data/models/weekly/` and `data/models/nowcast/`", "For each measure and version: `card.json` with settings and choices, `metrics.parquet` with every error measure of every model and simple rule, and `backtest.parquet` with every single test forecast"],
        ["`data/models/forward/balance/`", "For each version: `card.json` with the pattern of every line, and `metrics.parquet` with the average miss of every line, region and month, before and after the lines were made to add up. `models.npz` holds the error of every single test forecast, but not those of the simple rules."],
        ["`data/models/fairvalue/`", "Every weekly estimate with its range, and the checks"],
        ["`data/models/signals/`", "Regimes, unusual combinations, and the tests of analogs and tightness"],
        ["API, while BARREL runs", "`/api/forecast/validation`, `/api/nowcast/history`, `/api/prices/fair-value`, `/api/monitoring` and `/api/ledger`"]], text=2))
    out.append(f"The code and the tests of each method are listed in {explained('Where to find the code')}.\n")
    return "\n".join(out)


def _repeated(models: Path) -> str:
    """What a second training on the same figures gave. ``tools/repeat_training.py`` stores it."""
    names = {"weekly": "weekly forecasts", "forward": "monthly balance", "nowcast": "nowcast", "fairvalue": "fair value", "signals": "signals"}
    rows = [m for m in (read_json(models / "repeated.json") or {}).get("models", [])]
    if not rows:
        return "No second training has proved yet that the results stay the same. `tools/repeat_training.py` does that."
    by = {k: [m for m in rows if m["name"].partition("/")[0] == k] for k in names}
    done, total, apart = [name for k, name in names.items() if by[k]], sum(m["figures"] for m in rows), [m for m in rows if m["different"]]
    text = f"On {day(max(m['at'] for m in rows)[:10])}, `tools/repeat_training.py` compared two trainings on the same figures for the {words(done)}. They hold {total:,} figures: predictions, errors and fitted numbers. "
    text += "None of them differs." if not apart else f"{sum(m['different'] for m in apart):,} of them differ, by {100 * max(m['largest'] for m in apart):.2g}% at most, in the {words(dict.fromkeys(names[m['name'].partition('/')[0]] for m in apart))}."
    missing = [name for k, name in names.items() if not by[k]]
    return text + (f" The {words(missing)} have not been trained twice." if missing else "")


def _other_code(balance: Registry) -> str:
    """Two stored trainings of the monthly balance on the same data must agree. If they do not, the code or a reference file has changed in between."""
    if "balance" not in balance.names():
        return ""
    now, others = balance.current("balance"), [Bundle(p) for p in sorted((balance.root / "balance").glob("balance-*"))]
    for old in others:
        same = old.version != now.version and all(old.card.get(k) == now.card.get(k) for k in ("dataset_version", "weekly_models"))
        if same and not np.allclose(old.table("metrics")["mae"], now.table("metrics")["mae"], equal_nan=True):
            return f" That matters: two trainings of the monthly balance used the same data (`{old.version}` and `{now.version}`) and gave different results. So the code or the release calendar changed in between, and no card shows it."
    return ""


def record(models: Path, live: Live) -> str:
    records = [r for r in Ledger().records() if r.line["kind"] == PROSPECTIVE and r.counts]
    rows, made, out = accuracy(records, PROSPECTIVE), len(records), []
    out.append("### Estimates written down before a report\n")
    if rows:
        out += _live_results(records, rows, models)
    else:
        weeks = words(dict.fromkeys(day(r.line["week"]) for r in records))
        out.append(f"The ledger holds {many(made, 'estimate')} made before a report, for the week ending {weeks}. EIA has not published the outcome yet." if made else "There are none yet.")
        out.append(f"\nThe ledger is the only place that can prove a forecast live. An estimate goes in before the report. Later changes show, if you keep a copy of the ledger's fingerprint ({explained('Nowcast')}). Everything else in this document is a backtest.\n")
    out.append("### Do the models still work as they did in the test?\n")
    out += _monitoring(read_json(models / "monitoring.json"), models, live)
    return "\n".join(out)


def _live_results(records: list, rows: list, models: Path) -> list[str]:
    """How the estimates in the ledger turned out, against the simple rule that had been chosen for each series before the test."""
    cards = Registry("nowcast", SimpleNamespace(models_dir=models))
    rule = {e["key"]: e["rule"] for m in cards.names() for e in cards.current(m).card["models"]}
    known, chosen = [r for r in records if r.actual is not None], lambda target: rule.get(target, "no_change")
    lead = np.array([abs(r.line["rules"][chosen(r.line["target"])] - r.actual) - abs(r.error) for r in known if r.line["rules"].get(chosen(r.line["target"])) is not None])
    inside, reports = [r.inside(80) for r in known if r.inside(80) is not None], len({r.line["week"] for r in known})
    out = [f"The ledger holds {many(len(records), 'estimate')} made before a report. EIA has published the outcome of {len(known)}, in {many(reports, 'report')}. {sum(inside)} of {len(inside)} outcomes fell inside the 80% range. About {0.8 * len(inside):.0f} should. "
           f"BARREL was closer than the best simple rule in {int((lead > 1e-9).sum())} cases, and further away in {int((lead < -1e-9).sum())}. That rule was chosen before the test ([section 1](#best-simple-rule-means-the-one-chosen-before-the-test)).\n"]
    heads = sorted((r for r in rows if r.target in N.HEADLINES), key=lambda r: N.HEADLINES.index(r.target))
    out.append("The headline figures for the United States:\n")
    out.append(table(["Series", "Reports", "Average miss", "The best simple rule misses by", "80% range held", "Direction right"], [
        [r.name.removesuffix(", United States"), r.reports, f"{size(r.miss, r.unit)} {'points' if r.unit == '%' else r.unit}", size(r.rules.get(chosen(r.target)), r.unit), "–" if r.inside80 is None else pct(100 * r.inside80), "–" if r.right_way is None else pct(100 * r.right_way)] for r in heads]))
    if reports < 52:
        out.append("This is too little to judge the models. The series of one report move together, so they count as far fewer facts than their number suggests. Compare these figures with the test after a year or more.\n")
    return out


def _monitoring(saved: dict | None, models: Path, live: Live) -> list[str]:
    """What the last check of the models found, and what makes another training due."""
    if not saved:
        return ["The models have not been checked on this computer. Run `./train.ps1 -Check`. It trains nothing.\n"]
    signals = {"signals/regimes": "regimes", "signals/similar_weeks": "analogs", "signals/combinations": "unusual combinations", "signals/tightness": "the tightness score"}
    others, groups = {"forward/balance": TITLES["monthly"], "fairvalue/ulsd_nyh_usgc": TITLES["fairvalue"]} | signals, saved["groups"]

    def name(g: dict) -> str:
        family, _, measure = g["id"].partition("/")
        return {"nowcast": "Nowcast of ", "weekly": "Weekly "}[family] + NOUNS[measure] if family in ("nowcast", "weekly") and measure in NOUNS else others.get(g["id"], g["name"])

    named = lambda some: words(("the " if g["id"].startswith(("nowcast/", "forward/")) else "") + name(g)[:1].lower() + name(g)[1:] for g in some)
    scored = [g for g in groups if any(h["ratio"] is not None for h in g["horizons"])]                                  # their recent misses can be compared with earlier ones
    odd, due = [g for g in scored if any(h["unusual"] for h in g["horizons"])], [g for g in groups if g["state"] == Q.RETRAIN]
    text = f"**Not all of them.** At the last check, recent misses were unusually large for {named(odd)}." if odd else \
        f"**Yes, as far as it can be measured.** At the last check, recent misses were not unusually large for any of the {len(scored)} sets of models that have enough outcomes."
    text += f" Training was due for {named(due)}." if due else " No model needed training again."
    text += f" The check used data up to the week ending {day(saved['latest_week'])}. It compares the average miss over the last {Q.RECENT} reports with the rest of the test."
    since = ["a new weekly report has arrived"] if live.week is not None and pd.Timestamp(saved["latest_week"]) < live.week else []
    since += ["models have been trained again"] if saved.get("models") != Q.stamp(SimpleNamespace(models_dir=models)) else []
    out = [text + (f" Since then, {' and '.join(since)}, so run `./train.ps1 -Check` again." if since else "") + "\n"]
    out.append(table(["Model", "Training due?", "Finding"], [[capital(name(g)), {Q.GOOD: "No", Q.WATCH: "Soon", Q.RETRAIN: "Yes"}.get(g["state"], g["state"]), g["text"].replace("The models work as they did in the test. ", "")]
                                                             for g in groups if g["id"] not in signals or g["state"] != Q.GOOD], text=3))
    if quiet := [g for g in groups if g["id"] in signals]:
        unseen, replayed = [g for g in quiet if g["id"] != "signals/similar_weeks"], any(g["id"] == "signals/similar_weeks" for g in quiet)
        why = ([f"nobody publishes a true answer for {named(unseen)}"] if unseen else []) + (["the test of the analogs keeps no separate figure for recent weeks"] if replayed else [])
        out.append(f"{capital(', and '.join(why))}. So the check has no recent misses to compare there. It asks only whether a new year has begun since the training or the test" + (". None is due." if all(g["state"] == Q.GOOD for g in quiet) else ".") + "\n")
    if left := [t[:1].lower() + t[1:] for id_, t in others.items() if id_ not in {g["id"] for g in groups}]:
        out.append(f"The check did not cover {words(left)}.\n")

    out.append("### When must a model be trained again?\n")
    out.append("A data refresh fits fair value again by itself, if it brings new EIA figures or weather. Every other model is applied to each new report as it is, until somebody runs its command. The check asks for a training in these cases:\n")
    out.append(f"* **Its recent misses are unusual.** They are at least {100 * (Q.LARGER - 1):.0f}% larger than before, and larger than in {100 * Q.RARE:.0f}% of the earlier stretches of {Q.RECENT} reports. All series of a measure count together, because a single one often looks unusual by chance.")
    out.append(f"* **It is too old.** For the forecasts and the nowcast, that is more than a year. For fair value, it is more than {FV.REFIT} weeks. The tests never used an older one.")
    out.append("* **A new year has begun.** Regimes and unusual combinations learn from whole years. They are due with the first report of a year, and overdue from February. The same goes for the tests of the analogs and of the tightness score.")
    out.append("* **What it rests on has changed:** its inputs in the code, the release times of past reports, or more than 5% of EIA's past figures. For the monthly balance, that is new weekly models. It starts from a new month by itself.")
    out.append("\nIf only the code or a package has changed since a training, the check names it. That alone is no reason to train: the stored models still work. But a new training can then give other figures.\n")
    strange = list(dict.fromkeys(f'"{r["name"]}"' for g in groups for r in g["inputs"] if r["unusual"]))
    out.append(f"Drifting inputs alone are no reason. The check compares the last year of each input with the years before ({explained('Model monitoring')}). " + (f"At unusual levels were: {words(strange)}." if strange else "None was at an unusual level.") + "\n")
    return out


def untested(live_results: bool) -> str:
    rows = [["A long live record", "The ledger is still short"] if live_results else ["Results in real time", "No estimate that was written down in advance has an outcome yet"],
            ["The effect of EIA's revisions", "The first releases are not open to automated tools"],
            ["The nowcast against analysts' surveys", "The surveys are not public"],
            ["The monthly balance against EIA's own outlook", "BARREL stores only the latest outlook, so its past accuracy cannot be measured"],
            ["Weather outlooks as an input", "BARREL has no archive of past outlooks to test them with"],
            ["How often the range after similar weeks held", "The test rates the whole range with one score instead"],
            ["Profit", "No model has been tested as a trading rule. A smaller miss is not a profit."]]
    return table(["Not tested", "Why"], rows, text=2) + ("\n\n**Two tests stand elsewhere,** because they judge a calculation and not a fitted model. [METHODOLOGY.md](METHODOLOGY.md#22-refinery-process-model) compares the refinery process model with EIA's yields. "
                                                         "It also shows how the scenario engine did [on five past losses of refining](METHODOLOGY.md#how-the-engine-did-on-past-losses).")


# ---------------------------------------------------------------------------
# The document
# ---------------------------------------------------------------------------
def build(models: Path, live: Live) -> str:
    stored, signals = lambda kind: Registry(kind, SimpleNamespace(models_dir=models)), models / "signals"
    near = nowcast(stored("nowcast"), live)
    parts = {"weekly": weekly(stored("weekly"), live, near.facts.get("stocks")), "monthly": monthly(stored("forward"), live), "nowcast": near, "fairvalue": fair_value(models, live),
             "regimes": regime_part(signals, live), "analogs": analog_part(signals, live), "combinations": combination_part(signals, live), "tightness": tightness_part(signals, live)}
    if guess := parts["analogs"].facts:
        parts["analogs"].brief.append(f"**Regimes, analogs, unusual combinations and the tightness score describe the market. They do not forecast it.** The middle outcome after similar weeks was a better guess than a simple rule in {guess['better']} of {guess['tests']} tests, and a worse one in {guess['worse']}."
                                      + (f" The regimes of {shaky} are unstable, so do not rely on them." if (shaky := parts["regimes"].facts.get("unstable")) else ""))
    command = {"weekly": "weekly", "monthly": "forward", "nowcast": "nowcast", "fairvalue": "fairvalue"}
    proven = accuracy(Ledger().records(), PROSPECTIVE)
    sections = [("How the tests work", design(parts))]
    sections += [(p.title, "\n".join(p.text) if p.text else f"{MISSING}. To train it, run `{COMMANDS[command.get(k, 'signals')]}`.\n") for k, p in parts.items()]
    sections += [("Versions, and how to repeat a training", versions(parts, live, stored("forward"))), ("Live record and monitoring", record(models, live)), ("What has not been tested", untested(bool(proven))),
                 ("Long tables", "\n".join([*(t for p in parts.values() for t in p.long), _guards()]).lstrip("\n"))]

    out = ["# Model validation\n", "How far can you trust each model in BARREL, an application for US physical oil markets? "
           "Every forecast was tested on past data that it had not seen, and compared with simple rules such as \"no change\" or \"the same as last year\". Regimes and other signals describe the market. They were tested in other ways, which their sections explain. "
           "[METHODOLOGY.md](METHODOLOGY.md) explains how the models work.\n",
           "`tools/build_validation_doc.py` writes this file from the stored test results in `data/models`. Do not edit it by hand. Every training writes it again."
           + (f" The newest week in the live dataset ends on {day(live.week)}." if live.week is not None else "") + "\n", "## In short\n"]
    brief, rows = [b for p in parts.values() for b in p.brief], [r for p in parts.values() for r in p.summary]
    absent = [r[0] for r in rows if r[-1] == MISSING]
    if absent:
        brief.insert(0, "**No model is trained on this computer.** Run `./train.ps1`. Then write this document again." if len(absent) == len(rows) else f"**{MISSING}:** {words(absent)}.")
    record_ = f"The ledger, which keeps estimates written down before a report, covers {many(max(r.reports for r in proven), 'report')} so far." if proven else "The ledger, which keeps estimates written down before a report, has no outcome yet."
    brief.append(f"**{'The live record is short.' if proven else 'Nothing has been proven live yet.'}** {'Almost all' if proven else 'All'} of this is backtesting on today's revised data, because EIA's first releases are not open to automated tools. "
                 f"Results in real time may be weaker. By how much is not known. {record_} No model has been tested as a trading rule.")
    out += [f"* {b}" for b in brief]
    out.append("\n## Summary\n")
    out.append(table(["Model", "Question", "How far ahead", "Skill against the best simple rule", "Against the rule that turned out best", "80% range held", "Verdict"], rows, text=7))
    out.append("**Average miss** is the mean absolute error (MAE): the average size of a miss, in barrels, points or cents. **Skill** says how much smaller it is than the average miss of the best simple rule. "
               "A skill of 10% means that a typical miss of 1.0 million barrels becomes 0.9. Zero or less means that the simple rule does as well or better. For a group of series, it comes from the geometric mean of their error ratios, so each series counts the same.\n")
    out.append(f"**The best simple rule** is the one that did best in {FIRST} to {LAST}, because a trader could have chosen it in advance. The next column takes the rule that turned out best since {SINCE}, which is harder to beat. "
               "On the screen, BARREL's sentences about a forecast use this harder comparison, so the gain there is often smaller than here.\n")
    out.append("**80% range held** (coverage) is the share of outcomes that fell inside the range. It should be near 80%. Much less means that the range is too narrow.\n")
    out.append("**The verdict** follows three checks. Their limits are a judgement, and were set after the tests had run:\n")
    out.append(f"1. The skill is at least {SKILL:.0f}%.")
    out.append(f"2. The skill is still at least {HINDSIGHT:.0f}% against the simple rule that turned out best in the test years.")
    out.append(f"3. In at least {'half' if SHARE == 0.5 else pct(100 * SHARE)} of the forecasts that use a model, the gain is clearly more than luck. The monthly results cannot be checked for this.\n")
    out.append("**Use it:** all checks hold. **Use with care:** the first or the second holds. **Context only:** neither holds, or the result is not a forecast.\n")
    out.append("**Other words.** Horizon: the number of weeks between the latest report week and the week that is forecast. Measure: what is forecast, for example closing stocks or imports. Product supplied: EIA's measure of implied demand, not of measured consumption. "
               "Nowcast: an estimate of the next weekly report. PADD: one of the five regions in which EIA reports. ULSD: ultra-low sulfur diesel. MMbbl: million barrels. kb/d: thousand barrels a day. c/gal: cents a gallon.\n")
    out.append("## Contents\n")
    out += [f"{i}. [{title}](#{i}-{anchor(title)})" for i, (title, _) in enumerate(sections, 1)]
    out.append("")
    for i, (title, text) in enumerate(sections, 1):
        out.append(f"---\n\n## {i}. {title}\n\n{text.rstrip()}\n")          # a line of text right above the next "---" would turn into a heading
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).rstrip() + "\n"


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Write MODEL_VALIDATION.md from the stored test results.")
    p.add_argument("--models", type=Path, default=get_settings().models_dir, metavar="FOLDER", help="read the models in another folder")
    p.add_argument("--out", type=Path, default=ROOT / "MODEL_VALIDATION.md", metavar="FILE", help="write to another file")
    args = p.parse_args(argv)
    try:
        repo = get_repo()
        live = Live(repo, pd.Timestamp(repo.latest_period("W")))
    except NoCuratedData:
        live = Live(None, None)
    text = build(args.models, live)
    args.out.write_text(text, encoding="utf-8", newline="\n")
    print(f"{args.out.name}: {len(text.splitlines()):,} lines, {len(text) / 1000:.0f} kB")


if __name__ == "__main__":
    main()
