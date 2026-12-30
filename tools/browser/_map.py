"""What the tests of the map share: how to open it, and how to wait until it rests."""

from playwright.sync_api import TimeoutError as TooSlow

STATE = """() => {
  const { engine, app } = window.barrelMap, { product, region, freq, at, asOf, mode, refinery, scenario, context, params: { v, layers, measure } } = app.getState();
  return { camera: JSON.stringify(engine.camera.view), selection: JSON.stringify({ product, region, freq, at, asOf, mode, refinery, scenario, context }), address: JSON.stringify({ v, layers, measure }) };
}"""
# The camera rests, and the address has had time to write it down.
RESTING = """() => {
  const now = performance.now(), text = JSON.stringify(window.barrelMap.engine.camera.view), seen = window.seen;
  if (!seen || seen.text !== text) { window.seen = { text, since: now }; return false; }
  return now - seen.since > 900;
}"""
# The old mode has faded out and the new one stands alone.
BLENDED = "(mode) => { const { engine } = window.barrelMap; return engine.mode === mode && Object.entries(engine.mix).every(([m, share]) => share === (m === mode ? 1 : 0)); }"
ENGINE = "() => { const { engine: e } = window.barrelMap; return JSON.stringify({ mode: e.mode, mix: e.mix, stats: e.stats, quality: e.quality }); }"


def wait(page, script, what, **more):
    """Wait, and if it takes too long, say what the map was doing."""
    try:
        page.wait_for_function(script, **more)
    except TooSlow as cause:
        raise AssertionError(f"{what} did not happen in time: {page.evaluate(ENGINE)}") from cause


def rest(page):
    # What an earlier wait saw would count a camera as resting before its flight has drawn the first picture.
    page.evaluate("window.seen = null")
    wait(page, RESTING, "A resting camera")


def blend(page, mode, step):
    wait(page, BLENDED, f"{step}: the end of the blend", arg=mode)


def open_map(page, base, query=""):
    page.goto(f"{base}/map{query}")
    page.wait_for_function("window.barrelMap?.engine", timeout=30_000)
    page.locator("section[aria-label=Map]:not([aria-busy])").wait_for(timeout=45_000)
    rest(page)
