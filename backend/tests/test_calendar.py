"""Release dates and seasonal weeks.

A release date that is too early leaks the future into every historical view, so these
tests compare the rule with dates that EIA published, not with the rule's own logic.
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone

import numpy as np
import pandas as pd
import pytest

from barrel.config import get_settings
from barrel.core import calendar as C

FRIDAY = 4
SAVED = json.loads((get_settings().reference_dir / "release_calendar.json").read_text(encoding="utf-8"))
WEEKLY = {date.fromisoformat(r["week_ending"]): r for r in SAVED["wpsr"]}


@pytest.fixture
def rule(monkeypatch):
    """The calendar's own rule, without the saved EIA dates."""
    for name in [n for n in vars(C) if n.startswith("_confirmed")]:
        monkeypatch.setattr(C, name, dict)
    return C


def day_of(text: str) -> date:
    return date.fromisoformat(text)


# ---------------------------------------------------------------------------
# Federal holidays
# ---------------------------------------------------------------------------
def test_all_eleven_holidays_of_2026():
    assert C.federal_holidays(2026) == {day_of(d) for d in (
        "2026-01-01", "2026-01-19", "2026-02-16", "2026-05-25", "2026-06-19",
        "2026-07-03",                          # 4 July is a Saturday, so Friday is the day off
        "2026-09-07", "2026-10-12", "2026-11-11", "2026-11-26", "2026-12-25")}


@pytest.mark.parametrize("holiday, day_off", [
    ("2021-06-19", "2021-06-18"), ("2021-07-04", "2021-07-05"), ("2021-12-25", "2021-12-24"), ("2022-12-25", "2022-12-26"), ("2023-11-11", "2023-11-10"),
])
def test_weekend_holidays_move_to_the_nearest_weekday(holiday, day_off):
    days = C.federal_holidays(day_of(day_off).year)
    assert day_of(day_off) in days and day_of(holiday) not in days
    assert not C.is_business_day(day_of(day_off))


def test_new_year_can_be_observed_in_the_old_year():
    assert day_of("2021-12-31") in C.federal_holidays(2021)      # 1 January 2022 was a Saturday
    assert C.is_business_day(day_of("2022-01-03"))
    assert not C.is_business_day(day_of("2023-01-02"))           # 1 January 2023 was a Sunday


def test_juneteenth_starts_in_2021():
    assert not any(d.month == 6 for year in range(2000, 2021) for d in C.federal_holidays(year))
    assert all(any(d.month == 6 for d in C.federal_holidays(year)) for year in range(2021, 2031))


# ---------------------------------------------------------------------------
# Weekly report: the rule
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("week, released", [("2026-12-18", "2026-12-23T10:30:00-05:00"), ("2026-07-10", "2026-07-15T10:30:00-04:00")])
def test_normal_week_comes_out_on_wednesday_at_half_past_ten_eastern(rule, week, released):
    release = rule.wpsr_release(day_of(week))
    assert release.at.isoformat() == released and release.basis == "rule"


@pytest.mark.parametrize("week, thursday", [
    ("2026-01-16", "2026-01-22"), ("2026-02-13", "2026-02-19"), ("2026-05-22", "2026-05-28"), ("2026-09-04", "2026-09-10"), ("2026-10-09", "2026-10-15"),
    ("2027-07-02", "2027-07-08"),              # 4 July 2027 is a Sunday, observed on Monday
])
def test_monday_holiday_moves_the_report_to_thursday(rule, week, thursday):
    assert rule.wpsr_release(day_of(week)).at.date() == day_of(thursday)


def test_midweek_holiday_moves_the_report_but_a_late_one_does_not(rule):
    assert rule.wpsr_release(day_of("2026-11-06")).at.date() == day_of("2026-11-12")      # Veterans Day on Wednesday
    assert rule.wpsr_release(day_of("2024-06-14")).at.date() == day_of("2024-06-20")      # Juneteenth on Wednesday
    assert rule.wpsr_release(day_of("2026-11-20")).at.date() == day_of("2026-11-25")      # Thanksgiving on Thursday
    assert rule.wpsr_release(day_of("2026-06-12")).at.date() == day_of("2026-06-17")      # Juneteenth on Friday


