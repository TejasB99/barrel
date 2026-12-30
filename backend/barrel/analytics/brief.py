"""The morning brief: what the latest weekly report changed, most unusual first.

``build(repo)`` describes the newest report in ``repo``. For an earlier week, pass a view of the
data as it stood when that week's report came out: ``repo.view(released_at)``. ``rows`` gives the
same numbers for any list of measures, which is how the watchlist is filled.

``brief_measures`` says how unusual each change is. This module turns the changes into a short
list with no two lines that say the same thing:

* The country and a region that move the same way in the same measure are one line. The most
  unusual one leads and the others are listed under it.
* Output that follows refinery runs joins the utilization line.
* A tightness score that moves with stocks joins the stocks line. An alert that has just opened
  joins the change it belongs to.
* Crack spreads that move together are one line. So are WTI and Brent.

Prices, tightness, alerts and movements come from other modules. Each is imported where it is used.
If one is missing or fails, the brief leaves that part out and says why in ``left_out``.

The brief holds facts only. What BARREL expects comes from models, which need longer, and is in
``brief_forecasts``.
"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass, field
from typing import Callable, TypeVar

import numpy as np
import pandas as pd

from ..config import get_settings
from ..core.taxonomy import PADDS, PRODUCTS, REGIONS, DataClass
from ..store import edition
from ..store.repo import Repo
from . import brief_events as E
from . import brief_lines as L
from . import brief_measures as M
from . import brief_sections as Q
from . import brief_text as X
from . import signal_features as F
from .brief_measures import Reading, Subject
from .lineage import series_ref

log = logging.getLogger("barrel.brief")
T = TypeVar("T")

FIRST_VIEW = 12                 # lines a reader sees before asking for more
NOTABLE = 25.0                  # percent of weeks. A more common change waits behind "Show all"
FEWEST = 5                      # a quiet week still shows this many lines, marked as ordinary
FOLLOWS = 0.6                   # share of a change that refinery runs must explain before the two count as one
VERY_UNUSUAL = 2.0              # percent of weeks. A change this rare leads its line whatever alert opened with it
MOST_ALSO = 3                   # tightness scores and alerts listed under one line, of each kind
WORTH_LISTING = 40.0            # percent of weeks. A more common change is not listed under a line, unless it is the national total
FIRST_BRIEF = 366               # weekly reports needed before a rank means much. The first brief is for the week ending 1 January 2010
WEEK = pd.Timedelta(days=7)

WEEKLY = {"name": "EIA, Weekly Petroleum Status Report", "url": "https://www.eia.gov/petroleum/supply/weekly/"}
SPOT = {"name": "EIA, daily spot prices from Refinitiv", "url": "https://www.eia.gov/dnav/pet/pet_pri_spt_s1_d.htm"}
OWN = {"name": "BARREL, calculated from EIA's weekly report", "url": None}
_NOT_HERE = "This part of BARREL is not installed yet."
_FAILED = "BARREL could not work this out. The log has the details."

#: The numbers a trader looks for first, whatever moved.
GLANCE = (
    "stocks.CRUDE.US", "stocks.CRUDE.CUSHING", "stocks.GASOLINE.US", "stocks.DISTILLATE.US", "stocks.JET.US", "utilization.CRUDE.US", "runs.CRUDE.US",
    "production.CRUDE.US", "imports.CRUDE.US", "exports.CRUDE.US", "demand.TOTAL.US", "demand.GASOLINE.US", "demand.DISTILLATE.US",
)
PRICE_BOARD = ("price.WTI", "price.BRENT", "price.GASOLINE_NYH", "price.GASOLINE_USGC", "price.ULSD_NYH", "price.ULSD_USGC", "price.JET_USGC",
               "spread.CRACK_321_USGC_WTI", "spread.ULSD_NYH_USGC", "spread.GASOLINE_NYH_USGC")
#: Measured for every brief. Anything else in the catalogue is measured when a watchlist asks for it.
_ALWAYS = {*GLANCE, *PRICE_BOARD, *(f"runs.CRUDE.{r}" for r in PADDS)}

#: Behind an alert. The alert compares with the middle value, which one odd year cannot move. Only averages add up.
ALERT_LINES = ("Each line is a four-week average against its average in the same weeks of the last five years. The effects are in kb/d, and they add up to how much faster stocks built or drew "
               "than in those years. The sentence compares with the middle value instead, so its gap can differ from these effects.")

METHOD = [
    "The brief ranks changes by how unusual they are, not by how many barrels they move.",
    "Usual means the middle change for the same weeks of the last five years, two weeks either side. The surprise is the distance from that, in units of its usual spread.",
    "The usual spread is the middle distance of those weeks from the usual change. If most of them had exactly the same change, that is zero, and BARREL uses the average distance instead.",
    "The rank is the share of weeks in the last ten years with a surprise at least that large in the same series. About 1 week in 14 means 7% of weeks.",
    "Weekly exports have a shorter history. Before September 2016 EIA repeated older monthly figures from week to week, so BARREL leaves those weeks out.",
    "Changes that say the same thing share one line. An alert that has just opened leads its line when it is rarer than the change.",
    "A surprise must also be large enough to matter: at least 0.14 MMbbl, 20 kb/d, 1 point of utilization, 5 points of tightness, 1 c/gal or $0.50/bbl.",
    "Crude inventories are commercial stocks. The Strategic Petroleum Reserve appears only as a line that helps explain them.",
]
LIMITATIONS = [
    "An unusual change is not a cause and not a forecast. Contributing lines are arithmetic.",
    "Weekly figures come from a sample survey. EIA can revise them, and its monthly report often differs. A one-week move can reverse in the next report.",
    "Past weeks use today's revised data, with the dates the reports came out.",
    "The brief ranks about 130 measures, so a few look unusual in any week. The first line says how many is normal for the 90 or so that come from the weekly report.",
    "Each usual change rests on about 25 earlier weeks, so a rank is approximate.",
]


# ---------------------------------------------------------------------------
# Everything measured once for one dataset and one point in time
# ---------------------------------------------------------------------------
@dataclass
class Analysis:
    repo: Repo
    week: pd.Timestamp
    readings: dict[str, Reading]
    values: pd.DataFrame                        # weekly levels, one column per published measure
    standings: M.Standings
    breadth: M.Breadth | None
    alerts: list[dict] = field(default_factory=list)
    left_out: list[dict] = field(default_factory=list)


def attempt(left_out: list[dict], section: str, build: Callable[[], T], empty: T) -> T:
    """Run one part. If it cannot be built, record the reason and carry on."""
    try:
        return build()
    except ImportError:
        reason = _NOT_HERE
    except LookupError as e:                                # the other modules explain missing data this way, in plain words
        broken = isinstance(e, (KeyError, IndexError))
        if broken:
            log.exception("the brief could not build: %s", section)
        reason = _FAILED if broken or not e.args else get_settings().redact(str(e.args[0]))
    except Exception:                                       # one broken module must not take the brief down
        log.exception("the brief could not build: %s", section)
        reason = _FAILED
    left_out.append({"section": section, "reason": reason})
    return empty


def analyse(repo: Repo) -> Analysis:
    return F.cached(repo, ("brief", F.trained()), lambda: _analyse(repo))


def _analyse(repo: Repo) -> Analysis:
    cat, week, left_out = M.catalogue(), repo.latest_period("W"), []
    wanted = [s for s in cat.values() if s.ranked or s.id in _ALWAYS]
    weekly, prices = [s for s in wanted if s.published_weekly], [s for s in wanted if s.is_price]
    values = M.weekly_values(repo, weekly)
    readings, z = M.read(values, cat)
    a = Analysis(repo, week, readings, values, M.Standings(values), M.breadth(z, [s.id for s in weekly if s.ranked]), left_out=left_out)
    if prices:
        readings |= attempt(left_out, "Prices and spreads", lambda: M.price_readings(repo, prices, cat), {})
    else:
        left_out.append({"section": "Prices and spreads", "reason": str(edition.left_out())})
    readings |= attempt(left_out, "Market tightness", lambda: _tightness(repo, cat), {})
    a.alerts = attempt(left_out, "Alerts", lambda: _alerts(repo, week, cat), [])
    return a


def _tightness(repo: Repo, cat: dict[str, Subject]) -> dict[str, Reading]:
    from . import tightness as T

    scores = T.panel(repo)[0]
    scores.columns = [f"tightness.{p}.{r}" for p, r in scores.columns]
    return M.read(scores[[c for c in scores.columns if c in cat]], cat)[0]


#: Alerts that judge a four-week average rather than one week.
_AVERAGED = {"imports", "exports", "demand", "outflow"}


def _alerts(repo: Repo, week: pd.Timestamp, cat: dict[str, Subject]) -> list[dict]:
    """Every open alert in one sentence, with its rank by the same rule as the weekly changes."""
    from . import anomalies as A

    w, out = A.watch(repo), []
    for alert in A.matching(repo, status="active"):
        d = {"id": alert.id, "kind": alert.kind, "product": alert.product, "region": alert.region, "measure": alert.measure, "up": alert.direction > 0, "new": alert.start == week,
             "start": f"{alert.start:%Y-%m-%d}", "weeks": alert.weeks, "score": alert.score, "percent": None, "compared": 0, "subject": None}
        d["confidence"], d["confidence_reason"] = A.confidence(alert)
        if alert.kind == "seasonal" and week in w.index:
            t, i = w.row(week), w.columns[alert.product, alert.region, alert.measure]
            size = np.abs(w.z[:, i])
            d["subject"] = _alert_subject(alert, cat)
            d["value"], d["normal"], d["unit"] = float(w.value[t, i]), float(w.median[t, i]), F.MEASURES[alert.measure].unit
            d["percent"], d["compared"] = M.share_at_least(size[max(t - M.WINDOW, 0):t], size[t])
            d["sentence"] = alert_sentence(d)
        else:
            d["sentence"] = A.describe(repo, alert)["headline"]
        out.append(d)
    return out


def _alert_subject(alert, cat: dict[str, Subject]) -> Subject:
    measure, product, region = "stocks" if alert.measure == "change_4w" else alert.measure, alert.product, alert.region
    if measure == "production" and product == "GASOLINE":       # alerts count refinery output only, so this is not the finished gasoline figure
        return Subject(f"output.GASOLINE.{region}", measure, product, region, None, "kb/d", f"{M.place(region)} gasoline production, without blending components,")
    if measure == "outflow":
        return Subject(f"outflow.{product}.{region}", measure, product, region, None, "kb/d", f"{M.place(region)} {M.WORDS[product]} implied net outflow")
    return cat[f"{measure}.{product}.{region}"]


# ---------------------------------------------------------------------------
# Stories: changes that say the same thing, together
# ---------------------------------------------------------------------------
@dataclass
class Story:
    """One line of the brief."""

    lead: Reading | None                        # the change that leads. None when an alert leads
    parts: list[Reading] = field(default_factory=list)
    also: dict[str, list[str]] = field(default_factory=dict)    # sentences by kind: tightness, alerts. The rarest come first
    alert: dict | None = None

    @property
    def subject(self) -> Subject:
        return self.lead.subject if self.lead else self.alert["subject"]

    @property
    def order(self) -> tuple[float, float]:
        """The most unusual comes first. A tie goes to the larger surprise."""
        return (self.lead.percent, -abs(self.lead.z)) if self.lead else (self.alert["percent"], -abs(self.alert["score"]))

    @property
    def members(self) -> list[Reading]:
        return [self.lead, *self.parts] if self.lead else list(self.parts)

    def says(self, subject: Subject, up: bool) -> bool:
        """True when a change in this story covers the same measure, product and region in the same direction."""
        return any((r.subject.measure, r.subject.product, r.subject.region) == (subject.measure, subject.product, subject.region) and (r.surprise > 0) == up for r in self.members)

    def covers(self, region: str) -> bool:
        return any(r.subject.region == region for r in self.members)


def _key(r: Reading) -> tuple:
    """Changes with the same key are the same news."""
    s, up = r.subject, r.surprise > 0
    if s.measure == "spread":
        name = s.id.split(".", 1)[1]
        if name.startswith("CRACK"):
            return "crack", up
        return ("spread", s.region, up) if s.region == "P5" else ("spread", name, up)       # both Los Angeles spreads tell one story
    return s.measure, s.product, up


def stories(a: Analysis) -> list[Story]:
    """The ranked list, most unusual first."""
    found: dict[tuple, Story] = {}
    for r in sorted((r for r in a.readings.values() if r.subject.ranked and r.matters), key=lambda r: (r.percent, -abs(r.z))):
        key = _key(r)
        if key in found:
            found[key].parts.append(r)
        else:
            found[key] = Story(r)
    _join_output(a, found)
    _join_tightness(found)
    _join_alerts(a, found)
    return sorted(found.values(), key=lambda s: s.order)


def _keep_rest(found: dict[tuple, Story], key: tuple, rest: list[Reading]) -> None:
    """Shrink a story to the changes that did not join another one."""
    if rest:
        found[key] = Story(rest[0], rest[1:], found[key].also)
    else:
        del found[key]


def _join_output(a: Analysis, found: dict[tuple, Story]) -> None:
    """Move output that follows refinery runs into the utilization story for the same region."""
    for key in [k for k in found if k[0] == "production"]:
        runs, members = found.get(("utilization", "CRUDE", key[2])), found[key].members
        if runs is None:
            continue
        follows = [r for r in members if runs.covers(r.subject.region) and _follows_runs(a, r)]
        runs.parts += follows
        _keep_rest(found, key, [r for r in members if r not in follows])


def _follows_runs(a: Analysis, r: Reading) -> bool:
    """True when the change in crude runs alone, at last week's yield, gives most of the change in output."""
    runs = a.values.get(f"runs.CRUDE.{r.subject.region}")
    if runs is None or r.subject.product in {"CRUDE", "ETHANOL"}:
        return False
    before, now = runs.iloc[-2], runs.iloc[-1]
    if not before > 0 or np.isnan(now):
        return False
    expected = r.previous * (now / before - 1)
    return expected * r.change > 0 and abs(expected) >= FOLLOWS * abs(r.change)


