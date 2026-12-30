"""The stored states of the public site: what was published, from which data, and how the checks came out.

Each state is one release on GitHub. Its tag is the moment it was made, such as ``site-20261230T155001Z``, and it has three files:

    release.json    what it holds: the dataset, its newest week and month, the checks, and the fingerprint of the other two files
    data.tar.gz     the public data, without the folders that Git holds anyway
    site.tar.gz     the finished site

The newest release is what the site shows. A refresh starts from its data, a run without news publishes its site once more with
a new date, and the owner can go back to an older one. A release is never changed after it was made. The five newest datasets
stay, and older ones go.

This module needs only Python itself and the program ``gh``, which every computer of GitHub has. For tests, and for a trial on a
laptop, a folder can stand in for GitHub: ``FolderStore`` instead of ``GitHubStore``.
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import json
import re
import shutil
import subprocess
import tarfile
import time
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol

TAG = re.compile(r"site-\d{8}T\d{6}Z")
KEEP = 5                                    # datasets
ABOUT, DATA, SITE = "release.json", "data.tar.gz", "site.tar.gz"
BRANCH = "main"
BATCH = 8_000_000                           # bytes in one commit that goes through GitHub's interface
READ_TRIES = (0, 5, 20)                     # seconds before each try to read from GitHub


class Damaged(RuntimeError):
    """A stored file is missing, or it is not the file that was stored."""


class Superseded(RuntimeError):
    """The moment for this run has passed: another run was faster, or the next report is already out. Nothing is broken, and nothing goes out."""


@dataclass(frozen=True)
class Release:
    """What ``release.json`` says."""

    tag: str
    follows: str | None                     # the release that this one started from
    dataset: str                            # version of the public dataset
    refreshed_at: str                       # when the figures came in
    base: str                               # the folder of the address: "/" or "/barrel/"
    covers: dict[str, str]                  # "week" and "month": the last day of the newest one
    figures: dict[str, dict[str, str]]      # for each group of figures in EIA's petroleum file: how far they reach, and their fingerprint
    marks: dict[str, dict[str, str | None]]     # what EIA's server said about each file, so that a later look can ask "is it still this one?"
    series_map: str                         # fingerprint of the list of series
    models: dict[str, str]                  # version of each trained model
    estimate: dict[str, str] | None         # the last estimate in the ledger: "week", "release_at", "weather_to"
    ledger: str | None                      # fingerprint of the ledger
    news: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    checks: list[dict[str, Any]] = field(default_factory=list)
    files: dict[str, dict[str, Any]] = field(default_factory=dict)      # name -> sha256 and bytes
    commit: str | None = None               # the program that built the site
    program: str = ""                       # its fingerprint without the records, see program_mark() in update.py
    run: str | None = None                  # address of the run

    def text(self) -> str:
        return json.dumps(asdict(self), indent=1, ensure_ascii=False)

    @classmethod
    def read(cls, text: str) -> Release:
        try:
            found = json.loads(text)
            return cls(**{f.name: found[f.name] for f in fields(cls) if f.name in found})
        except (ValueError, TypeError) as e:
            raise Damaged(f"{ABOUT} cannot be read: {e}") from None


def new_tag(now: datetime) -> str:
    return now.astimezone(timezone.utc).strftime("site-%Y%m%dT%H%M%SZ")


# ---------------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------------
def fingerprint(path: Path) -> dict[str, Any]:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return {"sha256": digest.hexdigest(), "bytes": path.stat().st_size}


def pack(folder: Path, out: Path, parts: Iterable[str] = (".",)) -> dict[str, Any]:
    """Put the files below ``parts`` of a folder into one archive. The same files always give the same bytes. Returns the fingerprint."""
    files = sorted({f for part in parts for f in ((folder / part).rglob("*") if (folder / part).is_dir() else [folder / part]) if f.is_file()})
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, compresslevel=5, mtime=0) as packed, tarfile.open(fileobj=packed, mode="w") as archive:
        for f in files:
            entry = tarfile.TarInfo(f.relative_to(folder).as_posix())
            entry.size, entry.mode = f.stat().st_size, 0o644
            with f.open("rb") as content:
                archive.addfile(entry, content)
    return fingerprint(out)


def unpack(archive: Path, folder: Path) -> None:
    """Replace ``folder`` with the files of an archive. If the archive turns out to be damaged, the folder stays as it was."""
    draft = folder.with_name(f".{folder.name}-draft")
    shutil.rmtree(draft, ignore_errors=True)
    draft.mkdir(parents=True)
    try:
        with tarfile.open(archive, "r:gz") as files:
            files.extractall(draft, filter="data")
    except (tarfile.TarError, EOFError, OSError) as e:
        shutil.rmtree(draft, ignore_errors=True)
        raise Damaged(f"{archive.name} cannot be unpacked: {e}") from None
    shutil.rmtree(folder, ignore_errors=True)
    draft.replace(folder)


def check(folder: Path, release: Release, names: Iterable[str]) -> None:
    """Compare files with the fingerprints in ``release.json``."""
    for name in names:
        path, stated = folder / name, release.files.get(name)
        if stated is None or not path.is_file():
            raise Damaged(f"{release.tag} has no {name}.")
        if fingerprint(path) != stated:
            raise Damaged(f"{name} of {release.tag} is not the file that was stored: its fingerprint is another one.")


# ---------------------------------------------------------------------------
# Where the releases are
# ---------------------------------------------------------------------------
class Store(Protocol):
    def tags(self) -> list[str]:
        """Finished releases, the newest first."""

    def take(self, tag: str, name: str, folder: Path) -> Path:
        """Copy one file of a release into a folder."""

    def put(self, tag: str, title: str, notes: str, files: list[Path]) -> None:
        """Make a release. Nobody sees it before its last file is there."""

    def drop(self, tag: str) -> None: ...

    def held(self, folder: str) -> dict[str, str]:
        """The files of one folder on the main branch: name and Git's own fingerprint."""

    def commit(self, title: str, files: dict[str, bytes], parent: str | None = None) -> str:
        """Add one commit to the main branch. Raises ``Moved`` if ``parent`` is no longer its newest commit."""

    def head(self) -> str: ...


