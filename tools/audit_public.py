"""Look for anything that must not be published: in the files that Git would store, in its history and in the finished website.

    python tools/heavy.py -- python tools/audit_public.py          everything that is there
    python tools/audit_public.py --site FOLDER                     another finished site
    python tools/audit_public.py --quick                           only the files that Git would store now

The report answers these questions. Does a key, a password or a token show? Does something private show, such as a name, a folder of
this computer or a note that should have stayed at home? May every data file be passed on, and does a market price hide in one? Does
every library, font and source have its licence? Is anything too large for its host? Do the documents link to pages that exist? Do the
workflows ask for no more rights than they need?

The audit only reads, also from Git. It never prints what it found: it names the file, the line and the kind. Exit code 1 means that
something stops the publication.

Three checks need things that are not public themselves. In GitHub Actions they are missing, and the report says so:

* the values in ``.env``. The audit looks for them in every spelling in which they could slip out;
* ``docs/private/words.txt`` with names that must not show, one on each line. The list stays at home, because it would tell them;
* the full dataset with the market prices, to find a price by its value.
"""

from __future__ import annotations

import argparse
import base64
import getpass
import gzip
import hashlib
import io
import json
import math
import os
import platform
import re
import subprocess
import sys
import tarfile
import zipfile
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import datetime
from functools import cached_property
from pathlib import Path
from urllib.parse import quote, unquote

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "backend")]

INTERFACE, SITE, WORDS = ROOT / "frontend" / "dist", ROOT / "output" / "site", ROOT / "docs" / "private" / "words.txt"
VENV = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
MB = 1024 * 1024
#: GitHub warns above 50 MB for one file and refuses 100. Cloudflare takes 20,000 files of 25 MiB each. GitHub Pages takes 1 GB in all.
GIT_FILE, GIT_ALL, SITE_FILE, SITE_FILES, SITE_ALL = 50 * MB, 1000 * MB, 25 * MB, 20_000, 1000 * MB
SHOWN = 12              # findings of one kind that the report lists. It counts the others

SECRETS, PRIVATE, RIGHTS, LICENCES, SIZES, LINKS, WORKFLOWS = "Secrets", "Private things", "Rights to the data", "Licences", "Sizes", "Links", "Workflows"
TOPICS = (SECRETS, PRIVATE, RIGHTS, LICENCES, SIZES, LINKS, WORKFLOWS)


@dataclass(frozen=True)
class File:
    """One file as a stranger would get it."""

    place: str              # files, history, interface or site
    name: str
    data: bytes

    @cached_property
    def is_text(self) -> bool:
        return b"\0" not in self.data[:8000]

    @cached_property
    def small(self) -> bytes:
        return self.data.lower()

    @cached_property
    def text(self) -> str:
        return self.data.decode("utf-8", errors="replace")

    def line(self, at: int) -> int:
        return self.data.count(b"\n", 0, at) + 1


@dataclass(frozen=True)
class Finding:
    topic: str
    where: str
    what: str
    stops: bool = True      # False: worth a look, but it does not stop the publication


@dataclass
class Report:
    findings: list[Finding] = field(default_factory=list)
    read: list[str] = field(default_factory=list)           # what the audit looked at
    weaker: list[str] = field(default_factory=list)         # checks that could not run in full, and why
    said: dict[str, str] = field(default_factory=dict)      # what a clean topic says about itself

    @property
    def stops(self) -> list[Finding]:
        return [f for f in self.findings if f.stops]

    def text(self) -> str:
        out = [f"Audit before publication, {datetime.now():%d %B %Y, %H:%M}".replace(", 0", ", "), "", "Read:"]
        out += [f"  {line}" for line in self.read] + ["", "Result:"]
        for topic in TOPICS:
            mine = [f for f in self.findings if f.topic == topic]
            bad = sum(f.stops for f in mine)
            out.append(f"  {'STOP' if bad else 'look' if mine else 'ok':5}{topic:20}{f'{bad} to repair' if bad else f'{len(mine)} worth a look' if mine else self.said.get(topic, 'Nothing found')}")
        for title, group in (("Repair these before anything is published", self.stops), ("Worth a look", [f for f in self.findings if not f.stops])):
            if group:
                out += ["", f"{title}:"]
                for (topic, what), same in _grouped(group):
                    out.append(f"  {topic}: {what}")
                    out += [f"      {f.where}" for f in same[:SHOWN]] + ([f"      and {len(same) - SHOWN} more"] if len(same) > SHOWN else [])
        if self.weaker:
            out += ["", "What this audit could not see:"] + [f"  {w}" for w in self.weaker]
        n = len(self.stops)
        return "\n".join([*out, "", f"Do not publish yet. {n} finding{'s stop' if n != 1 else ' stops'} it." if n else "Nothing stops the publication."])


#: Every branch except the one with the built site. That one carries other people's packages, with their authors' addresses. A build
#: searches the finished site itself (``--site`` and tools/site/check_public.py).
PROGRAM_HISTORY = ("--exclude=refs/heads/gh-pages", "--exclude=refs/remotes/*/gh-pages", "--all")


def _grouped(findings: list[Finding]) -> list[tuple[tuple[str, str], list[Finding]]]:
    groups: dict[tuple[str, str], list[Finding]] = defaultdict(list)
    for f in findings:
        groups[(f.topic, f.what)].append(f)
    return sorted(groups.items(), key=lambda g: TOPICS.index(g[0][0]))


