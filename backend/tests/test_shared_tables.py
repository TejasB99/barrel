"""Tables that several requests use at the same moment, such as the map and the side panel that ask for one refinery together."""

from __future__ import annotations

import sys
import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import pytest

from barrel.refining.cache import remembered

MONTHS, TOGETHER = pd.date_range("1960-01-31", periods=760, freq="ME"), 6


class Dataset:
    """Only what ``remembered`` needs."""

    as_of = None

    def __init__(self):
        self.kept: dict[str, OrderedDict] = {}

    def worked_out(self, name: str) -> OrderedDict:
        return self.kept.setdefault(name, OrderedDict())


@pytest.fixture
def threads_change_often():
    before = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)
    yield
    sys.setswitchinterval(before)


def test_requests_that_share_a_new_table_all_get_the_right_answer(threads_change_often):
    """Without care, pandas tells one request in several that an index has duplicates while another request still counts them."""
    @remembered(200)
    def table(repo: Dataset, number: int) -> pd.DataFrame:
        return pd.DataFrame({"value": np.arange(760.0)}, index=pd.DatetimeIndex(MONTHS.to_numpy().copy()))

    data, wanted = Dataset(), pd.date_range("1990-01-31", periods=420, freq="ME")
    with ThreadPoolExecutor(TOGETHER) as pool:
        for number in range(60):
            made, gate = table(data, number), threading.Barrier(TOGETHER)

            def ask(_: int) -> float:
                gate.wait()
                return float(made.reindex(wanted)["value"].iloc[0])

            assert set(pool.map(ask, range(TOGETHER))) == {360.0}
