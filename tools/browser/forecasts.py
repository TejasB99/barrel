"""The forecasts screen: its figures are the server's, forecast mode reaches the strip and the workbook, and nothing recorded mixes with a backtest."""

import csv
import json
import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import urlopen

MINUS = "\u2212"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def _address(page) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(page.url).query).items()}


def _api(base: str, path: str, **query) -> dict:
    with urlopen(f"{base}/api{path}?{urlencode(query)}") as answer:
        return json.load(answer)


def _settled(page):
    page.wait_for_function("document.documentElement.dataset.busy === 'false' && !document.querySelector('[aria-busy=true]')", timeout=60_000)


def _table(page, name: str):
    return page.locator(f"table[aria-label^='{name}']")


def _open(page, base, query: str, table: str):
    page.goto(f"{base}/forecasts{query}")
    _table(page, table).wait_for(timeout=60_000)
    _settled(page)
    return _table(page, table)


def _cells(row) -> list[str]:
    return [c.strip() for c in row.locator("th, td").all_inner_texts()]


def _text(value, unit: str, sign: bool = False) -> str:
    """A figure as BARREL prints it. A browser rounds halves up."""
    size = abs(value)
    digits = {"kb/d": 0 if size >= 99.95 else 1, "MMbbl": 1 if size >= 9.995 else 2}.get(unit, 1)
    text = f"{Decimal(repr(float(size))).quantize(Decimal(1).scaleb(-digits), ROUND_HALF_UP):,.{digits}f}"
    return (MINUS if value < 0 and re.search("[1-9]", text) else "+" if sign and re.search("[1-9]", text) else "") + text


