"""The refineries screen: a stopped unit, a list that counts what it shows, a margin that follows a price, and a request that fails."""

import json
import re
from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen

# One test makes the model fail on purpose.
ALLOW = ("Failed to load resource", "/api/refining/run")
MINUS = "\u2212"
PRODUCTS = 'table[aria-label="Products in the usual run and now"]'
LIST = 'table[aria-label^="Refineries"]'


def _address(page) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(page.url).query).items()}


def _ask(base: str, path: str, body: dict | None = None, **query) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    with urlopen(Request(f"{base}/api{path}?{urlencode(query, doseq=True)}", data=data, headers={"content-type": "application/json"})) as answer:
        return json.load(answer)


def _settled(page):
    """No request is running, and the picture and the address have followed the last change."""
    page.wait_for_function("document.documentElement.dataset.busy === 'false'")
    page.wait_for_timeout(450)
    page.wait_for_function("document.documentElement.dataset.busy === 'false'")


def _text(value: float, digits: int | None = None, sign: bool = False) -> str:
    """A figure as BARREL prints volumes: one decimal below 100, otherwise none. A browser rounds halves up."""
    digits = digits if digits is not None else 0 if abs(value) >= 99.95 else 1
    text = f"{Decimal(repr(abs(value))).quantize(Decimal(1).scaleb(-digits), ROUND_HALF_UP):,.{digits}f}"
    return (MINUS if value < 0 and text.strip("0.,") else "+" if sign and text.strip("0.,") else "") + text


def _cells(page, table: str, line: str) -> list[str]:
    return [t.strip() for t in page.locator(f"{table} tr", has_text=line).first.locator("td").all_inner_texts()]


def _reach(page, name: str) -> float:
    """Where a pipe of the diagram ends, in pixels from the top."""
    return page.evaluate("(k) => { const p = document.querySelector(`[data-key=\"${k}\"] path:nth-child(4)`), l = p.getTotalLength(); return p.getPointAtLength(l).y; }", name)


def test_a_unit_that_stops_changes_the_picture_and_the_table_and_the_balance_still_closes(page, base):
    """Everything by keyboard: walk to the cat cracker, stop it, read the loss, and start it again."""
    page.goto(f"{base}/refineries?tab=process&r=P3")
    page.locator('[data-key="box/CDU"]').focus()
    for _ in range(5):
        page.keyboard.press("ArrowRight")
    assert page.evaluate("document.activeElement.dataset.key") == "box/FCC"
    gasoline = page.locator('[data-key="pipe/FCC>GASOLINE"] path').nth(3)
    assert float(gasoline.get_attribute("stroke-width")) > 2
    page.keyboard.press("Space")
    _settled(page)
    assert _address(page)["run"] == "on.FCC-0" and float(gasoline.get_attribute("stroke-width")) == 0
    out = _ask(base, "/refining/run", {"region": "P3", "running_pct": {"FCC": 0}})
    for p in out["products"]:
        cells = _cells(page, PRODUCTS, "LPG" if p["id"] == "LPG" else p["name"])
        assert _text(p["base_kbd"]) in cells and _text(p["kbd"]) in cells, (p["name"], cells, p["base_kbd"], p["kbd"])
        assert _text(p["change_kbd"], sign=True) in cells, (p["name"], cells, p["change_kbd"])
    assert out["balance"]["closes"] and page.get_by_text(re.compile(r"^Difference\s*0(\.0)?$")).is_visible()
    # Pipes end in the row of their product, whatever happens above them.
    row = page.locator(f"{PRODUCTS} tr", has_text="Gasoline").first.bounding_box()
    top = page.locator("svg[aria-label^='Flow through']").bounding_box()["y"]
    assert abs(top + _reach(page, "pipe/REFORMER>GASOLINE") - (row["y"] + row["height"] / 2)) < row["height"] / 2
    page.keyboard.press("Space")
    _settled(page)
    assert "run" not in _address(page) and page.get_by_text("This is the usual run").is_visible()


def test_the_list_counts_what_it_shows_and_opens_a_plant_in_the_model(page, base):
    """Two units and a region: the total, the rows and the question to the server agree. The panel leads to the model of that plant."""
    page.goto(f"{base}/refineries?r=P2&unit=COKER.HCU")
    page.locator(LIST).wait_for()
    _settled(page)
    found = _ask(base, "/refineries", padd="P2", unit=["COKER", "HCU"])
    assert 0 < found["total"]["count"] < 20 and page.locator(f"{LIST} tbody tr").count() == len(found["refineries"])
    assert page.get_by_text(found["total"]["text"]).is_visible()
    page.get_by_role("button", name="Do not ask for a coker").click()
    page.get_by_role("group", name="Filters").get_by_role("combobox", name=re.compile("^Region")).click()
    page.get_by_role("option", name=re.compile("^West Coast")).click()
    _settled(page)
    assert _address(page)["r"] == "P5" and _address(page)["unit"] == "HCU"
    plant = max(_ask(base, "/refineries", padd="P5", unit=["HCU"])["refineries"], key=lambda r: r["capacity_kbd"])
    page.locator(f"{LIST} tbody tr", has_text=plant["name"]).click()
    panel = page.get_by_role("complementary", name="Refinery")
    panel.get_by_text(_ask(base, f"/refineries/{plant['id']}")["status"]["label"], exact=True).first.wait_for()
    panel.get_by_role("button", name="Open in process model").click()
    page.locator('[data-key="box/HCU"]').wait_for()
    _settled(page)
    now = _address(page)
    assert (now["tab"], now["plant"]) == ("process", plant["id"]) and "refinery" not in now and panel.count() == 0


