"""The flows screen: one corridor chosen in every panel, a diagram that adds up to the last barrel, and no dead ends."""

import json
import math
import re
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import urlopen

# Before EIA's first figure, which is for January 1986.
EARLY = "1980-06-30"
# Four tests make something fail on purpose.
ALLOW = ("Failed to load resource", "/api/flows/trade", f"at={EARLY}", "broken on purpose", "one of your React components")
MINUS = "\u2212"


def _address(page) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(page.url).query).items()}


def _api(base: str, path: str, **query) -> dict:
    with urlopen(f"{base}/api{path}?{urlencode(query)}") as answer:
        return json.load(answer)


def _panel(page, title: str):
    return page.locator(f"section[data-panel][aria-label='{title}']")


def _settled(page):
    """Every panel shows the answer to the present question."""
    page.wait_for_function("!document.querySelector('[data-panel] [class*=stale], [data-panel] [class*=skeleton]') && document.querySelectorAll('[data-panel] svg').length > 3")
    page.wait_for_timeout(300)


def _open(page, base, query=""):
    page.goto(f"{base}/flows{query}")
    _panel(page, "Who supplies whom").locator("tbody tr").nth(6).wait_for()
    _settled(page)


def _kbd(value, sign=False) -> str:
    """A volume as BARREL prints it: no decimals from 100 kb/d up, one below."""
    if value is None:
        return "n/r"
    digits = 0 if abs(value) >= 99.95 else 1
    text = f"{math.floor(abs(value) * 10**digits + 0.5 + 1e-9) / 10**digits:,.{digits}f}"
    some = bool(text.strip("0.,"))
    return "<0.1" if value > 0 and not some and not sign else (MINUS if value < 0 and some else "+" if sign and some else "") + text


def _percent(row, name) -> str:
    """A share with one decimal. Blank where there can be none: receipts from other regions for the whole country, and cover without demand."""
    value = row[name]
    none = value is None and (name == "receipts_share" and row["region"] == "US" or name == "production_cover" and row["demand"] <= 0)
    return "" if none else "n/r" if value is None else f"{math.floor(value * 10 + 0.5 + 1e-9) / 10:.1f}"


def _cells(row) -> list[str]:
    return [c.strip() for c in row.locator("td").all_inner_texts()]


def _beside(page, name: str) -> list[str]:
    """What the diagram prints on one line with a place: its volume and, if it has one, its share."""
    return page.get_by_role("listbox").evaluate("""(box, name) => {
      const texts = [...box.querySelectorAll('svg text')].map((t) => { const r = t.getBoundingClientRect(); return { text: t.textContent.trim(), left: r.left, middle: r.top + r.height / 2 }; }).filter((t) => t.text);
      const at = texts.filter((t) => t.text === name).sort((a, b) => a.left - b.left)[0];
      return texts.filter((t) => Math.abs(t.middle - at.middle) < 4 && t.left > at.left && t.left < at.left + 220).sort((a, b) => a.left - b.left).map((t) => t.text);
    }""", name)


def _chosen_flow(page) -> str:
    """The flow that the diagram marks, in words."""
    return page.get_by_role("listbox").locator("[role=option][aria-selected=true]").first.text_content()


def _chosen_cell(page) -> tuple[str, str]:
    """Row and figure of the marked cell in the table of corridors."""
    cell = _panel(page, "Who supplies whom").locator("td[aria-selected=true]")
    return cell.locator("xpath=..").locator("th").inner_text().strip(), cell.inner_text().strip()


