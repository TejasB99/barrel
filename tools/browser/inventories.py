"""The inventories screen: every figure is the server's, a click anywhere leads to the series behind it, and no dead ends."""

import json
import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import urlopen

# Two tests make a request fail on purpose.
ALLOW = ("Failed to load resource", "/api/inventory/reading", "/api/inventory/changes")
MINUS = "\u2212"


def _address(page) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(page.url).query).items()}


def _api(base: str, path: str, **query) -> dict:
    with urlopen(f"{base}/api{path}?{urlencode(query)}") as answer:
        return json.load(answer)


def _open(page, base, query=""):
    page.goto(f"{base}/inventories{query}")
    _panel(page, "Stocks against normal").get_by_role("table").wait_for()
    _settled(page)


def _move(page, query=""):
    """Another view without loading the page again, as the browser's own back button does it. A chart then has to let go of the last view."""
    page.evaluate("(to) => { history.replaceState(null, '', to); dispatchEvent(new PopStateEvent('popstate')); }", f"/inventories{query}")
    page.wait_for_timeout(150)
    _settled(page)


def _settled(page):
    """Every panel shows the answer to the present question."""
    page.wait_for_load_state("networkidle")
    page.wait_for_function("!document.querySelector('[data-panel] [class*=stale]') && document.querySelectorAll('[data-panel] svg, [data-panel] canvas').length > 3")
    page.wait_for_timeout(250)


def _panel(page, title: str):
    return page.locator(f"section[data-panel][aria-label='{title}']")


def _text(value, digits=None, sign=False) -> str:
    """A figure as BARREL prints volumes: one decimal from 10 up, otherwise two. A browser rounds halves up."""
    digits = digits if digits is not None else 1 if abs(value) >= 9.995 else 2
    text = f"{Decimal(repr(abs(float(value)))).quantize(Decimal(1).scaleb(-digits), ROUND_HALF_UP):,.{digits}f}"
    return (MINUS if value < 0 and text.strip("0.,") else "+" if sign and text.strip("0.,") else "") + text


def _marked(page) -> list[str]:
    """The distance from average that is written on the lead chart."""
    texts = page.locator("section[data-panel]").first.locator("[class*=plot] svg text").all_text_contents()
    return [x for x in texts if re.fullmatch(rf"[+{MINUS}]?[\d,.]+%", x)]


def _heat_cell(page, row: int, rows: int, column: int, columns: int) -> tuple[float, float]:
    """The middle of a cell of the heatmap, from the place of the outlined cell and the size of the grid."""
    box = _panel(page, "Stocks by region").locator("[class*=plot]").first.bounding_box()
    names = page.evaluate("() => { const p = document.querySelector(\"section[aria-label='Stocks by region'] [class*=plot]\"); return Math.max(...[...p.querySelectorAll('text')].filter((t) => /[a-z]{3}|^US$/.test(t.textContent) && !/\\d{4}/.test(t.textContent)).map((t) => t.getBoundingClientRect().right)) - p.getBoundingClientRect().left; }")
    beside = page.evaluate("() => { const all = [...document.querySelectorAll(\"section[aria-label='Stocks by region'] [class*=beside] > *\")].map((e) => e.getBoundingClientRect().width); return all.length ? 12 + Math.ceil(Math.max(...all)) : 0; }")
    left, right, top, bottom = box["x"] + names + 7, box["x"] + box["width"] - 12 - beside, box["y"] + 24, box["y"] + box["height"] - 6
    return left + (right - left) * (column + 0.5) / columns, top + (bottom - top) * (row + 0.5) / rows


