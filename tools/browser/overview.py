"""The opening screen: the map leads, every figure is the server's, one choice counts everywhere, and the watchlist stays."""

import json
import re
from contextlib import contextmanager
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen

# One test opens a date for which there is no brief, no score and no alert. Another one cuts off a request.
ALLOW = ("404", "ERR_FAILED")
MINUS = "\u2212"
#: Where the server keeps the reader's list. A test that changes the list leaves the file as it was.
SAVED = Path(__file__).resolve().parents[2] / "data" / "user" / "watchlist.json"
REGIONS = {"US": "United States", "P1": "East Coast", "P1B": "Central Atlantic", "P2": "Midwest", "P3": "Gulf Coast", "P4": "Rocky Mountain", "P5": "West Coast"}


def _api(base: str, path: str, **query) -> dict:
    with urlopen(f"{base}/api{path}?{urlencode(query)}") as answer:
        return json.load(answer)


def _address(page) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(page.url).query).items()}


def _open(page, base, query=""):
    page.goto(f"{base}/overview{query}")
    _settled(page)


def _settled(page):
    """Every request is answered, and the map is complete."""
    page.wait_for_function("document.documentElement.dataset.busy === 'false' && !document.querySelector('[aria-busy=true]') && document.querySelector('main table')", timeout=45_000)


def _regions(page):
    return page.get_by_role("grid", name=re.compile("by region$"))


def _row(page, name: str):
    return _regions(page).locator("tbody tr", has=page.get_by_text(name, exact=True))


def _cell(page, name: str, header: str) -> str:
    """The text of one cell, found by the name of its region and the heading of its column."""
    heads = _regions(page).locator("thead th").all_inner_texts()
    return _row(page, name).locator(f"[data-col='{[h.strip() for h in heads].index(header)}']").inner_text().strip()


def _text(value, digits=None, sign=False) -> str:
    """A figure as BARREL prints volumes: one decimal from 10 up, otherwise two. Halves go up, and the noise of a difference goes first."""
    value = float(f"{value:.12g}")
    digits = digits if digits is not None else 1 if abs(value) >= 9.995 else 2
    text = f"{Decimal(repr(abs(float(value)))).quantize(Decimal(1).scaleb(-digits), ROUND_HALF_UP):,.{digits}f}"
    return (MINUS if value < 0 and text.strip("0.,") else "+" if sign and text.strip("0.,") else "") + text


def test_the_map_leads_and_the_figures_are_the_servers(page, base):
    """The map has more than half of the window. Stocks, changes, scores and prices are the ones the server sent, and no table scrolls sideways."""
    for product in ("DISTILLATE", "CRUDE", "JET"):
        _open(page, base, f"?p={product}")
        share = page.evaluate("() => { const r = document.querySelector('section[aria-label=Map] canvas').getBoundingClientRect(); return (r.width * r.height) / (innerWidth * innerHeight); }")
        assert share > 0.5, f"the map has {share:.1%} of the window"
        wide = page.evaluate("() => [...document.querySelectorAll('main table')].filter((t) => t.parentElement.scrollWidth > t.parentElement.clientWidth + 1).map((t) => t.getAttribute('aria-label'))")
        assert not wide, f"tables wider than their panel: {wide}"
        answer, board = _api(base, "/regions", product=product), _api(base, "/signals/tightness/board")
        scores = {c["region"]: c["score"] for c in board["cells"] if c["product"] == product}
        for r in answer["regions"]:
            if r["id"] not in REGIONS or r["stocks"] is None:
                continue
            name, stocks = REGIONS[r["id"]], r["stocks"]
            assert (_cell(page, name, "Stocks"), _cell(page, name, "Change")) == (_text(stocks["value"]), _text(stocks["change"], sign=True)), f"{product}, {name}"
            assert _cell(page, name, "vs 5-yr, %") == _text(stocks["deviation_pct"], 1, sign=True), f"{product}, {name}"
            assert _cell(page, name, "Tightness") == _text(scores[r["id"]], 0), f"{product}, {name}"
    line, wti = page.get_by_role("group", name="Spot prices"), next(r for g in _api(base, "/prices/board")["groups"] for r in g["rows"] if r["id"] == "WTI")
    assert f"WTI{_text(wti['value'], 2)}{_text(wti['change'], 2, sign=True)}" in line.inner_text().replace("\n", "").replace(" ", "")


