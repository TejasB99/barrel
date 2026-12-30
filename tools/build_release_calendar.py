"""Write data/reference/release_calendar.json from EIA's own release pages.

    python tools/build_release_calendar.py                    read the current schedule pages
    python tools/build_release_calendar.py --history FOLDER   also read the old "What's New" notices
    python tools/build_release_calendar.py --check            compare the saved calendar with the rule

EIA's schedule pages show about two years. Each run therefore adds to the saved
calendar and keeps the rows that EIA no longer shows. Run it every few months, and
always in December, when EIA adds the next year.

What counts as a date
    Every row holds a date that EIA states, or the latest time that fits what EIA
    states. ``time_basis`` says which. One row rests on news reports instead, and is
    marked ``"basis": "assumption"``.

Why the newsletter matters
    EIA's past weekly reports sit in an archive that is closed to automated tools. The
    list of "This Week in Petroleum" issues is open. That newsletter discussed the new
    weekly figures and came out on the same day, after them. So its date is the latest
    day on which the weekly figures can have been published.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import time as clock
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path

import httpx
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from barrel.config import get_settings  # noqa: E402
from barrel.core import calendar  # noqa: E402
from barrel.core.calendar import EASTERN  # noqa: E402
from barrel.store.raw import RawStore, atomic_write_bytes  # noqa: E402

SOURCE = "eia_calendar"
EIA = "https://www.eia.gov"
WHATS_NEW = f"{EIA}/about/new/"
READ_ON = "2026-12-29"                       # when we read the statements typed in below

STANDARD = time(10, 30)
NOON = time(12, 0)
NEWSLETTER = time(13, 0)                     # "after 1:00 p.m.", from the newsletter's own schedule
STANDARD_SINCE = date(2009, 1, 7)            # EIA's notice of 15 December 2008 restored 10:30 from this release


# ---------------------------------------------------------------------------
# Sources
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Page:
    """A page that this tool downloads."""

    title: str
    url: str
    file: str
    marker: bytes                            # text that proves we received the right page
    states: str


PAGES = {
    "wpsr_calendar": Page(
        "Weekly Petroleum Status Report, release calendar file", f"{EIA}/petroleum/supply/weekly/includes/wpsr-calendar.json",
        "wpsr-calendar.json", b"data_for_date", "Date and time of every release in the coming year."),
    "wpsr_schedule": Page(
        "Weekly Petroleum Status Report, release schedule", f"{EIA}/petroleum/supply/weekly/schedule.php",
        "wpsr-schedule.html", b"Alternate release date", "Weeks that move because of a holiday. All other weeks: Wednesday, 10:30 a.m. Eastern."),
    "wpsr_issues": Page(
        "Weekly Petroleum Status Report, previous issues", f"{EIA}/petroleum/supply/weekly/",
        "wpsr.html", b"Previous Issues", "Dates on which the latest issues came out."),
    "newsletter": Page(
        "This Week in Petroleum, list of issues from 2002 to 2025", f"{EIA}/petroleum/weekly/",
        "newsletter.html", b"Week ending", "Release date and week ending of each newsletter. The weekly report came out earlier on the same day."),
    "newsletter_schedule": Page(
        "This Week in Petroleum, holiday release schedule", f"{EIA}/petroleum/weekly/includes/schedule.php",
        "newsletter-schedule.html", b"Alternate release date", "Newsletter release times in the holiday weeks of 2024 and 2025."),
    "retail_schedule": Page(
        "Gasoline and Diesel Fuel Update, holiday release schedule", f"{EIA}/petroleum/gasdiesel/schedule.php",
        "retail-schedule.html", b"Alternate release date", "Retail prices: about 10:00 a.m. Eastern on Tuesday, or on Wednesday after a Monday holiday."),
    "psm": Page(
        "Petroleum Supply Monthly", f"{EIA}/petroleum/supply/monthly/",
        "psm.html", b"Next Release Date", "Data month and date of the latest issue, and the date of the next one. No time of day."),
}

# Sources that we read one by one. The tool cites them but does not download them.
CITED = {
    "whats_new_rail": ("What's New, notices about crude oil movements by rail", WHATS_NEW,
                       "Each notice names its data month. These data are part of the monthly petroleum supply statistics and come out with them."),
    "whats_new_psm": ("What's New, notices about the Petroleum Supply Monthly", WHATS_NEW,
                      "The notice gives the date only. BARREL matched it to a data month by order."),
    "notice_2016": ("What's New, notice of 1 July 2016", WHATS_NEW,
                    "The April 2016 monthly report, posted on 30 June, lacked stock changes and product supplied. EIA corrected it on 1 July."),
    "press_350": ("Press release, December 2010", f"{EIA}/pressroom/releases/press350.php",
                  "The report for the week ending 24 December 2010 moved to Thursday 30 December at 11:00 a.m. The newsletter followed at 1:00 p.m."),
    "press_507": ("Press release, 29 June 2022", f"{EIA}/pressroom/releases/press507.php",
                  "After a hardware failure, one release on 29 June 2022 covered the weeks ending 17 June and 24 June."),
    "press_545": ("Press release, November 2023", f"{EIA}/pressroom/releases/press545.php",
                  "Because of a systems upgrade, one release on 15 November 2023 covered the weeks ending 3 November and 10 November."),
    "press_580": ("Press release, 3 December 2025", f"{EIA}/pressroom/releases/press580.php",
                  "EIA failed to publish the weekly report on time on 3 December 2025. It does not say when the report came out."),
    "press_583": ("Press release, 10 February 2026", f"{EIA}/pressroom/releases/press583.php",
                  "The Petroleum Supply Monthly came out on 6 February 2026."),
}
NEWS = {"publisher": "Bloomberg", "title": "DOGE Cuts, Coding Issues Delayed a Key US Oil Report This Week",
        "url": "https://www.bloomberg.com/news/articles/2025-12-30/staffing-coding-issues-delayed-a-key-us-oil-report-this-week", "accessed": READ_ON,
        "states": "The report due in Christmas week 2025 came out on Monday 29 December, at about 5 p.m. We read the headline and a search extract, not the article."}

TIME_BASIS = {
    "stated": "EIA states this date and time.",
    "standard": "EIA states the date. The time is its standard release time.",
    "upper_bound": "The latest time that fits what EIA states. The figures may have come out earlier.",
    "assumed": "EIA states the date only. The time is our assumption.",
}


@dataclass(frozen=True)
class Row:
    period: str                              # week ending, survey Monday or data month
    at: datetime
    source: str
    time_basis: str
    note: str
    basis: str = ""                          # "assumption" when the date itself is not from EIA

    def as_json(self, name: str) -> dict:
        row = {name: self.period, "release_at": self.at.isoformat(), "time_basis": self.time_basis, "source": self.source, "note": self.note}
        return {**row, "basis": self.basis} if self.basis else row


def eastern(day: date, at: time) -> datetime:
    return datetime.combine(day, at, tzinfo=EASTERN)


# Weekly dates typed in from a statement, because no table holds them.
STATEMENTS = [
    Row("2010-12-24", eastern(date(2010, 12, 30), time(11, 0)), "press_350", "stated",
        "Thursday, because many reporting companies were closed on Monday 27 December."),
    Row("2013-10-11", eastern(date(2013, 10, 23), NEWSLETTER), "newsletter", "upper_bound",
        "The list has no issue for this week, which fell in the October 2013 government shutdown. The next issue, on 23 October, reports changes from it, "
        "so the figures were public by then."),
    Row("2022-06-17", eastern(date(2022, 6, 29), STANDARD), "press_507", "standard", "A week late, after a hardware failure at EIA."),
    Row("2022-06-24", eastern(date(2022, 6, 29), STANDARD), "press_507", "standard", "On time, together with the delayed report for the week before."),
    Row("2023-11-03", eastern(date(2023, 11, 15), STANDARD), "press_545", "standard", "A week late, because of a planned systems upgrade at EIA."),
    Row("2023-11-10", eastern(date(2023, 11, 15), STANDARD), "press_545", "standard", "On time, together with the delayed report for the week before."),
    Row("2025-12-19", eastern(date(2025, 12, 29), time(17, 0)), "news_report", "assumed",
        "Christmas week. EIA's open pages no longer show this date, so it rests on news reports. The normal rule would say 24 December.", "assumption"),
]

# Monthly dates typed in from a statement, or that correct a notice.
PSM_STATEMENTS = [
    Row("2016-04", eastern(date(2016, 7, 1), NOON), "notice_2016", "assumed",
        "First posted on 30 June without product supplied or stock changes. EIA completed it on 1 July."),
    Row("2025-11", eastern(date(2026, 2, 6), NOON), "press_583", "assumed", "A week late."),
]

UNRESOLVED = [
    {"week_ending": "2005-05-27", "source": "newsletter", "note": "The list gives both 1 June and 2 June. BARREL keeps the later date, which is also the rule's."},
    {"week_ending": "2025-11-28", "source": "press_580", "note": "EIA says the report was late on 3 December 2025. It does not say when the report came out. The rule's 10:30 a.m. is too early."},
    {"weeks": "2025-10-31 to 2026-10-23", "source": "wpsr_schedule",
     "note": "Outside the weeks listed here, no open EIA page shows the actual dates. EIA's schedule says that Wednesday at 10:30 a.m. applies to all other weeks from January 2026."},
    {"months": "2008-02, 2008-04, 2014-06, 2020-06, 2020-07, 2020-08, 2021-03, 2026-05", "source": "whats_new_psm",
     "note": "We found no notice for these months. The rule applies."},
]

# A stronger source replaces a weaker one for the same period.
STRENGTH = ["press_350", "press_507", "press_545", "press_583", "notice_2016", "wpsr_calendar", "wpsr_schedule", "retail_schedule", "psm", "whats_new_rail",
            "whats_new_psm", "newsletter", "news_report"]


# ---------------------------------------------------------------------------
# Reading the pages
# ---------------------------------------------------------------------------
def plain(fragment: str) -> str:
    """Text of an HTML fragment, on one line."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def table_rows(page: str) -> Iterator[list[str]]:
    for tr in re.findall(r"(?is)<tr\b.*?</tr>", page):
        yield [plain(cell) for cell in re.findall(r"(?is)<t[hd]\b[^>]*>(.*?)</t[hd]>", tr)]