def test_figures_are_the_ones_the_server_sent(page, base):
    """Level, distance from average, percentile, builds and draws, for a weekly and a monthly market."""
    for query, asked in (("?f=W", dict(product="DISTILLATE", region="P1", freq="W")), ("?p=GASOLINE&r=P3", dict(product="GASOLINE", region="P3", freq="M"))):
        _open(page, base, query)
        r, t = _api(base, "/inventory/reading", **asked), _api(base, "/inventory/same-week", history=20, **asked)
        rows = _panel(page, "Stocks against normal").locator("tbody tr")
        shown = [[c.strip() for c in rows.nth(i).locator("td").all_inner_texts()] for i in range(6)]
        assert shown[0] == [_text(x["value"]) for x in r["levels"]]
        assert shown[1] == [_text(x["deviation_pct"], 1, True) for x in r["levels"]]
        assert shown[2] == [_text(x["percentile"], 0) for x in r["levels"]]
        assert shown[3] == [_text(x["change"], sign=True) for x in r["moves"]]
        assert shown[4] == [_text(x["normal"], sign=True) for x in r["moves"]]
        assert shown[5] == [_text(x["excess"], sign=True) for x in r["moves"]]
        table = page.get_by_role("grid", name="in earlier years").locator("tbody tr")
        assert table.count() == len(t["rows"])
        for i in (1, 5):
            cells, x = [c.strip() for c in table.nth(i).locator("th, td").all_inner_texts()], t["rows"][i]
            figures = [_text(x["level"]), _text(x["deviation_pct"], 1, True), _text(x["change"], sign=True), _text(x["after_4"], sign=True), _text(x["after_8"], sign=True)]
            assert cells[0] == str(x["year"]) and cells[-5:] == figures

    # The chart keeps no mark of the view before. Days of supply can be so close to usual that there is no room for one.
    for query, key in (("?f=W", "W.stocks_end.DISTILLATE.P1"), ("?r=US&f=W&measure=days", "W.days_supply.DISTILLATE.US"), ("?p=JET&r=P3&f=W", "W.stocks_end.JET.P3"), ("?p=GASOLINE&r=P1&f=W", "W.stocks_end.GASOLINE.P1"), ("?p=RESID&r=US", "M.stocks_end.RESID.US")):
        _move(page, query)
        away, marks = _api(base, "/seasonal", key=key)["stats"]["deviation_pct"], _marked(page)
        assert marks == [_text(away, 1, True) + "%"] or (not marks and abs(away) < 3), f"{key} is {away:.1f}% from average, and the chart says {marks}"


def test_a_cell_of_the_heatmap_opens_its_series(page, base):
    """A click sets the region and the week, and every panel follows."""
    _open(page, base, "?f=W")
    d = _api(base, "/inventory/timeline", product="DISTILLATE", region="US", freq="W")
    figures = _panel(page, "Stocks by region").locator("[class*=beside] > b").all_inner_texts()
    assert figures == [_text(r["values"][-1], 1, True) for r in d["rows"]], "the week on screen stands at the end of each row"
    row, column = [r["id"] for r in d["rows"]].index("P3"), 40
    level, week = _text(d["rows"][row]["levels"][column]), date.fromisoformat(d["dates"][column])
    x, y = _heat_cell(page, row, len(d["rows"]), column, len(d["dates"]))
    page.mouse.move(x, y, steps=4)
    tip = page.locator(".tip", has=page.locator("caption", has_text=f"Gulf Coast, {week.day} {week:%b %Y}"))
    tip.wait_for()
    assert level in tip.inner_text()
    page.mouse.click(x, y)
    page.wait_for_url("**r=P3**")
    assert _address(page)["at"] == d["dates"][column]
    _settled(page)
    assert _panel(page, "Stocks against normal").locator("tbody tr").first.locator("td").first.inner_text().strip() == level
    assert "Gulf Coast" in page.get_by_role("region", name="Inventories").locator("header").first.inner_text()


