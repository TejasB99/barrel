"""Reads the files in .github as GitHub does, for the tests of the workflows. Not a test file by itself.

``evaluate`` works out an expression such as ``${{ !cancelled() && needs.look.outputs.news == 'true' }}``. ``play`` goes through the
jobs of a workflow in their order, decides from the ``if`` of each job whether it runs, and asks the test how it ends. So a test can
see which jobs follow a failure without a computer at GitHub.

The rules come from https://docs.github.com/en/actions/reference/workflows-and-actions/expressions
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS, ACTIONS = ROOT / ".github" / "workflows", ROOT / ".github" / "actions"
TOKEN = re.compile(r"\s*(?:(?P<text>'(?:[^']|'')*')|(?P<number>-?\d+(?:\.\d+)?)|(?P<name>[A-Za-z_][\w-]*)|(?P<sign>&&|\|\||==|!=|[!().,\[\]*]))")
STATUS = re.compile(r"\b(success|failure|cancelled|always)\s*\(")


def load(path: Path) -> dict[str, Any]:
    import yaml

    found = yaml.safe_load(path.read_text(encoding="utf-8"))
    return {("on" if k is True else k): v for k, v in found.items()}             # YAML 1.1 reads the word "on" as "yes"


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------
def truthy(x: Any) -> bool:
    return x not in (None, False, 0, "")


def _number(x: Any) -> float:
    if x is None or x == "":
        return 0.0
    try:
        return float(x)
    except (TypeError, ValueError):
        return float("nan")


def equal(a: Any, b: Any) -> bool:
    """Texts are compared without regard to capitals, and values of two kinds as numbers: nothing equals an empty text."""
    if isinstance(a, str) and isinstance(b, str):
        return a.lower() == b.lower()
    if type(a) is type(b):
        return a == b
    return _number(a) == _number(b)


class _Parser:
    def __init__(self, text: str, context: dict[str, Any], functions: dict[str, Callable]):
        self.tokens = [m.group().strip() for m in TOKEN.finditer(text)]
        left = TOKEN.sub("", text).strip()
        if left:
            raise ValueError(f"cannot read {left!r} in {text!r}")
        self.at, self.context, self.functions = 0, context, functions

    def peek(self) -> str | None:
        return self.tokens[self.at] if self.at < len(self.tokens) else None

    def take(self, wanted: str | None = None) -> str:
        token = self.tokens[self.at]
        if wanted and token != wanted:
            raise ValueError(f"expected {wanted}, found {token}")
        self.at += 1
        return token

    def either(self) -> Any:
        value = self.both()
        while self.peek() == "||":
            self.take()
            other = self.both()
            value = value if truthy(value) else other
        return value

    def both(self) -> Any:
        value = self.compared()
        while self.peek() == "&&":
            self.take()
            other = self.compared()
            value = other if truthy(value) else value
        return value

    def compared(self) -> Any:
        value = self.single()
        while self.peek() in ("==", "!="):
            same = self.take() == "=="
            value = equal(value, self.single()) is same
        return value

    def single(self) -> Any:
        token = self.take()
        if token == "!":
            return not truthy(self.single())
        if token == "(":
            value = self.either()
            self.take(")")
            return value
        if token.startswith("'"):
            return token[1:-1].replace("''", "'")
        if re.fullmatch(r"-?\d+(\.\d+)?", token):
            return float(token)
        if token in ("true", "false", "null"):
            return {"true": True, "false": False, "null": None}[token]
        if self.peek() == "(":
            self.take()
            values = []
            while self.peek() != ")":
                values.append(self.either())
                if self.peek() == ",":
                    self.take()
            self.take()
            return self.functions[token](*values)
        value = self.context[token]                                      # an unknown context is a mistake, an unknown property is nothing
        while self.peek() == ".":
            self.take()
            name = self.take()
            value = value.get(name) if isinstance(value, dict) else None
        return value


def evaluate(text: Any, context: dict[str, Any], functions: dict[str, Callable] | None = None) -> Any:
    """The value of a setting. A text around an expression stays, and a single expression keeps its kind."""
    if not isinstance(text, str):
        return text
    parse = lambda inner: _Parser(inner, context, {"toJSON": json.dumps, "hashFiles": lambda *_: "0", **(functions or {})}).either()
    whole = re.fullmatch(r"\s*\$\{\{(.*)\}\}\s*", text, re.DOTALL)
    if whole and "${{" not in whole[1]:
        return parse(whole[1])
    said = lambda value: "" if value is None else str(value).lower() if isinstance(value, bool) else str(value)
    return re.sub(r"\$\{\{(.*?)\}\}", lambda m: said(parse(m[1])), text, flags=re.DOTALL)


# ---------------------------------------------------------------------------
# A run
# ---------------------------------------------------------------------------
Ends = Callable[[str, dict[str, Any]], "str | tuple[str, dict[str, str]]"]


def play(name: str, ends: Ends, *, inputs: dict[str, Any] | None = None, event: dict[str, Any] | None = None, stopped: bool = False, prefix: str = "") -> dict[str, dict[str, Any]]:
    """Go through a workflow. ``ends`` says how a job that runs ends: its result, or its result and its outputs. ``stopped``: somebody
    cancelled the run. Returns for each job its ``result``, its ``outputs`` and, for a called workflow, its ``inputs``."""
    workflow, done = load(WORKFLOWS / name), {}
    github = {"event_name": "schedule", "event": {}, "workflow": workflow["name"], "ref": "refs/heads/main", **(event or {})}
    for job, spec in workflow["jobs"].items():
        needs = [spec["needs"]] if isinstance(spec.get("needs"), str) else spec.get("needs", [])
        before = _ancestors(workflow, job)
        context = {"needs": {n: {"result": done[n]["result"], "outputs": done[n]["outputs"]} for n in needs}, "inputs": inputs or {}, "github": github, "secrets": {}, "vars": {}}
        failed = any(done[n]["result"] == "failure" for n in before)
        fine = all(done[n]["result"] == "success" for n in needs)
        functions = {"success": lambda fine=fine: fine and not stopped, "failure": lambda failed=failed: failed, "cancelled": lambda: stopped, "always": lambda: True}
        condition = str(spec.get("if", "success()"))
        runs = truthy(evaluate(condition if "${{" in condition else f"${{{{ {condition} }}}}", context, functions))
        if not STATUS.search(condition):
            runs = runs and fine and not stopped                          # GitHub adds success() to a condition that asks for no status
        if not runs:
            done[job] = {"result": "skipped", "outputs": {}}
        elif "uses" in spec:
            given = {k: evaluate(v, context, functions) for k, v in spec.get("with", {}).items()}
            inner = play(spec["uses"].rsplit("/", 1)[1], ends, inputs=given, event=event, stopped=stopped, prefix=f"{prefix}{job}/")
            broken = [j for j in inner.values() if j["result"] not in ("success", "skipped")]
            done[job] = {"result": "failure" if broken else "success", "outputs": broken[0]["outputs"] if broken else {}, "inputs": given}
            done |= {f"{job}/{k}": v for k, v in inner.items()}
        else:
            ended = ends(f"{prefix}{job}", context)
            result, outputs = ended if isinstance(ended, tuple) else (ended, {})
            done[job] = {"result": result, "outputs": outputs}
    return done


def _ancestors(workflow: dict[str, Any], job: str) -> set[str]:
    needs = workflow["jobs"][job].get("needs", [])
    needs = [needs] if isinstance(needs, str) else needs
    return {a for n in needs for a in {n, *_ancestors(workflow, n)}}