def _join_tightness(found: dict[tuple, Story]) -> None:
    """A tightness score rises when stocks fall short, so it joins the stocks story of the same product and region."""
    for key in [k for k in found if k[0] == "tightness"]:
        stocks, members = found.get(("stocks", key[1], not key[2])), found[key].members
        if stocks is None:
            continue
        same = [r for r in members if stocks.covers(r.subject.region)]
        stocks.also["tightness"] = [sentence(r) for r in same if r.percent <= NOTABLE]
        _keep_rest(found, key, [r for r in members if r not in same])


def _join_alerts(a: Analysis, found: dict[tuple, Story]) -> None:
    """An alert that opened with this report is news: a level, not a one-week change, is now far from normal.

    It joins the story that says the same. If it is the more unusual of the two it leads, unless the
    change is itself very unusual: then the change is the news.
    """
    fresh = [d for d in a.alerts if d["new"] and d["subject"] is not None and d["compared"] >= M.MIN_WEEKS]
    for d in sorted(fresh, key=lambda d: d["percent"]):
        s = d["subject"]
        key = ("utilization" if s.measure == "runs" else s.measure, s.product, d["up"])
        key = next((k for k, x in found.items() if x.says(s, d["up"])), key)
        same = found.get(key)
        if same is None:
            found[key] = Story(None, alert=d)
        elif same.order[0] <= max(d["percent"], VERY_UNUSUAL):
            same.also.setdefault("alerts", []).append(d["sentence"])
        else:
            found[key] = Story(None, same.members, same.also, d)


