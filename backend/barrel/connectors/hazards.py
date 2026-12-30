"""Live weather hazards: National Weather Service alerts and National Hurricane Center storms.

``active_alerts()`` and ``tropical_systems()`` return official weather information and
nothing else. An alert that covers a refinery says nothing about whether the refinery is
running. Never show it, or use it, as refinery status.

Both are safe to call from a web request:

* They ask the source at most once every 15 minutes and give up after a few seconds.
* They never raise. If the source cannot be reached, they return the last copy with
  ``stale=True`` and the reason in ``error``.
* If there is no copy at all, ``available`` is False. An empty list would wrongly say that
  there are no hazards.

The weather service asks applications to identify themselves and lets anyone use the data
(https://www.weather.gov/documentation/services-web-api). One small request every 15 minutes
is well inside that. Its robots.txt turns away web crawlers, so do not add code that walks
through other addresses on that server.
"""

from __future__ import annotations

import json
import logging
import threading
import time as clock
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Callable, Generic, NamedTuple, TypeVar
from urllib.parse import quote

from ..core import host
from ..config import get_settings
from ..core.taxonomy import PADDS, STATE_TO_PADD, STATE_TO_SUBPADD, SUBPADDS, DataClass
from ..store.raw import RawFile, RawStore, SourceUnavailable

log = logging.getLogger("barrel.hazards")

MAX_AGE_HOURS = 0.25
#: After a failure, wait this long before trying the source again, so a page does not hang on every load.
RETRY_SECONDS = 120
#: The public site consists of files, and its page loads nothing from other hosts. So it must not say that there are no alerts.
NOT_ON_THE_SITE = "This public site loads nothing from other websites, so it has no live alerts."
NOTE = "Official weather information only. It does not show whether any refinery, pipeline or terminal is running."

#: NWS event names that can disturb petroleum supply, demand or shipping, by kind of hazard. "Storm" and "Hurricane
#: Force Wind" warnings are for coastal and offshore waters. Minor advisories are left out, except for cold: plants on
#: the Gulf Coast are not built for temperatures that count as ordinary further north. Extreme heat is here because
#: refineries lose cooling capacity in it.
EVENTS: dict[str, tuple[str, ...]] = {
    "tropical": ("Hurricane Warning", "Hurricane Watch", "Tropical Storm Warning", "Tropical Storm Watch",
                 "Storm Surge Warning", "Storm Surge Watch", "Extreme Wind Warning"),
    "winter": ("Blizzard Warning", "Ice Storm Warning", "Winter Storm Warning", "Winter Storm Watch", "Lake Effect Snow Warning"),
    "cold": ("Extreme Cold Warning", "Extreme Cold Watch", "Cold Weather Advisory", "Freeze Warning", "Freeze Watch"),
    "heat": ("Extreme Heat Warning", "Extreme Heat Watch"),
    "flood": ("Flash Flood Warning", "Flash Flood Watch", "Flood Warning", "Flood Watch", "Coastal Flood Warning",
              "Coastal Flood Watch", "Lakeshore Flood Warning", "Lakeshore Flood Watch"),
    "wind": ("High Wind Warning", "High Wind Watch", "Hurricane Force Wind Warning", "Hurricane Force Wind Watch",
             "Storm Warning", "Storm Watch"),
}
HAZARD_OF = {event: hazard for hazard, events in EVENTS.items() for event in events}

ALERTS_URL = ("https://api.weather.gov/alerts/active?status=actual&message_type=alert,update&event="
              + quote(",".join(HAZARD_OF), safe=","))
STORMS_URL = "https://www.nhc.noaa.gov/CurrentStorms.json"

#: NWS marine area codes (NWS Directive 10-302), in plain words.
WATERS = {
    "AN": "Atlantic, Maine to North Carolina", "AM": "Atlantic, North Carolina to Florida, and the Caribbean",
    "GM": "Gulf Coast waters", "PZ": "Pacific, West Coast", "PK": "Pacific, Alaska", "PH": "Pacific, Hawaii",
    "PM": "Pacific, Mariana Islands", "PS": "Pacific, American Samoa", "LC": "Lake St. Clair", "LE": "Lake Erie",
    "LH": "Lake Huron", "LM": "Lake Michigan", "LO": "Lake Ontario", "LS": "Lake Superior", "SL": "St. Lawrence River",
}
_SEVERITY = {name: rank for rank, name in enumerate(("Extreme", "Severe", "Moderate", "Minor"))}

