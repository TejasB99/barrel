"""Every tool the assistant has. Nothing outside this list can run."""

from __future__ import annotations

from . import tools_about, tools_arbitrage, tools_autopsy, tools_basins, tools_events, tools_flows, tools_lines, tools_markets, tools_nowcast, tools_outlook, tools_records, tools_reference, tools_refining, tools_scenarios, tools_specs, tools_stocks, tools_supply
from .tool import Tool

_TOOLS: dict[str, Tool] = {t.id: t for m in (tools_stocks, tools_flows, tools_lines, tools_basins, tools_scenarios, tools_supply, tools_specs, tools_markets, tools_arbitrage, tools_outlook, tools_nowcast, tools_records, tools_events, tools_autopsy, tools_refining, tools_about, tools_reference) for t in m.TOOLS}

#: The example questions on the screen. The tests ask every one of them as written.
EXAMPLES = (
    "Why are East Coast distillate inventories declining?",
    "Which region is most dependent on domestic receipts?",
    "Show me the largest seasonal inventory deviations.",
    "Compare Gulf Coast gasoline production with exports.",
    "What happens if East Coast receipts fall by 100 kb/d?",
    "Find historical periods similar to current conditions.",
    "Which markets experienced the largest changes this week?",
    "How much replacement supply is required in this scenario?",
)


#: The tools by subject, in the order in which a trader would look for them. The screen lists the example questions under these headings,
#: and a test fails while a new tool has none.
SUBJECTS: dict[str, tuple[str, ...]] = {
    "Stocks and balances": ("look_up", "explain_stocks", "deviations", "changes", "usual_pattern", "history", "compare", "balance", "basins"),
    "Movements and trade": ("corridor", "movements", "destinations", "dependency", "trade", "next_barrel", "least_cost"),
    "Prices": ("price", "price_moves", "arbitrage", "fair_value"),
    "Next report and forecasts": ("next_report", "forecast", "forward_balance", "accuracy"),
    "What if": ("run_scenario", "compare_scenarios", "replacement", "reverse"),
    "What stands out": ("brief", "tightness", "alerts", "regime", "similar_periods"),
    "Past events": ("events", "autopsy", "past_moves"),
    "Refineries": ("refineries", "refinery", "refinery_run", "refinery_margin"),
    "Gasoline rules": ("gasoline_rules", "blend_check"),
    "Data and words": ("releases", "source", "data_sources", "coverage", "data_checks", "define", "convert", "help"),
}


def subject_of(id: str) -> str:
    return next((title for title, ids in SUBJECTS.items() if id in ids), "More")


def tools() -> tuple[Tool, ...]:
    return tuple(_TOOLS.values())


def tool(id: str) -> Tool | None:
    return _TOOLS.get(id)
