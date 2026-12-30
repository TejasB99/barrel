"""The forecast ledger. Every test writes to a temporary folder, never to the real ledger."""

from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest

from barrel.forecasting import ledger as L
from barrel.forecasting.ledger import PROSPECTIVE, RETROSPECTIVE, Ledger, accuracy, seal

RELEASE = datetime(2026, 12, 30, 15, 30, tzinfo=timezone.utc)
GAS, UTIL = "W.stocks_end.GASOLINE.US", "W.utilization.CRUDE.US"


class Clock:
    def __init__(self, at: datetime = RELEASE - timedelta(days=1)):
        self.at = at

    def __call__(self) -> datetime:
        return self.at


def estimate(target: str = GAS, value: float = 230.0, week: str = "2026-12-25", release: datetime = RELEASE, **other) -> dict:
    return {"target": target, "name": f"Name of {target}", "week": week, "release_at": release.isoformat(), "previous": 227.0, "estimate": value, "unit": "%" if target == UTIL else "MMbbl",
            "low80": value - 3, "high80": value + 3, "low95": value - 6, "high95": value + 6, "rules": {"no_change": 227.0, "average_change": 229.0}, "model": "m1", "dataset": "d1", "inputs": {"report": "2026-12-18"}} | other


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def ledger(tmp_path, clock) -> Ledger:
    return Ledger(tmp_path / "ledger", clock)


@pytest.fixture
def published(make_repo, tmp_path):
    """A dataset and first-seen copies in which gasoline came out at 231.5 and was later revised to 233."""
    weeks = pd.date_range("2024-01-05", "2026-12-25", freq="W-FRI")
    repo = make_repo({("W", "stocks_end", "GASOLINE", "US"): pd.Series(233.0, index=weeks), ("W", "stocks_end", "DISTILLATE", "US"): pd.Series(115.0, index=weeks)})
    folder = tmp_path / "vintages"
    folder.mkdir()
    for name, native, seen in (("weekly_20270101_bbb", 233_000.0, "2027-01-06T16:00:00+00:00"), ("weekly_20261225_aaa", 231_500.0, "2026-12-30T16:00:00+00:00")):
        pd.DataFrame({"key": [GAS, UTIL], "period": pd.Timestamp("2026-12-25"), "native": [native, 97.5], "seen_at": seen}).to_parquet(folder / f"{name}.parquet")
    return repo, folder


def lines(ledger: Ledger, name: str) -> list[str]:
    return (ledger.folder / f"{name}.jsonl").read_text(encoding="utf-8").splitlines()


def write(ledger: Ledger, name: str, text: list[str]) -> None:
    (ledger.folder / f"{name}.jsonl").write_bytes("".join(f"{t}\n" for t in text).encode("utf-8"))


def resealed(rows: list[dict]) -> list[str]:
    """What somebody who knows the method would write: correct numbers, hashes and links."""
    out, head = [], ""
    for n, row in enumerate(rows, 1):
        raw, head = seal({"n": n} | {k: v for k, v in row.items() if k not in {"n", "prev", "hash"}}, head)
        out.append(raw.decode("utf-8").rstrip("\n"))
    return out


# -- writing and checking ------------------------------------------------------
def test_an_empty_ledger_passes_and_creates_nothing(ledger):
    check = ledger.verify()
    assert check.ok and check.forecasts == 0 and "empty" in check.text and not ledger.folder.exists()


def test_lines_are_numbered_dated_linked_and_labelled_by_the_ledger(ledger, clock):
    assert ledger.add([estimate(), estimate(UTIL, 97.8)]) == 2
    first, second = (json.loads(t) for t in lines(ledger, "forecasts"))
    assert (first["n"], second["n"]) == (1, 2) and first["prev"] == "" and second["prev"] == first["hash"]
    assert first["kind"] == PROSPECTIVE and first["created_at"] == clock.at.isoformat()
    check = ledger.verify()
    assert check.ok and check.forecasts == 2 and check.outcomes == 0 and len(check.fingerprint) == 64
    assert ledger.verify(seen=check.fingerprint[:12]).ok