def test_the_end_of_a_year_with_53_weeks(page, base):
    """2021 had 53 Fridays. The chart ends with the last report, like the reading, and the years behind a later average add up to it."""
    lead, reading = _panel(page, "Gasoline stocks"), _panel(page, "Stocks against normal")
    _open(page, base, "?p=GASOLINE&r=US&f=W&at=2021-12-31")
    r = _api(base, "/inventory/reading", product="GASOLINE", region="US", freq="W", at="2021-12-31")
    assert _marked(page) == [_text(r["stocks"]["deviation_pct"], 1, True) + "%"]
    lead.get_by_role("button", name="Show as a table").click()
    week = [c.strip() for c in lead.get_by_role("grid").locator("tbody tr").last.locator("th, td").all_inner_texts()]
    assert week[0] == "Week 52, ending 31 Dec" and week[1] == _text(r["stocks"]["value"]) and _text(r["moves"][0]["change"]) in week

    _move(page, "?p=GASOLINE&r=US&f=W&at=2022-12-30")
    r = _api(base, "/inventory/reading", product="GASOLINE", region="US", freq="W", at="2022-12-30")
    reading.get_by_role("button", name=_text(r["stocks"]["deviation_pct"], 1, True) + "%").click()
    side = page.locator("aside").last
    side.get_by_text("Last two weeks of 2021, average").wait_for()
    shown = side.inner_text()
    assert all(_text(y["value"]) in shown for y in r["compared"]) and f"The average of these 5 years is {_text(r['stocks']['avg'])}" in shown.replace("\u00a0", " ")


def test_days_of_supply_by_month_on_a_weekly_screen(page, base):
    """EIA has weekly demand for the country only. Elsewhere the chart is by month, says so, and a click on a month leads to a week that names it."""
    _open(page, base, "?f=W")
    page.get_by_role("radio", name="Days of supply", exact=True).first.click()
    _settled(page)
    lead, days = _panel(page, "Days of supply"), _api(base, "/inventory/reading", product="DISTILLATE", region="P1", freq="W")["days_of_supply"]
    assert days["period"] and "days of supply are monthly" in lead.locator("footer").inner_text() and _address(page)["f"] == "W"
    assert _marked(page) == [_text(days["deviation_pct"], 1, True) + "%"]
    box = lead.locator("[class*=plot]").first.bounding_box()
    page.mouse.click(box["x"] + box["width"] * 0.44, box["y"] + box["height"] * 0.3)
    _settled(page)
    at = _address(page)["at"]
    month = _api(base, "/inventory/reading", product="DISTILLATE", region="P1", freq="W", at=at)["days_of_supply"]["period"]
    name = date.fromisoformat(month)
    assert 0 <= (date.fromisoformat(at) - name).days < 7 and f"{name:%b %Y}" in lead.locator("footer").inner_text()


def test_a_missing_part_of_the_chart_says_so(page, base):
    """Without the builds and draws the lines stay, and one button brings the rest."""
    broken = {"now": True}
    page.route("**/api/inventory/changes**", lambda route: route.fulfill(status=500, content_type="application/json", body='{"detail": "Something went wrong."}') if broken["now"] else route.continue_())
    _open(page, base, "?f=W")
    lead = _panel(page, "Distillate stocks")
    lead.get_by_text("Builds and draws could not be loaded").wait_for(timeout=30_000)
    lead.locator("span[class*='_end_']", has_text="5-yr average").wait_for()
    broken["now"] = False
    lead.get_by_role("button", name="Try again").click()
    lead.locator("span[class*='_end_']", has_text="Usual change").wait_for()


def test_a_year_from_the_table_is_drawn_on_the_chart(page, base):
    """With the mouse and with the keyboard. A second choice of the same year takes it away again."""
    _open(page, base, "?f=W")
    table, chart = page.get_by_role("grid", name="in earlier years"), _panel(page, "Distillate stocks")
    table.get_by_role("rowheader", name="2023", exact=True).click()
    page.wait_for_url("**year=2023**")
    chart.locator("span[class*='_end_']", has_text="2023").wait_for()
    table.focus()
    page.keyboard.press("Control+Home")
    for key in ("ArrowDown", "ArrowDown", "Enter"):
        page.keyboard.press(key)
    page.wait_for_url("**year=2024**")
    chart.locator("span[class*='_end_']", has_text="2024").wait_for()
    page.keyboard.press("Enter")
    page.wait_for_function("!location.search.includes('year=')")


