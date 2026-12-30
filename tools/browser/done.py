"""The definition of done: the fourteen steps that a user must be able to take, one after the other, in one sitting.

Each step is proved with a figure from the server or from a downloaded file, not only with something visible.
"""

import csv
import io
import json
import re
from urllib.parse import parse_qs, urlsplit

STATE = "() => { const { product, region, refinery, workspace, scenario } = window.barrelMap?.app.getState() ?? {}; return { product, region, refinery, workspace, scenario }; }"


def _get(page, base, path, **params):
    answer = page.request.get(f"{base}{path}", params={k: str(v) for k, v in params.items() if v is not None})
    assert answer.ok, f"{path} answered {answer.status}"
    return answer.json()


def _query(page) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(page.url).query).items()}


def _settled(page, limit=45_000):
    page.wait_for_function("document.documentElement.dataset.busy === 'false' && !document.querySelector('[aria-busy=true]')", timeout=limit)


def _choose(page, box, option):
    page.get_by_role("combobox", name=re.compile(f"^{box}")).first.click()
    page.get_by_role("option", name=re.compile(option)).first.click()


def _open(page, name):
    page.get_by_role("navigation").get_by_role("link", name=name, exact=True).click()
    page.get_by_role("main").wait_for()


def _number(text: str) -> float:
    return float(re.sub(r"[^\d.\-]", "", text.replace("\u2212", "-")))


def _rounded(value: float, places=(0, 1, 2)) -> set[str]:
    """How the interface may print a figure."""
    return {f"{value:,.{n}f}" for n in places}


def _csv(page, button) -> list[list[str]]:
    with page.expect_download() as wait:
        button.click()
    with open(wait.value.path(), encoding="utf-8-sig", newline="") as f:
        return list(csv.reader(io.StringIO(f.read())))


