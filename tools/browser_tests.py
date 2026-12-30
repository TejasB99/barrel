"""Test the real application in a real browser.

    python tools/heavy.py -- python tools/browser_tests.py                      every test, on the production build
    python tools/heavy.py -- python tools/browser_tests.py map_modes            some tests, by file name
    python tools/heavy.py -- python tools/browser_tests.py --base http://127.0.0.1:5173    on a running server

Each file in ``tools/browser/`` holds functions called ``test_something(page, base)``. ``page`` is a fresh Playwright
page with nothing stored, and ``base`` is the address of the server. A test fails when it raises, when the page logs an
error, or when a request to the server fails. If a test causes such a fault on purpose, it names the texts it expects in
``ALLOW = ("part of the message", ...)`` at the top of its file.

Pictures of failed tests go to ``output/browser/``. Exit code 1 means that something failed.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import sys
import time
import traceback
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from shots import server  # noqa: E402

FOLDER = ROOT / "tools" / "browser"
PICTURES = ROOT / "output" / "browser"
GPU = ["--use-angle=d3d11", "--ignore-gpu-blocklist", "--enable-gpu"]
# Keeps a development server from reloading the page in the middle of a test.
STEADY = """const Real = window.WebSocket;
window.WebSocket = class extends EventTarget {
  constructor(url, protocol) { if (!String(protocol).includes('vite')) return new Real(url, protocol); super(); this.readyState = 0; }
  send() {}
  close() {}
};"""


def load(names: list[str]) -> list[tuple[str, object, tuple[str, ...]]]:
    """Every test function: its name, the function, and the faults its file allows."""
    files = sorted(f for f in FOLDER.glob("*.py") if not f.name.startswith("_") and (not names or f.stem in names))
    unknown = set(names) - {f.stem for f in files}
    if unknown:
        raise SystemExit(f"No such test file in tools/browser: {', '.join(sorted(unknown))}")
    tests = []
    for f in files:
        spec = importlib.util.spec_from_file_location(f"browser_{f.stem}", f)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        allow = tuple(getattr(module, "ALLOW", ()))
        tests += [(f"{f.stem}: {n[5:].replace('_', ' ')}", fn, allow) for n, fn in vars(module).items() if n.startswith("test_") and callable(fn)]
    return tests


def listen(page: Page, faults: list[str]) -> None:
    page.on("console", lambda m: faults.append(f"console: {m.text[:300]}") if m.type == "error" else None)
    page.on("pageerror", lambda e: faults.append(f"script: {str(e)[:300]}"))
    page.on("response", lambda r: faults.append(f"{r.status} from {r.url}") if r.status >= 400 else None)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="*", help="file names in tools/browser, without .py")
    p.add_argument("--base", help="address of a running server; without it, one is started")
    p.add_argument("--size", default="1440x900")
    args = p.parse_args()
    tests, failed = load(args.files), 0
    if not tests:
        raise SystemExit("There are no browser tests in tools/browser yet.")
    width, height = (int(v) for v in args.size.split("x"))
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")          # a failure can hold a true minus sign

    with contextlib.nullcontext(args.base) if args.base else server() as base, sync_playwright() as play:
        browser = play.chromium.launch(args=GPU)
        for name, run, allow in tests:
            context = browser.new_context(viewport={"width": width, "height": height}, reduced_motion="no-preference")
            page, faults, started = context.new_page(), [], time.perf_counter()
            page.add_init_script(STEADY)
            page.set_default_timeout(20_000)
            listen(page, faults)
            problem = None
            try:
                run(page, base)
            except Exception as e:  # noqa: BLE001 - every failure is reported
                last = traceback.extract_tb(e.__traceback__)[-1]
                problem = f"{type(e).__name__}: {str(e)[:600] or last.line} ({Path(last.filename).name}:{last.lineno})"
            left = [f for f in dict.fromkeys(faults) if not any(a in f for a in allow)]
            if problem is None and left:
                problem = "The page reported: " + "; ".join(left[:4])
            if problem:
                failed += 1
                PICTURES.mkdir(parents=True, exist_ok=True)
                with contextlib.suppress(Exception):
                    page.screenshot(path=str(PICTURES / f"{name.replace(': ', '-').replace(' ', '_')}.png"))
            print(f"{'FAIL' if problem else 'ok  '} {time.perf_counter() - started:5.1f} s  {name}", flush=True)
            if problem:
                print(f"       {problem}", flush=True)
            context.close()
        browser.close()
    print(f"{len(tests) - failed} of {len(tests)} browser tests passed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
