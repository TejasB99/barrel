"""The generator of MODEL_VALIDATION.md reads many parts of BARREL. A change in any of them must not break it unnoticed."""

from __future__ import annotations

import json
import re
import sys

import pandas as pd
import pytest

from barrel.config import PROJECT_ROOT, get_settings
from barrel.forecasting.registry import Registry
from barrel.forecasting.targets import MEASURES

sys.path.insert(0, str(PROJECT_ROOT / "tools"))

import build_validation_doc as D  # noqa: E402

SECTIONS = ["How the tests work", *D.TITLES.values(), "Versions, and how to repeat a training", "Live record and monitoring", "What has not been tested", "Long tables"]


def headings(text: str) -> list[str]:
    return re.findall(r"^#{1,3} (.+)$", text, re.M)


def test_a_computer_without_models_gets_a_document_that_says_so(tmp_path):
    text = D.build(tmp_path, D.Live(None, None))
    assert [h.partition(". ")[2] for h in headings(text) if re.match(r"\d+\. ", h)] == SECTIONS
    assert "**No model is trained on this computer.** Run `./train.ps1`." in text and "There is no dataset on this computer." in text
    summary = text.partition("## Summary")[2].partition("**Average miss**")[0]
    assert summary.count(D.MISSING) == len(MEASURES) + 1 + 2 + 1 + 4, "the weekly forecasts, the balance, the nowcast, fair value and the signals"
    assert not re.search(r"[^\n]\n---\n", text), "text right above a dividing line would turn into a heading"


@pytest.fixture(scope="module")
def written(repo):
    """The document from the models on this computer, and what the script printed."""
    if set(Registry().names()) != set(MEASURES) or len(Registry("nowcast").names()) < 2 or not (get_settings().models_dir / "signals").exists():
        pytest.skip("Not every model is trained on this computer.")
    return D.build(get_settings().models_dir, D.Live(repo, pd.Timestamp(repo.latest_period("W"))))


@pytest.mark.data
def test_the_real_models_fill_every_section(written):
    assert D.MISSING not in written and [h.partition(". ")[2] for h in headings(written) if re.match(r"\d+\. ", h)] == SECTIONS
    assert not re.search(r"\b(nan|None|inf)\b(?! of| given| is| was| differ)", written), "a figure that could not be worked out must not reach the reader"
    assert len(written) > 60_000


@pytest.mark.data
def test_every_link_inside_the_document_leads_somewhere(written):
    anchors = {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in headings(written)}
    assert {a for a in re.findall(r"\]\(#([^)]+)\)", written)} <= anchors


@pytest.mark.data
def test_the_document_repeats_the_cards(written):
    """One figure for each kind of forecast, from the card to the page."""
    entry = Registry().current("stocks").entry("W.stocks_commercial.CRUDE.US", 4)
    miss, rule = entry["test"]["mae"], entry["test"]["rule_mae"]
    row = next(line for line in written.splitlines() if line.startswith("| Commercial crude closing stocks | MMbbl |"))
    assert f"| {miss:.2f} ({100 * (1 - miss / rule):.0f}%) |" in row
    near = Registry("nowcast").current("utilization").entry("W.utilization.CRUDE.US", 1)["test"]
    assert any(line.startswith("| Refinery utilization |") and f"| {near['mae']:.2f} points | {near['rule_mae']:.2f} |" in line for line in written.splitlines())


@pytest.mark.data
def test_every_test_that_the_document_names_exists(capsys):
    text = D._guards()
    assert "no longer exists" not in capsys.readouterr().out and text.count("::test_") == len(D.GUARDS)


@pytest.mark.data
def test_the_document_on_disk_describes_the_models_in_use():
    """Every training writes it again. After a training by hand: tools/build_validation_doc.py."""
    text, versions = (PROJECT_ROOT / "MODEL_VALIDATION.md").read_text(encoding="utf-8"), [s.split(":")[1] for kind in ("weekly", "forward", "nowcast") for s in Registry(kind).stamp()]
    if len(versions) < len(MEASURES) + 3:
        pytest.skip("Not every model is trained on this computer.")
    assert [v for v in versions if f"`{v}`" not in text] == []


@pytest.mark.data
def test_the_document_says_when_eia_has_changed_a_monthly_figure(written, repo, monkeypatch):
    """"Up to date" is a claim about the figures as well, so the balance has to be compared with those it learned from."""
    assert "is checked only for the weekly forecasts, monthly balance, nowcast" in written
    registry = Registry("forward")
    then = D.Live(repo, pd.Timestamp(registry.current("balance").card["trained_through"]))
    for changed, state in ((0, "Up to date"), (1, "EIA has changed figures in 1 line since training"), (3, "EIA has changed figures in 3 lines since training")):
        monkeypatch.setattr(D.F, "revised_lines", lambda repo, card: (changed, 204))
        assert D.monthly(registry, then).versions[0][-1] == state


def test_the_second_training_is_quoted_with_what_it_found(tmp_path):
    row = {"stage": "forecasts", "name": "weekly/stocks", "first": "a", "second": "b", "figures": 1000, "different": 0, "largest": 0.0, "note": "", "at": "2026-12-30T11:00:00+00:00"}
    assert "No second training has proved" in D._repeated(tmp_path)
    (tmp_path / "repeated.json").write_text(json.dumps({"models": [row, row | {"name": "nowcast/stocks", "figures": 500}]}), encoding="utf-8")
    text = D._repeated(tmp_path)
    assert "for the weekly forecasts and nowcast. They hold 1,500 figures" in text and "None of them differs." in text and "The monthly balance, fair value and signals have not been trained twice." in text
    (tmp_path / "repeated.json").write_text(json.dumps({"models": [row | {"different": 3, "largest": 0.004}]}), encoding="utf-8")
    assert "3 of them differ, by 0.4% at most, in the weekly forecasts." in D._repeated(tmp_path)
