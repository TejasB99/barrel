"""Scenarios: what happens to stocks if something changes, and how big a change it takes.

What a run uses, in order:

    baseline.py    where stocks and flows are heading if nothing unusual happens
    shocks.py      what a scenario contains, its assumptions, and how each shock changes the flows
    evidence.py    what the data says about yields, refineries, cold weather and past storms
    responses.py   what the market can do about a shortage, and how fast
    engine.py      runs a scenario day by day and checks that every barrel is accounted for
    results.py     turns a run into the paths, tables and sentences that the screen shows

What is built on a run:

    templates.py   ready-made scenarios, sized from history
    compare.py     two to four scenarios side by side
    reverse.py     starts from an outcome and works back to the change that would cause it
    saved.py       keeps scenarios on this computer
    form.py        the fields and limits behind the screen's forms

Moving barrels between regions (the network screen) lives here too: ``logistics.py``, ``marginal.py``,
``specification.py`` and the ``network_*.py`` files.

Everything here is hypothetical. Results are arithmetic on public data and on assumptions
the user can change. They are not forecasts of events or prices.
"""
