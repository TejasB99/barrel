"""Which code and which packages made a stored model.

Every model card holds both. The model check compares them with what is in use now. So nobody has to
guess why a new training gives other figures.

The fingerprint of a file covers what its code does. Comments, docstrings, line breaks and sentences for
the reader do not count. Otherwise every corrected sentence would look like a new method.
"""

from __future__ import annotations

import ast
import hashlib
import importlib.metadata
from functools import lru_cache
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
_INPUTS = ("core/calendar.py", "core/normals.py", "connectors/weather.py", "forecasting/features.py", "forecasting/targets.py")      # weather.py works out what weather is normal for a model
_MODELS = ("forecasting/models.py", "forecasting/validation.py", "forecasting/train.py", "forecasting/weekly.py")
#: The files that shape the numbers of each kind of model. Files that only store, name or show a result are left out.
SOURCES: dict[str, tuple[str, ...]] = {
    "weekly": (*_INPUTS, *_MODELS),
    "nowcast": (*_INPUTS, *_MODELS, "forecasting/nowcast.py", "forecasting/nowcast_train.py"),
    "forward": (*_INPUTS, "analytics/balances.py", "forecasting/validation.py", "forecasting/weekly.py", "forecasting/forward.py", "forecasting/forward_train.py"),
    "fairvalue": ("core/calendar.py", "core/normals.py", "connectors/weather.py", "analytics/balances.py", "analytics/pricing.py", "analytics/seasonality.py", "analytics/signal_features.py", "analytics/fairvalue.py", "analytics/train_fairvalue.py"),
}


def made_with(kind: str, *packages: str) -> dict[str, Any]:
    """What a card says about its origin: the versions of these packages, and one fingerprint for the code as a whole and for each file."""
    files = {name: fingerprint(ROOT / name) for name in SOURCES[kind]}
    return {"packages": {p: importlib.metadata.version(p) for p in packages}, "code_fingerprint": _short("".join(files.values())), "code_files": files}


def other_code(card: dict[str, Any]) -> str | None:
    """One sentence if the code has changed since the training, else None. A card without fingerprints says nothing."""
    changed = [name.rpartition("/")[2] for name, was in card.get("code_files", {}).items() if not (ROOT / name).exists() or fingerprint(ROOT / name) != was]
    if not changed:
        return None
    return f"The code has changed since this training, in {_listed(changed)}. The stored models still work, but a new training can give other figures."


def other_packages(card: dict[str, Any]) -> str | None:
    """One sentence if a package has another version than at the training, else None."""
    changed = [f"{p} {now or 'missing'} instead of {was}" for p, was in card.get("packages", {}).items() if (now := _installed(p)) != was]
    return f"This computer has {_listed(changed)}. The stored models do not need these packages, but a new training does." if changed else None


def _installed(package: str) -> str | None:
    try:
        return importlib.metadata.version(package)
    except importlib.metadata.PackageNotFoundError:
        return None


def _listed(items: list[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def fingerprint(path: Path) -> str:
    return _fingerprint(path, path.stat().st_mtime_ns)


@lru_cache(maxsize=64)
def _fingerprint(path: Path, changed: int) -> str:
    return _short(_meaning(ast.parse(path.read_text(encoding="utf-8"))))


def _short(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def _meaning(node: Any) -> str:
    """The code as plain text, without what the module docstring leaves out. Empty fields are left out too, because newer versions of Python add some."""
    if isinstance(node, list):
        return "[" + ",".join(filter(None, map(_meaning, node))) + "]"
    if not isinstance(node, ast.AST):
        return repr(node)
    if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
        return ""
    if _is_sentence(node):
        return "text"
    return f"{type(node).__name__}({','.join(f'{name}={_meaning(value)}' for name, value in ast.iter_fields(node) if value is not None and value != [])})"


def _is_sentence(node: ast.AST) -> bool:
    if isinstance(node, ast.JoinedStr):
        return any(map(_is_sentence, node.values))
    return isinstance(node, ast.Constant) and isinstance(node.value, str) and " " in node.value.strip()
