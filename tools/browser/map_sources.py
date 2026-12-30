"""The window "Sources of the map": every file behind the map with each of its sources, edition and licence, and a list that cannot be loaded."""

ALLOW = ("503", "Service Unavailable")


def _open(page, base):
    """Through the button that a reader uses. The map may still be drawing behind it."""
    page.goto(f"{base}/map")
    page.get_by_role("button", name="Sources", exact=True).click(timeout=60_000)
    return page.get_by_role("dialog", name="Sources of the map")


def _loaded(window):
    window.get_by_role("rowheader", name="Hex World").wait_for()


def test_the_window_shows_every_source_of_every_map_file(page, base):
    manifest = page.request.get(f"{base}/geo/manifest.json").json()
    window = _open(page, base)
    _loaded(window)
    parts = window.locator("tbody").filter(has=page.locator("th[scope=rowgroup]"))
    assert parts.count() == len(manifest["layers"]) >= 30
    for part, layer in zip(parts.all_inner_texts(), manifest["layers"]):
        missing = [text for s in layer["sources"] for text in (s["source"], s["vintage"], s["licence"], s.get("citation", "")) if text not in part]
        assert layer["title"] in part and not missing, f"{layer['title']}: the window leaves out {missing}"
    said = window.inner_text()
    assert all(credit in said for credit in manifest["attribution"]), "a credit is missing"
    for name in ("Atlantic hurricane database (HURDAT2)", "National Land Cover Database", "Platform structures", "Tight oil and shale gas plays"):
        assert name in said


def test_a_list_that_does_not_load_says_so_and_loads_again(page, base):
    failed = []

    def answer(route):
        failed.append(1)
        route.fulfill(status=503, body="busy") if len(failed) == 1 else route.continue_()

    page.route("**/geo/manifest.json", answer)
    window = _open(page, base)
    window.get_by_text("The list of sources did not load").wait_for()
    window.get_by_role("button", name="Try again").click()
    _loaded(window)
    assert len(failed) == 2, "one try failed, and the button made the second"
