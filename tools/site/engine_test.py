"""Ask the engine in a real browser what the server answers, and compare every figure.

    python tools/site/engine_test.py output/site --data output/site-data            before each publication, a few minutes
    python tools/site/engine_test.py output/site --data output/site-data --calls 6  three times as many questions
    python tools/site/engine_test.py output/site --data output/site-data --only scenario

``output/site`` needs only the folder ``engine/``, as ``tools/site/engine.py`` writes it. ``--data`` names the data that it was
made from. The test

1. asks the application in this computer's Python: every endpoint that reads or calculates, every product and every region, now
   and at dates in the past. The list comes from ``tools/api_calls.py``, so a new endpoint takes part by itself;
2. asks the engine the same in Chromium, through the same program that the site uses, from an empty cache;
3. compares the answers. A figure may differ by one part in a million, a figure inside a sentence by one in its last place;
4. stores a scenario and a watchlist, closes the page, opens it again and finds both. Withdraws a question. Cuts the connection.

It says how much loaded before the first scenario, how long the reader waited, and how large Python grew. Exit code 1 means that
something is wrong. Needs Playwright, and BARREL's own packages in ``.venv`` or in the same Python.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path
from typing import Any, Iterator

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "tools")]

#: Two figures count as equal if they differ by less than this share, or by less than the second number for figures around zero.
SHARE, NOTHING = 1e-6, 1e-9
#: What an answer says about the clock or about its own making, not about the market.
OWN_WORK = re.compile(r"(^|\.)(now|solve_ms|solver_ms|ms|seconds|asked_at|checked_at|retrieved_at|made_at|generated_at|age_hours|age_days|as_of)$")
#: These read the documents of the project, which the site saves and the engine has not, or ask the internet.
LEFT_OUT = re.compile(r"^/api/(data/(refresh|documents)|hazards|map/weather|openapi\.json)")
#: When a printed page was made.
CLOCK = re.compile(r"\bat \d\d:\d\d Eastern\b")
NUMBER = re.compile(r"[-−+]?\d[\d,]*(?:\.\d+)?")
PAST = ("2024-06-01", "2020-05-01", "2017-09-15")
BUDGET, LINE = 30_000_000, 50e6


# ---------------------------------------------------------------------------
# The server's side. Runs in the Python that has BARREL's packages
# ---------------------------------------------------------------------------
def write_answers(out: Path, calls: int, only: str) -> None:
    """Make the questions, and ask the application in this process."""
    sys.path.insert(0, str(ROOT / "backend"))
    import asyncio

    import barrel  # noqa: F401  First: it limits the memory that numpy and pyarrow reserve
    from barrel import web
    from barrel.api.main import create_app

    app, loop, answers = create_app(), asyncio.new_event_loop(), []

    def ask(method: str, url: str, body: Any = None) -> dict:
        path, _, query = url.partition("?")
        start = time.perf_counter()
        status, _, data = loop.run_until_complete(web.call(app, method, path, query, None if body is None else json.dumps(body).encode()))
        return {"method": method, "url": url, "body": body, "status": status, "text": data.decode("utf-8", "replace"), "ms": round((time.perf_counter() - start) * 1000)}

    for method, url, body in questions(lambda url: ask("GET", url), calls):
        if only in url and not LEFT_OUT.search(url):
            answers.append(ask(method, url, body))
    out.write_text(json.dumps(answers), encoding="utf-8")


def questions(ask: Any, calls: int) -> Iterator[tuple[str, str, Any]]:
    """What readers ask: each endpoint with several inputs, then every product in every region, today and in the past."""
    from api_calls import Calls

    def get(url: str) -> Any:
        """A list that leads to more questions. The public edition has no price board, and then there are no ids of prices."""
        a = ask(url)
        return json.loads(a["text"]) if a["status"] == 200 else {}

    ready = [t["scenarios"][0] for t in get("/api/scenario/templates")["templates"] if t["available"]]
    asked = {("POST", "/api/scenario/run", json.dumps(s)) for s in ready[:1]}
    yield "POST", "/api/scenario/run", ready[0]                             # the first result that a reader waits for
    made, meta = Calls(get), get("/api/meta")
    products, regions = [p["id"] for p in meta["products"]], [r["id"] for r in meta["regions"]]
    every = [(c.endpoint.split()[0], c.path, c.body) for e in made.endpoints() for c in made.few(e, calls)]
    turn = ("/api/balance?product={p}&region={r}&freq=M&periods=36", "/api/balance?product={p}&region={r}&freq=W&periods=26", "/api/inventory/reading?product={p}&region={r}&freq=W",
            "/api/flows/dependency?product={p}&region={r}", "/api/signals/tightness?product={p}&region={r}", "/api/forecast/fan?product={p}&region={r}")
    for i, (p, r) in enumerate((p, r) for p in products for r in regions):
        when = f"&as_of={PAST[i // 2 % len(PAST)]}" if i % 2 else ""
        every.append(("GET", turn[i % len(turn)].format(p=p, r=r) + when, None))
    for question in every:
        key = (question[0], question[1], json.dumps(question[2]))
        if key not in asked:
            asked.add(key)
            yield question


# ---------------------------------------------------------------------------
# Comparing
# ---------------------------------------------------------------------------
def differences(a: Any, b: Any, where: str = "") -> Iterator[str]:
    """Where two answers differ by more than rounding. ``a`` is the server's."""
    if OWN_WORK.search(where):
        return
    if isinstance(a, dict) and isinstance(b, dict):
        for k in [*a, *(k for k in b if k not in a)]:
            if (k in a) != (k in b):
                yield f"{where}.{k} is only in the {'server' if k in a else 'engine'}'s answer"
            else:
                yield from differences(a[k], b[k], f"{where}.{k}")
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            yield f"{where} has {len(a)} items on the server and {len(b)} in the engine"
        else:
            for i, (x, y) in enumerate(zip(a, b)):
                yield from differences(x, y, f"{where}[{i}]")
    elif isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
        if not (a == b or math.isclose(a, b, rel_tol=SHARE, abs_tol=NOTHING)):
            yield f"{where} is {a!r} on the server and {b!r} in the engine"
    elif isinstance(a, str) and isinstance(b, str):
        if a != b and not _same_words(a, b):
            yield f"{where} is {a[:160]!r} on the server and {b[:160]!r} in the engine"
    elif a != b or type(a) is not type(b):
        yield f"{where} is {str(a)[:120]!r} on the server and {str(b)[:120]!r} in the engine"


