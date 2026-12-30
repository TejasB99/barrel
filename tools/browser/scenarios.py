"""The scenario lab: an edit, a comparison, a reverse test, one scenario that says the same on every screen, and what is said when there is no answer."""

import json
import re
import time
from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

# One test makes requests fail on purpose.
ALLOW = ("Failed to load resource", "/api/scenario/run", "/api/scenario/options")
MINUS = "\u2212"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _api(base: str, path: str, body: dict | None = None) -> dict:
    ask = Request(f"{base}/api/scenario{path}", data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urlopen(ask) as answer:
        return json.load(answer)


def _template(base: str, id: str = "refinery-outage") -> dict:
    return next(t for t in _api(base, "/templates")["templates"] if t["id"] == id)["scenarios"][0]


def _of(rows: list[dict], region: str, product: str) -> dict:
    return next(r for r in rows if (r["region"], r["product"]) == (region, product))


def _text(value: float, unit: str = "MMbbl", sign: bool = False) -> str:
    """A figure as BARREL prints it. A browser rounds halves up."""
    size = abs(value)
    digits = {"MMbbl": 1 if size >= 9.995 else 2, "kb/d": 0 if size >= 99.95 else 1, "days": 1, "%": 1}[unit]
    text = f"{Decimal(repr(float(size))).quantize(Decimal(1).scaleb(-digits), ROUND_HALF_UP):,.{digits}f}"
    return (MINUS if value < 0 and text.strip("0.,") else "+" if sign and text.strip("0.,") else "") + text


def _address(page) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(page.url).query).items()}


def _settled(page) -> None:
    """The answer on screen belongs to the inputs, and it is complete."""
    page.wait_for_function("document.documentElement.dataset.busy === 'false' && !document.querySelector('[aria-busy=true]') && !document.querySelector('[data-panel] [class*=stale]')")


def _next(page, old: str, same: bool = False) -> None:
    """The headline belongs to the inputs again, and is another one than `old`, or `old` once more."""
    page.wait_for_function("([old, same]) => { const box = document.querySelector('[aria-live=polite]'); return box.ariaBusy !== 'true' && (box.querySelector('p').textContent === old) === same; }", arg=[old, same])


def _open(page, base, query: str = "") -> None:
    page.goto(f"{base}/scenarios{query}")
    _inputs(page).get_by_role("heading", name="What happens").wait_for()
    _headline(page).wait_for()
    _settled(page)


def _headline(page):
    return page.locator("[aria-live=polite] p").first


def _inputs(page):
    return page.get_by_role("region", name="Inputs of the scenario")


def _shock(page, name: str):
    """The line of a shock or a response. A click opens its form."""
    return _inputs(page).locator("li button[aria-expanded]", has_text=name).first


def _set(page, label: str, value: str) -> None:
    box = _inputs(page).get_by_label(label, exact=True)
    box.fill(value)
    box.press("Enter")


def _table(page, label: str) -> dict[str, list[str]]:
    """The cells of a table by the name in front of each line."""
    rows = page.get_by_role("grid", name=label).locator("tbody tr[data-row]")
    return {r.locator("[data-col='0']").inner_text().strip().split("\n")[-1]: [c.strip() for c in r.locator("[data-col]:not([data-col='0'])").all_inner_texts()] for r in rows.all()}


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------
def test_an_edit_brings_a_new_answer_and_can_be_taken_back(page, base):
    """The new answer is the server's, and the original stays as it was. The keyboard alone can do it all: Enter, the arrow keys, and Z."""
    _open(page, base, "?p=GASOLINE&r=P1")
    before, line = _headline(page).inner_text(), _shock(page, "Refinery outage")
    line.focus()
    page.keyboard.press("Enter")
    started = time.perf_counter()
    _set(page, "Crude capacity", "450")
    _next(page, before)
    seconds = time.perf_counter() - started
    asked = _template(base)
    asked["shocks"][0]["capacity_kbd"] = 450
    answer = _api(base, "/run?quick=true", asked)
    assert _headline(page).inner_text() == _of(answer["readings"], "P1", "GASOLINE")["headline"]
    assert seconds < 3, f"The new answer took {seconds:.1f} seconds"               # half a second on a laptop that does nothing else
    assert _address(page)["scenario"] == "draft.refinery-outage"
    _settled(page)
    assert _table(page, "Balance, East Coast gasoline")["Ending stocks"][3] == _text(_of(answer["cells"], "P1", "GASOLINE")["end_change"], sign=True)
    _inputs(page).get_by_role("button", name="go back to the original").click()
    _next(page, before, same=True)

    capacity = _inputs(page).get_by_label("Crude capacity", exact=True)
    capacity.focus()
    for _ in range(5):
        page.keyboard.press("ArrowUp")
    _next(page, before)
    assert capacity.input_value() == "350" and "350" in line.inner_text()
    line.focus()
    for _ in range(5):
        page.keyboard.press("z")
    _next(page, before, same=True)
    assert capacity.input_value() == "300"


