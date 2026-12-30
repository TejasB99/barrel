"""The marginal barrel: every change gives a new ranking, no origin without a price is ever ranked, and the network shows what the server worked out."""

import csv
import io
import json
import math
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen

# One test enters a limit below a minimum on purpose: the server refuses it and says why. Another one breaks the connection.
ALLOW = ("422", "ERR_FAILED")
MINUS = "\u2212"
COLONIAL = "P3-P1-PIPE-COLONIAL-HOUSTON-LINDEN"
PIPE = "P3>P1:pipeline"


def _post(base: str, path: str, body: dict) -> dict:
    with urlopen(Request(f"{base}/api{path}", json.dumps(body).encode(), {"Content-Type": "application/json"})) as answer:
        return json.load(answer)


def _address(page) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(page.url).query).items()}


def _fixed(value: float, digits: int, sign: bool = False) -> str:
    """A figure as BARREL prints it, rounded half up and with a true minus sign."""
    text = f"{math.floor(abs(value) * 10**digits + 0.5 + 1e-9) / 10**digits:,.{digits}f}"
    some = bool(text.strip("0.,"))
    return (MINUS if value < 0 and some else "+" if sign and some else "") + text


def _kbd(value, sign: bool = False) -> str:
    return "n/r" if value is None else _fixed(value, 0 if abs(value) >= 99.95 else 1, sign)


def _open(page, base, **query):
    page.goto(f"{base}/marginal?{urlencode(query)}")
    page.locator("[aria-label='Costs from Houston, TX'], [aria-label^='Actual movements']").first.wait_for()
    _rest(page)


def _open_place(page, base, town: str, **query):
    page.goto(f"{base}/marginal?{urlencode(query)}")
    page.locator(f"table[aria-label^='{RANKING}'][aria-label$='to {town}']").wait_for()
    _rest(page)


def _rest(page):
    page.wait_for_function("document.documentElement.dataset.busy === 'false' && !document.querySelector('[data-panel] [class*=stale]')")


#: Rank, origin and landed cost of each row, as the reader sees them.
ROWS = """(label) => [...document.querySelectorAll(`table[aria-label^="${label}"] tbody tr[data-row]`)].map((tr) =>
  [tr.querySelector('[class*=rank]')?.textContent ?? '', tr.querySelector('[class*=source]')?.textContent ?? '', tr.querySelector('[data-col="1"]')?.textContent.trim() ?? ''])"""
RANKING, WAITING = "Options with a price", "Origins without a public price"


def _ranks(page, base, **ask) -> dict:
    """The ranking shows the server's answer to this question, row for row. The answer comes back."""
    answer = _post(base, "/marginal/run", {"destination": "new_york_harbor", "grade": "ULSD", **ask})
    want = [[str(o["rank"] or ""), o["source"], _fixed(o["landed"]["value"], 2)] for o in answer["options"]]
    try:
        page.wait_for_function(f"([label, want]) => JSON.stringify(({ROWS})(label)) === want", arg=[RANKING, json.dumps(want, ensure_ascii=False, separators=(",", ":"))])
    except Exception:
        raise AssertionError(f"{ask}: the screen shows {page.evaluate(ROWS, RANKING)} and the server says {want}") from None
    return answer


def _enter(page, label: str, text: str):
    box = page.get_by_label(label, exact=True)
    box.fill(text)
    box.press("Enter")