# ---------------------------------------------------------------------------
# Sentences
# ---------------------------------------------------------------------------
def sentence(r: Reading) -> str:
    note = ""
    if r.subject.measure == "tightness":
        from . import tightness as T

        note = f" ({T.band(r.value)[1].lower()})"
    return X.change_sentence(r, note)


def alert_sentence(d: dict) -> str:
    """A level that is far from normal, with both numbers.

    A net outflow gets its gap in barrels. It is what is left of a larger flow once receipts are taken off, so a percentage would exaggerate.
    """
    s, value, usual, unit = d["subject"], d["value"], d["normal"], d["unit"]
    if d["measure"] == "change_4w":
        text = f"{s.name} {'rose' if value > 0 else 'fell'} {X.amount(value, unit)} in four weeks"
        return f"{text}, when they usually {X.no_trend(True)}." if X.is_zero(usual, unit) else f"{text}, when they usually {'rise' if usual > 0 else 'fall'} {X.amount(usual, unit)}."
    gap = value - usual
    share = X.amount(gap, unit) if unit == "%" or d["measure"] == "outflow" or abs(usual) < 1e-9 or abs(gap / usual) > 2 else f"{abs(100 * gap / usual):.0f}%"
    averaged = d["measure"] in _AVERAGED
    verb = "averaged" if averaged else "were" if s.plural else "was"
    return (f"{s.name} {verb} {X.level(value, unit)}{' over four weeks' if averaged else ''}, {share} {'above' if gap > 0 else 'below'} "
            f"the usual {X.level(usual, unit)} for the time of year.")