def test_a_name_from_another_region_is_one_click_away(page, base):
    """A reader on the East Coast looks for a plant in Texas. The screen names the plants that fit elsewhere, shows them on a click, and cuts no column at the edge of the table."""
    page.goto(f"{base}/refineries?r=P1")
    found = _ask(base, "/refineries", q="corpus")["refineries"]
    assert len(found) > 1 and all(r["padd"] == "P3" for r in found)
    page.get_by_role("searchbox", name="Find a refinery").fill("corpus")
    page.get_by_role("button", name=f"Show all {len(found)}").click()
    _settled(page)
    assert _address(page)["r"] == "US" and page.locator(f"{LIST} tbody tr").count() == len(found)
    whole, seen = page.evaluate("(q) => { const box = document.querySelector(q).parentElement; return [box.scrollWidth, box.clientWidth]; }", LIST)
    assert whole <= seen + 1, (whole, seen)


def test_units_that_stop_one_after_the_other_leave_one_run_on_screen(page, base):
    """Three quick clicks. The panels under the picture end with the same run as the picture, and are dimmed until they do."""
    page.goto(f"{base}/refineries?tab=process&r=P3&p=DISTILLATE")
    page.locator(PRODUCTS).wait_for()
    _settled(page)
    for unit in ("COKER", "HCU", "HDT_DIESEL"):
        page.locator(f'[data-key="box/{unit}"] [data-part=switch]').click()
    _settled(page)
    page.wait_for_function("""() => { const box = document.querySelector('table[aria-label^="Streams"]').closest('[class*=grid]'); return getComputedStyle(box).opacity === '1'; }""")
    out = _ask(base, "/refining/run", {"region": "P3", "running_pct": {"COKER": 0, "HCU": 0, "HDT_DIESEL": 0}})
    diesel = next(p for p in out["products"] if p["id"] == "DISTILLATE")
    assert page.get_by_text(f"The change of {_text(diesel['change_kbd'], sign=True)} kb/d comes from").is_visible()
    assert _text(diesel["change_kbd"], sign=True) in _cells(page, PRODUCTS, diesel["name"])


def test_a_price_of_ones_own_moves_the_margin_by_its_yield(page, base):
    """Ten dollars more for gasoline are worth ten times its yield, and one button brings every usual figure back."""
    page.goto(f"{base}/refineries?tab=economics&r=P3")
    price = page.get_by_role("textbox", name=re.compile("^Price of gasoline, ")).first
    price.wait_for()
    _settled(page)
    usual = _ask(base, "/refining/economics", {"region": "P3"})
    gasoline, cash = next(p for p in usual["products"] if p["id"] == "GASOLINE"), next(x for x in usual["lines"] if x["id"] == "cash_margin")
    sheet = 'table[aria-label^="Margin of"]'
    assert _text(cash["now"], 2) in _cells(page, sheet, cash["name"])
    price.fill(str(round(gasoline["price"] + 10, 2)))
    page.keyboard.press("Enter")
    _settled(page)
    cells = _cells(page, sheet, cash["name"])
    shown = next(float(c.replace(",", "").replace(MINUS, "-")) for c in cells if re.fullmatch(rf"{MINUS}?[\d,]+\.\d\d", c))
    assert abs(shown - cash["now"] - gasoline["pct_of_crude"] / 10) < 0.03, (shown, cash["now"], gasoline["pct_of_crude"])
    page.get_by_role("button", name="Undo your figure").click()
    _settled(page)
    assert "money" not in _address(page) and _text(cash["now"], 2) in _cells(page, sheet, cash["name"])


def test_a_model_that_does_not_answer_says_so_and_can_be_asked_again(page, base):
    """The controls stay, the message says what failed, and one press brings the picture."""
    page.route("**/api/refining/run*", lambda route: route.fulfill(status=503, content_type="application/json", body='{"error": "The server is busy."}'))
    page.goto(f"{base}/refineries?tab=process&r=P5")
    again = page.get_by_role("button", name="Try again").first
    again.wait_for()
    assert page.get_by_role("tab", name="Economics").is_visible() and page.locator(PRODUCTS).count() == 0
    page.unroute("**/api/refining/run*")
    again.click()
    page.locator(PRODUCTS).wait_for()
    _settled(page)
    p = next(x for x in _ask(base, "/refining/run", {"region": "P5"})["products"] if x["id"] == "JET")
    assert _text(p["kbd"]) in _cells(page, PRODUCTS, p["name"])
