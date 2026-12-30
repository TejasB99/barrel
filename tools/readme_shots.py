"""Take the pictures of README.md. Each one replaces the file of the same name in docs/screenshots.

    python tools/heavy.py -- python tools/readme_shots.py --base http://127.0.0.1:5173     on a running server
    python tools/heavy.py -- python tools/readme_shots.py                                  on its own server, after npm run build
    python tools/heavy.py -- python tools/readme_shots.py --only map scenarios             some of them

The pictures are public, and a program cannot read a picture afterwards. So the script reads each page first, and takes no picture

* of a page that shows a price in dollars or cents, because BARREL may not pass on market prices;
* of a page with an error. The message of a development server shows folders of this computer;
* of a page with a name from ``docs/private/words.txt`` or of this computer.

Then look at every picture yourself.

Use the system Python with Playwright and Pillow, as for ``shots.py``.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from audit_public import private_words  # noqa: E402
from shots import READY, server  # noqa: E402

OUT = ROOT / "docs" / "screenshots"
#: Name of the picture, and the address of the screen. Leave out the screens that are about prices.
PICTURES = {
    "map": "/map?p=DISTILLATE&r=P1",
    "balance": "/balance?p=DISTILLATE&r=P1",
    "flows": "/flows?p=DISTILLATE&r=P1",
    "scenarios": "/scenarios?p=GASOLINE&r=P1",
    "forecasts": "/forecasts?p=DISTILLATE&r=US",
    "refineries": "/refineries?p=DISTILLATE&r=P3&tab=process",
    "specifications": "/specs?p=GASOLINE&r=P1",
}
SIZE = {"width": 1440, "height": 900}
PRICE = re.compile(r"\$/bbl|\$/gal|c/gal|\$ ?\d|\d ?(?:cents|dollars) a (?:gallon|barrel)", re.I)
BROKEN = "() => !!document.querySelector('vite-error-overlay, [role=alert]')"


def reason(page, heard: list[str]) -> str | None:
    """Why this page must not be photographed, or None."""
    words = page.inner_text("body")
    if heard or page.evaluate(BROKEN):
        return f"the page has an error{f': {heard[0][:120]}' if heard else ''}"
    if found := PRICE.search(words):
        return f"the page shows a price ({found[0]!r})"
    return "the page shows a name or a folder of this computer" if private_words().found(words.lower().encode()) is not None else None


def main() -> int:
    p = argparse.ArgumentParser(description="Take the pictures of README.md.")
    p.add_argument("--base", help="address of a running server; without it, one is started")
    p.add_argument("--only", nargs="+", choices=sorted(PICTURES), metavar="NAME", help=f"some of: {', '.join(PICTURES)}")
    args = p.parse_args()

    from PIL import Image
    from playwright.sync_api import sync_playwright

    OUT.mkdir(parents=True, exist_ok=True)
    refused = 0
    with contextlib.nullcontext(args.base.rstrip("/")) if args.base else server() as base, sync_playwright() as play:
        browser = play.chromium.launch(args=["--use-angle=d3d11", "--ignore-gpu-blocklist", "--enable-gpu"])
        try:
            page, heard = browser.new_page(viewport=SIZE, reduced_motion="reduce"), []
            page.on("pageerror", lambda e: heard.append(str(e)))
            page.on("response", lambda r: heard.append(f"{r.status} {r.url}") if r.status >= 400 else None)
            for name in args.only or PICTURES:
                heard.clear()
                page.goto(base + PICTURES[name], wait_until="load")
                page.wait_for_function(READY, timeout=90_000, polling=200)
                page.wait_for_timeout(1500)                                     # the map draws its last tiles
                if why := reason(page, heard):
                    print(f"  {name}: no picture, because {why}.")
                    refused += 1
                    continue
                file = OUT / f"{name}.webp"
                Image.open(io.BytesIO(page.screenshot())).convert("RGB").save(file, quality=90, method=6)
                print(f"  {file.relative_to(ROOT).as_posix()}: {file.stat().st_size / 1000:.0f} kB")
        finally:
            browser.close()
    return 1 if refused else 0


if __name__ == "__main__":
    sys.exit(main())