def headline(a: Analysis) -> str:
    """How busy the report was, in numbers a reader can check."""
    b = a.breadth
    if b is None:
        return f"The report covers the week ending {X.day(a.week)}."
    new = sum(d["new"] for d in a.alerts)
    opened = f" The report opened {X.count(new)} new {'alert' if new == 1 else 'alerts'}." if new else ""
    return (f"{'An' if b.kind == 'ordinary' else 'A'} {b.kind} report. {b.unusual or 'None'} of {b.measures} weekly measures moved further from usual than in nine weeks out of ten. "
            f"A normal week has about {b.typical:.0f}.{opened}")


# ---------------------------------------------------------------------------
# Items for the screen
# ---------------------------------------------------------------------------
def qty(value: float | None, unit: str, cls: DataClass, ref: str | None = None, period: str | None = None, note: str | None = None) -> dict:
    return {"value": None if value is None or pd.isna(value) else round(float(value), 6), "unit": unit, "data_class": cls, "ref": ref, "period": period, "note": note}


def iso(d: pd.Timestamp) -> str:
    return f"{d:%Y-%m-%d}"


_BALANCE_LINES = {"imports": "imports", "exports": "exports", "demand": "product_supplied", "runs": "refinery_inputs", "utilization": "refinery_inputs", "outflow": "implied_outflow"}


