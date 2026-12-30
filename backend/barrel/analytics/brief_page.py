"""The morning brief as one HTML page that prints on two sheets of A4 or Letter.

The page carries its own style, font and small charts. It loads nothing and runs no script, so a
reader can save it, send it or print it to PDF. All text goes through ``_e`` before it reaches the
page.

The chart beside each line is the measure that ranks it: how rare the change is, on one scale for
every line. A triangle points up for a figure above its usual level and down for one below it.
"""

from __future__ import annotations

import base64
import math
import re
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from html import escape
from urllib.parse import urlencode

import pandas as pd

from ..config import get_settings
from ..core.calendar import EASTERN
from ..core.taxonomy import DataClass
from . import brief_text as X
from .brief import SPOT, WEEKLY

#: What a browser may do with the page: use the style and font inside it, and nothing else.
POLICY = "default-src 'none'; style-src 'unsafe-inline'; font-src data:; base-uri 'none'; form-action 'none'"
#: Rows on the page. The application has the rest.
SHOWN = {"levels": 4, "events": 4, "movements": 2, "forecasts": 2, "watch": 8}
#: Small print under a line stops here, so that twelve lines fit on the first sheet.
LONGEST = 200
READ_ME = ("Usual is the middle value for the same weeks of the last five years, two weeks either side. Contributing lines for stocks compare each flow with its five-year average. "
           "The others compare with the week before. Changes that say the same thing share one line. "
           "Crude inventories are commercial stocks, without the Strategic Petroleum Reserve.")
LIMITS = ("An unusual change is not a cause and not a forecast. Weekly figures come from a sample survey, and a one-week move can reverse. BARREL ranks about 130 measures, so a few look "
          "unusual in any week. Each usual change rests on about 25 earlier weeks, so a rank is approximate.")
CLASS_MARK = {DataClass.DERIVED: ("D", "Calculated by BARREL"), DataClass.ESTIMATED: ("E", "Estimated by BARREL"), DataClass.FORECAST: ("F", "Forecast by BARREL")}


def _e(text: object) -> str:
    return escape(str(text), quote=True)


def address(link: dict, as_of: str | None = None) -> str:
    """The path in the application that shows the detail behind a line."""
    asked = {"p": link["product"], "r": link["region"], "f": link["freq"], "at": link["at"], **({"asof": as_of} if as_of else {}), **link["params"]}
    return f"/{link['workspace']}?{urlencode(asked)}"


