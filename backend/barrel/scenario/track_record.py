"""How close would the engine have come? Past losses of Gulf Coast refining, run again from the day before.

Each replay sees only what was public on the day before the event. Into the scenario goes one thing that nobody knew then:
how far crude runs fell in each week, as EIA reported it later. Everything else is BARREL's own default. Out come stocks
against the baseline, and they are compared with what stocks really did against the usual change of the season.

The comparison is hard on the engine in one way: other things happened in those weeks as well, and they are all in the real
figures. It is soft in another: nobody knows the size of a loss on the day before.

``results.limits`` quotes the averages. A test works them out again, so the words stay true. To see every episode, run
``python -m barrel.scenario.track_record`` in the ``backend`` folder.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..store.repo import Repo, get_repo
from . import engine as N
from .evidence import LOSSES, runs_against_usual, stocks_against_usual
from .shocks import P, R, Scenario

EPISODES = ("Harvey", "Laura", "the freeze of February 2021", "Ida", "the cold of December 2022")            # weekly runs and capacity by region begin in 2010, and a replay needs six years of stocks before it
WEEKS = 9
SMALLEST = 0.002                    # a weekly fall of less than this share of capacity is no shock
PUBLIC_FROM = pd.Timestamp("2023-05-01")        # EIA had published every month of the last episode by then


@dataclass(frozen=True)
class Replay:
    name: str
    lost: float                                             # crude not run, MMbbl
    engine: dict[tuple[str, str], np.ndarray]               # region and product -> stocks against baseline at the end of each week, MMbbl
    real: dict[tuple[str, str], np.ndarray]                 # the same, against the usual change of the season


def replay(repo: Repo, name: str, **changes) -> Replay:
    """One episode. ``changes`` go into the scenario, for example ``overrides``."""
    day = pd.Timestamp(LOSSES[name])
    runs = repo.get("W.refinery_inputs.CRUDE.P3")
    known = runs.index[runs.index < day][-1]                # the last report week before the event
    fall, capacity = runs_against_usual(runs, day, WEEKS)[0], float(repo.get("W.capacity_operable.CRUDE.P3").asof(known))
    start = known + pd.Timedelta(days=1)
    shocks = [dict(type="utilization_cut", region="P3", points=float(np.clip(100 * x / capacity, 0.1, 100)), days=7, start=(start + pd.Timedelta(days=7 * k)).date(), label=f"Week {k + 1}") for k, x in enumerate(fall) if x > SMALLEST * capacity]
    run = N.run(repo.view((day - pd.Timedelta(days=1)).strftime("%Y-%m-%d")), Scenario.model_validate({"name": name, "shocks": shocks, "horizon_days": 100, **changes}), bands=False)
    ends = [run.base.dates.get_loc(start + pd.Timedelta(days=7 * k + 6)) for k in range(WEEKS)]
    engine, real = {}, {}
    for product in ("GASOLINE", "DISTILLATE", "JET"):
        for region in R:
            cell, stocks = run.cell(R[region], P[product]), repo.series("W", "stocks_end", product, region)
            engine[region, product] = run.main.gap[ends, cell, 0] if cell is not None else np.zeros(WEEKS)
            real[region, product] = stocks_against_usual(stocks, day, WEEKS)
        for table in (engine, real):
            table["US", product] = sum(table[r, product] for r in R)
    return Replay(name, float(fall.clip(min=0).sum() * 7 / 1000), engine, real)


def worst(replays: list[Replay], region: str, product: str) -> tuple[float, float]:
    """The largest gap within the nine weeks, averaged over the episodes: in the engine and in reality, in MMbbl below."""
    return tuple(-float(np.mean([min(side(x)[region, product].min(), 0.0) for x in replays])) for side in (lambda x: x.engine, lambda x: x.real))


def main() -> None:
    repo = get_repo()
    replays = [replay(repo, name) for name in EPISODES]
    for x in replays:
        print(f"\n{x.name}: {x.lost:.0f} MMbbl of crude not run")
        for (region, product), path in x.engine.items():
            if region in {"P1", "P3", "US"} and product != "JET":
                print(f"  {region:2} {product:10} engine {' '.join(f'{v:6.1f}' for v in path)} | real {' '.join(f'{v:6.1f}' for v in x.real[region, product])}")
    print("\nLargest gap, average of all episodes, MMbbl below: engine and reality")
    for product in ("GASOLINE", "DISTILLATE", "JET"):
        print(f"  {product:10} " + ", ".join(f"{region} {a:.1f} and {b:.1f}" for region in ("P1", "P2", "P3", "US") for a, b in [worst(replays, region, product)]))


if __name__ == "__main__":
    main()