def link_for(s: Subject, week: pd.Timestamp, priced: pd.Timestamp | None = None) -> dict:
    """Where the application shows a measure. ``priced`` is the day of a price: it can be newer than the weekly report."""
    if s.is_price:
        return Q.link("prices", "Open prices", "CRUDE" if s.product == "TOTAL" else s.product, s.region, "W", priced or week, row=s.id.split(".", 1)[1])
    if s.measure == "stocks":
        return Q.link("inventories", "Open inventories", s.product, s.region, "W", week)
    if s.measure == "tightness":
        return Q.link("signals", "Open market tightness", s.product, s.region, "W", week, tab="tightness")
    if s.product == "TOTAL":                                    # the weekly report has no balance for all products together
        return Q.link("balance", "Open the monthly balance", s.product, s.region, "M", week, line="product_supplied")
    made = {"CRUDE": "field_production", "ETHANOL": "biofuel_production"}.get(s.product, "refinery_production")
    row = made if s.measure == "production" else "commercial_imports" if s.measure == "imports" and s.product == "CRUDE" and s.region != "US" else _BALANCE_LINES[s.measure]
    runs = s.measure in {"runs", "utilization"}
    return Q.link("balance", "Open crude runs in the weekly balance" if runs else "Open the weekly balance", "CRUDE" if runs else s.product, s.region, "W", week, line=row)


def _days(repo: Repo, s: Subject, date: pd.Timestamp) -> tuple[pd.Timestamp, pd.Timestamp]:
    """The days of the latest and previous value. Around a holiday, a price is a day or two older than the date asked for."""
    if not s.is_price:
        return date, date - WEEK
    from . import pricing as P

    days = P.daily(repo, s.id.split(".", 1)[1], s.unit).index
    before = days[days <= date - WEEK]
    return days[days <= date][-1], before[-1] if len(before) else days[0]


