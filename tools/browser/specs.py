"""Gasoline specifications: one day for every panel, an area from the map, a blend with the server's answer, and no dead ends."""

import json
import re
from datetime import date
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen

# One test makes a request fail on purpose.
ALLOW = ("503",)
SENTENCE = "[class*=_say_] > p"


def _address(page) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(page.url).query).items()}


def _api(base: str, path: str, body: dict | None = None, **query) -> dict:
    url = f"{base}/api/specs{path}{'?' + urlencode(query) if query else ''}"
    with urlopen(Request(url, data=json.dumps(body).encode() if body else None, headers={"Content-Type": "application/json"} if body else {})) as answer:
        return json.load(answer)


def _settled(page):
    page.wait_for_timeout(400)          # a key in the slider waits a moment for the next one
    page.wait_for_function("document.documentElement.dataset.busy === 'false'")
    page.wait_for_timeout(150)


def _open(page, base, query=""):
    page.goto(f"{base}/specs{query}")
    page.locator(SENTENCE).wait_for()
    page.get_by_role("table", name="Limits along the chain").wait_for()
    _settled(page)


def _place(page) -> str:
    """The area that the panel at the right is about."""
    return page.locator("section[data-panel]", has=page.get_by_role("table", name="Limits along the chain")).last.get_attribute("aria-label")


def _short(day: str) -> str:
    d = date.fromisoformat(day)
    return f"{d.day} {d:%b %Y}"


def test_one_day_moves_the_whole_screen(page, base):
    """The slider, the brackets and the marks lead to a day. The sentence and the chain of dates are the server's for that day."""
    _open(page, base, "?at=2027-07-15&r=P2")
    slider = page.get_by_role("slider", name="Day of the year")
    slider.focus()
    page.keyboard.press("PageDown")
    page.keyboard.press("PageDown")
    _settled(page)
    assert _address(page)["at"] == "2027-05-15" and slider.get_attribute("aria-valuetext") == "15 May 2027"
    assert page.locator(SENTENCE).inner_text() == _api(base, "/map", date="2027-05-15")["headline"]
    # In May terminals already have to hold summer gasoline, and stations may still sell the rest of the winter's.
    rows = page.get_by_role("table", name="Limits along the chain").locator("tbody tr")
    asked = _api(base, "/area/IL-chicago", date="2027-05-15")["today"]
    assert [t["limits"] and t["limits"]["e10"]["psi"] for t in asked] == [7.4, 7.4, None]
    for i, t in enumerate(asked):
        cells = [c.strip() for c in rows.nth(i).locator("th, td").all_inner_texts()]
        assert cells == [t["name"], "7.4" if t["limits"] else "no summer limit", _short(t["since"]), _short(t["until"])]
    page.keyboard.press("]")
    _settled(page)
    assert _address(page)["at"] == "2027-06-01" and rows.nth(2).locator("td").first.inner_text() == "7.4"
    box = slider.bounding_box()
    page.mouse.click(box["x"] + box["width"] * (45.5 / 365), box["y"] + 25)
    _settled(page)
    assert _address(page)["at"] == "2027-02-15"
    # Three quick presses go three years back, although no answer arrives between them.
    for _ in range(3):
        page.get_by_role("button", name="The same day a year earlier").click()
    _settled(page)
    assert _address(page)["at"] == "2024-02-15" and page.get_by_role("treegrid", name="Limits by area in 2024").count() == 1


