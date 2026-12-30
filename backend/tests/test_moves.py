"""Large moves: they match the raw series, use only earlier data, and lead to an autopsy."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from barrel.analytics import anomalies as A
from barrel.analytics import autopsy as U
from barrel.analytics import events as E
from barrel.analytics import moves as V
from barrel.analytics import pricing as P
from barrel.analytics import signal_features as F
from barrel.core.calendar import release_for
from barrel.core.taxonomy import find_region
from later_data import later_repo

pytestmark = pytest.mark.data


@pytest.fixture(scope="module")
def stocks(repo) -> list[V.Move]:
    return V.large(repo, kind="stocks")


@pytest.fixture(scope="module")
def prices(repo) -> list[V.Move]:
    return V.large(repo, kind="price")


def test_stock_moves_match_the_published_series(repo, stocks):
    assert len(stocks) >= 40 and [m.size for m in stocks] == sorted((m.size for m in stocks), reverse=True)
    for m in stocks[:25]:
        s = repo.get(m.key)
        assert m.value == pytest.approx(s[m.week]) and m.change == pytest.approx(s[m.week] - s[m.base], abs=1e-6) and m.week - m.base == pd.Timedelta(weeks=4)
        past = [s.get(m.week - pd.Timedelta(weeks=52 * k)) - s.get(m.base - pd.Timedelta(weeks=52 * k)) for k in range(1, 6)]
        assert min(past) - 1e-6 <= m.usual <= max(past) + 1e-6 or abs(m.usual - np.median(past)) < 0.35 * abs(m.change), m.id      # the pool also holds the weeks next to it
        assert abs(m.score) >= A.ENTER and m.large
        normal = A.watch(repo).median[A.watch(repo).row(m.week), A.watch(repo).columns[m.product, "US", "stocks"]]
        assert abs(m.change - m.usual) >= V.SMALLEST / 100 * normal                                       # large enough for the whole country
    assert min(m.base for m in stocks) >= F.FIRST_WEEK + pd.Timedelta(weeks=V.BEFORE)                      # a replay can start before each of them


def test_price_moves_match_the_daily_prices(repo, prices):
    assert len(prices) >= 20
    for m in prices[:15]:
        weekly = P.weekly(P.daily(repo, m.measure))
        assert m.value == pytest.approx(weekly[m.week]) and m.change == pytest.approx(weekly[m.week] - weekly[m.base]) and \
            m.size == pytest.approx(abs(m.change) / m.usual) and m.size >= V.PRICE_TIMES


def test_moves_in_one_direction_lie_apart(stocks, prices):
    for rows in (stocks, prices):
        by: dict[tuple, list[pd.Timestamp]] = {}
        for m in rows:
            by.setdefault((m.product, m.region, m.measure, m.change > m.usual if m.kind == "stocks" else m.change > 0), []).append(m.week)
        assert all((b - a).days >= 7 * V.APART for weeks in by.values() for a, b in zip(sorted(weeks), sorted(weeks)[1:]))


def test_a_move_is_judged_with_earlier_data_only(repo, stocks, prices):
    for m in (stocks[0], stocks[7], prices[0], prices[5]):
        day = release_for("W", m.week.date()).at
        assert V.find(later_repo(repo, max(day, release_for("D", m.week.date()).at)), m.id) == V.find(repo, m.id) == m


def test_filters_and_turns(repo, stocks, prices):
    both = V.large(repo)
    assert len(both) == len(stocks) + len(prices) and [m.kind for m in both[:6]] == ["stocks", "price"] * 3
    assert {m.product for m in V.large(repo, product="DISTILLATE")} == {"DISTILLATE"} and V.large(repo, product="ULSD") == V.large(repo, product="DISTILLATE")
    assert {m.region for m in V.large(repo, region="P1C", kind="stocks")} == {"P1C"}


def test_the_colonial_leak_is_among_the_moves(repo):
    """The fall when the line stopped, and the rebound when it ran again."""
    fall, rebound = sorted((m for m in V.large(repo, product="GASOLINE", region="P1C", kind="stocks") if pd.Timestamp("2016-09-09") < m.week <= pd.Timestamp("2016-10-28")),
                           key=lambda m: m.week)
    assert fall.change < 0 < rebound.change and all("colonial-line1-leak-2016-09" in [e.id for e in V.alongside(E.library(), m)] for m in (fall, rebound))


def test_an_earlier_view_links_events_only_by_the_place_where_they_happened(stocks, prices):
    """Which other regions felt an event is hindsight."""
    library, fewer = E.library(), 0
    for m in (*stocks, *prices):
        full, past = ({e.id for e in V.alongside(library, m, day)} for day in (None, "2026-12-28"))
        assert past <= full and {library.find(id).region for id in past} <= {m.region, find_region(m.region).parent, "US"}, m.id
        fewer += len(past) < len(full)
    assert fewer > 10


def test_a_view_from_before_the_alerts_still_has_prices(repo):
    found = V.large(repo.view("2009-06-01"))
    assert found and {m.kind for m in found} == {"price"} and all(m.week <= pd.Timestamp("2009-05-29") for m in found)


def test_an_autopsy_can_start_from_a_move(repo, stocks, prices):
    for m in (stocks[0], prices[0]):
        body = U.report(repo, m.id)
        assert (body["id"], body["kind"], body["title"], body["region"]) == (m.id, m.kind, m.title, m.region) and len(body["steps"]) == 10
        assert body["base_week"] == f"{m.base:%Y-%m-%d}"
        assert all(s["no_cause"] for s in body["steps"] if any(p["basis"] == "source" for p in s["cause"]))      # sources speak about an event, not about the move


def test_an_ordinary_move_can_be_picked_too(repo):
    m = V.find(repo, "move:DISTILLATE.P1.stocks:2019-06-07")
    assert not m.large and m.week == pd.Timestamp("2019-06-07") and np.isfinite(m.size)


@pytest.mark.parametrize("id", ["move:x", "move:DISTILLATE.P9.stocks:2022-05-27", "move:DISTILLATE.P1.stocks:1980-05-30", "move:ULSD_NYH_USGC:2090-01-06",
                                "move:DISTILLATE.P1.stocks:2022-13-27", "move:NOPE:2022-05-27", "move:ETHANOL.US.stocks:2022-05-27"])
def test_an_unknown_move_is_refused(repo, id):
    with pytest.raises(LookupError) as found:
        V.find(repo, id)
    assert not isinstance(found.value, (KeyError, IndexError))
