"""What data BARREL holds, how good it is, and the button that refreshes it."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any, Literal

import pandas as pd
from fastapi import APIRouter, Query

from ...analytics import citations, definitions, quality
from ...analytics import sources as register
from ...analytics.lineage import series_ref
from ...config import PROJECT_ROOT, get_settings
from ...core.taxonomy import COMPONENTS, REGIONS, DataClass
from ...ingest.build import NAMES, PARTLY
from ...ingest.checks import ROUNDING_KB
from ...ingest.job import RefreshJob
from ...store import edition as rights
from ...store.curated import VERSION_FORMAT
from ...store.repo import Repo
from ...training import unfinished
from ..deps import ProductId, RepoAt, memo
from ..schemas import Model, Number, OtherClasses
from .balance import DefinitionChange

router = APIRouter(prefix="/data", tags=["data"])
_job = RefreshJob(get_settings())

# Only these files can be read through the API.
DOCUMENTS = {
    "methodology": ("Methodology", "METHODOLOGY.md"), "sources": ("Data sources", "DATA_SOURCES.md"), "coverage": ("Data coverage", "DATA_COVERAGE.md"),
    "dictionary": ("Data dictionary", "DATA_DICTIONARY.md"), "validation": ("Model validation", "MODEL_VALIDATION.md"),
    "assumptions": ("Scenario assumptions", "SCENARIO_ASSUMPTIONS.md"), "limitations": ("Limitations", "LIMITATIONS.md"),
}


class SourceFile(Model):
    name: str
    url: str | None
    retrieved_at: str | None        # when these bytes were first downloaded
    checked_at: str | None          # when the source last confirmed them
    published: str | None           # the publisher's own date for the file, as its server gave it
    megabytes: Number
    stale: bool
    error: str | None
    in_dataset: bool = True         # False for files that only the map or a reference file needs
    newer_copy: bool = False        # a later download is on this computer but not in the dataset


class MapLayer(Model):
    title: str
    edition: str | None


class Source(Model):
    """One entry of the dataset registry, joined to the files on this computer."""

    id: str
    name: str
    publisher: str | None
    url: str | None
    frequency: str | None
    historical_coverage: str | None
    units: str | None
    geographic_resolution: str | None
    publication_lag: str | None
    licence: str | None
    licence_url: str | None
    licence_evidence: str | None
    commercial_redistribution: str | None
    attribution: str | None         # the credit that the publisher asks for, word for word
    limitations: list[str]
    used_for: list[str]
    files: list[SourceFile]         # the newest ones, at most LISTED
    file_count: int                 # all of them
    megabytes: Number
    role: str                       # dataset, live, map, reference, optional, planned, or withheld in the public edition: how it reaches the screen
    status: str                     # current, older copy, live request, part of the map, reference file, optional, not used yet, not shown here
    problem: str | None             # why the last try failed; the older copy is then in use
    newest: str | None              # how far the figures reach, for sources in the dataset
    last_retrieved: str | None      # a time, or a day where only the day is known
    retrieved_from: str | None      # what that rests on: download, map (its list of sources) or read (somebody read it on that day)
    published: str | None           # when the publisher last changed the file
    checked_on: str | None          # when its terms were read
    map_layers: list[MapLayer]


class RejectedSource(Model):
    name: str
    reason: str


class CitedPage(Model):
    publisher: str
    title: str
    url: str
    published: str | None           # as the page gives it: a day, a month or a few words
    accessed: str | None            # when somebody read it


class CollectedFacts(Model):
    """Facts that somebody collected by hand from public pages, such as filed tariffs. Every fact names its page."""

    id: str
    name: str
    holds: str | None
    used_for: list[str]
    read_on: str | None             # the last day on which somebody read one of the pages
    publishers: int
    public: str | None              # yes, without prices, no: whether these facts may be passed on
    terms: str | None               # why
    pages: list[CitedPage]


class Sources(Model):
    sources: list[Source]
    collected: list[CollectedFacts]  # what no file holds: facts from single pages
    rejected: list[RejectedSource]
    unregistered: list[SourceFile]  # files in use that the registry does not describe; should be empty
    note: str                       # how the licence terms were read


#: Some sources have hundreds of files, such as one for each county. The answer counts them all and lists this many.
LISTED = 100


def _text(x: Any) -> str | None:
    return None if x in (None, "", []) else "; ".join(map(str, x)) if isinstance(x, list) else str(x)


def _file(f: dict) -> SourceFile:
    return SourceFile(name=f["name"], url=f.get("url"), retrieved_at=f.get("retrieved_at"), checked_at=f.get("checked_at"), published=f.get("last_modified"),
                      megabytes=(f.get("bytes") or 0) / 1e6, stale=bool(f.get("stale")), error=f.get("error"), in_dataset=f["in_dataset"], newer_copy=f["newer_copy"])


def _uses(entry: dict) -> list[str]:
    """What BARREL uses a source for. The register also names files of the project, and they say nothing to a reader of the screen."""
    return [text for x in entry.get("used_for") or [] if (text := re.sub(r",?\s?(?:in )?\bdata/\S+$", "", str(x)))]


def _source(s: dict) -> Source:
    e = s["entry"]
    return Source(id=e["id"], name=e["name"], url=e.get("url"), licence_url=e.get("licence_url"), attribution=s["credit"],
                  **{k: _text(e.get(k)) for k in ("publisher", "frequency", "historical_coverage", "units", "geographic_resolution", "publication_lag", "licence",
                                                  "licence_evidence", "commercial_redistribution", "checked_on")},
                  limitations=[str(x) for x in e.get("quality_limitations") or []], used_for=_uses(e),
                  files=[_file(f) for f in s["files"][:LISTED]], file_count=len(s["files"]), megabytes=sum(f.get("bytes") or 0 for f in s["files"]) / 1e6, map_layers=[MapLayer(title=x["title"], edition=x["edition"]) for x in s["layers"]],
                  **{k: s[k] for k in ("role", "status", "problem", "newest", "last_retrieved", "retrieved_from", "published")})


@router.get("/sources", response_model=Sources)
def sources(repo: RepoAt) -> Sources:
    """Every source with its licence, its limits, what it is used for and when BARREL last got it. The list is today's, whatever the date asked for."""
    c = register.catalogue(get_settings(), repo.store.folder(repo.version), repo.store.report(repo.version))
    return Sources(sources=[_source(s) for s in c["sources"]], collected=[CollectedFacts(**x) for x in citations.collections(get_settings())], unregistered=[_file(f) for f in c["unregistered"]], note=c["note"],
                   rejected=[RejectedSource(name=str(r.get("name") or r.get("id")), reason=_text(r.get("reason")) or "") for r in c["rejected"]])


