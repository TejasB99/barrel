"""Market signals: weights, the matrix from the keyboard, readings left out of the score, alerts that move the market on screen, similar weeks, and low windows."""

import re
from urllib.parse import parse_qs, urlsplit


def _query(page) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(page.url).query).items()}


# The score of every market in the matrix, with an empty text where there is none.
SCORES = "[...document.querySelectorAll('[data-cell]')].map((e) => e.querySelector('b')?.innerText ?? '')"

# A point on one of the thin lines, which stand for one match each. Nothing until the chart has drawn them.
ON_A_LINE = """() => {
  const svg = document.querySelector("[aria-label^='Stocks afterwards'] [role=img] svg"), thin = (p) => p.getAttribute('fill') === 'none' && !p.getAttribute('stroke-width') && p.getBBox().height > 8;
  const line = [...(svg?.querySelectorAll('path') ?? [])].find(thin);
  if (!line) return null;
  const at = line.getPointAtLength(line.getTotalLength() * 0.9), m = line.getScreenCTM();
  return [at.x * m.a + m.e, at.y * m.d + m.f];
}"""


def _cell(page, region: str, product: str):
    return page.get_by_role("gridcell", name=re.compile(f"^{region}, {product}: "))


def test_a_weight_changes_every_score_at_once_and_can_be_put_back(page, base):
    """The user's own weights reach the matrix, the parts and the address, and one button brings the documented ones back."""
    page.goto(f"{base}/signals?p=DISTILLATE&r=P1")
    page.get_by_role("slider", name="Weight of inventories").wait_for()
    page.locator("[data-cell] b").first.wait_for()
    before = page.evaluate(SCORES)
    page.get_by_role("slider", name="Weight of inventories").focus()
    page.keyboard.press("Home")
    page.wait_for_url(re.compile("weights=inventories(:|%3A)0"))
    page.wait_for_function(f"(old) => {SCORES}.filter((t, i) => t !== old[i]).length > old.length / 2", arg=before)
    # With every weight at zero there is no score. The screen says so, and the address keeps the last set that works.
    for part in ("days of cover", "four-week stock change", "supply", "outflow"):
        page.get_by_role("slider", name=f"Weight of {part}").focus()
        page.keyboard.press("Home")
    page.get_by_text("At least one weight must be above zero").wait_for()
    page.wait_for_timeout(700)
    assert not re.fullmatch(r"(\w+:0,?)+", _query(page)["weights"]), "an impossible choice does not belong in a link"
    page.get_by_role("button", name="Reset weights").click()
    page.wait_for_function(f"(old) => JSON.stringify({SCORES}) === JSON.stringify(old)", arg=before)
    page.wait_for_function("!location.search.includes('weights')")


def test_the_matrix_works_from_the_keyboard(page, base):
    """One stop for the Tab key, arrows between markets, and Enter to choose one. A market named in the sentence above is chosen the same way."""
    page.goto(f"{base}/signals?p=DISTILLATE&r=P1")
    _cell(page, "East Coast", "distillate").focus()
    page.keyboard.press("ArrowLeft")
    page.keyboard.press("ArrowUp")
    page.keyboard.press("Enter")
    page.wait_for_function("location.search.includes('p=GASOLINE') && location.search.includes('r=US')")
    page.get_by_role("heading", name="Gasoline, US: parts of the score").wait_for()
    assert page.locator("[data-cell][tabindex='0']").count() == 1
    named = page.locator("[data-panel][aria-label^='Tightness by region'] p").first.get_by_role("button").first
    market = named.inner_text()                                           # such as "Central Atlantic distillate"
    named.click()
    page.wait_for_function("(name) => document.querySelector('[data-cell][aria-selected=true]').getAttribute('aria-label').replace(', ', ' ').startsWith(name + ':')", arg=market)


def test_a_market_without_a_score_leads_to_one_with_every_reason(page, base):
    """New England has no weekly jet fuel stocks, and one button leads on. There, four readings stand beside the score. Each says why it does not count, and opens the figures behind it."""
    page.goto(f"{base}/signals?p=JET&r=P1A")
    page.get_by_text("No tightness score for jet fuel in New England").wait_for()
    page.get_by_role("button", name="Show jet fuel on the East Coast").click()
    page.get_by_role("heading", name="Jet fuel, East Coast: parts of the score").wait_for()
    page.get_by_role("radio", name="Left out").click()
    page.wait_for_function("location.search.includes('readings=left')")
    beside = page.locator("[data-panel][aria-label='Jet fuel, East Coast: left out of the score']")
    beside.get_by_text("Left out because").nth(3).wait_for()
    assert beside.get_by_text("Left out because").count() == 4
    beside.get_by_role("button", name=re.compile("% of supply$")).click()
    page.get_by_text(re.compile("^Receipts from other US regions, average of the 12 months to ")).wait_for()
    page.get_by_role("button", name="Method and limits").click()
    said = page.get_by_role("dialog", name="Method and limits").inner_text()
    assert "Refinery utilization, left out." in said and "It does not predict prices." in said


