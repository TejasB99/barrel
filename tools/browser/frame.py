"""The frame around every screen: keys, search, a past date, and a file or a server that is gone. `shell.py` tests the address."""

import re
from urllib.parse import parse_qs, urlsplit

# The last three tests take a file away or switch the server off.
ALLOW = ("404", "Failed to fetch dynamically imported module", "preload CSS", "ERR_FAILED")
#: The code of one screen, in a production build and on a development server.
SCREEN = re.compile(r"/assets/inventories-[\w-]+\.js|/src/workspaces/inventories/index\.tsx")


def _query(page) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(page.url).query).items()}


def _open(page, base, address="/balance"):
    page.goto(base + address)
    page.get_by_role("treegrid").wait_for()
    page.wait_for_function("document.documentElement.dataset.busy === 'false'")


def _inventories(page):
    return page.locator("main section[aria-label=Inventories]")


def test_keys_open_screens_and_step_through_the_months(page, base):
    """G and a letter open a screen, the brackets move one month, and the question mark lists every key."""
    _open(page, base)
    page.keyboard.press("g")
    page.keyboard.press("i")
    _inventories(page).wait_for()
    page.keyboard.press("g")
    page.keyboard.press("s")
    page.get_by_role("treegrid").wait_for()
    page.keyboard.press("[")
    page.wait_for_url(re.compile(r"[?&]at=\d{4}-\d{2}-\d{2}"))
    page.keyboard.press("]")
    page.wait_for_url(lambda url: "at=" not in url)
    page.keyboard.press("?")
    sheet = page.get_by_role("dialog", name="Keyboard shortcuts")
    sheet.get_by_text("Back one month").wait_for()
    page.keyboard.press("Escape")
    sheet.wait_for(state="hidden")


def test_search_opens_a_region_and_its_panel(page, base):
    """The slash moves to the search box. A region opens beside the screen, and Esc closes it."""
    _open(page, base)
    page.keyboard.press("/")
    page.keyboard.type("midwest")
    page.get_by_role("option", name=re.compile("Midwest")).first.wait_for()
    page.keyboard.press("Enter")
    panel = page.get_by_role("complementary", name="Midwest (PADD 2)")
    panel.get_by_text("ending stocks").first.wait_for()
    assert _query(page)["r"] == "P2"
    page.keyboard.press("Escape")
    panel.wait_for(state="hidden")


def test_the_keyboard_can_skip_the_menus(page, base):
    """The first Tab offers a way past the top bar, the strip and the navigation. The next one is inside the screen."""
    _open(page, base)
    page.keyboard.press("Tab")
    link = page.get_by_role("button", name="Skip the menus")
    assert link.evaluate("e => e === document.activeElement && getComputedStyle(e).clipPath === 'none'"), "Nobody can see where the keyboard is"
    page.keyboard.press("Enter")
    page.keyboard.press("Tab")
    assert page.evaluate("() => document.querySelector('main').contains(document.activeElement) && document.activeElement !== document.querySelector('main')")


def test_esc_in_the_search_box_leads_back_to_the_same_cell(page, base):
    """A look into the search box must not cost the reader their place in the table."""
    _open(page, base)
    grid = page.get_by_role("treegrid")
    grid.focus()
    for key in ("ArrowDown", "ArrowDown", "ArrowRight"):
        page.keyboard.press(key)
    cell = grid.get_attribute("aria-activedescendant")
    before = page.locator(f"[id='{cell}']").inner_text()
    page.keyboard.press("/")
    page.keyboard.type("hou")
    page.keyboard.press("Escape")
    assert grid.evaluate("e => e === document.activeElement")
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowLeft")
    assert page.locator(f"[id='{grid.get_attribute('aria-activedescendant')}']").inner_text() == before


def test_a_region_comes_before_the_place_of_the_same_name(page, base):
    """The Gulf Coast is a region of the balance and a name on the map. Enter opens the region, on the screen that is open."""
    _open(page, base)
    page.keyboard.press("/")
    page.keyboard.type("gulf coast")
    page.get_by_role("option", name=re.compile("Gulf Coast")).first.wait_for()
    page.keyboard.press("Enter")
    page.get_by_role("complementary", name="Gulf Coast (PADD 3)").wait_for()
    assert urlsplit(page.url).path == "/balance" and _query(page)["r"] == "P3", page.url


def test_a_panel_in_full_screen_says_what_it_is_about(page, base):
    """It covers the title of the screen, so it names the product and the region itself."""
    _open(page, base)
    panel = page.get_by_role("region", name="From opening to closing stocks")
    panel.hover()
    page.wait_for_timeout(200)          # the key belongs to the panel under the pointer from the next frame on
    page.keyboard.press("f")
    panel.get_by_text(re.compile("^Distillate fuel oil, East Coast")).wait_for()
    page.keyboard.press("Escape")
    panel.get_by_text(re.compile("^Distillate fuel oil, East Coast")).wait_for(state="hidden")