def long_date(text: str) -> date | None:
    """Read "January 22, 2026". Return None for anything else."""
    try:
        return datetime.strptime(text.strip(), "%B %d, %Y").date()
    except ValueError:
        return None


def clock_time(text: str) -> time:
    """Read "12:00 p.m." or "after 1:00 p.m."."""
    hour, minute, half = re.search(r"(\d{1,2}):(\d{2})\s*([ap])", text.lower()).groups()
    return time(int(hour) % 12 + (12 if half == "p" else 0), int(minute))


def holiday_table(page: str) -> Iterator[tuple[date, date, time | None, str]]:
    """Period, release day, time (when given) and holiday from an EIA holiday schedule."""
    for cells in table_rows(page):
        days = [long_date(c) for c in cells[:2]]
        if len(cells) >= 4 and all(days):
            if days[1].strftime("%A") != cells[2]:
                raise ValueError(f"EIA's schedule says {cells[1]} is a {cells[2]}. Read the page again.")
            yield days[0], days[1], clock_time(cells[3]) if len(cells) > 4 else None, cells[-1]


def calendar_file(payload: str) -> Iterator[Row]:
    for row in json.loads(payload):
        week, day = date.fromisoformat(row["data_for_date"]), date.fromisoformat(row["release_date"])
        note = f"{day:%A}, because of {row['holiday_name']}." if row["holiday_delayed"] else "Standard day and time."
        yield Row(week.isoformat(), eastern(day, time.fromisoformat(row["release_time"])), "wpsr_calendar", "stated", note)