def test_a_changed_scenario_stands_beside_its_original(page, base):
    """The two have different names, the table holds what each run gave, and a letter less asks for another scenario."""
    _open(page, base, "?p=GASOLINE&r=P1")
    _shock(page, "Refinery outage").click()
    _set(page, "Length", "28")
    _settled(page)
    _inputs(page).get_by_role("button", name="Compare", exact=True).click()
    cards = page.get_by_role("list", name="Compared scenarios").get_by_role("listitem")
    page.get_by_role("grid", name="Scenarios side by side").wait_for()
    _settled(page)
    names = [cards.nth(i).get_by_role("button").first.inner_text() for i in range(2)]
    assert names == ["Gulf Coast refinery outage", "Gulf Coast refinery outage, changed"], names
    short, long = _template(base), _template(base)
    long["shocks"][0]["days"] = 28
    gaps = [_of(_api(base, "/run?quick=true", x)["cells"], "P1", "GASOLINE")["gap"] for x in (short, long)]
    assert _table(page, "Scenarios side by side, East Coast gasoline")["Largest gap to baseline"][1:] == [_text(g, sign=True) for g in gaps]
    page.get_by_role("radio", name="Lost output").click()
    page.get_by_role("region", name="Barrels that refineries do not make").locator("svg, canvas").first.wait_for()
    cards.nth(1).get_by_role("button", name=re.compile("^Take out")).click()
    page.get_by_text("Add a second scenario").wait_for()


def test_the_answer_to_a_reverse_test_holds_when_it_runs_forwards(page, base):
    """The figure is the server's, a click opens it as a scenario, and stocks then fall to the level that was asked about."""
    page.goto(f"{base}/scenarios?view=reverse")
    page.get_by_role("region", name="Answer").wait_for()
    _settled(page)
    solved = _api(base, "/reverse", {"question": "loss", "region": "P1", "product": "DISTILLATE"})
    assert solved["answer"]["value"] > 0 and solved["equation"]["lines"][0]["numbers"] in page.get_by_role("region", name="Answer").inner_text()
    assert _text(solved["answer"]["value"], "kb/d") in page.get_by_role("region", name="Answer").inner_text()
    page.get_by_role("button", name="Open as a scenario").click()
    _headline(page).wait_for()
    _settled(page)
    assert _address(page)["scenario"].startswith("draft.reverse-loss")
    _shock(page, "Supply change").wait_for()
    _inputs(page).get_by_text("Your own list.").wait_for()                      # the answer holds if nobody responds, so BARREL suggests nothing
    level = _of(_api(base, "/run?quick=true", solved["scenario"])["cells"], "P1", "DISTILLATE")
    assert abs(level["gap_level"] - solved["deciding"]["target"]) < 0.05 and _text(level["gap_level"]) in _headline(page).inner_text()


def test_one_scenario_says_the_same_everywhere(page, base):
    """A saved scenario in the lab, the balance strip, the map's drawer and the workbook. A changed figure leads back to its assumption, which has one home."""
    name = f"Browser test {int(time.time())}"
    _open(page, base, "?scenario=receipts-cut")
    _shock(page, "Movement between regions").click()
    _set(page, "Size of the cut", "130")
    _settled(page)
    _inputs(page).get_by_role("button", name="Save", exact=True).click()
    page.get_by_label("Name", exact=True).last.fill(name)
    page.get_by_role("dialog").get_by_role("button", name="Save", exact=True).click()
    page.get_by_role("dialog").wait_for(state="hidden")
    _settled(page)
    saved = _address(page)["scenario"]
    assert re.fullmatch(r"[0-9a-f]{12}", saved)
    try:
        lab = {k: v[:4] for k, v in _table(page, "Balance, East Coast distillate").items()}                      # unit, baseline, scenario and change while the shock lasts
        page.get_by_role("checkbox", name="Show across the application").check()
        strip = page.locator("[role=region][aria-label=Balance]")                 # and not the panel of the same name
        strip.get_by_text(name).wait_for()
        assert lab["Ending stocks"][2] in strip.inner_text() and lab["Ending stocks"][3] in strip.inner_text() and lab["Total supply"][2] in strip.inner_text()

        page.goto(f"{base}/map?mode=scenario&scenario={saved}&drawer=scenario")
        page.get_by_role("grid", name="Baseline and scenario").wait_for(timeout=40_000)
        page.wait_for_function("!document.querySelector('[data-panel] [class*=stale]')")
        drawer = {k: v[:4] for k, v in _table(page, "Baseline and scenario").items()}
        assert drawer == {k: v for k, v in lab.items() if k in drawer} and len(drawer) > 8, f"{drawer} against {lab}"

        page.goto(f"{base}/balance?mode=scenario&scenario={saved}&vs=P3")
        page.get_by_role("columnheader", name="Scenario").first.wait_for()
        page.goto(f"{base}/balance?mode=scenario&scenario={saved}")
        header = page.locator("[role=treegrid] thead th[data-tip^='Scenario minus its baseline']")
        header.wait_for()
        last = int(header.get_attribute("data-col"))
        for line in ("Net domestic receipts", "Total supply", "Ending stocks", "Days of supply"):
            row = page.locator("tbody tr", has=page.get_by_text(line, exact=True)).first
            book = [row.locator(f"[data-col='{c}']").inner_text().strip() for c in (last - 2, last - 1, last)]
            assert book == lab[line][1:], f"{line}: {book} in the workbook, {lab[line][1:]} in the lab"

        page.locator("tbody tr", has=page.get_by_text("Net domestic receipts", exact=True)).first.locator(f"[data-col='{last}']").click()
        chosen = page.get_by_role("region", name="Selected assumption")
        chosen.wait_for()
        central = chosen.get_by_label(re.compile("^Central value"))
        assert "size" in chosen.inner_text().lower() and central.input_value() == "130"
        central.fill("90")
        central.press("Enter")
        page.wait_for_url(f"**scenario=draft.{saved}**")
        _settled(page)
        assert f"{MINUS}90" in _shock(page, "Movement between regions").inner_text(), "The shock on the left does not follow its assumption"
        chosen.get_by_role("button", name="Put back").click()
        _settled(page)
        assert central.input_value() == "130"
    finally:
        page.goto(f"{base}/scenarios?scenario={saved}")
        _inputs(page).get_by_role("button", name="Delete", exact=True).click()
        page.get_by_role("dialog").get_by_role("button", name="Delete", exact=True).click()
        page.get_by_role("dialog").wait_for(state="hidden")
    assert name not in json.dumps(_api(base, "/saved"))


