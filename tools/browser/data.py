"""Data and methods: a refresh from start to end, every source with its date, the coverage table, a gap that opens its balance, and links between the documents."""

import json
import re
from urllib.parse import parse_qs, urlsplit

NOW = "2026-12-29T18:00:00+00:00"
# One test cuts off requests and refuses a refresh on purpose.
ALLOW = ("net::ERR_FAILED", "400 from ", "status of 400")


def _query(page) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(page.url).query).items()}


def _status(**over) -> dict:
    """An answer of /api/data/refresh. The tests never start a real refresh: it would download for minutes and change the data under every other test."""
    return {"running": False, "started_at": None, "finished_at": None, "ok": None, "outcome": None, "dataset_version": "v20261229T212042Z", "built_at": "2026-12-29T21:20:42+00:00",
            "newest": "Week to 18 Dec 2026, month of Sep 2026", "steps": [], "usual_seconds": 557.8, "reason": None, "log": [], "message": "No refresh has run since BARREL started.", **over}


def _step(id: str, name: str, ok: bool = True, error: str | None = None) -> dict:
    return {"id": id, "name": name, "ok": ok, "seconds": 12.4, "error": error, "kept_previous": [], "refreshed_at": None}


def test_a_refresh_shows_its_progress_and_which_data_was_kept(page, base):
    """One press starts it. The steps appear as they finish, and a failed refresh says why it failed and what is still on screen."""
    now, sent = {"answer": _status()}, []

    def answer(route):
        sent.append(route.request.method)
        if route.request.method == "POST":
            now["answer"] = _status(running=True, started_at=NOW, message="Asking every source for new data.", log=["INFO    stage weather        ok in 12.4s"], steps=[_step("weather", "Degree days")])
        route.fulfill(status=200, content_type="application/json", body=json.dumps(now["answer"]))

    page.route("**/api/data/refresh*", answer)
    page.goto(f"{base}/data")
    page.get_by_role("button", name="Refresh data").click()
    panel = page.get_by_role("region", name="Refresh is running")
    panel.get_by_text("Asking every source for new data.").wait_for()
    assert sent.count("POST") == 1 and page.get_by_role("button", name="Refreshing").is_disabled(), "a second press must not start a second refresh"
    steps = panel.get_by_role("list", name="Groups of sources")
    steps.get_by_text("to do").first.wait_for()
    assert re.search(r"Degree days\s*12 s", steps.inner_text())

    now["answer"] = _status(started_at=NOW, finished_at="2026-12-29T18:04:00+00:00", ok=False, outcome="failed", message="The refresh failed. BARREL kept the data it had.", reason="Failed checks: row count did not collapse",
                            log=["Refresh rejected."], steps=[_step("weather", "Degree days", ok=False, error="SourceUnavailable: no answer")])
    panel = page.get_by_role("region", name="The refresh failed")
    panel.get_by_text("Failed checks: row count did not collapse").wait_for()
    assert "week to 18 Dec 2026" in panel.inner_text(), "the panel names the data that stayed"
    panel.get_by_role("button", name="Show the log").click()
    panel.get_by_text("Refresh rejected.").wait_for()
    panel.get_by_role("button", name="Hide", exact=True).click()
    panel.wait_for(state="detached")
    page.get_by_role("button", name="Refresh data").wait_for()


def test_every_source_has_its_date_and_every_fact_by_hand_its_pages(page, base):
    """The table names what BARREL downloads and what somebody read on public pages. No source in use lacks a date, and each page can be found and opened."""
    page.goto(f"{base}/data")
    page.get_by_role("grid", name="Sources").wait_for()
    d = page.evaluate("fetch('/api/data/sources').then((r) => r.json())")
    used = [s for s in d["sources"] if s["role"] != "planned"]
    assert all(s["last_retrieved"] for s in used) and len(d["collected"]) >= 6
    rows = page.locator("table[aria-label='Sources'] tbody tr[data-row]")
    assert rows.count() == len(d["sources"]) + len(d["collected"]) + len(d["rejected"])
    assert page.get_by_text(re.compile(rf"^{len(used) + len(d['collected'])} in use, ")).count() == 1
    facts = next(c for c in d["collected"] if c["id"] == "gasoline_specs")
    rows.filter(has_text=facts["name"]).click()
    card = page.get_by_role("region", name=f"Details of {facts['name']}")
    card.get_by_role("button", name=f"Show all {len(facts['pages'])} pages").click()
    links = card.locator("a[target='_blank']").evaluate_all("(all) => all.map((a) => a.getAttribute('href'))")
    assert sorted(links) == sorted(p["url"] for p in facts["pages"])
    card.get_by_role("searchbox", name="Find a page").fill("california air")
    page.wait_for_function("(n) => document.querySelectorAll(\"[role=region][aria-label^='Details of'] a\").length < n", arg=len(links))
    assert card.get_by_role("link").count() > 0, "the search looks at the publisher as well"


