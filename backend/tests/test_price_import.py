"""Imported prices: checking a file and keeping it on this computer."""

from datetime import date, datetime, timezone

import pandas as pd
import pytest

from barrel.analytics import price_import as P
from barrel.analytics.price_import import MAX_BYTES, UserPrices, parse

HEADER = "date,series,value,unit\n"
TODAY = date(2026, 12, 29)


def lines(*rows):
    return HEADER + "\n".join(rows) + "\n"


def problems(*rows):
    return [(p.line, p.text) for p in parse(lines(*rows), TODAY).problems]


@pytest.fixture
def store(tmp_path):
    return UserPrices(tmp_path / "prices")


def test_a_good_file_is_read(store):
    p = parse("\ufeffUnit;Date;Value;Series\ncpg;2026-12-21;231.5;NYH RBOB barge\ncpg;2026-12-22;;NYH RBOB barge\ncpg;2026-12-23;229.75;NYH RBOB barge\n", TODAY)
    assert p.problems == [] and p.units == {"nyh-rbob-barge": "c/gal"} and p.series["nyh-rbob-barge"]["value"].tolist() == [231.5, 229.75]
    assert "missing data, not zero" in p.warnings[0]
    store.save(p, "C:\\somewhere\\my prices.csv")
    info = store.info("user:nyh-rbob-barge")
    assert (info.rows, info.start, info.end, info.file) == (2, "2026-12-21", "2026-12-23", "my prices.csv")
    assert store.read(info.id, "$/bbl").iloc[0] == pytest.approx(231.5 * 0.42)


@pytest.mark.parametrize("row, message", [
    ("12/21/2026,A,2.3,$/gal", "YYYY-MM-DD"), ("2026-02-30,A,2.3,$/gal", "not a real date"), ("2027-06-01,A,2.3,$/gal", "in the future"), ("1950-01-02,A,2.3,$/gal", "too early"),
    ("2026-12-21,A,2.3,$/tonne", "Unknown unit"), ("2026-12-21,A,abc,$/gal", "not a number"), ("2026-12-21,A,nan,$/gal", "not a number"), ("2026-12-21,A,230,$/gal", "Check the unit"),
    ("2026-12-21,=HYPERLINK(1),2.3,$/gal", "name of 1 to 60"), ("2026-12-21,../../x,2.3,$/gal", "name of 1 to 60"), ("2026-12-21,A", "too few columns"),
])
def test_a_bad_line_is_reported_with_its_number(row, message):
    found = problems("2026-12-18,B,2.0,$/gal", row)
    assert len(found) == 1 and found[0][0] == 3 and message in found[0][1]


def test_contradictions_inside_a_file_are_reported():
    assert "two different values" in problems("2026-12-21,A,2.3,$/gal", "2026-12-21,A,2.4,$/gal")[0][1]
    assert "one unit for each series" in problems("2026-12-21,A,2.3,$/gal", "2026-12-22,A,230,c/gal")[0][1]
    assert "too similar" in problems("2026-12-21,NYH RBOB,2.3,$/gal", "2026-12-22,nyh rbob,2.3,$/gal")[0][1]
    assert "repeated an earlier line" in parse(lines("2026-12-21,A,2.3,$/gal", "2026-12-21,A,2.3,$/gal"), TODAY).warnings[0]


@pytest.mark.parametrize("text, message", [
    ("", "empty"), ("a,b\n1,2\n", "Missing: date"), (HEADER, "no prices"), (HEADER + "2026-12-21,A,,$/gal\n", "blank"), ("PK\0\0", "not a text file"), ("x" * (MAX_BYTES + 1), "larger than"),
])
def test_a_file_that_makes_no_sense_is_refused(text, message):
    with pytest.raises(ValueError, match=message):
        parse(text, TODAY)


def test_a_price_below_zero_is_allowed_with_a_warning():
    p = parse(lines("2020-04-17,WTI,20,$/bbl", "2020-04-20,WTI,-30,$/bbl"), TODAY)
    assert not p.problems and "at or below zero" in p.warnings[0]


def test_nothing_is_saved_if_any_line_is_wrong(store):
    with pytest.raises(ValueError, match="nothing was saved"):
        store.save(parse(lines("2026-12-21,A,2.3,$/gal", "2026-12-22,A,oops,$/gal"), TODAY))
    assert not store.folder.exists()


def test_a_second_file_adds_dates_and_replaces_repeated_ones(store):
    store.save(parse(lines("2026-12-21,A,230,c/gal", "2026-12-22,A,231,c/gal"), TODAY))
    before = store.fingerprint()
    report = store.save(parse(lines("2026-12-22,A,2.35,$/gal", "2026-12-23,A,2.36,$/gal"), TODAY))      # now in another unit
    assert report == [{"id": "user:a", "added": 1, "changed": 1}] and store.fingerprint() != before
    assert store.read("user:a", "c/gal").tolist() == pytest.approx([230, 235, 236])
    store.save(parse(lines("2026-12-24,A,2.4,$/gal"), TODAY), replace_all=True)
    assert len(store.read("user:a")) == 1


def test_a_past_view_hides_later_prices(store):
    store.save(parse(lines("2026-12-21,A,2.3,$/gal", "2026-12-22,A,2.4,$/gal"), TODAY))
    assert store.read("user:a", as_of=datetime(2026, 12, 21, 23, 59, tzinfo=timezone.utc)).index.tolist() == [pd.Timestamp("2026-12-21")]


def test_removing_a_series_deletes_only_that_file(store):
    store.save(parse(lines("2026-12-21,A,2.3,$/gal", "2026-12-21,B,2.3,$/gal"), TODAY))
    store.remove("user:a")
    assert [i.id for i in store.list()] == ["user:b"] and sorted(f.name for f in store.folder.iterdir()) == ["b.csv", "index.json"]
    for wrong in ("user:a", "user:../index", "user:index"):
        with pytest.raises(LookupError, match="no imported series"):
            store.remove(wrong)


def test_a_damaged_index_is_explained(store):
    store.save(parse(lines("2026-12-21,A,2.3,$/gal"), TODAY))
    (store.folder / "index.json").write_text("{", encoding="utf-8")
    with pytest.raises(ValueError, match="damaged"):
        store.list()


@pytest.mark.parametrize("damage", [lambda f: f.write_text("date,value\n2026-12-21,9.99\n", encoding="utf-8"), lambda f: f.unlink()])
def test_a_stored_file_changed_by_hand_is_not_trusted(store, damage):
    good = parse(lines("2026-12-21,A,2.3,$/gal", "2026-12-21,B,2.5,$/gal"), TODAY)
    store.save(good)
    damage(store.folder / "a.csv")
    P._load.cache_clear()                                                    # as after a restart
    with pytest.raises(ValueError, match="changed outside BARREL"):
        store.read("user:a")
    assert store.read("user:b").tolist() == [2.5]
    store.save(good, replace_all=True)
    assert store.read("user:a").tolist() == [2.3]
