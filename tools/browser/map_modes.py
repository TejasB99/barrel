"""The map: a change of mode changes the look and nothing else.

Hex World, Terminal, Fundamentals and Flows show the same place, product, region, date and scenario. These tests read
the camera and the shared state before and after every switch and compare them to the last digit. JavaScript writes a
number with all the digits it needs, so two equal texts are two equal numbers.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from _map import STATE, blend, open_map, rest, wait  # noqa: E402

MODES = ("hex", "terminal", "fundamentals", "flows")
LABELS = {"hex": "Hex World", "terminal": "Terminal", "fundamentals": "Fundamentals", "flows": "Flows"}


def _home(page):
    page.keyboard.press("r")


def _turned(page):
    """Houston, close by, seen from the south-east."""
    page.evaluate("window.barrelMap.engine.flyTo({ x: 76.4, y: 723.9, scale: 2.6, bearing: -31.7, pitch: 52.3 })")


def _by_hand(page):
    """A drag and the wheel leave figures with many digits, which is the hard case."""
    box = page.get_by_role("application").bounding_box()
    x, y = box["x"] + box["width"] * 0.6, box["y"] + box["height"] * 0.45
    _home(page)
    rest(page)
    page.mouse.move(x, y)
    page.mouse.wheel(0, -700)
    rest(page)
    page.mouse.down()
    page.mouse.move(x - 143, y - 67, steps=7)
    page.mouse.up()


def _by_key(page, mode):
    page.keyboard.press(str(MODES.index(mode) + 1))


def _by_click(page, mode):
    page.get_by_role("radio", name=LABELS[mode]).click()


ORDERS = (
    (_by_key, ("terminal", "fundamentals", "flows", "hex")),
    (_by_click, ("flows", "hex", "fundamentals", "terminal", "flows", "terminal", "hex")),
    (_by_key, ("fundamentals", "hex", "flows", "fundamentals", "terminal", "hex")),
)


def _compare(before, after, step):
    for part, text in before.items():
        assert after[part] == text, f"{step}: the {part} changed from {text} to {after[part]}"


def test_modes_keep_camera_and_selection(page, base):
    """Every order of modes, at three cameras, with a product, region, date and scenario that are not the usual ones."""
    scenario = page.request.get(f"{base}/api/scenario/templates").json()["templates"][0]["id"]
    open_map(page, base, f"?p=GASOLINE&r=P3&f=W&at=2024-08-30&mode=scenario&scenario={scenario}&map=hex")
    cameras = set()
    for place, move in (("whole country", _home), ("Houston, turned", _turned), ("moved by hand", _by_hand)):
        move(page)
        rest(page)
        before = page.evaluate(STATE)
        cameras.add(before["camera"])
        assert '"scenario":"' in before["selection"] and '"at":"2024-08-30"' in before["selection"], before["selection"]
        for switch, order in ORDERS:
            for mode in order:
                switch(page, mode)
                step = f"{place}, {' '.join(order)}, at {mode}"
                _compare(before, page.evaluate(STATE), f"{step}, at once")
                blend(page, mode, step)
                _compare(before, page.evaluate(STATE), step)
                assert f"map={mode}" in page.url, f"{step}: the address does not name the mode"
        # Faster than one mode can fade into the next.
        for mode in ("flows", "terminal", "fundamentals", "terminal", "hex"):
            _by_key(page, mode)
        blend(page, "hex", f"{place}, five switches in a row")
        rest(page)
        _compare(before, page.evaluate(STATE), f"{place}, five switches in a row")
    assert len(cameras) == 3, "The three cameras are not different."


# Where the API keeps the figure behind each measure of the regions, and the title that the map gives it.
MEASURES = {
    "normal": ("Stocks against normal", "stocks", "deviation_pct"), "stocks": ("Stocks", "stocks", "value"), "change": ("Stock change on the week", "stocks", "change"), "days": ("Days of supply", "days_supply", "value"),
    "cover": ("Days of cover, all outflow", "days_cover", "value"), "runs": ("Refinery utilization", "utilization", "value"), "production": ("Refinery production", "production", "value"),
    "imports": ("Imports", "imports", "value"), "exports": ("Exports", "exports", "value"),
    "demand": ("Implied demand", "product_supplied", "value"), "receipts": ("Net receipts", "net_receipts", "value"), "surplus": ("Production against demand", "production_cover", None),
}


def _figure(region, part, field):
    """The figure of one region in the API's answer. A share is a plain number there, without a period of its own."""
    return region[part] if field is None else (region[part] or {}).get(field)


CHOOSE = "([product, measure]) => { const { app } = window.barrelMap, { params } = app.getState(); app.getState().set({ product, params: { ...params, measure } }); }"
CHOSEN = "([product, title]) => { const { inputs } = window.barrelMap; return inputs.get('product') === product && inputs.get('measure')?.title === title; }"
BLANK = "([product]) => { const { inputs } = window.barrelMap; return inputs.get('product') === product && !inputs.get('measure'); }"
DRAWN = "() => Object.fromEntries(Object.entries(window.barrelMap.inputs.get('measure').regions).map(([id, r]) => [id, r.value]))"