def _same_words(a: str, b: str) -> bool:
    """The same sentence, but for a figure that fell on the other side of a rounding step."""
    x, y = NUMBER.findall(a), NUMBER.findall(b)
    if NUMBER.sub("#", a) != NUMBER.sub("#", b) or len(x) != len(y):
        return False
    step = lambda n: 10.0 ** -len(n.partition(".")[2])
    value = lambda n: float(n.replace(",", "").replace("−", "-"))
    return all(p == q or "." in p and abs(value(p) - value(q)) <= step(p) * 1.001 for p, q in zip(x, y))


def _lines(a: str, b: str) -> list[str]:
    """The same for a page or a table. Windows ends a line in its own way, and a browser takes the mark at the start of a text away."""
    x, y = (CLOCK.sub("", t.removeprefix("\ufeff")).splitlines() for t in (a, b))
    if len(x) != len(y):
        return [f"the text has {len(x)} lines on the server and {len(y)} in the engine"]
    return [f"line {i} is {p[:160]!r} on the server and {q[:160]!r} in the engine" for i, (p, q) in enumerate(zip(x, y), 1) if p != q and not _same_words(p, q)]


def compare(server: list[dict], engine: list[dict]) -> list[str]:
    """One line for each question whose answers differ."""
    faults = []
    for a, b in zip(server, engine, strict=True):
        name = f"{a['method']} {a['url']}" + (f" {json.dumps(a['body'])[:120]}" if a["body"] is not None else "")
        if a["status"] != b["status"]:
            faults.append(f"{name}: status {a['status']} on the server, {b['status']} in the engine: {b['text'][:300]}")
            continue
        try:
            found = list(differences(json.loads(a["text"]), json.loads(b["text"])))
        except ValueError:                                                  # a page or a table, not JSON
            found = _lines(a["text"], b["text"])
        if found:
            faults.append(f"{name}: {len(found)} differences. " + "; ".join(found[:3]))
        if a["status"] >= 500:
            faults.append(f"{name}: the server itself fails: {a['text'][:200]}")
    return faults


# ---------------------------------------------------------------------------
# The browser's side
# ---------------------------------------------------------------------------
def python() -> str:
    own = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    return str(own) if own.exists() else sys.executable


