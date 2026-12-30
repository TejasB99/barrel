"""Save the answers that the public site opens with.

    python tools/site/answers.py --out FOLDER                 every answer that requests.json names
    python tools/site/answers.py --out FOLDER --only flows    only addresses that hold this text, to try out a change
    python tools/site/answers.py --list                       print the requests, and ask nothing

The list of requests stands in ``requests.json``. A line is an address with places in braces, such as
``/api/regions?product={product}``, and ``for`` says what fills them. The application answers inside this process, so
no server and no browser is needed. It reads the dataset that ``BARREL_DATA_DIR`` names.

Each answer is one file. Its name follows from the request, so the interface finds the file without a list
(``file_name`` here, ``fileName`` in ``frontend/src/api/snapshot.ts``). Two more files stand beside the answers:
``saved.bin`` holds the names that exist, so the interface knows at once what it has to ask the engine for, and
``requests.json`` names the request behind each file, for people and for tests.
"""

from __future__ import annotations

import argparse
import array
import asyncio
import hashlib
import json
import multiprocessing
import os
import re
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Callable, Iterator
from urllib.parse import parse_qsl, quote, quote_plus, urlsplit

ROOT = Path(__file__).resolve().parents[2]
REQUESTS = Path(__file__).with_name("requests.json")
sys.path.insert(0, str(ROOT / "backend"))

#: A refusal of the server is an answer too: the interface shows its words. The file starts with the status and the error, and no other answer does.
REFUSAL = ("status", "error")


# -- the name of a request ---------------------------------------------------------------------------------------------
def request_key(url: str, body: Any = None) -> str:
    """One spelling for one request: inputs in order, and the keys of a body in order at every level. The same as ``requestKey`` in snapshot.ts."""
    parts = urlsplit(url)
    pairs = sorted(parse_qsl(parts.query, keep_blank_values=True))
    code = lambda text: quote_plus(text, safe="*").replace("~", "%7E")     # as URLSearchParams writes it
    address = parts.path + ("?" + "&".join(f"{code(k)}={code(v)}" for k, v in pairs) if pairs else "")
    return address if body is None else f"POST {address} {json.dumps(_plain(body), sort_keys=True, separators=(',', ':'), ensure_ascii=False)}"


def _plain(value: Any) -> Any:
    """JavaScript writes 300, where Python writes 300.0."""
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return int(value) if isinstance(value, float) and value.is_integer() and abs(value) < 2**53 else value


def file_name(key: str) -> str:
    """Sixteen characters for a request. A plain calculation, because a page without https has no cryptography. The same as ``fileName`` in snapshot.ts."""
    a, b = 0x9E3779B9, 0x85EBCA6B
    units = array.array("H", key.encode("utf-16-le"))
    if sys.byteorder == "big":
        units.byteswap()
    for c in units:
        a = (a ^ c) * 0xCC9E2D51 & 0xFFFFFFFF
        a ^= a >> 15
        b = (b ^ c) * 0x1B873593 & 0xFFFFFFFF
        b ^= b >> 13
    a = (a ^ (b >> 16)) * 0x85EBCA6B & 0xFFFFFFFF
    b = (b ^ (a >> 13)) * 0xC2B2AE35 & 0xFFFFFFFF
    return f"{a ^ (b >> 16):08x}{b ^ (a >> 15):08x}"


# -- the application ---------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Answer:
    status: int
    data: bytes
    kind: str = "application/json"
    file: str = ""                  # the name of the file, if the answer is one to save, such as a CSV file

    def json(self) -> Any:
        return json.loads(self.data)


class Application:
    """The real application inside this process, asked in the same way as the engine in the browser asks it."""

    def __init__(self) -> None:
        from barrel.api.main import create_app

        self.app, self.loop = create_app(), asyncio.new_event_loop()
        if self.app.state.failed_routers:
            raise SystemExit(f"Some endpoints could not be loaded: {self.app.state.failed_routers}")

    def ask(self, url: str, body: Any = None) -> Answer:
        from barrel.web import call

        parts = urlsplit(url)
        status, headers, data = self.loop.run_until_complete(call(self.app, "GET" if body is None else "POST", parts.path, parts.query, None if body is None else json.dumps(body).encode()))
        file = re.search(r'filename="([^"]+)"', headers.get("content-disposition", ""))
        return Answer(status, data, headers.get("content-type", ""), file[1] if file else "")


