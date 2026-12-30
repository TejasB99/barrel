"""Prices and arbitrage: the worksheet by keyboard, what follows a change of product, and a file with mistakes."""

import re
from urllib.parse import parse_qs, urlsplit

# One test makes the board fail on purpose.
ALLOW = ("503",)
SHEET = 'table[aria-label="Arbitrage worksheet"] tbody tr'


def _query(page) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(page.url).query).items()}


def _cell(page, name):
    return page.locator(f'input[data-cell="{name}"]')


def _focused(page) -> str:
    return page.evaluate("document.activeElement?.dataset?.cell ?? ''")


def _margin(page) -> float:
    """The last line of the worksheet, in c/gal, once no request is running."""
    page.wait_for_function("document.documentElement.dataset.busy === 'false'")
    text = page.locator(SHEET).last.locator("td").nth(3).inner_text()
    return float(text.replace("\u2212", "-").replace(",", ""))


def test_a_cost_typed_in_one_unit_fills_the_others_and_moves_the_margin(page, base):
    """Freight of 42 cents a gallon is 17.64 dollars a barrel, and it leaves the margin 42 cents lower."""
    page.goto(f"{base}/prices?tab=arbitrage")
    page.locator(SHEET).last.get_by_text(re.compile(r"\d")).first.wait_for()
    before = _margin(page)
    _cell(page, "freight.cents").click()
    page.keyboard.type("42")
    assert _cell(page, "freight.bbl").input_value() == "17.64" and _cell(page, "freight.gal").input_value() == "0.4200"
    assert abs(_margin(page) - (before - 42)) < 0.011
    page.keyboard.press("Enter")
    assert _focused(page) == "tariff.cents" and _query(page)["deal"] == "freight-42c"
    # The arrow keys walk the sheet, and Esc brings the old figure back.
    page.keyboard.press("ArrowUp")
    page.keyboard.press("ArrowLeft")
    assert _focused(page) == "freight.gal"
    page.keyboard.type("9")
    page.keyboard.press("Escape")
    assert _cell(page, "freight.gal").input_value() == "0.4200" and _query(page)["deal"] == "freight-42c"
    # The pipeline's filed tariff fills its own line and the days of the trip, and the interest for those days counts too.
    page.get_by_role("button", name=re.compile("^Use Colonial Pipeline, ")).click()
    filed = float(_cell(page, "tariff.cents").input_value())
    assert _cell(page, "transit").get_attribute("placeholder") == "18.5" and before - 47 - filed < _margin(page) < before - 42 - filed


def test_a_forward_comparison_waits_for_the_reader_s_own_price(page, base):
    """BARREL has no forward prices, and a month ahead in forecast mode does not bring any. Until one is typed, it says only what the costs need, and that price leaves no margin."""
    page.goto(f"{base}/prices?tab=arbitrage&deal=freight-9.5c_loss-0.5&mode=forecast&at=2099-12-31")
    page.get_by_text("BARREL does not forecast prices.").wait_for()
    assert page.get_by_role("button", name="Show the latest").count() == 0
    page.get_by_role("radio", name="Forward").click()
    page.get_by_text("BARREL has no forward prices").wait_for()
    assert _focused(page) == "destination.cents"
    needed = page.get_by_text(re.compile(r"need a sale price of at least [\d.]+ c/gal"))
    needed.wait_for()
    lowest = re.search(r"at least ([\d.]+) c/gal", needed.inner_text()).group(1)
    page.keyboard.type(lowest)
    page.get_by_text("This uses the sale price you entered").wait_for()
    assert abs(_margin(page)) < 0.011


def test_another_product_opens_its_own_route_and_keeps_the_costs(page, base):
    """A typed price and a pipeline belong to one route, so they go. The freight rate stays."""
    page.goto(f"{base}/prices?tab=arbitrage&deal=origin-300c_freight-9.5c_pipe-P3-P1-PIPE-COLONIAL-HOUSTON-LINDEN")
    page.get_by_role("combobox", name=re.compile("^Product")).click()
    page.get_by_role("option", name=re.compile("motor gasoline")).first.click()
    page.get_by_role("combobox", name="Buy: USGC gasoline").wait_for()
    # The address follows one moment after the lists.
    page.wait_for_function("new URLSearchParams(location.search).get('deal') === 'freight-9.5c'")
    assert _query(page)["p"] == "GASOLINE"
    assert _cell(page, "freight.cents").input_value() == "9.50"