def newsletter_issues(page: str) -> Iterator[tuple[date, date, str]]:
    """Week ending, issue date and the "week ending" cell, for each newsletter.

    The link holds the full issue date, so it is safer than the day number in the table.
    The links lead into EIA's archive. This tool reads the dates and never opens them.
    """
    link = re.compile(r'href="[^"]*/petroleum/weekly/archive/(?:\d{4}/)?(\d{6})/')
    for tr in re.findall(r"(?is)<tr\b.*?</tr>", page):
        found = link.search(tr)
        if found:
            issued = datetime.strptime(found[1], "%y%m%d").date()
            days = [c for c in map(plain, re.findall(r"(?is)<td\b[^>]*>(.*?)</td>", tr)) if re.fullmatch(r"(?:\d{1,2}/)?\d{1,2}|NA", c)]
            yield issued - timedelta(days=(issued.weekday() - 4) % 7 or 7), issued, days[1]


def newsletter_rows(page: str, schedule: str) -> Iterator[Row]:
    times = {day: at for _, day, at, _ in holiday_table(schedule)}
    skipped = {row["week_ending"] for row in UNRESOLVED if "week_ending" in row}
    for week, issued, stated in newsletter_issues(page):
        if stated == "NA" or week.isoformat() in skipped:        # an issue without new weekly figures, or a date we cannot trust
            continue
        if issued == week + timedelta(days=5):
            if issued >= STANDARD_SINCE:
                yield Row(week.isoformat(), eastern(issued, STANDARD), "newsletter", "standard", "Standard Wednesday.")
            else:
                yield Row(week.isoformat(), eastern(issued, NEWSLETTER), "newsletter", "assumed", "Wednesday.")
            continue
        holiday = any(d in calendar.federal_holidays(d.year) for d in (week + timedelta(days=n) for n in range(3, 7)))
        note = f"{issued:%A}, in a holiday week." if holiday else f"{issued:%A}, with no federal holiday in the week. The report itself may have come out earlier."
        yield Row(week.isoformat(), eastern(issued, times.get(issued, NEWSLETTER)), "newsletter", "upper_bound", note)