def test_nothing_is_lost_by_one_click_too_many(page, base):
    """A copy that was thrown away comes back. A comparison and a reverse question wait where the reader left them for a scenario."""
    _open(page, base, "?p=GASOLINE&r=P1")
    before = _headline(page).inner_text()
    _shock(page, "Refinery outage").click()
    _set(page, "Crude capacity", "450")
    _next(page, before)
    changed = _headline(page).inner_text()
    _inputs(page).get_by_role("button", name="go back to the original").click()
    _next(page, before, same=True)
    page.get_by_role("status").get_by_role("button", name="Undo").click()
    _next(page, changed, same=True)
    assert _address(page)["scenario"] == "draft.refinery-outage"

    view = page.get_by_role("radiogroup", name="View")
    page.goto(f"{base}/scenarios?view=compare&ids=refinery-outage,receipts-cut,cold-snap")
    cards = page.get_by_role("list", name="Compared scenarios")
    cards.get_by_role("button", name="East Coast distillate receipts", exact=True).click()
    _shock(page, "Movement between regions").wait_for()
    view.get_by_role("radio", name="Compare", exact=True).click()
    assert _address(page)["ids"] == "refinery-outage,receipts-cut,cold-snap"

    page.goto(f"{base}/scenarios?view=reverse&q=supply&days=45")
    page.get_by_role("button", name="Open as a scenario").click()
    _shock(page, "Supply change").wait_for()
    view.get_by_role("radio", name="Reverse stress test").click()
    form = page.get_by_role("region", name="The question")
    form.get_by_role("radio", name="Extra supply").wait_for()
    assert form.get_by_role("radio", name="Extra supply").get_attribute("aria-checked") == "true" and form.get_by_label("Length", exact=True).input_value() == "45"


def test_without_an_answer_the_screen_says_why_and_what_to_do(page, base):
    """A run that fails can be tried again, and so can the list of inputs. New England has no balance of its own, and one press leads to the East Coast."""
    broken = {"now": True}
    page.route("**/api/scenario/run**", lambda route: route.fulfill(status=500, content_type="application/json", body='{"error": "Something went wrong."}') if broken["now"] else route.continue_())
    page.goto(f"{base}/scenarios?p=GASOLINE&r=P1")
    again = page.get_by_role("button", name="Try again")
    again.wait_for(timeout=30_000)
    broken["now"] = False
    again.click()
    _headline(page).wait_for()
    assert "East Coast gasoline" in _headline(page).inner_text()

    broken["now"] = True
    page.route("**/api/scenario/options**", lambda route: route.fulfill(status=500, content_type="application/json", body='{"error": "Something went wrong."}') if broken["now"] else route.continue_())
    page.goto(f"{base}/scenarios?p=GASOLINE&r=P3")
    _inputs(page).get_by_text("The inputs could not be loaded").wait_for(timeout=30_000)
    broken["now"] = False
    _inputs(page).get_by_role("button", name="Try again").click()
    _inputs(page).get_by_role("heading", name="What happens").wait_for()

    page.goto(f"{base}/scenarios?r=P1A")
    page.get_by_text("Scenarios work on whole regions").first.wait_for()
    page.get_by_role("region", name="Scenarios").get_by_role("button", name="Show East Coast").first.click()
    page.get_by_role("region", name="Stocks, East Coast distillate").locator("svg, canvas").first.wait_for()
