"""The newest weekly figures, from EIA's API.

EIA rebuilds its bulk file the morning after a weekly release. Its API has the same
figures at release time. BARREL takes all history from the bulk file and, when a free
API key is present, adds only the weeks the bulk file does not have yet.

A week is added only when EIA has finished publishing it, and only if the API agrees with
the bulk file on the week they share. That catches a changed unit or a redefined series.
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from ..core.calendar import release_for
from ..store.raw import RawFile, SourceUnavailable

if TYPE_CHECKING:
    from ..config import Settings
    from ..ingest.build import IngestContext
    from ..ingest.normalize import MapRow
    from ..store.raw import RawStore

SOURCE = "eia_api"
URL = "https://api.eia.gov/v2/petroleum/{}/data/"
#: The tables that hold every weekly series of BARREL's list, except prices.
ROUTES = ("stoc/wstk", "sum/sndw", "pnp/wiup", "pnp/wprodrb", "pnp/wprodr", "pnp/wprodb", "pnp/wprode", "move/wkly", "cons/wpsup")
COMPLETE = 0.97      # share of last week's series that must be out before a new week counts as published
AGREE = 0.90         # share of figures that must match the bulk file; EIA may correct a few


def _check(data: bytes) -> None:
    response = json.loads(data)["response"]
    if int(response["total"]) > len(response["data"]):
        raise ValueError("the reply was cut short")


def _fetch(ctx: IngestContext, route: str, start: pd.Timestamp) -> RawFile | None:
    try:
        f = ctx.raw.fetch(SOURCE, f"weekly_{route.replace('/', '_')}.json", URL.format(route), check=_check,
                          params={"frequency": "weekly", "data[0]": "value", "start": f"{start:%Y-%m-%d}", "length": "5000"},
                          secret_params={"api_key": ctx.settings.eia_api_key})
    except SourceUnavailable:
        return None
    return None if f.stale else f


def _parse(files: list[RawFile]) -> pd.DataFrame:
    rows = [r for f in files for r in json.loads(f.path.read_bytes())["response"]["data"]]
    t = pd.DataFrame({
        "source_series_id": [f"PET.{r['series']}.W" for r in rows],
        "period": pd.to_datetime([r["period"] for r in rows]),
        "value": pd.to_numeric(pd.Series([r.get("value") for r in rows], dtype=object), errors="coerce").to_numpy(dtype=float),
    })
    t["flag"] = np.where(t.value.isna(), "missing", "")
    # Several tables repeat the same series.
    return t.drop_duplicates(["source_series_id", "period"], ignore_index=True)


def published(raw: RawStore, settings: Settings, wanted: set[str], week: pd.Timestamp) -> tuple[set[str], set[str]]:
    """The series among ``wanted`` for which the API has a figure of one week, and those with a figure of the week before.

    For a look before a refresh, so it needs no dataset. Raises ``SourceUnavailable`` if a table does not answer.
    """
    ctx, before = SimpleNamespace(raw=raw, settings=settings), week - timedelta(days=7)
    with ThreadPoolExecutor(4) as pool:
        files = [f for f in pool.map(lambda r: _fetch(ctx, r, before), ROUTES) if f]
    if len(files) < len(ROUTES):
        raise SourceUnavailable("EIA's API did not answer")
    fresh = _parse(files)
    fresh = fresh[fresh.source_series_id.isin(wanted) & fresh.value.notna()]
    return set(fresh.source_series_id[fresh.period == week]), set(fresh.source_series_id[fresh.period == before])


def add_newest_weeks(ctx: IngestContext, obs: pd.DataFrame, rows: list[MapRow], now: datetime | None = None) -> pd.DataFrame:
    """``obs`` with any newer weeks added, or unchanged if there is nothing that is safe to add."""
    if not ctx.settings.eia_api_key or ctx.settings.offline:
        return obs
    wanted = {r.series_id for r in rows if r.freq == "W" and not r.component.startswith("price")}
    weekly = obs[obs.source_series_id.isin(wanted)]
    if weekly.empty:
        return obs
    latest = weekly.period.max()
    if release_for("W", (latest + timedelta(days=7)).date()).at > (now or datetime.now(timezone.utc)):
        return obs      # nothing newer exists yet

    with ThreadPoolExecutor(4) as pool:
        files = [f for f in pool.map(lambda r: _fetch(ctx, r, latest), ROUTES) if f]
    warn = ctx.build.report["warnings"].append
    no_answer = "EIA's API did not answer{}, so the latest week will arrive with tomorrow's bulk file."
    if not files:
        warn(no_answer.format(""))
        return obs
    fresh = _parse(files)
    fresh = fresh[fresh.source_series_id.isin(wanted) & (fresh.period >= latest)]
    week = fresh.period.max() if len(fresh) else latest
    if week <= latest:
        ctx.note(f"EIA has not published the week after {latest:%d %B %Y} yet.")
        return obs

    before = weekly[(weekly.period == latest) & weekly.value.notna()]
    out = before.source_series_id.isin(fresh[fresh.period == week].source_series_id)
    if out.mean() < COMPLETE and len(files) < len(ROUTES):
        warn(no_answer.format(f" {len(ROUTES) - len(files)} of {len(ROUTES)} requests"))
        return obs
    # EIA can take a series out of its API for good. The others must not wait for it, so only series count that the API has for the week before.
    known = before.source_series_id.isin(fresh[fresh.period == latest].source_series_id)
    share = out[known].mean() if known.any() else 0.0
    if share < COMPLETE:
        ctx.note(f"EIA is still publishing the week ending {week:%d %B %Y}: {share:.0%} of the figures are out. Try again in a few minutes.")
        return obs
    both = before.merge(fresh[fresh.period == latest], on="source_series_id", suffixes=("", "_api"))
    agree = np.isclose(both.value, both.value_api, rtol=1e-6, atol=0.051).mean() if len(both) else 0.0
    if agree < AGREE:
        warn(f"EIA's API and bulk file disagree on {1 - agree:.0%} of the week ending {latest:%d %B %Y}, so BARREL did not use the API.")
        return obs

    ctx.used(*files)
    ctx.build.report["api_weeks"] = {"from": f"{latest + timedelta(days=7):%Y-%m-%d}", "to": f"{week:%Y-%m-%d}",
                                     "retrieved_at": max(f.retrieved_at for f in files), "url": "https://www.eia.gov/opendata/browser/petroleum"}
    # The API is the later statement, so it also replaces the shared week.
    replaced = pd.MultiIndex.from_frame(fresh[["source_series_id", "period"]])
    recent = obs.index[obs.period >= latest]
    stale = recent[pd.MultiIndex.from_frame(obs.loc[recent, ["source_series_id", "period"]]).isin(replaced)]
    return pd.concat([obs.drop(stale), fresh], ignore_index=True)