@pytest.mark.parametrize("week, released", [
    ("2026-12-18", "2026-12-23"), ("2026-12-25", "2026-12-30"), ("2027-01-01", "2027-01-06"),      # both holidays fall on a Friday
    ("2023-12-22", "2023-12-28"), ("2023-12-29", "2024-01-04"),                                    # both fall on a Monday
])
def test_christmas_and_new_year_weeks(rule, week, released):
    assert rule.wpsr_release(day_of(week)).at.date() == day_of(released)


@pytest.mark.parametrize("week, friday", [("2012-12-21", "2012-12-28"), ("2013-12-20", "2013-12-27"), ("2018-12-21", "2018-12-28"),
                                          ("2019-12-20", "2019-12-27"), ("2024-12-20", "2024-12-27")])
def test_christmas_in_midweek_moves_the_report_to_friday(rule, week, friday):
    assert rule.wpsr_release(day_of(week)).at.date() == day_of(friday)


def test_holiday_weeks_come_out_at_noon(rule):
    moved = [r for r in WEEKLY.values() if r["source"] == "wpsr_calendar" and "because of" in r["note"]]
    assert moved and all(rule.wpsr_release(day_of(r["week_ending"])).at.isoformat() == r["release_at"] for r in moved)


# ---------------------------------------------------------------------------
# Weekly report: EIA's published dates
# ---------------------------------------------------------------------------
def test_saved_dates_replace_the_rule():
    late = C.wpsr_release(day_of("2022-06-17"))                  # a hardware failure delayed this report by six days
    assert late.at.isoformat() == "2022-06-29T10:30:00-04:00" and late.basis == "confirmed"
    assert C.wpsr_release(day_of("2024-12-20")).at.date() == day_of("2024-12-27")
    assert C.wpsr_release(day_of("2027-01-15")).at.isoformat() == "2027-01-21T12:00:00-05:00"


def test_weeks_around_the_turn_of_2026_are_confirmed():
    for week, released in (("2026-12-18", "2026-12-23"), ("2026-12-25", "2026-12-30"), ("2027-01-01", "2027-01-06")):
        release = C.wpsr_release(day_of(week))
        assert release.at.isoformat() == f"{released}T10:30:00-05:00" and release.basis == "confirmed"


def test_every_saved_date_is_plausible():
    assert list(WEEKLY) == sorted(WEEKLY) and len(WEEKLY) == len(SAVED["wpsr"]) > 1300
    for week, row in WEEKLY.items():
        at = datetime.fromisoformat(row["release_at"])
        assert week.weekday() == FRIDAY, row
        assert at.utcoffset() == at.astimezone(C.EASTERN).utcoffset(), row           # the right side of daylight saving
        assert timedelta(days=4) < at.replace(tzinfo=None) - datetime.combine(week, time()) < timedelta(days=13), row
        assert C.is_business_day(at.date()), row


def test_every_saved_date_names_its_source():
    known = {*SAVED["source"]["pages"], "news_report"}
    for row in (*SAVED["wpsr"], *SAVED["psm"], *SAVED["retail"], *SAVED["unresolved"]):
        assert row["source"] in known
        assert row.get("time_basis", "stated") in SAVED["time_basis"]
    assert [r["week_ending"] for r in SAVED["wpsr"] if r.get("basis") == "assumption"] == [r["week_ending"] for r in SAVED["wpsr"] if r["source"] == "news_report"]


def test_a_saved_date_says_how_well_it_is_known():
    """The file marks many times as assumed, or as the latest possible. A reader must not take them for EIA's own statement."""
    weeks = {"2026-12-18": "confirmed", "2002-01-11": "hour_assumed", "2002-01-18": "latest", "2025-12-19": "news"}
    assert {week: C.wpsr_release(day_of(week)).basis for week in weeks} == weeks
    assert C.psm_release(day_of("2026-09-30")).basis == "hour_assumed" and C.psm_release(day_of("1990-01-31")).basis == "rule"
    assert set(C._MARKS) == set(SAVED["time_basis"]) and {r.basis for r in C._confirmed().values()} | {"rule"} == set(C.BASIS)


