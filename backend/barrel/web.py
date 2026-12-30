"""BARREL inside a web browser: the same application, without a server.

The public edition has no server. What was not saved beforehand is calculated in the reader's browser, by this program, in a
Web Worker (``frontend/src/engine/worker.ts``)::

    engine = start(listing)                                             # once, when the worker starts
    reply = await engine.ask("POST", "/api/scenario/run", "", body)     # one question at a time

``ask`` hands the question to the real FastAPI application in the same process. So the public edition holds no second copy of
any calculation, and its answers are the server's, status and words included.

Three things are different in a browser, and this module sees to each of them:

* **One thread.** The framework runs each calculation in a pool of threads. Here it runs at once (``no_threads``).
* **Files and packages come over the network.** Only those that the first scenario needs arrive at the start. The others wait in
  *parcels*, and an empty file stands in their place. When the program opens such a file, or imports such a package, ``Shelf``
  stops the calculation. The reply then names the parcel, the worker brings it, and the question is asked again. Nothing is
  half done: a stop is no ``Exception``, so no code can take it for a missing file, and no cache keeps it.
* **What the reader stores** (scenarios, watchlist, prices) lies in ``data/user`` as on a computer, but that folder is gone when
  the page closes. So each reply names the files that changed, and the worker keeps them in the browser's own database.
"""

from __future__ import annotations

import contextlib
import importlib
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping
from urllib.parse import unquote

#: Only these requests may store something.
STORES = {"POST", "PUT", "DELETE", "PATCH"}
#: Whoever asks sits at the same computer. The application refuses every other name.
HOST = b"localhost"


class NoSuchEndpoint(LookupError):
    """BARREL has no answer under this address."""


class NotHere(BaseException):
    """A file or a package has not arrived yet. This is no error of the program, so ``except Exception`` must not catch it."""


@dataclass(frozen=True)
class Reply:
    """An answer, or the parcels that must arrive before there can be one."""

    status: int = 0
    headers: dict[str, str] = field(default_factory=dict)
    body: bytes = b""
    needs: tuple[str, ...] = ()
    #: Files in ``data/user`` that this request changed, with their new content, or None for a file that is gone.
    changed: dict[str, bytes | None] = field(default_factory=dict)

    @property
    def head(self) -> str:
        """Everything but the content, as JSON. The worker reads it in one step."""
        return json.dumps({"status": self.status, "headers": self.headers, "needs": self.needs, "stored": list(self.changed)})


class Shelf:
    """What has not arrived yet, and in which parcel it comes. Python tells it about each file that is opened and each package that is imported."""

    def __init__(self, files: Mapping[str, str], packages: Mapping[str, str]):
        self.files, self.packages = dict(files), dict(packages)
        self.needs: list[str] = []

    def _stop(self, parcel: str, name: str) -> None:
        if parcel not in self.needs:
            self.needs.append(parcel)
        raise NotHere(name)

    def opened(self, event: str, args: tuple) -> None:
        """An audit hook. Python calls it before it opens a file."""
        if event == "open" and self.files and (parcel := self.files.get(str(args[0]).replace("\\", "/"))):
            self._stop(parcel, str(args[0]))

    def find_spec(self, name: str, path: Any = None, target: Any = None) -> None:
        """An import finder. It finds nothing: it only stops the import of a package that has not arrived."""
        if parcel := self.packages.get(name):
            self._stop(parcel, name)

    def arrived(self, parcel: str) -> None:
        self.files = {k: v for k, v in self.files.items() if v != parcel}
        self.packages = {k: v for k, v in self.packages.items() if v != parcel}
        importlib.invalidate_caches()


@contextlib.contextmanager
def no_threads() -> Iterator[None]:
    """The framework hands each calculation to another thread. A browser has none, so it runs where it is."""
    from anyio import to_thread

    async def at_once(work, *args, **_):
        return work(*args)

    usual, to_thread.run_sync = to_thread.run_sync, at_once
    try:
        yield
    finally:
        to_thread.run_sync = usual