def test_there_is_always_a_way_on(page, base):
    """From a market without stocks, from months that the weekly report has overtaken, from a view with one region, and from a fault on the server."""
    screen, broken = page.get_by_role("region", name="Inventories"), {"now": False}
    page.route("**/api/inventory/reading**", lambda route: route.fulfill(status=500, content_type="application/json", body='{"detail": "Something went wrong."}') if broken["now"] else route.continue_())
    page.goto(f"{base}/inventories?p=JET&r=P1A&f=W")
    page.get_by_text("EIA does not publish weekly stocks of kerosene-type jet fuel in New England.").wait_for()
    _panel(page, "Stocks by region").locator("[class*=plot]").first.wait_for()
    screen.get_by_role("button", name="Show East Coast").click()
    _settled(page)
    assert _address(page) == {"p": "JET", "f": "W"}, "the East Coast is the region that BARREL starts with, so the address leaves it out"
    assert "East Coast (PADD 1)" in screen.locator("header").first.inner_text()

    _move(page)
    week, title = _api(base, "/inventory/reading", product="DISTILLATE", region="P1", freq="W"), screen.locator("header").first
    title.get_by_text(f"Latest weekly: {_text(week['stocks']['value'])}").wait_for()
    title.get_by_role("button", name="Show weekly").click()
    _settled(page)
    assert _address(page) == {"f": "W"} and "week ending" in title.inner_text() and not title.get_by_text("Latest weekly").count()

    _move(page, "?p=TOTAL&r=US&f=W")
    _panel(page, "Stocks by region").get_by_role("button", name=re.compile(r"^Show monthly, \d regions$")).click()
    _settled(page)
    assert "f" not in _address(page)

    broken["now"] = True
    page.goto(f"{base}/inventories?f=W")
    again = _panel(page, "Stocks against normal").get_by_role("button", name="Try again")
    again.wait_for(timeout=30_000)
    broken["now"] = False
    again.click()
    _panel(page, "Stocks against normal").get_by_role("table").wait_for()


def test_the_chart_follows_the_date_into_months_that_are_not_reported(page, base):
    """Forecast mode adds the months ahead, also in the next year. A week in January leads to December when the reader asks for months."""
    _open(page, base, "?mode=forecast")
    ahead = _api(base, "/forecast/forward-balance", product="DISTILLATE", region="P1")
    stocks = next(r for r in ahead["rows"] if r["id"] == "stocks_end")["cells"]
    months = [(m["month"], c) for m, c in zip(ahead["months"], stocks) if m["kind"] != "reported"]
    lead, plot = _panel(page, "Distillate stocks"), _panel(page, "Distillate stocks").locator("[class*=plot]").first
    lead.locator("span[class*='_end_']", has_text="Forecast").wait_for()
    # With the pointer on the chart, so that its tooltip is open while the chart loses lines.
    box = plot.bounding_box()
    page.mouse.move(box["x"] + box["width"] * 0.6, box["y"] + 60, steps=3)
    page.locator(".tip").first.wait_for()
    for year in sorted({m[:4] for m, _ in months}):
        if year != months[0][0][:4]:
            for _ in range(12):
                if _address(page).get("at", "")[:4] != year:
                    page.keyboard.press("]")
            _settled(page)
        lead.get_by_role("button", name="Show as a table").click()
        table = lead.get_by_role("grid")
        head, rows = [h.strip() for h in table.locator("thead th").all_inner_texts()], [r.locator("th, td").all_inner_texts() for r in table.locator("tbody tr").all()]
        column = next(i for i, h in enumerate(head) if h.startswith("Forecast"))
        shown = [r[column].strip() for r in rows if r[column].strip()]
        assert shown == [_text(c["value"]) for m, c in months if m.startswith(year)], (year, shown)
        lead.get_by_role("button", name="Show the chart").click()
    plot.wait_for()

    _move(page, "?f=W&at=2022-01-07")
    page.get_by_role("radio", name="Monthly", exact=True).first.click()
    _settled(page)
    assert "Dec 2021" in page.get_by_role("region", name="Inventories").locator("header").first.inner_text()
    lead.locator("span[class*='_end_']", has_text="2021").wait_for()
    assert _marked(page) == [_text(_api(base, "/seasonal", key="M.stocks_end.DISTILLATE.P1", at="2021-12-31")["stats"]["deviation_pct"], 1, True) + "%"]