def numbers(repo: Repo, r: Reading) -> dict:
    """The figures behind one change, each with its unit, class and reference."""
    s, d, derived = r.subject, iso(r.date), DataClass.DERIVED
    value, previous = (qty(x, s.unit, s.data_class, series_ref(s.key, day) if s.key else None, iso(day)) for x, day in zip((r.value, r.previous), _days(repo, s, r.date)))
    return {
        "value": value, "previous": previous,
        "change": qty(r.change, s.unit, derived, None, d, "Latest value minus the value a week earlier."),
        "usual": qty(r.usual, s.unit, derived, None, d, f"Middle change in the same weeks of {r.date.year - M.SPEC.years} to {r.date.year - 1}, two weeks either side."),
        "average": qty(r.average, s.unit, derived, None, d, "Average change in the same week of the last five years."),
    }


def part(repo: Repo, r: Reading) -> dict:
    """One change listed under another."""
    n, s = numbers(repo, r), r.subject
    return {"id": s.id, "name": s.name, "measure": s.measure, "product": s.product, "region": s.region, "sentence": sentence(r), "key": s.key,
            "unusual": Q.unusual(r.percent, r.weeks, r.z), "value": n["value"], "change": n["change"], "usual": n["usual"]}


def _names(s: Subject) -> dict:
    return {"measure": s.measure, "product": s.product, "product_name": PRODUCTS[s.product].name if s.product != "TOTAL" else "All products", "region": s.region,
            "region_name": "Cushing, Oklahoma" if s.region == "CUSHING" else REGIONS[s.region].name}


def seasonal(a: Analysis, s: Subject) -> dict | None:
    """The level against the same week of earlier years. ``None`` for prices and scores, which have no season worth quoting."""
    if not s.published_weekly or s.id not in a.values or np.isnan(a.values[s.id].iloc[-1]):
        return None
    return {"unit": s.unit, "data_class": s.data_class, "ref": series_ref(s.key, a.week), "period": iso(a.week), **a.standings.of(s.id)}


def _context(repo: Repo, r: Reading, stats: dict | None) -> list[str]:
    """Historical context in short sentences."""
    s, out = r.subject, [X.history(r), X.largest(r)]
    if stats:
        out += [X.standing(s, stats), X.run(s, stats["streak"])]
    elif s.is_price:
        from . import pricing as P

        c = P.context(P.daily(repo, s.id.split(".", 1)[1], s.unit).loc[:r.date])
        if c["percentile_5y"] is not None:
            where = ("the highest" if c["value"] >= c["high_5y"] else "the lowest" if c["value"] <= c["low_5y"] else None)
            out.append(f"At {X.level(r.value, s.unit)} it is {where} in five years." if where else
                       f"At {X.level(r.value, s.unit)} it is higher than on {min(max(c['percentile_5y'], 1), 99):.0f}% of trading days in the last five years.")
    return [t for t in out if t]


def _warnings(repo: Repo, s: Subject) -> list[str]:
    """What a trader should know about the source before using a price."""
    if not s.is_price:
        return []
    from . import pricing as P

    name = s.id.split(".", 1)[1]
    return [f.text for f in (P.price_flags(repo, name, repo.latest_period("D")) if s.measure == "price" else P.spread_flags(repo, name, P.spread(repo, name)))]


def item(a: Analysis, story: Story, rank: int, first: bool) -> dict:
    s = story.subject
    others = sorted((p for p in story.parts if p.percent <= WORTH_LISTING or p.subject.region == "US"), key=lambda p: (p.percent, -abs(p.z)))
    own = f"alert.{story.alert['measure']}.{s.product}.{s.region}" if story.alert else s.id
    head = {"id": own, "rank": rank, "first_view": first, "theme": s.theme, "theme_label": M.THEMES[s.theme], **_names(s),
            "also": [t for said in story.also.values() for t in said[:MOST_ALSO]], "key": s.key, "parts": [part(a.repo, p) for p in others]}
    if story.alert:
        return {**head, **_alert_item(a, story.alert)}
    r, stats = story.lead, seasonal(a, s)
    lines, note = L.behind(a.repo, r)
    regions = [a.readings[i] for i in (f"{s.measure}.{s.product}.{p}" for p in PADDS) if i in a.readings] if s.region == "US" and s.measure in {"stocks", "production", "imports"} else []
    return {
        **head, "kind": "change", "sentence": sentence(r), "date": iso(r.date), "period": f"Week {'to' if s.is_price else 'ending'} {X.day(r.date)}", **numbers(a.repo, r), "normal": None,
        "unusual": Q.unusual(r.percent, r.weeks, r.z), "context": _context(a.repo, r, stats), "seasonal": stats, "lines": lines, "lines_note": note,
        "effect_unit": s.unit, "regions": [part(a.repo, p) for p in regions], "notes": _warnings(a.repo, s), "link": link_for(s, a.week, r.date),
        "source": SPOT if s.is_price else OWN if s.measure == "tightness" else WEEKLY,
    }