def test_an_area_on_the_map_opens_its_rules_and_moves_the_region(page, base):
    """A click on Houston, then a region in the top bar, then a link to an area of another region."""
    _open(page, base, "?at=2027-07-15")
    page.wait_for_function("window.barrelMap?.engine.get('areas')?.written?.length > 20", timeout=45_000)
    spot = page.evaluate("""() => { const { engine } = window.barrelMap, at = engine.get('areas').written.find((w) => w.id.startsWith('TX-houston ')); return engine.camera.screenOf(at.x, at.y, 0); }""")
    box = page.get_by_role("application").bounding_box()
    page.mouse.move(box["x"] + spot["x"], box["y"] + spot["y"], steps=3)
    page.mouse.click(box["x"] + spot["x"], box["y"] + spot["y"])
    page.wait_for_url("**area=TX-houston**")
    _settled(page)
    assert _address(page)["r"] == "P3" and _place(page) == "Houston, TX"
    page.get_by_role("combobox", name=re.compile("^Region")).click()
    page.get_by_role("option", name=re.compile("Midwest")).click()
    _settled(page)
    assert "area" not in _address(page) and _place(page) == "Chicago, IL"
    _open(page, base, "?area=AZ-phoenix&at=2027-07-15")
    assert _address(page) == {"r": "P5", "area": "AZ-phoenix", "at": "2027-07-15"} and _place(page) == "Phoenix (Area A), AZ"
    # This screen looks straight down, and a day ahead has no figures elsewhere. The next screen gets back its tilt and the latest date.
    tilt = "Math.round(window.barrelMap.engine.camera.target.pitch)"
    assert page.evaluate(tilt) == 0
    page.keyboard.press("g")
    page.keyboard.press("m")
    page.wait_for_url("**/map**")
    page.wait_for_function(f"{tilt} === 38")
    page.wait_for_timeout(900)
    assert "at" not in _address(page) and "v" not in _address(page)


def test_a_blend_gets_the_answer_and_the_rule_of_the_server(page, base):
    """Yes, no and not known, with the rule that decides, and the same blend on the map."""
    _open(page, base, "?at=2027-07-15&area=NY-rest")
    panel = page.locator("section[data-panel][aria-label='Can this blend be delivered?']")
    pressure = panel.get_by_role("textbox", name="Vapor pressure, psi")
    seen = set()
    pressure.click()
    for psi in ("9.0", "7.8", "7.9"):          # the field stays selected after Enter, so the next pressure can be typed at once
        page.keyboard.type(psi)
        page.keyboard.press("Enter")
        _settled(page)
        assert pressure.input_value() == psi
        asked = _api(base, "/compatibility", {"area": "NY-rest", "date": "2027-07-15", "level": "terminal", "type": "CBOB", "rvp": float(psi)})
        word = {"yes": "Yes", "no": "No", "unknown": "Not known"}[asked["answer"]]
        answer = panel.locator("[class*=_answer_]")
        assert answer.locator("[class*=_figure_]").inner_text().strip() == word and answer.locator("p").inner_text() == asked["reason"]
        # The rule that decides and its document stand beside the answer, not below the fold.
        documents = {s["id"]: s["title"] for s in asked["sources"]}
        rule = panel.locator("dl dd").first
        assert rule.inner_text().startswith(asked["rule"]["rule"]) and rule.locator("a").first.inner_text() == documents[asked["rule"]["source_ids"][0]]
        assert rule.bounding_box()["y"] + rule.bounding_box()["height"] < panel.bounding_box()["y"] + panel.bounding_box()["height"]
        assert [t.strip() for t in panel.get_by_role("table", name="The answer, layer by layer").locator("tbody th").all_inner_texts()] == [x["name"] for x in asked["layers"]]
        seen.add(asked["answer"])
    assert seen == {"yes", "no", "unknown"}, "the three pressures no longer give three different answers"
    panel.get_by_role("button", name="Show where on the map").click()
    _settled(page)
    assert page.locator(SENTENCE).inner_text() == asked["elsewhere"]["text"] and _address(page)["show"] == "blend" and _address(page)["rvp"] == "7.9"