def test_rule_agrees_with_eia_in_98_percent_of_weeks(rule):
    gaps = Counter((datetime.fromisoformat(r["release_at"]).date() - rule.wpsr_release(week).at.date()).days for week, r in WEEKLY.items())
    assert gaps[0] / sum(gaps.values()) > 0.97
    planned = [week for week, r in WEEKLY.items() if r["source"] in ("wpsr_calendar", "wpsr_schedule")]
    assert len(planned) >= 68 and all(datetime.fromisoformat(WEEKLY[w]["release_at"]).date() == rule.wpsr_release(w).at.date() for w in planned)


# ---------------------------------------------------------------------------
# Monthly report and other frequencies
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("month_end, released", [
    ("2026-09-30", "2026-11-30"), ("2026-10-31", "2026-12-31"),          # both stated on EIA's page
    ("2026-11-30", "2027-01-29"), ("2026-12-31", "2027-02-26"),          # 30 January and 28 February 2027 fall on a weekend
    ("2021-10-31", "2021-12-30"),                                        # 31 December 2021 was a holiday
    ("2023-12-31", "2024-02-29"),                                        # leap year
])
def test_monthly_report_comes_out_on_the_last_business_day_two_months_later(rule, month_end, released):
    assert rule.psm_release(day_of(month_end)).at.date() == day_of(released)


def test_monthly_release_depends_on_the_month_not_the_day(rule):
    assert rule.psm_release(day_of("2026-11-01")) == rule.psm_release(day_of("2026-11-30"))


def test_monthly_rule_against_dates_that_eia_published(rule):
    gaps = {r["month"]: (datetime.fromisoformat(r["release_at"]).date() - rule.psm_release(pd.Period(r["month"], "M").end_time.date()).at.date()).days
            for r in SAVED["psm"] if r["month"] >= "2015-04"}
    assert len(gaps) >= 134
    assert sum(g == 0 for g in gaps.values()) / len(gaps) > 0.94
    assert {m for m, g in gaps.items() if g > 0} == {"2016-01", "2016-04", "2018-12", "2019-06", "2022-04", "2025-11", "2026-06"}


def test_late_monthly_reports_use_the_saved_date():
    assert C.psm_release(day_of("2019-06-30")).at.date() == day_of("2019-09-12")
    assert C.psm_release(day_of("2025-11-30")).at.date() == day_of("2026-02-06")


@pytest.mark.parametrize("month_end, released", [
    ("2026-09-30", "2026-12-01"),              # the stamp in EIA's own file
    ("2026-10-31", "2027-01-04"),              # New Year's Day and a weekend follow the supply report
])
def test_crude_at_the_lease_is_priced_one_business_day_after_the_supply_report(month_end, released):
    rule_of = C.schedule_of("M.price_first_purchase.LLS.P3")
    assert C.schedule_of("M.stocks_end.CRUDE.US") == "M" and C.schedule_of("D.price_spot.WTI.Cushing, OK") == "D"
    assert C.release_for(rule_of, day_of(month_end)).at.date() == day_of(released) > C.release_for("M", day_of(month_end)).at.date()


def test_daily_prices_wait_three_business_days(rule):
    assert rule.release_for("D", day_of("2026-12-18")).at.isoformat() == "2026-12-23T13:00:00-05:00"
    assert rule.release_for("D", day_of("2026-12-23")).at.date() == day_of("2026-12-29")         # skips Christmas and the weekend


def test_release_for_routes_each_frequency():
    assert C.release_for("W", day_of("2026-12-18")) == C.wpsr_release(day_of("2026-12-18"))
    assert C.release_for("M", day_of("2026-09-30")) == C.psm_release(day_of("2026-09-30"))


def test_annual_data_is_not_treated_like_daily_prices():
    try:
        at = C.release_for("A", day_of("2025-12-31")).at
    except ValueError:
        return
    assert at.date() > day_of("2026-06-30")


# ---------------------------------------------------------------------------
# What was known at a moment
# ---------------------------------------------------------------------------
WEEKS = C.week_endings(day_of("2026-11-06"), day_of("2027-01-01"))


