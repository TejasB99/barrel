"""Take the standard pictures of the map and measure what each one costs to draw.

    python tools/heavy.py -- python tools/map_shots.py --round first
    python tools/heavy.py -- python tools/map_shots.py --round gulf2 --views gulf,houston --mode hex,terminal --size 1440x900

Needs the development server (python tools/dev.py). Pictures go to output/map/ROUND/. The browser uses the real
graphics chip; the first line of output names it, and "SwiftShader" there means the timings prove nothing.

Two times are printed. The first is the chip's own clock, the best of several pictures: compare it with the budget. The
second is the time until the picture is there, the median: other programs on the same computer count in it.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
GPU = ["--use-angle=d3d11", "--ignore-gpu-blocklist", "--enable-gpu"]
CHIP = """() => { const gl = engine.renderer.getContext(), e = gl.getExtension('WEBGL_debug_renderer_info');
return e ? gl.getParameter(e.UNMASKED_RENDERER_WEBGL) : 'unknown chip' }"""

# Someone else may save a file while we take pictures. Keep Vite from reloading the page in the middle.
STEADY = """const Real = window.WebSocket;
window.WebSocket = class extends EventTarget {
  constructor(url, protocol) { if (!String(protocol).includes('vite')) return new Real(url, protocol); super(); this.readyState = 0; }
  send() {}
  close() {}
};"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--round", default="trial", help="name of the folder for this set of pictures")
    parser.add_argument("--views", default="", help="comma-separated places; default: home and every place in places.ts")
    parser.add_argument("--mode", default="hex", help="comma-separated modes: hex, terminal, fundamentals, flows")
    parser.add_argument("--size", default="1920x1080")
    parser.add_argument("--freeze", type=float, default=12, help="second at which the clock stands still")
    parser.add_argument("--base", default="http://127.0.0.1:5173")
    parser.add_argument("--page", default="/src/dev/map.html")
    parser.add_argument("--query", default="", help="more settings for the page, for example scenario=1 or product=CRUDE&week=120")
    args = parser.parse_args()
    width, height = (int(v) for v in args.size.split("x"))
    folder = ROOT / "output" / "map" / args.round
    folder.mkdir(parents=True, exist_ok=True)
    problems: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(args=GPU)
        page = browser.new_page(viewport={"width": width, "height": height})
        page.add_init_script(STEADY)
        page.on("console", lambda m: problems.append(m.text[:400]) if m.type in ("error", "warning") else None)
        page.on("pageerror", lambda e: problems.append(str(e)[:400]))
        page.goto(f"{args.base}{args.page}?freeze={args.freeze}{'&' * bool(args.query)}{args.query}", wait_until="load")
        for _ in range(100):  # At most 25 seconds; stop at once when the page reports an error.
            if page.evaluate("Boolean(window.engine && engine.isReady)") or problems:
                break
            page.wait_for_timeout(250)
        if not page.evaluate("Boolean(window.engine && engine.isReady)"):
            print("The map did not become ready.", *problems[:6], sep="\n  ")
            return 1
        ready = page.evaluate("performance.now()")
        page.evaluate("bench.loaded.then(() => true)")
        page.wait_for_timeout(1000)
        print(page.evaluate(CHIP), f"| ready after {ready / 1000:.1f} s")
        views = args.views.split(",") if args.views else ["home", *page.evaluate("bench.places")]
        for mode in args.mode.split(","):
            page.evaluate("(m) => engine.setMode(m, true)", mode)
            for view in views:
                page.evaluate("(v) => bench.show(v)", view)
                page.wait_for_timeout(700)
                cost, chip = page.evaluate("bench.cost()"), page.evaluate("bench.chip()")
                name = f"{mode}-{view}.png"
                page.screenshot(path=str(folder / name))
                print(f"{name:28} chip {chip or float('nan'):5.1f} ms  picture {cost['milliseconds']:5.1f} ms  {cost['triangles']:>9,} triangles  {cost['calls']:>4} calls")
        browser.close()
    for text in dict.fromkeys(problems):
        print("PROBLEM:", text)
    print("Pictures:", folder)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
