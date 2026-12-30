"""Take pictures of BARREL and look for faults a person would notice.

    python tools/heavy.py -- python tools/shots.py --out SHOTS /balance "/balance?p=GASOLINE&f=W"
    python tools/heavy.py -- python tools/shots.py --out SHOTS --size 1440x900 1920x1080 2560x1440 /balance
    python tools/heavy.py -- python tools/shots.py --base http://127.0.0.1:5173 --out SHOTS --script steps.py /balance

Without ``--base`` it starts BARREL's own server on a free port and stops it afterwards. That
server shows the last production build, so run ``npm run build`` in ``frontend/`` first.

For every path and size it waits until the data has arrived, saves a PNG and reports:

* console errors and warnings, script errors, failed requests and error responses
* a page that is wider than the window
* text cut off without an ellipsis, in the page and in charts
* chart labels printed over each other
* controls that cover each other

``--script FILE`` runs steps before the picture. The file defines ``run(page, shot)``: ``page`` is
the Playwright page, and ``shot("name")`` saves and checks an extra picture on the way.

Use the system Python: Playwright is not in BARREL's own environment. Exit code 1 means that a
fault was found.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import re
import runpy
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Iterator

ROOT = Path(__file__).resolve().parents[1]
SIZES = ["1440x900"]

READY = """() => {
  const now = performance.now(), busy = document.documentElement.dataset.busy !== 'false' || !!document.querySelector('[aria-busy=true]') || document.fonts.status !== 'loaded';
  if (busy) window.__calmSince = undefined; else window.__calmSince ??= now;
  return !busy && now - window.__calmSince > 450;
}"""

CHECKS = r"""() => {
  const out = [], say = (kind, text) => { const line = `${kind}: ${text}`; if (!out.includes(line)) out.push(line); };
  const name = (e) => {
    const label = e.getAttribute('aria-label') || (e.textContent || '').trim().replace(/\s+/g, ' ') || e.getAttribute('data-tip') || '';
    return `<${e.tagName.toLowerCase()}> "${label.slice(0, 60)}"`;
  };
  const where = (e) => { const p = e.closest('[data-panel], aside, nav, header, dialog'); return p ? ` in ${p.getAttribute('aria-label') || p.tagName.toLowerCase()}` : ''; };
  const shown = (e) => e.checkVisibility({ opacityProperty: true, visibilityProperty: true }) && !e.closest('.sr');
  const cut = (a, b) => { const r = { left: Math.max(a.left, b.left), top: Math.max(a.top, b.top), right: Math.min(a.right, b.right), bottom: Math.min(a.bottom, b.bottom) }; return r.right - r.left > 0 && r.bottom - r.top > 0 ? r : null; };
  // The part of an element that its scrolling and clipping ancestors leave visible.
  const visible = (e) => {
    let r = e.getBoundingClientRect();
    r = cut(r, { left: 0, top: 0, right: innerWidth, bottom: innerHeight });
    for (let p = e.parentElement; p && r; p = p.parentElement) { const s = getComputedStyle(p); if (s.overflowX !== 'visible' || s.overflowY !== 'visible') r = cut(r, p.getBoundingClientRect()); if (s.position === 'fixed') break; }
    return r;
  };

  if (document.documentElement.scrollWidth > innerWidth) say('page wider than the window', `${document.documentElement.scrollWidth} px in ${innerWidth} px`);

  // Text that a clipping box hides, where no ellipsis says so.
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT), range = document.createRange();
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const e = node.parentElement;
    if (!node.data.trim() || !e || e.closest('svg, script, style, .sr, [aria-hidden=true]') || !shown(e)) continue;
    range.selectNodeContents(node);
    const t = range.getBoundingClientRect();
    if (!t.width) continue;
    for (let p = e; p && p !== document.body; p = p.parentElement) {
      const s = getComputedStyle(p), hideX = ['hidden', 'clip'].includes(s.overflowX), hideY = ['hidden', 'clip'].includes(s.overflowY), scrolls = ['auto', 'scroll'].includes(s.overflowX) || ['auto', 'scroll'].includes(s.overflowY);
      if (scrolls || (s.webkitLineClamp && s.webkitLineClamp !== 'none')) break;       // a limit on the number of lines ends with an ellipsis
      const b = p.getBoundingClientRect();
      if (hideX && s.textOverflow !== 'ellipsis' && (t.right > b.right + 1.5 || t.left < b.left - 1.5)) { say('text cut off', `"${node.data.trim().slice(0, 60)}"${where(e)}`); break; }
      if (hideY && (t.bottom > b.bottom + 3 || t.top < b.top - 3)) { say('text cut off at the top or bottom', `"${node.data.trim().slice(0, 60)}"${where(e)}`); break; }
      if (hideX && s.textOverflow === 'ellipsis') break;
      if (s.position === 'fixed') break;
    }
  }

  // Chart labels: cut off by the edge of the chart, or printed over each other.
  for (const svg of document.querySelectorAll('svg')) {
    if (!shown(svg)) continue;
    const box = svg.getBoundingClientRect(), labels = [...svg.querySelectorAll('text')].filter((t) => t.textContent.trim() && shown(t)).map((t) => ({ t, r: t.getBoundingClientRect() }));
    for (const { t, r } of labels) if (r.left < box.left - 1.5 || r.right > box.right + 1.5 || r.top < box.top - 3 || r.bottom > box.bottom + 3) say('chart label cut off', `"${t.textContent}"${where(svg)}`);
    for (let i = 0; i < labels.length; i++) for (let j = i + 1; j < labels.length; j++) {
      const o = cut(labels[i].r, labels[j].r);
      if (o && o.right - o.left > 3 && o.bottom - o.top > 4) say('chart labels overlap', `"${labels[i].t.textContent}" and "${labels[j].t.textContent}"${where(svg)}`);
    }
  }

  // Controls: the top element at the middle of a control must belong to that control.
  const floating = '[role=dialog], [role=listbox], [role=tooltip], [role=status], dialog';
  for (const e of document.querySelectorAll('button, a[href], input, select, textarea, [role=button], [role=separator]')) {
    if (!shown(e)) continue;
    const r = visible(e);
    if (!r || r.right - r.left < 4 || r.bottom - r.top < 4) continue;
    const top = document.elementFromPoint((r.left + r.right) / 2, (r.top + r.bottom) / 2);
    if (!top || e.contains(top) || top.contains(e)) continue;
    const other = top.closest('button, a[href], input, select, textarea, [role=button], [role=separator]');
    if (other && !(top.closest(floating) && !e.closest(floating)) && other.closest('label') !== e.closest('label')) say('controls overlap', `${name(e)} is under ${name(other)}${where(e)}`);
  }
  return out;
}"""


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextlib.contextmanager
def server() -> Iterator[str]:
    """BARREL's own server on a free port, for as long as the block runs."""
    if not (ROOT / "frontend" / "dist" / "index.html").exists():
        raise SystemExit("There is no production build. Run npm run build in the frontend folder, or give --base.")
    python = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    # The log goes to a file. A pipe that nobody reads is full after some fifty lines, and then the server freezes.
    log = tempfile.TemporaryFile()
    process = subprocess.Popen([str(python), "-X", "utf8", "-m", "barrel.api.main"], cwd=ROOT / "backend", env={**os.environ, "BARREL_PORT": str(port)}, stdout=subprocess.DEVNULL, stderr=log)
    try:
        deadline = time.monotonic() + 90
        while True:
            if process.poll() is not None:
                log.seek(0)
                raise SystemExit(f"The server stopped at once:\n{log.read()[-2000:].decode('utf-8', 'replace')}")
            try:
                with urllib.request.urlopen(f"{base}/api/meta", timeout=20) as r:
                    r.read()
                break
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                if time.monotonic() > deadline:
                    raise SystemExit("The server did not answer within 90 seconds.") from None
                time.sleep(0.3)
        yield base
    finally:
        process.terminate()
        with contextlib.suppress(subprocess.TimeoutExpired):
            process.wait(10)
        log.close()


