"""The supply and demand workbook: the parts of a line, a comparison, the source of a number, and answers that are late, wrong or missing."""

import re
from urllib.parse import parse_qs, urlsplit

# One test makes the balance fail on purpose.
ALLOW = ("500",)
BALANCE = re.compile(r"/api/balance\?")


def _query(page) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(page.url).query).items()}


def _settled(page):
    page.wait_for_function("document.documentElement.dataset.busy === 'false' && !document.querySelector('[aria-busy=true]')")


def _open(page, base, query=""):
    page.goto(f"{base}/balance{query}")
    page.get_by_role("main").get_by_text("Supply and demand").first.wait_for()
    _settled(page)


def _line(page, name):
    return page.locator("tbody tr", has=page.get_by_text(name, exact=True)).first


def _columns(page, about: str) -> list[int]:
    """The columns whose header starts to explain itself with these words. Other screens may add columns, so their number says nothing."""
    return [int(h.get_attribute("data-col")) for h in page.locator(f"[role=treegrid] thead th[data-tip^='{about}']").all()]


def _number(text: str) -> float:
    """A printed figure. One that EIA did not report counts as nothing."""
    return 0.0 if text in {"n/r", ""} else float(text.replace("\u2212", "-").replace(",", ""))


def _choose(page, box, option):
    page.get_by_role("combobox", name=re.compile(f"^{box}")).click()
    page.get_by_role("option", name=option, exact=True).click()


def _strip(page):
    return page.get_by_role("region", name="Balance", exact=True)


def test_a_line_opens_into_parts_that_add_up(page, base):
    """Net receipts are what each region sent less what it was sent. The address keeps the line open."""
    _open(page, base)
    _line(page, "Net domestic receipts").locator("[data-toggle]").click()
    part = page.get_by_text("Received from Gulf Coast (PADD 3)", exact=True)
    part.wait_for()
    page.wait_for_url("**open=net_receipts**")
    page.goto(page.url)
    part.wait_for()
    _settled(page)
    [now] = _columns(page, "The month on screen")
    parts = page.locator("tbody tr").filter(has_text=re.compile("Received from|Shipped to")).locator(f"[data-col='{now}']").all_inner_texts()
    line = _number(_line(page, "Net domestic receipts").locator(f"[data-col='{now}']").inner_text())
    assert len(parts) >= 4 and abs(sum(map(_number, parts)) - line) < 2, f"The parts are {parts}, and the line says {line}"


def test_a_figure_leads_to_its_source_and_back(page, base):
    """The panel repeats the figure and names where it came from. Esc closes it, and Enter on the same cell opens it again."""
    _open(page, base)
    cell = _line(page, "Ending stocks").locator(f"[data-col='{_columns(page, 'The month on screen')[0]}']")
    figure = cell.inner_text()          # read it first, because the panel takes room and the columns move
    cell.click()
    panel = page.get_by_role("complementary", name="Where this number comes from")
    panel.get_by_text("Source observation").first.wait_for()
    assert figure in panel.inner_text()
    page.keyboard.press("Escape")
    panel.wait_for(state="hidden")
    page.keyboard.press("Enter")
    panel.wait_for()


def test_the_cursor_keeps_its_column_when_months_drop_out(page, base):
    """The panel takes room from the table, so the oldest months go. One step to the right is still the change on the month."""
    _open(page, base)
    months = page.locator("[role=treegrid] thead tr:last-child th").count()
    _line(page, "Ending stocks").locator(f"[data-col='{_columns(page, 'The month on screen')[0]}']").click()
    panel = page.get_by_role("complementary", name="Where this number comes from")
    panel.get_by_text("Source observation").first.wait_for()
    page.wait_for_function("before => document.querySelectorAll('[role=treegrid] thead tr:last-child th').length < before", arg=months)
    page.keyboard.press("ArrowRight")
    page.keyboard.press("Enter")
    panel.get_by_text("Change on the period").first.wait_for()


def test_the_cursor_stays_on_its_line_and_column_in_another_region(page, base):
    """The Gulf Coast balance has the same lines. The keyboard goes on from the same figure."""
    _open(page, base)
    _line(page, "Imports").locator(f"[data-col='{_columns(page, 'The month on screen')[0]}']").click()
    page.keyboard.press("Escape")
    _choose(page, "Region", "Midwest (PADD 2)")
    page.get_by_role("treegrid", name=re.compile("Midwest")).wait_for()
    _settled(page)
    page.get_by_role("treegrid").focus()
    page.keyboard.press("Enter")
    page.get_by_role("complementary", name="Where this number comes from").get_by_text(re.compile("^Imports, .*Midwest")).first.wait_for()