def test_every_change_of_the_question_updates_the_ranking(page, base):
    """Transport modes, volume, price, cost, travel days, wait and room: each one goes to the server and comes back as a new table."""
    _open(page, base)
    first = _ranks(page, base)["options"][0]
    assert first["id"] == COLONIAL and page.get_by_text("n/r", exact=True).count() == 0

    page.get_by_role("checkbox", name="Pipeline").uncheck()
    best = _ranks(page, base, modes=["marine", "rail", "truck"])["options"][0]
    assert best["mode"] == "marine" and "pipeline" not in _address(page)["by"]
    page.get_by_role("checkbox", name="Pipeline").check()
    _ranks(page, base)

    _enter(page, "Volume, thousand barrels", "12000")
    supply = _ranks(page, base, volume_kb=12000)["supply"]
    assert len(supply["steps"]) > 1
    page.get_by_role("columnheader", name="Used").wait_for()
    lead = page.locator("[class*=answer] [class*=lead]").first.inner_text()                      # one option is not enough, so the next barrel is the last one used
    assert lead.startswith(_fixed(supply["marginal_cost"]["value"], 2)) and "the marginal barrel" in lead and f"average {_fixed(supply['average_cost']['value'], 2)}" in lead
    _enter(page, "Volume, thousand barrels", "")                                        # an empty box brings the usual volume back
    _ranks(page, base)

    _enter(page, "Your price in Rotterdam, Netherlands, $/bbl", "110")
    price = [{"place": "rotterdam", "value": 110}]
    assert _ranks(page, base, prices=price)["options"][0]["source_id"] == "rotterdam"
    page.locator(f"table[aria-label^='{RANKING}'] tbody tr").first.get_by_text("your price").wait_for()

    page.locator(f"table[aria-label^='{RANKING}'] tbody tr", has_text="Colonial").locator("th").click()
    page.locator("[aria-label='Costs from Houston, TX']").wait_for()
    edits, edit = [], lambda line, value: edits.append({"option": COLONIAL, "line": line, "value": value}) or edits
    _enter(page, "Pipeline tariff, $/bbl", "9")
    _ranks(page, base, prices=price, edits=edit("transport", 9))
    _enter(page, "Volume you can get on this route, thousand barrels", "50")
    _ranks(page, base, prices=price, edits=edit("available_kb", 50))
    _enter(page, "Wait to load, days, for every pipeline", "6")
    _ranks(page, base, prices=price, edits=edits, waits=[{"mode": "pipeline", "days": 6}])
    _enter(page, "Travel time, days", "40")
    late = _ranks(page, base, prices=price, edits=edit("transit_days", 40), waits=[{"mode": "pipeline", "days": 6}])
    assert next(o for o in late["options"] if o["id"] == COLONIAL)["rank"] is None

    page.reload()                                                                        # the whole question lives in the address
    page.locator("[aria-label='Costs from Houston, TX']").wait_for()
    _ranks(page, base, prices=price, edits=edits, waits=[{"mode": "pipeline", "days": 6}])
    page.get_by_role("button", name="Start again").click()
    _ranks(page, base)
    assert not {"own", "cost", "wait", "by", "kb"} & set(_address(page))


def test_an_origin_without_a_public_price_is_not_ranked(page, base):
    """It waits in its own table and is a dotted line on the map, until the reader accepts the example. Then the ranking says so."""
    _open(page, base)
    waiting = [r for r in page.evaluate(ROWS, WAITING)]
    assert len(waiting) > 5 and all(rank == "" for rank, *_ in waiting)
    states = "() => window.barrelMap.inputs.get('routes').map((r) => [r.from.id, r.state])"
    page.wait_for_function("() => window.barrelMap?.inputs?.get('routes')?.length")
    assert {s for place, s in page.evaluate(states) if place not in ("houston", "beaumont")} <= {"open", "closed"}

    page.get_by_role("button", name="Use the example price for Saint John, New Brunswick").click()
    answer = _ranks(page, base, prices=[{"place": "saint_john", "example": True}])
    row = page.locator(f"table[aria-label^='{RANKING}'] tbody tr", has_text="Saint John")
    row.get_by_text("example", exact=True).wait_for()
    assert "hypothetical price at the origin, not an offer" in page.locator("[class*=answer] p").first.inner_text() and answer["options"][0]["source_id"] == "saint_john"
    page.wait_for_function("() => window.barrelMap.inputs.get('routes').some((r) => r.from.id === 'saint_john' && r.state === 'next' && r.note.endsWith('at an example price'))")
    page.get_by_role("button", name="Clear prices").click()
    _ranks(page, base)


def test_a_west_coast_port_starts_from_the_los_angeles_price(page, base):
    """With the Gulf Coast price as its example, San Francisco won every test of an answer for Los Angeles."""
    _open_place(page, base, "Los Angeles, CA", r="P5")
    a = _ranks(page, base, destination="los_angeles", grade="ULSD_CARB")
    port = next(o for o in a["needs_price"] if o["source_id"] == "san_francisco")
    assert port["example"]["price"]["value"] == a["local"]["price"]["value"]
    row = page.locator(f"table[aria-label^='{WAITING}'] tbody tr", has_text="San Francisco")
    assert _fixed(a["local"]["price"]["value"], 2) in row.inner_text()
    assert page.locator("[class*=answer] li").first.inner_text() == a["caveats"][0]                # what the answer leaves open stands below it, most important first


