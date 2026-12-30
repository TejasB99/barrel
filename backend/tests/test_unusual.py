"""New figures that moved far more than their series ever does at this time of year."""

from __future__ import annotations

from dataclasses import asdict

import numpy as np
import pandas as pd
import pytest

from barrel.ingest import build, checks, unusual

WEEKS = pd.date_range("2012-01-06", "2026-12-18", freq="7D")
NEEDED = frozenset({"stocks_end", "imports", "price_spot"})


def tables(**series: pd.Series) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The two tables of a build, from ``{"W.stocks_end.JET.US": values}`` with dots written as double underscores."""
    meta, obs = [], []
    for name, s in series.items():
        freq, component, product, region = name.split("__")
        key, unit = f"{freq}.{component}.{product}.{region}", {"stocks_end": "MMbbl", "imports": "kb/d", "price_spot": "$/gal"}.get(component, "%")
        meta.append({"key": key, "freq": freq, "component": component, "product": product, "region": region, "unit": unit, "source_name": f"Name of {key}", "end": s.index[-1]})
        obs.append(pd.DataFrame({"key": key, "period": s.index, "value": s.to_numpy(dtype=float)}))
    return pd.DataFrame(meta), pd.concat(obs, ignore_index=True)


def seasonal(size: float = 2.0, level: float = 100.0, index: pd.DatetimeIndex = WEEKS) -> pd.Series:
    """Stocks that build in summer and draw in winter by up to ``size`` a week, with a small ripple from year to year."""
    change = size * np.sin(2 * np.pi * (index.dayofyear.to_numpy() - 100) / 365.25) + 0.1 * size * np.cos(1.7 * np.arange(len(index)))
    return pd.Series(level + np.cumsum(change), index)


def moved(s: pd.Series, by: float) -> pd.Series:
    """The same series with another change in its newest week."""
    s = s.copy()
    s.iloc[-1] = s.iloc[-2] + by
    return s


def test_a_change_far_outside_its_season_is_listed_with_its_usual_range():
    usual = seasonal()
    found = unusual.find(*tables(W__stocks_end__JET__US=moved(usual, 9.0), W__stocks_end__JET__P1=usual), NEEDED)
    assert [f["key"] for f in found] == ["W.stocks_end.JET.US"]
    f = found[0]
    assert f["period"] == "2026-12-18" and f["value"] == pytest.approx(usual.iloc[-2] + 9) and f["change"] == pytest.approx(9.0)
    assert -2.3 < f["usual_low"] < f["usual_high"] < -1.3, "in the middle of December, stocks usually fall by about 1.8"
    assert f["earlier_changes"] >= 40 and f["name"] == "Name of W.stocks_end.JET.US"
    assert unusual.in_words(f).startswith("W.stocks_end.JET.US, 2026-12-18: ") and "a change of +9.000" in unusual.in_words(f)


def test_the_season_counts_and_not_the_whole_year():
    """A build of 2 a week is normal in July. In December it is far outside."""
    found = unusual.find(*tables(W__stocks_end__JET__US=moved(seasonal(), 2.0)), NEEDED)
    assert len(found) == 1
    until_july = seasonal(index=WEEKS[WEEKS <= "2026-07-10"])
    assert unusual.find(*tables(W__stocks_end__JET__US=moved(until_july, 2.0)), NEEDED) == []


def test_the_most_extreme_comes_first():
    found = unusual.find(*tables(W__stocks_end__JET__P1=moved(seasonal(), 6.0), W__stocks_end__JET__P2=moved(seasonal(), -30.0), W__stocks_end__JET__P3=moved(seasonal(), 12.0)), NEEDED)
    assert [f["key"][-2:] for f in found] == ["P2", "P3", "P1"]


@pytest.mark.parametrize("series, why", [
    ({"W__stocks_end__JET__US": moved(seasonal(), -1.9)}, "a usual change"),
    ({"W__stocks_end__JET__US": moved(seasonal(size=0.01), 0.2)}, "far outside, but a rounding"),
    ({"W__imports__JET__P4": moved(seasonal(size=0.5), 15.0)}, "a single small cargo"),
    ({"W__stocks_end__JET__US": moved(seasonal(index=WEEKS[-52 * 2:]), 9.0)}, "two years are no range"),
    ({"W__stocks_end__JET__US": moved(seasonal(), 9.0).drop(WEEKS[-2])}, "the week before is missing, so there is no change"),
    ({"W__stocks_end__JET__US": seasonal(), "W__stocks_end__RESID__US": moved(seasonal(index=WEEKS[:-20]), 9.0)}, "a series that ended has no new figure"),
    ({"W__crude_quality__CRUDE__US": moved(seasonal(), 9.0)}, "no screen needs it"),
])
def test_what_is_not_worth_a_second_look(series, why):
    assert unusual.find(*tables(**series), NEEDED) == [], why


def test_an_empty_dataset_has_no_unusual_figures():
    series, obs = tables(W__stocks_end__JET__US=seasonal())
    assert unusual.find(series.iloc[:0], obs.iloc[:0], NEEDED) == []


def test_the_search_never_stops_a_refresh(monkeypatch):
    """A real shock looks like a slip, and a fault in the search is no reason to keep old data on screen."""
    class Context:
        notes: list[str] = []
        build = type("Build", (), {"report": {}})()

        def note(self, message: str) -> None:
            self.notes.append(message)

    ctx = Context()
    build._look_again(ctx, *tables(W__stocks_end__JET__US=moved(seasonal(), 40.0)))
    assert len(ctx.build.report["unusual_figures"]) == 1 and not ctx.notes
    monkeypatch.setattr(unusual, "find", lambda *_: 1 / 0)
    ctx.build.report.clear()
    build._look_again(ctx, *tables(W__stocks_end__JET__US=seasonal()))
    assert "unusual_figures" not in ctx.build.report and ctx.notes == ["BARREL could not look for unusual new figures: ZeroDivisionError."]


@pytest.mark.data
def test_the_live_dataset_has_only_a_few(repo):
    """The list is for a person to read. If a tenth of all series were on it, nobody would."""
    core = repo._base()._core
    series = pd.DataFrame([asdict(i) for i in core.info.values()])
    keys = np.repeat(list(core.slices), [s.stop - s.start for s in core.slices.values()])
    found = unusual.find(series, pd.DataFrame({"key": keys, "period": core.dates(), "value": core.value}), checks.NEEDED)
    assert len(found) < 0.02 * len(series)
    for f in found:
        period, value = repo.latest(f["key"])
        assert f"{period:%Y-%m-%d}" == f["period"] and value == pytest.approx(f["value"])