def _month(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{MONTHS[d.month - 1]} {d.year}"


def _strip(page):
    return page.get_by_role("region", name="Balance", exact=True)


def test_figures_are_the_ones_the_server_sent(page, base):
    """The estimates for the next report, the forecast by horizon and the forward balance."""
    table, rows = _open(page, base, "?p=DISTILLATE&r=US", "Estimates for the week"), _api(base, "/nowcast")["rows"]
    heads = table.locator("thead tr").last.locator("th").all_inner_texts()
    for r in (x for x in rows if x["headline"]):
        shown = dict(zip([h.strip() for h in heads], _cells(table.locator("tbody tr", has_text=r["short_name"]).first)))
        assert shown["Reported"] == _text(r["previous"]["value"], r["unit"]), r["name"]
        assert shown["Estimate"] == _text(r["estimate"]["value"], r["unit"]), r["name"]
        assert shown["Change"] == _text(r["change"], r["unit"], True), r["name"]
        assert shown["Typical miss"] == _text(r["average_miss"], r["unit"]), r["name"]

    table, fan = _open(page, base, "?tab=outlook&p=DISTILLATE&r=US", "Forecast by horizon"), _api(base, "/forecast/fan", product="DISTILLATE", region="US", measure="stocks")
    for row, p in zip(table.locator("tbody tr").all(), fan["points"], strict=True):
        assert _cells(row)[2:6] == [_text(p["value"]["value"], "MMbbl"), _text(p["change"], "MMbbl", True), f"{_text(p['low80'], 'MMbbl')} to {_text(p['high80'], 'MMbbl')}", _text(p["normal"], "MMbbl")]
    if all(p["is_rule"] for p in fan["points"]) and len({p["model"] for p in fan["points"]}) == 1:
        page.get_by_text(f"Baseline: {fan['points'][0]['model'][0].lower()}{fan['points'][0]['model'][1:]}").first.wait_for()

    table, ahead = _open(page, base, "?tab=balance&p=GASOLINE&r=US", "Total motor gasoline"), _api(base, "/forecast/forward-balance", product="GASOLINE", region="US")
    for r in ahead["rows"]:
        shown = _cells(table.locator("tbody tr", has=page.get_by_text(r["label"], exact=True)).first)[1 : len(ahead["months"]) + 1]
        assert shown == ["n/r" if c["value"] is None else _text(c["value"], r["unit"]) for c in r["cells"]], r["label"]


def test_every_month_of_the_balance_stays_in_view(page, base):
    """Beside an open panel the table leaves out columns. It never hides a month behind the last ones, or half of a figure."""
    table, ahead = _open(page, base, "?tab=balance&p=DISTILLATE&r=P1", "Distillate fuel oil"), _api(base, "/forecast/forward-balance", product="DISTILLATE", region="P1")
    ending = table.locator("tbody tr", has=page.get_by_text("Ending stocks", exact=True)).first
    ending.locator("td").nth(len(ahead["months"]) - 1).click()                              # the last month ahead
    page.get_by_role("complementary", name="Where this number comes from").get_by_text("How sure").wait_for(timeout=60_000)
    _settled(page)
    assert table.evaluate("t => t.parentElement.scrollWidth <= t.parentElement.clientWidth"), "The table scrolls sideways"
    later, shown = [m for m in ahead["months"] if m["kind"] != "reported"], [h.strip() for h in table.locator("thead tr").last.locator("th").all_inner_texts()]
    assert len(shown) == 1 + 1 + len(later) + 2 and [h[:3] for h in shown[2:-2]] == [_month(m["month"])[:3] for m in later]
    row = next(r for r in ahead["rows"] if r["id"] == "stocks_end")["cells"]
    assert _cells(ending)[2:-2] == [_text(c["value"], "MMbbl") for c, m in zip(row, ahead["months"]) if m["kind"] != "reported"]
    with page.expect_download() as file:
        page.locator("section[data-panel][aria-label='Monthly balance, six months ahead']").get_by_role("button", name="Export CSV").click()
    text = file.value.path().read_text(encoding="utf-8-sig")
    assert "Five-year average" in text and "EIA's outlook" in text and _month(ahead["months"][0]["month"]) in text, "The file has every column"


def test_a_file_gives_both_ends_of_a_range(page, base):
    """On screen a range is one text. In the file it is two figures to calculate with."""
    _open(page, base, "?tab=outlook&p=JET&r=US", "Forecast by horizon")
    with page.expect_download() as file:
        page.locator("section[data-panel][aria-label='Forecast by horizon']").get_by_role("button", name="Export CSV").click()
    rows = list(csv.reader(file.value.path().read_text(encoding="utf-8-sig").splitlines()))
    head = next(r for r in rows if r and r[0] == "Ahead")
    low, high = head.index("80% range, low (MMbbl)"), head.index("80% range, high (MMbbl)")
    points = _api(base, "/forecast/fan", product="JET", region="US", measure="stocks")["points"]
    assert [(round(float(r[low]), 6), round(float(r[high]), 6)) for r in rows[rows.index(head) + 1 :]] == [(round(p["low80"], 6), round(p["high80"], 6)) for p in points]


def test_a_published_figure_is_never_called_missing(page, base):
    """Figures inside and outside the range are two marks in the chart, and one column of its table."""
    _open(page, base, "?p=DISTILLATE&r=US", "Estimates for the week")
    panel, h = page.locator("section[data-panel][aria-label='Past estimates']"), _api(base, "/nowcast/history", product="DISTILLATE", region="US", measure="stocks", weeks=53)
    panel.get_by_role("button", name="Show as a table").click()
    table = panel.locator("table").first
    table.wait_for()
    heads, first = [t.strip() for t in table.locator("thead tr").last.locator("th").all_inner_texts()], _cells(table.locator("tbody tr").first)
    assert [t.split()[0] for t in heads[:3]] == ["Date", "Estimate", "Published"] and "n/r" not in table.inner_text()
    actual, estimate = h["actual"]["values"], h["estimate"]["values"]
    assert first[1:3] == [_text(estimate[1] - actual[0], "MMbbl"), _text(actual[1] - actual[0], "MMbbl")] and table.get_attribute("aria-rowcount") == "53"


def test_forecast_mode_moves_the_date_the_strip_and_the_workbook(page, base):
    """The switch in the top bar adds the months after the last report everywhere, and takes them away again."""
    page.goto(f"{base}/balance?p=DISTILLATE&r=US")
    page.get_by_role("treegrid").wait_for(timeout=60_000)
    _settled(page)
    before, heads = _strip(page).inner_text(), page.locator("[role=treegrid] thead tr").last.locator("th")
    columns, ahead = heads.count(), _api(base, "/forecast/forward-balance", product="DISTILLATE", region="US")
    running = next(m for m in ahead["months"] if m["lead"] is not None and m["lead"] >= 0)

    def figure(line: str, month: dict) -> str:
        r = next(x for x in ahead["rows"] if x["id"] == line)
        return _text(r["cells"][ahead["months"].index(month)]["value"], r["unit"])

    page.get_by_role("radio", name="Forecast").or_(page.get_by_role("button", name="Forecast", exact=True)).first.click()
    stepper = page.get_by_role("button", name="Choose the month on screen")
    stepper.get_by_text(_month(running["month"])).wait_for(timeout=60_000)
    _settled(page)
    strip = _strip(page).inner_text()
    assert strip != before and _month(running["month"]) in strip and figure("stocks_end", running) in strip and figure("total_supply", running) in strip
    page.locator("[role=treegrid] thead th", has_text=re.compile("^Forecast$")).first.wait_for()
    assert "Forecast" not in before and heads.count() != columns, "The workbook did not change"
    shown = _cells(page.locator("[role=treegrid] tbody tr", has=page.get_by_text("Ending stocks", exact=True)).first)
    window = [m for m in ahead["months"] if m["kind"] != "reported"][:6]
    assert shown[-6:] == [figure("stocks_end", m) for m in window]

    # The brackets go on to the last month and stop there. The workbook moves with them.
    for _ in range(len(ahead["months"])):
        page.keyboard.press("]")
    last = ahead["months"][-1]
    stepper.get_by_text(_month(last["month"])).wait_for()
    assert _address(page)["at"] == last["month"]
    assert _cells(page.locator("[role=treegrid] tbody tr", has=page.get_by_text("Ending stocks", exact=True)).first)[-1] == figure("stocks_end", last)
    page.get_by_role("radio", name="Historical").or_(page.get_by_role("button", name="Historical", exact=True)).first.click()
    page.wait_for_url(lambda url: "at=" not in url and "mode=" not in url)
    page.wait_for_function("t => document.querySelector('[role=region][aria-label=Balance]')?.innerText === t", arg=before)


def test_an_estimate_leads_to_its_model_and_its_inputs(page, base):
    """By keyboard: from the figure to the model, its range and past misses, and on to the report it starts from."""
    table, n = _open(page, base, "?p=DISTILLATE&r=US", "Estimates for the week"), _api(base, "/nowcast")
    row = next(x for x in n["rows"] if x["headline"] and x["product"] == "DISTILLATE")
    cell = table.locator("tbody tr", has_text=row["short_name"]).first.get_by_role("gridcell", name=_text(row["estimate"]["value"], "MMbbl"), exact=True)
    cell.click()
    panel = page.get_by_role("complementary", name="Where this number comes from")
    panel.get_by_text("How sure").wait_for(timeout=60_000)
    page.keyboard.press("Escape")
    panel.wait_for(state="hidden")
    page.keyboard.press("Enter")
    panel.get_by_text("How sure").wait_for()
    text = panel.inner_text()
    assert f"{_text(row['low80'], 'MMbbl')} to {_text(row['high80'], 'MMbbl')}" in text and n["model_versions"]["stocks"] in text and "Learned from" in text
    page.locator("section[data-panel]", has_text="After the last reports").wait_for()
    panel.get_by_role("button", name=_text(row["previous"]["value"], "MMbbl"), exact=True).first.click()
    panel.get_by_text("Source observation").first.wait_for()


def test_the_record_and_the_backtests_stay_apart(page, base):
    """Two tables, never one. The check runs again on request, and a fingerprint kept elsewhere can be compared."""
    ledger, backtests, d = _open(page, base, "?tab=record", "Estimates made before"), _table(page, "Backtests"), _api(base, "/ledger")
    assert ledger.get_attribute("aria-rowcount") == str(len(d["records"]) + 1) and backtests.get_attribute("aria-rowcount") == str(len(d["backtests"]) + 1)
    with page.expect_response(lambda r: "/api/ledger" in r.url):
        page.get_by_role("button", name="Verify").click()
    page.get_by_role("status").get_by_text(d["check"]["text"]).or_(page.get_by_text(d["check"]["text"])).first.wait_for()
    box = page.get_by_label("A fingerprint you kept")
    assert page.get_by_role("button", name="Compare").is_disabled()
    box.fill("0" * 64)
    box.press("Enter")
    page.locator("[role=status][class*=bad]").wait_for()
    box.fill(d["check"]["fingerprint"][:16])
    box.press("Enter")
    page.locator("[role=status]:not([class*=bad])[class*=state]").wait_for()


def test_every_set_of_models_has_every_fact_or_says_why_not(page, base):
    """Nine facts for each set, and the command to copy. A cell without a figure explains itself."""
    table, d = _open(page, base, "?tab=models", "Models in use"), _api(base, "/monitoring")
    rows = table.locator("tbody tr")
    assert rows.count() == len(d["groups"])
    for i, g in enumerate(d["groups"]):
        cells = _cells(rows.nth(i))
        assert cells[0] == ("Implied demand" if g["id"] == "weekly/product_supplied" else g["name"]) and len(cells) == 12 and all(cells), cells
        for k, text in enumerate(cells):
            if text in {"no outcome", "too few", "none used", "no training"}:
                assert len(rows.nth(i).locator("th, td").nth(k).get_attribute("data-tip") or "") > 30, f"{g['name']}: {text}"
    page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=base)
    rows.first.get_by_text("Copy command").click()
    page.get_by_text("Copied.").first.wait_for()
    assert page.evaluate("navigator.clipboard.readText()") == d["groups"][0]["command"]
    rows.filter(has_text="Tightness score").locator("th").click()
    page.wait_for_url("**model=signals**")
    page.locator("section[data-panel][aria-label='Tightness score']").get_by_text("Nobody publishes a true tightness").first.wait_for()