def test_the_form_asks_where_and_when(page, base):
    """The area and the day are part of the question. Both move the whole screen, and a state outside the lower 48 comes into view."""
    _open(page, base, "?at=2027-07-15&r=P1")
    panel = page.locator("section[data-panel][aria-label='Can this blend be delivered?']")
    answer = panel.locator("[class*=_answer_]")
    assert answer.inner_text().startswith("No")
    panel.get_by_role("button", name=re.compile("^Choose the day of delivery")).click()
    page.get_by_role("button", name="20 Jul 2027", exact=True).click()
    _settled(page)
    assert _address(page)["at"] == "2027-07-20" and "20 July 2027" in page.locator(SENTENCE).inner_text()
    place = panel.get_by_role("combobox", name="Area of delivery")
    assert place.input_value() == "New York, NY"
    place.click()
    page.keyboard.type("florida")
    page.keyboard.press("Enter")
    _settled(page)
    assert _address(page)["area"] == "FL" and _place(page) == "Florida" and answer.inner_text().startswith("Yes")
    place.click()
    page.keyboard.type("alaska")
    page.keyboard.press("Enter")
    _settled(page)
    page.wait_for_function("""() => { const { engine } = window.barrelMap ?? {}, at = engine?.get('areas')?.written?.find((w) => w.id.startsWith('AK ')); if (!at) return false;
        const { x, y } = engine.camera.screenOf(at.x, at.y, 0); return x > 0 && y > 0 && x < engine.camera.width && y < engine.camera.height; }""", timeout=45_000)
    assert _address(page)["r"] == "P5" and answer.inner_text().startswith("Not known")


def test_the_calendar_keeps_refiners_terminals_and_stations_apart(page, base):
    """Los Angeles: refiners on 1 March, everybody else on 1 April. New York: terminals on 1 May, stations on 1 June at the tighter limit."""
    for region, id_ in (("P5", "CA-los-angeles-and-imperial"), ("P1", "NY-new-york")):
        _open(page, base, f"?at=2027-07-15&r={region}&area={id_}")
        asked = next(a for a in _api(base, "/calendar", year=2027)["areas"] if a["id"] == id_)
        blocks = page.get_by_role("treegrid").get_by_role("row", selected=True).locator("[class*=_block_]")
        assert blocks.count() == len(asked["bars"])
        axis = page.get_by_role("treegrid").get_by_role("row", selected=True).locator("[class*=_lanes_]").bounding_box()
        tops = {}
        for i, bar in enumerate(asked["bars"]):
            block, first = blocks.nth(i), date.fromisoformat(bar["start"])
            tops.setdefault(bar["level"], round(block.bounding_box()["y"]))
            assert abs(block.bounding_box()["x"] - axis["x"] - axis["width"] * (first - date(2027, 1, 1)).days / 365) < 1.5, bar
            assert f"{first.day} {first:%b}" in block.get_attribute("data-tip") and bar["text"] in block.get_attribute("data-tip")
        assert len(set(tops.values())) == len(tops) == (3 if region == "P5" else 2), "every step of the chain has a lane of its own"


def _busy(broken: dict[str, bool]):
    """A server that is too busy to answer, for as long as the test says so."""
    return lambda route: route.fulfill(status=503, json={"error": "BARREL is busy."}) if broken["now"] else route.fallback()


def test_no_dead_ends(page, base):
    """Before the first rule on file, and when a request fails, the screen says why and offers a way on."""
    page.goto(f"{base}/specs?at=2009-08-31")
    page.get_by_text("The rules here start in 2015").wait_for()
    page.get_by_role("button", name="Show summer 2015").click()
    page.locator(SENTENCE).wait_for()
    assert _address(page)["at"] == "2015-07-15"
    # The answer for the blend, the choices of its form, and the grades have a request each. None of them may fail in silence.
    for request, view in (("compatibility", ""), ("options", ""), ("fragmentation", "&view=grades")):
        broken = {"now": True}
        page.route(f"**/api/specs/{request}**", _busy(broken))
        page.goto(f"{base}/specs?at=2027-07-15{view}")
        page.get_by_text("BARREL is busy.").first.wait_for(timeout=30_000)
        broken["now"] = False
        page.get_by_role("button", name="Try again").first.dispatch_event("click")          # the page also knocks by itself, and then the button goes
        page.get_by_text("BARREL is busy.").wait_for(state="detached", timeout=30_000)
        page.get_by_role("table", name="The answer, layer by layer").wait_for()
        page.get_by_role("treegrid").wait_for()
