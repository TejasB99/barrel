"""Historical replay: a blind replay knows nothing later, one clock moves everything, and a large move can be taken apart."""

import json
import re
from urllib.parse import parse_qs, urlsplit

MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
STEPS = 10
#: Lists that do not change with the date on screen. They hold blind titles, or no figures at all.
TIMELESS = ("/api/events", "/api/replay/", "/api/health", "/api/refineries/catalog", "/api/signals/coverage")


def _settled(page):
    page.wait_for_function("document.documentElement.dataset.busy === 'false' && !document.querySelector('[aria-busy=true]')", timeout=120_000)


def _open(page, base, query=""):
    page.goto(f"{base}/replay{query}")
    page.get_by_role("main").get_by_text("Historical replay").first.wait_for()
    page.wait_for_function("document.querySelector('[aria-label=\"The week on screen\"] b, [role=tablist][aria-label=\"Ten steps\"]')", timeout=120_000)
    page.wait_for_timeout(300)
    _settled(page)


def _week(page) -> str:
    """The Friday on screen, as an ISO date."""
    day, month, year = re.search(r"Week to (\d+) (\w+) (\d{4})", page.get_by_label("The week on screen").inner_text()).groups()
    return f"{year}-{MONTHS.index(month) + 1:02d}-{int(day):02d}"


def _reaches(page, week: str):
    page.wait_for_function("(week) => { const m = /Week to (\\d+) (\\w+) (\\d{4})/.exec(document.querySelector('[aria-label=\"The week on screen\"]').innerText); return m && new Date(`${m[1]} ${m[2]} ${m[3]} UTC`).toISOString().slice(0, 10) === week; }", arg=week)


def _button(page, name):
    return page.get_by_role("region", name="Time", exact=True).get_by_role("button", name=name)


def test_a_blind_replay_asks_for_nothing_later_and_shows_nothing_later(page, base):
    """While a week in the past is on screen, no part of BARREL asks the server for a later view, and no name gives the end away."""
    asked: list[tuple[str, str | None]] = []
    page.on("request", lambda r: asked.append((urlsplit(r.url).path, parse_qs(urlsplit(r.url).query).get("as_of", [None])[0])) if "/api/" in r.url else None)
    _open(page, base, "?p=DISTILLATE&r=P3")
    assert _week(page) == "2017-08-25", _week(page)
    # The strip and the panel at the right are part of the screen: the origin of a figure, a region, a refinery.
    side = [lambda: page.evaluate("document.querySelector('[role=region][aria-label=Balance] button')?.click()"),
            lambda: page.evaluate("window.barrelMap.app.getState().selectRegion('P3')"),
            lambda: page.evaluate("(id) => window.barrelMap.app.getState().selectRefinery(id)", page.evaluate("window.barrelMap.engine.list().find((x) => x.hit.kind === 'refinery' && !x.hit.id.includes(':'))?.hit.id ?? null"))]
    for week, open_panel in zip(("2017-09-01", "2017-09-08", "2017-09-15"), side):
        open_panel()
        page.wait_for_timeout(500)
        _settled(page)
        page.keyboard.press("]")
        _reaches(page, week)
        page.wait_for_timeout(700)
        _settled(page)
    page.evaluate("window.barrelMap.app.getState().closeContext()")
    # Every list stands at the same week. A row of it draws its line above.
    page.get_by_role("radio", name="Movements").click()
    page.get_by_role("grid", name="Movements").locator("tbody tr").filter(has_text="Mexico").locator("th").click()
    page.get_by_role("region", name="Gulf Coast to Mexico", exact=True).wait_for()
    page.get_by_role("radio", name="Alerts").click()
    page.get_by_role("radio", name="Figures").click()
    page.get_by_role("grid", name="Figures").locator("tbody tr").first.locator("th").click()
    _settled(page)
    shown = parse_qs(urlsplit(page.url).query)["asof"][0]
    assert shown == "2017-09-20", shown
    late = [(path, as_of) for path, as_of in asked if not path.startswith(TIMELESS) and as_of is not None and as_of[:10] > shown]
    assert not late, late
    # The very first requests of the application run before the replay has set its date. Nothing may ask for today after that.
    first = next(i for i, (path, _) in enumerate(asked) if path == "/api/replay/frames")
    open_ended = {path for path, as_of in asked[first:] if as_of is None and not path.startswith(TIMELESS)}
    assert not open_ended, open_ended
    text = page.evaluate("document.body.innerText")
    assert "What followed" not in text and "Hurricane Harvey" not in text
    assert page.get_by_label("The week on screen").get_by_text("Known on").is_visible()
    # The table behind the chart ends at the week on screen.
    chart = page.get_by_role("region", name=re.compile("Gulf Coast: stocks"))
    chart.get_by_role("button", name="Show as a table").click()
    table = chart.get_by_role("grid")
    table.press("Control+End")
    assert "15 Sep 2017" in table.locator("tbody tr").last.inner_text(), table.locator("tbody tr").last.inner_text()