def test_region_figures_equal_the_api(page, base):
    """Each coloured region carries the figure of the API, to the last digit. A region without a figure gets none."""
    open_map(page, base, "?map=fundamentals")
    checked = 0
    for product in ("DISTILLATE", "GASOLINE", "JET"):
        regions = {r["id"]: r for r in page.request.get(f"{base}/api/regions?product={product}").json()["regions"]}
        for measure, (title, part, field) in MEASURES.items():
            page.evaluate(CHOOSE, [product, measure])
            if all(_figure(r, part, field) is None for id_, r in regions.items() if id_ != "US"):
                wait(page, BLANK, f"An empty map for {title} of {product}, which EIA does not publish,", arg=[product])
                continue
            wait(page, CHOSEN, f"{title} of {product}", arg=[product, title])
            drawn = page.evaluate(DRAWN)
            for region, value in drawn.items():
                expected = _figure(regions[region], part, field)
                assert value == expected, f"{title}, {product}, {region}: the map has {value}, the API has {expected}"
                checked += 1
            for region in {"P2", "P3", "P4", "P5"} - drawn.keys():
                assert _figure(regions[region], part, field) is None, f"{title}, {product}, {region}: the API has a figure that the map does not show"
    assert checked > 100, f"Only {checked} figures were compared."


def test_estimates_equal_the_api(page, base):
    """What BARREL works out itself: the change that it expects in the next report, and the effect of a scenario."""
    rows = page.request.get(f"{base}/api/nowcast").json()["rows"]
    open_map(page, base, "?map=fundamentals")
    for product in ("DISTILLATE", "CRUDE"):
        page.evaluate(CHOOSE, [product, "next"])
        wait(page, CHOSEN, f"The expected stock change of {product}", arg=[product, "Expected stock change"])
        expected = {r["region"]: r["change"] for r in rows if r["measure"] == "stocks" and r["product"] == product and r["region"] != "US"}
        assert page.evaluate(DRAWN) == expected, f"{product}: the map has {page.evaluate(DRAWN)}, the API has {expected}"
        assert "estimated" in page.locator("footer[aria-label=Legend] li").first.inner_text(), "The legend does not say that this is an estimate."
    template = page.request.get(f"{base}/api/scenario/templates").json()["templates"][0]["id"]
    page.evaluate("(id) => window.barrelMap.app.getState().set({ product: 'DISTILLATE', at: null, mode: 'scenario', scenario: id })", template)
    page.evaluate(CHOOSE, ["DISTILLATE", "scenario"])
    wait(page, CHOSEN, "The effect of the scenario", arg=["DISTILLATE", "Scenario: change in stocks"])
    drawn, impact = page.evaluate(DRAWN), page.evaluate("window.barrelMap.inputs.get('scenario').stocks")
    assert drawn.keys() == impact.keys() - {"US"}, f"The colours cover {sorted(drawn)}, the scenario {sorted(impact)}."
    for region, value in drawn.items():
        change = impact[region]["scenario"] - impact[region]["base"]
        assert abs(value - change) < 1e-9, f"{region}: the colour stands for {value}, the scenario layer has {change}"


HEIGHTS = "() => [...(window.barrelMap.engine.get('measure')?.heights.values() ?? [0])]"


def test_a_measure_that_is_switched_off_takes_its_plates_with_it(page, base):
    """In Fundamentals the hexagons carry the colours. Without the measure they lie low and grey, and with it they are as before."""
    open_map(page, base, "?map=fundamentals")
    wait(page, f"Math.min(...({HEIGHTS})()) > 0", "The plates of the measure")
    high = page.evaluate(HEIGHTS)
    page.get_by_role("button", name="Layers").click()
    switch = page.get_by_role("checkbox", name="Regional measure")
    switch.click()
    wait(page, f"Math.max(...({HEIGHTS})()) < {min(high) / 2}", "Low plates without the measure")
    switch.click()
    wait(page, f"Math.min(...({HEIGHTS})()) > {min(high) * 0.99}", "The same plates again")


def test_a_link_opens_the_same_picture(page, base):
    """Mode, view, layers and measure travel with the address, also to a computer that remembers another mode."""
    open_map(page, base, "?p=JET&map=hex")
    _by_hand(page)
    _by_key(page, "fundamentals")
    page.get_by_role("button", name="Layers").click()
    page.get_by_role("checkbox", name="Refineries").click()
    rest(page)
    page.wait_for_function("window.barrelMap.app.getState().params.v")
    before, link = page.evaluate(STATE), page.url
    other = page.context.browser.new_context(viewport=page.viewport_size).new_page()
    try:
        open_map(other, base, link[link.index("?"):])
        after = other.evaluate(STATE)
        assert after["address"] == before["address"], f"{before['address']} became {after['address']}"
        assert other.evaluate("window.barrelMap.engine.mode") == "fundamentals"
        assert '"layers":"-refineries"' in after["address"], after["address"]
        other.get_by_role("button", name="Layers").click()
        assert not other.get_by_role("checkbox", name="Refineries").is_checked(), "The link does not switch the refineries off."
    finally:
        other.context.close()


def test_the_map_survives_a_change_of_screen(page, base):
    """Another screen and back: the same map, at the same place, in the same mode."""
    open_map(page, base, "?map=terminal")
    _by_hand(page)
    rest(page)
    page.evaluate("window.barrelMap.engine.sameMap = true")
    before = page.evaluate(STATE)["camera"]
    page.evaluate("window.barrelMap.app.getState().open('balance')")
    page.wait_for_url("**/balance**")
    page.locator("section[aria-label=Map]").wait_for(state="detached")
    page.evaluate("window.barrelMap.app.getState().open('map')")
    page.locator("section[aria-label=Map]:not([aria-busy])").wait_for()
    blend(page, "terminal", "back on the map")
    rest(page)
    assert page.evaluate("window.barrelMap.engine.sameMap"), "The application made a second map."
    assert page.evaluate(STATE)["camera"] == before, f"the camera moved from {before}"
