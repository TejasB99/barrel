"""Raw file cache.

Files are stored exactly as downloaded, with a manifest that records where and
when each one came from. Downloads are conditional (ETag / Last-Modified), so a
refresh costs almost nothing when a source has not changed. A failed download
never replaces a good file: the previous copy stays in place and is reported as
stale.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import tempfile
import threading
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Iterator

from ..config import Settings, get_settings

if TYPE_CHECKING:
    import httpx      # 100 modules. Only a download needs them, so the functions below load them.

log = logging.getLogger("barrel.raw")

RETRY_WAITS = (2, 5)   # seconds before the second and third try


class SourceUnavailable(RuntimeError):
    """The source could not be reached and no cached copy exists."""


class NotPublished(SourceUnavailable):
    """The source answered that it does not have this file yet. That is no failure. A ``check`` may raise it too."""


@dataclass
class RawFile:
    source: str
    name: str
    url: str                       # never contains credentials
    path: Path
    sha256: str
    bytes: int
    retrieved_at: str              # when these exact bytes were first downloaded
    checked_at: str                # last time the source confirmed or replaced them
    etag: str | None = None
    last_modified: str | None = None
    stale: bool = False            # True when the latest refresh failed and this is an older copy
    error: str | None = None
    changed: bool = False          # True when this fetch brought new bytes


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def replace_when_free(src: str | Path, dst: str | Path, wait: float = 5.0) -> None:
    """Move ``src`` onto ``dst``.

    Windows refuses while another program has either one open: the running app reading
    a file, or a virus scanner checking it. Those reads are short, so try again for a
    few seconds before giving up.
    """
    deadline = time.monotonic() + wait
    while True:
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.05)


def read_when_free(path: Path, wait: float = 5.0) -> bytes:
    """The bytes of a file. Windows refuses for a moment while another thread or program puts a newer file in its place."""
    deadline = time.monotonic() + wait
    while True:
        try:
            return path.read_bytes()
        except PermissionError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.02)


def atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        replace_when_free(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def atomic_write_json(path: Path, payload: object) -> None:
    atomic_write_bytes(path, json.dumps(payload, indent=1, ensure_ascii=False).encode("utf-8"))


@contextmanager
def all_or_nothing(folder: Path) -> Iterator[Path]:
    """A place to write new files for ``folder``. They move there when the block ends. If it fails, ``folder`` stays as it was."""
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder.parent, prefix=f".{folder.name}.") as new:
        yield Path(new)
        for file in sorted(Path(new).iterdir()):
            replace_when_free(file, folder / file.name)


class RawStore:
    """Download cache for one installation."""

    def __init__(self, settings: Settings | None = None, client: httpx.Client | None = None):
        self.settings = settings or get_settings()
        self._client = client
        self._manifest_lock = threading.Lock()

    # -- manifest ----------------------------------------------------------
    def _manifest_path(self, source: str) -> Path:
        return self.settings.raw_dir / source / "_manifest.json"

    def manifest(self, source: str) -> dict[str, dict]:
        path = self._manifest_path(source)
        if not path.exists():
            return {}
        try:
            return json.loads(read_when_free(path).decode("utf-8"))
        except json.JSONDecodeError:
            log.warning("Manifest for %s is unreadable; it will be rebuilt.", source)
            return {}

    def _save(self, source: str, entry: RawFile) -> None:
        row = asdict(entry)
        row["path"] = entry.path.name
        row.pop("changed", None)
        with self._manifest_lock:       # files may be fetched in parallel
            manifest = self.manifest(source)
            manifest[entry.name] = row
            atomic_write_json(self._manifest_path(source), manifest)

    def cached(self, source: str, name: str) -> RawFile | None:
        """The cached copy, if present. Also adopts a file placed there by hand."""
        path = self.settings.raw_dir / source / name
        if not path.exists():
            return None
        row = self.manifest(source).get(name)
        if row:
            row = {**row, "path": path}
            return RawFile(**row)
        stamp = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).replace(microsecond=0).isoformat()
        return RawFile(source, name, "", path, _sha256(path), path.stat().st_size, stamp, stamp)

    # -- download ----------------------------------------------------------
    @property
    def client(self) -> httpx.Client:
        if self._client is None:
            import httpx

            # httpx identifies itself truthfully by default; keep that behaviour.
            self._client = httpx.Client(timeout=httpx.Timeout(60, connect=15), follow_redirects=True)
        return self._client

    def _download(self, url: str, params: dict | None, headers: dict, max_bytes: int) -> tuple[bytes, str | None, str | None] | None:
        """The body, etag and modification time, or None if the source is unchanged.

        A dropped connection or a server fault often passes within seconds, so these get two more tries.
        """
        import httpx

        for wait in (*RETRY_WAITS, None):
            try:
                with self.client.stream("GET", url, params=params, headers=headers) as r:
                    if r.status_code == 304:
                        return None
                    r.raise_for_status()
                    chunks, size = [], 0
                    for chunk in r.iter_bytes():
                        size += len(chunk)
                        if size > max_bytes:
                            raise ValueError(f"response larger than {max_bytes} bytes")
                        chunks.append(chunk)
                    return b"".join(chunks), r.headers.get("etag"), r.headers.get("last-modified")
            except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                passing = isinstance(exc, httpx.TransportError) or exc.response.status_code in (429, 500, 502, 503, 504)
                if wait is None or not passing:
                    raise
                time.sleep(wait)
        raise AssertionError("unreachable")

    def newer(self, url: str, etag: str | None = None, last_modified: str | None = None, *, max_bytes: int = 400_000_000) -> bytes | None:
        """The file behind an address, or None if it is still the one with these marks. Nothing is stored, and a failure is an exception.

        For a look at a source before anybody decides to download it for real, see ``tools/site/update.py``.
        """
        answer = self._download(url, None, _if_changed(etag, last_modified), max_bytes)
        return None if answer is None else answer[0]

    def fetch(
        self,
        source: str,
        name: str,
        url: str,
        *,
        params: dict | None = None,
        secret_params: dict | None = None,
        headers: dict | None = None,
        check: Callable[[bytes], None] | None = None,
        max_age_hours: float | None = None,
        max_bytes: int = 400_000_000,
        may_be_missing: bool = False,
    ) -> RawFile:
        """Fetch a file, or keep the cached copy if the source is unchanged or unreachable.

        ``check`` receives the new bytes and raises if they are not usable; the old
        copy is then kept. ``secret_params`` are sent but never written to the manifest.
        ``may_be_missing`` is for a file that the source may not have published yet: "not found"
        then raises :class:`NotPublished`, without a warning.
        """
        cached = self.cached(source, name)
        if self.settings.offline:
            if cached:
                return cached
            raise SourceUnavailable(f"{source}/{name}: offline mode and no cached copy")
        if cached and max_age_hours is not None:
            age = datetime.now(timezone.utc) - datetime.fromisoformat(cached.checked_at)
            if age.total_seconds() < max_age_hours * 3600:
                return cached

        request_headers = dict(headers or {})
        if cached and cached.url == url:
            request_headers |= _if_changed(cached.etag, cached.last_modified)
        try:
            answer = self._download(url, {**(params or {}), **(secret_params or {})} or None, request_headers, max_bytes)
            if answer is None:
                if not cached:
                    raise ValueError("the server says nothing changed, but there is no cached copy")
                cached.checked_at, cached.stale, cached.error = utc_now(), False, None
                self._save(source, cached)
                return cached
            data, etag, modified = answer
            if not data:
                raise ValueError("empty response")
            if check:
                check(data)
        except Exception as exc:  # network, HTTP status or failed content check
            import httpx

            absent = isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code in (404, 410)
            if not cached and (isinstance(exc, NotPublished) or (may_be_missing and absent)):
                log.info("%s/%s is not published yet.", source, name)
                raise NotPublished(f"{source}/{name} is not published yet") from None
            message = self.settings.redact(f"{type(exc).__name__}: {exc}")[:400]
            log.warning("Refresh failed for %s/%s: %s", source, name, message)
            if cached:
                cached.stale, cached.error = True, message
                self._save(source, cached)
                return cached
            raise SourceUnavailable(f"{source}/{name}: {message}") from None

        digest = hashlib.sha256(data).hexdigest()
        now = utc_now()
        changed = not cached or cached.sha256 != digest
        path = self.settings.raw_dir / source / name
        if changed:
            atomic_write_bytes(path, data)
        entry = RawFile(
            source, name, url, path, digest, len(data),
            retrieved_at=now if changed else cached.retrieved_at,
            checked_at=now, etag=etag, last_modified=modified, changed=changed,
        )
        self._save(source, entry)
        return entry


def _if_changed(etag: str | None, last_modified: str | None) -> dict[str, str]:
    """Ask for a file only if it is another one than before. Both marks go along, because EIA's server looks at the date and ignores the etag."""
    return ({"If-None-Match": etag} if etag else {}) | ({"If-Modified-Since": last_modified} if last_modified else {})


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()