def recent_issues(page: str) -> set[date]:
    """Days on which the weekly report came out, from the list of previous issues."""
    return {date(*map(int, found)) for found in re.findall(r"wpsr_(\d{4})_(\d{2})_(\d{2})\.php", page)}


def psm_page(page: str) -> Iterator[Row]:
    text = plain(page)
    data = datetime.strptime(re.search(r"With Data for (\w+ \d{4})", text)[1], "%B %Y").date()
    latest, following = (long_date(re.search(rf"(?<!Next ){label}: (\w+ \d+, \d{{4}})", text)[1]) for label in ("Release Date", "Next Release Date"))
    yield Row(f"{data:%Y-%m}", eastern(latest, NOON), "psm", "assumed", "")
    yield Row(f"{data + timedelta(days=31):%Y-%m}", eastern(following, NOON), "psm", "assumed", "Planned date.")


# ---------------------------------------------------------------------------
# "What's New" notices: dates of past monthly reports
# ---------------------------------------------------------------------------
def notices(page: str) -> Iterator[tuple[date, str, str]]:
    """Date, title and text of each notice on one "What's New" page."""
    pattern = r'(?is)<h2>((?:(?!</h2>).)*)</h2>\s*<p class="dat"><i>(\w{3} \d{1,2}, \d{4})</i>(.*?)(?=<h2>|</div>)'
    for title, day, text in re.findall(pattern, page):
        yield datetime.strptime(day, "%b %d, %Y").date(), plain(title), plain(text)


def whats_new_pages(folder: Path) -> Iterator[str]:
    """Every "What's New" page, from the folder when it is there, otherwise slowly from EIA.

    Each page covers 30 days. The number in the address counts days back from today.
    """
    folder.mkdir(parents=True, exist_ok=True)
    back_to = (date.today() - date(2007, 10, 1)).days
    with httpx.Client(timeout=60, follow_redirects=True) as client:
        for days in range(0, back_to + 30, 30):
            path = folder / f"r_{days:05d}.html"
            if not path.exists():
                reply = client.get(WHATS_NEW, params={"r": days})
                reply.raise_for_status()
                path.write_bytes(reply.content)
                clock.sleep(2)
            yield path.read_bytes().decode("utf-8", "replace")


