"""A refresh publishes new data while BARREL is open: every figure on screen then comes from one dataset."""

import re
from urllib.parse import urlsplit

API, RUN = re.compile(r"^https?://[^/]+/api/"), re.compile(r"/api/scenario/run")
HEADER = "x-barrel-dataset"
#: Later than any real dataset, so only the test decides which one is live.
OLD, NEW = "v20990101T000000Z", "v20990102T000000Z"
NEWS = "New data has arrived. BARREL loads every figure on screen again."


def _publish(page) -> dict:
    """Answers name the dataset that the test calls ``live``. ``asked`` lists every request with the dataset that answered it."""
    state = {"live": OLD, "asked": []}

    def answer(route):
        live = state["live"]
        state["asked"].append((urlsplit(route.request.url).path, live))
        _send(route, live)

    page.route(API, answer)
    return state


def _send(route, version: str, **change) -> None:
    """The real answer of the server under another dataset name. ``change`` replaces parts of it."""
    reply = route.fetch()
    headers = {k: v for k, v in reply.headers.items() if k not in {"content-length", "content-encoding"}}
    if HEADER in headers:
        headers[HEADER] = version
    route.fulfill(response=reply, headers=headers, **({"json": {**reply.json(), **change}} if change else {}))


def _settled(page) -> None:
    page.wait_for_function("document.documentElement.dataset.busy === 'false' && !document.querySelector('[aria-busy=true]')")


def _hear_the_news(page) -> None:
    """Any request brings it. This one asks for the data checks."""
    page.get_by_role("button", name="Data freshness").click()
    page.get_by_text(NEWS).wait_for()


def test_one_new_answer_reloads_every_figure_on_screen(page, base):
    state = _publish(page)
    page.goto(f"{base}/balance?p=GASOLINE&r=P3")
    page.get_by_role("region", name="Balance", exact=True).get_by_text("Opening").wait_for()
    _settled(page)
    before = {path for path, _ in state["asked"]}
    assert {"/api/meta", "/api/balance"} <= before
    state["live"] = NEW
    _hear_the_news(page)
    _settled(page)
    again = {path for path, version in state["asked"] if version == NEW}
    assert before <= again, f"still from the old dataset: {sorted(before - again)}"


def test_a_calculation_that_the_refresh_overtook_is_done_again(page, base):
    """The scenario sets out with the old data. Its answer arrives after the refresh, so it must not stand beside the new figures."""
    state, held, late = _publish(page), [], "This sentence was worked out with the old data."
    page.route(RUN, lambda route: route.fallback() if held else held.append(route))
    with page.expect_request(RUN):
        page.goto(f"{base}/scenarios")
    state["live"] = NEW
    _hear_the_news(page)
    page.keyboard.press("Escape")
    with page.expect_request(RUN) as again:
        _send(held[0], OLD, headline=late)
    assert again.value.url == held[0].request.url and again.value.post_data == held[0].request.post_data
    said = page.locator("[aria-live=polite] p").first
    said.wait_for()
    _settled(page)
    assert said.inner_text() != late and {version for path, version in state["asked"] if RUN.search(path)} == {NEW}