def test_figures_are_the_ones_the_server_sent(page, base):
    """Diagram, table of corridors, corridor, dependence and trade. What enters the diagram leaves it, to the last barrel."""
    for query, product, region, name in (("?dependence=regions", "DISTILLATE", "P1", "East Coast"), ("?p=CRUDE&r=P3&corridor=P2>P3&dependence=regions", "CRUDE", "P3", "Gulf Coast")):
        _open(page, base, query)
        net, supply = _api(base, "/flows/network", product=product), _api(base, "/flows/sankey", product=product, region=region)
        diagram = page.get_by_role("listbox")
        printed, into = set(diagram.locator("svg text").all_text_contents()), sum(x["volume"]["value"] for x in supply["links"] if x["target"] == region)
        for link in supply["links"]:
            if link["volume"]["value"] > 0.02 * into:
                assert any(_kbd(link["volume"]["value"]) in t for t in printed), (link["name"], link["volume"]["value"], printed)
        a, b, gap = re.search(r"In ([\d,]+), out ([\d,]+) b/d, difference ([\d,]+)", page.get_by_text("b/d, difference").inner_text()).groups()
        assert a == b == f"{round(into * 1000):,}" and gap == "0"

        edges, rows = {e["id"]: e["volume"]["value"] for e in net["edges"]}, _panel(page, "Who supplies whom").locator("tbody tr")
        for i in range(5):
            shown = _cells(rows.nth(i))
            for j in range(5):
                known = f"P{i + 1}>P{j + 1}"
                assert shown[j] == (_kbd(edges[known]) if known in edges else "" if i == j else "n/r"), known

        a, b = ("P3", "P1") if region == "P1" else ("P2", "P3")
        corridor = _api(base, "/flows/corridor", product=product, origin=a, destination=b)
        modes = _panel(page, f"{corridor['origin_name']} to {corridor['destination_name']}").locator("tbody tr")
        for i, m in enumerate(corridor["modes"]):
            shown = _cells(modes.nth(i))
            assert shown[0] == _kbd(m["volume"]["value"]) and _kbd(m["volume"]["yoy"], sign=True) in shown and _kbd(m["high"]["value"]) in shown, m["name"]

        regions = _api(base, "/flows/dependency", product=product, region=region)["regions"]
        table = _panel(page, f"Supply dependence, {name}").locator("tbody tr")
        for i, r in enumerate(regions):
            assert _cells(table.nth(i))[:4] == [_percent(r, k) for k in ("production_share", "receipts_share", "imports_share", "production_cover")], r["name"]


def test_one_choice_is_chosen_everywhere(page, base):
    """A cell of the table, a row of the trade table and a flow of the diagram all choose the same thing."""
    _open(page, base)
    table = _panel(page, "Who supplies whom").locator("tbody tr")
    table.nth(1).locator("td").nth(0).click()                                          # Midwest to East Coast
    _panel(page, "Midwest to East Coast").wait_for()
    _settled(page)
    assert _address(page)["corridor"] == "P2>P1"
    assert _chosen_flow(page).startswith("Midwest to East Coast") and _chosen_cell(page)[0] == "Midwest"

    table.nth(1).locator("td").nth(2).click()                                          # Midwest to Gulf Coast is not in this diagram
    _panel(page, "Midwest to Gulf Coast").wait_for()
    _settled(page)
    assert _address(page)["view"] == "us" and _chosen_flow(page).startswith("Midwest to Gulf Coast")

    page.get_by_role("tab", name="Trade with other countries").click()
    page.get_by_role("radio", name="Imports").click()
    trade = page.locator("section[data-panel]", has=page.get_by_role("treegrid", name="Imports by origin"))
    trade.locator("tbody tr", has_text="Eastern Canada").first.locator("th").click()
    _panel(page, "Eastern Canada to East Coast").wait_for()
    _settled(page)
    assert _address(page)["corridor"] == "TR:Eastern Canada>P1" and _chosen_flow(page).startswith("Eastern Canada to East Coast")
    assert trade.locator("tr[aria-selected=true] th").inner_text().strip() == "Eastern Canada"
    page.get_by_role("tab", name="Between regions").click()
    volume = next(e["volume"]["value"] for e in _api(base, "/flows/network", product="DISTILLATE")["edges"] if e["id"] == "TR:Eastern Canada>P1")
    row, figure = _chosen_cell(page)
    assert (row == "Eastern Canada" and figure == _kbd(volume)) or row == "Imports"

    page.go_back()
    page.wait_for_function("!location.search.includes('Eastern')")


def test_a_movement_on_the_map_chooses_its_corridor(page, base):
    """The map names a movement by its corridor and its transport, "P3>P1:pipeline". The colon in "P3>TR:Mexico" is no transport."""
    page.goto(f"{base}/flows?r=P3&view=map")
    page.get_by_role("button", name="In view").click(timeout=60_000)
    listed = page.get_by_role("complementary", name="In view")
    for name, corridor in (("Gulf Coast to Mexico", "P3>TR:Mexico"), ("Gulf Coast to East Coast", "P3>P1")):
        listed.get_by_role("button", name=re.compile(f"^{name}")).first.click()
        _panel(page, name).wait_for()
        assert _address(page)["corridor"] == corridor


def test_reported_figures_say_so_in_the_other_modes(page, base):
    """The balance strip above follows the mode. The movements are always EIA's."""
    for mode in ("forecast", "scenario"):
        page.goto(f"{base}/flows?mode={mode}")
        page.get_by_text(f"Reported figures, not the {mode}.").wait_for()