# -- what fills the places ---------------------------------------------------------------------------------------------
Place = dict[str, Any]
#: How many periods the screens ask for: TEN_YEARS, SPAN and the CSV file of the balance in the interface.
MAIN = ("DISTILLATE", "GASOLINE", "CRUDE", "JET")
#: The counties that stand for the regions on the screen of the gasoline specifications, as HUBS in specs/place.ts. The screen opens with the area around one of them.
HUBS = {"36061", "25025", "13121", "17031", "48201", "08031", "06037"}
PERIODS, HEATMAP, EXPORT = {"M": 133, "W": 520}, {"M": 60, "W": 104}, {"M": 120, "W": 260}


def places(ask: Callable[..., Answer]) -> dict[str, list[Place]]:
    """Every set that a line of requests.json can name in ``for``, with the values for its places."""
    def get(url: str, maybe: bool = False) -> Any:
        """An answer that leads to others. With ``maybe`` a refusal counts as an empty one: the public edition has no price board, for example."""
        a = ask(url)
        if a.status != 200 and not (maybe and a.status < 500):
            raise SystemExit(f"The list of requests cannot be made, because {url} answers with an error ({a.status}): {a.data[:300].decode(errors='replace')}")
        return a.json() if a.status == 200 else {}

    meta = get("/api/meta")
    last = {r["freq"]: r["period"] for r in meta["releases"]}
    products, regions = meta["products"], [r["id"] for r in meta["regions"]]
    padds, parts = [r["id"] for r in meta["regions"] if r["level"] != "subpadd"], [r["id"] for r in meta["regions"] if r["level"] == "subpadd"]
    both = {"M": "monthly_regions", "W": "weekly_regions"}
    balance = [{"product": p["id"], "region": r, "freq": f, "at": last[f], "periods": PERIODS[f], "export": EXPORT[f]} for p in products for f in "MW" for r in p[both[f]]]
    # EIA publishes stocks for more places than balances. Crude leaves out the Strategic Petroleum Reserve, as on the inventories screen.
    stocks = [{"product": p["id"], "region": r, "freq": f, "key": f"{f}.{'stocks_commercial' if p['id'] == 'CRUDE' else 'stocks_end'}.{p['id']}.{r}", "decade": _earlier(last[f], f, 120 if f == "M" else 520), "decades": _earlier(last[f], f, 240 if f == "M" else 1040)}
              for p in products for f in "MW" for r in (p["stock_regions"] if f == "W" or not p["monthly_regions"] else [*p["monthly_regions"], *(x for x in p["stock_regions"] if x in parts)])]
    out: dict[str, list[Place]] = {
        "once": [{}], "frequency": [{"freq": f, "heatmap": HEATMAP[f]} for f in "MW"], "product": [{"product": p["id"]} for p in products],
        "product and frequency": [{"product": p["id"], "freq": f, "heatmap": HEATMAP[f]} for p in products for f in "MW"],
        "region and frequency": [{"region": r, "freq": f, "heatmap": HEATMAP[f]} for r in regions for f in "MW"],
        "product and region": [{"product": p["id"], "region": r} for p in products for r in regions],
        "product and PADD": [{"product": p["id"], "region": r} for p in products for r in padds],
        "balance": balance, "monthly balance": [b for b in balance if b["freq"] == "M"], "weekly balance of the country": [b for b in balance if b["freq"] == "W" and b["region"] == "US"], "stocks": stocks, "stocks of a main product": [s for s in stocks if s["product"] in MAIN],
        "stocks without a balance": [{**s, "years16": "month-192" if s["freq"] == "M" else "week-5824"} for s in stocks if not any(b["product"] == s["product"] and b["region"] == s["region"] and b["freq"] == s["freq"] for b in balance)],
    }
    rows = [(b, r) for b in balance for r in get(f"/api/balance?product={b['product']}&region={b['region']}&freq={b['freq']}&periods=1")["rows"]]
    out["line of a balance"] = [{**b, "row": r["id"]} for b, r in rows if r["expandable"]]

    # A year of stocks for every region of a product, as the overview draws it.
    regional = {p["id"]: get(f"/api/regions?product={p['id']}") for p in products}
    out["product with stocks"] = [{"product": p, "keys": ",".join(found)} for p, d in regional.items() if (found := _stock_keys(d["regions"]))]
    views = {(p["id"], r): {v["id"] for v in get(f"/api/signals/coverage?product={p['id']}&region={r}")["views"] if v["available"]} for p in products for r in regions}
    # A click on a figure opens its source, and beside it a chart of the same series. The figures that every screen opens with have both saved.
    moves = [get(f"/api/flows/network?product={p}&scope=all&by_mode=true", maybe=True) for p in MAIN]
    shown = [*(f"{r['ref']}@{b['at']}" for b, r in rows), *(f"series:{s['key']}@{last[s['freq']]}" for s in stocks), *(f"score:tightness.{p}.{r}@{last['W']}" for (p, r), known in views.items() if "tightness" in known),
             *_references([*regional.values(), get("/api/brief"), get("/api/watchlist"), get("/api/nowcast", maybe=True), get("/api/prices/board", maybe=True), *moves])]
    out["figure"] = [{"ref": quote(ref, safe="")} for ref in dict.fromkeys(shown)]
    out["figure of a series"] = [{"key": quote(key, safe=""), "day": day} for ref in dict.fromkeys(shown) if ref.startswith("series:") for key, day in [ref.removeprefix("series:").rsplit("@", 1)]]
    out["series of stocks"] = [{"key": k} for p in out["product with stocks"] for k in p["keys"].split(",")]
    # The tab about gaps opens with the line of the region that has most of them.
    lines = {k: None for p in MAIN for f in "MW" for r in regions if (k := _first_line(get(f"/api/data/coverage?product={p}&freq={f}")["cells"], r))}
    out["line with gaps"] = [{"key": quote(k, safe="")} for k in lines]

    # Movements. A line on the map or in the matrix opens its corridor.
    def corridors(product: str) -> list[Place]:
        net = ask(f"/api/flows/network?product={product}")
        return [{"product": product, "origin": e["origin"], "destination": e["destination"]} for e in net.json()["edges"] if e["volume"]["value"]] if net.status == 200 else []

    out["corridor"] = [c for p in products for c in corridors(p["id"])]

    for view in ("tightness", "anomalies", "regimes", "analogs"):
        out[f"market with {view}"] = [{"product": p, "region": r} for (p, r), known in views.items() if view in known]
    # The board of the signals screen adds the chosen product to the four main ones. A click on an alert opens the chart of its series.
    out["other product with tightness"] = [{"product": p} for p in dict.fromkeys(v["product"] for v in out["market with tightness"]) if p not in MAIN]
    alerts = get("/api/signals/anomalies?status=all&limit=500")["alerts"]
    out["series with alerts"] = [dict(x) for x in dict.fromkeys(tuple((k, a[k]) for k in ("product", "region", "measure")) for a in alerts if a["measure"] != "combination")]

    targets = [t for t in get("/api/forecast/targets")["targets"] if t["available"]]
    out["forecast"] = [{"product": t["product"], "region": t["region"], "measure": t["measure"]} for t in targets]
    out["measure of a forecast"] = [{"measure": m} for m in dict.fromkeys(t["measure"] for t in targets)]
    out["nowcast"] = [{"product": r["product"], "region": r["region"], "measure": r["measure"]} for r in get("/api/nowcast", maybe=True).get("rows", [])]
    plants = get("/api/refineries")["refineries"]
    out["refinery"] = [{"id": quote(r["id"], safe="")} for r in plants]
    out["state with refineries"] = [{"state": s, "region": r} for s, r in dict.fromkeys((r["state"], r["padd"]) for r in plants)]
    asked = get("/api/assistant/examples")
    out["example question"] = [{"question": q} for q in dict.fromkeys([*asked["examples"], *asked["more"]])]
    out["document"] = [{"id": d["id"]} for d in get("/api/data/documents")]
    out["price"] = [{"id": quote(r["id"], safe="")} for page in ("board", "spreads") for g in get(f"/api/prices/{page}", maybe=True).get("groups", []) for r in g["rows"]]
    # The public edition has no spot prices. EIA's averages for the country stand in their place, and each one has a chart.
    out["average price"] = [{"id": r["id"]} for t in get("/api/prices/board", maybe=True).get("context", []) if t["id"] == "wholesale" for r in t["rows"]]
    out["PADD"], out["PADD alone"] = [{"region": r} for r in padds], [{"region": r} for r in padds if r != "US"]
    out["day of the specifications"] = [{"day": d, "year": d[:4], "year_before": f"{int(d[:4]) - 1}{d[4:]}"} for d in _opening_days(date.today())]
    # Every year has areas of its own, so the map of the day names them.
    areas = [(d, a) for d in out["day of the specifications"] for a in get(f"/api/specs/map?date={d['day']}&level=terminal")["areas"]]
    out["area and day"] = [{"id": quote(a["id"], safe=""), **d} for d, a in areas]
    # In summer fifteen days are saved, so the other two levels follow only for the areas that the screen can open with. A site may hold 20,000 files.
    out["opening area, day and other level"] = [{"id": quote(a["id"], safe=""), "level": level, **d} for d, a in areas if HUBS & set(a["counties"]) for level in ("refinery", "retail")]
    out["main product and PADD alone"] = [{"product": p, "region": r} for p in MAIN for r in padds if r != "US"]
    library = get("/api/events?limit=500")
    # A replay opens in the last week before its event, blind: with what was public five days after that week (time.ts of the replay).
    cases = [{"case": quote(e["id"], safe=""), "first": e["replay_start"], "last": e["replay_end"], "eve": _week_before(e["start"])} for e in library["events"] if e["id"] in library["cases"] and e["replay_start"]]
    out["case"], out["case and product"] = cases, [{**c, "product": p} for c in cases for p in MAIN]
    out["case and market"] = [{**c, "region": r} for c in out["case and product"] for r in padds]
    out["scenario"] = [{"scenario": _with_ids(s)} for t in get("/api/scenario/templates")["templates"] if t["available"] for s in t["scenarios"]]

    dates = {"week": last["W"], "month": last["M"], "ten_years": f"{int(last['M'][:4]) - 10}-01-01"}
    return {name: [{**dates, **p} for p in rows] for name, rows in {**json.loads(REQUESTS.read_text(encoding="utf-8"))["sets"], **out}.items()}


