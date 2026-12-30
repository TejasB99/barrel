"""Visit a finished site as a reader would, and say what is wrong with it.

    python tools/site/visit.py output/site                                    as at Cloudflare
    python tools/site/visit.py output/site --host github --base barrel        as at GitHub Pages
    python tools/site/visit.py output/site --trip screens --trip phone        only some trips
    python tools/site/visit.py output/site --trip speed                       how fast the first picture stands

The site is served on this computer by ``serve.py``, which copies the rules of the chosen host. Each trip starts in a fresh
browser with an empty cache:

    screens     every screen opens from saved answers alone, without an error and without a request to another host
    markets     every product and every region at the top, on the screens that depend on them
    clicks      the first click on each tab and switch: nothing that a reader tries first may wait for the engine
    map         the four looks of the map, and a change of region
    engine      a scenario with other figures, a past date and the source of a figure: the engine works them out
    phone       every screen in a small window
    offline     the connection is cut after the first visit
    news        a new version of the site comes out while the page is open
    speed       the first picture on a normal connection (10 Mbit/s, 40 ms), with an empty cache

A screen may ask the engine only for what ``requests.json`` allows. For anything else, add a line to its list "saved".
Pictures go to ``output/site-pictures``. Exit code 1 means that something is wrong. Needs Playwright.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import shutil
import statistics
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable, Iterator
from urllib.parse import parse_qsl, urlsplit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

from playwright.sync_api import Browser, BrowserContext, Page, sync_playwright  # noqa: E402
from playwright.sync_api import TimeoutError as TooLate  # noqa: E402

from serve import serving  # noqa: E402

GPU = ["--use-angle=d3d11", "--ignore-gpu-blocklist", "--enable-gpu"] if os.name == "nt" else ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]
ALLOWED = json.loads((HERE / "requests.json").read_text(encoding="utf-8"))["engine"]
DESK, PHONE = {"width": 1440, "height": 900}, {"width": 390, "height": 844}
#: Nothing loads any more, for a moment.
CALM = """() => {
  const now = performance.now(), busy = document.documentElement.dataset.busy !== 'false' || !!document.querySelector('main [aria-busy=true]') || document.fonts.status !== 'loaded';
  if (busy) window.__calm = undefined; else window.__calm ??= now;
  return !busy && now - window.__calm > 500;
}"""
#: What the map says when it cannot show itself, or nothing.
GONE = "() => document.querySelector('[aria-label=Map] > div > [role=status] > p > b')?.parentElement.innerText ?? ''"
MOVE = "to => { history.pushState(null, '', to); dispatchEvent(new PopStateEvent('popstate')); }"


def may_calculate(key: str) -> bool:
    """Whether a screen may ask the engine for this."""
    address = key.split(" ", 1)[1] if key.split(" ", 1)[0] in {"POST", "PUT", "DELETE", "PATCH"} else key
    parts = urlsplit(address.split(" {")[0])
    asked = dict(parse_qsl(parts.query))
    fits = lambda paths: any(parts.path == p or parts.path.startswith(p + "/") for p in paths)
    return "as_of" in asked or "at" in asked or fits(ALLOWED["calculates"]) or fits(ALLOWED["own"]) or fits(ALLOWED["rare"])


class Visit:
    """One fresh browser window that notices what goes wrong."""

    def __init__(self, browser: Browser, address: str, size: dict[str, int], **more: Any):
        self.address, self.faults = address, []
        self.context: BrowserContext = browser.new_context(viewport=size, reduced_motion="reduce", accept_downloads=True, **more)
        self.page: Page = self.context.new_page()
        self.page.set_default_timeout(30_000)
        host = urlsplit(address).netloc
        # A program that calls home would show here, whatever it asks for.
        self.context.on("request", lambda r: self.say(f"asks another host: {r.url[:120]}") if urlsplit(r.url).scheme in {"http", "https", "ws", "wss"} and urlsplit(r.url).netloc != host else None)
        self.page.on("console", lambda m: self.say(f"console: {m.text[:260]}") if m.type == "error" else None)
        self.page.on("pageerror", lambda e: self.say(f"script: {str(e)[:260]}"))
        self.page.on("response", lambda r: self.say(f"{r.status} from {r.url.removeprefix(address)[:160]}") if r.status >= 400 else None)
        self.where, self.quiet = "", ()

    def say(self, text: str) -> None:
        if not any(q in text for q in self.quiet):
            self.faults.append(f"{self.where}: {text}" if self.where else text)

    @contextlib.contextmanager
    def expecting(self, *texts: str) -> Iterator[None]:
        """Faults that a step causes on purpose."""
        old, self.quiet = self.quiet, (*self.quiet, *texts)
        yield
        self.quiet = old

    def open(self, path: str, inside: bool = False) -> None:
        """Open an address, or move there inside the running application as a click does."""
        self.where = path
        if inside:
            self.page.evaluate(MOVE, urlsplit(self.address).path + path)
            self.page.wait_for_timeout(250)
        else:
            self.page.goto(self.address + path, wait_until="load")
        self.calm()

    def calm(self, seconds: float = 60) -> None:
        try:
            self.page.wait_for_function(CALM, timeout=seconds * 1000, polling=100)
        except Exception:  # noqa: BLE001 - a page that never settles is a fault by itself
            self.say(f"still loading after {seconds:.0f} seconds")

    def asked(self) -> list[tuple[str, str]]:
        """What the page asked for since the last call, and who answered: the saved files, the engine or nobody."""
        return [tuple(x) for x in self.page.evaluate("() => (window.barrelAsked ?? []).splice(0)")]

    def check_answers(self, strictly: bool = False) -> None:
        """With ``strictly`` nothing at all may need the engine: a visitor would load 20 MB before the first figure."""
        for key, source in self.asked():
            if source != "saved" and (strictly or not may_calculate(key)):
                self.say(f"nobody saved {key[:260]}")

    def check_page(self) -> None:
        """Errors in the text of the page, a map that gave up, and a page that is wider than its window."""
        if gone := self.page.evaluate(GONE):
            self.say(f"the map says: {gone[:200]}")
        for title in self.page.locator("[role=alert] strong").all_inner_texts():
            self.say(f"shows an error: {title} {' '.join(self.page.locator('[role=alert]').first.inner_text().split())[:200]}")
        wide = self.page.evaluate("() => document.documentElement.scrollWidth - innerWidth")
        if wide > 0:
            self.say(f"is {wide} px wider than the window")

    def picture(self, folder: Path | None, name: str) -> None:
        if folder is None:
            return
        folder.mkdir(parents=True, exist_ok=True)
        self.page.screenshot(path=str(folder / f"{name}.png"))

    def close(self) -> None:
        self.context.close()


# -- the trips ---------------------------------------------------------------------------------------------------------
def screens_of(site: Path) -> list[str]:
    return sorted(f.stem for f in site.glob("*.html") if f.stem not in {"index", "404"})


def screens(t: "Trip") -> None:
    """Each screen by its own address, as somebody opens it who got a link."""
    for screen in screens_of(t.site):
        v = t.visit()
        v.open(f"/{screen}")
        v.check_answers(strictly=True)
        v.check_page()
        if screen not in v.page.url or " | BARREL" not in v.page.title():
            v.say(f"the address became {v.page.url}, with the title {v.page.title()!r}")
        v.page.wait_for_load_state("networkidle")                        # the map fetches some files late, such as the counties
        v.page.wait_for_timeout(700)
        v.picture(t.pictures, f"screen-{screen}")
        t.end(v)


def markets(t: "Trip") -> None:
    """The product, the region and the frequency at the top. All of them are saved for the latest date."""
    v = t.visit()
    v.open("/balance")
    meta = v.page.evaluate("() => JSON.parse(document.getElementById('barrel-meta').textContent)")
    pairs = [(p["id"], r) for p in meta["products"] for r in (*p["monthly_regions"], *p["weekly_regions"], *p["stock_regions"])]
    pairs = list(dict.fromkeys(pairs))
    chosen = pairs if t.all else [x for x in pairs if x[0] in {"DISTILLATE", "GASOLINE", "CRUDE", "JET", "ULSD", "ETHANOL"} and x[1] in {"US", "P1", "P3", "P5", "P1A"}]
    screens = [s for s in ("overview", "balance", "inventories", "flows", "map") if (t.site / f"{s}.html").exists()]
    tabs = {"signals": ("tightness", "regimes", "similar", "anomalies"), "forecasts": ("next", "outlook", "balance", "accuracy")}
    for product, region in chosen:
        for f in "MW":
            for screen in screens:
                if f == "W" and screen in {"overview", "flows", "map"}:
                    continue
                v.open(f"/{screen}?p={product}&r={region}" + ("&f=W" if f == "W" else ""), inside=True)
                v.check_answers()
        for screen, names in tabs.items():
            for tab in names:
                v.open(f"/{screen}?p={product}&r={region}&f=W&tab={tab}", inside=True)
                v.check_answers()
    print(f"   {len(chosen)} markets")
    t.end(v)


#: What a reader clicks first, by screen. Whoever adds a tab or a switch adds it here, and its request to ``requests.json``.
CLICKS = {
    "overview": ("Morning brief", "Watchlist"),
    "flows": ("History", "Share", "Route", "Trade with other countries", "United States", "Map", "Pipeline"),
    "inventories": ("Against average", "Days of supply", "10 years", "All", "Products", "Products by region", "Charts"),
    "refineries": ("Process model", "Economics", "Calibration", "Estimated output"),
    "prices": ("$/bbl", "$/gal", "c/gal", "Arbitrage"),
    "forecasts": ("Outlook", "Forward balance", "Accuracy", "Record", "Models", "2 years", "5 years"),
    "signals": ("Anomalies", "Regimes", "Similar periods", "Parts", "Since 2010"),
    "specs": ("Refineries", "Stations", "Grades", "Dates", "This blend", "Year on year"),
    "data": ("Coverage", "Checks", "Revisions", "Methods"),
}


def clicks(t: "Trip") -> None:
    """The first click on a screen shows its figures at once. Without a saved answer the reader would load 20 MB and wait ten seconds for them."""
    v = t.visit()
    v.open("/overview")
    main = v.page.locator("main")
    for screen, names in CLICKS.items():
        for name in names if (t.site / f"{screen}.html").exists() else ():
            v.open(f"/{screen}", inside=True)
            v.asked()
            v.where = f"/{screen}, {name}"
            main.get_by_role("tab", name=name, exact=True).or_(main.get_by_role("radio", name=name, exact=True)).first.click()
            v.page.wait_for_timeout(250)
            v.calm()
            v.check_answers(strictly=True)
            v.check_page()
    # A place on the map opens the panel of its region, a figure of the balance strip its source, and an example of the assistant its answer.
    v.open("/map", inside=True)
    v.page.get_by_role("combobox", name="Find a place on the map").click()
    v.page.get_by_role("option").first.click()
    v.page.get_by_role("complementary").get_by_text("ending stocks").first.wait_for()
    v.open("/balance", inside=True)
    v.page.get_by_role("region", name="Balance", exact=True).get_by_role("button").first.click()
    v.page.get_by_role("complementary", name="Where this number comes from").get_by_text("Dates and status").wait_for()
    v.open("/assistant", inside=True)
    main.get_by_role("link", name="Which markets are tightest?").first.click()
    main.get_by_text("What this rests on").first.wait_for()
    v.calm()
    v.check_answers(strictly=True)
    v.check_page()
    t.end(v)


def map(t: "Trip") -> None:
    """Four looks of one map, and a region that somebody chooses."""
    v = t.visit()
    v.open("/map")
    for mode in ("hex", "terminal", "fundamentals", "flows"):
        v.open(f"/map?map={mode}", inside=True)
        v.page.wait_for_function("() => window.barrelMap?.engine?.isReady", timeout=60_000)
        v.page.wait_for_timeout(1200)
        v.check_answers()
        v.check_page()
        v.picture(t.pictures, f"map-{mode}")
    # Somebody chooses the Gulf Coast at the top. The panel, the strip and the address follow.
    v.open("/map", inside=True)
    before = v.page.get_by_role("region", name="Balance", exact=True).inner_text()
    v.page.get_by_role("combobox", name="Region").or_(v.page.get_by_role("button", name=re.compile("^Region"))).first.click()
    v.page.get_by_role("option", name=re.compile("Gulf Coast")).first.click()
    v.page.wait_for_url(re.compile(r"[?&]r=P3"))
    v.calm()
    v.check_answers()
    if v.page.get_by_role("region", name="Balance", exact=True).inner_text() == before:
        v.say("the balance strip did not follow the region")
    v.picture(t.pictures, "map-gulf")
    t.end(v)


def engine(t: "Trip") -> None:
    """What nobody saved. The engine loads once and then answers in the browser."""
    if not (t.site / "engine").exists():
        print("   left out: this site has no engine")
        return
    v = t.visit()
    start = time.monotonic()
    v.open("/balance")
    v.open("/balance?at=2026-06-30", inside=True)
    v.calm(120)
    first = time.monotonic() - start
    v.check_page()
    v.check_answers()
    v.picture(t.pictures, "engine-past")
    start = time.monotonic()
    v.open("/balance?at=2026-05-31", inside=True)
    print(f"   first answer after {first:.1f} s, the next one after {time.monotonic() - start:.1f} s")
    # A click on a figure of that month opens its source.
    v.page.locator("[role=treegrid] tbody tr[data-row]", has_text="Ending stocks").first.locator("[data-col='2']").click()
    v.page.get_by_role("complementary", name="Where this number comes from").get_by_text("Source observation").first.wait_for(timeout=120_000)
    v.check_page()
    # A scenario with a figure of the reader's own.
    v.open("/scenarios?p=GASOLINE&r=P1", inside=True)
    v.calm(120)
    inputs, headline = v.page.get_by_role("region", name="Inputs of the scenario"), v.page.locator("[aria-live=polite] p").first
    before = headline.inner_text()
    v.asked()
    inputs.locator("li button[aria-expanded]", has_text="Refinery outage").first.click()
    size = inputs.get_by_label("Crude capacity", exact=True)
    size.fill("450")
    size.press("Enter")
    v.page.wait_for_function("old => { const box = document.querySelector('[aria-live=polite]'); return box.ariaBusy !== 'true' && box.querySelector('p').textContent !== old; }", arg=before, timeout=120_000)
    v.calm(120)
    if not any(key.startswith("POST /api/scenario/run") and source == "engine" for key, source in v.asked()):
        v.say("the engine did not run the changed scenario")
    v.check_page()
    v.picture(t.pictures, "engine-scenario")
    t.end(v)


def phone(t: "Trip") -> None:
    """Every screen in the window of a phone. Nothing may be wider than the screen, and the navigation must open."""
    v = t.visit(PHONE, device_scale_factor=2, is_mobile=True, has_touch=True)
    v.open("/")
    v.page.get_by_role("button", name="Screens").click()
    v.page.get_by_role("navigation", name="Screens").get_by_role("link", name="Inventories").click()
    v.page.wait_for_url(re.compile("/inventories"))
    v.calm()
    for screen in screens_of(t.site):
        v.open(f"/{screen}", inside=True)
        v.check_page()
        v.picture(t.pictures, f"phone-{screen}")
    t.end(v)


def offline(t: "Trip") -> None:
    """The connection breaks. What is on screen stays, and the rest says why it is missing."""
    v = t.visit()
    v.open("/overview")
    v.context.set_offline(True)
    with v.expecting("ERR_INTERNET_DISCONNECTED", "Failed to fetch", "dynamically imported module", "Unable to preload CSS", "NetworkError"):
        text = v.page.locator("main").inner_text()
        v.open("/inventories", inside=True)
        words = v.page.locator("main").inner_text()
        if "internet connection" not in words:
            v.say(f"does not say that the connection is gone: {' '.join(words.split())[:160]}")
        v.picture(t.pictures, "offline")
        v.context.set_offline(False)
        with contextlib.suppress(TooLate):          # the screen can come back by itself, and then the button is gone
            v.page.get_by_role("button", name="Try again").first.click(timeout=10_000)
        with contextlib.suppress(TooLate):          # a slow computer is still calm for a moment after the click
            v.page.wait_for_function("() => document.querySelector('main')?.innerText.includes('Inventories')", timeout=60_000)
        v.calm()
    if "Inventories" not in v.page.locator("main").inner_text() or len(text) < 200:
        v.say("did not come back with the connection")
    t.end(v)


def news(t: "Trip") -> None:
    """The site is published again while somebody reads it. The old answers are gone, and the page must find the new ones by itself."""
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "site"
        shutil.copytree(t.site, copy, ignore=shutil.ignore_patterns("engine", "geo"))
        shutil.copytree(t.site / "geo", copy / "geo")
        with serving(copy, t.base, t.host) as address:
            v = t.visit(address=address)
            v.open("/balance")
            path = copy / "snapshot" / "status.json"
            status = json.loads(path.read_text(encoding="utf-8"))
            os.replace(copy / "snapshot" / status["saved"], copy / "snapshot" / "v20991231T000000Z-newer")
            path.write_text(json.dumps({**status, "saved": "v20991231T000000Z-newer"}), encoding="utf-8")
            with v.expecting("404"):
                v.open("/inventories", inside=True)
                v.page.get_by_text("New data has arrived").wait_for()
                v.calm()
            v.check_page()
            v.check_answers()
            t.end(v)


#: The first picture stands when the figures of the first screen and the land of the map are there.
FIGURES = "() => document.querySelectorAll('main table tbody tr, main [role=row]').length > 6 && !document.querySelector('main [aria-label=Loading]')"
LAND = f"() => window.barrelMap?.engine?.isReady === true || ({GONE})() !== ''"
NORMAL = {"offline": False, "latency": 40, "downloadThroughput": 10 * 1024 * 1024 / 8, "uploadThroughput": 5 * 1024 * 1024 / 8}


@contextlib.contextmanager
def before_others() -> Iterator[Callable[[], None]]:
    """Let the browser and this server go before other programs while something is timed. On a computer that runs thirty other jobs, the time
    would otherwise tell of them. Gives a function to call when a window has opened: it moves the window's new process to the front at once."""
    try:
        import psutil
    except ImportError:
        psutil = None
    if psutil is None or os.name != "nt":
        yield lambda: None
        return
    over = threading.Event()

    def push() -> None:
        for p in (psutil.Process(), *psutil.Process().children(recursive=True)):
            with contextlib.suppress(psutil.Error):
                if p.nice() != psutil.HIGH_PRIORITY_CLASS:
                    p.nice(psutil.HIGH_PRIORITY_CLASS)

    def keep() -> None:
        while not over.wait(0.05):
            push()

    worker = threading.Thread(target=keep, daemon=True)
    worker.start()
    try:
        yield push
    finally:
        over.set()
        worker.join()