def test_a_comparison_shows_the_difference_between_two_regions(page, base):
    """Both regions show the month on screen, and one more column holds the first less the second."""
    _open(page, base)
    _choose(page, "Compare with", "Gulf Coast (PADD 3)")
    page.get_by_role("columnheader", name="Difference").wait_for()
    _settled(page)
    places = _columns(page, "The month on screen") + _columns(page, "East Coast (PADD 1) minus")
    east, gulf, difference = (_number(_line(page, "Ending stocks").locator(f"[data-col='{c}']").inner_text()) for c in places)
    assert _query(page)["vs"] == "P3" and abs(east - gulf - difference) < 0.11, f"{east} less {gulf} is not {difference}"
    _choose(page, "Compare with", "Nothing")
    page.get_by_role("columnheader", name="Difference").wait_for(state="hidden")


def test_the_steps_explain_the_whole_change(page, base):
    """From the five-year average to this month: the first bar plus every step is the last bar."""
    _open(page, base)
    _choose(page, "Period to measure the change from", "the five-year average")
    _settled(page)
    panel = page.get_by_role("region", name="Why did the balance change?")
    panel.get_by_role("button", name="Show as a table").click()
    rows = [(r.locator("th").inner_text(), _number(r.locator("td").first.inner_text())) for r in panel.locator("tbody tr").all()]
    assert _query(page)["versus"] == "average" and rows[0][0] == "Stock change, five-year average", rows
    assert abs(sum(v for _, v in rows[:-1]) - rows[-1][1]) < 0.5 * len(rows), rows


def test_a_month_ahead_moves_the_panels_too(page, base):
    """In forecast mode the top bar names a month that EIA has not reported. The steps under the table then end at its closing stocks."""
    _open(page, base, "?mode=forecast")
    month = page.get_by_role("button", name="Choose the month on screen").inner_text().split("\n")[0].strip()
    panel = page.get_by_role("region", name="From opening to closing stocks")
    panel.get_by_text(month, exact=True).first.wait_for()
    [column] = _columns(page, f"{month}, ")
    closing = _number(_line(page, "Ending stocks").locator(f"[data-col='{column}']").inner_text())
    panel.get_by_role("button", name="Show as a table").click()
    steps = [_number(r.locator("td").first.inner_text()) for r in panel.locator("tbody tr").all()]
    assert abs(sum(steps[:-1]) - steps[-1]) < 0.05 * len(steps) and abs(steps[-1] - closing) < 0.06, f"{steps} do not end at {closing}"
    page.get_by_role("region", name="Why did the balance change?").get_by_text(re.compile("^(BARREL expects|BARREL estimates|Forecast:|Estimate:)")).wait_for()


def test_every_line_of_the_longest_balance_is_in_sight(page, base):
    """Crude on the Gulf Coast has 18 lines. In a window of 1440 by 900 none of them hides below the edge."""
    _open(page, base, "?p=CRUDE&r=P3")
    assert page.locator("tbody tr[aria-level='1']").count() >= 18
    assert page.get_by_role("treegrid").evaluate("e => e.parentElement.scrollHeight - e.parentElement.clientHeight") <= 1


def test_a_view_without_a_balance_offers_one_with_figures(page, base):
    """New England has inventories of distillate and nothing on jet fuel. The way out of both leads to a balance."""
    _open(page, base, "?p=JET&r=P1A")
    main = page.get_by_role("main")
    main.get_by_text("BARREL has no figures for kerosene-type jet fuel in New England.").wait_for()
    main.get_by_role("button", name="Show East Coast").click()
    page.get_by_role("treegrid", name=re.compile("East Coast")).wait_for()
    assert _query(page) == {"p": "JET"}
    _open(page, base, "?r=P1A&f=W")
    page.get_by_role("grid", name="Inventories, New England (PADD 1A)").wait_for()
    _strip(page).get_by_role("button", name="Show East Coast").click()
    page.get_by_role("treegrid", name=re.compile("East Coast")).wait_for()
    assert _query(page) == {"f": "W"}


def _hold(page, address: str):
    """Keep back every answer from one address, from `start()` until `release()`."""
    held, late = [], {"on": False}
    page.route(re.compile(address), lambda route: held.append(route) if late["on"] else route.fallback())

    def release():
        late["on"] = False
        assert held, f"Nothing was asked of {address}"
        for route in held:
            route.continue_()
    return lambda: late.update(on=True), release