def test_the_newest_estimate_counts_and_a_repeat_is_not_written_again(ledger, clock):
    ledger.add([estimate(), estimate(UTIL, 97.8)])
    clock.at += timedelta(hours=1)
    assert ledger.add([estimate(), estimate(UTIL, 97.8)]) == 0
    assert ledger.add([estimate(value=231.0), estimate(UTIL, 97.8)]) == 1
    assert [(r.line["estimate"], r.counts) for r in ledger.records()] == [(230.0, False), (97.8, True), (231.0, True)]


def test_a_past_view_shows_only_what_was_there(ledger, clock, published):
    repo, vintages = published
    ledger.add([estimate(value=230.0)])
    clock.at += timedelta(hours=2)
    ledger.add([estimate(value=231.0)])
    clock.at = RELEASE + timedelta(days=9)
    ledger.settle(repo, vintages)
    first, both, out = (ledger.records(at) for at in (RELEASE - timedelta(hours=23), RELEASE - timedelta(hours=1), RELEASE))
    assert ledger.records(RELEASE - timedelta(days=2)) == [] and [(r.line["estimate"], r.counts, r.actual) for r in first] == [(230.0, True, None)]
    assert [(r.counts, r.actual) for r in both] == [(False, None), (True, None)] and [(r.counts, r.actual) for r in out] == [(False, 231.5), (True, 231.5)] and out == ledger.records()


def test_the_clock_decides_the_label(ledger, clock):
    clock.at = RELEASE
    with pytest.raises(ValueError, match="already out"):
        ledger.add([estimate()])
    assert ledger.verify().forecasts == 0
    ledger.add([estimate()], late=True)
    assert [r.line["kind"] for r in ledger.records()] == [RETROSPECTIVE] and ledger.verify().ok


def test_the_caller_cannot_change_the_label_or_the_time(ledger, clock):
    clock.at = RELEASE + timedelta(days=1)
    ledger.add([estimate(kind=PROSPECTIVE, created_at="2026-12-01T00:00:00+00:00")], late=True)
    row = json.loads(lines(ledger, "forecasts")[0])
    assert row["kind"] == RETROSPECTIVE and row["created_at"] == clock.at.isoformat() and ledger.verify().ok


def test_an_estimate_without_its_model_is_refused(ledger):
    with pytest.raises(ValueError, match="model"):
        ledger.add([{k: v for k, v in estimate().items() if k != "model"}])


def test_time_cannot_go_back(ledger, clock):
    ledger.add([estimate()])
    clock.at -= timedelta(hours=2)
    with pytest.raises(ValueError, match="clock"):
        ledger.add([estimate(value=1.0)])


# -- finding changes -------------------------------------------------------------
def changed_number(t):
    return [t[0], t[1].replace("231.0", "239.0"), *t[2:]]


CHANGES = {
    "a number": ("forecasts", changed_number, "no longer matches its hash"),
    "a number, with a new hash": ("forecasts", lambda t: [t[0], resealed([json.loads(t[0]), json.loads(t[1]) | {"estimate": 239.0}])[1], *t[2:]], "does not follow"),
    "a whole new chain": ("forecasts", lambda t: resealed([json.loads(x) | {"estimate": 239.0} for x in t]), "is not the line that BARREL wrote"),
    "the last number, with a new hash": ("forecasts", lambda t: [*t[:-1], resealed([json.loads(x) for x in t[:-1]] + [json.loads(t[-1]) | {"estimate": 239.0}])[-1]], "is not the line that BARREL wrote"),
    "a removed line": ("forecasts", lambda t: [t[0], *t[2:]], "does not follow"),
    "a removed last line": ("forecasts", lambda t: t[:-1], "missing from the end"),
    "no lines at all": ("forecasts", lambda t: [], "missing from the end"),
    "two lines the other way round": ("forecasts", lambda t: [t[1], t[0], *t[2:]], "does not follow"),
    "an added line": ("forecasts", lambda t: resealed([json.loads(x) for x in [*t, t[-1]]]), "no checkpoint"),
    "nonsense": ("forecasts", lambda t: [*t[:-1], "not a line"], "no longer matches its hash"),
    "Windows line ends": ("forecasts", lambda t: [f"{x}\r" for x in t], "no longer matches its hash"),
    "an outcome": ("outcomes", lambda t: [t[0].replace("231.5", "230.0")], "no longer matches its hash"),
    "a removed outcome": ("outcomes", lambda t: [], "missing from the end"),
    "a checkpoint": ("checkpoints", lambda t: [t[0].replace('"forecasts":2', '"forecasts":1'), *t[1:]], "no longer matches its hash"),
    "a removed checkpoint": ("checkpoints", lambda t: t[:-1], "no checkpoint"),
}


