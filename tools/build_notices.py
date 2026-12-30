"""Write THIRD_PARTY_NOTICES.md: whose work BARREL uses, and under which licence.

    ./.venv/Scripts/python.exe -X utf8 tools/build_notices.py            write the file
    ./.venv/Scripts/python.exe -X utf8 tools/build_notices.py --check    say what the file lacks (exit code 1)

Names, versions, licences and texts come from the installed packages, the lock files, the engine's own list and the register
of datasets. Nothing is typed in here. Run it again after a change of a package or of a dataset. It needs the installed
packages (./start.ps1 puts them in place). ``--check`` needs only the files of the repository.

What travels with BARREL needs its licence text beside it: the libraries inside the web page, the fonts and the engine. What a
reader installs with pip or npm brings its own text, so a link is enough.
"""

from __future__ import annotations

import argparse
import importlib.metadata
import importlib.util
import json
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / "THIRD_PARTY_NOTICES.md"
INTERFACE, PYTHON = ROOT / "frontend", ROOT / "requirements.lock.txt"
#: Programs with a list of packages of their own: the generator of the types, and the one that publishes at Cloudflare.
PROGRAMS = sorted(p.parent for p in (ROOT / "tools").rglob("package-lock.json") if "node_modules" not in p.parts)
REGISTER, ENGINE = ROOT / "data" / "reference" / "dataset_registry.json", ROOT / "tools" / "site" / "engine.py"

#: Licences that let BARREL use the work beside code under the MIT licence. Anything else stops the script, so that a person looks at it.
KNOWN = {"MIT", "MIT-CMU", "BSD-2-Clause", "BSD-3-Clause", "0BSD", "ISC", "Apache-2.0", "MPL-2.0", "PSF-2.0", "Python-2.0", "CC0-1.0", "OFL-1.1", "Zlib", "Unlicense"}
#: This one asks for more than its text, so it counts only for the works named here. The page says how BARREL meets it.
SHARED = {"LGPL-2.1-or-later": ("GEOS (inside Shapely)",)}
#: Older packages name their licence in words.
WORDS = {"MIT License": "MIT", "Apache Software License": "Apache-2.0", "Apache Software": "Apache-2.0", "Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0", "BSD 3-Clause License": "BSD-3-Clause", "BSD 3-Clause": "BSD-3-Clause", "2-clause BSD": "BSD-2-Clause"}
LEGAL = re.compile(r"^(licen[cs]es?|copying|notice|ofl)\b", re.I)
RUNS = {".js", ".mjs", ".cjs", ".css", ".woff2"}


@dataclass(frozen=True)
class Work:
    """One library, font or program that somebody else made."""

    name: str
    version: str
    licence: str
    url: str | None
    text: str = ""


# ---------------------------------------------------------------------------
# What the lock files name
# ---------------------------------------------------------------------------
def locked(folder: Path) -> dict[str, dict]:
    """Every npm package of a lock file that is not for one operating system only, by its path below ``folder``."""
    listed = json.loads((folder / "package-lock.json").read_text(encoding="utf-8"))["packages"]
    return {path: entry for path, entry in listed.items() if path and not entry.get("optional")}


def npm_name(path: str) -> str:
    return path.rpartition("node_modules/")[2]


def python_locked() -> dict[str, str]:
    """Name and version of every Python package."""
    lines = (line.partition("#")[0].strip() for line in PYTHON.read_text(encoding="utf-8").splitlines())
    return dict(line.split("==", 1) for line in lines if "==" in line)


def same(name: str) -> str:
    """One spelling for a Python package: ``typing_extensions`` and ``typing-extensions`` are the same."""
    return re.sub(r"[-_.]+", "-", name).lower()


# ---------------------------------------------------------------------------
# What the installed packages say
# ---------------------------------------------------------------------------
def legal_files(folder: Path) -> list[Path]:
    """Licence and notice files of an npm package, also those of code that it took from others."""
    top = sorted(f for f in folder.iterdir() if LEGAL.match(f.name))
    return [f for entry in top for f in (sorted(x for x in entry.rglob("*") if x.is_file()) if entry.is_dir() else [entry])]


def read(files: list[Path]) -> str:
    return "\n\n".join(f.read_text(encoding="utf-8", errors="replace").strip() for f in files)