def render(brief: dict, releases: list[dict], watch: list[dict], forecasts: dict, base: str, as_of: str | None = None, seen: datetime | None = None, made: datetime | None = None) -> str:
    """The whole page. ``forecasts`` is what BARREL expects. ``base`` is the address of this BARREL, for the links. ``seen`` is the moment that a brief on an earlier report describes."""
    page = _Page(base.rstrip("/"), as_of)
    week = X.day(pd.Timestamp(brief["week"]))
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{POLICY}">
<title>BARREL morning brief, week ending {_e(week)}</title>
<style>{_font()}{_STYLE}</style>
</head>
<body>
<main>
{page.head(brief, releases, week, seen)}
{page.changes(brief, week)}
{_columns([page.glance(brief), page.prices(brief), page.watchlist(brief, watch)], [page.levels(brief), page.events(brief), page.expected(forecasts), page.forecasts(forecasts), page.movements(brief)])}
{page.foot(brief, forecasts, made or datetime.now(EASTERN))}
</main>
</body>
</html>
"""


@dataclass(frozen=True)
class _Block:
    """One section of the second sheet."""

    html: str = ""
    lines: float = 0.0                      # rough height in lines of text


def _columns(left: list[_Block], right: list[_Block]) -> str:
    """Two columns of about the same height. The section that levels them best moves to the foot of the shorter one. The first section of each stays."""
    height = lambda column: sum(b.lines for b in column)
    while True:
        short, long = sorted((left, right), key=height)
        taller = lambda b: max(height(short) + b.lines, height(long) - b.lines)
        best = min(long[1:], key=taller, default=None)
        if best is None or taller(best) >= height(long):
            break
        long.remove(best)
        short.append(best)
    return f'<div class="board">{"".join("<div>" + "".join(b.html for b in c) + "</div>" for c in (left, right))}</div>'


class _Page:
    def __init__(self, base: str, as_of: str | None):
        self.base, self.as_of, self.sources = base, as_of, {}

    # -- small pieces ---------------------------------------------------------------
    def link(self, link: dict, text: str) -> str:
        return f'<a href="{_e(self.base + address(link, self.as_of))}">{_e(text)}</a>'

    def cite(self, source: dict) -> str:
        """The number of a source in the list at the foot of the page."""
        n = self.sources.setdefault(source["name"], (len(self.sources) + 1, source["url"]))[0]
        return f'<sup title="{_e(source["name"])}">{n}</sup>'

    def section(self, title: str, body: str, note: str = "", lines: float = 0.0) -> _Block:
        """A headed section. ``body`` and ``note`` are already safe. An empty body means no section."""
        if not body:
            return _Block()
        return _Block(f'<section><h2>{_e(title)}</h2>{body}{f"<p class=note>{note}</p>" if note else ""}</section>', 2 + lines + len(note) / 95)

    def table(self, heads: list[str], rows: list[str], wide: str = "") -> str:
        cells = "".join(f"<th scope=col>{_e(h)}</th>" for h in heads)
        return f'<div class="scroll"><table class="{wide}"><thead><tr>{cells}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'

    # -- the top ----------------------------------------------------------------------
    def head(self, brief: dict, releases: list[dict], week: str, seen: datetime | None) -> str:
        weekly = next(r for r in releases if r["freq"] == "W")
        monthly = next((r for r in releases if r["freq"] == "M"), None)
        lines = [("This report", f"{weekly['name']}, released {weekly['released_text']}."),
                 ("Next report", f"{X.capital(weekly['next_period_text'])}, {'was due' if weekly['overdue'] else 'due'} {weekly['next_text']}.")]
        if monthly:
            due = f"was due {monthly['next_text']}, and this brief does not include it" if monthly["overdue"] else f"is due {monthly['next_text']}"
            lines.append(("Monthly data", f"{X.capital(monthly['period_text'])}. The data for {monthly['next_period_text']} {due}."))
        alerts = []
        if weekly["overdue"]:
            alerts.append(f"A newer report {'is' if weekly['next_basis'] == 'confirmed' else 'should be'} out, for the {weekly['next_period_text']}. This brief does not include it. Refresh the data in BARREL, then export again.")
        if seen:
            alerts.append(f"This brief uses only what had been published by {X.day(pd.Timestamp(seen.astimezone(EASTERN).date()))}. The figures carry EIA's later revisions.")
        return (f'<header><p class="mast"><b>BARREL</b> Morning brief</p><h1>US petroleum, week ending {_e(week)}</h1><p class="lead">{_e(brief["headline"])}</p>'
                f'{"".join(f"<p class=alert>{_e(t)}</p>" for t in alerts)}<dl>{"".join(f"<div><dt>{_e(a)}</dt><dd>{_e(b)}</dd></div>" for a, b in lines)}</dl></header>')

    # -- what changed -------------------------------------------------------------------
    def changes(self, brief: dict, week: str) -> str:
        items = [i for i in brief["items"] if i["first_view"]]
        rest = len(brief["items"]) - len(items)
        rows = "".join(f'<li><div class="text"><p class="say">{self.link(i["link"], i["sentence"])}{_mark(i["value"])}{self.cite(i["source"])}</p>{self.detail(i)}</div>{_scale(i)}'
                       f'<p class="odds">{_e(_short(i["unusual"]))}</p></li>' for i in items)
        priced = next((X.day(pd.Timestamp(r["date"])) for r in brief["prices"] if r["date"]), None)
        dates = f"Weekly figures are for the week ending {_e(week)}.{f' Prices are for the week to {_e(priced)}.' if priced else ''}"
        more = f" {rest} more ordinary {'change is' if rest == 1 else 'changes are'} in BARREL." if rest else ""
        return (f'<section class="changes"><div class="top"><h2>What changed, most unusual first</h2>{_ruler()}<p class="odds">weeks</p></div><ol>{rows}</ol>'
                f'<p class="note">{_up_down(1)} above usual, {_up_down(-1)} below usual. The scale shows how often a week was at least this unusual for the time of year, over the last ten years or as far back as the figures go. {dates}{more}</p></section>')

    def detail(self, item: dict) -> str:
        """Context, contributing lines and warnings, in small print."""
        said = [_e(t) for t in item["context"][1:3]]
        explain = item["kind"] != "level" or item["measure"] == "stocks"         # the balance explains a stock level, not an import figure
        lines = [x for x in item["lines"] if explain and x["effect"] is not None and not X.is_zero(x["effect"], item["effect_unit"])][:3]
        if lines:
            unit = "points" if item["effect_unit"] in {"%", "points"} else item["effect_unit"]
            said.append(f"Contributing lines: {_e('; '.join(_effect(x, item['effect_unit']) for x in lines))} {_e(unit)}.")
        others = [p["sentence"] for p in item["parts"] if p["unusual"]["percent"] <= 25] + item["also"]
        if others and len(" ".join(said)) < LONGEST:
            said.append(f"Also: {_e(others[0])}")
        said += [f"<b>Check:</b> {_e(t)}" for t in item["notes"][:1]] if item["kind"] == "change" else []
        return f'<p class="more">{" ".join(said)}</p>' if said else ""

    # -- tables -------------------------------------------------------------------------
    def glance(self, brief: dict) -> _Block:
        return self.section("At a glance", *self._rows(brief["glance"], "vs average", note="vs average: the gap to the five-year average for the week. Changes are over one week."))

    def prices(self, brief: dict) -> _Block:
        table, blank, lines = self._rows(brief["prices"], None)
        return self.section("Prices and spreads", table, f"Spot prices. Changes are over one week.{self.cite(SPOT)}{' ' if blank else ''}{blank}" if table else "", lines)

    def watchlist(self, brief: dict, watch: list[dict]) -> _Block:
        above = {r["id"] for r in (*brief["glance"], *brief["prices"])}
        own, again = [r for r in watch if r["id"] not in above], [r for r in watch if r["id"] in above]
        if not own:
            return self.section("Your watchlist", "<p>Every measure on your watchlist is in the tables above.</p>" if again else "", lines=1)
        note = f"{X.capital(X.count(len(again)))} more {'measure' if len(again) == 1 else 'measures'} on your watchlist {'is' if len(again) == 1 else 'are'} in the tables above." if again else ""
        return self.section("Your watchlist", *self._rows(own, "vs average", SHOWN["watch"], note))

    def _rows(self, rows: list[dict], average: str | None, limit: int = 99, note: str = "") -> tuple[str, str, float]:
        """(table, note, height) for measures with their latest value, change and odds."""
        out = []
        for n, r in enumerate(rows):
            name, gap = f"<th scope=row>{self.link(r['link'], r['name'])}{_mark(r['value'])}</th>", "" if average is None else f"<td>{_e(_against(r['seasonal']))}</td>"
            hidden = ' class="extra"' if n >= limit else ""
            change = X.signed(r["change"]["value"], r["unit"]) if r["change"] else ""
            out.append(f"<tr{hidden}>{name}<td>{_e(_figure(r['value']))}</td><td>{_e(change)}</td>{gap}<td>{_e(_short(r['unusual']))}</td></tr>")
        if len(rows) > limit:
            out.append(f'<tr class="count"><td colspan="{4 if average is None else 5}">{len(rows) - limit} more in BARREL</td></tr>')
        table = self.table(["", "Latest", "Change", *([average] if average else []), "How rare"], out) if out else ""
        blank = sorted({r["reason"] for r in rows[:limit] if r["unusual"] is None and r["value"]["value"] is not None})
        note = " ".join([note, *(f"Blank under How rare: {_e(why[0].lower() + why[1:])}" for why in blank)]).strip()
        return table, note, 1 + sum(1.2 + (len(r["name"]) > 29) for r in rows[:limit])

    # -- lists --------------------------------------------------------------------------
    def _list(self, rows: list[tuple[str, str]], note: str = "") -> tuple[str, str, float]:
        """(list, note, height). Each row is safe text and the figure at its right."""
        body = "".join(f'<li><p>{text}</p><p class="odds">{_e(side)}</p></li>' for text, side in rows)
        return f"<ul>{body}</ul>" if rows else "", note, sum(math.ceil(len(re.sub("<[^>]*>", "", text)) / 66) + 0.2 for text, _ in rows)

    def _sentences(self, rows: list[dict], noun: str = "", note: str = "") -> tuple[str, str, float]:
        return self._list([(self.link(x["link"], x["sentence"]), _short(x["unusual"], noun)) for x in rows], note)

    def levels(self, brief: dict) -> _Block:
        rows = [(f'{self.link(x["link"], x["sentence"])}{f" <span class=from>{_e(x["also"])}</span>" if x["also"] else ""}', _short(x["unusual"])) for x in brief["levels"][:SHOWN["levels"]]]
        return self.section("Inventories furthest from normal", *self._list(rows))

    def expected(self, forecasts: dict) -> _Block:
        soon = forecasts["next"]
        if not soon:
            return _Block()
        rows = [f"<tr><th scope=row>{self.link(r['link'], r['name'])}{_mark(r['expected'])}</th><td>{_e(_figure(r['expected']))}</td><td>{_e(X.signed(r['change'], r['unit']))}</td>"
                f"<td>{_e(X.signed(r['usual_change'], r['unit']))}</td><td>{_e(X.plain(r['average_miss'], r['unit']))}</td></tr>" for r in soon["rows"]]
        return self.section("What BARREL expects from the next report", self.table(["", "Estimate", "Change", "Usual change", "Average miss"], rows), _e(soon["based_on"]), 2.2 + 1.2 * len(rows))

    def forecasts(self, forecasts: dict) -> _Block:
        rows = sorted([*forecasts["changed"], *forecasts["missed"]], key=lambda x: x["unusual"]["percent"])
        return self.section("Forecasts that moved or missed", *self._sentences(rows[:SHOWN["forecasts"]]))

    def movements(self, brief: dict) -> _Block:
        m = brief["movements"]
        if not m:
            return _Block()
        note = f"{'New since the weekly report. ' if m['new'] else ''}{_e(m['note'])}{self.cite(m['source'])}"
        return self.section(f"Movements and trade by country, {m['period_text']}", *self._sentences(m["rows"][:SHOWN["movements"]], "month", note))

    def events(self, brief: dict) -> _Block:
        rows = []
        for x in brief["events"][:SHOWN["events"]]:
            source, day = X.join([s["name"] for s in x["sources"]]), pd.Timestamp(x["date"])
            rows.append((f'{self.link(x["link"], x["title"])}. {_e(x["sentence"])}{f" <span class=from>{_e(source)}</span>" if source else ""}', f"{day.day} {day:%b}"))
        return self.section("Documented events", *self._list(rows, _e(brief["events_note"])))

    # -- the foot -----------------------------------------------------------------------
    def foot(self, brief: dict, forecasts: dict, made: datetime) -> str:
        self.cite(WEEKLY)                       # the tables use it even when no line does
        left_out = "".join(f"<p><b>{_e(x['section'])}:</b> left out. {_e(x['reason'])}</p>" for x in (*brief["left_out"], *forecasts["left_out"]))
        sources = " ".join(f"<span>{n}. {f'<a href={chr(34)}{_e(url)}{chr(34)}>{_e(name)}</a>' if url else _e(name)}.</span>" for name, (n, url) in self.sources.items())
        made = made.astimezone(EASTERN)
        return (f'<footer><h2>How to read this</h2><p>{_e(READ_ME)}</p><p>Figures are as EIA reported them, unless a letter follows: {"; ".join(f"{letter}, {what[0].lower()}{what[1:]}" for letter, what in CLASS_MARK.values())}. BARREL calculates every change, average and rarity from them.</p>'
                f'<h2>Limits</h2><p>{_e(LIMITS)}{" " + _e(forecasts["next"]["note"]) if forecasts["next"] else ""}</p>{left_out}'
                f'<h2>Sources</h2><p>{sources}</p><p>Made by BARREL on {made.day} {made:%B %Y} at {made:%H:%M} Eastern. Links open BARREL on the computer that made this page.</p></footer>')


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------
def _figure(q: dict) -> str:
    """A level with its unit, short enough for a table: "11.4 MMbbl", "92.2%", "$12.34"."""
    return X.level(q["value"], q["unit"]) if q["value"] is not None else "n/a"


def _mark(q: dict) -> str:
    """A letter for a figure that is not one EIA published."""
    mark = CLASS_MARK.get(q["data_class"])
    return f'<sup title="{mark[1]}">{mark[0]}</sup>' if mark else ""


def _against(stats: dict | None) -> str:
    if stats is None or stats["deviation"] is None:
        return ""
    if stats["unit"] == "%":
        return f"{X.signed(stats['deviation'], '%')} pts"
    return f"{X.signed(stats['deviation_pct'], '%')}%" if stats["deviation_pct"] is not None else ""


def _effect(line: dict, unit: str) -> str:
    return f"{line['label']} {X.signed(line['effect'], unit)}"


def _times(unusual: dict) -> float:
    """One week in how many, from the ranking percentage."""
    return 100.0 / unusual["percent"]


def _short(unusual: dict | None, noun: str = "") -> str:
    """The odds in a narrow column: "1 in 14", or "0 in 520" for what no week has matched. ``noun`` names the period where it is not a week."""
    if unusual is None:
        return ""
    if unusual["odds"].startswith("Not matched"):
        return f"0 in {unusual['compared']}"
    return "ordinary" if unusual["percent"] > 40 else f"1 {noun} in {round(_times(unusual))}" if noun else f"1 in {round(_times(unusual))}"


# ---------------------------------------------------------------------------
# The scale of rarity
# ---------------------------------------------------------------------------
_WIDTH, _LEAST, _MOST, _TICKS = 118, 1.0, 521.0, (4, 10, 25, 100, 500)


def _x(times: float) -> float:
    """Where one week in ``times`` sits, on a logarithmic scale."""
    share = math.log(min(max(times, _LEAST), _MOST) / _LEAST) / math.log(_MOST / _LEAST)
    return round(5 + (_WIDTH - 10) * share, 1)


def _triangle(x: float, y: float, way: int) -> str:
    tip, foot = (y - 4, y + 3) if way > 0 else (y + 4, y - 3)
    return f'<path class="{"up" if way > 0 else "down"}" d="M{x} {tip:g}l4.2 {foot - tip:g}h-8.4z"/>'


def _way(item: dict) -> int:
    """Is the figure above or below what is usual?"""
    if item["kind"] == "level":
        return 1 if item["value"]["value"] > item["normal"]["value"] else -1
    return 1 if item["change"]["value"] > (item["usual"]["value"] if item["usual"] else 0.0) else -1


def _scale(item: dict) -> str:
    ticks = "".join(f'<path class="tick" d="M{_x(t)} 3v8"/>' for t in _TICKS)
    return f'<svg class="scale" width="{_WIDTH}" height="14" viewBox="0 0 {_WIDTH} 14" aria-hidden="true"><path class="base" d="M0 7h{_WIDTH}"/>{ticks}{_triangle(_x(_times(item["unusual"])), 7, _way(item))}</svg>'


def _ruler() -> str:
    """The labels over the scale. The first and last ones lean inwards, so nothing is cut off."""
    at = {_TICKS[0]: (_x(_TICKS[0]) + 3, "end", "1 in "), _TICKS[-1]: (_WIDTH, "end", "")}
    marks = "".join('<text x="{}" y="10" text-anchor="{}">{}{}</text>'.format(*at.get(t, (_x(t), "middle", "")), t) for t in _TICKS)
    return f'<svg class="scale" width="{_WIDTH}" height="14" viewBox="0 0 {_WIDTH} 14" aria-hidden="true">{marks}</svg>'


def _up_down(way: int) -> str:
    return f'<svg class="key" width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">{_triangle(5, 5, way)}</svg>'


# ---------------------------------------------------------------------------
# Style
# ---------------------------------------------------------------------------
@lru_cache(maxsize=1)
def _font() -> str:
    """The application's typeface inside the page. Without a built interface the page uses a narrow system font."""
    out = []
    for weight in (400, 600):
        file = next(iter((get_settings().frontend_dist / "assets").glob(f"ibm-plex-sans-condensed-latin-{weight}-normal-*.woff2")), None)
        if file is None:
            return ""
        out.append(f'@font-face{{font-family:"Brief";font-weight:{weight};src:url(data:font/woff2;base64,{base64.b64encode(file.read_bytes()).decode()}) format("woff2")}}')
    return "".join(out)


