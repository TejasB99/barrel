"""Shared test helpers. Synthetic data lives only here and in the tests that use it."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import barrel  # noqa: E402, F401  First: it limits the memory that numpy and pyarrow reserve
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import pytest  # noqa: E402

from barrel.ingest.normalize import series_key  # noqa: E402
from barrel.store.curated import NoCuratedData  # noqa: E402
from barrel.store.repo import Repo, get_repo  # noqa: E402


def pytest_configure(config):
    config.addinivalue_line("markers", "data: needs the real dataset built by the refresh command")


def pytest_collection_modifyitems(config, items):
    try:
        get_repo()
    except (NoCuratedData, FileNotFoundError):
        skip = pytest.mark.skip(reason="No dataset yet. Run the refresh command first.")
        for item in items:
            if "data" in item.keywords:
                item.add_marker(skip)


@pytest.fixture(scope="session")
def repo() -> Repo:
    """The real dataset."""
    return get_repo()


class _FakeStore:
    """Holds synthetic tables in memory with the same read() call as the real store."""

    root = Path("memory")

    def __init__(self, tables: dict[str, pd.DataFrame]):
        self.tables = tables

    def read(self, name: str, version: str | None = None, columns: list[str] | None = None, filters: list[tuple] | None = None) -> pd.DataFrame:
        table = self.tables[name]
        for column, _, values in filters or ():
            table = table[table[column].isin(values)]
        return table

    def report(self, version: str | None = None) -> dict:
        return {"sources": {}}


@pytest.fixture
def make_repo():
    """Build a small repo from ``{(freq, component, product, region): Series}`` in normalised units."""

    def build(data: dict[tuple, pd.Series]) -> Repo:
        meta, obs = [], []
        for parts, s in data.items():
            freq, component, product, region, *rest = parts
            key = series_key(freq, component, product, region, rest[0] if rest else "")
            stock = component.startswith("stocks")
            unit = "MMbbl" if stock else "kb/d"
            meta.append(dict(key=key, freq=freq, component=component, product=product, region=region, partner=rest[0] if rest else "", kind="stock" if stock else "flow",
                             unit=unit, unit_native="kb" if stock else "kb/d", source="TEST", source_series_id=f"TEST.{key}", source_name=key,
                             start=s.index[0], end=s.index[-1], n=len(s), source_updated=""))
            obs.append(pd.DataFrame({"key": key, "period": s.index, "value": s.to_numpy(dtype=float), "native": s.to_numpy(dtype=float) * (1000 if stock else 1),
                                     "flag": np.where(np.isnan(s.to_numpy(dtype=float)), "NA", "")}))
        empty_meta, empty_obs = pd.DataFrame(meta).iloc[:0], pd.concat(obs).iloc[:0]
        return Repo(_FakeStore({"series": pd.DataFrame(meta), "obs": pd.concat(obs, ignore_index=True), "trade_series": empty_meta, "trade_obs": empty_obs}), "test")

    return build


@pytest.fixture(autouse=True)
def no_waiting_between_downloads(monkeypatch):
    """A failing download is tried once in tests, so no test sleeps. Tests of the retries set their own waits."""
    monkeypatch.setattr("barrel.store.raw.RETRY_WAITS", ())