def in_the_page() -> Iterator[Work]:
    """The npm packages whose code or fonts end up in the built interface. Packages that only describe types do not."""
    seen = set()
    for path, entry in locked(INTERFACE).items():
        folder, name = INTERFACE / path, (npm_name(path), entry["version"])
        if entry.get("dev") or name in seen:
            continue
        seen.add(name)
        if not folder.exists():
            raise SystemExit(f"{npm_name(path)} is not installed. Run npm ci in frontend/ first.")
        if not any(f.suffix in RUNS for f in folder.rglob("*")):
            continue
        about = json.loads((folder / "package.json").read_text(encoding="utf-8"))
        text = read(legal_files(folder))
        if not text:
            raise SystemExit(f"{npm_name(path)} has no licence file. Find its text before you publish the page.")
        yield Work(npm_name(path), entry["version"], about["license"], npm_url(about), text)


def npm_url(about: dict) -> str | None:
    where = about.get("repository") or about.get("homepage")
    where = where.get("url", "") if isinstance(where, dict) else where or ""
    where = re.sub(r"^(git\+|git:)(//)?(ssh://git@)?", lambda m: "https://" if m[1] == "git:" else "", where).removesuffix(".git")
    return f"https://github.com/{where.removeprefix('github:')}" if re.fullmatch(r"(github:)?[\w.-]+/[\w.-]+", where) else where or None


def npm_tools() -> Iterator[Work]:
    """What builds and tests the interface. It stays on the computer that does the work."""
    listed = {(npm_name(path), entry["version"]): entry for folder in (INTERFACE, *PROGRAMS) for path, entry in locked(folder).items() if entry.get("dev") or folder != INTERFACE}
    for (name, version), entry in sorted(listed.items()):
        yield Work(name, version, entry["license"], f"https://www.npmjs.com/package/{name}")


def python_packages() -> Iterator[Work]:
    """What the local server runs on."""
    installed = {same(d.metadata["Name"]): d for d in importlib.metadata.distributions()}
    for name, version in python_locked().items():
        found = installed.get(same(name))
        if found is None or found.version != version:
            raise SystemExit(f"{name} {version} is not installed here. Use BARREL's own Python: ./.venv/Scripts/python.exe")
        yield Work(name, version, python_licence(found), f"https://pypi.org/project/{same(name)}/")


def python_licence(package: importlib.metadata.Distribution) -> str:
    """The licence that a package states. Three generations of packages say it in three ways."""
    about = package.metadata
    if about.get("License-Expression"):
        return about["License-Expression"]
    stated = (about.get("License") or "").strip()
    kinds = [c.rpartition(" :: ")[2] for c in about.get_all("Classifier") or [] if c.startswith("License :: ")]
    for said in (stated, *kinds):
        if (said := WORDS.get(said, said)) in KNOWN:
            return said
    if "BSD License" in kinds:
        return which_bsd(read([Path(str(f.locate())) for f in package.files or [] if ".dist-info" in str(f) and LEGAL.match(f.name)]))
    raise SystemExit(f"{about['Name']} does not state its licence in a way this script knows: {stated[:60] or kinds}")


def which_bsd(text: str) -> str:
    """Some packages say only "BSD". The text of the licence with three clauses has one sentence more."""
    return "BSD-3-Clause" if re.search(r"neither\s+the\s+name|not\s+be\s+used\s+to\s+endorse", text, re.I) else "BSD-2-Clause"


def engine() -> list[Work] | None:
    """Python for the browser and its packages. None while the engine is not part of this copy."""
    if not ENGINE.exists():
        return None
    sys.path.insert(0, str(ENGINE.parent))
    spec = importlib.util.spec_from_file_location("barrel_site_engine", ENGINE)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    if not hasattr(module, "packages"):
        return None
    out = []
    for p in module.packages():
        said = " OR ".join(which_bsd(p["text"]) if part == "BSD" else WORDS.get(part, part) for part in re.split(r" or ", p["licence"]))
        if not p["text"].strip():
            raise SystemExit(f"{p['name']} has no licence text. Find it before you publish the engine.")
        out.append(Work(p["name"], p["version"], said, p["url"] or None, p["text"]))
    return out


