"""Weather warnings and tropical systems in effect now, with an honest word on how fresh they are."""

from __future__ import annotations

from fastapi import APIRouter, Query

from ...connectors import hazards as H
from ...core.taxonomy import REGIONS
from ..schemas import Model

router = APIRouter(prefix="/hazards", tags=["hazards"])


class Alerts(Model):
    """National Weather Service alerts. ``available`` false means we do not know, not that there are none."""

    source: str
    source_url: str
    available: bool
    stale: bool
    retrieved_at: str | None
    note: str
    error: str | None
    total: int
    records: list[H.WeatherAlert]


class Storms(Model):
    """Systems that the National Hurricane Center follows. ``available`` false means we do not know."""

    source: str
    source_url: str
    available: bool
    stale: bool
    retrieved_at: str | None
    note: str
    error: str | None
    records: list[H.TropicalSystem]


class Hazards(Model):
    alerts: Alerts
    storms: Storms


def _common(feed: H.HazardFeed) -> dict:
    return {name: getattr(feed, name) for name in ("source", "source_url", "available", "stale", "retrieved_at", "note", "error")}


# A plain function, so FastAPI runs it in a worker thread: it may wait for a download.
@router.get("", response_model=Hazards)
def hazards(region: str | None = Query(None, description="Only alerts that touch this region, for example P3"),
            limit: int = Query(60, ge=1, le=500)) -> Hazards:
    if region is not None and region not in REGIONS:
        raise LookupError(f"Unknown region: {region}.")
    alerts, storms = H.active_alerts(), H.tropical_systems()
    chosen = [a for a in alerts.records if region in (None, "US") or region in a.regions]
    return Hazards(alerts=Alerts(**_common(alerts), total=len(chosen), records=chosen[:limit]),
                   storms=Storms(**_common(storms), records=list(storms.records)))
