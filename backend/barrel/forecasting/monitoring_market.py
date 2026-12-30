"""The model check for everything outside this folder: fair value, the market signals, and the readings of the monthly balance.

``monitoring`` checks models that predict a published figure, so it can measure their misses. Most
market signals describe a condition that nobody publishes: a regime, an unusual week, a tight
market. There is no miss to measure for those. Each set says so in ``gaps``, and gives the test
that stands in for it.

Every set answers the same questions, so that one table can hold them all: what it says, how far
ahead, what it learned from, its latest reading, recent misses, the comparison with a simple rule,
the drift of its inputs, and how to train it again.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

import numpy as np
import pandas as pd

from ..analytics import analogs, anomalies, fairvalue, regimes, tightness
from ..analytics import signal_features as F
from ..config import Settings, get_settings
from ..core import provenance
from ..core.taxonomy import CORE_PRODUCTS, PRODUCTS, REGIONS
from ..store.repo import Repo
from . import monitoring as Q
from . import shared as X
from .forward import AHEAD, Forward
from .registry import Bundle

FAIR, SIGNALS = fairvalue.COMMAND, F.COMMAND
FIXED = "Fixed method"


def _day(t) -> str:
    t = pd.Timestamp(t)
    return f"{t.day} {t:%B %Y}"


def _iso(t) -> str:
    return f"{pd.Timestamp(t):%Y-%m-%d}"


def _place(product: str, region: str) -> str:
    return f"{PRODUCTS[product].name}, {REGIONS[region].name}" if product in PRODUCTS else REGIONS[region].name


def reading(product: str | None, region: str, name: str, text: str, period, value: float | None = None, unit: str = "") -> dict:
    """The latest result for one market, in words and, where it is a number, as a number."""
    return {"product": product, "region": region, "name": name, "text": text, "value": None if value is None or not np.isfinite(value) else float(value), "unit": unit, "period": _iso(period)}


def _set(id: str, name: str, *, version: str, trained_from, trained_through, trained_at: str, test_start, reach: list[int], series: int, state: str, text: str, reasons: list[str], command: str, **more) -> dict:
    return {"id": id, "kind": id.split("/")[0], "name": name, "version": version, "trained_from": None if trained_from is None else _iso(trained_from), "trained_through": _iso(trained_through), "trained_at": trained_at,
            "test_start": _iso(test_start), "reach": reach, "series": series, "state": state, "text": text, "reasons": reasons, "command": command, "horizons": [], "rows": [], "inputs": []} | more


def _age(repo: Repo, trained_through, most: int = Q.YEAR) -> tuple[str, list[str]]:
    """Models older than the ones in their test have not been tested. ``most`` is the age in weeks that the test covers."""
    weeks = (repo.latest_period("W") - pd.Timestamp(trained_through)).days // 7
    if weeks > most:
        limit = f"{most} weeks" if most < Q.YEAR else "a year"
        return Q.RETRAIN, [f"The models are {weeks} weeks old. The test never used one that was more than {limit} old."]
    if most >= Q.YEAR and weeks > most - 8:
        return Q.WATCH, [f"The models will be a year old in {most - weeks} weeks. Retrain them before then."]
    return Q.GOOD, []


def _yearly(repo: Repo, trained_at: str, trained_to: str, fitted: bool = True, learned_to: str | None = None) -> tuple[str, list[str]]:
    """The signals renew what they have stored each January. The signals screen shows the same note, so the two screens cannot disagree."""
    age = F.training_age(repo, trained_at, trained_to, fitted, learned_to)
    return {"up to date": Q.GOOD, "due": Q.WATCH, "overdue": Q.RETRAIN}[age["state"]], [] if age["state"] == "up to date" else [age["note"]]


def _drifted(inputs: list[dict]) -> str:
    odd = [r["name"].lower() for r in inputs if r["unusual"]]
    return f" {len(odd)} of {len(inputs)} inputs {'is at an unusual level: ' if len(odd) == 1 else 'are at unusual levels, such as '}{odd[0]}." if odd else ""


def _input_drift(frames: list[pd.DataFrame], words: Mapping[str, tuple[str, str]]) -> list[dict]:
    """Drift of every column that has a name in ``words``, averaged over the markets that have it. All frames share one weekly calendar."""
    columns: dict[str, list[np.ndarray]] = {}
    for frame in frames:
        for name in frame:
            values = frame[name].to_numpy(dtype=float)
            if name in words and np.isfinite(values).mean() >= 0.25:
                columns.setdefault(name, []).append(values)
    return Q.drift(columns, int(np.searchsorted(frames[0].index, Q.DRIFT_START)), dict(words))


# ---------------------------------------------------------------------------
# Fair value
# ---------------------------------------------------------------------------
def fair_value(repo: Repo, settings: Settings | None = None) -> dict | None:
    stored = fairvalue.load((settings or get_settings()).models_dir)
    if stored is None:
        return None
    report, w, unit = stored.report, stored.weeks, fairvalue.UNIT
    shown, name = report["model"], next(m["name"] for m in report["models"] if m["id"] == report["model"])
    test = w[w.index > fairvalue.TUNING_END].dropna(subset=["spread", shown, "no_change"])
    miss, rule = (test["spread"] - test[shown]).abs().to_numpy(), (test["spread"] - test["no_change"]).abs().to_numpy()
    s = Q.stretch(miss)
    inside = test["spread"].between(test["low80"], test["high80"]).to_numpy()[-Q.YEAR:]
    low, high = Q.luck(1, max(len(inside), 1))
    cover, fair, recent_rule = float(inside.mean()), w[shown].dropna(), float(rule[-Q.RECENT:].mean())
    odd = not low <= cover <= high
    words = "ULSD spot spread, New York Harbor less Gulf Coast"
    row = {"key": "fair_value.ULSD_NYH_USGC", "name": words, "product": "DISTILLATE", "region": "P1", "unit": unit, "horizon": 1, "model": name, "rule": "No change", "reports": s["n"], "recent_miss": s["recent"], "test_miss": s["before"],
           "ratio": s["ratio"], "percentile": s["percentile"], "unusual": s["unusual"], "rule_miss": recent_rule if s["recent"] is not None else None, "cover80": cover, "cover_reports": len(inside), "cover_low": low, "cover_high": high,
           "cover_unusual": odd, "latest_week": _iso(fair.index[-1]), "latest": float(fair.iloc[-1]), "last_week": _iso(test.index[-1]), "last_estimate": float(test[shown].iloc[-1]), "last_actual": float(test["spread"].iloc[-1])}
    against = s["recent"] / recent_rule if s["recent"] is not None and recent_rule else None
    horizon = {"horizon": 1, "series": 1, "ratio": s["ratio"], "percentile": s["percentile"], "unusual": s["unusual"], "series_unusual": int(s["unusual"]), "against_rule": against, "cover80": cover, "cover_unusual": int(odd)}
    inputs = _input_drift([w], {c: (fairvalue.INPUTS[c].label, "inputs") for c in report["inputs"] if c not in fairvalue.SEASON})
    state, reasons = _age(repo, report["last_week"], fairvalue.REFIT)
    change = (s["ratio"] or 1.0) - 1
    if s["unusual"]:
        state, reasons = Q.RETRAIN, [*reasons, f"Recent misses are {100 * change:.0f}% larger than before, which is unusual for this model."]
    text = " ".join(reasons) or f"Recent misses are {'about as large as' if abs(change) < 0.02 else f'{100 * abs(change):.0f}% ' + ('larger' if change > 0 else 'smaller') + ' than'} before."
    if against is not None and against > 1:
        text += " The last known spread is still a better guess, so use fair value to see what is normal and not as a forecast."
    text = " ".join(filter(None, [text, provenance.other_code(report), provenance.other_packages(report)]))
    return _set("fairvalue/ulsd_nyh_usgc", "Fair value of a price spread", version=f"{shown}-{pd.Timestamp(report['trained_at']):%Y%m%dT%H%M%SZ}", trained_from=report["regression"]["start"], trained_through=report["last_week"], trained_at=report["trained_at"],
                test_start="2020-01-01", reach=[1], series=1, state=state, text=text + _drifted(inputs), reasons=reasons, command=FAIR, horizons=[horizon], rows=[row], inputs=inputs, target="ULSD, NYH less USGC",
                horizon="The following week", uses=["report", "monthly", "prices", "weather"])


# ---------------------------------------------------------------------------
# Market signals
# ---------------------------------------------------------------------------
def _markets() -> list[tuple[str, str]]:
    return [(p, r) for p in CORE_PRODUCTS for r in F.FULL_REGIONS]


def regime_models(repo: Repo) -> dict | None:
    if not all((F.model_dir() / f"regimes_{p.lower()}.json").exists() for p in CORE_PRODUCTS):
        return None
    entries = {(p, r): m for p in CORE_PRODUCTS for r, m in regimes.stored(p)["models"].items()}
    through, made = min(m["trained_to"] for m in entries.values()), max(m["created_at"] for m in entries.values())
    learned = min(m["refits"][-1]["cutoff"] for m in entries.values())             # the models in force stop at the end of a year
    same = [m["stability"]["same_state_median"] for m in entries.values() if m["stability"]["same_state_median"] is not None]
    worst = min(entries.values(), key=lambda m: m["stability"]["same_state_worst"] or 100)["stability"]["same_state_worst"]
    names = {"stocks": ("Stocks against normal", "stocks"), "trend": ("Change in stocks over 13 weeks", "stocks"), "outflow": ("Outflow against normal", "flows")}
    inputs = _input_drift([regimes.inputs(repo, p, r) for p, r in entries], names)
    state, reasons = _yearly(repo, made, through, learned_to=learned)
    now = [b for p in CORE_PRODUCTS for b in regimes.board(repo, p)]
    readings, weak = [reading(b["product"], b["region"], _place(b["product"], b["region"]), b["name"], b["at"]) for b in now], sum(b["stability"] == "unstable" for b in now)
    stable = f"BARREL checks stability instead. A typical yearly refit kept the regime of {np.median(same):.0f}% of earlier weeks, and the worst one {worst:.0f}%."
    return _set("signals/regimes", "Market regimes", version=f"regimes-{pd.Timestamp(made):%Y%m%dT%H%M%SZ}", trained_from=regimes.DATA_START, trained_through=learned, trained_at=made, test_start=min(m["stability"]["refit_dates"][0] for m in entries.values()),
                reach=[], series=len(entries), state=state, text=(" ".join(reasons) or "The models are up to date.") + f" A typical yearly refit kept the regime of {np.median(same):.0f}% of earlier weeks. BARREL rates the regimes as unstable in {weak} of {len(now)} markets." + _drifted(inputs), reasons=reasons, command=SIGNALS,
                inputs=inputs, readings=readings, target="The state of each market", horizon="This week only", uses=["report"],
                gaps={"recent": f"Nobody publishes the true regime, so there is no miss to measure. {stable}", "baseline": f"Without a true regime, no rule can be better or worse. {stable}"})


def combination_models(repo: Repo) -> dict | None:
    model, scores = anomalies.mix_model(), anomalies.mix_scores(repo)
    if model is None or scores is None:
        return None
    regions, frames, names = model["regions"], [], {}
    for r in regions:
        features = anomalies.mix_features(repo, r)
        names |= {f"{p} {m}": (f"{PRODUCTS[p].short} {'four-week stock change' if m == 'change_4w' else m}", "stocks" if m in {"stocks", "change_4w"} else "flows") for p, _, m in features}
        frames.append(features.set_axis([f"{p} {m}" for p, _, m in features], axis=1))          # one row for each line, whatever the region
    inputs = _input_drift(frames, names)
    state, reasons = _yearly(repo, model["created_at"], model["trained_to"])
    agree = float(np.median([m["refit_agreement"] for m in regions.values()]))
    now = {r: scores[r].dropna() for r in scores}
    readings = [reading(None, r, f"All four products, {REGIONS[r].name}", f"More unusual than {s.iloc[-1]:.0f}% of the last three years", s.index[-1], float(s.iloc[-1]), "of 100") for r, s in now.items() if len(s)]
    instead = f"BARREL checks agreement instead. Two yearly refits rank the same weeks almost alike: {agree:.2f}, where 1.00 is identical."
    return _set("signals/combinations", "Unusual combinations", version=f"combinations-{pd.Timestamp(model['created_at']):%Y%m%dT%H%M%SZ}", trained_from=model["settings"]["first_training_week"], trained_through=model["trained_to"], trained_at=model["created_at"],
                test_start="2016-01-01", reach=[], series=len(regions), state=state, text=(" ".join(reasons) or "The models are up to date.") + f" Yearly refits rank the same weeks almost alike ({agree:.2f} of 1.00)." + _drifted(inputs), reasons=reasons, command=SIGNALS,
                inputs=inputs, readings=readings, target="How unusual each region is", horizon="This week only", uses=["report"],
                gaps={"recent": f"Nobody publishes how unusual a week was, so there is no miss to measure. {instead}", "baseline": f"Without a published answer, no rule can be better or worse. {instead}"})


def _after(change: float) -> str:
    return "After similar weeks, stocks kept their distance from normal for four weeks" if abs(change) < 0.05 else f"After similar weeks, stocks {'rose' if change > 0 else 'fell'} against normal by {abs(change):.1f}% in four weeks"


def similar_weeks(repo: Repo) -> dict | None:
    test = analogs.tests()
    if test is None:
        return None
    names = {k: (v[0].split(",")[0], "inputs") for k, v in analogs.LABELS.items() if not k.startswith("season_")}
    inputs = _input_drift([analogs.features(repo, p, r)[0] for p, r in _markets()], names)
    rows = [s for s in test["summary"] if s["measure"] == "stocks"]
    horizons = [{"horizon": s["weeks"], "series": s["markets"], "ratio": None, "percentile": None, "unusual": False, "series_unusual": 0, "against_rule": 1 - s["median_rule_skill"] / 100, "cover80": None, "cover_unusual": 0} for s in rows]
    state, reasons = _yearly(repo, test["created_at"], test["trained_to"], fitted=False)
    readings = []
    for p, r in _markets():
        e = analogs.explain(repo, p, r)
        s = next(s for s in e["summary"] if s["measure"] == "stocks" and s["weeks"] == 4)
        middle = s["analogs"]["median"]
        if middle is not None:
            readings.append(reading(p, r, _place(p, r), _after(middle), e["at"], float(middle), "% of normal"))
    worse, better = sum(s["rule_worse"] for s in rows), sum(s["rule_better"] for s in rows)
    text = f"For stocks, a simple rule was clearly the better single guess in {worse} of {sum(s['markets'] for s in rows)} tests, and similar weeks in {better}. Use the range of what followed, not the middle."
    return _set("signals/similar_weeks", "Similar weeks", version=FIXED, trained=False, trained_from=analogs.DATA_START, trained_through=test["trained_to"], trained_at=test["created_at"], test_start=analogs.FIRST_WEEK, reach=list(analogs.HORIZONS), series=len(test["markets"]),
                state=state, text=(" ".join(reasons) + " " if reasons else "") + text + _drifted(inputs), reasons=reasons, command=SIGNALS, horizons=horizons, inputs=inputs, readings=readings, target="What followed similar weeks",
                horizon=f"{', '.join(map(str, analogs.HORIZONS[:-1]))} and {analogs.HORIZONS[-1]} weeks", uses=["report", "prices", "weather"],
                gaps={"version": "Nothing is trained. BARREL compares each week with every earlier one again. The date is that of the test.", "recent": "The test keeps one average for all years, not one for the recent weeks."})


def tightness_score(repo: Repo) -> dict | None:
    test = tightness.stored_test()
    if not test:
        return None
    names = {c.id: (c.label.split(",")[0], "inputs") for c in tightness.COMPONENTS}
    inputs = _input_drift([tightness.percentiles(repo, p, r) for p, r in _markets()], names)
    link, (state, reasons) = test["summary"]["next_price"], _yearly(repo, test["created_at"], test["trained_to"], fitted=False)
    readings = [reading(b["product"], b["region"], _place(b["product"], b["region"]), b["band_label"], b["at"], b["score"], "of 100") for b in tightness.board(repo) if b["score"] is not None]
    text = (f"The score says how tight a market is now. It is not a price forecast: tight weeks were reliably followed by firmer prices in {link['clearly_positive']} of {link['markets']} markets, and by weaker ones in {link['clearly_negative']}.")
    return _set("signals/tightness", "Tightness score", version=FIXED, trained=False, trained_from=None, trained_through=test["trained_to"], trained_at=test["created_at"], test_start=tightness.HISTORY_START, reach=[], series=len(test["markets"]), state=state,
                text=(" ".join(reasons) + " " if reasons else "") + text + _drifted(inputs), reasons=reasons, command=SIGNALS, inputs=inputs, readings=readings, target="How tight each market is", horizon="This week only", uses=["report"],
                gaps={"version": "Nothing is trained. The score is a weighted average with fixed weights. The date is that of the test against prices.", "training": "The score has no training period. It compares each week with the same weeks of the last five years.",
                      "recent": "Nobody publishes a true tightness, so there is no miss to measure.", "baseline": f"BARREL compares the score with prices four weeks later instead. {text}"})


# ---------------------------------------------------------------------------
# The monthly balance
# ---------------------------------------------------------------------------
def forward_details(repo: Repo, group: dict, bundle: Bundle) -> dict:
    """Adds what ``monitoring.forward_check`` leaves out: the test against simple rules and the newest forecast."""
    card, readings = bundle.card, []
    for p in CORE_PRODUCTS:
        f: Forward = X.forward(repo, p)
        item = "stocks_commercial" if p == "CRUDE" else "stocks_end"
        for r in F.FULL_REGIONS:
            value = float(f.series(r, item)[-1])
            readings.append(reading(p, r, f"{_place(p, r)}: {'commercial' if p == 'CRUDE' else 'ending'} stocks", f"At the end of {f.months[-1]:%B %Y}", f.months[-1], value, "MMbbl"))
    return group | {"horizons": Q.forward_horizons(bundle), "readings": readings, "series": len(CORE_PRODUCTS) * len(F.FULL_REGIONS), "target": "Each line of the balance", "horizon": f"1 to {AHEAD} months", "uses": ["monthly", "report"], "gaps": {
        "training": f"The balance is not fitted once. It starts again from the latest reports each time, and follows the last 12 months and the last five years. The errors of {card['choose_years'][0]} to {card['choose_years'][-1]} decided which pattern each line uses.",
        "recent": "A month has one outcome, and EIA publishes it two months late. That is too few to compare recent misses with earlier ones. The table shows the whole test since 2022 instead.",
        "inputs": "The balance has no inputs of its own. It follows patterns in EIA's monthly figures and the weekly stock forecasts, and BARREL checks the inputs of those above."}}


def check(repo: Repo, settings: Settings | None = None) -> list[dict]:
    """Every set that has been trained or tested on this computer."""
    return [g for g in (fair_value(repo, settings), regime_models(repo), combination_models(repo), similar_weeks(repo), tightness_score(repo)) if g]


def stamp(settings: Settings | None = None) -> list[str]:
    """Changes when any of these is trained or tested again."""
    folder: Path = (settings or get_settings()).models_dir
    files = [*sorted((folder / "signals").glob("*.json")), *sorted((folder / fairvalue.FOLDER).glob("*.json"))]
    return [f"{p.parent.name}/{p.name}/{p.stat().st_mtime_ns}" for p in files]
