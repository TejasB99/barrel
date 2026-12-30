"""Reported and hypothetical figures stay apart: the tags in the strip and the workbook, and the words in every CSV file."""

import re

#: One view of each screen that shows figures, with the settings that bring different kinds of figures side by side.
VIEWS = ("/overview", "/overview?view=brief", "/balance?r=P1", "/balance?r=P2&f=W", "/flows?r=P1", "/flows?tab=dependence", "/flows?tab=trade", "/inventories?r=P1", "/refineries", "/refineries?tab=process",
         "/refineries?tab=economics", "/refineries?tab=calibration",         "/prices", "/prices?tab=arbitrage", "/prices?tab=fair", "/forecasts", "/forecasts?tab=outlook", "/forecasts?tab=balance", "/forecasts?tab=accuracy", "/forecasts?tab=record",
         "/forecasts?tab=models", "/scenarios?scenario=refinery-outage", "/scenarios?scenario=refinery-outage&tab=balance", "/marginal", "/marginal?tab=network", "/signals", "/signals?tab=anomalies", "/signals?tab=regimes",
         "/signals?tab=similar", "/replay", "/replay?tab=autopsy", "/specs", "/data?tab=coverage", "/data?tab=checks", "/data?tab=revisions")
#: Panels whose file holds no figure of the market. Keep this list short, and say why.
NO_FIGURES = {
    "Sources": "the register of publishers and licences", "Transcript": "the questions that were asked", "Checks of the data on screen": "whether each check passed, in words",
    "Last build of each group of sources": "how long each download took", "Timeline": "dated statements, each with its source",
    "What the data show": "statements, each with its class in a column", "What supports a cause": "statements from sources",
}
CLASSES = {"reported", "derived", "estimated", "forecast", "scenario", "unavailable"}


def _settled(page):
    page.wait_for_function("document.documentElement.dataset.busy === 'false' && !document.querySelector('[aria-busy=true]')")


def _tags(place) -> list[str]:
    """The class tags in a part of the screen, in words. ``ClassTag`` says its meaning to screen readers."""
    return [t for t in (x.get_attribute("aria-label") for x in place.locator("[aria-label]").all()) if t and t.lower() in CLASSES]


def _strip(page):
    return page.get_by_role("region", name="Balance", exact=True)


def test_a_scenario_carries_its_tag_in_the_strip_and_the_workbook(page, base):
    """Without a scenario nothing on the screen claims to be one. With it, its own columns do, its baseline is a forecast, and the published columns stay as they were."""
    page.goto(f"{base}/balance?p=GASOLINE&r=P1")
    _settled(page)
    table = page.get_by_role("treegrid").first
    assert "Scenario" not in _tags(_strip(page)) + _tags(table) and "Reported" in _tags(table)
    published = {h.inner_text().split("\n")[0] for h in table.locator("thead tr:last-child th").all()}

    page.goto(f"{base}/balance?p=GASOLINE&r=P1&mode=scenario&scenario=refinery-outage")
    head = table.locator("thead tr:last-child th", has=page.get_by_label("Scenario", exact=True))
    head.first.wait_for()
    _settled(page)
    assert _tags(_strip(page)) == ["Scenario"], _tags(_strip(page))
    tagged = {h.inner_text().split("\n")[0]: _tags(h) for h in table.locator("thead tr:last-child th").all() if _tags(h)}
    assert tagged == {"Baseline": ["Forecast"], "Scenario": ["Scenario"], "Change": ["Scenario"]}, tagged
    assert "Reported" in _tags(table.locator("tbody")) and "Scenario" not in _tags(table.locator("tbody")), "each line still says how its published figures came about"
    assert {"Average", "Deviation"} <= published


def test_a_forecast_month_carries_its_tag_in_the_strip(page, base):
    page.goto(f"{base}/balance?p=DISTILLATE&r=US&mode=forecast")
    _strip(page).get_by_label(re.compile("^(Forecast|Estimated)$")).wait_for()
    _settled(page)
    assert set(_tags(_strip(page))) <= {"Forecast", "Estimated"}


def test_every_file_says_what_its_figures_are(page, base):
    """Nobody sees the tags of a panel in a spreadsheet. So each file names the class of its figures: in a line of its own, or in a column."""
    silent, seen = [], 0
    for view in VIEWS:
        page.goto(f"{base}{view}")
        _settled(page)
        for panel in page.locator("[data-panel]", has=page.get_by_role("button", name="Export CSV")).all():
            title = panel.get_attribute("aria-label")
            if title in NO_FIGURES:
                continue
            with page.expect_download() as saved:
                panel.get_by_role("button", name="Export CSV").first.click()
            text, seen = saved.value.path().read_text(encoding="utf-8-sig"), seen + 1
            line = next((x for x in text.splitlines()[:8] if x.lstrip('"').startswith("Data class")), "")
            named = set(re.findall(r"[a-z]+", line.partition(":")[2])) & CLASSES
            if not named and "Data class" not in text and "Classification" not in text:
                silent.append(f"{view}: {title}")
    assert seen > 40, f"only {seen} files were saved"
    assert not silent, "These files do not say whether their figures are reported or, for example, a scenario: " + "; ".join(silent)
