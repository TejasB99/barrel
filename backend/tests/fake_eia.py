"""A small EIA that answers like the real one, for the tests of the daily update. Not a test file by itself.

Its petroleum file holds a tiny market that adds up: weekly stocks of crude and distillate, a monthly balance of distillate for
five regions and the United States, retail prices, and a spot price that the public edition must not show. The names and units of
the series are the real ones, so BARREL's own pipeline reads the file and runs every check on it.

The attributes say what EIA has published (``week``, ``month``, ``retail``, ``outlook``), what it corrected (``revised``) and
what is wrong at the moment (``fault``).
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import zipfile
from datetime import date, timedelta
from pathlib import Path

import httpx
import pandas as pd

from barrel.ingest import checks

REGIONS = ("P1", "P2", "P3", "P4", "P5")
FIRST_WEEK, FIRST_MONTH = date(2019, 1, 4), date(2019, 1, 31)
#: Which rows of the real list of series this small market has.
LINES = {("W", "stocks_end", "DISTILLATE"), ("W", "stocks_commercial", "CRUDE"), ("W", "price_retail", "RETAIL_DIESEL"), ("D", "price_spot", "WTI"), ("M", "price_first_purchase", "LLS"),
         *(("M", c, "DISTILLATE") for c in ("stocks_end", "stock_change", "refinery_production", "imports", "exports", "net_receipts", "product_supplied"))}


def write_map(real: Path, target: Path) -> None:
    """The part of the real list of series that this market needs."""
    with real.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        rows = [r for r in reader if (r["freq"], r["component"], r["product"]) in LINES and r["region"] in {*REGIONS, "US", "Cushing, OK"}
                or r["component"] == "imports_from" and r["product"] == "DISTILLATE" and r["region"] == "US" and r["partner"] == "Canada"]
    with target.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, reader.fieldnames)
        writer.writeheader()
        writer.writerows(rows)


class FakeEia:
    def __init__(self, series_map: Path):
        with series_map.open(encoding="utf-8", newline="") as f:
            self.rows = list(csv.DictReader(f))
        self.week, self.api_week = date(2026, 12, 18), date(2026, 12, 18)
        self.month, self.retail = date(2026, 9, 30), date(2026, 12, 21)
        self.outlook, self.spot = 1, 60.0
        self.revised: dict[tuple[str, str], float] = {}         # (key, period) -> the figure that EIA gives now
        self.fault: str | None = None
        self.down: set[str] = set()                              # files and tables of the API that do not answer
        self.gone: set[str] = set()                              # series that EIA took out of the API, such as WCESTP51
        self.asked: list[tuple[str, int]] = []

    # -- the market ----------------------------------------------------------
    @staticmethod
    def _wave(i: int, region: int, size: float) -> int:
        return round(size * (1.4 - 0.2 * region) + size * 0.08 * math.sin(i / 8 + region))

    def values(self, row: dict[str, str]) -> list[tuple[str, float]]:
        """The figures of one series, oldest first."""
        freq, component, region = row["freq"], row["component"], row["region"]
        key = f"{freq}.{component}.{row['product']}.{region}"
        if freq == "W" and component != "price_retail":
            weeks = [FIRST_WEEK + timedelta(weeks=i) for i in range((self.week - FIRST_WEEK).days // 7 + 1)]
            return self._figures(key, weeks, lambda i: self._regions(region, lambda r: self._stock(i, r, component)))
        if freq == "W":
            days = [date(2026, 1, 5) + timedelta(weeks=i) for i in range((self.retail - date(2026, 1, 5)).days // 7 + 1)]
            return self._figures(key, days, lambda i: round(3.5 + 0.01 * i, 3))
        if freq == "D":
            days = [self.week - timedelta(days=n) for n in range(60, -1, -1) if (self.week - timedelta(days=n)).weekday() < 5]
            return self._figures(key, days, lambda i: round(self.spot + 0.1 * i, 2))
        months = [d.date() for d in pd.date_range(FIRST_MONTH, self.month, freq="ME")]
        if component.startswith("price"):
            return self._figures(key, months, lambda i: round(60 + 5 * math.sin(i / 6), 2))
        if component == "imports_from":
            return self._figures(f"{key}.Canada", months, lambda i: 900 + i)
        return self._figures(key, months, lambda i: self._regions(region, lambda r: self._monthly(component, i, r)))

    def _figures(self, key: str, days: list[date], value) -> list[tuple[str, float]]:
        pattern = "%Y%m" if key.startswith("M") else "%Y%m%d"
        return [(d.strftime(pattern), self.revised.get((key, d.isoformat()), value(i))) for i, d in enumerate(days)]

    @staticmethod
    def _regions(region: str, value) -> float:
        return sum(value(r) for r in range(5)) if region == "US" else value(REGIONS.index(region))

    def _stock(self, i: int, r: int, component: str) -> float:
        return self._wave(i, r, 90_000 if component == "stocks_commercial" else 24_000)

    def _monthly(self, component: str, i: int, r: int) -> float:
        stock = lambda n: self._wave(n * 4, r, 24_000)
        change = stock(i) - stock(i - 1) if i else 0
        receipts = (4_000, 500, -4_900, 100, 300)[r]
        flows = {"refinery_production": self._wave(i, r, 20_000), "imports": 600 + 10 * r, "exports": 2_000 + 5 * r, "net_receipts": receipts}
        flows["product_supplied"] = flows["refinery_production"] + flows["imports"] + receipts - flows["exports"] - change
        return {**flows, "stocks_end": stock(i), "stock_change": change}[component]

    # -- the files -----------------------------------------------------------
    def petroleum(self) -> bytes:
        lines = []
        for row in self.rows:
            data = self.values(row)
            if self.fault == "wrong figures" and row["component"] == "stocks_end" and row["region"] == "P3":
                data = [(p, v * 10) for p, v in data]
            if self.fault == "lost series" and row["component"] == "stocks_commercial" and row["region"] == "P3":
                continue
            lines.append(self._line(row["series_id"], row["name"], row["units"], row["freq"], data))
        lines.append('{"category_id":"1","name":"a category, not a series"}')
        return self._zip("PET.txt", lines)

    def steo(self) -> bytes:
        months = [d.date() for d in pd.date_range("2018-01-31", "2027-12-31", freq="ME")]
        lines = [self._line(name, name, "million barrels per day", "M", [(d.strftime("%Y%m"), round(5 + n + math.sin(i / 6) + (self.outlook * 0.01 if d > self.month else 0), 4)) for i, d in enumerate(months)])
                 for n, name in enumerate(sorted(checks.outlook_series()))]
        return self._zip("STEO.txt", lines)

    @staticmethod
    def _line(name: str, words: str, units: str, freq: str, data: list[tuple[str, float]]) -> str:
        newest_first = [[p, v] for p, v in reversed(data)]
        return json.dumps({"series_id": name, "name": words, "units": units, "unitsshort": units, "f": freq, "start": data[0][0], "end": data[-1][0],
                           "last_updated": "2026-12-08T11:00:00-05:00", "data": newest_first}, separators=(",", ":"))

    @staticmethod
    def _zip(name: str, lines: list[str]) -> bytes:
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(zipfile.ZipInfo(name, (2026, 12, 1, 0, 0, 0)), "\n".join(lines), zipfile.ZIP_DEFLATED)
        return out.getvalue()

    def api(self, route: str, start: str) -> dict:
        """Weekly figures as the API gives them. This market has stocks only, so the other tables are empty."""
        kept, self.week = self.week, self.api_week
        try:
            rows = [{"period": f"{p[:4]}-{p[4:6]}-{p[6:]}", "series": r["series_id"].split(".")[1], "value": str(v)}
                    for r in self.rows if route == "stoc/wstk" and r["freq"] == "W" and r["component"].startswith("stocks") for p, v in self.values(r)]
        finally:
            self.week = kept
        rows = [r for r in rows if r["period"] >= start and r["series"] not in self.gone]
        if self.fault == "half a week":
            rows = [r for r in rows if r["period"] <= self.week.isoformat() or r["series"].startswith("WD")]
        return {"response": {"total": len(rows), "data": rows}}

    # -- answers -------------------------------------------------------------
    def answer(self, request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[-1]
        if request.url.host == "api.eia.gov":
            table = request.url.path.removeprefix("/v2/petroleum/").removesuffix("/data/")
            if self.down & {"API", table}:
                raise httpx.ConnectError("no route to the server")
            return httpx.Response(200, json=self.api(table, request.url.params["start"]))
        if name in self.down:
            self.asked.append((name, 0))
            raise httpx.ConnectError("no route to the server")
        data = {"PET.zip": self.petroleum, "STEO.zip": self.steo}[name]()
        if name == "PET.zip" and self.fault == "error page":
            data = b"<html>Service unavailable</html>"
        if name == "PET.zip" and self.fault == "cut short":
            data = data[: len(data) // 2]
        if name == "PET.zip" and self.fault == "damaged inside":
            middle = len(data) // 2
            data = data[:middle] + bytes(b ^ 0xFF for b in data[middle:middle + 64]) + data[middle + 64:]
        mark = f'"{hashlib.md5(data).hexdigest()}"'
        same = request.headers.get("if-none-match") == mark
        self.asked.append((name, 304 if same else 200))
        return httpx.Response(304) if same else httpx.Response(200, content=data, headers={"etag": mark, "last-modified": "Thu, 24 Dec 2026 10:43:18 GMT"})

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self.answer))