def page_for(site: Path, folder: Path) -> None:
    """A small page that holds only the engine, beside a copy of the engine's files."""
    vite = ROOT / "frontend" / "node_modules" / "vite" / "bin" / "vite.js"
    subprocess.run(["node", str(vite), "build", "--config", str(HERE / "engine_check.config.mjs"), "--outDir", str(folder), "--logLevel", "warn"], cwd=ROOT / "frontend", check=True)
    os.replace(folder / "engine.html", folder / "index.html")
    shutil.copytree(site / "engine", folder / "engine", copy_function=_link)
    if (site / "_headers").exists():
        shutil.copy2(site / "_headers", folder / "_headers")


def _link(source: str, target: str) -> None:
    try:
        os.link(source, target)
    except OSError:                                     # another disk
        shutil.copy2(source, target)


ASK = "([method, url, body]) => window.engine.ask(method, url, body ?? undefined)"


def in_the_browser(folder: Path, server: list[dict], base: str, host: str) -> tuple[list[dict], list[str]]:
    from playwright.sync_api import sync_playwright

    from serve import serving

    faults: list[str] = []
    with serving(folder, base, host) as address, sync_playwright() as play:
        browser = play.chromium.launch()
        context = browser.new_context()
        page = context.new_page()
        page.set_default_timeout(300_000)
        page.on("console", lambda m: faults.append(f"console: {m.text[:300]}") if m.type == "error" else None)
        page.on("pageerror", lambda e: faults.append(f"script: {str(e)[:300]}"))
        page.goto(f"{address}/")
        page.wait_for_function("window.engine")
        answers = []
        for i, q in enumerate(server):
            answers.append({**q, **page.evaluate(ASK, [q["method"], q["url"], q["body"]])})
            if i == 0:
                faults += _first(page, answers[0], q)
            elif i % 50 == 0:
                print(f"   {i} of {len(server)} questions", flush=True)
        _speeds(server, answers)
        print(f"   Python holds {page.evaluate('window.engine.engineHeap()') / 1e6:.0f} MB after all of them.")
        try:
            faults += _own(context, page, address)
        except Exception as e:  # noqa: BLE001 - the answers above still have to be compared
            faults.append(f"the part about what the reader stores ended early: {type(e).__name__}: {str(e)[:300]}")
        browser.close()
    return answers, faults


def _first(page: Any, answer: dict, asked: dict) -> list[str]:
    states = page.evaluate("window.engine.states")
    start, ready = states[1]["at"] if len(states) > 1 else 0, next((s["at"] for s in states if s["phase"] == "ready"), 0)
    loaded = _loaded(states)
    print(f"The first scenario stood after {answer['ms'] / 1000:.1f} s: {(ready - start) / 1000:.1f} s until Python was ready, then the first calculation. The server needs {asked['ms'] / 1000:.1f} s.\n"
          f"   {loaded / 1e6:.1f} MB loaded. A line of 50 Mbit/s brings them in {loaded * 8 / LINE:.1f} s, and Python starts meanwhile.")
    return [f"{loaded / 1e6:.1f} MB loaded before the first scenario. The limit is {BUDGET / 1e6:.0f} MB."] if loaded > BUDGET else []


def _loaded(states: list[dict]) -> int:
    """Bytes that came over the line. The engine counts anew each time that it loads something."""
    total = most = 0
    for s in states:
        if s["phase"] == "loading":
            most = max(most, s["total"])
        else:
            total, most = total + most, 0
    return total + most


def _speeds(server: list[dict], engine: list[dict]) -> None:
    later = sorted(b["ms"] for b in engine[1:])
    if later:
        ratio = sorted(b["ms"] / max(a["ms"], 5) for a, b in zip(server[1:], engine[1:]))
        print(f"   the others: half within {later[len(later) // 2] / 1000:.2f} s, nine in ten within {later[int(len(later) * 0.9)] / 1000:.2f} s, the slowest {later[-1] / 1000:.1f} s. "
              f"The engine needs {ratio[len(ratio) // 2]:.1f} times as long as the server.")
        for b in sorted(engine[1:], key=lambda b: -b["ms"])[:5]:
            print(f"      {b['ms'] / 1000:5.1f} s  {b['method']} {b['url'][:110]}")


