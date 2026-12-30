"""The data dictionary describes what is in the tables."""

import json
import re
import sys

import pytest

from barrel.config import PROJECT_ROOT, get_settings

sys.path.insert(0, str(PROJECT_ROOT / "tools"))

import build_docs as D  # noqa: E402

pytestmark = pytest.mark.data
CODES = [("refinery_units", "basis"), ("refinery_units", "unit"), ("refinery_units", "year_basis"), ("degree_days", "freq"), ("degree_days", "basis"), ("rates", "tenor"), ("rates", "basis"), ("series", "freq"), ("series", "kind")]


@pytest.mark.parametrize(("table", "column"), CODES)
def test_the_dictionary_explains_every_code(repo, table, column):
    words = D.COLUMNS[table][1][column]
    found = {str(x) for x in repo.store.read(table, repo.version, columns=[column])[column].unique()}
    assert {x for x in found if not re.search(rf"(?<![\w/]){re.escape(x)}(?![\w/])", words)} == set(), words


def test_the_dictionary_says_where_movements_are(repo):
    parts = {name: set(repo.store.read(name, repo.version, columns=["component"]).component.astype(str)) for name in ("series", "trade_series")}
    assert "move_pipeline" in parts["series"] and parts["trade_series"] == {"imports_from", "exports_to"}
    assert "holds the totals and the movements between regions" in D.COLUMNS["trade_series"][0]


def test_the_largest_gaps_are_gaps(repo):
    """Few months miss at all, so the list must not fill up with rows that read -0.0."""
    registry = json.loads((get_settings().reference_dir / "dataset_registry.json").read_text(encoding="utf-8"))
    text = D.coverage(repo, repo.store.report(repo.version), registry, repo.version, {"W": "18 December 2026", "M": "September 2026"})
    gaps = [float(g.replace(",", "")) for g in re.findall(r"\| (-?[\d,]+\.\d) \|$", text.partition("## Largest gaps")[2].partition("\n## ")[0], re.M)]
    assert gaps and 0 not in gaps and gaps == sorted(gaps, key=abs, reverse=True)
    assert len(gaps) == 10 or "All other months close to within 0.05 kb/d." in text


def test_every_column_is_described_for_what_it_is(repo):
    """The tool stops at a column that nobody has described, and a mark such as ``has_fcc`` is no capacity."""
    text = D.dictionary(repo, repo.store.report(repo.version), repo.version, {"W": "18 December 2026", "M": "September 2026"})
    marks = re.search(r"(\d+) columns say whether the refinery has a kind of unit: (.*)", text)
    sizes = re.search(r"(\d+) columns hold the capacity of one kind of unit, 0 where there is none: (.*)", text)
    assert "`has_fcc`" in marks[2] and "`fcc_bsd`" in sizes[2] and "has_" not in sizes[2] and "`complexity_index`" not in sizes[2]
    assert int(marks[1]) == marks[2].count("`has_") and re.search(r"\| `padd_share` \| Share of the region", text)