def test_choosing_an_alert_moves_the_market_on_screen(page, base):
    """The list covers every market. A row selects its market everywhere, and the panels below explain that alert. One that fades is quieter."""
    page.goto(f"{base}/signals?tab=anomalies&at=2021-02-26&f=W")
    row = page.get_by_role("grid", name="Alerts").locator("tbody tr").nth(1)
    row.wait_for()
    headline = row.locator("th").get_attribute("data-tip")
    row.locator("th").click()
    page.wait_for_function("location.search.includes('alert=')")
    _, market, _start = _query(page)["alert"].split(":")
    product, region = market.split(".")[:2]
    assert (_query(page).get("p", "DISTILLATE"), _query(page).get("r", "P1")) == (product, region)
    page.locator("[aria-label='Why it was raised']").get_by_text(headline, exact=True).wait_for()
    ink = lambda status: page.get_by_role("grid", name="Alerts").locator("tbody tr", has=page.get_by_text(status, exact=True)).first.locator("th").evaluate("(e) => getComputedStyle(e).color")
    assert ink("Fading") != ink("On")


def test_the_largest_alert_comes_first(page, base):
    """A trader looks for the largest one at the top. An alert that fades is close to normal again, so it stands at the end."""
    page.goto(f"{base}/signals?tab=anomalies&at=2022-04-29&f=W")
    alerts = page.get_by_role("grid", name="Alerts")
    alerts.locator("tbody tr").first.wait_for()
    size = alerts.get_by_role("columnheader", name=re.compile("^Size"))
    assert size.get_attribute("aria-sort") == "descending"
    column = int(size.get_attribute("data-col"))
    shown = [float(t.replace("\u2212", "-")) for t in alerts.locator(f"tbody td[data-col='{column}']").all_inner_texts() if "%" not in t]
    assert len(shown) > 3 and [abs(x) for x in shown] == sorted((abs(x) for x in shown), reverse=True)
    column = alerts.get_by_role("columnheader", name="Status").get_attribute("data-col")
    status = [t.strip() for t in alerts.locator(f"tbody td[data-col='{column}']").all_inner_texts()]
    assert "Fading" in status and all(t == "Fading" for t in status[status.index("Fading"):])


def test_a_low_window_scrolls_and_keeps_the_chart(page, base):
    """In a window of 720 px the line of the regime chart had no height left and lay over the names of the regimes."""
    page.set_viewport_size({"width": 1280, "height": 720})
    page.goto(f"{base}/signals?tab=regimes&p=GASOLINE&r=P5")
    page.wait_for_function("""() => {
      const svg = document.querySelector("[aria-label^='Stocks against normal and regime'] [role=img] svg");
      const longest = (a, b) => (b.getTotalLength() > (a?.getTotalLength() ?? 0) ? b : a);      // the grid lines are shorter than the line of the stocks
      const line = [...(svg?.querySelectorAll('path') ?? [])].filter((p) => p.getAttribute('fill') === 'none').reduce(longest, null);
      const name = [...(svg?.querySelectorAll('text') ?? [])].find((t) => t.textContent === 'Regime');
      return line && name && line.getBoundingClientRect().height > 40 && line.getBoundingClientRect().bottom < name.getBoundingClientRect().top + 4;
    }""")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_similar_weeks_are_history_and_lead_to_that_week(page, base):
    """The caution stands above the matches. A line on a chart and a row of the table choose the same week, and every screen can go there."""
    page.goto(f"{base}/signals?tab=similar&p=DISTILLATE&r=P1")
    page.get_by_text("Analogs are history, not a forecast").first.wait_for()
    matches = page.get_by_role("grid", name=re.compile("^Weeks most like"))
    page.wait_for_function(ON_A_LINE)
    page.wait_for_timeout(500)                                            # the charts take their final height
    page.mouse.click(*page.evaluate(ON_A_LINE))
    page.wait_for_function("location.search.includes('match=')")
    matches.locator("tr[aria-selected=true]").click()                     # the marked row lets go of it again
    page.wait_for_function("!location.search.includes('match=')")
    matches.locator("tbody tr").nth(1).locator("th").click()
    page.get_by_role("button", name=re.compile("^Go to ")).click()
    page.wait_for_function("location.search.includes('at=') && location.search.includes('f=W')")