def _own(context: Any, page: Any, address: str) -> list[str]:
    """What the reader stores lasts, a second window sees it, and a question can be withdrawn."""
    faults, scenario = [], {"name": "Kept by the test", "shocks": []}

    def ask(p: Any, method: str, url: str, body: Any = None) -> tuple[int, Any]:
        r = p.evaluate(ASK, [method, url, body])
        return r["status"], json.loads(r["text"]) if r["text"] else None

    def fresh() -> Any:
        p = context.new_page()
        p.set_default_timeout(300_000)
        p.goto(f"{address}/")
        p.wait_for_function("window.engine")
        return p

    status, made = ask(page, "POST", "/api/scenario/saved", scenario)
    if status != 200:
        return [f"a scenario cannot be stored: {status} {str(made)[:200]}"]
    second = fresh()
    kept = lambda p: [s["id"] for s in ask(p, "GET", "/api/scenario/saved")[1]["items"] if s["name"] == scenario["name"]]
    start = time.perf_counter()
    if kept(second) != [made["id"]]:
        faults.append("a stored scenario is gone in a page that opens afterwards")
    print(f"   A second visit has its first answer after {time.perf_counter() - start:.1f} s, with the files that the browser kept.")
    if ask(second, "DELETE", f"/api/scenario/saved/{made['id']}")[0] != 200:
        faults.append("a stored scenario cannot be deleted")
    if kept(page):
        faults.append("the first window still has a scenario that the second one deleted")
    withdrawn = second.evaluate("""async () => {
      const stop = new AbortController(), first = window.engine.engineAnswer('GET', '/api/meta', undefined, stop.signal).then(() => 'answered', (e) => e.name);
      const next = window.engine.engineAnswer('GET', '/api/scenario/saved');
      stop.abort();
      return [await first, (await next).status];
    }""")
    if withdrawn != ["AbortError", 200]:
        faults.append(f"a withdrawn question ended as {withdrawn}")
    second.close()
    context.set_offline(True)
    status, _ = ask(page, "GET", "/api/scenario/options")
    if status != 200:
        faults.append(f"without a connection, a question that needs nothing new ends with {status}")
    context.set_offline(False)
    return [f"own: {f}" for f in faults]


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("site", type=Path, nargs="?", default=ROOT / "output" / "site")
    p.add_argument("--data", type=Path, help="the public data that the engine was made from (default: BARREL_DATA_DIR)")
    p.add_argument("--calls", type=int, default=2, help="questions for each endpoint")
    p.add_argument("--only", default="", help="only addresses that hold this text")
    p.add_argument("--host", choices=("cloudflare", "github"), default="github")
    p.add_argument("--base", default="/barrel/", help="sub-folder of the address")
    p.add_argument("--keep", type=Path, help="folder for both lists of answers, to look at a difference")
    p.add_argument("--answers", type=Path, help=argparse.SUPPRESS)
    args = p.parse_args()
    if args.answers:
        write_answers(args.answers, args.calls, args.only)
        return 0
    data = args.data or (Path(os.environ["BARREL_DATA_DIR"]) if os.environ.get("BARREL_DATA_DIR") else None)
    if not data or not (args.site / "engine" / "manifest.json").exists():
        p.error("name the site with the folder engine/, and its data with --data")
    edition = json.loads((args.site / "engine" / "manifest.json").read_text(encoding="utf-8"))["edition"]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        folder, listed = Path(temporary) / "site", Path(temporary) / "server.json"
        env = {**os.environ, "BARREL_DATA_DIR": str(data.resolve()), "BARREL_EDITION": edition, "BARREL_OFFLINE": "1", "PYTHONUTF8": "1"}
        subprocess.run([python(), str(Path(__file__)), "--answers", str(listed), "--calls", str(args.calls), "--only", args.only], env=env, check=True)
        server = json.loads(listed.read_text(encoding="utf-8"))
        print(f"{len(server)} questions: {dict(Counter(a['status'] for a in server))} by status", flush=True)
        page_for(args.site, folder)
        engine, faults = in_the_browser(folder, server, args.base, args.host)
        if args.keep:
            args.keep.mkdir(parents=True, exist_ok=True)
            for name, answers in (("server", server), ("engine", engine)):
                (args.keep / f"{name}.json").write_text(json.dumps(answers), encoding="utf-8")
    faults += compare(server, engine)
    for fault in faults[:40]:
        print("  FAIL", fault)
    print(f"{len(server)} questions, {len(faults)} faults")
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