def test_one_clock_moves_everything(page, base):
    """Buttons, keys, the slider and the player all move the same week, and nothing changes its size. Reset goes back to where the replay opened."""
    _open(page, base, "?p=GASOLINE&r=P3")
    opened, strip = _week(page), page.get_by_role("region", name="Time", exact=True)
    high = strip.bounding_box()["height"]
    same_size = lambda: abs(strip.bounding_box()["height"] - high) < 1
    _button(page, "Forward one week").click()
    _reaches(page, "2017-09-01")
    page.keyboard.press("]")
    _reaches(page, "2017-09-08")
    _button(page, "Back one week").click()
    _reaches(page, "2017-09-01")
    page.keyboard.press("[")
    _reaches(page, opened)
    _button(page, "Next news").click()
    page.wait_for_function("(week) => !document.querySelector('[aria-label=\"The week on screen\"]').innerText.includes(week)", arg="25 Aug 2017")
    strip.get_by_text("New this week").first.wait_for()
    assert same_size(), "the news moves the map"
    page.get_by_role("slider", name="Week on screen").press("End")
    _reaches(page, "2018-08-31")
    assert same_size() and _button(page, "Forward one week").is_disabled()
    _button(page, "Reset").click()
    _reaches(page, opened)
    page.get_by_role("radio", name="8", exact=True).click()
    page.keyboard.press("Escape")
    page.locator("body").press("Space") if page.evaluate("document.activeElement === document.body") else _button(page, "Play").click()
    page.wait_for_function("() => window.barrelMap && /Week to .* 2018/.test(document.querySelector('[aria-label=\"The week on screen\"]').innerText)", timeout=30_000)
    _button(page, "Pause").click()
    page.wait_for_timeout(700)
    _settled(page)
    week = _week(page)
    assert opened < week <= "2018-08-31", week
    # The map stands at the same week, and so does the shared date.
    assert week < parse_qs(urlsplit(page.url).query)["asof"][0]
    # Research mode keeps the week and says what is hindsight.
    page.get_by_role("radio", name="Research").click()
    page.get_by_text("What followed").first.wait_for()
    assert _week(page) == week, (_week(page), week)
    # Weeks of the reader's own, chosen in a blind replay. The calendars know every week, not only those before the date on screen.
    page.get_by_role("radio", name="Blind").click()
    page.locator("main header").first.get_by_role("button").click()
    window = page.get_by_role("dialog")
    window.get_by_role("radio", name="Your own weeks").click()
    window.get_by_role("radio", name="Two years").click()
    window.get_by_role("button", name="Replay these weeks").click()
    window.wait_for(state="detached")
    page.wait_for_url(re.compile("from=2017-08-25&to=2019-08-23"))
    _reaches(page, "2017-08-25")