def test_one_corridor_has_one_share(page, base):
    """Crude on the East Coast has stock draws and transfers. They are not supply, so they change no share: beside the name, in the tooltip, in the sentence and in the corridor panel."""
    _open(page, base, "?p=CRUDE&r=P1&corridor=P3>P1")
    links = {x["edge"] or x["source"]: x for x in _api(base, "/flows/sankey", product="CRUDE", region="P1")["links"] if x["target"] == "P1"}
    link, share = links["P3>P1"], links["P3>P1"]["share"]
    assert _beside(page, "Gulf Coast") == [_kbd(link["volume"]["value"]), f"{share:.1f}%"]
    assert _beside(page, "Stock draw") == [_kbd(links["in:stock_change"]["volume"]["value"])] and len(_beside(page, "Transfers to crude")) == 1
    _panel(page, "Gulf Coast to East Coast").get_by_text(f"It was {round(share)}% of East Coast supply.").wait_for()
    flow = page.get_by_role("listbox").locator("svg path[stroke='#E0A33A' i]").first.bounding_box()         # the chosen flow has an amber edge
    page.mouse.move(flow["x"] + flow["width"] / 2, flow["y"] + flow["height"] / 2)
    tip = page.locator(".tip", has_text="Gulf Coast to East Coast")
    tip.wait_for()
    assert f"Share of East Coast supply{share:.1f}%" in tip.inner_text().replace("\t", "").replace("\n", ""), tip.inner_text()


def test_headings_stand_over_their_columns(page, base):
    """The national diagram of crude has four columns, and five when a country is chosen."""
    for query, count in (("?p=CRUDE&r=P3&view=us", 4), ("?p=CRUDE&r=US&corridor=CAN>US&tab=trade", 5)):
        page.goto(f"{base}/flows{query}")
        page.get_by_text("b/d, difference 0").wait_for()
        page.get_by_text("Region it went to").wait_for()
        page.wait_for_timeout(600)
        far = page.evaluate("""() => {
          const box = document.querySelector('[role=listbox]'), middle = (e) => { const r = e.getBoundingClientRect(); return r.left + r.width / 2; };
          const bars = [...box.querySelectorAll('svg path')].map((e) => e.getBoundingClientRect()).filter((r) => r.width > 6 && r.width < 10 && r.height > 1).map((r) => r.left + r.width / 2), columns = [...new Set(bars.map(Math.round))];
          return { columns: columns.length, off: ['Supply of the region', 'Region it went to'].map((t) => { const at = middle([...box.querySelectorAll('span')].find((e) => e.textContent === t)); return Math.min(...columns.map((c) => Math.abs(c - at))); }) };
        }""")
        assert far["columns"] == count and max(far["off"]) < 3, (query, far)


def test_a_transport_that_nobody_reports_is_said_in_one_line(page, base):
    """EIA has no rail for distillate. The table does not fill with n/r, and one press brings the others back."""
    _open(page, base)
    table = _panel(page, "Who supplies whom")
    table.get_by_role("radio", name="Rail").click()
    table.get_by_text("No rail movements").wait_for()
    assert table.get_by_text("n/r").count() == 0
    table.get_by_role("button", name="Show all transport").click()
    table.get_by_role("radio", name="Pipeline").click()
    table.get_by_text("Distillate, by pipeline").wait_for()
    _settled(page)
    assert [t.split()[0] for t in table.locator("thead tr").last.locator("th").all_inner_texts()][-1] == "Shipments"       # EIA does not split exports by transport


def test_the_keyboard_reaches_every_flow(page, base):
    """Arrow keys walk along the diagram, Enter chooses. In the table they walk from cell to cell."""
    _open(page, base)
    diagram = page.get_by_role("listbox")
    diagram.focus()
    page.keyboard.press("End")
    last = diagram.locator("[role=option]").last.text_content()
    assert diagram.get_attribute("aria-activedescendant") == diagram.locator("[role=option]").last.get_attribute("id")
    status = _panel(page, "Distillate supply and use, East Coast").locator("[class*=status]", has_text=last)
    status.wait_for()
    assert status.bounding_box()["y"] >= diagram.bounding_box()["y"] + diagram.bounding_box()["height"] - 1       # it covers no name in the diagram
    page.keyboard.press("Home")
    first, moves = diagram.locator("[role=option]").all_text_contents(), 0
    while not first[moves].startswith("Midwest to"):
        page.keyboard.press("ArrowDown")
        moves += 1
    page.keyboard.press("Enter")
    _panel(page, "Midwest to East Coast").wait_for()
    page.keyboard.press("Escape")
    assert diagram.get_attribute("aria-activedescendant") is None

    _panel(page, "Who supplies whom").get_by_role("treegrid").focus()
    for key in ("Control+Home", "ArrowDown", "ArrowDown", "ArrowRight", "ArrowRight", "Enter"):
        page.keyboard.press(key)
    _panel(page, "Gulf Coast to Midwest").wait_for()