def test_the_coverage_table_agrees_with_the_server_and_works_from_the_keyboard(page, base):
    """Every cell says from when to when, or why there is nothing. The arrow keys move through it, and a blank cell offers the US line."""
    page.goto(f"{base}/data?tab=coverage&p=DISTILLATE&r=P4")
    grid = page.get_by_role("grid", name="Coverage by measure and region")
    grid.wait_for()
    cells = page.evaluate("fetch('/api/data/coverage?product=DISTILLATE&freq=M').then((r) => r.json())")["cells"]
    shown = grid.get_by_role("gridcell").evaluate_all("(all) => all.map((e) => e.getAttribute('aria-label') ?? '')")
    assert len(shown) == len(cells)
    short = {r["id"]: r["short"] for r in page.evaluate("fetch('/api/meta').then((r) => r.json())")["regions"]}
    for c in cells:
        said = next(x for x in shown if x.startswith(f"{c['component_name']}, {short[c['region']]}: "))
        expected = [c["reason"]] if c["status"] == "none" else [c["start"][:4], c["end"][:4], f"{c['missing']} month" if c["missing"] else "No month is missing", *(x["date"][:4] for x in c["changes"])]
        assert all(x in said for x in expected), (said, expected)
    # The screen opens on the line of this region with the most blanks.
    page.get_by_role("region", name="Exports, Rocky Mountain (PADD 4)").wait_for()
    page.locator("[role=gridcell][aria-selected=true]").focus()
    for _ in range(4):
        page.keyboard.press("ArrowLeft")
    page.wait_for_function("location.search.includes('cell=DISTILLATE.exports.P1B')")
    assert page.locator("[role=gridcell][tabindex='0']").count() == 1, "the table is one stop for the Tab key"
    page.get_by_role("button", name="Show the line for the United States").click()
    page.get_by_role("region", name="Exports, United States").wait_for()
    # A long table starts at its top. A cell that a link names is brought into view.
    page.goto(f"{base}/data?tab=coverage&p=GASOLINE&r=P1")
    page.locator("[role=gridcell][aria-selected=true]").wait_for()
    page.wait_for_timeout(300)
    assert grid.evaluate("(e) => e.parentElement.scrollTop") == 0
    page.goto(f"{base}/data?tab=coverage&p=GASOLINE&r=US&cell=GASOLINE_BC.product_supplied.US")
    page.get_by_role("region", name="Product supplied (implied demand), motor gasoline blending components, United States").wait_for()
    page.wait_for_function("""() => { const c = document.querySelector("[role=gridcell][aria-selected=true]"), a = c.getBoundingClientRect(), b = c.closest("[role=grid]").parentElement.getBoundingClientRect(); return a.top >= b.top && a.bottom <= b.bottom + 1; }""")


def test_the_checks_count_as_the_server_counts_and_a_gap_opens_its_balance(page, base):
    """The verdict, the failed check in full, and the way from the worst month to the balance of that month."""
    page.goto(f"{base}/data?tab=checks")
    page.get_by_text(re.compile(r"^\d+ of \d+ checks passed")).wait_for()
    d = page.evaluate("fetch('/api/data/checks').then((r) => r.json())")
    assert page.get_by_text(f"{sum(c['ok'] for c in d['checks'])} of {len(d['checks'])} checks passed").count() == 1
    first = next((c for c in d["checks"] if not c["ok"]), None)
    if first:
        assert "Failed" in page.get_by_role("grid", name="Checks", exact=True).locator("tbody tr[data-row='0']").inner_text(), "what failed stands at the top of the list"
        assert page.get_by_text(re.compile(rf"^{re.escape(first['name'])}: failed$", re.I)).is_visible(), "the first failed check is shown in full"
    worst = d["largest_gaps"][0]
    page.get_by_role("grid", name="Months that balance worst").locator("tbody [data-col='0']").first.click()
    page.wait_for_url(re.compile("/balance"))
    assert _query(page) == {"p": worst["product"], "r": worst["region"], "at": worst["period"]}