def _alert_item(a: Analysis, d: dict) -> dict:
    """A line for a level that is far from normal, rather than for a one-week change."""
    from . import anomalies as A

    s, unit, day, week = d["subject"], d["unit"], iso(a.week), a.week
    single = s.key is not None and d["measure"] in {"stocks", "runs", "utilization"} or d["measure"] == "production" and s.product != "GASOLINE"
    how = "Four-week average." if d["measure"] in _AVERAGED else "Change over four weeks." if d["measure"] == "change_4w" else None
    lines = [L.line(c["label"], c["value"], c["unit"], DataClass.DERIVED, average=c["normal"], effect=c["effect"]) for c in A.contributors(a.repo, s.product, s.region, week)]
    rare = d["percent"] * (d["compared"] + 1) / 100 < 1.5
    about = "" if s.measure == "stocks" else "The weekly balance around this figure. "
    return {
        "kind": "level", "sentence": d["sentence"], "date": day, "period": f"Week ending {X.day(week)}",
        "value": qty(d["value"], unit, DataClass.REPORTED if single else DataClass.DERIVED, series_ref(s.key, week) if single else None, day, how),
        "previous": None, "change": None, "usual": None, "average": None,
        "normal": qty(d["normal"], unit, DataClass.DERIVED, None, day, f"Middle value in the same weeks of {week.year - M.SPEC.years} to {week.year - 1}, two weeks either side."),
        "unusual": Q.unusual(d["percent"], d["compared"], d["score"]),
        "context": [f"No week in the {d['compared']} before it was this far from normal." if rare else f"{X.odds(d['percent'], d['compared'])} was at least this far from normal, over {X.span(d['compared'])}.",
                    "This alert opened with the latest report."],
        "seasonal": seasonal(a, s), "lines": lines,
        "lines_note": f"{about}{ALERT_LINES}" if lines else L.NO_SUPPLY,
        "effect_unit": "kb/d", "regions": [], "notes": [d["confidence_reason"]], "link": _alert_link(d, week), "source": OWN,
    }


def _alert_link(d: dict, week: pd.Timestamp) -> dict:
    return Q.link("signals", "Open this alert", "DISTILLATE" if d["product"] not in PRODUCTS else d["product"], d["region"], "W", week, tab="anomalies", alert=d["id"])


def ranked(a: Analysis) -> list[dict]:
    """Every line of the brief in order, with the ones to show first marked."""
    found = stories(a)
    shown = max(min(sum(s.order[0] <= NOTABLE for s in found), FIRST_VIEW), min(FEWEST, len(found)))
    return [item(a, s, i + 1, i < shown) for i, s in enumerate(found)]


# ---------------------------------------------------------------------------
# Rows: the glance table, prices and the watchlist
# ---------------------------------------------------------------------------
def rows(a: Analysis, ids: tuple[str, ...]) -> list[dict]:
    """The same few numbers for any measure, whether or not its change is news."""
    cat = M.catalogue()
    missing = [cat[i] for i in ids if i in cat and i not in a.readings]
    extra, extra_values = {}, None
    if missing:                                             # measured on request, because few watchlists need them
        weekly, prices = [s for s in missing if s.published_weekly and s.id not in a.values], [s for s in missing if s.is_price]
        if weekly:
            extra_values = M.weekly_values(a.repo, weekly)
            if len(extra_values.columns):
                extra |= M.read(extra_values, cat)[0]
        if prices:
            extra |= attempt([], "Prices and spreads", lambda: M.price_readings(a.repo, prices, cat), {})
    more = Analysis(a.repo, a.week, extra, extra_values, M.Standings(extra_values), None) if extra_values is not None and len(extra_values.columns) else None
    return [_row(more if more is not None and i in extra_values else a, cat[i], a.readings.get(i) or extra.get(i)) for i in ids if i in cat]