@pytest.fixture
def full(ledger, clock, published) -> Ledger:
    ledger.add([estimate(), estimate(value=231.0, week="2027-01-01", release=RELEASE + timedelta(days=7))])
    clock.at += timedelta(hours=1)
    ledger.add([estimate(value=232.0)])
    clock.at = RELEASE + timedelta(hours=1)
    assert ledger.settle(*published) == 1 and ledger.verify().ok
    return ledger


@pytest.mark.parametrize("what", CHANGES)
def test_a_change_to_one_file_is_found(full, what):
    name, change, words = CHANGES[what]
    before = lines(full, name)
    write(full, name, change(before))
    assert lines(full, name) != before or what == "Windows line ends"
    check = full.verify()
    assert not check.ok and any(words in p for p in check.problems), check.problems
    write(full, name, before)
    assert full.verify().ok


def test_a_label_that_does_not_fit_its_times_is_found(full):
    rows = [json.loads(t) for t in lines(full, "forecasts")]
    rows[-1] |= {"created_at": (RELEASE + timedelta(hours=1)).isoformat()}
    write(full, "forecasts", resealed(rows))
    assert any("its times say otherwise" in p for p in full.verify().problems)


@pytest.mark.parametrize("name, change", [("forecasts", changed_number), ("forecasts", lambda t: ["5", *t[1:]]), ("forecasts", lambda t: ["{}", *t[1:]]), ("outcomes", lambda t: ['{"n":1}', *t[1:]])])
def test_a_changed_line_is_left_out_of_every_figure(full, clock, published, name, change):
    before = full.records()
    write(full, name, change(lines(full, name)))
    after = full.records()
    assert len(after) == len(before) - (name == "forecasts") and all(r in before or r.outcome is None for r in after)
    assert "leaves changed lines out" in full.verify().text and not full.verify().ok
    clock.at += timedelta(days=30)
    full.add([estimate(week="2027-01-22", release=clock.at + timedelta(days=1))])                # a broken line does not stop the next record
    assert len(full.records()) == len(after) + 1 and not full.verify().ok


def test_only_a_noted_fingerprint_shows_that_every_file_was_rewritten(full):
    noted = full.verify().fingerprint
    forecasts = resealed([json.loads(t) | {"estimate": 231.5} for t in lines(full, "forecasts")])
    hashes, checkpoints = [json.loads(t)["hash"] for t in forecasts], [json.loads(t) for t in lines(full, "checkpoints")]
    write(full, "forecasts", forecasts)
    write(full, "checkpoints", resealed([c | {"forecasts_hash": hashes[c["forecasts"] - 1]} for c in checkpoints]))
    assert full.verify().ok                                             # nothing inside the folder can show it
    check = full.verify(seen=noted)
    assert not check.ok and "rewrote the ledger" in check.problems[0]
    with pytest.raises(ValueError, match="12 characters"):
        full.verify(seen="ab")


# -- interrupted writes --------------------------------------------------------------
def test_half_a_line_is_set_aside_and_noted(ledger, clock):
    ledger.add([estimate()])
    path = ledger.folder / "forecasts.jsonl"
    good = path.read_bytes()
    path.write_bytes(good + b'{"n":2,"kind":"prosp')
    assert any("incomplete" in p for p in ledger.verify().problems)
    clock.at += timedelta(minutes=5)
    ledger.add([estimate(value=231.0)])
    check = ledger.verify()
    assert check.ok and path.read_bytes().startswith(good) and "incomplete last line" in check.notes[0]
    assert [p.read_bytes() for p in ledger.folder.glob("*.cut-short-*")] == [b'{"n":2,"kind":"prosp']