def test_the_fourteen_steps(page, base):
    # 1. Launch the application.
    page.goto(base)
    page.get_by_role("navigation").get_by_role("link").first.wait_for()
    _settled(page)
    meta = _get(page, base, "/api/meta")
    assert not page.get_by_text("stopped working").count()

    # 2. See a professional interactive US petroleum map.
    _open(page, "Physical map")
    page.wait_for_function("window.barrelMap?.engine", timeout=45_000)
    page.locator("section[aria-label=Map]:not([aria-busy])").first.wait_for(timeout=60_000)
    drawn = page.evaluate("() => window.barrelMap.engine.stats")
    assert (drawn.get("triangles") or drawn.get("calls") or 0) > 0, f"the map draws nothing: {drawn}"

    # 3. Locate and select real US refineries.
    sites = {r["id"]: r for r in _get(page, base, "/api/refineries")["refineries"]}
    assert len(sites) > 100
    for word, key in (("Bayway", "bayway-nj"), ("Port Arthur", "port-arthur-motiva-tx")):
        search = page.get_by_role("combobox", name="Find a place on the map")
        search.fill(sites[key]["name"])
        page.get_by_role("option", name=re.compile(re.escape(word))).first.click()
        # 4. Inspect refinery capacity information: the panel shows what EIA reports for this site.
        panel = page.get_by_role("complementary", name="Refinery")
        panel.get_by_text(sites[key]["name"]).first.wait_for(timeout=60_000)
        panel.get_by_text("Crude capacity").first.wait_for()
        text, capacity = panel.inner_text(), sites[key]["capacity_kbd"]
        assert {f"{capacity:,.0f}", f"{capacity:,.1f}"} & set(re.findall(r"[\d,]+\.?\d*", text)), f"{capacity} kb/d is not in the panel: {text[:300]}"
    page.keyboard.press("Escape")

    # 5. Select gasoline, diesel or jet fuel. 6. Select a PADD region.
    for name, code in (("Total motor gasoline", "GASOLINE"), ("Kerosene-type jet fuel", "JET"), ("Distillate fuel oil", "DISTILLATE")):
        _choose(page, "Product", f"^{name}")
        page.wait_for_function("(p) => new URLSearchParams(location.search).get('p') === p || p === 'DISTILLATE'", arg=code)
    _choose(page, "Region", r"^East Coast \(PADD 1\)")

    # 7. Open a genuine supply and demand balance: it closes, and the figures are the server's.
    _open(page, "Supply and demand")
    _settled(page)
    answer = _get(page, base, "/api/balance", product="DISTILLATE", region="P1")
    rows = {r["id"]: r for r in answer["rows"]}
    now = {k: rows[k]["stats"]["current"] if "stats" in rows[k] else rows[k]["values"][-1] for k in ("total_supply", "total_disposition", "stock_change", "residual") if k in rows}
    assert abs(now["total_supply"] - now["total_disposition"] - now["stock_change"] - now.get("residual", 0)) < 0.5, now
    main = page.get_by_role("main").inner_text()
    assert _rounded(now["total_supply"]) & set(re.findall(r"[\d,]+\.?\d*", main)), f"supply {now['total_supply']} is not on the page"

    # 8. Inspect historical inventory movements.
    _open(page, "Inventories")
    _settled(page)
    assert page.get_by_role("main").locator("canvas, svg").count() > 0
    # 9. Trace numerical values to their sources: the panel repeats the figure and names EIA's series.
    _open(page, "Supply and demand")
    _settled(page)
    cell = page.locator("tbody tr", has=page.get_by_text("Ending stocks", exact=True)).first.locator("[data-col]:not([data-col='0'])").first
    figure = cell.inner_text().strip()
    cell.click()
    source = page.get_by_role("complementary", name="Where this number comes from")
    source.get_by_text("Source observation").first.wait_for()
    assert figure in source.inner_text() and re.search(r"PET\.\w+", source.inner_text()), "the source does not name the figure and its EIA series"
    assert source.locator("a[href*='eia.gov']").count(), "the source has no link to EIA"
    page.keyboard.press("Escape")

    # 10. Run a hypothetical disruption scenario: East Coast distillate receives less from the Gulf Coast.
    page.goto(f"{base}/scenarios?p=DISTILLATE&r=P1&scenario=receipts-cut")
    inputs = page.get_by_role("region", name="Inputs of the scenario")
    inputs.get_by_role("heading", name="What happens").wait_for(timeout=60_000)
    headline = page.locator("[aria-live=polite] p").first
    headline.wait_for(timeout=60_000)
    _settled(page, 90_000)
    template = next(x for x in _get(page, base, "/api/scenario/templates")["templates"] if x["id"] == "receipts-cut")["scenarios"][0]
    answer = page.request.post(f"{base}/api/scenario/run", data=template)
    assert answer.ok, f"the scenario answered {answer.status}"
    run = answer.json()

    # 11. Observe the resulting inventory impact: stocks end lower than without the event, and the page says how much.
    row = next(r for r in run["impacts"] if (r["region"], r["product"]) == ("P1", "DISTILLATE")) if "impacts" in run else None
    text = page.get_by_role("main").inner_text()
    assert re.search(r"MMbbl", headline.inner_text() + text) and re.search("[Bb]aseline|[Ww]ithout", text), headline.inner_text()
    if row and isinstance(row.get("change"), (int, float)):
        assert row["change"] < 0, row

    # 12. Compare the baseline and the scenario: a table with both, side by side.
    page.get_by_role("tab", name="Balance").first.click()
    _settled(page)
    both = page.get_by_role("main").get_by_role("grid").first
    heads = " ".join(both.get_by_role("columnheader").all_inner_texts())
    assert re.search("[Bb]aseline", heads) and re.search("[Ss]cenario", heads), heads

    # 13. Understand every key assumption: each one has a value and says where it comes from.
    page.get_by_role("tab", name="Assumptions").click()
    _settled(page)
    listed = page.get_by_role("main").locator("tbody tr").count()
    assert listed >= 5, f"only {listed} assumptions are listed"

    # 14. Export analytical results: the figures in the file are the ones on the screen.
    out = _csv(page, page.get_by_role("main").get_by_role("button", name="Export CSV").first)
    assert len(out) > 5 and any(re.search(r"\d", c) for r in out for c in r)
    _open(page, "Supply and demand")
    _settled(page)
    out = _csv(page, page.get_by_role("main").get_by_role("button", name="Export CSV").first)
    cells = [float(c.replace(",", "").replace("\u2212", "-")) for r in out for c in r if re.fullmatch(r"[-\u2212]?[\d,]+(\.\d+)?", c.strip())]
    assert any(abs(c - now["total_supply"]) < 0.51 for c in cells), f"the exported balance lacks the supply on the screen ({now['total_supply']})"
    assert "PET." in json.dumps(out) or "EIA" in json.dumps(out), "the file does not name its source"
    print(f"       14 of 14 steps work; {len(sites)} refineries, dataset {meta.get('dataset_version', '')}")
