"""A model card names the code and the packages behind it, and notices when they have changed."""

import ast

import pytest

from barrel.core import provenance as P

CODE = '''"""What it does."""

LIMIT = 0.5


def grow(x, by=2):
    """Make it larger."""
    # Twice is enough.
    if x > LIMIT:
        raise ValueError(f"The value {x} is too large. Take a smaller one.")
    return x * by
'''


def of(tmp_path, text: str) -> str:
    path = tmp_path / "code.py"
    path.write_text(text, encoding="utf-8")
    return P._short(P._meaning(ast.parse(path.read_text(encoding="utf-8"))))


@pytest.mark.parametrize(("old", "new"), [
    ("# Twice is enough.", "# Two times is enough, as the trial showed."), ('"""Make it larger."""', '"""Let it grow."""'), ('"""What it does."""\n', ""),
    ("is too large. Take a smaller one.", "is above the limit."), ("return x * by", "return (x *\n            by)")])
def test_words_and_layout_do_not_change_the_fingerprint(tmp_path, old, new):
    assert CODE.count(old) == 1 and of(tmp_path, CODE.replace(old, new)) == of(tmp_path, CODE)


@pytest.mark.parametrize(("old", "new"), [("LIMIT = 0.5", "LIMIT = 0.6"), ("x * by", "x + by"), ("by=2", "by=3"), ("x > LIMIT", "x >= LIMIT"), ("ValueError", "KeyError")])
def test_a_change_of_the_method_does(tmp_path, old, new):
    assert CODE.count(old) == 1 and of(tmp_path, CODE.replace(old, new)) != of(tmp_path, CODE)


def test_every_kind_of_model_names_files_that_exist_and_its_own_training():
    training = {"weekly": "forecasting/train.py", "nowcast": "forecasting/nowcast_train.py", "forward": "forecasting/forward_train.py", "fairvalue": "analytics/train_fairvalue.py"}
    for kind, files in P.SOURCES.items():
        assert training[kind] in files and len(set(files)) == len(files) and all((P.ROOT / f).is_file() for f in files)


#: Files of BARREL that a training loads and that cannot change its numbers, with the reason.
ELSEWHERE = {
    "analytics/definitions.py": "sentences about redefined series", "core/taxonomy.py": "names and codes", "core/units.py": "fixed conversion factors", "forecasting/ledger.py": "stores estimates", "forecasting/registry.py": "stores models",
    "forecasting/worked_out.py": "only in the public edition", "core/provenance.py": "this fingerprint", "forecasting/nowcast.py": "the nowcast has its own card", "forecasting/forward.py": "the monthly balance has its own card",
    "forecasting/forward_train.py": "the monthly balance has its own card", "analytics/signal_features.py": "only its cache", "analytics/seasonality.py": "the forecasts have seasonal averages of their own", "analytics/balances.py": "the monthly balance has its own card",
    "forecasting/models.py": "the weekly forecasts have their own card"}


@pytest.mark.parametrize("kind", list(P.SOURCES))
def test_no_file_behind_the_numbers_is_forgotten(kind):
    """A new module that a training uses has to go into the list, or into the one above with a reason."""
    def used(name: str) -> set[str]:
        folder, found = name.split("/")[:-1], set()
        for node in ast.walk(ast.parse((P.ROOT / name).read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.level:
                base = [*folder[: len(folder) - node.level + 1], *(node.module or "").split(".")]
                found |= {path for parts in (base, *([*base, a.name] for a in node.names)) if (P.ROOT / (path := "/".join(filter(None, parts)) + ".py")).is_file()}
        return {f for f in found if f.split("/")[0] in {"analytics", "core", "forecasting"}}
    files = set(P.SOURCES[kind])
    assert set().union(*map(used, files)) - files <= set(ELSEWHERE), "decide whether each of these shapes the numbers"


def test_a_card_notices_other_code_and_other_packages(monkeypatch):
    card = P.made_with("weekly", "numpy", "pandas")
    assert P.other_code(card) is None and P.other_packages(card) is None and P.other_code({}) is None and P.other_packages({}) is None
    old = card | {"packages": card["packages"] | {"numpy": "1.0"}, "code_files": card["code_files"] | {"forecasting/features.py": "0" * 12, "forecasting/gone.py": "1" * 12}}
    assert P.other_code(old).startswith("The code has changed since this training, in features.py and gone.py.")
    assert P.other_packages(old).startswith(f"This computer has numpy {card['packages']['numpy']} instead of 1.0.")