class Span(Model):
    start: str
    end: str
    periods: int


class CoverageCell(Model):
    product: str
    component: str
    component_name: str
    region: str
    status: str                     # complete, gaps, ended, none
    key: str | None = None
    ref: str | None = None
    start: str | None = None
    end: str | None = None
    observations: int = 0
    zeros: int = 0                  # periods for which EIA reported a zero, which is not the same as no figure
    missing: int = 0                # periods without a figure between the first and the last one
    silent: int = 0                 # periods since the last figure
    gaps: list[Span] = []
    reason: str | None = None
    changes: list[DefinitionChange] = []  # when EIA changed what the line holds, between its first figure and the newest period


class Coverage(Model):
    product: str
    products: list[str]             # the products in the table: total gasoline also shows the two parts that its balance is made of
    freq: str
    latest: str
    regions: list[str]
    cells: list[CoverageCell]


@memo(24)
def _coverage(repo: Repo, product: str, freq: str) -> list[dict]:
    return quality.coverage(repo, product, freq)


@router.get("/coverage", response_model=Coverage)
def coverage(repo: RepoAt, product: ProductId, freq: str = Query("M", pattern="^[MW]$")) -> Coverage:
    """Which measures exist for each region, from when to when, where the gaps are, and why."""
    day = lambda x: f"{x:%Y-%m-%d}" if x is not None else None
    cells = [CoverageCell(product=p, component_name=COMPONENTS[r["component"]].name, ref=series_ref(r["key"], r["end"]) if r.get("key") else None,
                          **{**r, "start": day(r.get("start")), "end": day(r.get("end")), "gaps": [Span(start=day(a), end=day(b), periods=n) for a, b, n in r.get("gaps", [])]}, changes=_changes(r, repo.latest_period(freq)))
             for p in _with_parts(product) for r in _coverage(repo, p, freq)]
    return Coverage(product=product, products=[p for p in _with_parts(product) if any(c.product == p for c in cells)], freq=freq, latest=day(repo.latest_period(freq)),
                    regions=[r for r in REGIONS if any(c.region == r for c in cells)], cells=cells)