def test_a_worked_out_figure_opens_its_parts(page, base):
    """A click on a figure that BARREL calculates shows what went into it, and an alert shows its reading beside the usual one."""
    _open(page, base, "?p=GASOLINE&r=P3&event=event-5b839041f5&asof=2017-09-13")
    figures, side = page.get_by_role("grid", name="Figures"), page.locator("aside").last
    for row, parts in (("vs five-year average", ("Stocks", "Five-year average for the same week")), ("NYH \u2212 USGC gasoline", ("Plus NYH gasoline", "Minus USGC gasoline")), ("Production", ("Plus Net production of finished gasoline", "Minus Net inputs of blending components"))):
        figures.locator("tbody tr").filter(has_text=row).first.locator("td").first.click()
        for part in parts:
            side.get_by_text(part, exact=True).wait_for()
    side.get_by_role("button", name="Close").click()
    page.get_by_role("radio", name="Alerts").click()
    alert = page.get_by_role("grid", name="Alerts").locator("tbody tr").filter(has_text="Production").first
    assert re.search(r"3,043\s*kb/d\s*4,191", alert.inner_text()), alert.inner_text()


def test_a_date_near_the_end_has_weeks_to_play(page, base):
    """The reader comes from today's market. The replay then holds the last year, and no week that EIA has not published."""
    newest = page.request.get(f"{base}/api/events?limit=1").json()["last_week"]
    _open(page, base, f"?p=DISTILLATE&r=P1&at={newest}")
    assert _week(page) == newest
    query = parse_qs(urlsplit(page.url).query)
    assert query["to"] == [newest] and query["from"][0] < newest, query
    assert _button(page, "Forward one week").is_disabled()
    _button(page, "Back one week").click()
    page.wait_for_function("(week) => !location.search.includes(`at=${week}`)", arg=newest)


def test_a_large_move_is_taken_apart_in_ten_steps(page, base):
    """The fall of New York ULSD against the Gulf Coast in June 2022, from the list of large moves to its last step."""
    _open(page, base, "?tab=autopsy")
    page.get_by_role("button", name=re.compile("Hurricane Harvey")).click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_role("radio", name="Large moves").click()
    dialog.get_by_role("radio", name="Prices").click()
    row = dialog.locator("tbody tr").filter(has_text="NYH \u2212 USGC ULSD").filter(has_text="10 Jun 2022")
    row.wait_for(timeout=60_000)
    assert "\u2212117.86" in row.inner_text(), row.inner_text()
    row.locator("td, th").first.click()
    dialog.wait_for(state="detached")
    tabs = page.get_by_role("tablist", name="Ten steps")
    tabs.wait_for(timeout=120_000)
    page.get_by_text(re.compile("ULSD fell 117.86 c/gal in four weeks")).first.wait_for(timeout=120_000)
    _settled(page)
    assert tabs.get_by_role("tab").count() == STEPS
    seen, panel = [], page.get_by_role("tabpanel")
    tabs.get_by_role("tab").first.focus()
    for n in range(STEPS):
        tab = tabs.get_by_role("tab").nth(n)
        assert tab.get_attribute("aria-selected") == "true", f"step {n + 1} is not open"
        finding = panel.get_by_role("heading", level=2).first.inner_text()
        assert finding and finding in tab.inner_text().replace("\n", " "), (n + 1, finding)
        for column in ("What the data show", "What they may mean", "What supports a cause"):
            assert page.get_by_role("region", name=column).locator("li").count() > 0, (n + 1, column)
        assert panel.locator("[role=grid] tbody tr, svg path").count() > 0, f"step {n + 1} shows no evidence"
        seen.append(finding)
        if n < STEPS - 1:
            page.keyboard.press("ArrowDown")
    assert len(set(seen)) == STEPS, seen
    query = parse_qs(urlsplit(page.url).query)
    assert query["event"] == ["move:ULSD_NYH_USGC:2022-06-10"] and query["step"] == ["recovery"], query
    # The strip above stands on the eve of the move, not at today.
    assert query["at"] == ["2022-05-13"], query