def engine_names() -> list[str]:
    """The parts of the engine as its list of versions names them. Needs no download."""
    listed = ENGINE.with_name("pyodide.json")
    pins = json.loads(listed.read_text(encoding="utf-8")) if listed.exists() else {}
    return [*(x["name"] for x in pins.get("without_a_wheel", [])), *pins.get("start", []), *(n for names in pins.get("later", {}).values() for n in names)]


# ---------------------------------------------------------------------------
# The page
# ---------------------------------------------------------------------------
def unknown(works: list[Work]) -> list[str]:
    """Licences that nobody has looked at yet."""
    return [f"{w.name} {w.version}: {w.licence}" for w in works if (set(re.findall(r"[\w.+-]+", w.licence)) - {"AND", "OR", "WITH"} - KNOWN or not w.licence) and w.name not in SHARED.get(w.licence, ())]


def cell(text: str) -> str:
    return " ".join(str(text or "").split()).replace("|", "\\|")


def table(head: list[str], rows: list[list[str]]) -> str:
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(cell(c) for c in row) + " |" for row in rows)])


def works_table(works: list[Work]) -> str:
    return table(["Name", "Version", "Licence"], [[f"[{w.name}]({w.url})" if w.url else w.name, w.version, w.licence] for w in works])


def texts(works: list[Work]) -> str:
    """The licence texts, folded. Works with the same text share one entry."""
    shared: dict[str, list[Work]] = {}
    for w in works:
        shared.setdefault(re.sub(r"\s+", " ", w.text).strip(), []).append(w)
    out = []
    for group in shared.values():
        names = ", ".join(f"{w.name} {w.version}" for w in group)
        fence = "`" * max(3, 1 + max((len(m) for m in re.findall(r"`{3,}", group[0].text)), default=0))
        out.append(f"<details>\n<summary>{names}: {group[0].licence}</summary>\n\n{fence}text\n{group[0].text}\n{fence}\n\n</details>")
    return "\n\n".join(out)


def register() -> tuple[list[dict], list[dict]]:
    """The datasets in use: those that may be passed on, and those that may not."""
    used = [d for d in json.loads(REGISTER.read_text(encoding="utf-8"))["datasets"] if d["status"] in ("in_use", "optional")]
    return [d for d in used if d["commercial_redistribution"] != "restricted"], [d for d in used if d["commercial_redistribution"] == "restricted"]


def data_table(datasets: list[dict]) -> str:
    return table(["Source", "Publisher", "Terms", "Credit"], [[f"[{d['name']}]({d['url']})", d["publisher"], f"{d['licence']} [Terms]({d['licence_url']})" if d.get("licence_url") else d["licence"], d["attribution_text"]] for d in datasets])


def page(page_works: list[Work], server: list[Work], tools: list[Work], browser: list[Work] | None) -> str:
    fonts, libraries = [w for w in page_works if w.licence == "OFL-1.1"], [w for w in page_works if w.licence != "OFL-1.1"]
    free, closed = register()
    out = [
        "# Third-party notices",
        "`tools/build_notices.py` writes this file from the installed packages, the lock files and the register of datasets. Do not edit it by hand.",
        "BARREL's own code and documents are under the [MIT licence](LICENSE). Everything named on this page belongs to others and keeps its own terms.",
        "| Part | Where it is | Licence text |\n|---|---|---|\n"
        "| [Libraries in the web page](#libraries-in-the-web-page) and [fonts](#fonts) | Inside the built interface, so every copy of the page carries them | [Below](#licence-texts) |\n"
        + ("| [Engine in the browser](#engine-in-the-browser) | On the public website | [Below](#licence-texts) |\n" if browser else "") +
        "| [Packages of the local server](#packages-of-the-local-server) | pip installs them on your computer. They are not in this repository | In each package |\n"
        "| [Tools](#tools-for-building-and-testing) | npm installs them on a computer that builds or tests the interface | In each package |\n"
        "| [Data and maps](#data-and-maps) | In `data/`, on the website, or downloaded by your copy | Linked |",
        "## Libraries in the web page", works_table(libraries),
        "## Fonts", works_table(fonts),
    ]
    if browser:
        out += ["## Engine in the browser", "The public website runs BARREL's calculations in the browser of the reader. For that it carries Python and these packages, as the makers of Pyodide built them.", works_table(browser)]
        if shared := [w for w in browser if w.licence in SHARED]:
            out.append(f"{' and '.join(f'[{w.name}]({w.url})' for w in shared)} is under the GNU Lesser General Public License. The website passes it on unchanged, inside a package that stands in a file of its own. "
                       "The link leads to its source code. You may change it and put your own build in its place: `tools/site/pyodide.json` names the package, and `tools/site/engine.py` builds the engine from it.")
    out += [
        "## Packages of the local server", works_table(server),
        "## Tools for building and testing",
        "Rolldown, TypeScript and Lightning CSS also install a program for one operating system, under the licence of the project. The browser tests use Playwright, which `./test.ps1 -Browser` installs.",
        works_table(tools),
        "## Data and maps",
        "The register `data/reference/dataset_registry.json` has a quotation from each licence page and the day on which it was read. `data/geo/manifest.json` names the source of every map file, and `data/reference/redistribution.json` says for every series and file whether BARREL may pass it on.",
        data_table(free),
        "**Facts with a source.** The files in `data/reference` collect facts from public pages, with short quotations. Each quotation has a link to its page and belongs to its publisher.",
        "### Used on your own computer, never passed on",
        "Your copy of BARREL downloads the prices from EIA itself. They are not in this repository and not on the public website. Ask their owners before you pass them on.",
        data_table([d for d in closed if d["raw_source"]]),
        "### Read, but not copied",
        "BARREL holds single facts from these pages, such as a position, a limit or a date, each with its source. It holds no copy of an image or a document.",
        data_table([d for d in closed if not d["raw_source"]]),
        "## Licence texts", texts(page_works + (browser or [])),
    ]
    return "\n\n".join(out) + "\n"


