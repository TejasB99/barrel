"""The order of the training steps, and how new models go live. The models themselves are tested in their own files."""

import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from barrel import training as T
from barrel.config import PROJECT_ROOT, Settings
from barrel.forecasting import forward_train, monitoring, monitoring_market, registry, train
from barrel.forecasting.registry import NotTrained, Registry
from barrel.store.raw import all_or_nothing


@pytest.fixture
def ran(monkeypatch, tmp_path):
    """Record what would run, instead of running it. ``ran.fail`` names the steps that fail."""
    class Calls(list):
        fail: set[str] = set()
        code: int = 1

    calls = Calls()

    def run(stage, quick=False):
        calls.append(stage.name)
        return calls.code if stage.name in calls.fail else 0

    monkeypatch.setattr(T, "run", run)
    monkeypatch.setattr(T, "_failed_file", lambda: tmp_path / "work" / "failed_steps.json")
    return calls


@pytest.mark.parametrize(("tables", "steps"), [
    ({"series", "obs", "degree_days", "rates"}, ["fairvalue", "ledger", "monitoring"]),
    ({"degree_days"}, ["fairvalue", "ledger", "monitoring"]),  # two read the weather, and the check must know the new fair-value models
    ({"rates"}, []),
])
def test_a_refresh_repeats_the_steps_that_read_what_it_brought(ran, tables, steps):
    assert T.after_refresh(tables) is True
    assert ran == steps


def test_a_failed_step_is_reported_and_does_not_stop_the_others(ran):
    ran.fail = {"fairvalue"}
    assert T.after_refresh({"obs"}) is False
    assert ran == ["fairvalue", "ledger", "monitoring"]


def test_the_next_refresh_repeats_a_step_that_failed(ran):
    """Otherwise the second refresh would report success while the models still rest on the earlier data."""
    ran.fail = {"fairvalue", "ledger"}
    assert T.after_refresh({"obs"}) is False
    assert [s for s in T.unfinished() if "fair-value models" in s or "in the ledger" in s] == T.unfinished() != [], "the top bar says so until then"
    ran.clear()
    assert T.after_refresh(set()) is False and ran == ["fairvalue", "ledger"], "nothing new came, and both failed again"
    ran.fail = set()
    ran.clear()
    assert T.after_refresh(set()) is True and ran == ["fairvalue", "ledger"] and T.unfinished() == []
    ran.clear()
    assert T.after_refresh(set()) is True and ran == [], "what has succeeded is not repeated"


def test_a_training_by_hand_settles_a_step_that_failed(ran):
    ran.fail = {"fairvalue"}
    T.after_refresh({"obs"})
    ran.fail = set()
    assert T.main(["--only", "fairvalue"]) == 0
    ran.clear()
    assert T.after_refresh(set()) is True and ran == []


def test_a_new_computer_without_models_has_no_failed_step(ran):
    ran.fail, ran.code = {"ledger"}, T.NOT_TRAINED
    assert T.after_refresh({"obs"}) is True


def test_a_failed_check_after_the_training_reaches_the_exit_code(ran):
    ran.fail = {"ledger"}
    assert T.main([]) == 1


def test_a_full_training_ends_with_the_checks_and_then_the_document(ran):
    """The document quotes the checks, so it comes last."""
    assert T.main([]) == 0
    assert ran == ["forecasts", "nowcast", "fairvalue", "signals", "ledger", "monitoring", "document"]


@pytest.mark.parametrize(("arguments", "steps"), [(["--quick"], ["forecasts", "nowcast", "fairvalue", "signals"]), (["--only", "signals"], ["signals", "document"])])
def test_small_models_and_other_models_never_reach_the_ledger(ran, arguments, steps):
    """A quick run leaves the document alone too: it is there for the models that BARREL is meant to use."""
    assert T.main(arguments) == 0
    assert ran == steps


def test_a_document_that_cannot_be_written_reaches_the_exit_code(ran, capsys):
    ran.fail = {"document"}
    assert T.main(["--only", "fairvalue"]) == 1 and "it still describes the earlier models" in capsys.readouterr().out
    ran.clear()
    ran.fail = {"fairvalue"}
    assert T.main(["--only", "fairvalue"]) == 1 and ran == ["fairvalue"], "nothing new to describe"


def test_the_last_step_names_a_script_that_exists():
    program = T.command(T.DOCUMENT)[3]
    assert Path(program).is_file() and "MODEL_VALIDATION.md" in Path(program).read_text(encoding="utf-8") and T.command(T.STAGES[0])[3:5] == ["-m", "barrel.forecasting.train"]


def test_the_check_trains_nothing(ran):
    assert T.main(["--check"]) == 0
    assert ran == ["ledger", "monitoring"]
    ran.fail = {"monitoring"}
    assert T.main(["--check"]) == 1