def _changes(line: dict, latest: pd.Timestamp) -> list[DefinitionChange]:
    """The changes that a reader of this line has to know. One from before its first figure says nothing about it, and one after the last can explain why it ended."""
    return [DefinitionChange(date=f"{c.date:%Y-%m-%d}", label=c.label, what=c.what, source=c.title, url=c.url)
            for c in definitions.changes([line["key"]] if line.get("key") else []) if line["start"] < c.date <= latest]


def _with_parts(product: str) -> list[str]:
    """EIA reports gasoline in two parts, and BARREL adds them up. What exists for the total therefore depends on both."""
    return [product, "GASOLINE_FIN", "GASOLINE_BC"] if product == "GASOLINE" else [product]


class WeeklyRow(Model):
    product: str
    component: str
    component_name: str
    region: str
    unit: str
    typical: Number                 # average size of the difference
    typical_pct: Number             # the same in percent of the monthly figure
    lean: Number                    # average difference with its sign: below zero, the weekly report was too low
    largest: Number
    largest_period: str
    weekly_ref: str
    monthly_ref: str                # the month with the largest difference
    periods: list[str]
    weekly: list[Number]            # what the weekly report said about each month
    monthly: list[Number]
    difference: list[Number]        # weekly minus monthly


class WeeklyAgainstMonthly(Model):
    product: str
    since: str | None
    until: str | None
    data_class: DataClass
    method: str
    rows: list[WeeklyRow]


@memo(12)  # 0.2 MB each
def _weekly_against_monthly(repo: Repo, product: str) -> list[dict]:
    return quality.weekly_against_monthly(repo, product)


@router.get("/weekly-against-monthly", response_model=WeeklyAgainstMonthly)
def weekly_against_monthly(repo: RepoAt, product: ProductId) -> WeeklyAgainstMonthly:
    """How far EIA's weekly figures were from the monthly ones that followed, for every line published both ways."""
    rows = [WeeklyRow(product=p, component=r["component"], component_name=COMPONENTS[r["component"]].name, region=r["region"], unit=repo.info(r["month_key"]).unit,
                      typical=r["typical"], typical_pct=None if repo.info(r["month_key"]).unit == "%" else r["typical_pct"], lean=r["lean"], largest=r["largest"],
                      largest_period=f"{r['largest_period']:%Y-%m-%d}", weekly_ref=series_ref(r["week_key"], _friday(r["largest_period"])), monthly_ref=series_ref(r["month_key"], r["largest_period"]),
                      periods=[f"{m:%Y-%m-%d}" for m in r["months"].index], weekly=r["months"].weekly.tolist(), monthly=r["months"].monthly.tolist(), difference=r["gap"].tolist())
            for p in _with_parts(product) for r in _weekly_against_monthly(repo, p)]
    ends = [m for r in rows for m in (r.periods[0], r.periods[-1])]
    return WeeklyAgainstMonthly(product=product, since=min(ends, default=None), until=max(ends, default=None), data_class=DataClass.DERIVED, rows=rows, method=(
        "Weekly rates are averaged over the days of each month. Weekly stocks are read on a straight line between the two Fridays nearest to the end of the month."))


def _friday(day: pd.Timestamp) -> pd.Timestamp:
    """The week that holds this day."""
    return day + pd.Timedelta(days=(4 - day.weekday()) % 7)


class Check(Model):
    name: str
    ok: bool
    critical: bool
    detail: str
    stage: str | None


class Stage(Model):
    """One group of sources that a refresh brings in together."""

    id: str
    name: str
    ok: bool
    seconds: Number
    error: str | None
    kept_previous: list[str]        # tables that stayed as they were because this group failed
    refreshed_at: str | None = None