def usual(answer: Callable[[str], Any]) -> Place:
    """The market of a screen that opens without a choice in its address, as DEFAULTS in app/store.ts. ``answer`` gives a saved answer."""
    last, regions = {r["freq"]: r["period"] for r in answer("/api/meta")["releases"]}, answer("/api/regions?product=DISTILLATE")["regions"]
    return {"product": "DISTILLATE", "region": "P1", "freq": "M", "at": last["M"], "periods": PERIODS["M"], "heatmap": HEATMAP["M"], "key": "M.stocks_end.DISTILLATE.P1",
            "week": last["W"], "month": last["M"], "ten_years": f"{int(last['M'][:4]) - 10}-01-01", "keys": ",".join(_stock_keys(regions))}


def _stock_keys(regions: list[dict]) -> list[str]:
    """The series behind the stocks of each region, in the order in which the overview asks for them."""
    return [m[1] for r in regions if r["stocks"] and r["stocks"]["value"] is not None and (m := re.match(r"series:(.+)@", r["stocks"]["ref"] or ""))]


def _opening_days(today: date, ahead: int = 14) -> list[str]:
    """The days on which the gasoline specifications open until the next publication: today in the season, else the middle of the next summer (``openingDay`` in when.ts)."""
    days = [today + timedelta(days=i) for i in range(ahead + 1)]
    return list(dict.fromkeys(d.isoformat() if 4 <= d.month <= 10 else f"{d.year + (d.month > 10)}-07-15" for d in days))


