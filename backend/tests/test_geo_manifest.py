"""The list of map files: complete, with a source, an edition, a licence and a credit for each, and nothing that may not be passed on."""

from __future__ import annotations

import io
import json
import re
import sys
import zipfile
from pathlib import Path

import pytest

from barrel.analytics import sources
from barrel.config import PROJECT_ROOT, get_settings
from barrel.store.raw import RawFile

sys.path.insert(0, str(PROJECT_ROOT / "tools"))

import build_geo  # noqa: E402
import geo_editions as E  # noqa: E402

GEO = get_settings().geo_dir


@pytest.fixture(scope="module")
def manifest() -> dict:
    if not (GEO / "manifest.json").exists():
        pytest.skip("The map files are not on this computer.")
    return json.loads((GEO / "manifest.json").read_text(encoding="utf-8"))


def listed(entry: dict) -> re.Pattern:
    """The files of an entry. Tiles have one pattern for all of them."""
    names = [re.escape(name) for name in entry.get("files", {})] or [re.sub(r"\\{\w\\}", r"\\d+", re.escape(entry["path"]))]
    return re.compile("|".join(names))


def test_every_map_file_is_in_the_list(manifest):
    patterns, apart = [listed(e) for e in manifest["layers"]], [*manifest["not_listed"], "manifest.json"]
    files = [f.relative_to(GEO).as_posix() for f in GEO.rglob("*") if f.is_file() and not f.name.startswith(".")]
    missing = [f for f in files if not any(p.fullmatch(f) for p in patterns) and not any(f == a or (a.endswith("/") and f.startswith(a)) for a in apart)]
    assert len(files) > 25 and missing == [], "a file on the map without a source"
    assert all((GEO / n).exists() for e in manifest["layers"] for n in e.get("files", {}))


def test_every_entry_says_where_it_comes_from(manifest):
    for e in manifest["layers"]:
        assert all(e[k] for k in ("title", "attribution", "retrieved", "sources")), e["id"]
        for s in e["sources"]:
            assert all(s[k] for k in ("source", "url", "licence", "vintage")), (e["id"], s)
            assert re.search(r"\b(19|20)\d\d\b|Natural Earth \d", s["vintage"]), f"{e['id']}: \"{s['vintage']}\" does not say which edition the map shows"
    credits = manifest["attribution"]
    assert len(credits) == len({c.replace("U.S.", "US") for c in credits}), "one credit in two spellings"
    assert {"National Hurricane Center", "Bureau of Ocean Energy Management"} <= set(credits)


def test_the_register_knows_every_source_of_the_map_and_all_may_be_passed_on(manifest):
    """The packed copy carries these files."""
    register = json.loads((get_settings().reference_dir / "dataset_registry.json").read_text(encoding="utf-8"))["datasets"]
    if not (get_settings().raw_dir / "geo_eia").exists():
        pytest.skip("The downloads of the map are not on this computer.")
    files = sources._files(register, {}, get_settings().raw_dir)
    addresses = {e["id"]: [e["url"], *(f["url"] for f in sources._owners(register, files)[e["id"]] if f.get("url"))] for e in register}
    free = {e["id"] for e in register if e["commercial_redistribution"] in ("yes", "yes_with_attribution")}
    for layer in manifest["layers"]:
        for s in layer["sources"]:
            owners = {id for id, known in addresses.items() if any(a.startswith(u) for u in (s["url"], *s.get("download", [])) for a in known)}
            assert owners, f"{layer['id']}: add {s['source']} to data/reference/dataset_registry.json"
            assert owners & free, f"{layer['id']}: the licence of {s['source']} does not let BARREL pass it on"


def test_the_other_map_tools_can_write_the_list():
    """Both write it again when they finish, so a new file of theirs never stays unlisted."""
    import build_storms

    assert build_storms.write_manifest is build_geo.write_manifest


# --- editions are read from the copy, never typed into the code -----------------------------------
def copy(folder: Path, name: str, content: bytes) -> RawFile:
    path = folder / name
    path.write_bytes(content)
    return RawFile("test", name, "https://example.test", path, "", len(content), "2026-12-29T17:20:14+00:00", "2026-12-29T17:20:14+00:00")


def packed(*names: str, day: tuple[int, int, int] = (2026, 11, 2), text: str = "x") -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name in names:
            z.writestr(zipfile.ZipInfo(name, (*day, 0, 0, 0)), text)
    return out.getvalue()


@pytest.mark.parametrize(("name", "edition"), [
    ("CrudeOil_Pipelines_US_202001.shp", "January 2020"), ("CrudeOil_Pipelines_US_202606.shp", "June 2026"), ("Ethanol_Plants_US_20210101.shp", "1 January 2021"),
    ("CrudeOil_RailTerminals_US_2017_2018.shp", "2017 to 2018"), ("Pipelines.shp", "Copied on 29 December 2026")])
def test_a_shape_file_brings_its_own_edition(tmp_path, name, edition):
    assert E.of_shape_file(copy(tmp_path, "layer.zip", packed(name, name.replace(".shp", ".dbf")))) == edition


@pytest.mark.parametrize(("name", "edition"), [
    ("ShalePlays_US_EIA_Dec2021.shp", "December 2021"), ("SedimentaryBasins_US_May2011_v2.shp", "May 2011"), ("ShalePlays_US_EIA.shp", "Copied on 29 December 2026")])
def test_the_outlines_of_oil_fields_write_their_month_in_letters(tmp_path, monkeypatch, name, edition):
    monkeypatch.syspath_prepend(str(PROJECT_ROOT / "tools" / "hexworld"))
    import infra

    assert infra.edition(copy(tmp_path, "outlines.zip", packed(name.replace(".shp", ".dbf"), name))) == edition


def test_a_zip_file_a_version_file_and_a_service_state_their_date(tmp_path):
    assert E.of_zip(copy(tmp_path, "names.zip", packed("names.txt"))) == "Published 2 November 2026"
    assert E.of_natural_earth(copy(tmp_path, "ne.zip", packed("ne_10m_lakes.VERSION.txt", text="5.2.0\r\n"))) == "Natural Earth 5.2.0"
    service = lambda **about: [copy(tmp_path, "about.json", json.dumps(about).encode())]
    assert E.of_service(service(editingInfo={"dataLastEditDate": 1795046400000})) == "Last changed on 19 November 2026"
    assert E.of_service(service(name="Docks")) == "Copied on 29 December 2026", "a source without a date gets the day of the copy, and says so"


def test_a_service_that_no_longer_names_its_year_stops_the_tool(tmp_path):
    """Better no new map than tonnage of 2024 under the title 2023."""
    assert E.year_of_service([copy(tmp_path, "a.json", json.dumps({"name": "linktons24"}).encode())], r"linktons(\d\d)\b") == "2024"
    with pytest.raises(ValueError, match="no longer names its year"):
        E.year_of_service([copy(tmp_path, "b.json", json.dumps({"name": "tonnage"}).encode())], r"linktons(\d\d)\b")