class Reconciliation(Model):
    product: str
    months: int
    median_abs_kb: Number
    p99_abs_kb: Number
    within_rounding: Number         # share of months, 0 to 1
    outside: int                    # months with a larger gap than rounding explains
    data_class: DataClass = DataClass.DERIVED


class Gap(Model):
    product: str
    region: str
    period: str
    residual_kb: Number
    residual_kbd: Number
    ref: str
    data_class: DataClass = DataClass.DERIVED


class RejectedBuild(Model):
    built_at: str | None
    failed: list[Check]             # the checks that stopped it


class UnusualFigure(Model):
    """A new figure that moved far more than its series does at this time of year. A slip in a table and a real shock look the same."""

    key: str
    name: str
    freq: str
    period: str
    unit: str
    value: Number
    previous: Number
    change: Number
    usual_low: Number               # nine out of ten earlier changes at this time of year lie between these two
    usual_high: Number
    earlier_changes: int
    ref: str
    data_class: DataClass = DataClass.DERIVED
    other_classes: OtherClasses = {"value": DataClass.REPORTED, "previous": DataClass.REPORTED}


class Checks(Model):
    dataset_version: str
    built_at: str | None
    rejected: RejectedBuild | None  # a later build that did not go live; the data on screen is the one before it
    checks: list[Check]
    stages: list[Stage]
    warnings: list[str]             # what failed: a source, a step of the refresh, a model that follows the data, or the latest try to check a source
    notes: list[str]                # normal news, such as a report that is not out yet
    reconciliation: list[Reconciliation]
    largest_gaps: list[Gap]
    balanced_since: str             # the first month of these two lists
    rounding_kb: int                # the gap in thousand barrels that rounding can leave, because EIA rounds each line by itself
    unusual: list[UnusualFigure] | None  # the most extreme first; None if this dataset was built before BARREL looked for them


@memo(8)
def _gaps(repo: Repo) -> pd.DataFrame:
    return quality.largest_gaps(repo, since=quality.BALANCED_SINCE)


@memo(8)
def _closing(repo: Repo) -> pd.DataFrame:
    return quality.closing(repo, ROUNDING_KB)


@router.get("/checks", response_model=Checks)
def checks(repo: RepoAt) -> Checks:
    """Every validation of the dataset on screen, and the months that balance worst."""
    r = repo.store.report(repo.version)
    return Checks(
        dataset_version=repo.version, built_at=_built(repo.version), rejected=_rejected(repo), warnings=[*r.get("warnings", []), *register.unchecked(get_settings(), r), *unfinished()], notes=r.get("notes", []), checks=[_check(c) for c in r.get("checks", [])],
        stages=[Stage(id=k, name=_stage_name(k), ok=v.get("ok", False), seconds=v.get("seconds"), error=v.get("error"), kept_previous=v.get("kept_previous", []),
                      refreshed_at=v.get("refreshed_at")) for k, v in r.get("stages", {}).items()],
        reconciliation=[Reconciliation(product=x.Index, months=x.months, median_abs_kb=x.median, p99_abs_kb=x.p99, within_rounding=1 - x.outside / x.months, outside=x.outside)
                        for x in _closing(repo).itertuples()], balanced_since=quality.BALANCED_SINCE, rounding_kb=int(ROUNDING_KB),
        largest_gaps=[Gap(product=g.product, region=g.region, period=f"{g.period:%Y-%m-%d}", residual_kb=g.residual, residual_kbd=g.kbd,
                          ref=f"balance:M.{g.product}.{g.region}.residual@{g.period:%Y-%m-%d}") for g in _gaps(repo).itertuples()],
        unusual=_unusual(repo, r.get("unusual_figures")),
    )


def _unusual(repo: Repo, found: list[dict] | None) -> list[UnusualFigure] | None:
    """The figures that the build marked, as far as they were public on the date asked for."""
    def is_public(f: dict) -> bool:
        last = repo.latest(f["key"])
        return last is not None and last[0] >= pd.Timestamp(f["period"])
    return None if found is None else [UnusualFigure(**f, freq=f["key"][0], ref=series_ref(f["key"], f["period"])) for f in found if is_public(f)]


