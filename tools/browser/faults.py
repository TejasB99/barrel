"""One part of the screen breaks. The rest goes on, and the reader is told."""

import re

# The tests break the strip and refuse an answer on purpose.
ALLOW = ("Cannot read properties of undefined", "422")
#: The strip asks for one period, and the workbook for many.
STRIP = re.compile(r"/api/balance\?(?:.*&)?periods=1(?:&|$)")


def test_a_fault_in_the_strip_leaves_the_screen_alone(page, base):
    """An answer without its lines breaks the balance strip. The workbook stays, and the next region brings the strip back."""
    broken = {"on": True}

    def answer(route):
        if not broken["on"]:
            return route.fallback()
        reply = route.fetch()
        route.fulfill(response=reply, json={k: v for k, v in reply.json().items() if k != "rows"})

    page.route(STRIP, answer)
    page.goto(f"{base}/balance")
    page.get_by_role("alert").get_by_text("The balance strip stopped working.").wait_for()
    page.get_by_role("treegrid", name=re.compile("East Coast")).wait_for()
    broken["on"] = False
    page.get_by_role("combobox", name=re.compile("^Region")).click()
    page.get_by_role("option", name="Midwest (PADD 2)", exact=True).click()
    page.get_by_role("region", name="Balance", exact=True).get_by_text("Opening").wait_for()


def test_two_first_calls_that_collide_do_not_stop_the_screen(page, base):
    """Right after a start the server can refuse a sound request once. The page asks again by itself, and the reader sees figures and no words of the machine."""
    refused = []

    def answer(route):
        if refused or STRIP.search(route.request.url):
            return route.fallback()
        refused.append(route.request.url)
        route.fulfill(status=422, json={"error": "cannot reindex on an axis with duplicate labels"})

    page.route(re.compile(r"/api/balance\?"), answer)
    page.goto(f"{base}/balance")
    page.get_by_role("treegrid", name=re.compile("East Coast")).wait_for()
    assert refused and not page.get_by_text("cannot reindex").count()
