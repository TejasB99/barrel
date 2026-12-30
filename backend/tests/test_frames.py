"""Tables without pyarrow: a frame gives back the same rows, columns and types, bit for bit."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from barrel.store import frames as F
from barrel.store.curated import REPEATED, CuratedStore


def same(a: pd.DataFrame, b: pd.DataFrame) -> None:
    pd.testing.assert_frame_equal(a, b, check_exact=True, check_freq=False)
    for c in a.columns:                                         # the comparison above takes -0.0 for 0.0
        if a[c].dtype.kind == "f":
            assert np.array_equal(np.signbit(a[c].to_numpy()), np.signbit(b[c].to_numpy()))


@pytest.fixture
def table() -> pd.DataFrame:
    n = 400
    days = pd.date_range("2024-01-31", periods=n, freq="D")
    return pd.DataFrame({
        "text": [None if i % 7 == 0 else f"series {i % 5}" for i in range(n)],
        "day": days, "moment": days + pd.Timedelta(hours=10, minutes=30), "utc": days.tz_localize("UTC"), "gap": days.where(days.day != 1),
        "eastern": (days + pd.Timedelta(hours=10)).tz_localize("America/New_York"), "nano": days + pd.to_timedelta(np.arange(n), unit="ns"),
        "count": np.arange(n) * 1_000_003 - 50, "small": np.arange(n, dtype=np.int16), "yes": np.arange(n) % 3 == 0,
        "decimal": np.where(np.arange(n) % 11 == 0, np.nan, np.arange(n) / 1000), "exact": np.random.default_rng(1).normal(size=n), "short": np.random.default_rng(2).normal(size=n).astype(np.float32),
        "odd": np.r_[[-0.0, np.inf, -np.inf, 1e300, 5e-324], np.zeros(n - 5)], "empty": np.full(n, np.nan),
    })


def test_every_type_survives(table):
    same(table, F.read_frame(F.frame_bytes(table)))
    same(table[["text", "exact"]], F.read_frame(F.frame_bytes(table), ["text", "exact"]))
    same(table.iloc[:0].reset_index(drop=True), F.read_frame(F.frame_bytes(table.iloc[:0].reset_index(drop=True))))


def test_an_index_and_categories_survive(table):
    by_day = table.set_index("day")[["decimal", "yes"]]
    same(by_day, F.read_frame(F.frame_bytes(by_day)))
    grouped = table.assign(text=table["text"].astype("category"), rank=pd.Categorical(["low", "high"] * 200, ["low", "high"], ordered=True))
    same(grouped, F.read_frame(F.frame_bytes(grouped)))


def test_a_file_that_holds_anything_else_is_refused(table):
    with pytest.raises(ValueError, match="not a table"):
        F.read_frame(b"<!doctype html>")
    with pytest.raises(TypeError, match="other than text"):
        F.frame_bytes(table.assign(mixed=[1, "a"] * 200))


def observations() -> pd.DataFrame:
    months = pd.date_range("2020-01-31", periods=48, freq="ME")
    native = np.random.default_rng(3).integers(0, 9_000_000, 48) / 1000
    flow = pd.DataFrame({"key": "M.imports.DISTILLATE.P1", "period": months, "native": native, "value": native / months.days_in_month, "flag": ""})
    stock = pd.DataFrame({"key": "M.stocks_end.DISTILLATE.P1", "period": months, "native": native, "value": native / 1000, "flag": ""})
    rate = pd.DataFrame({"key": "W.imports.DISTILLATE.P1", "period": months, "native": native, "value": native, "flag": ""})
    out = pd.concat([flow, stock, rate], ignore_index=True)
    out.loc[[5, 60], ["native", "value"]] = np.nan
    out.loc[[5, 60], "flag"] = "missing"
    return out


def test_a_normalised_value_is_stored_as_the_rule_behind_it():
    table = observations()
    by_rule = F.frame_bytes(table)
    same(table, F.read_frame(by_rule))
    same(table[["key", "value"]], F.read_frame(by_rule, ["key", "value"]))          # without the columns that it follows from
    table.loc[7, "value"] += 1e-9                                                   # one value that follows no rule
    same(table, F.read_frame(F.frame_bytes(table)))
    assert len(by_rule) < len(F.frame_bytes(table)) - 200


def test_both_kinds_of_file_answer_alike(tmp_path):
    table, kinds = observations(), {}
    for kind in ("parquet", "frame"):
        folder = tmp_path / kind
        folder.mkdir()
        path = folder / "weekly_20260102_ab.parquet"
        if kind == "parquet":
            table.to_parquet(path, index=False)
        else:
            path.with_suffix(F.SUFFIX).write_bytes(F.frame_bytes(table))
        when = pd.Timestamp("2021-05-31")
        kinds[kind] = [
            F.read_table(path), F.read_table(path, ["value", "key"]), F.read_table(path, read_dictionary=["key", "flag"]),
            F.read_table(path, ["value"], filters=[("key", "==", "M.imports.DISTILLATE.P1"), ("period", "==", when)]),
            F.read_table(path, filters=[("key", "in", ["W.imports.DISTILLATE.P1"])]),
        ]
        assert F.has_table(path) and not F.has_table(folder / "other.parquet")
        assert [p.name for p in F.tables(folder, "weekly_*")] == ["weekly_20260102_ab.parquet"]
        assert pd.Timestamp(F.largest(path, "period")) == table["period"].max()
        assert F.largest(path, "nothing") is None and F.largest(folder / "other.parquet", "period") is None
    for a, b in zip(kinds["parquet"], kinds["frame"]):
        assert len(a)
        same(a, b)


@pytest.mark.data
def test_the_real_tables_survive():
    store = CuratedStore()
    folder = store.folder()
    for name in ("series", "trade_series", "trade_obs", "refineries", "rates"):
        texts = REPEATED.get(name, [])
        table = pd.read_parquet(folder / f"{name}.parquet", read_dictionary=texts or None)
        same(table, F.read_frame(F.frame_bytes(table, texts), None, texts))