def _check(c: dict) -> Check:
    return Check(name=c["name"], ok=c["ok"], critical=c["critical"], detail=c.get("detail", ""), stage=c.get("stage"))


def _rejected(repo: Repo) -> RejectedBuild | None:
    path = repo.store.root / "last_failed_build.json"
    r = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if r.get("version", "") <= repo.version:
        return None
    return RejectedBuild(built_at=_built(r["version"]), failed=[_check(c) for c in r.get("checks", []) if c["critical"] and not c["ok"]])


def _stage_name(id: str) -> str:
    return NAMES.get(id, id.replace("_", " ").capitalize())


class Copy(Model):
    name: str
    seen_at: str
    observations: int


class Revision(Model):
    key: str
    period: str
    before: Number
    after: Number
    difference: Number
    unit: str
    ref: str
    data_class: DataClass = DataClass.REPORTED      # EIA published both figures
    other_classes: OtherClasses = {"difference": DataClass.DERIVED}


class Revisions(Model):
    copies: list[Copy]
    compared: int
    changed: int
    rows: list[Revision]
    message: str


@router.get("/revisions", response_model=Revisions)
def revisions(repo: RepoAt) -> Revisions:
    """What EIA changed between the two latest copies of the weekly data seen here."""
    r = quality.revisions(get_settings().vintages_dir, until=repo.as_of)
    rows = [Revision(key=x["key"], period=f"{x['period']:%Y-%m-%d}", before=x["native_old"], after=x["native_new"], difference=x["difference"],
                     unit=(repo.info(x["key"]).unit_native if repo.has(x["key"]) else ""), ref=series_ref(x["key"], x["period"])) for x in r["rows"]]
    n = len(r["copies"])
    message = ("EIA does not offer earlier copies of its weekly data for download, so BARREL keeps its own from the first refresh onward. "
               + ("It has no copy from before this date." if n == 0 else "It has one copy so far. Revisions appear here after the next weekly report." if n == 1 else
                  f"Between the two latest copies, {r['changed']:,} of {r['compared']:,} figures changed."))
    return Revisions(copies=[Copy(**c) for c in r["copies"]], compared=r["compared"], changed=r["changed"], rows=rows, message=message)


class RefreshStatus(Model):
    running: bool
    started_at: str | None
    finished_at: str | None
    ok: bool | None                 # None until a refresh has finished
    outcome: str | None             # new data, nothing new, partly, failed
    dataset_version: str
    built_at: str | None            # when the data on screen was built
    newest: str | None              # how far it reaches
    steps: list[Stage]              # the groups of sources that this refresh has finished with
    usual_seconds: Number           # how long the last full build took
    reason: str | None              # why it failed
    log: list[str]
    message: str


_STEP = re.compile(r"\bstage (\w+)\s+(ok|FAILED \((.*)\)) in ([\d.]+)s")


def _refresh_status(repo: Repo) -> RefreshStatus:
    job, report, lines = _job, repo.store.report(repo.version), _job.tail(100_000)
    steps = [Stage(id=m[1], name=_stage_name(m[1]), ok=m[2] == "ok", error=m[3], seconds=float(m[4]), kept_previous=[]) for x in lines if (m := _STEP.search(x))]
    built_at, failed = _built(repo.version), [s.name for s in steps if not s.ok]
    new = bool(job.started_at and built_at and built_at >= job.started_at)
    outcome = None if job.started_at is None or job.running else "partly" if new and (failed or job.exit_code) else "new data" if new else "nothing new" if job.exit_code == 0 else "partly" if job.exit_code == PARTLY else "failed"
    message = {
        None: "No refresh has run since BARREL started.", "new data": "New data is on screen.", "nothing new": "The sources have nothing new. The data on screen was already up to date.",
        "partly": "BARREL could not check every source, so newer data may exist. The data on screen stays in use." if not new and any("could not check this source" in x for x in lines) else
                  "The sources have nothing new, but a later step failed. The data on screen stays in use." if not new else
                  f"New data is on screen, but not from every source. Earlier data stays in use for: {', '.join(failed)}." if failed else "New data is on screen, but a source or a later step failed.",
        "failed": "The refresh failed. BARREL kept the data it had.",
    }[outcome]
    if job.running:
        message = ("The new data is on screen. BARREL is updating its models with it." if new else
                   "Asking every source for new data. The data on screen stays in use until the new data has passed every check.")
    return RefreshStatus(running=job.running, started_at=job.started_at, finished_at=job.finished_at, ok=None if outcome is None else outcome != "failed", outcome=outcome,
                         dataset_version=repo.version, built_at=built_at, newest=register.reach(repo.store.folder(repo.version), report), steps=steps, usual_seconds=report.get("seconds"),
                         reason=_reason(lines) if outcome in ("failed", "partly") else None, log=lines[-14:], message=message)


