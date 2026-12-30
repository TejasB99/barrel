"""Write data/reference/fallback_observations.json.

These historical EIA figures were collected before BARREL's first download. They serve two
purposes: a regression test for ingestion, and the minimum dataset BARREL can still
display if every download fails. They are real observations, never extended or
interpolated.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from barrel.config import get_settings  # noqa: E402

WEEKS = ["2026-11-13", "2026-11-20", "2026-11-27", "2026-12-04", "2026-12-11", "2026-12-18"]
STOCKS = {
    "GASOLINE": {
        "P1": [51839, 52632, 53152, 53962, 55538, 55651], "P2": [45269, 45995, 47756, 48581, 49424, 49534],
        "P3": [83407, 84450, 83443, 86307, 87028, 88130], "P4": [7126, 7309, 7378, 7634, 7772, 7948],
        "P5": [28309, 27297, 27091, 26751, 26583, 25958],
    },
    "DISTILLATE": {
        "P1": [24419, 24218, 25573, 27364, 26308, 27488], "P2": [23105, 23266, 23666, 26276, 26756, 27235],
        "P3": [42798, 43920, 43083, 43377, 44433, 44795], "P4": [3116, 3127, 3323, 3562, 3648, 3608],
        "P5": [11462, 11085, 11164, 12124, 12195, 11874],
    },
    "JET": {
        "P1": [10746, 10659, 10994, 9810, 11101, 10438], "P2": [6635, 7080, 7192, 7188, 7420, 7599],
        "P3": [15408, 14055, 15532, 15391, 14624, 15096], "P4": [685, 678, 759, 794, 848, 872],
        "P5": [10670, 10733, 10954, 10437, 10265, 10938],
    },
}
MONTH = "2026-09-30"
DISTILLATE_BALANCE = {
    "P1": {"refinery_production": 8078, "biofuel_production": 0, "imports": 2929, "net_receipts": 20509, "exports": 87,
           "product_supplied": 30778, "stock_change": 652, "stocks_end": 21537},
    "P3": {"refinery_production": 89807, "biofuel_production": 12, "imports": 194, "net_receipts": -23026, "exports": 41952,
           "product_supplied": 24663, "stock_change": 372, "stocks_end": 43617},
}


def main() -> None:
    rows = [
        {"key": f"W.stocks_end.{product}.{region}", "period": week, "value": value, "unit": "kb"}
        for product, regions in STOCKS.items() for region, values in regions.items() for week, value in zip(WEEKS, values, strict=True)
    ]
    rows += [
        {"key": f"M.{component}.DISTILLATE.{region}", "period": MONTH, "value": value, "unit": "kb"}
        for region, parts in DISTILLATE_BALANCE.items() for component, value in parts.items()
    ]
    out = get_settings().reference_dir / "fallback_observations.json"
    out.write_text(json.dumps({
        "source": "U.S. Energy Information Administration, collected before BARREL's first download",
        "note": "Historical observations for regression testing and last-resort display. Not current. Never extended.",
        "observations": rows,
    }, indent=1), encoding="utf-8")
    print(len(rows), "observations ->", out)


if __name__ == "__main__":
    main()