#: A fixed piece of arithmetic. The work of the thread against the time on the clock says how much of a processor the page got.
ARITHMETIC = "() => { const t = performance.now(); let x = 0; for (let i = 0; i < 6e7; i++) x = (x * 31 + i) | 0; return performance.now() - t + (x & 0); }"


def speed(t: "Trip") -> None:
    """The time from the click to the first picture, several times, each with an empty cache. The middle one counts."""
    with before_others() as push:
        _speed(t, push)


def _speed(t: "Trip", push: Callable[[], None]) -> None:
    times: list[tuple[float, float, float, int]] = []
    spent: list[float] = []
    share: list[float] = []
    for _ in range(t.repeat):
        v = t.visit()
        push()
        line = v.context.new_cdp_session(v.page)
        line.send("Performance.enable", {"timeDomain": "threadTicks"})
        work = lambda: next(m["value"] for m in line.send("Performance.getMetrics")["metrics"] if m["name"] == "TaskDuration") * 1000
        line.send("Network.enable")
        line.send("Network.setCacheDisabled", {"cacheDisabled": False})
        line.send("Network.emulateNetworkConditions", NORMAL)
        received = [0]
        line.on("Network.loadingFinished", lambda e: received.__setitem__(0, received[0] + int(e.get("encodedDataLength", 0))))
        v.page.goto(v.address + "/", wait_until="commit")
        now = lambda: v.page.evaluate("() => performance.now()") / 1000
        v.page.wait_for_function("() => document.querySelector('main') !== null", polling=30)
        frame = now()
        v.page.wait_for_function(FIGURES, polling=30, timeout=60_000)
        figures = now()
        v.page.wait_for_function(LAND, polling=30, timeout=60_000)
        land = now()
        v.check_page()
        times.append((frame, figures, land, received[0]))
        spent.append(work())
        v.picture(t.pictures, "speed")
        before = work()
        clock = v.page.evaluate(ARITHMETIC)
        share.append(min(1, (work() - before) / clock))
        t.end(v)
    middle = [statistics.median(x[i] for x in times) for i in range(4)]
    print(f"   frame {middle[0]:.2f} s, figures {middle[1]:.2f} s, land of the map {middle[2]:.2f} s, {middle[3] / 1e6:.2f} MB until then")
    print("   each time:", "; ".join(f"{a:.2f} {b:.2f} {c:.2f}" for a, b, c, _ in times))
    print(f"   the page worked {statistics.median(spent):.0f} ms until then, and it got {statistics.median(share):.0%} of a processor")
    if max(middle[1], middle[2]) > t.limit:
        t.faults.append(f"The first picture stands after {max(middle[1], middle[2]):.2f} s. The limit is {t.limit:.0f} s.")