def _built(version: str) -> str | None:
    """The time in the name of a dataset, such as v20261229T212042Z."""
    try:
        return datetime.strptime(version, VERSION_FORMAT).replace(tzinfo=timezone.utc).isoformat()
    except ValueError:
        return None


def _reason(lines: list[str]) -> str | None:
    """What the build said after it gave up, or about each source that it could not renew."""
    at = next((i for i, x in enumerate(lines) if x.startswith(("Refresh failed", "Refresh rejected"))), None)
    said = lines[at + 1:] if at is not None else [x.strip().removeprefix("FAILED ") for x in lines if x.startswith("  FAILED ")]
    return " ".join(said)[:600] or None


@router.get("/refresh", response_model=RefreshStatus)
def refresh_status(repo: RepoAt) -> RefreshStatus:
    """Progress of the refresh started from this screen."""
    return _refresh_status(repo)


@router.post("/refresh", response_model=RefreshStatus)
def start_refresh(repo: RepoAt) -> RefreshStatus:
    """Download new data and publish it if it passes every check."""
    _job.start()
    return _refresh_status(repo)


class DocumentInfo(Model):
    id: str
    title: str


class Document(DocumentInfo):
    markdown: str


def _document_path(id: str):
    name = DOCUMENTS[id][1]
    return next((p for p in (PROJECT_ROOT / name, PROJECT_ROOT / "docs" / name) if p.exists()), None)


@router.get("/documents", response_model=list[DocumentInfo])
def documents() -> list[DocumentInfo]:
    """The project documents that explain the methods."""
    return [DocumentInfo(id=k, title=t) for k, (t, _) in DOCUMENTS.items() if _document_path(k)]


@router.get("/documents/{id}", response_model=Document)
def document(id: str) -> Document:
    path = _document_path(id) if id in DOCUMENTS else None
    if path is None:
        raise LookupError("BARREL has no document of that name.")
    return Document(id=id, title=DOCUMENTS[id][0], markdown=path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# The two editions
# ---------------------------------------------------------------------------
class EditionProof(Model):
    title: str
    url: str
    quote: str


class EditionLink(Model):
    text: str
    url: str


class EditionRule(Model):
    """Who owns a group of figures or files, and whether everybody may have it."""

    id: str
    name: str
    covers: str
    owner: str
    public: Literal["yes", "forecast", "without prices", "no"]      # forecast: only the months that EIA forecasts. without prices: after the price figures were taken out
    reason: str
    proof: list[EditionProof]
    see: EditionLink | None         # a page that shows what is missing


class Edition(Model):
    edition: Literal["full", "public"]
    left_out: list[EditionRule]     # what the public edition does not have, or has only in part
    passed_on: list[EditionRule]    # everything else, with its owner
    instead: list[str]              # what stands in for the prices
    checked_on: str


@router.get("/edition", response_model=Edition)
def edition(repo: RepoAt) -> Edition:
    """What the public edition of BARREL leaves out, who owns it, and the page that says so."""
    listed = [EditionRule(id=r.id, name=r.name, covers=r.covers, owner=r.owner, public=r.public, reason=r.reason, proof=[EditionProof(title=p.title, url=p.url, quote=p.quote) for p in r.proof],
                          see=EditionLink(text=r.see.text, url=r.see.url) if r.see else None) for r in rights.rules()]
    return Edition(edition=repo.edition, left_out=[r for r in listed if r.public != rights.YES], passed_on=[r for r in listed if r.public == rights.YES], instead=rights.INSTEAD, checked_on=rights.checked_on())