_STYLE = """
:root { color-scheme: light; --ink: #14191d; --ink-2: #47525b; --ink-3: #66727b; --line: #d6dcdf; --above: #17707d; --below: #a63f39 }
* { box-sizing: border-box; margin: 0; padding: 0 }
body { background: #fff; color: var(--ink); font: 13px/17px "Brief", "IBM Plex Sans Condensed", "Arial Narrow", Arial, sans-serif; font-variant-numeric: tabular-nums; font-synthesis: none }
main { max-width: 900px; margin: 0 auto; padding: 28px 24px 40px }
a { color: inherit; text-decoration: none }
a:hover, a:focus-visible { text-decoration: underline; text-underline-offset: 2px }
sup { margin-left: 2px; color: var(--ink-3); font-size: .72em; line-height: 0; vertical-align: .38em }
.mast { padding-bottom: 5px; border-bottom: 2px solid var(--ink) }
h1 { margin-top: 10px; font-size: 22px; line-height: 27px; font-weight: 600 }
h2 { font-size: 14px; line-height: 18px; font-weight: 600 }
.lead { margin-top: 3px; font-size: 15px; line-height: 20px }
.alert { margin-top: 8px; padding: 6px 9px; border-left: 3px solid var(--below) }
dl { margin-top: 9px; color: var(--ink-2) }
dl div { display: flex; gap: 10px }
dt { flex: 0 0 82px; color: var(--ink-3) }
section { margin-top: 20px }
.note { margin-top: 5px; color: var(--ink-3); font-size: .87em; line-height: 1.3 }
.key { vertical-align: -1px }
.up { fill: var(--above) } .down { fill: var(--below) }
.odds { text-align: right; white-space: nowrap }
.top, ol > li { display: grid; grid-template-columns: minmax(0, 1fr) 118px 64px; column-gap: 12px }
.top { align-items: end; padding-bottom: 4px; border-bottom: 1px solid var(--ink) }
.top .odds { color: var(--ink-3); font-size: 11px; line-height: 14px }
.scale { display: block } .scale text { fill: var(--ink-3); font-size: 10px }
.base { stroke: var(--line) } .tick { stroke: #aab4ba }
ol { list-style: none; counter-reset: line }
ol > li { padding: 5px 0; border-bottom: 1px solid var(--line); break-inside: avoid; counter-increment: line }
ol .scale { margin-top: 2px }
.text { position: relative; padding-left: 22px }
.text::before { content: counter(line); position: absolute; left: 0; color: var(--ink-3) }
.say { font-weight: 600 } .say sup { font-weight: 400 }
.more { margin-top: 1px; color: var(--ink-2); font-size: .89em; line-height: 1.32 }
.more b { font-weight: 600; color: var(--ink) }
.board { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); column-gap: 28px }
.board section { break-inside: avoid }
.scroll { overflow-x: auto }
table { width: 100%; margin-top: 3px; border-collapse: collapse; font-size: .92em; line-height: 1.35 }
th { font-weight: 400; text-align: left } tbody th { width: 100% }
td, thead th + th { padding-left: 9px; text-align: right; white-space: nowrap }
thead th { color: var(--ink-3); border-bottom: 1px solid var(--ink) }
tbody tr > * { padding-top: 2px; padding-bottom: 2px; border-bottom: 1px solid var(--line) }
.from { color: var(--ink-3) }
.count { color: var(--ink-3) } .count td { text-align: left }
ul { margin-top: 3px; border-top: 1px solid var(--ink); font-size: .92em; line-height: 1.35; list-style: none }
ul li { display: grid; grid-template-columns: minmax(0, 1fr) auto; column-gap: 12px; padding: 3px 0; border-bottom: 1px solid var(--line); break-inside: avoid }
footer { columns: 3; column-gap: 24px; margin-top: 20px; padding-top: 7px; border-top: 1px solid var(--ink); color: var(--ink-2); font-size: .82em; line-height: 1.32; break-inside: avoid }
footer h2 { font-size: 1.08em; line-height: 1.4; color: var(--ink); break-after: avoid } footer p + h2 { margin-top: 4px } footer p + p { margin-top: 2px } footer span { display: block; overflow-wrap: anywhere }
@media (max-width: 720px) {
  .board { grid-template-columns: minmax(0, 1fr) } footer { columns: 1 }
  .top, ol > li { grid-template-columns: minmax(0, 1fr) auto } .scale { display: none }
}
@page { margin: 10mm 11mm 12mm; @bottom-left { content: "BARREL morning brief"; font: 7.5pt sans-serif; color: #66727b } @bottom-right { content: "Page " counter(page) " of " counter(pages); font: 7.5pt sans-serif; color: #66727b } }
@media print {
  body { font-size: 8.5pt; line-height: 10.9pt }
  main { max-width: none; padding: 0 }
  h1 { margin-top: 5pt; font-size: 15pt; line-height: 18pt } h2 { font-size: 9.6pt; line-height: 12pt } .lead { font-size: 10pt; line-height: 13pt }
  section { margin-top: 8pt } dl { margin-top: 4pt } ol > li { padding: 2.2pt 0 } footer { margin-top: 8pt; padding-top: 4pt }
  tbody tr > * { padding-top: 1px; padding-bottom: 1px } ul li { padding: 1.5pt 0 }
  .extra { display: none }
}
@media not print { .count { display: none } }
"""