def psm_history(folder: Path) -> Iterator[Row]:
    """Release dates of the monthly report from EIA's own dated notices."""
    rail: dict[str, date] = {}
    posted: set[date] = set()
    for page in whats_new_pages(folder):
        for day, title, text in notices(page):
            if title.startswith("U.S. Movements of Crude Oil By Rail"):
                named = re.search(r"(?:for|through) ([A-Z][a-z]+ \d{4})", text)
                if named:
                    month = f"{datetime.strptime(named[1], '%B %Y'):%Y-%m}"
                    rail[month] = min(day, rail.get(month, day))
            elif title.startswith("Petroleum Supply Monthly"):
                posted.add(day)
    print(f"What's New: {len(rail)} rail notices that name a data month, {len(posted)} dates for the monthly report")
    for month in pd.period_range("2007-08", pd.Timestamp.now(), freq="M"):
        name, rule = str(month), calendar.psm_release(month.end_time.date()).at.date()
        if name in rail:
            yield Row(name, eastern(rail[name], NOON), "whats_new_rail", "assumed", _late(rail[name], rule))
            continue
        near = sorted(d for d in posted - set(rail.values()) if rule - timedelta(days=12) <= d <= rule + timedelta(days=10))
        if near:
            yield Row(name, eastern(near[0], NOON), "whats_new_psm", "assumed", _late(near[0], rule))


def _late(day: date, rule: date) -> str:
    gap = (day - rule).days
    return f"{gap} day{'s' if gap > 1 else ''} after the last business day of the month." if gap > 0 else ""


# ---------------------------------------------------------------------------
# Putting the calendar together
# ---------------------------------------------------------------------------
def merge(old: list[dict], name: str, new: list[Row]) -> list[dict]:
    """Keep the strongest evidence for each period. New evidence wins a tie."""
    best = {row[name]: row for row in old}
    for row in new:
        kept = best.get(row.period)
        if kept is None or STRENGTH.index(row.source) <= STRENGTH.index(kept["source"]):
            best[row.period] = row.as_json(name)
    return [best[period] for period in sorted(best)]


def apply_recent_issues(rows: list[Row], issued: set[date]) -> list[Row]:
    """Check planned dates against the list of issues that did come out, and correct them."""
    out = []
    for row in rows:
        week, plan = date.fromisoformat(row.period), row.at.date()
        covered = [d for d in issued if week < d <= week + timedelta(days=9)]
        if issued and min(issued) <= plan <= max(issued) and plan not in issued and covered:
            actual = min(covered)
            print(f"  week ending {week}: planned for {plan}, issued on {actual}")
            row = Row(row.period, eastern(actual, row.at.timetz().replace(tzinfo=None)), row.source, "standard", f"Issued on {actual:%A} instead of the planned {plan:%A}.")
        out.append(row)
    return out


def build(history: Path | None) -> dict:
    store = RawStore()
    text, accessed = {}, {}
    for key, page in PAGES.items():
        def check(data: bytes, page: Page = page) -> None:
            if page.marker not in data:
                raise ValueError(f"{page.url} does not contain {page.marker.decode()!r}")
        got = store.fetch(SOURCE, page.file, page.url, check=check, max_age_hours=6)
        text[key], accessed[key] = got.path.read_bytes().decode("utf-8", "replace"), got.checked_at[:10]

    weekly = [Row(week.isoformat(), eastern(day, at), "wpsr_schedule", "stated", f"{day:%A}, because of {holiday}.")
              for week, day, at, holiday in holiday_table(text["wpsr_schedule"])]
    weekly += apply_recent_issues(list(calendar_file(text["wpsr_calendar"])), recent_issues(text["wpsr_issues"]))
    weekly += [*newsletter_rows(text["newsletter"], text["newsletter_schedule"]), *STATEMENTS]
    retail = [Row(monday.isoformat(), eastern(day, time(10, 0)), "retail_schedule", "standard", f"{day:%A}, because of {holiday}.")
              for monday, day, _, holiday in holiday_table(text["retail_schedule"])]
    monthly = [*(psm_history(history) if history else ()), *psm_page(text["psm"]), *PSM_STATEMENTS]

    path = get_settings().reference_dir / "release_calendar.json"
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    pages = {key: {"title": p.title, "url": p.url, "accessed": accessed[key], "states": p.states} for key, p in PAGES.items()}
    pages |= {key: {"title": title, "url": url, "accessed": READ_ON, "states": states} for key, (title, url, states) in CITED.items()}
    return {
        "source": {"publisher": "U.S. Energy Information Administration", "pages": pages, "news_report": NEWS},
        "note": "Written by tools/build_release_calendar.py. Do not edit by hand. All times are Eastern. Each row holds a date that EIA states, "
                "or the latest time that fits what EIA states. core/calendar.py uses the weekly rows before its own rule.",
        "time_basis": TIME_BASIS,
        "wpsr": merge(old.get("wpsr", []), "week_ending", weekly),
        "psm": merge(old.get("psm", []), "month", monthly),
        "retail": merge(old.get("retail", []), "monday", retail),
        "unresolved": UNRESOLVED,
    }