TRIPS: dict[str, Callable[["Trip"], None]] = {f.__name__: f for f in (screens, markets, clicks, map, engine, phone, offline, news, speed)}


class Trip:
    def __init__(self, browser: Browser, site: Path, address: str, base: str, host: str, pictures: Path | None, every: bool, repeat: int, limit: float):
        self.browser, self.site, self.address, self.base, self.host, self.pictures, self.all, self.repeat, self.limit = browser, site, address, base, host, pictures, every, repeat, limit
        self.faults: list[str] = []

    def visit(self, size: dict[str, int] = DESK, address: str = "", **more: Any) -> Visit:
        return Visit(self.browser, address or self.address, size, **more)

    def end(self, v: Visit) -> None:
        self.faults += v.faults
        v.close()


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("site", type=Path)
    p.add_argument("--base", default="/")
    p.add_argument("--host", choices=("cloudflare", "github"), default="cloudflare")
    p.add_argument("--trip", action="append", choices=sorted(TRIPS), help="only this one; repeat it for several (default: all of them)")
    p.add_argument("--all", action="store_true", help="markets: every product and region, not only the main ones")
    p.add_argument("--repeat", type=int, default=5, help="speed: how often")
    p.add_argument("--limit", type=float, default=3, help="speed: seconds for the first picture")
    p.add_argument("--pictures", type=Path, default=ROOT / "output" / "site-pictures")
    p.add_argument("--no-pictures", action="store_true", help="take none. Without a graphics chip, as at GitHub, one picture of the map takes more than half a minute")
    args = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    faults: list[str] = []
    with serving(args.site, args.base, args.host) as address, sync_playwright() as play:
        browser = play.chromium.launch(args=GPU)
        for name in args.trip or TRIPS:
            start, t = time.monotonic(), Trip(browser, args.site, address, args.base, args.host, None if args.no_pictures else args.pictures, args.all, args.repeat, args.limit)
            print(name, flush=True)
            try:
                TRIPS[name](t)
            except Exception as e:  # noqa: BLE001 - the other trips still say something
                t.faults.append(f"{type(e).__name__}: {str(e).splitlines()[0][:300]}")
            found = list(dict.fromkeys(t.faults))
            for line in found[:25]:
                print(f"   FAIL {line}")
            if len(found) > 25:
                print(f"   and {len(found) - 25} more")
            print(f"   {'ok' if not found else f'{len(found)} faults'}, {time.monotonic() - start:.0f} s", flush=True)
            faults += found
        browser.close()
    print("The site is in order." if not faults else f"{len(faults)} faults.")
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