#: NHC's codes for the kind of system.
STORM_KINDS = {
    "TD": "Tropical depression", "STD": "Subtropical depression", "TS": "Tropical storm", "HU": "Hurricane",
    "STS": "Subtropical storm", "PTC": "Post-tropical cyclone", "TY": "Typhoon", "PC": "Potential tropical cyclone",
}
BASINS = {"al": "Atlantic", "ep": "Eastern Pacific", "cp": "Central Pacific"}


# ---------------------------------------------------------------------------
# Records
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class WeatherAlert:
    """One warning, watch or advisory that is in effect."""

    id: str
    event: str                      # NWS name, for example "Ice Storm Warning"
    hazard: str                     # tropical, winter, cold, heat, flood or wind
    level: str                      # warning, watch or advisory
    severity: str                   # NWS scale: Extreme, Severe, Moderate, Minor or Unknown
    certainty: str
    urgency: str
    headline: str | None
    area: str                       # NWS wording, for example "Harris, TX; Galveston, TX"
    states: tuple[str, ...]
    regions: tuple[str, ...]        # PADDs and sub-PADDs that contain those states
    waters: tuple[str, ...]         # coastal and offshore areas, in plain words
    zones: tuple[str, ...]          # NWS zone and county codes
    geometry: dict[str, Any] | None  # GeoJSON, only when NWS drew a polygon. Winter and wind alerts have none
    starts_at: str | None
    ends_at: str | None
    office: str
    issued_at: str | None
    retrieved_at: str
    source_url: str
    stale: bool


@dataclass(frozen=True)
class TropicalSystem:
    """A tropical system that the National Hurricane Center is following now."""

    id: str                         # season id, the same form as in storms.json: AL092021
    name: str
    basin: str
    kind: str                       # NHC code, for example HU
    status: str                     # the code in words
    wind_kt: int | None
    category: int | None            # Saffir-Simpson, worked out from the wind. Hurricanes only
    pressure_mb: int | None
    lat: float | None
    lon: float | None
    heading_deg: int | None         # direction of travel, degrees clockwise from north
    speed_mph: int | None
    advisory: str | None
    advisory_url: str | None
    forecast_url: str | None
    track_kmz: str | None
    cone_kmz: str | None
    observed_at: str | None
    issued_at: str | None
    retrieved_at: str
    source_url: str
    stale: bool


Record = TypeVar("Record", WeatherAlert, TropicalSystem)


@dataclass(frozen=True)
class HazardFeed(Generic[Record]):
    """The records from one source, and how far to trust them."""

    source: str
    source_url: str
    records: tuple[Record, ...]
    available: bool                 # False means we do not know. It does not mean there is nothing to report
    stale: bool                     # True when the source could not be reached, or the copy is old
    issued_at: str | None
    retrieved_at: str | None        # the last time the source confirmed this content
    error: str | None = None
    data_class: DataClass = DataClass.REPORTED
    note: str = NOTE


# ---------------------------------------------------------------------------
# Downloading
# ---------------------------------------------------------------------------
class _Source(NamedTuple):
    label: str
    folder: str
    name: str
    url: str
    list_field: str                 # the field that holds the records
    headers: dict[str, str] | None
    lock: threading.Lock            # one request at a time to each source


_ALERTS = _Source("National Weather Service active alerts", "nws_alerts", "active.json", ALERTS_URL, "features",
                  {"User-Agent": "barrel-local-app", "Accept": "application/geo+json"}, threading.Lock())
_STORMS = _Source("National Hurricane Center current storms", "nhc_live", "current_storms.json", STORMS_URL, "activeStorms",
                  None, threading.Lock())

_retry_at: dict[tuple[str, str], float] = {}
_store: RawStore | None = None


def _default_store() -> RawStore:
    """The normal cache, but with short network limits."""
    global _store
    if _store is None:
        if host.IN_BROWSER:
            _store = RawStore()      # a browser has no sockets. Its page can ask the weather service, and leave the reply where this store looks
            return _store
        import httpx      # only a request to the weather service needs it, so the server starts without it

        _store = RawStore(client=httpx.Client(timeout=httpx.Timeout(10, connect=4), follow_redirects=True))
    return _store


def _payload(data: bytes, source: _Source) -> dict:
    payload = json.loads(data)
    if not isinstance(payload, dict) or not isinstance(payload.get(source.list_field), list):
        raise ValueError(f"the reply has no list called {source.list_field}")
    return payload