def one_row_per_line(payload: dict) -> str:
    """JSON with one calendar row on each line, so that a change is easy to review."""
    parts = []
    for key, value in payload.items():
        if isinstance(value, list):
            body = ",\n".join("  " + json.dumps(row, ensure_ascii=False) for row in value)
            parts.append(f' "{key}": [\n{body}\n ]')
        else:
            parts.append(f' "{key}": ' + json.dumps(value, ensure_ascii=False, indent=1).replace("\n", "\n "))
    return "{\n" + ",\n".join(parts) + "\n}\n"


# ---------------------------------------------------------------------------
# Testing the rule
# ---------------------------------------------------------------------------
@contextmanager
def rule_only() -> Iterator[None]:
    """Make ``core.calendar`` ignore the saved calendar, so that we test the rule and not our own list."""
    names = [n for n in vars(calendar) if n.startswith("_confirmed")]
    saved = {n: getattr(calendar, n) for n in names}
    try:
        for n in names:
            setattr(calendar, n, dict)
        yield
    finally:
        for n, function in saved.items():
            setattr(calendar, n, function)


def compare_with_rule(payload: dict) -> list[dict]:
    """One line for each saved row: the rule's answer and the gap in days and hours."""
    out = []
    with rule_only():
        for row in payload["wpsr"]:
            out.append({"report": "weekly", "period": row["week_ending"], "rule": calendar.wpsr_release(date.fromisoformat(row["week_ending"])).at, "row": row})
        for row in payload["psm"]:
            out.append({"report": "monthly", "period": row["month"], "rule": calendar.psm_release(pd.Period(row["month"], "M").end_time.date()).at, "row": row})
    for line in out:
        line["actual"] = datetime.fromisoformat(line["row"]["release_at"])
        line["days"] = (line["actual"].date() - line["rule"].date()).days
    return out


def report(payload: dict) -> None:
    lines = compare_with_rule(payload)
    for kind in ("weekly", "monthly"):
        rows = [x for x in lines if x["report"] == kind]
        gaps = Counter(x["days"] for x in rows)
        print(f"\n{kind}: {len(rows)} rows from {rows[0]['period']} to {rows[-1]['period']}. Days after the rule: {dict(sorted(gaps.items()))}")
        for x in rows:
            if x["days"] > 0:
                print(f"  {x['period']}  rule {x['rule']:%a %d %b %Y %H:%M}  actual {x['actual']:%a %d %b %Y %H:%M}  {x['row']['source']}: {x['row']['note']}")
    stated = [x for x in lines if x["row"]["time_basis"] == "stated"]
    early = [x for x in stated if x["rule"] < x["actual"]]
    print(f"\nOf {len(stated)} weekly rows with a stated time, the rule is too early for {len(early)}: {[x['period'] for x in early]}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--history", type=Path, metavar="FOLDER", help="also read EIA's What's New notices; saved pages are kept in this folder")
    parser.add_argument("--check", action="store_true", help="only compare the saved calendar with the rule")
    args = parser.parse_args()
    path = get_settings().reference_dir / "release_calendar.json"
    if args.check:
        report(json.loads(path.read_text(encoding="utf-8")))
        return
    payload = build(args.history)
    atomic_write_bytes(path, one_row_per_line(payload).encode("utf-8"))
    print({key: len(payload[key]) for key in ("wpsr", "psm", "retail", "unresolved")}, "->", path)
    print("weekly evidence:", dict(Counter((r["source"], r["time_basis"]) for r in payload["wpsr"])))
    print("monthly evidence:", dict(Counter(r["source"] for r in payload["psm"])))
    report(payload)


if __name__ == "__main__":
    main()