def test_a_past_date_hides_what_was_published_later(page, base):
    """On 10 March 2025 the latest monthly balance was the one for December 2024."""
    _open(page, base)
    shown = page.locator("button[aria-label='Choose the month on screen']")
    today = shown.inner_text()
    page.get_by_role("button", name="As of today").click()
    page.get_by_role("textbox", name="Date, as year-month-day").fill("2025-03-10")
    page.keyboard.press("Enter")
    shown.filter(has_text="Dec 2024").wait_for()
    assert _query(page)["asof"] == "2025-03-10"
    page.get_by_role("button", name="As of 10 Mar 2025").click()
    page.get_by_role("button", name="Back to today").click()
    shown.filter(has_text=today).wait_for()
    assert "asof" not in _query(page)


def test_a_day_that_does_not_exist_is_refused(page, base):
    """31 February has the right form, and the server would refuse it. The box says what it needs, and an address with such a day opens today's view and says so."""
    _open(page, base)
    page.get_by_role("button", name="As of today").click()
    box = page.get_by_role("textbox", name="Date, as year-month-day")
    box.fill("2025-02-31")
    page.keyboard.press("Enter")
    page.get_by_role("alert").get_by_text("Type a day from 1 Jan 2000 to today").wait_for()
    assert "asof" not in _query(page)
    _open(page, base, "/balance?asof=2025-02-31&at=2026-99-99")
    page.get_by_role("status").get_by_text('cannot go back to "2025-02-31"').wait_for()
    assert _query(page) == {}


def test_an_address_without_a_screen_says_so(page, base):
    """A screen that does not exist opens the first one, and a message names what is missing."""
    page.goto(f"{base}/nowhere?p=GASOLINE")
    page.get_by_role("status").get_by_text("There is no screen called nowhere.").wait_for()
    assert urlsplit(page.url).path == "/overview" and _query(page)["p"] == "GASOLINE", page.url


def test_a_page_left_open_during_an_update_loads_the_new_version(page, base):
    """The files of the old version are gone. The page loads itself again, once, and the address keeps the view."""
    gone, loads = {"on": False}, []
    page.route(SCREEN, lambda route: route.fulfill(status=404) if gone["on"] else route.fallback())
    _open(page, base, "/balance?p=GASOLINE&r=P3")
    gone["on"] = True

    def asked(request):
        if request.is_navigation_request():         # the page itself: from here on the new version is there
            loads.append(request.url)
            gone["on"] = False

    page.on("request", asked)
    page.get_by_role("link", name="Inventories").click()
    _inventories(page).wait_for()
    query = _query(page)
    assert len(loads) == 1 and urlsplit(page.url).path == "/inventories" and (query["p"], query["r"]) == ("GASOLINE", "P3"), (loads, page.url)


def test_a_missing_file_ends_in_a_message_and_not_in_a_loop(page, base):
    """The page looks for a new version once. After that it says what is wrong, and the other screens still work."""
    loads = []
    page.route(SCREEN, lambda route: route.fulfill(status=404))
    _open(page, base)
    page.on("load", lambda _: loads.append(page.url))
    page.get_by_role("link", name="Inventories").click()
    page.get_by_text("The file for this screen is missing").wait_for()
    page.wait_for_timeout(1500)
    assert len(loads) == 1, loads
    page.get_by_role("link", name="Supply and demand").click()
    page.get_by_role("treegrid").wait_for()


def test_the_figures_come_back_with_the_server(page, base):
    """The server restarts while the reader asks for another region. Nobody has to press a button."""
    _open(page, base)
    page.route("**/api/**", lambda route: route.abort())
    page.get_by_role("combobox", name=re.compile("^Region")).click()
    page.get_by_role("option", name="Midwest (PADD 2)", exact=True).click()
    page.get_by_role("main").get_by_text("BARREL's server is not responding").first.wait_for()
    page.unroute("**/api/**")
    page.get_by_role("treegrid", name=re.compile("Midwest")).wait_for()
    page.get_by_role("region", name="Balance", exact=True).get_by_text("Opening").wait_for()


def test_without_a_server_the_page_stays_and_says_so(page, base):
    """Loading the page again would leave the user with nothing, so it waits until the server answers."""
    _open(page, base)
    page.route("**/*", lambda route: route.abort())
    page.get_by_role("link", name="Inventories").click()
    main = page.get_by_role("main")
    main.get_by_text("BARREL's server is not responding").wait_for()
    page.unroute("**/*")
    main.get_by_role("button", name="Try again").click()
    _inventories(page).wait_for()
