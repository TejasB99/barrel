"""The map as a part of the application: search, keys, panels, time, and what happens when the picture or the data fail.

`map_modes.py` tests the four modes and the figures on the regions.
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from _map import STATE, open_map, rest, wait  # noqa: E402

# One test takes the stocks away on purpose.
ALLOW = ("503", "Context Lost")

CARD = "[role=dialog] strong"
# The corners of the country on the map plane, in km, and the insets at the lower left.
CORNERS = [[-2356, 1242], [-2138, 3173], [2258, 3013], [1601, 274], [237, 311], [-3051, 269], [-2990, -260]]
INSIDE = """(corners) => {
  const { camera: c } = window.barrelMap.engine, { left, right, top, bottom } = c.padding;
  return corners.map(([x, y]) => c.screenOf(x, y, 0)).filter((p) => p.x < left || p.y < top || p.x > c.width - right || p.y > c.height - bottom).map((p) => [Math.round(p.x), Math.round(p.y)]);
}"""
FOCUS = "() => { const e = document.activeElement; return e.getAttribute('aria-label') || e.textContent.trim(); }"


def _whole_country(page, when):
    rest(page)
    outside = page.evaluate(INSIDE, CORNERS)
    assert not outside, f"{when}: a part of the country lies outside the picture, at {outside}"


def test_the_whole_country_fits_from_above_and_beside_every_panel(page, base):
    """R, T, an open list, open charts and a smaller window: at home nothing hides a part of the country."""
    open_map(page, base, "?map=hex")
    _whole_country(page, "on opening")
    at_first = page.evaluate(STATE)["camera"]
    page.keyboard.press("t")
    _whole_country(page, "from above")
    assert json.loads(page.evaluate(STATE)["camera"])["pitch"] == 0
    page.get_by_role("button", name="Layers").click()
    _whole_country(page, "from above, beside the layers")
    page.keyboard.press("t")
    _whole_country(page, "tilted, beside the layers")
    page.get_by_role("button", name="Layers").click()
    page.get_by_role("button", name="Charts").click()
    _whole_country(page, "over the charts")
    page.get_by_role("button", name="Close charts").click()
    rest(page)
    assert page.evaluate(STATE)["camera"] == at_first, "The map did not come back to the view that it opened with."


def test_a_place_that_is_not_home_stays_when_the_frame_changes(page, base):
    """Only the home view follows the frame. Any other view belongs to the reader."""
    open_map(page, base, "?map=hex&v=355_724_1.4_-20_45")
    before = page.evaluate(STATE)["camera"]
    page.get_by_role("button", name="In view").click()
    rest(page)
    page.set_viewport_size({"width": 1600, "height": 860})
    rest(page)
    assert page.evaluate(STATE)["camera"] == before


def _search(page, words):
    box = page.get_by_role("combobox", name="Find a place on the map")
    box.click()
    box.fill(words)
    page.get_by_role("option", name=re.compile("Colonial pipeline|Texas|Sunoco Nederland|Port of Corpus")).first.wait_for()
    return page.get_by_role("option").first.inner_text()


def test_the_search_finds_what_the_reader_names(page, base):
    """A whole name means the thing with that name. The map flies there, and the facts open."""
    open_map(page, base, "?map=hex")
    assert _search(page, "texas").startswith("Texas\n"), "The state does not come first."
    page.keyboard.press("Enter")
    rest(page)
    x0, _, x1, _ = page.evaluate("window.barrelMap.engine.camera.bounds()")
    assert x0 < -1000 and x1 > 237 and x1 - x0 < 3500, "The map does not show Texas."
    for words, name in (("colonial", "Colonial"), ("port of corpus christi", "Port of Corpus Christi"), ("sunoco nederland", "Sunoco Nederland")):
        _search(page, words)
        page.keyboard.press("Enter")
        page.locator(CARD, has_text=name).wait_for()
        page.keyboard.press("Escape")
        page.locator(CARD).wait_for(state="hidden")


def test_the_facts_of_a_line_leave_the_line_in_view(page, base):
    """The card of a pipeline covers hardly any of it."""
    open_map(page, base, "?map=hex")
    for words, name in (("colonial", "Colonial"), ("explorer", "Explorer")):
        box = page.get_by_role("combobox", name="Find a place on the map")
        box.click()
        box.fill(words)
        page.get_by_role("option", name=f"{name} pipeline").first.click()
        page.locator(CARD, has_text=name).wait_for()
        rest(page)
        share = page.evaluate("""() => {
          const { engine: e, app } = window.barrelMap, box = document.querySelector('[role=dialog]').getBoundingClientRect(), frame = e.canvas.getBoundingClientRect(), hit = window.barrelMap.inputs.get('selected');
          const points = e.get('pipelines').path(hit.id).flat().map(([x, y]) => e.camera.screenOf(x, y, 0)).map((p) => [p.x + frame.left, p.y + frame.top]);
          return points.filter(([x, y]) => x > box.left && x < box.right && y > box.top && y < box.bottom).length / points.length;
        }""")
        assert share < 0.04, f"The card covers {share:.0%} of {name}."
        page.keyboard.press("Escape")


def test_the_search_at_the_top_leads_to_the_map(page, base):
    """One box finds everything. From another screen the map opens and flies to the place."""
    page.goto(f"{base}/balance")
    page.get_by_role("treegrid").wait_for()
    page.keyboard.press("/")
    page.keyboard.type("colonial")
    page.get_by_role("option", name=re.compile("^Colonial pipeline")).click()
    page.wait_for_url("**/map**")
    page.locator(CARD, has_text="Colonial").wait_for(timeout=45_000)
    assert page.evaluate("window.barrelMap.app.getState().workspace") == "map"


def test_the_keyboard_does_what_the_pointer_does(page, base):
    """The list of things in view points, shows facts, opens and closes, and the focus stays where it was."""
    open_map(page, base, "?map=terminal&v=355_724_1.4_0_0")
    page.get_by_role("button", name="In view").focus()
    page.keyboard.press("Enter")
    panel = page.get_by_role("complementary", name="In view")
    panel.get_by_role("button").first.wait_for()
    rest(page)
    seen = [page.evaluate(FOCUS)]
    while not page.evaluate("document.querySelector('aside[aria-label=\"In view\"]').contains(document.activeElement)"):
        page.keyboard.press("Tab")
        seen.append(page.evaluate(FOCUS))
        assert len(seen) < 6, f"The Tab key does not go into the list: {seen}"
    page.keyboard.press("End")
    page.locator("[role=status] strong").first.wait_for()
    pointed = page.evaluate("window.barrelMap.inputs.get('pointed')")
    assert pointed, "The map does not light what the list points at."
    name = page.evaluate(FOCUS)
    page.keyboard.press("Enter")
    page.locator(CARD).wait_for()
    page.keyboard.press("Escape")
    page.locator(CARD).wait_for(state="hidden")
    assert page.evaluate(FOCUS) == name, "The focus left the list."


def test_pointing_and_choosing_reach_the_other_screens(page, base):
    """A region under the pointer is shared at once. A click selects it and opens its panel, and Esc closes that."""
    open_map(page, base, "?map=fundamentals&r=P1")
    canvas = page.get_by_role("application").bounding_box()
    at = page.evaluate("(() => { const p = window.barrelMap.engine.camera.screenOf(-300, 1950, 0); return [p.x, p.y]; })()")
    page.mouse.move(canvas["x"] + at[0] - 20, canvas["y"] + at[1] - 20)
    page.mouse.move(canvas["x"] + at[0], canvas["y"] + at[1], steps=4)
    wait(page, "window.barrelMap.app.getState().hoverRegion === 'P2'", "The shared region under the pointer")
    page.mouse.click(canvas["x"] + at[0], canvas["y"] + at[1])
    panel = page.get_by_role("complementary", name="Midwest (PADD 2)")
    panel.wait_for()
    assert "r=P2" in page.url
    page.keyboard.press("Escape")
    panel.wait_for(state="hidden")


# The refinery nearest to the right edge of the picture, where a panel is going to stand.
AT_THE_EDGE = """() => {
  const { engine: e } = window.barrelMap, { camera: c } = e, frame = e.canvas.getBoundingClientRect();
  const seen = e.list().filter((l) => l.hit.kind === 'refinery' && !l.hit.id.startsWith('centre')).map((l) => ({ id: l.hit.id, ...c.screenOf(l.hit.x, l.hit.y, 0) }));
  const [first] = seen.filter((p) => p.x > c.width - 300 && p.x < c.width - c.padding.right - 20 && p.y > 60 && p.y < c.height - 90).sort((a, b) => b.x - a.x);
  return first ? { id: first.id, x: frame.left + first.x, y: frame.top + first.y } : null;
}"""
IN_SIGHT = """(id) => {
  const { engine: e } = window.barrelMap, { camera: c } = e, { left, right, top, bottom } = c.padding, hit = e.list().map((l) => l.hit).find((h) => h.id === id);
  if (!hit) return false;
  const p = c.screenOf(hit.x, hit.y, 0);
  return p.x > left && p.x < c.width - right && p.y > top && p.y < c.height - bottom;
}"""


def test_a_panel_never_hides_the_plant_that_it_describes(page, base):
    """The panel takes its room at the right. A plant that stood there comes back into the picture, and Esc closes the panel."""
    open_map(page, base, "?map=terminal&v=1320_2050_1.2_0_0")
    plant = page.evaluate(AT_THE_EDGE)
    assert plant, "No refinery stands near the right edge of this view."
    page.mouse.click(plant["x"], plant["y"])
    wait(page, f"window.barrelMap.app.getState().refinery === '{plant['id']}'", "The chosen refinery")
    panel = page.get_by_role("complementary", name="Refinery")
    panel.get_by_role("heading", level=3).first.wait_for()
    page.wait_for_timeout(300)
    rest(page)
    assert page.evaluate(IN_SIGHT, plant["id"]), f"{plant['id']} lies outside the picture beside its panel."
    page.keyboard.press("Escape")
    panel.wait_for(state="hidden")


def test_time_runs_on_the_map_and_stops_for_everybody(page, base):
    """While time runs only the map moves. When it stops, its week becomes the shared date. "Latest" goes back."""
    open_map(page, base, "?map=hex")
    page.keyboard.press(" ")
    wait(page, "window.barrelMap.inputs.get('playback')?.week > 6", "Playing history")
    assert page.evaluate("window.barrelMap.app.getState().at") is None, "The shared date moved while time ran."
    page.keyboard.press(" ")
    page.wait_for_url(re.compile(r"[?&]at=2016-\d{2}-\d{2}"))
    wait(page, "!window.barrelMap.inputs.get('playback')", "The map at rest on the new date")
    week, gauges = page.evaluate("[window.barrelMap.app.getState().at, window.barrelMap.inputs.get('gauges').period]")
    assert week == gauges, f"The date is {week} and the tanks show {gauges}."
    page.get_by_role("button", name="Latest").click()
    page.wait_for_url(lambda url: "at=" not in url)


def test_a_still_map_draws_nothing(page, base):
    """With movement stopped, or less motion asked of the system, a map that nobody touches costs nothing."""
    count = "window.barrelMap.engine.stats.frames"
    open_map(page, base, "?map=hex")
    before = page.evaluate(count)
    page.wait_for_timeout(1000)
    assert page.evaluate(count) > before + 5, "Ships and flow marks do not move."
    page.get_by_role("button", name="Stop all movement").click()
    page.mouse.move(5, 5)
    page.wait_for_timeout(1500)
    before = page.evaluate(count)
    page.wait_for_timeout(1500)
    assert page.evaluate(count) - before <= 1, "The map draws although nothing moves."
    page.get_by_role("button", name="Let the map move").click()
    page.emulate_media(reduced_motion="reduce")
    page.wait_for_timeout(1500)
    before = page.evaluate(count)
    page.wait_for_timeout(1500)
    assert page.evaluate(count) - before <= 1, "The map moves although the system asks for less motion."


NO_WEBGL = """const real = HTMLCanvasElement.prototype.getContext;
HTMLCanvasElement.prototype.getContext = function (kind, ...more) { return /webgl/.test(kind) ? null : real.call(this, kind, ...more); };"""


def test_without_webgl_a_plain_map_has_the_same_figures(page, base):
    """No picture is no reason for no figures: the regions stand there with their shapes, colours and numbers."""
    page.add_init_script(NO_WEBGL)
    page.goto(f"{base}/map")
    page.get_by_text("This browser cannot draw the full map.").wait_for()
    figure = page.get_by_role("figure", name="Stocks against normal by region")
    figure.wait_for()
    regions = {r["id"]: r["stocks"] for r in page.request.get(f"{base}/api/regions?product=DISTILLATE").json()["regions"]}
    for name, code in (("New England", "P1A"), ("Gulf Coast", "P3"), ("West Coast", "P5")):
        value = regions[code]["deviation_pct"]
        words = f"{'+' if value > 0 else '\u2212'}{abs(value):.1f}%"
        figure.get_by_role("button", name=re.compile(f"^{name}, PADD .*{re.escape(words)}")).wait_for()
    figure.get_by_role("button", name=re.compile("^Gulf Coast")).focus()
    page.keyboard.press("Enter")
    page.get_by_role("complementary", name="Gulf Coast (PADD 3)").wait_for()
    page.get_by_role("button", name="Charts").wait_for()
    page.get_by_role("button", name="Open the balance tables").click()
    page.get_by_role("treegrid").wait_for()


LOSE = "() => { const gl = window.barrelMap.engine.renderer.getContext(); window.chip = gl.getExtension('WEBGL_lose_context'); window.chip.loseContext(); }"


def test_a_picture_that_the_chip_drops_comes_back(page, base):
    """If the chip restarts, the map returns by itself. If not, BARREL says so and offers to try again. The view stays."""
    open_map(page, base, "?map=terminal&v=355_724_1.4_-20_45")
    before = page.evaluate(STATE)
    page.evaluate("window.barrelMap.engine.first = true")
    page.evaluate(LOSE)
    page.wait_for_timeout(300)
    page.evaluate("window.chip.restoreContext()")
    wait(page, "window.barrelMap?.engine && !window.barrelMap.engine.first", "A new map")
    page.locator("section[aria-label=Map]:not([aria-busy])").wait_for(timeout=45_000)
    rest(page)
    assert page.evaluate(STATE) == before, "The map came back with another view."

    page.evaluate(LOSE)
    page.get_by_text("The graphics chip stopped the map.").wait_for()
    page.get_by_role("figure").wait_for()
    page.get_by_role("button", name="Try again").click()
    page.locator("section[aria-label=Map]:not([aria-busy])").wait_for(timeout=45_000)
    page.wait_for_function("window.barrelMap?.engine")
    rest(page)
    assert page.evaluate(STATE)["camera"] == before["camera"], "The map came back at another place."


def test_a_failed_request_is_named_and_can_be_repeated(page, base):
    """Without its stocks the map still stands, says what is missing, and gets it when the reader asks again."""
    page.route("**/api/map/gauges*", lambda route: route.fulfill(status=503, json={"detail": "The server is busy."}))
    open_map(page, base, "?map=hex")
    note = page.get_by_text("Stocks did not load.")
    note.wait_for(timeout=45_000)
    assert page.evaluate("window.barrelMap.inputs.get('gauges')") is None
    page.unroute("**/api/map/gauges*")
    page.get_by_role("button", name="Try again").click()
    note.wait_for(state="hidden")
    wait(page, "window.barrelMap.inputs.get('gauges')?.gauges.length > 0", "The stocks")


def test_a_market_hub_shows_the_price_of_the_board(page, base):
    """The search turns the layer of hubs on. The card has the price and the gap of the price board, or says that there is none."""
    board = {r["id"]: r for g in page.request.get(f"{base}/api/prices/board").json()["groups"] for r in g["rows"]}
    spreads = {r["id"]: r for g in page.request.get(f"{base}/api/prices/spreads").json()["groups"] for r in g["rows"]}
    open_map(page, base, "?map=terminal")
    for words, name in (("new york harbor", "New York Harbor"), ("group 3", "Group 3 (Midcontinent)")):
        box = page.get_by_role("combobox", name="Find a place on the map")
        box.click()
        box.fill(words)
        page.get_by_role("option", name=name).first.click()
        card = page.get_by_role("dialog", name=name)
        card.wait_for()
        text = card.inner_text().replace("\u00a0", " ")
        if words == "group 3":
            assert "no public price" in text, text
        else:
            gap = spreads["ULSD_NYH_USGC"]["value"]
            assert f"{board['ULSD_NYH']['value']:.4f} $/gal" in text, text
            assert f"{'+' if gap > 0 else '\u2212'}{abs(gap):.2f}" in text, text
        page.keyboard.press("Escape")
    assert "layers=hubs" in page.url


def test_each_kind_of_pipeline_has_its_own_switch(page, base):
    """Crude, products and gas liquids switch on their own, and the address remembers it."""
    kinds = "[...new Set(window.barrelMap.engine.list().filter((l) => l.hit.kind === 'pipeline').map((l) => l.hit.id.split('-')[0]))].sort()"
    open_map(page, base, "?map=flows")
    wait(page, f"{kinds}.length === 3", "The three kinds of pipelines")
    page.get_by_role("button", name="Layers").click()
    parts = page.get_by_role("group", name="Parts of pipelines")
    for name in ("crude", "gas liquids"):
        parts.get_by_role("checkbox", name=name).click()
    wait(page, f"{kinds}.join() === 'products'", "Products alone")
    assert "layers=-crudeLines_-gasLines" in page.url
    page.get_by_role("button", name="Back to the usual layers").click()
    wait(page, f"{kinds}.length === 3", "All three again")


def test_the_charts_under_the_map_lead_to_a_state(page, base):
    """EIA's figures by state stand under the map, Alaska and Hawaii too. A click takes the map there."""
    states = {s["id"]: s for s in page.request.get(f"{base}/api/map/states?product=DISTILLATE").json()["states"]}
    open_map(page, base, "?map=hex&r=P5&drawer=stocks")
    table = page.locator("section[aria-label='By state']")
    for id_, name in (("AK", "Alaska"), ("HI", "Hawaii")):
        row = table.locator("tr", has_text=name)
        row.wait_for()
        assert f"{states[id_]['stock']['value']:.2f}" in row.inner_text(), row.inner_text()
    table.get_by_text("Hawaii", exact=True).click()
    page.wait_for_timeout(300)
    rest(page)
    x, y = page.evaluate("[window.barrelMap.engine.camera.view.x, window.barrelMap.engine.camera.view.y]")
    assert -3100 < x < -2200 and -450 < y < 350, f"The map went to {x:.0f}, {y:.0f} instead of Hawaii."