def slug(path: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", path).strip("_") or "home"


class Camera:
    """One browser window: it listens for faults, and saves and checks pictures."""

    def __init__(self, page, out: Path, size: str, clip: str | None):
        self.page, self.out, self.size, self.clip = page, out, size, clip
        self.heard: list[str] = []
        self.faults = 0
        page.on("console", lambda m: self.heard.append(f"console {m.type}: {m.text}") if m.type in {"error", "warning"} else None)
        page.on("pageerror", lambda e: self.heard.append(f"script error: {e}"))
        page.on("requestfailed", lambda r: self.heard.append(f"request failed: {r.url} {r.failure}") if "ERR_ABORTED" not in str(r.failure) else None)
        page.on("response", lambda r: self.heard.append(f"error response: {r.status} {r.url}") if r.status >= 400 else None)

    def settle(self) -> None:
        """Wait until nothing is loading and nothing has changed for a moment."""
        try:
            self.page.wait_for_function(READY, timeout=45_000, polling=100)
        except Exception as e:  # noqa: BLE001  a page that never settles is itself a fault
            self.heard.append(f"still loading after 45 seconds ({type(e).__name__})")

    def shot(self, name: str) -> Path:
        self.settle()
        file = self.out / f"{name}_{self.size}.png"
        target = self.page.locator(self.clip).first if self.clip else self.page
        target.screenshot(path=str(file))
        problems = [*dict.fromkeys(self.heard), *self.page.evaluate(CHECKS)]
        self.heard.clear()
        self.faults += len(problems)
        print(f"{file}  {'clean' if not problems else f'{len(problems)} to look at'}")
        for p in problems:
            print(f"    {p[:400]}")
        return file


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paths", nargs="+", metavar="PATH", help='for example "/balance?p=GASOLINE&r=P3"')
    parser.add_argument("--base", help="address of a running server; without it, one is started")
    parser.add_argument("--out", type=Path, required=True, help="folder for the pictures")
    parser.add_argument("--size", action="append", metavar="WxH", help="window size, or several (default 1440x900)")
    parser.add_argument("--script", type=Path, help="Python file with run(page, shot), run before each picture")
    parser.add_argument("--clip", metavar="SELECTOR", help="photograph one element instead of the whole window")
    parser.add_argument("--scale", type=float, default=1, help="pixels per CSS pixel; 2 shows fine detail")
    parser.add_argument("--motion", action="store_true", help="keep transitions (they are off by default, so pictures are repeatable)")
    parser.add_argument("--scrollbars", action="store_true", help="show scroll bars as a reader sees them; a browser without a window hides them")
    args = parser.parse_intermixed_args()
    # Further sizes after the first one arrive among the paths.
    more = [p for p in args.paths if re.fullmatch(r"\d+x\d+", p)]
    sizes = [*(args.size or []), *more] or SIZES
    # Git Bash rewrites /balance into a Windows path. Undo that.
    paths = [re.sub(r"^[A-Za-z]:.*?/Git(?=/)", "", p.replace("\\", "/")) for p in args.paths if p not in more]
    if not paths:
        parser.error("give at least one PATH, such as /balance")
    steps: Callable | None = runpy.run_path(str(args.script))["run"] if args.script else None

    from playwright.sync_api import sync_playwright

    args.out.mkdir(parents=True, exist_ok=True)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    faults = 0
    with contextlib.nullcontext(args.base.rstrip("/")) if args.base else server() as base, sync_playwright() as p:
        browser = p.chromium.launch(args=["--use-angle=d3d11", "--ignore-gpu-blocklist", "--enable-gpu"], ignore_default_args=["--hide-scrollbars"] if args.scrollbars else None)
        try:
            for size in sizes:
                width, height = (int(n) for n in size.lower().split("x"))
                context = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=args.scale, reduced_motion="no-preference" if args.motion else "reduce", accept_downloads=True)
                for path in paths:
                    page = context.new_page()
                    camera = Camera(page, args.out, size, args.clip)
                    page.goto(base + (path if path.startswith("/") else f"/{path}"), wait_until="load")
                    camera.settle()
                    if steps:
                        try:
                            steps(page, camera.shot)
                        except Exception as e:  # noqa: BLE001  show the page as the failed step left it
                            camera.heard.append(f"a step failed: {str(e).splitlines()[0]}")
                    camera.shot(slug(path))
                    faults += camera.faults
                    page.close()
                context.close()
        finally:
            browser.close()
    print("No faults found." if not faults else f"{faults} faults found.")
    return 1 if faults else 0


if __name__ == "__main__":
    raise SystemExit(main())
