"""What the demonstration package may hold. Nothing is packed or started here."""

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import package_demo as P  # noqa: E402

PRIVATE = re.compile(r"(^|/)\.env$|^docs/(?!screenshots/)|^output/|^data/(raw|work|user)/|petroleum_ports")


@pytest.fixture(scope="module")
def names():
    if not (ROOT / "data" / "curated" / "CURRENT").exists():
        pytest.skip("There is no dataset on this computer.")
    return [f.relative_to(ROOT).as_posix() for f in P.chosen()]


def test_only_public_files_are_packed(names):
    assert [n for n in names if PRIVATE.search(n)] == []


def test_a_model_that_is_still_in_training_stays_out(names):
    assert P.LEAVE_OUT.search("data/models/weekly/stocks/.staging-stocks-20261230T101650Z/card.json") and P.LEAVE_OUT.search("data/models/.signals.keu12abi/regimes_jet.json")
    assert [n for n in names if n.startswith("data/models/") and "/." in n] == [] and any(n.startswith("data/models/weekly/stocks/stocks-") for n in names)


def test_every_packed_document_is_also_public():
    """`.gitignore` names the public documents one by one. The package must not carry another one."""
    public = {line.strip() for line in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()}
    assert [d for d in P.DOCUMENTS if f"!/{d}" not in public] == []


def test_everything_that_the_application_needs_is_packed(names):
    for needed in ("start.ps1", "backend/barrel/api/main.py", "requirements.lock.txt", "data/curated/CURRENT", "data/reference/logistics.json", "data/geo/hex/manifest.json", "METHODOLOGY.md"):
        assert needed in names


@pytest.mark.parametrize("text, private", [(b"C:\\Users\\somebody\\x", True), (b"C:/Users/somebody/x", True), (b"/usr/share/x", False)])
def test_a_home_folder_is_noticed(text, private):
    assert bool(P.problems("notes.txt", text, [])) is private


@pytest.mark.data
def test_the_copy_says_whose_prices_it_holds():
    """Spot and futures prices are in the packed dataset, and EIA's permission to show them does not reach the receiver."""
    text = P.notice()
    ask, _, keep = text.partition("Keep these credits")
    assert "Refinitiv" in ask and "CME Group" in ask and "Ask the owner before you pass these on" in ask
    assert "Mark J. Kaiser" in keep and "Vose, Russell S." in keep and "U.S. Energy Information Administration" in keep


def test_a_key_is_noticed():
    assert P.problems("a.json", b"{'k': 'abcdefghijklmnop'}", [b"abcdefghijklmnop"])
