"""The panel of a region: what reaches a part of the East Coast by water, and month-end stocks by state."""

import re


def _panel(page, base, name, query=""):
    """Open the panel of a region from the search box, as a reader would."""
    page.goto(f"{base}/balance{query}")
    page.get_by_role("main").get_by_text("Supply and demand").first.wait_for()
    page.keyboard.press("/")
    page.keyboard.type(name)
    page.get_by_role("option", name=re.compile(f"^{re.escape(name)}")).first.click()
    panel = page.get_by_role("complementary", name=name)
    panel.get_by_text("ending stocks").first.wait_for()
    page.wait_for_function("document.documentElement.dataset.busy === 'false'")
    return panel


def test_a_part_of_the_east_coast_shows_what_comes_by_water_and_does_not_call_it_a_total(page, base):
    """EIA publishes no balance for the Lower Atlantic, but it does publish what tankers and barges bring from the Gulf Coast."""
    panel = _panel(page, base, "Lower Atlantic (PADD 1C)")
    row = panel.locator("tr", has_text="Arrived by water from the Gulf Coast")
    row.wait_for()
    assert "so this is not its whole supply" in panel.inner_text() and "Implied demand" not in panel.inner_text()
    page.get_by_text("EIA publishes inventories but no balance for distillate fuel oil in the Lower Atlantic.").first.wait_for()
    row.get_by_role("button").first.click()
    page.get_by_role("complementary", name="Where this number comes from").get_by_text(re.compile(r"^PET\..+\.M$")).wait_for()


def test_alaska_and_hawaii_have_stocks_of_their_own(page, base):
    """A region with many states starts with its six largest."""
    west = _panel(page, base, "West Coast (PADD 5)")
    states = west.locator("table", has_text="by state").last.locator("tbody tr")
    states.filter(has_text="Alaska").wait_for()
    assert states.filter(has_text="Hawaii").count() == 1 and states.count() <= 8
    middle = _panel(page, base, "Midwest (PADD 2)")
    states = middle.locator("table", has_text="by state").last.locator("tbody tr")
    states.first.wait_for()
    assert states.count() == 6
    middle.get_by_role("button", name=re.compile(r"^Show all \d+ states")).click()
    assert states.count() == 15


def test_a_product_without_stocks_by_state_is_not_asked_for(page, base):
    """EIA has none for jet fuel, so the panel leaves the section out and sends no request that must fail."""
    asked = []
    page.on("request", lambda r: asked.append(r.url) if "/api/map/states" in r.url else None)
    panel = _panel(page, base, "West Coast (PADD 5)", "?p=JET")
    assert panel.get_by_text("by state").count() == 0 and asked == []