def test_every_month_that_does_not_close_is_listed(page, base):
    """The summary counts them, and the list below it names each one, the largest first."""
    page.goto(f"{base}/data?tab=checks")
    rows = page.locator("table[aria-label='Months that balance worst'] tbody tr[data-row]")
    rows.first.wait_for()
    d = page.evaluate("fetch('/api/data/checks').then((r) => r.json())")
    large = sorted((abs(g["residual_kb"]) for g in d["largest_gaps"] if abs(g["residual_kb"]) > d["rounding_kb"]), reverse=True)
    assert rows.count() == len(large) == sum(r["outside"] for r in d["reconciliation"])
    assert [abs(float(x.replace("\u2212", "-").replace("+", "").replace(",", ""))) for x in rows.locator("[data-col='3']").all_inner_texts()] == large


def test_a_request_that_fails_says_so_and_can_be_repeated(page, base):
    """The figures of a line, the list of documents, and a refresh that the server refuses. None of them may leave an empty place without a word."""
    away = lambda route: route.abort()
    for path, pattern, words, then in (
        ("tab=coverage&p=DISTILLATE&r=P1&cell=DISTILLATE.stocks_end.P1", "**/api/series*", "The figures of this line could not be loaded", "The figures, MMbbl"),
        ("tab=methods", re.compile(r"/api/data/documents$"), "The list of documents could not be loaded", "Limitations"),
    ):
        page.route(pattern, away)
        page.goto(f"{base}/data?{path}")
        page.get_by_text(words).wait_for()
        page.unroute(pattern, away)
        page.get_by_role("button", name="Try again").first.click()
        page.get_by_text(then, exact=True).first.wait_for()
        assert page.get_by_text(words).count() == 0

    refused = lambda route: route.fulfill(status=400, content_type="application/json", body=json.dumps({"error": "BARREL is in offline mode."})) if route.request.method == "POST" else route.fulfill(status=200, content_type="application/json", body=json.dumps(_status()))
    page.route("**/api/data/refresh*", refused)
    page.goto(f"{base}/data")
    page.get_by_role("button", name="Refresh data").click()
    panel = page.get_by_role("region", name="The refresh did not start")
    panel.get_by_text("BARREL is in offline mode.").wait_for()
    panel.get_by_role("button", name="Hide", exact=True).click()
    panel.wait_for(state="detached")


def test_the_documents_can_be_searched_and_link_to_each_other(page, base):
    """A question finds a section in any document, Enter opens it, and a link from one document to another stays in BARREL."""
    page.goto(f"{base}/data?tab=methods")
    page.get_by_role("searchbox", name="Find a section in the documents").fill("days of supply")
    page.get_by_role("navigation", name="Sections found").get_by_role("button").first.wait_for()
    page.keyboard.press("Enter")
    page.wait_for_function("location.search.includes('doc=') && location.search.includes('s=')")
    section = _query(page)["s"]
    page.locator(f"[data-heading='{section}']").wait_for()
    assert page.evaluate("(id) => { const h = document.querySelector(`[data-heading='${id}']`), box = h.closest('[role=document]').getBoundingClientRect(), y = h.getBoundingClientRect().top; return y >= box.top - 1 && y < box.top + box.height; }", section)
    # Limitations points to the methodology for the details.
    page.goto(f"{base}/data?tab=methods&doc=limitations")
    article = page.locator("[role=document]")
    article.get_by_role("button", name="Methodology").first.click()
    page.wait_for_function("location.search.includes('doc=methodology')")
    article.get_by_role("heading").first.wait_for()
    text = article.inner_text()
    assert len(text) > 10_000 and "](" not in text and "**" not in text, "no mark-up is left in the text"