class Moved(RuntimeError):
    """Somebody else added a commit in the meantime."""


class Refused(RuntimeError):
    """GitHub did not do what it was asked."""


class GitHubStore:
    """Releases and commits of one repository, through the program ``gh``. It reads its key from the variable GH_TOKEN."""

    def __init__(self, repository: str, run: Callable[..., subprocess.CompletedProcess] = subprocess.run, sleep: Callable[[float], None] = time.sleep):
        self.repository, self._run, self._sleep = repository, run, sleep

    def _gh(self, *arguments: str, tries: tuple[float, ...] = (0,), stdin: str | None = None) -> str:
        """What ``gh`` prints. A request that only reads may be repeated, because a dropped connection often passes."""
        for i, wait in enumerate(tries, 1):
            self._sleep(wait) if wait else None
            done = self._run(["gh", *arguments], input=stdin, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if done.returncode == 0:
                return done.stdout
            words = (done.stderr or done.stdout).strip()
            if i == len(tries) or "HTTP 404" in words:
                break
        raise Refused(f"gh {' '.join(arguments[:2])}: {words[:400] or f'exit code {done.returncode}'}")

    def api(self, path: str) -> Any:
        """The answer of GitHub's REST interface to a question about this repository."""
        return json.loads(self._gh("api", f"repos/{self.repository}{path}", tries=READ_TRIES))

    def send(self, method: str, path: str, body: dict[str, Any]) -> Any:
        """Change something in this repository through the REST interface."""
        return json.loads(self._gh("api", "--method", method, f"repos/{self.repository}{path}", "--input", "-", stdin=json.dumps(body)) or "null")

    # -- releases ------------------------------------------------------------
    def _listed(self) -> list[dict[str, Any]]:
        rows = json.loads(self._gh("release", "list", "--repo", self.repository, "--limit", "100", "--json", "tagName,isDraft", tries=READ_TRIES))
        return [r for r in rows if TAG.fullmatch(r["tagName"])]

    def tags(self) -> list[str]:
        return sorted((r["tagName"] for r in self._listed() if not r["isDraft"]), reverse=True)

    def take(self, tag: str, name: str, folder: Path) -> Path:
        folder.mkdir(parents=True, exist_ok=True)
        self._gh("release", "download", tag, "--repo", self.repository, "--pattern", name, "--dir", str(folder), "--clobber", tries=READ_TRIES)
        return folder / name

    def put(self, tag: str, title: str, notes: str, files: list[Path]) -> None:
        # ``gh`` makes a draft, adds the files and publishes it at the end. A run that stopped half-way leaves the draft, so drafts go first.
        for left in (r["tagName"] for r in self._listed() if r["isDraft"]):
            self.drop(left)
        self._gh("release", "create", tag, "--repo", self.repository, "--title", title, "--notes-file", "-", "--latest=false", *map(str, files), stdin=notes)

    def drop(self, tag: str) -> None:
        self._gh("release", "delete", tag, "--repo", self.repository, "--yes", "--cleanup-tag")

    # -- commits -------------------------------------------------------------
    def head(self, branch: str = BRANCH) -> str:
        return self.api(f"/git/ref/heads/{branch}")["object"]["sha"]

    def held(self, folder: str) -> dict[str, str]:
        try:
            return {f["name"]: f["sha"] for f in self.api(f"/contents/{folder}?ref={BRANCH}") if f["type"] == "file"}
        except Refused as e:
            if "HTTP 404" in str(e):
                return {}
            raise

    def commit(self, title: str, files: dict[str, bytes], parent: str | None = None, *, branch: str = BRANCH, gone: Iterable[str] = ()) -> str:
        """GitHub signs such a commit itself and puts its own time on it, so the date does not come from us. ``gone`` are files to remove."""
        question = {
            "query": "mutation ($input: CreateCommitOnBranchInput!) { createCommitOnBranch(input: $input) { commit { oid } } }",
            "variables": {"input": {
                "branch": {"repositoryNameWithOwner": self.repository, "branchName": branch}, "message": {"headline": title}, "expectedHeadOid": parent or self.head(branch),
                "fileChanges": {"additions": [{"path": path, "contents": base64.b64encode(data).decode("ascii")} for path, data in sorted(files.items())], "deletions": [{"path": path} for path in sorted(gone)]}}},
        }
        try:
            answer = json.loads(self._gh("api", "graphql", "--input", "-", stdin=json.dumps(question)))
        except Refused as e:
            if "Expected branch to point to" in str(e):
                raise Moved(str(e)) from None
            raise
        return answer["data"]["createCommitOnBranch"]["commit"]["oid"]

    def propose(self, branch: str, title: str, text: str, files: dict[str, bytes], gone: Iterable[str]) -> str:
        """Put changes on a new branch and open a pull request. Returns its address. Many files go in several commits, because one request must not grow too large."""
        parent = self.head()
        self.send("POST", "/git/refs", {"ref": f"refs/heads/{branch}", "sha": parent})
        batch: dict[str, bytes] = {}
        for path in [*sorted(files), None]:
            if batch and (path is None or sum(map(len, batch.values())) + len(files[path]) > BATCH):
                parent = self.commit(title, batch, parent, branch=branch)
                batch = {}
            if path is not None:
                batch[path] = files[path]
        if gone := sorted(gone):
            self.commit(f"{title}: remove what they replace", {}, parent, branch=branch, gone=gone)
        return self.send("POST", "/pulls", {"title": title, "head": branch, "base": BRANCH, "body": text})["html_url"]


class FolderStore:
    """The same in a folder on this computer: ``releases/<tag>/`` and ``main/``, which stands for the main branch."""

    def __init__(self, root: Path):
        self.root, self.main = root, root / "main"

    def tags(self) -> list[str]:
        return sorted((p.name for p in (self.root / "releases").glob("site-*") if TAG.fullmatch(p.name)), reverse=True)

    def take(self, tag: str, name: str, folder: Path) -> Path:
        source = self.root / "releases" / tag / name
        if not source.is_file():
            raise Refused(f"{tag} has no {name}.")
        folder.mkdir(parents=True, exist_ok=True)
        return Path(shutil.copy2(source, folder / name))

    def put(self, tag: str, title: str, notes: str, files: list[Path]) -> None:
        draft = self.root / "releases" / f".{tag}"
        draft.mkdir(parents=True)
        for f in files:
            shutil.copy2(f, draft / f.name)
        (draft / "notes.md").write_text(f"# {title}\n\n{notes}", encoding="utf-8")
        draft.replace(draft.with_name(tag))

    def drop(self, tag: str) -> None:
        shutil.rmtree(self.root / "releases" / tag)

    def head(self) -> str:
        return hashlib.sha1(repr(sorted((p.relative_to(self.main).as_posix(), git_fingerprint(p.read_bytes())) for p in self.main.rglob("*") if p.is_file())).encode()).hexdigest()

    def held(self, folder: str) -> dict[str, str]:
        return {p.name: git_fingerprint(p.read_bytes()) for p in (self.main / folder).glob("*") if p.is_file()}

    def commit(self, title: str, files: dict[str, bytes], parent: str | None = None) -> str:
        if parent is not None and parent != self.head():
            raise Moved("Expected branch to point to another commit.")
        for path, data in files.items():
            target = self.main / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        with (self.root / "commits.txt").open("a", encoding="utf-8", newline="\n") as f:
            f.write(f"{title}: {', '.join(sorted(files))}\n")
        return self.head()


def git_fingerprint(data: bytes) -> str:
    """How Git names a file with these bytes."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


# ---------------------------------------------------------------------------
# Reading and making releases
# ---------------------------------------------------------------------------
def describe(store: Store, tag: str, folder: Path) -> Release:
    release = Release.read(store.take(tag, ABOUT, folder).read_text(encoding="utf-8"))
    if release.tag != tag:
        raise Damaged(f"{ABOUT} of {tag} belongs to {release.tag}.")
    return release


def newest(store: Store, folder: Path) -> Release | None:
    """The release that the site shows. None before the first one."""
    tags = store.tags()
    return describe(store, tags[0], folder) if tags else None


def readable(store: Store, folder: Path) -> Release | None:
    """The newest release whose description can be read. If the very newest one is damaged, the look at EIA compares with the one before, and the refresh that follows repairs the store."""
    for tag in store.tags()[:KEEP]:
        try:
            return describe(store, tag, folder)
        except (Damaged, Refused) as e:
            print(f"{tag} was passed over: {e}")
    return None


def last_good(store: Store, folder: Path, name: str = DATA) -> tuple[Release, Path, list[str]] | None:
    """The newest release whose file ``name`` is whole, the file, and a sentence for each damaged one that was passed over.

    None if nothing was ever released. Raises ``Damaged`` if there are releases and none of them is whole.
    """
    problems: list[str] = []
    for tag in store.tags()[:KEEP]:
        try:
            release = describe(store, tag, folder)
            path = store.take(tag, name, folder)
            check(folder, release, [name])
            return release, path, problems
        except (Damaged, Refused) as e:
            problems.append(f"{tag} was passed over: {e}")
    if problems:
        raise Damaged("None of the stored releases is whole. " + " ".join(problems))
    return None


def prune(store: Store, folder: Path) -> list[str]:
    """Drop old releases. The newest few stay, and so does the newest one of each of the last few datasets."""
    keep, datasets = KEEP, []
    dropped: list[str] = []
    for n, tag in enumerate(store.tags()):
        try:
            dataset = describe(store, tag, folder).dataset
        except (Damaged, Refused):
            dataset = tag                                   # it cannot be read, so it counts as one of its own until it is old
        if n < keep or (dataset not in datasets and len(datasets) < keep):
            datasets += [dataset] if dataset not in datasets else []
            continue
        store.drop(tag)
        dropped.append(tag)
    return dropped