async def call(app: Any, method: str, path: str, query: str = "", body: bytes | None = None) -> tuple[int, dict[str, str], bytes]:
    """Ask an application in this process. Status, headers and content of its answer."""
    status, headers, content, sent = 0, {}, [], False

    async def receive() -> dict:
        nonlocal sent
        if sent:
            return {"type": "http.disconnect"}
        sent = True
        return {"type": "http.request", "body": body or b"", "more_body": False}

    async def send(message: dict) -> None:
        nonlocal status, headers
        if message["type"] == "http.response.start":
            status, headers = message["status"], {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in message["headers"]}
        elif message["type"] == "http.response.body":
            content.append(bytes(message.get("body", b"")))

    given = [(b"host", HOST), (b"accept", b"application/json")]
    if body is not None:
        given += [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
    scope = {"type": "http", "asgi": {"version": "3.0", "spec_version": "2.4"}, "http_version": "1.1", "method": method, "scheme": "http", "path": unquote(path), "raw_path": path.encode(),
               "root_path": "", "query_string": query.encode(), "headers": given, "client": ("127.0.0.1", 0), "server": (HOST.decode(), 80), "state": {}}
    try:
        await app(scope, receive, send)
    except Exception:
        if not status:                      # after an unexpected error the framework answers first, and then raises it again for a server's log
            raise
    return status, headers, b"".join(content)


# ---------------------------------------------------------------------------
# Which endpoints a question needs
# ---------------------------------------------------------------------------
def routes() -> dict[str, list[str]]:
    """The paths of every file with endpoints. The build stores this list, so that a browser loads only the file that a question needs."""
    import pkgutil

    from .api import routers

    names = [m.name for m in pkgutil.iter_modules(routers.__path__)]
    return {n: sorted({r.path for r in importlib.import_module(f"{routers.__name__}.{n}").router.routes}) for n in names}


class Endpoints:
    """The application in parts. All of it takes a browser several seconds to load, and one part a fraction of that."""

    def __init__(self, listing: Mapping[str, Iterable[str]]):
        from starlette.routing import compile_path

        self._patterns = [(compile_path(f"/api{path}")[0], path.count("{"), name) for name, paths in listing.items() for path in paths]
        self._apps: dict[str, Any] = {}

    def part(self, path: str) -> str:
        """The file that answers this path. A path without a variable wins, as ``/scenario/saved`` does over ``/scenario/{id}``."""
        fits = [(variables, name) for pattern, variables, name in self._patterns if pattern.match(path)]
        if not fits:
            raise NoSuchEndpoint(path)
        return min(fits)[1]

    def app(self, path: str) -> Any:
        from .api.main import create_app

        part = self.part(path)
        if part not in self._apps:
            self._apps[part] = create_app(only=(part,))
        return self._apps[part]


# ---------------------------------------------------------------------------
# The engine
# ---------------------------------------------------------------------------
class Engine:
    def __init__(self, listing: Mapping[str, Any], user: Path):
        self.shelf = Shelf(listing.get("files", {}), listing.get("packages", {}))
        self.endpoints, self.user = Endpoints(listing["routes"]), user

    async def ask(self, method: str, path: str, query: str = "", body: str | bytes | None = None) -> Reply:
        body = body.encode() if isinstance(body, str) else body if isinstance(body, bytes) else None       # JavaScript has a null of its own
        before = self._user_files() if method in STORES else None
        self.shelf.needs.clear()
        try:
            with no_threads():
                status, headers, content = await call(self.endpoints.app(path), method, path, query, body)
        except NoSuchEndpoint:
            return Reply(404, {"content-type": "application/json"}, b'{"error":"No such endpoint."}')
        except BaseException:
            if not self.shelf.needs:
                raise
        if self.shelf.needs:
            if before is not None:                              # the question will be asked again, so nothing of this try may stay
                self.keep(_changes(self._user_files(), before))
            return Reply(needs=tuple(self.shelf.needs))
        return Reply(status, headers, content, changed=_changes(before, self._user_files()) if before is not None else {})

    def arrived(self, parcel: str) -> None:
        """The worker has written the files of this parcel in their places."""
        self.shelf.arrived(parcel)

    def _user_files(self) -> dict[str, bytes]:
        return {p.relative_to(self.user).as_posix(): p.read_bytes() for p in sorted(self.user.rglob("*")) if p.is_file()} if self.user.exists() else {}

    def keep(self, changes: Mapping[str, bytes | None]) -> None:
        """Write what the browser's database holds, or take away what another tab deleted."""
        for name, content in changes.items():
            path = self.user / name
            if isinstance(content, (bytes, bytearray, memoryview)):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
            else:
                path.unlink(missing_ok=True)


def _changes(before: Mapping[str, bytes], after: Mapping[str, bytes]) -> dict[str, bytes | None]:
    return {**{n: c for n, c in after.items() if before.get(n) != c}, **{n: None for n in before if n not in after}}


def start(listing: str | Mapping[str, Any]) -> Engine:
    """Get ready to answer. ``listing`` says what has not arrived yet and where each endpoint lives: ``tools/site/engine.py`` writes it.

    ``files``: each file that is still missing, by its full path, with its parcel. ``packages``: the same for packages of Python.
    ``routes``: the answer of ``routes()``.
    """
    import pandas as pd

    from . import config

    # From version 3 on, pandas gives text a type of its own. BARREL is written for version 2, where text is an ordinary object.
    pd.set_option("future.infer_string", False)
    engine = Engine(json.loads(listing) if isinstance(listing, str) else listing, config.get_settings().user_dir)
    sys.addaudithook(engine.shelf.opened)
    sys.meta_path.insert(0, engine.shelf)
    return engine