def test_one_region_is_chosen_everywhere_and_the_keyboard_reaches_it(page, base):
    """A row selects its region for the address, the map and the panel beside it. Pointing works in both directions."""
    _open(page, base)
    _row(page, "Gulf Coast").locator("th").click()
    panel = page.get_by_role("complementary", name="Gulf Coast (PADD 3)")
    panel.get_by_text("ending stocks").first.wait_for()
    assert _address(page)["r"] == "P3"
    # The panel takes room from the table. It leaves out columns and never scrolls sideways.
    page.wait_for_function("() => { const t = document.querySelector('main table').parentElement; return t.scrollWidth <= t.clientWidth + 1; }")
    app = "window.barrelMap.app.getState()"
    _row(page, "Midwest").locator("th").hover()
    page.wait_for_function(f"() => {app}.hoverRegion === 'P2'")
    page.mouse.move(5, 5)
    page.evaluate(f"() => {app}.hover('P5')")
    page.wait_for_function("() => document.querySelector('main tr[data-pointed]')?.textContent.includes('West Coast')")
    page.evaluate(f"() => {app}.hover(null)")
    page.keyboard.press("Escape")
    panel.wait_for(state="hidden")
    _regions(page).focus()
    page.keyboard.press("Control+Home")
    for key in ("ArrowDown", "Enter"):
        page.keyboard.press(key)
    page.get_by_role("complementary", name="East Coast (PADD 1)").wait_for()
    # From the next column on, Enter opens the source of the figure.
    page.keyboard.press("ArrowRight")
    page.keyboard.press("Enter")
    source = page.get_by_role("complementary", name="Where this number comes from")
    source.get_by_text("Source observation").first.wait_for()
    assert _cell(page, "East Coast", "Stocks") in source.inner_text()


@contextmanager
def _own_list(base):
    """The ids on the watchlist. Afterwards the reader's file is as it was."""
    before, had = [r["id"] for r in _api(base, "/watchlist")["rows"]], SAVED.exists()
    try:
        yield before
    finally:
        if had:
            body = json.dumps({"ids": before}).encode()
            urlopen(Request(f"{base}/api/watchlist", body, {"Content-Type": "application/json"}, method="PUT")).close()
        else:
            SAVED.unlink(missing_ok=True)


def test_a_measure_on_the_watchlist_is_there_the_next_time(page, base):
    """A line added on the overview is there in a browser that has never been here, also beside the map. A star takes it off again."""
    with _own_list(base) as before:
        assert "stocks.JET.P2" not in before, "this test adds the line itself"
        _open(page, base, "?list=watch")
        with page.expect_response(lambda r: "/api/watchlist" in r.url and r.request.method == "PUT"):
            page.get_by_role("combobox", name="Add a measure to the watchlist").fill("midwest jet fuel stocks")
            page.get_by_role("option", name="Midwest jet fuel stocks", exact=True).click()
        page.get_by_role("grid", name="Watchlist").get_by_text("Midwest jet fuel stocks").wait_for()
        assert [r["id"] for r in _api(base, "/watchlist")["rows"]] == [*before, "stocks.JET.P2"]

        other = page.context.browser.new_context(viewport=page.viewport_size)
        try:
            there = other.new_page()
            there.goto(f"{base}/map")
            there.get_by_role("button", name="Watchlist", exact=True).click(timeout=45_000)
            there.get_by_role("complementary", name="Watchlist").get_by_text("Midwest jet fuel stocks").wait_for()
        finally:
            other.close()

        line = page.get_by_role("grid", name="Watchlist").locator("tbody tr", has=page.get_by_text("Midwest jet fuel stocks"))
        with page.expect_response(lambda r: "/api/watchlist" in r.url and r.request.method == "PUT"):
            line.get_by_role("img", name="Stop watching").click()
        line.wait_for(state="hidden")
        assert [r["id"] for r in _api(base, "/watchlist")["rows"]] == before


def test_the_order_of_the_watchlist_is_the_readers(page, base):
    """A line that was taken off comes back in its old place. An arrow puts a line first, and the server keeps that."""
    def saves(act) -> list[str]:
        with page.expect_response(lambda r: "/api/watchlist" in r.url and r.request.method == "PUT"):
            act()
        page.wait_for_function("document.documentElement.dataset.busy === 'false'")
        return [r["id"] for r in _api(base, "/watchlist")["rows"]]

    with _own_list(base) as before:
        _open(page, base, "?list=watch")
        lines = page.get_by_role("grid", name="Watchlist").locator("tbody tr")
        assert saves(lines.nth(2).get_by_role("img", name=re.compile("^Stop watching")).click) == [*before[:2], *before[3:]]
        assert saves(page.get_by_role("button", name="Undo").click) == before
        lines.nth(3).hover()
        assert saves(lines.nth(3).get_by_role("img", name=re.compile("^Put .* first$")).click) == [before[3], *before[:3], *before[4:]]


