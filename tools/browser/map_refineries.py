"""From the glow of a refining centre to the figures of one plant, and what the map says about plants that have closed.

`frontend/src/map/refineries/refineries.test.ts` tests places, light and words without a browser.
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from _map import blend, open_map, rest, wait  # noqa: E402

# Where a thing of the list "In view" stands in the window, in pixels.
AT = """(id) => {
  const { engine } = window.barrelMap, hit = engine.list().map((l) => l.hit).find((h) => h.id === id);
  if (!hit) return null;
  const land = engine.ground(hit.x, hit.y), relief = engine.mix.hex + engine.mix.fundamentals, box = engine.canvas.getBoundingClientRect();
  const p = engine.camera.screenOf(hit.x, hit.y, (land.z0 + (land.z1 - land.z0) * engine.detail) * relief);
  return [box.x + p.x, box.y + p.y];
}"""
SEEN = "() => window.barrelMap.engine.list().map((l) => l.hit).filter((h) => h.kind === 'refinery').map((h) => h.id)"
FACTS = "(id) => window.barrelMap.engine.get('refineries').card({ kind: 'refinery', id })"


def _point(page, thing):
    at = page.evaluate(AT, thing)
    assert at, f"{thing} is not in the picture"
    page.mouse.move(at[0] - 12, at[1] - 12)
    page.mouse.move(*at, steps=4)
    return at


def _plants(page, base):
    return {p["id"]: p for p in page.request.get(f"{base}/api/map/refineries").json()["refineries"]}


def test_a_centre_opens_into_its_plants_and_a_plant_opens_its_panel(page, base):
    """Pointing at a centre tells its capacity, a click flies to its plants, and a click on a plant opens the figures behind it."""
    open_map(page, base)
    seen = page.evaluate(SEEN)
    assert "centre:houston" in seen and "baytown-tx" not in seen, f"From far away the plants stand in their centres: {seen}"

    at = _point(page, "centre:houston")
    page.get_by_text("Click: zoom to its refineries").wait_for()
    page.mouse.click(*at)
    wait(page, "window.barrelMap.engine.camera.view.scale > 1", "The flight to the centre")
    rest(page)
    members = {"baytown-tx", "galveston-bay-tx", "deer-park-tx", "sweeny-tx", "houston-valero-tx"}
    seen = set(page.evaluate(SEEN))
    assert members <= seen and "centre:houston" not in seen, f"Missing after the flight: {members - seen}"

    page.mouse.click(*_point(page, "baytown-tx"))
    wait(page, "window.barrelMap.app.getState().refinery === 'baytown-tx'", "The selected refinery")
    capacity = _plants(page, base)["baytown-tx"]["capacity_bcd"]
    panel = page.get_by_role("complementary").filter(has_text="Baytown")
    panel.wait_for()
    # The screen rounds 564.5 up, Python would round it to the even 564.
    assert f"{int(capacity / 1000 + 0.5):,}" in panel.inner_text().replace("\n", " "), "The panel shows another capacity than the map"


def test_the_map_says_which_plants_have_closed(page, base):
    """EIA's list is up to a year old. A plant that a public report calls closed is dark, counts for nothing, and names its source."""
    plants = _plants(page, base)
    closed = [p for p in plants.values() if p["status"] == "shutdown" and re.match(r"closed\b", p["report"]["text"], re.I)]
    if not closed:
        return  # No plant has closed since the list.
    open_map(page, base)
    for plant in closed:
        facts = page.evaluate(FACTS, plant["id"])
        status = next(r for r in facts["rows"] if r["name"] == "Status")
        assert status["value"].startswith("Closed") and "Source: " in status["detail"], status
        assert facts["link"]["url"] == plant["report"]["source"]["url"], facts["link"]
    # Shares are shares of what is open. Nobody else may be told to be shut.
    total = sum(p["capacity_bcd"] for p in plants.values()) - sum(p["capacity_bcd"] for p in closed)
    facts, own = page.evaluate(FACTS, "baytown-tx"), plants["baytown-tx"]["capacity_bcd"]
    assert facts["rows"][0]["detail"].startswith(f"{own / total * 100:.1f}%"), facts["rows"][0]
    if plants["baytown-tx"]["status"] == "unknown":
        assert not any(r["name"] == "Status" for r in facts["rows"])


def test_the_flat_map_shows_a_circle_for_every_refinery(page, base):
    """The same plants answer on the flat map, where they are circles."""
    # The sign of an event may lie on a centre, and then it rightly answers first. Which events there are changes by the day.
    open_map(page, base, "?map=terminal&layers=-events")
    blend(page, "terminal", "The flat map")
    at = _point(page, "centre:corpus-christi")
    page.get_by_text("Click: zoom to its refineries").wait_for()
    page.mouse.click(*at)
    wait(page, "window.barrelMap.engine.camera.view.scale > 1", "The flight to the centre")
    rest(page)
    seen, drawn = set(page.evaluate(SEEN)), page.evaluate("window.barrelMap.engine.get('refineries').town.marks.symbols.object.visible")
    assert drawn and {"corpus-christi-valero-tx", "corpus-christi-citgo-tx"} <= seen, f"Circles drawn: {drawn}. In view: {sorted(seen)}"