def test_the_file_has_every_column_that_a_narrow_table_leaves_out(page, base):
    """Beside an open side panel the tables show fewer columns, and never a half one."""
    _open(page, base)
    table = page.locator(f"table[aria-label^='{RANKING}']")
    table.locator("tbody tr").first.locator("[data-col='1']").click()                              # the landed cost opens the side panel
    page.wait_for_function("(label) => !document.querySelector(`table[aria-label^='${label}']`).textContent.includes('Above best')", arg=RANKING)
    for label in (RANKING, WAITING):
        box = page.locator(f"table[aria-label^='{label}']").evaluate("(t) => [t.parentElement.scrollWidth, t.parentElement.clientWidth]")
        assert box[0] <= box[1], (label, box)
    with page.expect_download() as file:
        page.locator("[data-panel]", has=table).get_by_role("button", name="Export CSV").click()
    text = Path(file.value.path()).read_text(encoding="utf-8-sig")
    head = next(row for row in csv.reader(io.StringIO(text)) if "Origin and route" in row)
    assert any("Above best" in c for c in head) and any(c.startswith("Room") for c in head), head


def test_a_broken_connection_keeps_the_last_answer_and_works_again(page, base):
    _open(page, base)
    before, broken = page.evaluate(ROWS, RANKING), {"on": True}
    page.route("**/api/marginal/run**", lambda route: route.abort() if broken["on"] else route.fallback())
    _enter(page, "Volume, thousand barrels", "450")
    alert = page.get_by_role("alert").filter(has_text="The figures below are the ones from before.")
    alert.wait_for()
    assert page.evaluate(ROWS, RANKING) == before and page.get_by_label("Volume, thousand barrels", exact=True).input_value() == "450"
    broken["on"] = False
    alert.get_by_role("button", name="Try again").click()
    alert.wait_for(state="detached")
    _ranks(page, base, volume_kb=450)


def test_a_winter_grade_fails_in_july(page, base):
    """Gasoline with 13.5 psi would land in New York in the summer season. The rule is named, and the option has no rank."""
    _open(page, base, p="GASOLINE", grade="RBOB", order="2027-06-10", need="2027-07-10", rvp="13.5")
    rows = page.locator(f"table[aria-label^='{RANKING}'] tbody tr")
    assert rows.first.get_by_text("failed").count() == 1 and page.evaluate(ROWS, RANKING)[0][0] == ""
    part = page.locator("section", has=page.get_by_role("heading", name="Grade")).last
    assert "Rule:" in part.inner_text() and "failed" in part.inner_text()
    part.get_by_role("button", name="Reformulated gasoline").click()                               # the rule opens the documents that it stands in
    page.get_by_role("link", name="40 CFR").first.wait_for()
    _enter(page, "Vapor pressure (RVP) of your gasoline, psi", "7.0")
    page.wait_for_function(f"([label]) => ({ROWS})(label)[0][0] === '1'", arg=[RANKING])


def test_the_date_can_be_chosen_with_the_keyboard(page, base):
    """The focus stood on the box around the calendar, so the arrow keys did nothing."""
    _open(page, base)
    day = date.fromisoformat(_ranks(page, base)["needed_by"])
    page.get_by_role("button", name="Need by").focus()
    page.keyboard.press("Enter")
    page.wait_for_function("() => document.activeElement?.getAttribute('aria-current') === 'date'")
    for key in ("ArrowRight", "ArrowDown", "Enter"):                                               # a day later, and a week
        page.keyboard.press(key)
    later = (day + timedelta(days=8)).isoformat()
    page.wait_for_function("(day) => new URLSearchParams(location.search).get('need') === day", arg=later)
    _ranks(page, base, needed_by=later)
    assert "Need by" in page.evaluate("document.activeElement.textContent")


def _network(base, **more) -> dict:
    return _post(base, "/network/optimize", {"product": "DISTILLATE", **more})