def _newest_copy(raw: RawStore, source: _Source) -> RawFile:
    """Refresh the cached copy if it is due. Raises SourceUnavailable only when there is nothing to show."""
    key = (str(raw.settings.raw_dir), source.folder)
    with source.lock:
        if clock.monotonic() < _retry_at.get(key, 0.0):
            cached = raw.cached(source.folder, source.name)
            if cached:
                return cached
            raise SourceUnavailable("the last attempt failed a moment ago")
        try:
            f = raw.fetch(source.folder, source.name, source.url, headers=source.headers, max_age_hours=MAX_AGE_HOURS,
                          check=lambda data: _payload(data, source), max_bytes=50_000_000)
        except OSError:  # Windows can lock the cache for a moment while another program reads it
            f = raw.cached(source.folder, source.name)
            if f is None:
                raise
        except SourceUnavailable:
            _retry_at[key] = clock.monotonic() + RETRY_SECONDS
            raise
        if f.stale:
            _retry_at[key] = clock.monotonic() + RETRY_SECONDS
        return f


def _feed(source: _Source, raw: RawStore | None, make: Callable[[dict, str, bool], Record | None],
          order: Callable[[Record], tuple], now: datetime) -> HazardFeed[Record]:
    """Download, read and sort one feed. ``make`` turns one item into a record, or None if it is not wanted."""
    if raw is None and get_settings().public:
        return HazardFeed(source.label, source.url, (), False, False, None, None, NOT_ON_THE_SITE)
    try:
        f = _newest_copy(raw or _default_store(), source)
        # Offline mode returns a copy of any age, so check the age as well as the flag.
        old = now - datetime.fromisoformat(f.checked_at) > timedelta(hours=2 * MAX_AGE_HOURS)
        stale = f.stale or old
        problems = [f.error or "This copy is old, and the source has not been checked since."] if stale else []
        payload = _payload(f.path.read_bytes(), source)
        records, unreadable = [], []
        for item in payload[source.list_field]:
            try:
                record = make(item, f.checked_at, stale)
            except (AttributeError, KeyError, TypeError, ValueError) as exc:  # one bad item must not hide the others
                unreadable.append(f"{type(exc).__name__}: {exc}")
                continue
            if record is not None:
                records.append(record)
        if unreadable:
            skipped = f"{len(unreadable)} of {len(payload[source.list_field])} items could not be read and are not shown."
            log.warning("%s: %s First reason: %s", source.label, skipped, unreadable[0])
            if not records:  # an empty list would wrongly say that there is nothing to report
                raise ValueError(skipped)
            problems.append(skipped)
        issued = _utc(payload.get("updated")) or (parsedate_to_datetime(f.last_modified).isoformat() if f.last_modified else None)
        return HazardFeed(source.label, source.url, tuple(sorted(records, key=order)), True, stale, issued, f.checked_at, " ".join(problems) or None)
    except Exception as exc:  # a page must still load when a weather feed fails, whatever the reason
        log.warning("%s: %s: %s", source.label, type(exc).__name__, exc)
        return HazardFeed(source.label, source.url, (), False, True, None, None, f"{type(exc).__name__}: {exc}"[:300])


# ---------------------------------------------------------------------------
# Alerts
# ---------------------------------------------------------------------------
def _utc(text: str | None) -> str | None:
    """A time from the source as UTC, to the second."""
    if not text:
        return None
    at = datetime.fromisoformat(text)
    return (at if at.tzinfo else at.replace(tzinfo=timezone.utc)).astimezone(timezone.utc).isoformat(timespec="seconds")


def _rounded(coordinates: Any) -> Any:
    """GeoJSON coordinates to three decimals, about 100 metres."""
    if isinstance(coordinates, (int, float)):
        return round(coordinates, 3)
    return [_rounded(part) for part in coordinates]


