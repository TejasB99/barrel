"""Compile Python sources for the engine. This runs inside Pyodide, because only the same Python writes code that it can load.

``engine_compile.mjs`` starts it in Node. The folder ``/work`` holds ``jobs.json``: a list of ``{"take": a zip file, "give": the
name of the result, "texts": which files keep their descriptions, as a regular expression}``. The result is one file: the length of a list, the list of names
and sizes as JSON, and the contents one after the other. ``tools/site/engine.py`` packs it.

A browser that had to compile 1,300 files on each visit would keep the reader waiting for several seconds.
"""

import ast
import importlib.util
import json
import marshal
import re
import zipfile
from pathlib import Path

#: Says that the code is current without a look at the source, which is not there.
HEAD = importlib.util.MAGIC_NUMBER + (1).to_bytes(4, "little") + bytes(8)
WITH_TEXT = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)


def without_descriptions(tree):
    """The same program without the texts that only ``help()`` shows. In pandas they are a third of the code."""
    for node in ast.walk(tree):
        if isinstance(node, WITH_TEXT) and node.body and isinstance(first := node.body[0], ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
            node.body = node.body[1:] or [ast.copy_location(ast.Pass(), first)]
    return tree


def compiled(name, source, texts):
    return HEAD + marshal.dumps(compile(source if re.search(texts, name) else without_descriptions(ast.parse(source)), name, "exec", dont_inherit=True, optimize=0))


def run(job):
    names, parts = [], []
    with zipfile.ZipFile(f"/work/{job['take']}") as z:
        for info in z.infolist():
            name, data = info.filename, z.read(info)
            if name.endswith(".py"):
                name, data = f"{name}c", compiled(name, data, job["texts"])
            names.append([name, len(data)])
            parts.append(data)
    head = json.dumps(names, separators=(",", ":")).encode()
    Path(f"/work/{job['give']}").write_bytes(b"".join([len(head).to_bytes(4, "little"), head, *parts]))


for each in json.loads(Path("/work/jobs.json").read_text()):
    run(each)