def test_a_search_for_lls_opens_the_monthly_averages_apart_from_the_spot_prices(page, base):
    """Gulf Coast crude has no daily price. Its monthly average stands in a table of its own, and the gap to WTI opens the two prices behind it."""
    page.goto(f"{base}/prices")
    spot = page.get_by_role("grid", name="Spot prices")
    spot.get_by_text("NYH ULSD").wait_for()
    assert spot.get_by_text(re.compile("LLS|Louisiana")).count() == 0
    page.keyboard.press("/")
    page.keyboard.type("LLS")
    page.get_by_role("option", name=re.compile("Crude at the lease")).click()
    table = page.get_by_role("grid", name=re.compile("^Crude at the lease, "))
    row = table.locator("tbody tr", has=page.get_by_text("Light Louisiana Sweet (LLS)", exact=True))
    row.wait_for()
    assert _query(page)["below"] == "lease" and page.get_by_role("grid", name="Spreads and cracks").count() == 0
    column = lambda header: table.locator("thead th", has_text=re.compile(f"^{header}$")).first.get_attribute("data-col")
    figure = lambda header: row.locator(f"td[data-col='{column(header)}']")
    price, gap = (float(figure(h).inner_text().replace("\u2212", "-")) for h in ("Average", "Now"))
    figure("Now").click()
    sum_ = page.get_by_role("complementary", name="How this was worked out")
    parts = [float(sum_.locator("table").get_by_role("button").nth(i).inner_text()) for i in (0, 1)]
    assert parts[0] == price and abs(parts[0] - parts[1] - gap) < 0.011
    sum_.get_by_role("button", name=f"{price:.2f}").click()
    page.get_by_role("complementary", name="Where this number comes from").get_by_text("PET.F003075773.M").wait_for()
    page.get_by_role("radio", name="Spreads").click()
    page.get_by_role("grid", name="Spreads and cracks").wait_for()
    assert "below" not in _query(page)


def test_a_unit_never_stands_over_the_figures_of_another(page, base):
    """While prices in dollars a barrel are on their way, the old ones keep the unit that they are in."""
    page.goto(f"{base}/prices")
    panel = page.locator('[data-panel][aria-label="Spot prices"]')
    row = panel.get_by_role("row", name=re.compile("NYH ULSD"))
    row.wait_for()
    held = []
    page.route("**/api/prices/board?unit=**", lambda request: held.append(request))
    page.get_by_role("radio", name="$/bbl").click()
    page.wait_for_timeout(400)
    assert held and "$/bbl" not in panel.locator("header").inner_text() and "$/gal" in row.inner_text()
    for request in held:
        request.continue_()
    page.unroute("**/api/prices/board?unit=**")
    panel.locator("header").get_by_text("$/bbl").wait_for()
    assert "$/gal" not in row.inner_text()


def test_an_old_date_asks_only_for_prices_that_existed(page, base):
    """ULSD starts in June 2006. Before that, heating oil stands for diesel. A request for ULSD would fail, and so would this test."""
    page.goto(f"{base}/prices?at=2006-03-01")
    page.get_by_role("heading", name="No. 2 heating oil, New York Harbor").wait_for()
    page.goto(f"{base}/prices?at=2006-03-01&row=ULSD_NYH")
    page.get_by_text("The price that you chose had not started by 1 Mar 2006.").wait_for()
    page.get_by_role("button", name="Show NYH heating oil").click()
    page.get_by_role("heading", name="No. 2 heating oil, New York Harbor").wait_for()


def test_the_whole_history_comes_when_it_is_asked_for(page, base):
    page.goto(f"{base}/prices")
    page.get_by_role("img", name="ULSD, New York Harbor, daily, five years").wait_for()
    page.get_by_role("radio", name="All", exact=True).click()
    page.get_by_role("img", name="ULSD, New York Harbor, daily, since 14 Jun 2006").wait_for()
    assert _query(page)["range"] == "all"


def test_a_file_with_a_mistake_is_not_imported(page, base):
    """Each bad line is named, and nothing can be saved until all of them are right."""
    page.goto(f"{base}/prices")
    page.get_by_role("button", name="Import prices").click()
    page.get_by_role("textbox", name="Prices as CSV").fill("date,series,value,unit\n2026-12-21,Test barge,2.31,$/gal\n2026-12-22,Test barge,abc,$/gal\n")
    page.get_by_text("Rejected: 1 line").wait_for()
    page.get_by_text("Line 3").wait_for()
    assert page.get_by_role("button", name="Import", exact=True).is_disabled()


def test_a_failed_board_can_be_asked_for_again(page, base):
    """The message says what went wrong, and "Try again" brings the prices."""
    broken = {"on": True}
    page.route("**/api/prices/board**", lambda r: r.fulfill(status=503, json={"error": "BARREL is busy."}) if broken["on"] else r.fallback())
    page.goto(f"{base}/prices")
    page.get_by_text("BARREL is busy.").wait_for()
    broken["on"] = False
    page.get_by_role("button", name="Try again").first.click()
    page.get_by_role("grid", name="Spot prices").get_by_text("NYH ULSD").wait_for()