def _alert(feature: dict, retrieved_at: str, stale: bool) -> WeatherAlert | None:
    """One alert, or None if BARREL does not follow this kind of event."""
    p = feature["properties"]
    if p.get("event") not in HAZARD_OF or p.get("status") != "Actual" or p.get("messageType") == "Cancel":
        return None
    zones = tuple((p.get("geocode") or {}).get("UGC") or ())
    prefixes = {zone[:2] for zone in zones}
    states = sorted(prefixes - WATERS.keys())
    found = {STATE_TO_PADD.get(s) for s in states} | {STATE_TO_SUBPADD.get(s) for s in states}
    shape = feature.get("geometry")
    return WeatherAlert(
        id=p["id"], event=p["event"], hazard=HAZARD_OF[p["event"]], level=p["event"].rsplit(" ", 1)[1].lower(),
        severity=p.get("severity") or "Unknown", certainty=p.get("certainty") or "Unknown", urgency=p.get("urgency") or "Unknown",
        headline=p.get("headline"), area=p.get("areaDesc") or "", states=tuple(states),
        regions=tuple(r for r in (*PADDS, *SUBPADDS) if r in found),
        waters=tuple(name for code, name in WATERS.items() if code in prefixes), zones=zones,
        geometry={"type": shape["type"], "coordinates": _rounded(shape["coordinates"])} if shape and shape.get("coordinates") else None,
        starts_at=_utc(p.get("onset") or p.get("effective")), ends_at=_utc(p.get("ends") or p.get("expires")),
        office=p.get("senderName") or "National Weather Service", issued_at=_utc(p.get("sent")), retrieved_at=retrieved_at,
        source_url=p.get("@id") or feature.get("id") or ALERTS_URL, stale=stale)


_LEVELS = ("warning", "watch", "advisory")


def active_alerts(raw: RawStore | None = None, *, now: datetime | None = None) -> HazardFeed[WeatherAlert]:
    """National Weather Service alerts in effect now, for the event types in ``EVENTS``. Most serious first."""
    now = now or datetime.now(timezone.utc)

    def current(feature: dict, retrieved_at: str, stale: bool) -> WeatherAlert | None:
        alert = _alert(feature, retrieved_at, stale)
        # An old copy can hold alerts that have since ended. Showing them as active would be wrong.
        over = alert is not None and alert.ends_at is not None and datetime.fromisoformat(alert.ends_at) <= now
        return None if over else alert

    return _feed(_ALERTS, raw, current, lambda a: (_LEVELS.index(a.level), _SEVERITY.get(a.severity, 9), a.event, a.area), now)


# ---------------------------------------------------------------------------
# Tropical systems
# ---------------------------------------------------------------------------
def hurricane_category(wind_kt: int | None) -> int | None:
    """Saffir-Simpson category from the highest one-minute wind. None below hurricane strength."""
    if wind_kt is None or wind_kt < 64:
        return None
    return 1 + sum(wind_kt >= floor for floor in (83, 96, 113, 137))


def _whole(value: Any) -> int | None:
    """NHC sends some numbers as text, and leaves out what it does not know."""
    return None if value in (None, "") else round(float(value))


def _system(storm: dict, retrieved_at: str, stale: bool) -> TropicalSystem:
    def link(section: str, field: str) -> str | None:
        return (storm.get(section) or {}).get(field)

    kind, wind = storm.get("classification") or "", _whole(storm.get("intensity"))
    return TropicalSystem(
        id=storm["id"].upper(), name=storm.get("name") or "Unnamed", basin=BASINS.get(storm["id"][:2].lower(), "Other"),
        kind=kind, status=STORM_KINDS.get(kind, kind or "Unknown"), wind_kt=wind,
        category=hurricane_category(wind) if kind in ("HU", "TY") else None, pressure_mb=_whole(storm.get("pressure")),
        lat=storm.get("latitudeNumeric"), lon=storm.get("longitudeNumeric"),
        heading_deg=_whole(storm.get("movementDir")), speed_mph=_whole(storm.get("movementSpeed")),
        advisory=link("publicAdvisory", "advNum"), advisory_url=link("publicAdvisory", "url"),
        forecast_url=link("forecastGraphics", "url"), track_kmz=link("forecastTrack", "kmzFile"), cone_kmz=link("trackCone", "kmzFile"),
        observed_at=_utc(storm.get("lastUpdate")), issued_at=_utc(link("publicAdvisory", "issuance") or storm.get("lastUpdate")),
        retrieved_at=retrieved_at, source_url=STORMS_URL, stale=stale)


def tropical_systems(raw: RawStore | None = None, *, now: datetime | None = None) -> HazardFeed[TropicalSystem]:
    """Tropical systems that the National Hurricane Center is following now. Atlantic first, then strongest first."""
    return _feed(_STORMS, raw, _system, lambda s: (s.basin != "Atlantic", -(s.wind_kt or 0), s.id), now or datetime.now(timezone.utc))
