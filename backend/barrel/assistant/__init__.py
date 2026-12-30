"""The assistant: plain questions, answered by a fixed set of tools.

    lexicon.py      the words it knows, and what each one means
    names.py        words that come from the dataset: countries, trade regions, refineries, companies, events, places and towns
    reader.py       turns a question into products, regions, measures, dates and sizes
    choose.py       the rules that pick a tool, and the subjects BARREL does not cover
    tool.py         what a tool is, and how its inputs are filled in
    registry.py     every tool there is, and the example questions
    engine.py       runs the steps above for one question: reads it, picks a tool, asks for a missing part, runs it
    model.py        optional language model. Off by default. It may only choose among the same tools

    answer.py       what an answer is made of. Every figure carries a reference
    phrases.py      sentences that several tools share
    links.py        addresses of screens and of the endpoints that show a figure
    endpoints.py    reads other parts of BARREL through their own endpoints
    tracks.py       finds one published or balance line, with its comparisons

    tools_stocks.py     why stocks moved, the largest gaps to normal, the largest changes, the usual pattern
    tools_flows.py      where supply comes from, trade by country, one corridor, where a region's barrels go, and the movements that stand out
    tools_lines.py      one figure, a history, a comparison, a whole balance
    tools_scenarios.py  what a change does to stocks, scenarios side by side, what it takes to replace the barrels, and how large a change stocks can take
    tools_supply.py     the next barrel and what it costs when it lands, and the cheapest way to move a month's barrels
    tools_specs.py      which gasoline can be sold where and when, and whether one blend may go to one place
    tools_markets.py    tightness, alerts, regimes, similar periods, prices, fair value, forecasts
    tools_arbitrage.py  whether a price gap pays for the trip, with the pipeline tariff on file
    tools_refining.py   one refinery and what it makes, the refinery model under other conditions, and what a barrel of crude earns
    tools_nowcast.py    what the next weekly report should show
    tools_outlook.py    the balance for the months ahead, with EIA's own outlook
    tools_records.py    how good the forecasts and the refinery model have been, the ledger, the checks on the data, and what EIA revised
    tools_events.py     storms, outages and policy changes, with a source for each fact
    tools_autopsy.py    what one event did to the market and how long it took to pass, and the largest moves on record
    tools_about.py      the morning brief, the data sources, what EIA publishes and leaves out, and conversions
    tools_reference.py  the list of refineries, release dates, where a figure comes from, what a word means, help

The words of a question are only ever compared with the fixed lists in ``lexicon.py``. They are
never run, never put in a query and never used as a file name. A tool receives identifiers from
those lists, numbers and dates, and nothing else. A question about how to damage, enter or stop a
real site is refused before any tool is chosen, and no language model sees it.
"""