def test_lines_without_a_checkpoint_are_reported_and_then_noted(ledger, clock):
    ledger.add([estimate()])
    saved = lines(ledger, "checkpoints")
    ledger.add([estimate(value=231.0)])
    write(ledger, "checkpoints", saved)                                 # the power went just before the checkpoint
    assert not ledger.verify().ok
    ledger.add([estimate(value=232.0)])
    check = ledger.verify()
    assert check.ok and "had no checkpoint" in check.notes[0]


def test_writers_at_the_same_moment_do_not_mix_lines(tmp_path, clock):
    work = [threading.Thread(target=lambda i=i: Ledger(tmp_path, clock).add([estimate(value=200.0 + i), estimate(UTIL, 90.0 + i / 10)])) for i in range(8)]
    for t in work:
        t.start()
    for t in work:
        t.join()
    check = Ledger(tmp_path, clock).verify()
    assert check.ok and check.forecasts == 16


# -- outcomes --------------------------------------------------------------------------
def test_the_first_published_figure_is_the_outcome(ledger, clock, published):
    ledger.add([estimate(), estimate(UTIL, 97.8)])
    assert ledger.settle(*published) == 0                               # the report is not out yet
    clock.at = RELEASE + timedelta(hours=1)
    assert ledger.settle(*published) == 2 and ledger.settle(*published) == 0
    gas, runs = ledger.records()
    assert gas.actual == 231.5 and gas.error == pytest.approx(-1.5) and gas.inside(80) and gas.outcome["first_seen_at"].startswith("2026-12-30") and "aaa" in gas.outcome["source"]
    assert runs.actual == 97.5 and ledger.verify().ok


def test_without_a_copy_of_the_first_figure_the_outcome_says_so(ledger, clock, published, tmp_path):
    ledger.add([estimate()])
    clock.at = RELEASE + timedelta(days=9)
    assert ledger.settle(published[0], tmp_path / "nothing here") == 1
    outcome = ledger.records()[0].outcome
    assert outcome["actual"] == 233.0 and outcome["first_seen_at"] is None and "revision" in outcome["source"]


def test_accuracy_never_mixes_the_two_kinds(ledger, clock):
    values, actuals = (230.0, 226.0, 240.0), (231.0, 228.0, 228.0)
    start = RELEASE
    for i, value in enumerate(values):
        release = start + timedelta(days=7 * i)
        clock.at = release - timedelta(hours=2)
        ledger.add([estimate(value=value + 50, week=f"2027-01-0{i + 1}", release=release)])            # replaced half an hour later
        clock.at += timedelta(minutes=30)
        ledger.add([estimate(value=value, week=f"2027-01-0{i + 1}", release=release)])
    clock.at = start + timedelta(days=30)
    ledger.add([estimate(value=231.0, week="2027-01-01")], late=True)     # made after the report, and exactly right
    with ledger._lock():
        ledger._write(L.OUTCOMES, [{"recorded_at": clock.at.isoformat(), "target": GAS, "name": "Gasoline", "week": f"2027-01-0{i + 1}", "actual": a, "unit": "MMbbl", "first_seen_at": None, "source": "test"} for i, a in enumerate(actuals)], clock.at)
    assert ledger.verify().ok
    (ahead,), (after,) = accuracy(ledger.records()), accuracy(ledger.records(), RETROSPECTIVE)
    errors = np.array(values) - np.array(actuals)
    assert ahead.reports == 3 and ahead.miss == pytest.approx(np.abs(errors).mean()) and ahead.bias == pytest.approx(errors.mean())
    assert ahead.inside80 == pytest.approx(2 / 3) and ahead.right_way == pytest.approx(2 / 3)
    assert ahead.rules["no_change"] == pytest.approx(np.abs(227.0 - np.array(actuals)).mean())
    assert after.reports == 1 and after.miss == 0.0 and after.kind == RETROSPECTIVE


def test_the_command_reports_a_broken_ledger(full, capsys):
    assert L.main(["--ledger", str(full.folder)]) == 0
    out = capsys.readouterr().out
    assert "passed its check" in out and "Fingerprint" in out and "Prospective estimates" in out
    write(full, "forecasts", changed_number(lines(full, "forecasts")))
    assert L.main(["--ledger", str(full.folder)]) == 1 and "failed its check" in capsys.readouterr().out