def test_every_command_on_the_screen_is_one_that_the_script_knows():
    """The Models tab offers them to copy. A stage that is renamed would leave a command that fails."""
    script = (PROJECT_ROOT / "train.ps1").read_text(encoding="utf-8")
    known = script.split("ValidateSet(")[1].split(")")[0].replace("'", "").split(", ")
    assert known == list(T.NAMES) and "[switch]$Check" in script
    for command in {*monitoring.COMMANDS.values(), monitoring_market.FAIR, monitoring_market.SIGNALS}:
        start, stage = command.rsplit(" ", 1)
        assert start == r".\train.ps1 -Only" and stage in known, command


def test_the_ledger_step_records():
    step = next(s for s in T.CHECKS if s.name == "ledger")
    assert step.module == "barrel.forecasting.nowcast" and step.arguments == ("--record",)


# --- new models go live together ------------------------------------------------------

@pytest.fixture
def training(tmp_path, monkeypatch):
    """The whole forecast training with empty models. ``go`` returns the live versions; ``fails`` names the part that breaks."""
    settings = Settings(data_dir=tmp_path, host="", port=0, eia_api_key=None, offline=False)
    clock = iter(datetime(2026, 12, 29, tzinfo=timezone.utc) + timedelta(seconds=n) for n in range(10_000))
    monkeypatch.setattr(registry, "utc_now", lambda: next(clock))
    fails: set[str] = set()

    def measure(repo, name, models, quick=False):
        if name in fails:
            raise RuntimeError(f"{name} broke")
        return models.save(name, {"models": []}, {}, {})

    def forward(repo, settings, batch):
        stocks = Registry("weekly", settings, batch).current("stocks")
        assert stocks.card["version"] == stocks.version, "the balance rests on the stock forecasts of the same run"
        return Registry("forward", settings, batch).save("balance", {"models": [], "weekly_models": stocks.version}, {}, {})

    monkeypatch.setattr(train, "train_measure", measure)
    monkeypatch.setattr(forward_train, "train_forward", forward)

    def go(*broken: str) -> tuple[str, ...]:
        fails.clear()
        fails.update(broken)
        try:
            train.run(None, settings=settings)
        except RuntimeError:
            assert broken
        return Registry("weekly", settings).stamp() + Registry("forward", settings).stamp()

    go.settings = settings
    return go


def test_a_run_that_fails_half_way_leaves_every_earlier_model_in_use(training):
    before = training()
    assert len(before) == len(train.MEASURES) + 1
    last = [*train.MEASURES][-1]
    assert training(last) == before
    leftover = [p.name for p in training.settings.models_dir.rglob("*") if p.is_dir() and (p.name.startswith(".staging") or p.name.count("-") and not any(p.name in b for b in before))]
    assert not leftover, "the parts that had finished are gone too"


def test_a_whole_run_replaces_every_model_and_keeps_the_version_before(training):
    first, second, third = training(), training(), training()
    assert not set(first) & set(second) and not set(second) & set(third)
    balance = Registry("forward", training.settings).current("balance")
    assert f"stocks:{balance.card['weekly_models']}" in third
    kept = {p.name for p in (training.settings.models_dir / "weekly" / "stocks").iterdir() if p.is_dir()}
    assert kept == {s.split(":")[1] for s in (*second, *third) if s.startswith("stocks:")}, "a reader may still have the one before open"


def test_the_next_run_removes_what_a_stopped_one_has_left(training):
    """A computer that is switched off during a training leaves an unfinished version. One of today may belong to a run that still works."""
    training()
    folder = training.settings.models_dir / "weekly" / "stocks"
    for name, age in ((".staging-stocks-old", 2 * registry.LEFT_BEHIND), (".staging-stocks-new", 0)):
        (folder / name).mkdir()
        os.utime(folder / name, (time.time() - age,) * 2)
    training()
    assert [p.name for p in folder.glob(".staging-*")] == [".staging-stocks-new"]


def test_a_first_run_that_fails_leaves_no_model(training):
    training("stocks")
    with pytest.raises(NotTrained):
        Registry("weekly", training.settings).current("production")


def test_files_that_belong_together_arrive_together(tmp_path):
    live = tmp_path / "signals"
    with all_or_nothing(live) as new:
        for name in ("a.json", "b.json"):
            (new / name).write_text(json.dumps(1), encoding="utf-8")
        assert not list(live.iterdir())
    with pytest.raises(RuntimeError), all_or_nothing(live) as new:
        (new / "a.json").write_text(json.dumps(2), encoding="utf-8")
        raise RuntimeError("the second part broke")
    assert {p.name: json.loads(p.read_text(encoding="utf-8")) for p in live.iterdir()} == {"a.json": 1, "b.json": 1}
    assert [p.name for p in tmp_path.iterdir()] == ["signals"]