# ---------------------------------------------------------------------------
# What a stranger would get
# ---------------------------------------------------------------------------
def git(*args: str, root: Path = ROOT, data: bytes | None = None) -> bytes:
    """Ask Git. It writes nothing, so it does not disturb anybody who works in the same folder."""
    done = subprocess.run(["git", "-C", str(root), *args], input=data, capture_output=True, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
    if done.returncode not in (0, 1) or (done.returncode and args[0] != "check-ignore"):
        raise SystemExit(f"Git could not answer: git {' '.join(args[:2])}\n{done.stderr.decode(errors='replace')[:500]}")
    return done.stdout


def _names(out: bytes) -> list[str]:
    return [n for n in out.decode("utf-8", errors="replace").split("\0") if n]


def stored(root: Path = ROOT) -> list[str]:
    """The files that Git would store now: those that it has, and the new ones that .gitignore lets through."""
    return sorted({n for n in _names(git("ls-files", "-z", "--cached", "--others", "--exclude-standard", root=root)) if (root / n).is_file()})


def kept_against_the_rules(root: Path = ROOT) -> list[str]:
    """Files that Git has although .gitignore names them. A rule does not remove a file that is already there."""
    return _names(git("ls-files", "-z", "--cached", "--ignored", "--exclude-standard", root=root))


def history(root: Path = ROOT, seen: set[str] | None = None) -> Iterator[File]:
    """Every version of every file in the history, once. ``seen`` holds the fingerprints of versions that were read already."""
    listed = [line.partition(" ") for line in git("rev-list", "--objects", *PROGRAM_HISTORY, root=root).decode("utf-8", errors="replace").splitlines()]
    wanted = {sha: name for sha, _, name in listed if name and sha not in (seen or set())}
    if not wanted:
        return
    reader = subprocess.Popen(["git", "-C", str(root), "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        for sha, name in wanted.items():
            reader.stdin.write(f"{sha}\n".encode())
            reader.stdin.flush()
            _, kind, size = reader.stdout.readline().split()
            data = reader.stdout.read(int(size) + 1)[:-1]
            if kind == b"blob":
                yield File("history", name, data)
    finally:
        reader.stdin.close()
        reader.wait()


def fingerprint(data: bytes) -> str:
    """Git's own name for this content."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def folder(place: str, path: Path) -> Iterator[File]:
    for f in sorted(path.rglob("*")):
        if f.is_file():
            yield File(place, f.relative_to(path).as_posix(), f.read_bytes())


def opened(f: File, depth: int = 3) -> Iterator[File]:
    """The file, and what is inside it if it is an archive or compressed."""
    yield f
    if depth == 0:
        return
    head = f.data[:6]
    try:
        if head[:4] == b"PK\x03\x04":
            with zipfile.ZipFile(io.BytesIO(f.data)) as z:
                parts = [(i.filename, z.read(i)) for i in z.infolist() if not i.is_dir()]
        elif head[:2] == b"\x1f\x8b":
            parts = [("content", gzip.decompress(f.data))]
        elif head[:4] == b"\x28\xb5\x2f\xfd":              # zstd: a parcel of the engine in the browser
            sys.path[:0] = [p for p in [str(ROOT / "tools" / "site")] if p not in sys.path]
            import engine

            parts = list(engine.contents(f.data))
        elif f.data[257:262] == b"ustar":
            with tarfile.open(fileobj=io.BytesIO(f.data)) as t:
                parts = [(m.name, t.extractfile(m).read()) for m in t.getmembers() if m.isfile()]
        else:
            return
    except (OSError, EOFError, RuntimeError, zipfile.BadZipFile, tarfile.TarError):
        return                  # it only looks like an archive
    for name, data in parts:
        yield from opened(File(f.place, f"{f.name} > {name}", data), depth - 1)


# ---------------------------------------------------------------------------
# Secrets
# ---------------------------------------------------------------------------
PATTERNS = {what: re.compile(pattern) for what, pattern in {
    "an Amazon key": rb"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b",
    "a GitHub token": rb"\bgh[pousr]_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{40,}",
    "a Google key": rb"\bAIza[0-9A-Za-z_-]{35}",
    "a Slack token": rb"\bxox[abeoprs]-[A-Za-z0-9-]{10,}",
    "a key of a language model": rb"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{24,}",
    "an npm or PyPI token": rb"\bnpm_[A-Za-z0-9]{36}|\bpypi-[A-Za-z0-9_-]{40,}",
    "a payment key": rb"\b[rs]k_live_[A-Za-z0-9]{20,}",
    "a private key": rb"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY",
    "an address that lets anybody post messages": rb"hooks\.slack\.com/services/[A-Za-z0-9/]{20,}|discord(?:app)?\.com/api/webhooks/\d+/[\w-]{20,}",
    "a signed login token": rb"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}",
    "a password in an address": rb"://[^/\s:@\"'<>{}]{1,64}:[^/\s:@\"'<>{}]{3,}@[\w.-]+",
    "a key in an address": rb"(?i)[?&](?:api_?key|access_token|auth_token)=[A-Za-z0-9%._-]{16,}",
    "a value that is called a key, a token or a password": rb"(?i)(?:api[_-]?key|secret|token|passwo?r?d)[\w-]{0,20}[\"']?\s{0,3}[:=]\s{0,3}[\"'](?=[^\"'\s]{0,200}\d)[A-Za-z0-9_./+=-]{16,}[\"']",
}.items()}
#: Every kind of key has a part that is always the same. Finding that part is quick, also in a large file. The pattern then reads only around it.
SIGNS = {what: signs for what, signs in zip(PATTERNS, (
    (b"akia", b"asia"), (b"ghp_", b"gho_", b"ghu_", b"ghs_", b"ghr_", b"github_pat_"), (b"aiza",), (b"xoxa-", b"xoxb-", b"xoxe-", b"xoxo-", b"xoxp-", b"xoxr-", b"xoxs-"), (b"sk-",),
    (b"npm_", b"pypi-"), (b"rk_live_", b"sk_live_"), (b"private key",), (b"hooks.slack.com", b"/api/webhooks/"), (b"eyj",), (b"@",), (b"key=", b"_token="), (b"apikey", b"api_key", b"api-key", b"secret", b"token", b"password", b"passwd")), strict=True)}
AROUND = 260            # bytes before and after such a part. Longer than every pattern needs
TOKEN = re.compile(rb"(?<![A-Za-z0-9+/=_-])[A-Za-z0-9+/_-]{24,}(?![A-Za-z0-9+/_-])")
#: Long random texts that are no secret: fingerprints, pictures and fonts inside a page, the checksums of packages, and the
#: address of a page. Keys in an address have patterns of their own.
HARMLESS_BEFORE = re.compile(rb"(?:base64,[A-Za-z0-9+/=]*|integrity\W{1,6}|https?://[^\s\"'<>)]*)$")
CHECKSUM = re.compile(rb"^sha(?:1|256|384|512)-")
DIGEST = re.compile(rb"^(?:[0-9a-f]{32}|[0-9a-f]{40}|[0-9a-f]{56}|[0-9a-f]{64}|[0-9a-f]{96}|[0-9a-f]{128})$")


def own_secrets(root: Path = ROOT) -> dict[str, list[bytes]]:
    """The keys of this computer in every spelling in which they could slip out. They are compared and never printed."""
    values: dict[str, str] = {}
    for path in root.glob(".env*"):
        if path.is_file() and path.name != ".env.example":
            for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                name, found, value = line.partition("=")
                if found and not line.lstrip().startswith("#"):
                    values[name.strip()] = value.strip().strip("\"'")
    values |= {k: v for k, v in os.environ.items() if re.search(r"KEY|TOKEN|SECRET|PASSWORD", k) and k not in values and not Path(v).exists()}
    return {name: spellings(v) for name, v in values.items() if len(v) >= 12}


def spellings(value: str) -> list[bytes]:
    """As it is, inside base64 at each of the three positions, in hexadecimal, and in an address."""
    raw = value.encode()
    inside = [base64.b64encode(b"\0" * shift + raw)[(8 * shift + 5) // 6: (8 * (shift + len(raw))) // 6] for shift in range(3)]
    return list(dict.fromkeys([raw, *inside, *(i.translate(bytes.maketrans(b"+/", b"-_")) for i in inside), raw.hex().encode(), raw.hex().upper().encode(), quote(value, safe="").encode()]))


def random_looking(token: bytes) -> bool:
    """A key changes between capitals, small letters and digits all the time. A word, a name or a number does not."""
    if DIGEST.match(token) or CHECKSUM.match(token) or not re.search(rb"\d", token) or not re.search(rb"[A-Za-z]", token):
        return False
    kinds = ["d" if 48 <= c <= 57 else "u" if 65 <= c <= 90 else "l" if 97 <= c <= 122 else "-" for c in token]
    changes = sum(a != b and "-" not in (a, b) for a, b in zip(kinds, kinds[1:])) / len(token)
    share = Counter(token)
    entropy = -sum(n / len(token) * math.log2(n / len(token)) for n in share.values())
    names = re.search(rb"[a-z]", token) and re.search(rb"[A-Z]", token)       # wordsWrittenLikeThis change as well, but less often
    return changes > (0.45 if names else 0.3) and entropy > 3.7


def secrets(f: File, own: dict[str, list[bytes]]) -> Iterator[Finding]:
    for name, ways in own.items():
        if any(w in f.data for w in ways) or ways[0].lower() in f.small:
            yield Finding(SECRETS, at(f), f"the real value of {name}, a key of this computer")
    for what, pattern in PATTERNS.items():
        if m := _around(pattern, f, SIGNS[what]):
            yield Finding(SECRETS, at(f, m.start()), what)
    if f.is_text:
        for m in TOKEN.finditer(f.data):
            if random_looking(m[0]) and not HARMLESS_BEFORE.search(f.data[max(0, m.start() - 200): m.start()]):
                yield Finding(SECRETS, at(f, m.start()), "a long random text that could be a key", stops=f.place in ("files", "history") and len(m[0]) < 200)


def places(text: bytes, parts: Iterable[bytes]) -> Iterator[int]:
    """Where any of these parts stands in the text."""
    for part in parts:
        found = text.find(part)
        while found >= 0:
            yield found
            found = text.find(part, found + len(part))


def at(f: File, position: int | None = None) -> str:
    where = {"files": "", "history": "in the history: ", "interface": "built interface: ", "site": "site: "}[f.place] + f.name
    return where if position is None or not f.is_text else f"{where}, line {f.line(position):,}"


# ---------------------------------------------------------------------------
# Private things
# ---------------------------------------------------------------------------
HOME = re.compile(rb"(?i)(?:\b[a-z]:(?:\\{1,4}|/)users(?:\\{1,4}|/)|(?<![\w.])/(?:users|home)/)(?!(?:public|default|somebody|someone|you|me|user|name|username|runner|runneradmin|vscode|web_user|pyodide)\b)[A-Za-z0-9][\w.-]*(?:\\{1,4}|/)")
MAIL = re.compile(rb"[A-Za-z0-9][\w.+-]*@(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}\b")
NO_REPLY = re.compile(rb"(?i)no-?reply|@(?:[\w-]+\.)*(?:example|test|invalid)(?:\.\w+)?$|^git@")
#: Folders and files that hold a person's own things.
AT_HOME = re.compile(r"(^|/)\.env(?!\.example$)(\.|$)|(^|/)data/(raw|work|user|curated)/|(^|/)docs/private/|(^|/)\.git/|\.(pem|pfx|p12|kdbx|pickle|pkl)$")
OWNER = b"TejasB99"      # the name under which the owner publishes, as in LICENSE
COMMON = {"runner", "root", "admin", "administrator", "user", "vscode", "localhost", "workgroup", "runneradmin"}
#: Python and its packages, which the engine brings along as their makers built them. Their texts thank sponsors and show folders in examples.
PACKAGE = re.compile(r"/site-packages/|/python_stdlib\.zip")


class Names:
    """Texts that must not show. A name counts only as a whole word, in capitals or small letters."""

    def __init__(self, texts: Iterable[str], computer: Iterable[str] = ()):
        """``computer`` holds the names and the place of this computer. They are among the texts, and nobody else's work has a reason to hold them."""
        computer = list(computer)
        self.computer = Names(computer) if computer else None
        self.texts = [t.lower().encode() for t in dict.fromkeys([*texts, *computer])]

    def found(self, small: bytes) -> int | None:
        for text in self.texts:
            for place in places(small, (text,)):
                if not small[max(0, place - 1): place].isalnum() and not small[place + len(text): place + len(text) + 1].isalnum():
                    return place
        return None


def _user() -> str:
    try:
        return getpass.getuser()
    except (OSError, KeyError):         # a computer in the cloud can run without a user name
        return ""


def private_words(root: Path = ROOT, words: Path = WORDS) -> Names:
    """Names that only the owner knows, and the names and the place of this computer."""
    listed = [w.strip() for w in words.read_text(encoding="utf-8").splitlines() if w.strip() and not w.startswith("#")] if words.exists() else []
    here = [n for n in (_user(), platform.node(), os.environ.get("USERDOMAIN", "")) if len(n) > 4 and n.lower() not in COMMON]
    parts = root.parent.parts[1:]
    if len(parts) > 1 and (_user() or "root") not in COMMON:
        here += [mark.join(parts).replace(" ", space) for mark in ("/", "\\", "\\\\", "%2F", "%5C") for space in (" ", "%20")]
    return Names(listed, here)


def documents_at_home(names: Iterable[str], root: Path = ROOT) -> Names:
    """Documents of this folder that Git does not store. A public file must not send its reader to them."""
    public = {Path(n).name for n in names}
    notes = [p for p in (*root.glob("*.md"), *(root / "docs").rglob("*.md"), *(root / "docs").rglob("*.csv")) if p.name not in public]
    return Names([*(p.name for p in notes), *(p.stem for p in notes if "_" in p.stem)])


def private(f: File, words: Names, notes: Names) -> Iterator[Finding]:
    by_others = f.place == "site" and PACKAGE.search(f.name) is not None and not (words.computer and words.computer.found(f.small) is not None)
    if AT_HOME.search(f.name):
        yield Finding(PRIVATE, at(f), "a file that holds keys, downloads or somebody's own work")
    if not f.data and f.place == "files" and not f.name.endswith(("__init__.py", "py.typed", ".gitkeep")):
        yield Finding(PRIVATE, at(f), "an empty file. Did somebody make it by mistake?", stops=False)
    if words.found(f.name.lower().encode()) is not None:
        yield Finding(PRIVATE, at(f), "a name or a folder of the owner in the name of the file")
    if (place := words.found(f.small)) is not None:
        yield Finding(PRIVATE, at(f, place), "a name or a folder of the owner" + (", in a package that others wrote" if by_others else ""), stops=not by_others)
    if m := _around(HOME, f, (b"users", b"/home/")):
        yield Finding(PRIVATE, at(f, m.start()), "a home folder" + (", in a package that others wrote" if by_others else ""), stops=not by_others)
    if f.place in ("files", "history") and f.is_text:
        if (place := notes.found(f.small)) is not None:
            yield Finding(PRIVATE, at(f, place), "it points to a document that is not public")
        if not f.name.endswith(("THIRD_PARTY_NOTICES.md", "package-lock.json")) and (m := _around(MAIL, f, (b"@",), but=NO_REPLY)):
            yield Finding(PRIVATE, at(f, m.start()), "a mail address")


def _around(pattern: re.Pattern[bytes], f: File, signs: Iterable[bytes], but: re.Pattern[bytes] | None = None) -> re.Match[bytes] | None:
    """The first match that holds one of the signs."""
    for place in places(f.small, signs):
        for m in pattern.finditer(f.data, max(0, place - AROUND), place + AROUND):
            if m.start() <= place < m.end() and not (but and but.search(m[0])):
                return m
    return None


def commits(root: Path = ROOT, words: Names | None = None, own: dict[str, list[bytes]] | None = None) -> Iterator[Finding]:
    """Who made each commit, and what the message says. Other people may sign with the address that they like."""
    for entry in git("log", *PROGRAM_HISTORY, "--format=%h%x00%an%x00%ae%x00%cn%x00%ce%x00%B%x01", root=root).split(b"\x01"):
        if not entry.strip():
            continue
        short, author, mail, committer, other_mail, message = entry.strip().split(b"\0")
        where = f"commit {short.decode()}"
        if any(name == OWNER and not re.search(rb"(?i)no-?reply", address) for name, address in ((author, mail), (committer, other_mail))):
            yield Finding(PRIVATE, where, "the commit carries a real mail address of the owner. Use the no-reply address of GitHub")
        if words and words.found(b" ".join((author, mail, committer, other_mail, message)).lower()) is not None:
            yield Finding(PRIVATE, where, "a name or a folder of the owner in the message or the signature")
        if any(w in message for ways in (own or {}).values() for w in ways) or any(p.search(message) for p in PATTERNS.values()):
            yield Finding(SECRETS, where, "a key or a token in the message")


# ---------------------------------------------------------------------------
# Rights to the data
# ---------------------------------------------------------------------------
def rights(names: Iterable[str], place: str = "files") -> Iterator[Finding]:
    """Every data file needs a rule in ``redistribution.json`` that lets it out."""
    from barrel.store import edition

    for name in names:
        if not name.startswith("data/") or AT_HOME.search(name):
            continue
        rule, where = edition.rule_for(name.removeprefix("data/")), at(File(place, name, b""))
        if rule is None:
            yield Finding(RIGHTS, where, "nobody has decided whether this may be passed on. Add a rule to data/reference/redistribution.json")
        elif rule.public != edition.YES:
            yield Finding(RIGHTS, where, f"the rule \"{rule.id}\" keeps it at home. {rule.reason}")


#: A sentence that quotes a market price in words: a name of a market and an amount for a barrel or a gallon, in either order.
_MARKET, _MONEY = rb"(?:Brent|WTI|spot|futures?|cracks?|spread|NYMEX|USGC|NYH)", rb"(?:\$\s?-?\d[\d,.]*(?: (?:to|and|or) \$?[\d.]+)?\s?(?:/|a |per )\s?(?:bbl|b\b|barrel|gal\b|gallon)|\b\d+(?:\.\d+)? cents a gallon|\b\d+(?:\.\d+)? ?(?:c/gal|\$/(?:bbl|gal))\b)"
QUOTE = re.compile(rb"(?i)\b" + _MARKET + rb"\b[^.;\n\"]{0,90}?" + _MONEY + rb"(?! (?:less|more|below|above|cheaper)\b)|" + _MONEY + rb"(?! (?:less|more|below|above|cheaper)\b)[^.;\n\"]{0,60}?\b" + _MARKET + rb"\b")
#: Crude often stands without its unit: "Brent reached $" and two or three digits. One digit is a difference between two grades.
BARE = re.compile(rb"(?i)\b(?:Brent|WTI)\b[^.;\n\"]{0,60}?\$\s?\d{2,3}(?:\.\d+)?(?![\d,])")
#: "What if WTI rises $10 a barrel?" is a question, "wrong by 5 c/gal" the miss of a model, and 12.34 the figure that BARREL's tests make up.
SUPPOSED = re.compile(rb"(?i)\b(?:if|rises|falls|moves|(?:wrong|missed|off) by|at least|at most|12\.34)\b")


def quotes(f: File) -> Iterator[Finding]:
    """Texts that name a market price. This works without the dataset, also for rounded prices."""
    if f.is_text and not f.name.endswith(".geojson") and (m := _around(QUOTE, f, (b"brent", b"wti", b"spot", b"future", b"crack", b"spread", b"nymex", b"usgc", b"nyh"), but=SUPPOSED) or _around(BARE, f, (b"brent", b"wti"), but=SUPPOSED)):
        yield Finding(RIGHTS, at(f, m.start()), "a sentence that quotes a market price")


class Prices:
    """The market prices that BARREL may not pass on, and the spreads and cracks between them, to find them by value wherever they hide."""

    DAY = re.compile(r"\b(19[89]\d|20[0-3]\d)-(\d\d)-(\d\d)\b|\b(\d{1,2}) (January|February|March|April|May|June|July|August|September|October|November|December) (19[89]\d|20[0-3]\d)\b")
    MONTHS = {m: i for i, m in enumerate("January February March April May June July August September October November December".split(), 1)}
    NUMBER = re.compile(r"-?\d+\.\d+")
    #: What stands behind a figure that is no price, also as the unit of a record.
    VOLUME = re.compile(r"^\W{0,30}(?:\"unit\"\W{1,5})?(?:MMbbl|kb|b/|bbl/d|barrels|million|billion|%|per ?cent|points|psi|km|miles|degree)", re.I)
    UNIT, MARKET = re.compile(r"\$|c/gal|cents|/bbl|/gal", re.I), re.compile(r"spread|crack|regrade|NYH|USGC|Brent|WTI", re.I)
    #: From dollars a barrel to dollars a barrel, dollars a gallon and cents a gallon.
    UNITS = (1, 1 / 42, 1 / 0.42)
    #: An amount in a text, and for how many trading days an example can come from a real screen.
    AMOUNT, RECENT = re.compile(r"\$\s?(\d{1,3}\.\d{2,3})(?!\d)"), 40
    #: How many prices in a row prove a copy: five with four digits, or eight with three. A large file gives chance more tries, so there
    #: it takes more. A copied price series has hundreds of rows, so it is found all the same.
    FEW, MANY, LARGE = ((4, 5), (3, 8)), ((4, 8), (3, 14)), 5000

    def __init__(self, data: Path):
        import numpy as np
        import pandas as pd

        from barrel.analytics.pricing import PRICES, SPREADS
        from barrel.store import edition

        self.np = np
        now = data / "curated" / (data / "curated" / "CURRENT").read_text(encoding="utf-8").strip()
        series = pd.read_parquet(now / "series.parquet", columns=["key", "kind", "unit"])
        closed = {k: u for k, kind, u in series.itertuples(index=False) if (r := edition.rule_for(edition.series_item(k, kind))) and r.public == edition.NO}
        rows = pd.read_parquet(now / "obs.parquet", columns=["key", "period", "value"], filters=[("key", "in", list(closed))]).dropna()
        rows["day"], rows["key"] = rows["period"].dt.strftime("%Y-%m-%d"), rows["key"].astype(str)
        native = rows.pivot_table(index="day", columns="key", values="value")
        rows["value"] *= rows["key"].map({k: 42.0 if unit == "$/gal" else 1.0 for k, unit in closed.items()})
        #: Dollars a barrel, one row for each day.
        self.prices = rows.pivot_table(index="day", columns="key", values="value").sort_index()
        legs = {s.id: [(PRICES[p].key, weight) for p, weight in s.legs] for s in SPREADS.values()}
        self.spreads = pd.DataFrame({i: sum(w * self.prices[k] for k, w in parts) for i, parts in legs.items() if all(k in self.prices for k, _ in parts)}, index=self.prices.index)
        # A price starts from the figure as EIA prints it, because a rounded copy of 2.345 depends on its last bit.
        lines = [native[k].dropna().to_numpy() * unit for k in native for unit in ((1, 42, 100) if closed[k] == "$/gal" else self.UNITS)]
        lines += [self.spreads[i].dropna().to_numpy() * unit for i in self.spreads for unit in self.UNITS]
        self.known = {rule: np.unique(np.concatenate([self._prints(x, *rule) for x in lines] or [np.array([], "uint64")])) for rule in (*self.FEW, *self.MANY)}
        self.series = len(closed)
        #: The prices of the last weeks as EIA prints them. A comment that needs an example likes to take what its author just saw.
        self.recent = {f"{v:.{3 if closed[k] == '$/gal' else 2}f}" for k in native for v in native[k].tail(self.RECENT).dropna()}

    def _prints(self, values, digits: int, length: int):
        """One number for each ``length`` neighbours, from their first digits. Rows without movement, or of plain figures such as 7, 8, 9, prove nothing and are left out."""
        np = self.np
        values = np.asarray(values, float)
        if len(values) < length:
            return np.array([], "uint64")
        size = np.abs(values)
        ok = np.isfinite(values) & (size > 0)
        power = np.floor(np.log10(np.where(ok, size, 1)))
        first = np.round(np.where(ok, size, 1) / 10.0 ** (power - digits + 1))
        code, plain = np.where(ok, first * 64 + power + 32, 0).astype("uint64"), first % (100 if digits == 4 else 10) == 0
        rows, simple = (np.lib.stride_tricks.sliding_window_view(x, length) for x in (code, plain))
        moving = ((np.diff(np.sort(rows, axis=1), axis=1) != 0).sum(axis=1) >= length - 2) & (rows != 0).all(axis=1) & (simple.sum(axis=1) <= length // 4)
        weights = np.array([pow(1_000_003, i, 2 ** 61) for i in range(length)], "uint64")
        with np.errstate(over="ignore"):
            return (rows[moving] * weights).sum(axis=1, dtype="uint64")

    def copied(self, columns: Iterable[Iterable[float]]) -> bool:
        """Whether one of these rows of figures holds a run of market prices."""
        np = self.np
        columns = [np.asarray(list(c), float) for c in columns]
        for rule in self.MANY if sum(map(len, columns)) > self.LARGE else self.FEW:
            known, found = self.known[rule], [p for c in columns if len(p := self._prints(c, *rule))]
            if found and len(known):
                mine = np.unique(np.concatenate(found))
                if (known[np.minimum(np.searchsorted(known, mine), len(known) - 1)] == mine).any():
                    return True
        return False

    def on(self, day: str) -> list:
        """The size of every price and of every spread on a day, in each unit."""
        return [self.np.abs(self.np.outer(table.loc[day].dropna().to_numpy(float), self.UNITS)).ravel() for table in (self.prices, self.spreads)]

    def dated(self, text: str) -> int | None:
        """Where a price stands beside its own day, or None. It needs four digits, because "2.31" fits too many things. A spread also needs a unit of price and the name of a market near it."""
        days: dict[str, list] = {}
        for m in self.DAY.finditer(text):
            day = f"{m[1]}-{m[2]}-{m[3]}" if m[1] else f"{m[6]}-{self.MONTHS[m[5]]:02d}-{int(m[4]):02d}"
            if day not in self.prices.index:
                continue
            for n in self.NUMBER.finditer(text, max(0, m.start() - 160), m.end() + 160):
                if len(n[0].strip("-").replace(".", "").strip("0")) < 4 or self.VOLUME.match(text[n.end(): n.end() + 60]):
                    continue
                prices, spreads = days[day] if day in days else days.setdefault(day, self.on(day))
                size, room = abs(float(n[0])), 0.5001 * 10 ** -min(len(n[0].partition(".")[2]), 4)
                near = text[max(0, n.start() - 200): n.end() + 200]
                if (abs(prices - size) <= room).any() or (abs(spreads - size) <= room).any() and self.UNIT.search(near) and self.MARKET.search(near):
                    return n.start()
        return None

    def columns(self, f: File) -> Iterator[Iterable[float]]:
        """Every row of figures in a file."""
        np = self.np
        if f.name.endswith(".parquet"):
            import pandas as pd

            table = pd.read_parquet(io.BytesIO(f.data))
            yield from (table[c].to_numpy(float) for c in table.columns if table[c].dtype.kind == "f")
        elif f.name.endswith(".npy"):
            array = np.load(io.BytesIO(f.data), allow_pickle=False)
            if array.dtype.kind == "f" and array.ndim:
                yield from np.moveaxis(array, 0, -1).reshape(-1, array.shape[0])[:4000]
        elif f.is_text and f.name.endswith((".json", ".geojson")):
            try:
                yield from _json_columns(json.loads(f.text))
            except ValueError:
                pass
        elif f.is_text:
            yield [float(n) for n in self.NUMBER.findall(self.DAY.sub("", f.text))]

    def look(self, f: File) -> Iterator[Finding]:
        if f.name.endswith((".geojson", ".bin", ".webp", ".png")):
            return
        if self.copied(self.columns(f)):
            yield Finding(RIGHTS, at(f), "it holds a row of market prices that BARREL may not pass on")
        if f.is_text and (example := next((m for m in self.AMOUNT.finditer(f.text) if m[1] in self.recent), None)):
            yield Finding(RIGHTS, f"{at(f)}, line {f.text.count(chr(10), 0, example.start()) + 1:,}", "an amount that equals a market price of the last weeks. If it is an example, make one up", stops=False)
        # The size of an effect in a model means nothing beside a day, so only chance would find a price there.
        if f.is_text and not f.name.startswith("data/models/") and (found := self.dated(f.text)) is not None:
            yield Finding(RIGHTS, f"{at(f)}, line {f.text.count(chr(10), 0, found) + 1:,}", "a market price beside its own day. Let the program read it from the dataset")


def _json_columns(value) -> Iterator[list[float]]:
    """Lists of numbers, and the same field of the objects in a list."""
    if isinstance(value, dict):
        for v in value.values():
            yield from _json_columns(v)
    elif isinstance(value, list):
        if len(numbers := [float(v) for v in value if isinstance(v, (int, float)) and not isinstance(v, bool)]) > 4:
            yield numbers
        fields: dict[str, list[float]] = defaultdict(list)
        for v in value:
            if isinstance(v, dict):
                for k, x in v.items():
                    if isinstance(x, float):
                        fields[k].append(x)
            yield from _json_columns(v)
        yield from (x for x in fields.values() if len(x) > 4)


# ---------------------------------------------------------------------------
# Licences, sizes, links and workflows
# ---------------------------------------------------------------------------
def licences(names: Iterable[str], site: Path | None = None, root: Path = ROOT) -> Iterator[Finding]:
    import build_notices

    text = (root / "LICENSE").read_text(encoding="utf-8") if (root / "LICENSE").exists() else ""
    if "MIT License" not in text or "BARREL contributors (TejasB99)" not in text:
        yield Finding(LICENCES, "LICENSE", "it must hold the MIT licence and name BARREL contributors (TejasB99)")
    yield from (Finding(LICENCES, build_notices.FILE.name, f"{gap}. Run tools/build_notices.py") for gap in build_notices.missing())
    if site and build_notices.FILE.exists():
        copy = site / "licences.txt"
        if not copy.exists() or copy.read_text(encoding="utf-8").split() != build_notices.FILE.read_text(encoding="utf-8").split():
            yield Finding(LICENCES, "site: licences.txt", "the site needs the present THIRD_PARTY_NOTICES.md under this name, because the licences ask for their text")


def sizes(files: dict[str, int], place: str) -> Iterator[Finding]:
    """Limits of the hosts. ``files`` gives the bytes of each file."""
    most, total = (SITE_FILE, SITE_ALL) if place == "site" else (GIT_FILE, GIT_ALL)
    for name, size in files.items():
        if size > most:
            yield Finding(SIZES, at(File(place, name, b"")), f"{size / MB:.0f} MB in one file. The limit is {most / MB:.0f}")
    if (every := sum(files.values())) > total:
        yield Finding(SIZES, "all files together", f"{every / MB:,.0f} MB. The limit is {total / MB:,.0f}")
    if place == "site" and len(files) > SITE_FILES:
        yield Finding(SIZES, "all files together", f"{len(files):,} files. Cloudflare takes {SITE_FILES:,}")


LINK = re.compile(r"(?<!!)\[(?:[^\]\[]|\[[^\]]*\])*\]\(\s*<?([^)\s>]+)>?[^)]*\)|!\[[^\]]*\]\(([^)\s]+)[^)]*\)|^\[[^\]]+\]:\s*(\S+)|<img[^>]+src=\"([^\"]+)\"", re.M)


def anchors(text: str) -> set[str]:
    """The names that GitHub gives to the headings of a page."""
    out: Counter[str] = Counter()
    names = set()
    for m in re.finditer(r"^#{1,6}\s+(.+?)\s*#*$", re.sub(r"^```.*?^```", "", text, flags=re.M | re.S), re.M):
        title = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", m[1]).replace("`", "")
        name = re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
        names.add(f"{name}-{out[name]}" if out[name] else name)
        out[name] += 1
    return names


def links(names: Iterable[str], root: Path = ROOT) -> Iterator[Finding]:
    """Every link in a public document must lead to a public file, and to a heading that exists."""
    public = set(names)
    folders = {p.as_posix() for n in public for p in Path(n).parents}
    pages: dict[str, set[str]] = {}
    for name in sorted(n for n in public if n.endswith(".md")):
        text = (root / name).read_text(encoding="utf-8")
        for m in LINK.finditer(re.sub(r"^```.*?^```", lambda b: "\n" * b[0].count("\n"), text, flags=re.M | re.S)):
            target = next(g for g in m.groups() if g)
            if re.match(r"[a-z][a-z0-9+.-]*:|//", target, re.I):
                continue
            path, _, heading = target.partition("#")
            goal = os.path.normpath((Path(name).parent / unquote(path)).as_posix()).replace("\\", "/") if path else name
            where = f"{name}, line {text.count(chr(10), 0, m.start()) + 1}"
            if goal not in public and goal.rstrip("/") not in folders:
                yield Finding(LINKS, where, "the link leads to a file that is not public or not there", stops=not goal.startswith(".."))
            elif heading and goal.endswith(".md"):
                if goal not in pages:
                    pages[goal] = anchors((root / goal).read_text(encoding="utf-8"))
                if unquote(heading).lower() not in pages[goal]:
                    yield Finding(LINKS, where, "the link names a heading that is not there", stops=False)


def workflows(names: Iterable[str], root: Path = ROOT) -> Iterator[Finding]:
    """Rules of chapter 5: foreign code is pinned, rights are small, and code of a stranger never meets a secret."""
    for name in sorted(n for n in names if re.fullmatch(r"\.github/(workflows|actions)/.*\.ya?ml", n)):
        text = (root / name).read_text(encoding="utf-8")
        for i, line in enumerate(text.splitlines(), 1):
            used = re.match(r"\s*(?:-\s*)?uses:\s*[\"']?([^\s\"'#]+)", line)
            if used and not used[1].startswith("./") and not re.search(r"@[0-9a-f]{40}$", used[1]):
                yield Finding(WORKFLOWS, f"{name}, line {i}", "a foreign action without the full commit hash")
            if re.match(r"\s*pull_request_target\s*:", line):
                yield Finding(WORKFLOWS, f"{name}, line {i}", "pull_request_target gives secrets to code of a stranger")
            if re.match(r"\s*permissions:\s*write-all", line):
                yield Finding(WORKFLOWS, f"{name}, line {i}", "the workflow asks for every right")
        if "/workflows/" in name and not re.search(r"^permissions:", text, re.M):
            yield Finding(WORKFLOWS, name, "the workflow does not say which rights it needs. Start with permissions: contents: read")


# ---------------------------------------------------------------------------
# All of it
# ---------------------------------------------------------------------------
def audit(site: Path | None = SITE, *, quick: bool = False) -> Report:
    """Read everything once and collect what must not be published. ``site`` may be missing."""
    report, names, own, words = Report(), stored(), own_secrets(), private_words()
    notes, seen, size = documents_at_home(names), set(), {}
    try:
        prices = Prices(ROOT / "data")
    except (OSError, ImportError):
        prices = None
        report.weaker.append("The full dataset is not here, so market prices were not looked for by value.")
    if not own:
        report.weaker.append("There is no .env, so only the usual signs of keys were looked for.")
    if not WORDS.exists():
        report.weaker.append(f"There is no {WORDS.relative_to(ROOT).as_posix()}, so only the names of this computer, home folders and mail addresses were looked for.")

    def check(files: Iterable[File], sold: bool) -> int:
        n = 0
        for whole in files:
            n += 1
            for f in opened(whole):
                report.findings += [*secrets(f, own), *private(f, words, notes)]
                if sold and not (f.name.startswith("data/") and rights_are_open(f.name) is False):
                    report.findings += [*quotes(f), *(prices.look(f) if prices else ())]
        return n

    def present() -> Iterator[File]:
        for name in list(names):
            try:
                data = (ROOT / name).read_bytes()
            except FileNotFoundError:           # somebody took it away while the audit was running
                names.remove(name)
                continue
            seen.add(fingerprint(data))
            size[name] = len(data)
            yield File("files", name, data)

    check(present(), sold=True)
    report.read.append(f"{len(names):,} files that Git would store, {sum(size.values()) / MB:,.0f} MB")
    kept = kept_against_the_rules()
    report.findings += [Finding(PRIVATE, n, "Git still stores it, although .gitignore keeps it at home. Take it out of Git: git rm --cached") for n in kept]
    report.findings += [*rights(n for n in names if n not in kept), *sizes(size, "files"), *links(names), *workflows(names)]
    if _setting("user.name") == OWNER and not re.search(rb"(?i)no-?reply", _setting("user.email")):
        report.findings.append(Finding(PRIVATE, "the settings of Git", "the next commit would carry a real mail address of the owner"))
    pictures = [n for n in names if n.startswith("docs/screenshots/")]
    report.said = {
        SECRETS: f"None. {len(own)} real key{'s' if len(own) != 1 else ''} and {len(PATTERNS)} kinds of keys were looked for",
        PRIVATE: "None",
        RIGHTS: f"Every data file has a rule that lets it out{f'. {prices.series} closed price series were looked for by value' if prices else ''}",
        LICENCES: "Every library, font and dataset is in the notices",
        LINKS: "Every link leads to a public page",
        WORKFLOWS: "Foreign actions are pinned, rights are small" if any(n.startswith(".github/workflows/") for n in names) else "There are none yet",
    }
    if not quick:
        if git("rev-list", *PROGRAM_HISTORY, "--max-count=1").strip():
            n = check(history(seen=seen), sold=True)
            past = {name.strip() for name in _names(git("log", *PROGRAM_HISTORY, "-m", "--name-only", "--format=", "-z"))} - {""}
            closed = set(_names(git("check-ignore", "-z", "--no-index", "--stdin", data="\0".join(sorted(past)).encode())))
            report.findings += [*commits(words=words, own=own), *rights(sorted(past - set(names) - closed), "history"),
                                *(Finding(PRIVATE, f"in the history: {c}", "a file that .gitignore keeps at home. A public history must not have it, so start a new one") for c in sorted(closed))]
            made = int(git("rev-list", *PROGRAM_HISTORY, "--count"))
            report.read.append(f"the history: {made:,} commit{'s' if made != 1 else ''}, {n:,} older versions of files")
        if INTERFACE.exists():
            report.read.append(f"the built interface: {check(folder('interface', INTERFACE), sold=False):,} files")
        if site and site.exists():
            site_sizes = {f.relative_to(site).as_posix(): f.stat().st_size for f in site.rglob("*") if f.is_file()}
            report.read.append(f"the site in {_short(site)}: {check(folder('site', site), sold=False):,} files, {sum(site_sizes.values()) / MB:,.0f} MB")
            report.findings += [*sizes(site_sizes, "site"), *closed_figures(site)]
        elif site:
            report.weaker.append(f"There is no finished site in {_short(site)}. Build it with tools/site/build_site.py and run the audit again.")
    report.findings += licences(names, site if not quick and site and site.exists() else None)
    report.said[SIZES] = f"Largest file {max(size.values(), default=0) / MB:.1f} MB"
    if pictures:
        report.weaker.append(f"A program cannot read a price in a picture. Look at the {len(pictures)} pictures in docs/screenshots yourself.")
    report.findings = list(dict.fromkeys(report.findings))
    return report


def rights_are_open(name: str) -> bool | None:
    """Whether the rule of a data file lets it out. A file that must stay at home anyway needs no second finding."""
    from barrel.store import edition

    rule = edition.rule_for(name.partition(" > ")[0].removeprefix("data/"))
    return None if rule is None else rule.public == edition.YES


def closed_figures(site: Path) -> list[Finding]:
    """The search of the public data part, which knows how the site stores its answers."""
    path = ROOT / "tools" / "site" / "check_public.py"
    if not path.exists():
        return [Finding(RIGHTS, "site", "tools/site/check_public.py is missing, so nobody looked for closed figures in the site")]
    sys.path.insert(0, str(path.parent))
    import check_public

    return [Finding(RIGHTS, "site", problem) for problem in check_public.check(site)]


def _short(path: Path) -> str:
    """The place inside the project, so that a copied report names no folder of this computer."""
    return path.resolve().relative_to(ROOT).as_posix() if path.resolve().is_relative_to(ROOT) else path.name


def _setting(name: str) -> bytes:
    """A setting of Git, or nothing. Git answers with an error code if there is none."""
    return subprocess.run(["git", "-C", str(ROOT), "config", "--get", name], capture_output=True).stdout.strip()


def main() -> int:
    p = argparse.ArgumentParser(description="Look for anything that must not be published.")
    p.add_argument("--site", type=Path, default=SITE, help="the finished site (default: output/site)")
    p.add_argument("--quick", action="store_true", help="only the files that Git would store now")
    args = p.parse_args()
    try:
        import pandas  # noqa: F401
    except ImportError:                                     # BARREL's own Python has it
        if VENV.exists() and Path(sys.executable) != VENV:
            return subprocess.call([str(VENV), "-X", "utf8", str(Path(__file__).resolve()), *sys.argv[1:]])
    report = audit(args.site, quick=args.quick)
    print(report.text())
    return 1 if report.stops else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