# ---------------------------------------------------------------------------
# Is the file complete?
# ---------------------------------------------------------------------------
def missing(text: str | None = None) -> list[str]:
    """What the lock files and the register name and the page does not. Needs no installed package."""
    if text is None:
        if not FILE.exists():
            return [f"{FILE.name} is missing. Run tools/build_notices.py."]
        text = FILE.read_text(encoding="utf-8")
    rows = {(m[1], m[2]) for m in re.finditer(r"^\| \[?([^\]|]+?)\]?(?:\([^)]*\))? \| ([^|]+?) \|", text, re.M)}
    wanted = [(name, version) for name, version in python_locked().items()]
    wanted += [(npm_name(path), e["version"]) for folder in (INTERFACE, *PROGRAMS) for path, e in locked(folder).items() if not npm_name(path).startswith("@types/") and npm_name(path) != "csstype"]
    out = [f"{name} {version} is not in the notices" for name, version in dict.fromkeys(wanted) if (name, version) not in rows]
    section = {same(name) for name, _ in re.findall(r"^\| \[?([^\]|]+?)\]?(\([^)]*\))? \|", text.partition("## Engine in the browser")[2].partition("\n## ")[0], re.M)}
    out += [f"{name}, a part of the engine, is not in the notices" for name in engine_names() if same(name) not in section]
    out += [f"the dataset \"{d['name']}\" is not in the notices" for group in register() for d in group if f"[{cell(d['name'])}]" not in text]
    return out


def main() -> int:
    p = argparse.ArgumentParser(description="Write THIRD_PARTY_NOTICES.md.")
    p.add_argument("--check", action="store_true", help="only say what the file lacks")
    if p.parse_args().check:
        gaps = missing()
        print("\n".join(gaps) if gaps else f"{FILE.name} names every package and every dataset.")
        return 1 if gaps else 0

    parts = list(in_the_page()), list(python_packages()), list(npm_tools()), engine()
    strange = unknown([w for part in parts if part for w in part])
    if strange:
        raise SystemExit("Nobody has looked at these licences yet. Read them, then add them to KNOWN:\n  " + "\n  ".join(strange))
    text = page(*parts)
    if gaps := missing(text):
        raise SystemExit("The page would not be complete:\n  " + "\n  ".join(gaps))
    FILE.write_text(text, encoding="utf-8", newline="\n")
    print(f"{FILE.name}: {len(parts[0])} libraries and fonts in the page, {len(parts[1])} Python packages, {len(parts[2])} tools, "
          f"{'no engine yet' if parts[3] is None else f'{len(parts[3])} parts of the engine'}, {sum(map(len, register()))} datasets, {len(text) / 1000:.0f} kB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