def _flow_rows(page) -> dict[str, list[str]]:
    """The table of movements: destination and origin, then the figures."""
    out, into = {}, ""
    for tr in page.locator("table[aria-label^='Actual movements'] tbody tr").all():
        into = tr.locator("th [class*=section]").inner_text().strip() or into
        out[f"{tr.locator('th [class*=name]').inner_text().strip()} > {into}"] = [c.strip() for c in tr.locator("td").all_inner_texts()]
    return out


def test_the_network_shows_what_the_server_worked_out(page, base):
    """Movements, the worth of one more barrel and the limits that bind, against the API. A limit and a change in demand work out a new pattern."""
    _open(page, base, tab="network")
    net, ways = _network(base), {"pipeline": "pipeline", "marine": "water", "rail": "rail", "truck": "truck"}

    def check(answer):
        rows = _flow_rows(page)
        for f in answer["flows"]:
            if max(f["actual"]["value"] or 0, f["optimised"]["value"] or 0) >= 0.05:
                name = f["origin"]["name"] if f["kind"] == "import" else f"{f['origin']['name']}, {ways[f['mode']]}"
                shown = rows[f"{name} > {f['destination']['name']}"]
                assert shown[:3] == [_kbd(f["actual"]["value"]), _kbd(f["optimised"]["value"]), _kbd(f["change"]["value"], sign=True)], (f["id"], shown)

    check(net)
    values = page.locator("table[aria-label^='What one more barrel would save'] tbody tr")
    for i, r in enumerate(net["regions"]):
        assert values.nth(i).locator("td").first.inner_text().strip() == _fixed(r["one_more"]["value"]["value"], 2), r["name"]
    page.get_by_text("They are not market prices").first.wait_for()
    page.get_by_role("radio", name="Limits").click()
    assert page.locator("table[aria-label='Limits that bind'] tbody tr").count() == len(net["binding"])
    page.wait_for_function("() => window.barrelMap?.inputs?.get('scenario')")
    drawn = page.evaluate("() => window.barrelMap.inputs.get('scenario')")
    largest = max(net["flows"], key=lambda f: abs(f["change"]["value"]))
    assert drawn["alone"] and drawn["movements"][largest["id"]]["scenario"] == largest["optimised"]["value"]

    page.locator("table[aria-label^='Actual movements'] tbody tr", has_text="Gulf Coast, pipeline").first.locator("th").click()
    _enter(page, "Limit, Gulf Coast to the East Coast by pipeline, kb/d", "500")
    tight = _network(base, edits=[{"id": PIPE, "limit": 500}])
    page.wait_for_function("() => /limit/.test(document.querySelector(\"table[aria-label^='Actual movements'] tbody tr[aria-selected=true]\")?.textContent ?? '')")
    _rest(page)
    check(tight)
    assert _address(page)["arc"] == f"{PIPE}*limit*500"
    page.get_by_role("button", name="Take back your change").click()
    _rest(page)
    check(net)

    regions = page.get_by_role("radio", name="One more barrel")                          # on a tall screen this table has a panel of its own
    if regions.count():
        regions.click()
    _enter(page, "Change in demand, East Coast, kb/d", "150")
    page.get_by_text("for your change in demand").wait_for()
    _rest(page)
    check(_network(base, demand=[{"region": "P1", "change_kbd": 150}]))


def test_a_refused_entry_keeps_the_last_answer_and_keys_do_all_of_it(page, base):
    """The arrow keys change the tab and choose a movement. A minimum above the limit is refused in words, and the old figures stay."""
    _open(page, base)
    page.get_by_role("tab", name="Supply options").focus()
    page.keyboard.press("ArrowRight")
    table = page.locator("table[aria-label^='Actual movements']")
    table.wait_for()
    assert page.get_by_role("tab", name="Network").evaluate("(e) => e === document.activeElement") and _address(page)["tab"] == "network"
    _rest(page)
    table.focus()
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    chosen = table.locator("tbody tr[aria-selected=true]")
    chosen.wait_for()
    before = _flow_rows(page)
    limit, least = page.get_by_label("Limit, ", exact=False).first, page.get_by_label("Minimum, ", exact=False).first
    limit.fill("10")
    limit.press("Enter")
    _rest(page)
    held = _flow_rows(page)
    least.fill("20")
    least.press("Enter")
    page.get_by_role("alert").filter(has_text="is above its limit").wait_for()
    assert _flow_rows(page) == held and held != before
    assert least.input_value() == "20.0"                                                 # the box keeps what the reader typed, not the old figure
