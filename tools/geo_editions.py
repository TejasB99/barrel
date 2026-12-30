"""The edition of a map source, read from the source itself.

A date typed into the code would stay the same when a newer copy arrives. So each function here looks at the copy: the
name of the file in it, the day it was packed, or what the service says about its data. A source that states nothing
gets the day of the download, and the words say so.
"""

from __future__ import annotations

import calendar
import json
import re
import zipfile
from datetime import datetime, timezone

from geo_common import RawFile


def in_words(date: str) -> str:
    """Write a date in words: 2026-11-02 becomes 2 November 2026, 2026-03 becomes March 2026, and 2026 stays 2026."""
    year, month, day = (*(int(part) for part in date[:10].split("-")), 0, 0)[:3]
    return " ".join(filter(None, (str(day or ""), calendar.month_name[month], str(year))))


def copied(file: RawFile) -> str:
    return f"Copied on {in_words(file.retrieved_at)}"


def of_shape_file(file: RawFile) -> str:
    """EIA puts the edition in the name of the shape file: ``CrudeOil_Pipelines_US_202001.shp``, or ``..._2017_2018.shp`` for two years."""
    with zipfile.ZipFile(file.path) as z:
        name = next(n for n in z.namelist() if n.endswith(".shp"))
    if years := re.search(r"_(\d{4})_(\d{4})\.shp$", name):
        return f"{years[1]} to {years[2]}"
    found = re.search(r"_(\d{4})(\d\d)?(\d\d)?\.shp$", name)
    return in_words("-".join(filter(None, found.groups()))) if found else copied(file)


def of_zip(file: RawFile) -> str:
    """The day the publisher packed the file."""
    with zipfile.ZipFile(file.path) as z:
        year, month, day = max(i.date_time for i in z.infolist())[:3]
    return f"Published {in_words(f'{year}-{month}-{day}')}"


def of_natural_earth(file: RawFile) -> str:
    """Natural Earth packs its version number with each file."""
    with zipfile.ZipFile(file.path) as z:
        return "Natural Earth " + z.read(next(n for n in z.namelist() if n.endswith("VERSION.txt"))).decode().strip()


def of_service(files: list[RawFile]) -> str:
    """When the data of an ArcGIS service last changed. The first file of ``arcgis_features`` says so."""
    info = json.loads(files[0].path.read_bytes()).get("editingInfo") or {}
    changed = info.get("dataLastEditDate") or info.get("lastEditDate")
    return f"Last changed on {in_words(datetime.fromtimestamp(changed / 1000, timezone.utc).isoformat())}" if changed else copied(files[0])


def year_of_service(files: list[RawFile], rule: str) -> str:
    """The calendar year that a service gives in its name or description, where ``rule`` finds its last two digits."""
    about = json.loads(files[0].path.read_bytes())
    found = re.search(rule, f"{about.get('name')} {about.get('description')}")
    if not found:
        raise ValueError(f"{files[0].name}: the service no longer names its year. Read what it holds now before you use it.")
    return f"20{found[1]}"