def _levels(a: Analysis, s: Subject) -> pd.Series | None:
    """The values of a measure one week apart, whether or not its last change can be ranked. ``None`` where BARREL has none."""
    if s.is_price:
        return M.price_values(a.repo, [s]).get(s.id)
    if s.measure == "tightness":
        from . import tightness as T

        return T.panel(a.repo)[0].get((s.product, s.region))
    return a.values.get(s.id)


def _row(a: Analysis, s: Subject, r: Reading | None) -> dict:
    past = attempt([], s.name, lambda: _levels(a, s), None) if r is None else None
    past = pd.Series(dtype=float) if past is None else past
    date = r.date if r else past.index[-1] if len(past) else None
    base = {"id": s.id, "name": s.name, **_names(s), "group": s.group, "unit": s.unit, "key": s.key, "link": link_for(s, a.week, date)}
    if r is None:
        before, now = [np.nan, np.nan, *past.iloc[-2:]][-2:]
        blank = {"usual": None, "unusual": None, "sentence": None}
        if np.isnan(now):
            return {**base, **blank, "value": qty(None, s.unit, DataClass.UNAVAILABLE), "change": None, "date": None, "seasonal": None, "reason": "There is no figure for this week."}
        moved, day = None if np.isnan(before) else qty(now - before, s.unit, DataClass.DERIVED, None, iso(date), "Latest value minus the value a week earlier."), _days(a.repo, s, date)[0]
        why = ("There is no figure for the week before, so there is no change to rank." if moved is None
               else "This figure has not changed in the years that BARREL compares with." if past.tail(M.WINDOW + 1).nunique() == 1
               else "The history is too short to say how unusual this change is.")
        return {**base, **blank, "value": qty(now, s.unit, s.data_class, series_ref(s.key, day) if s.key else None, iso(day)), "change": moved, "date": iso(date),
                "seasonal": seasonal(a, s), "reason": why}
    n = numbers(a.repo, r)
    return {**base, "value": n["value"], "change": n["change"], "usual": n["usual"], "date": iso(r.date), "unusual": Q.unusual(r.percent, r.weeks, r.z), "seasonal": seasonal(a, s),
            "sentence": sentence(r), "reason": None}


# ---------------------------------------------------------------------------
# The whole brief
# ---------------------------------------------------------------------------
def build(repo: Repo) -> dict:
    """Everything except the forecasts, which need longer, and the watchlist and the release clock, which change without new data."""
    a, left_out = analyse(repo), []
    items = ranked(a)
    moves = attempt(left_out, "Movements between regions", lambda: Q.movements(repo), None)
    events = attempt(left_out, "Documented events", lambda: E.recent(repo), [])
    themes = [{"id": t, "label": name, "items": [i["id"] for i in items if i["theme"] == t]} for t, name in M.THEMES.items()]
    themes.sort(key=lambda t: next((i["rank"] for i in items if i["theme"] == t["id"]), 999))
    priced = any(r.subject.is_price for r in a.readings.values())
    return {
        "week": iso(a.week), "headline": headline(a), "breadth": None if a.breadth is None else {**asdict(a.breadth), "kind": a.breadth.kind}, "items": items, "themes": [t for t in themes if t["items"]],
        "glance": rows(a, GLANCE), "prices": rows(a, PRICE_BOARD) if priced else [], "levels": Q.levels(a.values, a.standings), "alerts": [_alert_row(a, d) for d in a.alerts],
        "movements": moves, "events": events, "events_note": E.NOTE, "left_out": [*a.left_out, *left_out], "method": METHOD, "limitations": LIMITATIONS,
    }


def _alert_row(a: Analysis, d: dict) -> dict:
    return {**{k: d[k] for k in ("id", "kind", "product", "region", "measure", "new", "start", "weeks", "confidence", "sentence")}, "link": _alert_link(d, a.week)}