@pytest.mark.parametrize("as_of, week", [
    (datetime(2026, 12, 23, 10, 29, tzinfo=C.EASTERN), "2026-12-11"),          # one minute before the release
    (datetime(2026, 12, 23, 10, 30, tzinfo=C.EASTERN), "2026-12-18"),
    (datetime(2026, 12, 23, 10, 30), "2026-12-18"),                            # a time without a zone is Eastern
    (datetime(2026, 12, 23, 15, 29, tzinfo=timezone.utc), "2026-12-11"),       # 10:29 Eastern
    (date(2026, 12, 23), "2026-12-18"),                                        # a date means the end of that day
    (date(2026, 12, 29), "2026-12-18"),
    (date(2026, 12, 30), "2026-12-25"),
])
def test_latest_known_week(as_of, week):
    assert C.latest_known("W", as_of, WEEKS) == pd.Timestamp(week)


def test_latest_known_month_and_nothing_known():
    months = pd.date_range("2026-01-31", "2026-12-31", freq="ME")
    assert C.latest_known("M", date(2026, 12, 29), months) == pd.Timestamp("2026-09-30")
    assert C.latest_known("M", date(2026, 12, 31), months) == pd.Timestamp("2026-10-31")
    assert C.latest_known("W", date(2026, 11, 1), WEEKS) is None


def test_no_week_is_known_before_it_is_released():
    for day in pd.date_range("2026-11-12", "2027-01-05"):
        known = C.latest_known("W", day.date(), WEEKS)
        end_of_day = datetime.combine(day.date(), time(23, 59), tzinfo=C.EASTERN)
        assert C.wpsr_release(known.date()).at <= end_of_day < C.wpsr_release(known.date() + timedelta(days=7)).at


# ---------------------------------------------------------------------------
# Seasonal weeks
# ---------------------------------------------------------------------------
def season(*days: str) -> list[int]:
    return C.season_week(pd.DatetimeIndex(days)).tolist()


def test_season_week_is_always_1_to_52():
    weeks = C.season_week(pd.date_range("1982-01-01", "2040-12-31"))
    assert weeks.min() == 1 and weeks.max() == 52


def test_season_week_at_the_edges_of_the_year():
    assert season("2026-01-01", "2026-01-07", "2026-01-08") == [1, 1, 2]
    assert season("2026-12-23", "2026-12-24", "2026-12-31") == [51, 52, 52]
    assert season("2024-12-31", "2025-12-31", "2028-12-31") == [52, 52, 52]        # leap years included


def test_leap_day_does_not_move_the_rest_of_the_year():
    assert season("2024-02-28", "2024-02-29", "2024-03-01") == season("2023-02-28", "2023-02-28", "2023-03-01")
    plain, leap = pd.date_range("2023-01-01", "2023-12-31"), pd.date_range("2024-01-01", "2024-12-31")
    leap = leap[~((leap.month == 2) & (leap.day == 29))]
    assert (C.season_week(plain) == C.season_week(leap)).all()


def test_years_with_53_fridays_have_no_week_53_and_no_empty_week():
    fridays = C.week_endings(date(1982, 1, 1), date(2040, 12, 31))
    count = Counter(fridays.year)
    assert count[2021] == 53 and count[2027] == 53
    for year in count:
        assert set(C.season_week(fridays[fridays.year == year])) == set(range(1, 53)), year


def test_week_endings_are_fridays_and_include_both_ends():
    weeks = C.week_endings(day_of("2026-12-18"), day_of("2027-01-01"))
    assert [str(d.date()) for d in weeks] == ["2026-12-18", "2026-12-25", "2027-01-01"]


def test_release_times_of_many_days_follow_the_rule_for_one_day():
    days = pd.date_range("1986-01-02", "2027-03-31", freq="D")
    many = C.release_times("D", days)
    sample = np.r_[np.arange(0, len(days), 7), np.arange(len(days) - 800, len(days))]        # every weekday, and two years in full
    assert [many[i] for i in sample] == [C.release_for("D", days[i].date()).at.timestamp() for i in sample]


def test_release_times_keep_the_order_of_weeks_and_months():
    weeks = pd.date_range("2026-10-02", periods=14, freq="W-FRI")
    assert C.release_times("W", weeks).tolist() == [C.release_for("W", w.date()).at.timestamp() for w in weeks]
    assert C.release_times("M", weeks[:0]).size == 0