def test_old_figures_never_stand_under_a_new_name(page, base):
    """While the next region is on its way, the whole screen keeps the old figures under the old name, and the strip is empty."""
    start, release = _hold(page, r"/api/balance\?")
    _open(page, base)
    main = page.get_by_role("main")
    before = main.inner_text()
    start()
    _choose(page, "Region", "Midwest (PADD 2)")
    page.wait_for_url("**r=P2**")
    page.wait_for_timeout(700)          # the panels below have their own answers by now
    assert "East Coast" in before and main.inner_text() == before, main.inner_text()[:400]
    assert "Opening" not in _strip(page).inner_text()
    release()
    page.get_by_role("treegrid", name=re.compile("Midwest")).wait_for()
    page.get_by_role("region", name="Why did the balance change?").get_by_role("img", name=re.compile("Midwest")).wait_for()
    _strip(page).get_by_text("Opening").wait_for()


def test_the_panel_never_shows_the_history_of_another_figure(page, base):
    """The words about the month before arrive first. Until its own ten years are here, the panel has no chart."""
    start, release = _hold(page, r"/api/balance\?(?=.*at=)(?=.*periods=1\d\d)")
    _open(page, base)
    line = _line(page, "Ending stocks")
    line.locator(f"[data-col='{_columns(page, 'The month on screen')[0]}']").click()
    panel = page.get_by_role("complementary", name="Where this number comes from")
    chart = panel.get_by_text("Through the year", exact=True)
    chart.wait_for()
    _settled(page)
    before = page.locator("[role=treegrid] thead th[data-tip^='The month before']")
    month = before.get_attribute("data-tip").split(": ")[1]
    start()
    line.locator(f"[data-col='{before.get_attribute('data-col')}']").click()
    panel.get_by_text(month, exact=True).first.wait_for()
    assert not chart.is_visible(), "The chart belongs to the month on screen, and the words to the month before"
    release()
    chart.wait_for()


def test_two_regions_change_their_month_together(page, base):
    """The East Coast answers first and waits for the Gulf Coast, so that no two months stand side by side."""
    start, release = _hold(page, r"/api/balance\?(?=.*region=P3)")
    _open(page, base, "?vs=P3")
    page.get_by_role("columnheader", name="Difference").wait_for()
    now = page.locator("[role=treegrid] thead th[data-tip^='The month on screen']")
    months = lambda: [h.get_attribute("data-tip") for h in now.all()]  # noqa: E731
    before = months()
    assert len(before) == 2 and before[0] == before[1], before
    start()
    page.keyboard.press("[")
    page.wait_for_timeout(700)
    assert months() == before, months()
    release()
    page.wait_for_function("old => [...document.querySelectorAll(\"[role=treegrid] thead th[data-tip^='The month on screen']\")].every((h) => h.dataset.tip !== old)", arg=before[0])
    after = months()
    assert len(after) == 2 and after[0] == after[1], after


def test_inventories_alone_keep_their_product_until_the_next_one_arrives(page, base):
    """New England has no balance. The title of the screen names the product whose inventories it shows."""
    start, release = _hold(page, r"/api/series\?")
    _open(page, base, "?r=P1A&f=W")
    title = page.get_by_role("main").get_by_text(re.compile("Inventories only"))
    before = title.inner_text()
    start()
    _choose(page, "Product", "Ultra-low sulfur diesel (0-15 ppm)")
    page.wait_for_url("**p=ULSD**")
    page.wait_for_timeout(500)
    assert before.startswith("Distillate fuel oil, New England") and title.inner_text() == before, title.inner_text()
    release()
    page.get_by_role("main").get_by_text(re.compile("^Ultra-low sulfur diesel .*Inventories only")).wait_for()


def test_one_try_again_brings_the_whole_screen_back(page, base):
    """The table, the strip and the panels fail together. Asking again in one place repairs all of them."""
    broken = {"on": False}
    page.route(BALANCE, lambda route: route.fulfill(status=500, json={"error": "The balance could not be worked out."}) if broken["on"] else route.fallback())
    _open(page, base)
    broken["on"] = True
    _choose(page, "Region", "Midwest (PADD 2)")
    page.get_by_role("main").get_by_text("The balance could not be worked out.").first.wait_for()
    broken["on"] = False
    page.get_by_role("main").get_by_role("button", name="Try again").first.click()
    page.get_by_role("treegrid", name=re.compile("Midwest")).wait_for()
    _strip(page).get_by_text("Opening").wait_for()