def test_a_scenario_reaches_the_table(page, base):
    """While a scenario is on, the regions show what it does to stocks, with the figures that the map has. A part of the East Coast has none."""
    _open(page, base, "?mode=scenario&scenario=hurricane&r=P3")
    page.wait_for_function("() => window.barrelMap?.inputs.get('scenario')?.stocks.P3", timeout=45_000)
    drawn = page.evaluate("() => window.barrelMap.inputs.get('scenario').stocks")
    for code in ("P1", "P3", "P5"):
        assert _cell(page, REGIONS[code], "Scenario") == _text(drawn[code]["scenario"] - drawn[code]["base"], sign=True), code
    assert drawn["P3"]["scenario"] < drawn["P3"]["base"] and _cell(page, "Central Atlantic", "Scenario") == ""


def test_a_column_that_does_not_load_says_so(page, base):
    """Without the scores the other figures stand, a sentence names what is missing, and one click brings it."""
    page.route("**/api/signals/tightness/board*", lambda route: route.abort())
    page.goto(f"{base}/overview")
    lost = page.get_by_role("alert").filter(has_text="The tightness scores could not be loaded")
    lost.wait_for(timeout=45_000)
    assert _cell(page, "East Coast", "Stocks") and "Tightness" not in _regions(page).locator("thead").inner_text()
    page.unroute("**/api/signals/tightness/board*")
    lost.get_by_role("button", name="Try again").click()
    _regions(page).get_by_role("columnheader", name="Tightness").wait_for()
    assert lost.count() == 0


def test_a_low_window_keeps_the_foot_of_the_map(page, base):
    """A laptop at 125% leaves 730 pixels for the page. The lists give up lines, and the map still says what is out of the ordinary."""
    page.set_viewport_size({"width": 1536, "height": 730})
    _open(page, base)
    page.get_by_role("group", name=re.compile("out of the ordinary")).get_by_role("button", name=re.compile("event")).wait_for()


def test_a_past_view_shows_what_was_known_and_leads_back(page, base):
    """Harvey stands on the map of August 2017, and not in the view of a week earlier. A week that is too early for a brief says so."""
    _open(page, base, "?p=GASOLINE&at=2017-08-31")
    line = page.get_by_role("group", name=re.compile("out of the ordinary"))
    line.get_by_role("button", name=re.compile("event")).click()
    page.get_by_role("dialog", name="Disruptions and events").get_by_text("Hurricane Harvey").wait_for()
    _open(page, base, "?p=GASOLINE&at=2017-08-31&asof=2017-08-18")
    line.get_by_role("button", name="No events").wait_for()

    _open(page, base, "?at=2005-09-30")
    changes = page.get_by_role("region", name="What changed")
    changes.get_by_text("The first morning brief is for the week ending 1 January 2010").wait_for()
    assert _cell(page, "United States", "Stocks") == "128.0", "the regions have figures for that week"
    changes.get_by_role("button", name="Show the latest month").click()
    page.get_by_role("grid", name="What changed").wait_for()
    assert "at" not in _address(page)


def test_the_brief_prints_and_saves_the_page_of_its_report(page, base):
    """Both buttons use the light page that the server makes, for the week on screen. Without a brief there is nothing to print."""
    page.add_init_script("window.print = () => { (window.top.printed ??= []).push(`${location.pathname} ${document.querySelector('main') ? 'whole' : 'empty'}`); };")
    page.goto(f"{base}/overview?view=brief&at=2024-02-23&f=W")
    page.get_by_role("heading", name="What changed, most unusual first").wait_for(timeout=45_000)
    brief = _api(base, "/brief", at="2024-02-23")
    first = [i["sentence"] for i in brief["items"] if i["first_view"]]
    assert [page.get_by_role("link", name=x, exact=True).count() > 0 for x in first] == [True] * len(first)
    # A line on stocks far from normal names every other place that is as far, not only the rarest one.
    others = [x["also"] for x in brief["levels"] if x["also"]]
    assert others and all(page.get_by_text(x, exact=True).count() == 1 for x in others)
    page.get_by_role("button", name="Print or save PDF").click()
    page.wait_for_function("() => window.printed?.length === 1", timeout=90_000)       # the page holds forecasts for an earlier week
    page.get_by_role("button", name="Print or save PDF").wait_for()
    assert page.evaluate("window.printed") == ["/api/brief/export.html whole"]
    with page.expect_download(timeout=60_000) as saved:
        page.get_by_role("link", name="Download HTML").click()
    assert saved.value.suggested_filename == f"barrel-morning-brief-{brief['week']}.html"
    page.goto(f"{base}/overview?view=brief&at=2005-09-30")
    page.get_by_text("There is no brief for this week").wait_for(timeout=45_000)
    assert page.get_by_role("button", name="Print or save PDF").count() == 0