def test_the_timeline_opens_the_step_and_the_figure(page, base):
    """An entry of the timeline leads to its evidence, from the list and from the marks under the chart."""
    _open(page, base, "?tab=autopsy&event=move:ULSD_NYH_USGC:2022-06-10&p=DISTILLATE&r=P1&step=order")
    rows = page.get_by_role("grid", name="Timeline").locator("tbody tr")
    total = rows.count()
    assert total >= 8, total
    entry = rows.filter(has_text="Largest change: NYH \u2212 USGC ULSD fell")
    entry.locator("td").nth(1).click()
    page.wait_for_url(re.compile("step=prices"))
    assert page.get_by_role("region", name="NYH \u2212 USGC ULSD", exact=True).is_visible()
    marks = page.get_by_role("group", name=re.compile(f"^Timeline, {total} entries"))
    assert sum(len(m.get_attribute("aria-label").split(": ")[1:]) > 0 for m in marks.get_by_role("button").all()) >= 5
    marks.focus()
    before = page.url
    page.keyboard.press("ArrowRight")
    page.wait_for_function("(before) => location.href !== before", arg=before)
    page.get_by_role("button", name="Earlier entry").click()
    page.wait_for_url(re.compile("step=prices"))


def test_an_expectation_is_recorded_and_then_revealed(page, base):
    """The reader's own log is a file on this computer, so this test answers for the server and writes nothing."""
    mine: list[dict] = []
    sent: list[dict] = []

    def answer(route, request):
        if request.method == "GET":
            log = route.fetch().json()
            return route.fulfill(json={**log, "decisions": mine, "score": {**log["score"], "revealed": sum(d["outcome"] is not None for d in mine), "right": sum(bool(d["outcome"]) for d in mine), "text": "One of one was right."}})
        if request.url.endswith("/reveal"):
            mine[0] |= {"revealed_at": "2026-12-29T12:00:00Z", "outcome": {"value": 34.2, "ref": None, "change": -12.1, "direction": "down", "right": True, "error": None, "no_change_error": 12.1, "usual_error": None, "public_on": "2017-09-27", "text": "Stocks fell 12.1 MMbbl in 4 weeks, from 46.3 to 34.2 MMbbl.", "dataset": "test", "events": []}}
            return route.fulfill(json=mine[0])
        body = json.loads(request.post_data)
        sent.append(body)
        mine.append({**body, "id": "test-1", "recorded_at": "2026-12-29T12:00:00Z", "label": "Stocks", "unit": "MMbbl", "data_class": "REPORTED", "seen_until": "2017-08-30", "value": 46.3, "ref": None, "target_week": "2017-09-22",
                     "change": body.get("change"), "confidence": body.get("confidence"), "note": body.get("note"), "usual_change": None, "little": None, "informed": False, "revealed_at": None, "outcome": None})
        return route.fulfill(json=mine[-1])

    page.route(re.compile(r"/api/replay/decisions"), answer)
    _open(page, base, "?p=DISTILLATE&r=P3&list=calls")
    calls = page.get_by_role("region", name="Your call")
    record = calls.get_by_role("button", name="Record")
    assert record.is_disabled()
    calls.get_by_role("radio", name="Down").click()
    calls.get_by_label(re.compile("^Size of the change")).fill("5")
    calls.get_by_role("radio", name="70%").click()
    calls.get_by_label("Reason").fill("Plants shut before the storm")
    record.click()
    reveal = calls.get_by_role("button", name=re.compile("^Show what happened by 22 Sep"))
    reveal.wait_for()
    assert sent == [{"product": "DISTILLATE", "region": "P3", "measure": sent[0]["measure"], "week": "2017-08-25", "weeks_ahead": 4, "direction": "down", "change": -5, "confidence": 70, "note": "Plants shut before the storm"}], sent
    assert "Stocks fell" not in calls.inner_text()
    reveal.click()
    calls.get_by_text("Stocks fell").wait_for()
    assert "34.2" in calls.inner_text() and "Right." in calls.inner_text()
    # With hindsight there is nothing left to forecast.
    page.get_by_role("radio", name="Research").click()
    calls.get_by_text("You see the outcome already").wait_for()
    assert calls.get_by_role("button", name="Record").count() == 0