def _earlier(day: str, freq: str, periods: int) -> str:
    """The date so many months or weeks before, as ``stepPeriod`` in app/periods.ts."""
    d = date.fromisoformat(day)
    if freq == "W":
        return (d - timedelta(weeks=periods)).isoformat()
    after = d.year * 12 + d.month - periods                       # the month after the one that is meant, counted from zero
    return (date(after // 12, after % 12 + 1, 1) - timedelta(days=1)).isoformat()


def _first_line(cells: list[dict], region: str) -> str | None:
    """The series that the coverage tab opens with (``firstCell`` in data/facts.ts): the one with most blanks in the region."""
    real = [c for c in cells if c["status"] != "none" and not (c["component"] == "product_supplied" and c["zeros"] > c["observations"] / 2)]
    here = [c for c in real if c["region"] == region] or real
    if not here:
        return None
    product = next((c for c in here if c["missing"] >= 12), here[0])["product"]
    return max((c for c in here if c["product"] == product), key=lambda c: (c["missing"], c["silent"]))["key"]


def _week_before(day: str) -> str:
    """The last Friday before a day."""
    d = date.fromisoformat(day) - timedelta(days=1)
    return (d - timedelta(days=(d.weekday() - 4) % 7)).isoformat()


def _references(answer: Any) -> Iterator[str]:
    """Every reference in an answer, such as ``series:W.stocks_end.DISTILLATE.P1@2026-12-18``."""
    if isinstance(answer, dict):
        if isinstance(answer.get("ref"), str) and "@" in answer["ref"]:
            yield answer["ref"]
        answer = list(answer.values())
    if isinstance(answer, list):
        for x in answer:
            yield from _references(x)


def _with_ids(scenario: dict) -> dict:
    """The interface gives each shock an id before it asks, by this rule (``withIds`` in app/scenario.ts)."""
    named = lambda rows, letter: rows if all(x.get("id") for x in rows) else [{**x, "id": x.get("id") or f"{letter}{i + 1}"} for i, x in enumerate(rows)]
    return {**scenario, "focus": None, "shocks": named(scenario.get("shocks") or [], "s"), "responses": named(scenario["responses"], "r") if scenario.get("responses") else None}


@dataclass(frozen=True)
class Request:
    url: str
    body: Any = None


def _fill(text: str, place: Place) -> str:
    """Put the values into the places. A date may move by days: ``{week-364}``."""
    def value(m: re.Match) -> str:
        name, days = m[1], int(m[2] or 0)
        found = str(place[name])
        if days:
            return (date.fromisoformat(found) + timedelta(days=days)).isoformat()
        return found

    return re.sub(r"\{(\w+?)([+-]\d+)?\}", value, text)


def requests(sets: dict[str, list[Place]]) -> Iterator[tuple[str, Request]]:
    """Every request of requests.json, with the product that it is about."""
    for line in json.loads(REQUESTS.read_text(encoding="utf-8"))["saved"]:
        if line["for"] not in sets:
            raise SystemExit(f"requests.json names a set that does not exist: {line['for']}. There are: {', '.join(sorted(sets))}.")
        for place in sets[line["for"]]:
            for ask in line["ask"]:
                if isinstance(ask, str):
                    yield place.get("product", ""), Request(_fill(ask, place))
                else:
                    yield place.get("product", ""), Request(_fill(ask["post"], place), _body(ask["body"], place))


def _body(shape: Any, place: Place) -> Any:
    """A body with its places filled. A text that is nothing but one place becomes the value itself, such as a whole scenario."""
    if isinstance(shape, dict):
        return {k: _body(v, place) for k, v in shape.items()}
    if isinstance(shape, list):
        return [_body(v, place) for v in shape]
    if isinstance(shape, str):
        return place[shape[1:-1]] if re.fullmatch(r"\{\w+\}", shape) else _fill(shape, place)
    return shape


# -- saving ------------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Saved:
    key: str
    name: str
    status: int
    size: int
    seconds: float
    fingerprint: str
    words: str = ""


_app: Application | None = None


def _ready() -> Application:
    global _app
    _app = _app or Application()
    return _app


def _plan() -> dict[str, list[Place]]:
    return places(_ready().ask)


def _save(job: tuple[Path, list[Request]]) -> list[Saved]:
    folder, wanted = job
    app, out, stop = _ready(), [], folder / "stop"
    for r in wanted:
        if stop.exists():                           # there is a mistake already, so the rest would be work for nothing
            break
        start = time.perf_counter()
        a, key = app.ask(r.url, r.body), request_key(r.url, r.body)
        data, words = a.data, ""
        if a.status != 200:
            said = a.json() if "json" in a.kind else {"error": a.data[:200].decode(errors="replace")}
            words = str(said.get("error", ""))
            data = json.dumps(dict(zip(REFUSAL, (a.status, words))) | {k: v for k, v in said.items() if k not in REFUSAL}, separators=(",", ":"), ensure_ascii=False).encode()
        elif a.file:                                # replyOf in snapshot.ts gives the text back as a file
            data = json.dumps({"file": a.file, "type": a.kind, "text": a.data.decode("utf-8")}, separators=(",", ":"), ensure_ascii=False).encode()
        elif "json" not in a.kind:
            words = f"The answer is {a.kind}, not JSON."
        name = file_name(key)
        (folder / f"{name}.json").write_bytes(data)
        out.append(Saved(key, name, a.status, len(data), time.perf_counter() - start, hashlib.sha256(data).hexdigest(), words))
        if _broken(out[-1]) or _mistaken(out[-1]):
            stop.touch()
    return out


def _batches(wanted: list[tuple[str, Request]], folder: Path) -> list[tuple[Path, list[Request]]]:
    """One batch for each product, because the application remembers what it worked out for a product. Large ones come first.
    A batch starts with one request of each kind, so a mistake in requests.json shows after a minute and not after half an hour."""
    by: dict[str, list[Request]] = {}
    for product, r in wanted:
        by.setdefault(product, []).append(r)
    rest = by.pop("", [])
    batches = []
    for batch in [by[p] for p in sorted(by, key=lambda p: -len(by[p]))] + [rest[i::6] for i in range(6)]:
        first = {urlsplit(r.url).path: r for r in reversed(batch)}
        batches.append([*first.values(), *(r for r in batch if first[urlsplit(r.url).path] is not r)])
    return [(folder, b) for b in batches if b]


#: FastAPI's words for an input that does not exist or has the wrong form. They mean that requests.json has a mistake, and not that EIA publishes nothing.
MISTAKE = re.compile(r"^[\w.]+: (Input|Field|Value|String|List)\b|^No such endpoint|^Not Found$")


def _broken(s: Saved) -> bool:
    return s.status >= 500


def _mistaken(s: Saved) -> bool:
    return bool(s.words and (s.status == 200 or MISTAKE.search(s.words)))


def save(out: Path, workers: int = 2, only: str = "") -> Path:
    """Ask for everything and write it to ``out``/<version>/. Returns that folder. Its name changes with any figure."""
    out.mkdir(parents=True, exist_ok=True)
    draft = out / "draft"
    draft.mkdir(exist_ok=True)
    for old in draft.iterdir():
        old.unlink()
    start = time.monotonic()
    # An executor passes every failure on. A Pool would wait for ever if a worker ended before it answered.
    with ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn")) as pool:
        sets = pool.submit(_plan).result()
        wanted = list({request_key(r.url, r.body): (p, r) for p, r in requests(sets) if only in r.url}.values())
        print(f"{len(wanted):,} requests, {workers} at a time", flush=True)
        saved: list[Saved] = []
        for done in as_completed([pool.submit(_save, batch) for batch in _batches(wanted, draft)]):
            saved += done.result()
            print(f"   {len(saved):,} answers after {time.monotonic() - start:.0f} s", flush=True)
    _check(saved)
    saved.sort(key=lambda s: s.name)
    names = array.array("I", (int(s.name[:8], 16) for s in saved))
    (draft / "saved.bin").write_bytes(names.tobytes() if sys.byteorder == "little" else _swapped(names))
    (draft / "requests.json").write_text(json.dumps({s.name: s.key for s in saved}, indent=0, ensure_ascii=False), encoding="utf-8")
    meta = json.loads((draft / f"{file_name('/api/meta')}.json").read_bytes()) if not only or only in "/api/meta" else {"dataset_version": "trial"}
    version = f"{meta['dataset_version']}-{hashlib.sha256(''.join(s.name + s.fingerprint for s in saved).encode()).hexdigest()[:8]}"
    final = out / version
    if final.exists():
        for f in final.iterdir():
            f.unlink()
        final.rmdir()
    os.replace(draft, final)
    _report(saved, time.monotonic() - start)
    return final


def _swapped(names: array.array) -> bytes:
    names.byteswap()
    return names.tobytes()


def _check(saved: list[Saved]) -> None:
    twice = [n for n, k in Counter(s.name for s in saved).items() if k > 1]
    if twice:
        raise SystemExit(f"Two requests have the same file name: {[s.key for s in saved if s.name == twice[0]]}. Change file_name here and fileName in snapshot.ts.")
    broken = [s for s in saved if _broken(s)]
    if broken:
        raise SystemExit(f"{len(broken)} requests ended with an error of the server:\n" + "\n".join(f"   {s.status} {s.key[:200]}: {s.words[:200]}" for s in broken[:12]))
    wrong = [s for s in saved if _mistaken(s)]
    if wrong:
        raise SystemExit("Correct these lines of tools/site/requests.json:\n" + "\n".join(f"   {s.key[:200]}: {s.words[:200]}" for s in wrong[:12]))


def _report(saved: list[Saved], seconds: float) -> None:
    print(f"{len(saved):,} answers, {sum(s.size for s in saved) / 1e6:.0f} MB, in {seconds:.0f} s")
    refused: dict[tuple[str, str], int] = Counter((s.key.split("?")[0], re.sub(r"\d[\d,.-]*", "#", s.words)[:90]) for s in saved if s.status != 200)
    for (path, words), n in sorted(refused.items(), key=lambda x: -x[1])[:15]:
        print(f"   {n:4d} refusals of {path}: {words}")
    slow, heavy = Counter(), Counter()
    for s in saved:
        path = re.sub(r"(/api/(?:refineries|autopsy|specs/area|data/documents))/.*", r"\1/…", s.key.split("?")[0].split(" {")[0])
        slow[path] += s.seconds
        heavy[path] += s.size
    print("   longest work:", ", ".join(f"{p.removeprefix('/api/')} {t:.0f} s" for p, t in slow.most_common(6)))
    print("   most space:  ", ", ".join(f"{p.removeprefix('/api/')} {b / 1e6:.0f} MB" for p, b in heavy.most_common(6)))


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, help="folder for the answers. They go to a sub-folder that is named after the dataset")
    p.add_argument("--workers", type=int, default=max(1, min(4, (os.cpu_count() or 2) - 1)), help="processes that work side by side, about 400 MB each")
    p.add_argument("--only", default="", help="only addresses that hold this text")
    p.add_argument("--list", action="store_true", help="print the requests and ask nothing")
    args = p.parse_args()
    if args.list:
        for _, r in requests(places(Application().ask)):
            if args.only in r.url:
                print(request_key(r.url, r.body)[:300])
        return 0
    if not args.out:
        p.error("--out is missing")
    print(save(args.out, args.workers, args.only))
    return 0


if __name__ == "__main__":
    sys.exit(main())