def test_there_is_always_a_way_on(page, base):
    """A product that cannot be split, a product without movements, a part of a region, and a date before the first figure."""
    main = page.get_by_role("main")                                                    # the bar at the top has buttons with the same names
    page.goto(f"{base}/flows?p=GASOLINE_FIN&r=P3")
    page.get_by_text("b/d, difference 0").wait_for()                                   # the movements still add up
    _panel(page, "Finished gasoline movements, Gulf Coast").get_by_role("button", name="Show gasoline").click()
    page.wait_for_url("**p=GASOLINE&**")
    _panel(page, "Gasoline supply and use, Gulf Coast").wait_for()

    page.goto(f"{base}/flows?p=GASOLINE_RFG&r=P1")
    main.get_by_text("There are no flows for reformulated motor gasoline").wait_for()
    main.get_by_role("button", name="Show finished gasoline").click()
    _panel(page, "Finished gasoline movements, East Coast").wait_for()

    page.goto(f"{base}/flows?r=P1B")
    main.get_by_role("button", name="Show East Coast").click()
    _panel(page, "Distillate supply and use, East Coast").wait_for()

    page.goto(f"{base}/flows?at={EARLY}")
    main.get_by_text("There are no flows for this month").wait_for()
    main.get_by_role("button", name="Show the latest month").click()
    page.wait_for_function("!location.search.includes('at=')")
    _panel(page, "Distillate supply and use, East Coast").wait_for()


def test_a_failed_request_can_be_tried_again(page, base):
    """A fault on the server is said in one panel, the others go on, and one press repairs it."""
    broken = {"now": True}
    page.route("**/api/flows/trade**", lambda route: route.fulfill(status=500, content_type="application/json", body='{"detail": "Something went wrong."}') if broken["now"] else route.continue_())
    page.goto(f"{base}/flows?tab=trade")
    again = page.get_by_role("button", name="Try again")
    again.wait_for(timeout=30_000)
    assert again.count() == 1
    page.get_by_text("b/d, difference 0").wait_for()
    broken["now"] = False
    again.click()
    page.get_by_role("treegrid", name="by origin").wait_for()


def test_a_lost_connection_never_draws_another_diagram(page, base):
    """Movements alone are a view of their own, for products whose supply cannot be split. They do not stand in for figures that did not arrive."""
    broken = {"now": True}
    page.route("**/api/flows/sankey**", lambda route: route.abort() if broken["now"] else route.continue_())
    page.goto(f"{base}/flows")
    lead = _panel(page, "Distillate supply and use, East Coast")
    lead.get_by_text("This could not be loaded").wait_for(timeout=30_000)
    assert page.get_by_text("b/d, difference").count() == 0
    broken["now"] = False
    lead.get_by_role("button", name="Try again").click()
    lead.get_by_text("b/d, difference 0").wait_for()

    # The movements of the next product do not arrive. No panel keeps the name or the figures of the last one.
    page.route("**/api/flows/network**", lambda route: route.abort())
    page.evaluate("() => { history.pushState(null, '', '/flows?p=JET'); dispatchEvent(new PopStateEvent('popstate')); }")
    _panel(page, "Corridor").get_by_text("This could not be loaded").wait_for(timeout=30_000)
    assert "Distillate" not in page.locator("section[data-panel]").nth(1).inner_text()


def test_a_broken_map_leaves_the_rest_of_the_screen(page, base):
    """The map is the largest part of BARREL. When it fails, the tables stay, and so does the way back to the diagram."""
    page.route("**/map/MapStage.tsx*", lambda route: route.fulfill(content_type="text/javascript", body="export function MapStage() { throw new Error('broken on purpose'); }"))
    page.goto(f"{base}/flows?view=map")
    page.get_by_text("The map could not be shown").wait_for()
    _panel(page, "Who supplies whom").locator("tbody tr").nth(6).wait_for()
    page.get_by_role("radio", name="East Coast").click()
    _panel(page, "Distillate supply and use, East Coast").get_by_text("b/d, difference 0").wait_for()
