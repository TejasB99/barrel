"""The BARREL server: one local process that serves the API, the map files and the interface.

Run with ``python -m barrel.api.main``. It listens on this computer only.
"""

from __future__ import annotations

import asyncio
import functools
import hashlib
import importlib
import itertools
import json
import logging
import pkgutil
import time
from typing import Any, Callable, Container
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .. import config
from ..core import host
from ..store.curated import CuratedStore, NoCuratedData
from ..store.edition import Link
from ..store.journal import Journal
from . import routers

log = logging.getLogger("barrel.api")
#: The only inputs that a line about a request names. They say why a call was slow, and no screen puts typed text into them.
NOTED = ("product", "region", "freq", "at", "as_of")
#: The result in the log when a reader went to another page before the answer began. It is no error of the server.
LEFT = 499


def _problem(status: int, message: str, see: Link | None = None) -> JSONResponse:
    """A refusal in words for the user. ``see`` is a page that shows what is missing here."""
    return JSONResponse({"error": message, **({"see": {"text": see.text, "url": see.url}} if see else {})}, status_code=status)


def fingerprint(app: FastAPI) -> str:
    """Changes with any path or model of the API. ``npm run types`` writes it above the types of the interface, and a test compares the two.

    The order of choices does not count. Python takes ``Literal["M", "W"]`` and ``Literal["W", "M"]`` for the same type and keeps the one that it
    met first, so the order depends on which file was imported first.
    """
    spec = app.openapi()
    return hashlib.sha256(json.dumps(_sorted_choices([spec["paths"], spec.get("components")]), sort_keys=True).encode()).hexdigest()


def _sorted_choices(x: Any) -> Any:
    if isinstance(x, dict):
        return {k: sorted(v, key=str) if k == "enum" and isinstance(v, list) else _sorted_choices(v) for k, v in x.items()}
    return [_sorted_choices(v) for v in x] if isinstance(x, list) else x


def create_app(settings: config.Settings | None = None, journal: Journal | None = None, only: Container[str] | None = None) -> FastAPI:
    """The whole application. ``journal`` receives one line for each request. Tests leave it out, so they write nothing.

    ``only`` names the files with endpoints to load. A browser loads each one when a question needs it: see ``web.py``.
    """
    settings = settings or config.get_settings()
    # FastAPI's page for trying out endpoints loads its program from the internet, so it stays off.
    app = FastAPI(title="BARREL", version=config.APP_VERSION, docs_url=None, redoc_url=None, openapi_url=None,
                  description="Physical petroleum market intelligence from public data.")
    answered, described = itertools.count(1), []

    @app.get("/api/openapi.json", include_in_schema=False)
    def description() -> Response:
        """What the API offers. FastAPI would keep it as 25 MB of small objects, although only the tools for developers ask for it. Its text takes 1 MB."""
        if not described:
            described.append(json.dumps(app.openapi()).encode())
            app.openapi_schema = None
        return Response(described[0], media_type="application/json")

    app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)
    # Refuse requests that reach this server under another name (DNS rebinding).
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])

    @app.middleware("http")
    async def same_origin(request: Request, call_next):
        """A page from another site must not be able to start a refresh or change saved work."""
        origin = request.headers.get("origin")
        if request.method not in {"GET", "HEAD", "OPTIONS"} and origin and urlsplit(origin).hostname not in {"127.0.0.1", "localhost", "testserver"}:
            return _problem(403, "This request came from another site, so BARREL refused it.")
        return await call_next(request)

    @app.middleware("http")
    async def dataset(request: Request, call_next):
        """Name the dataset behind each answer. The interface then notices a refresh at once and never mixes two versions on one screen."""
        request.state.dataset = None            # ``deps.repo_at`` fills it in
        response = await call_next(request)
        if request.state.dataset:
            response.headers["X-Barrel-Dataset"] = request.state.dataset
        return response

    @app.middleware("http")
    async def timing(request: Request, call_next):
        start, status = time.perf_counter(), 500                    # an unexpected error passes through here and becomes a 500 further out
        try:
            response = await call_next(request)
            status, ms = response.status_code, (time.perf_counter() - start) * 1000
            response.headers["Server-Timing"] = f"app;dur={ms:.0f}"
            if ms > 2000:
                log.warning("slow request: %s took %.0f ms", request.url.path, ms)
            return response
        except RuntimeError as e:                                   # with these words the framework gives up an answer that nobody waits for any more
            if e.args != ("No response returned.",) or not await request.is_disconnected():
                raise
            status = LEFT
            return Response(status_code=LEFT)
        finally:
            if next(answered) % 25 == 0:
                host.ahead(lambda: asyncio.get_running_loop().run_in_executor(None, host.give_back_memory))
            if journal:                                             # in another thread, so that no answer waits for the disk
                noted = {k: request.query_params[k][:40] for k in NOTED if k in request.query_params}
                line = functools.partial(journal.write, f"{request.method} {request.url.path}", time.perf_counter() - start, status, **noted)
                asyncio.get_running_loop().run_in_executor(None, line)

    app.add_exception_handler(LookupError, lambda r, e: _problem(404, str(e.args[0]) if e.args else "Not found.", getattr(e, "see", None)))
    app.add_exception_handler(ValueError, lambda r, e: _problem(422, str(e)))
    app.add_exception_handler(NoCuratedData, lambda r, e: _problem(503, "No data yet. Run refresh.ps1 to download it."))

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, e: RequestValidationError):
        first = e.errors()[0]
        return _problem(422, f"{'.'.join(str(x) for x in first['loc'][1:])}: {first['msg']}")

    async def unexpected(request: Request, e: Exception):
        log.error("unexpected error on %s", request.url.path, exc_info=e)
        return _problem(500, settings.redact(f"Something went wrong: {type(e).__name__}: {e}"))

    # KeyError and IndexError are lookup errors to Python, but here they mean a bug, not a missing page.
    for kind in (KeyError, IndexError, Exception):
        app.add_exception_handler(kind, unexpected)

    app.state.failed_routers = {}
    for module in pkgutil.iter_modules(routers.__path__):
        if only is not None and module.name not in only:
            continue
        try:
            app.include_router(importlib.import_module(f"{routers.__name__}.{module.name}").router, prefix="/api")
        except Exception as e:  # one broken workspace must not take the application down
            log.exception("could not load the %s endpoints", module.name)
            app.state.failed_routers[module.name] = f"{type(e).__name__}: {e}"

    if settings.geo_dir.exists():
        app.mount("/geo", StaticFiles(directory=settings.geo_dir), name="geo")
    dist = settings.frontend_dist
    if (dist / "index.html").exists():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        async def interface(path: str):
            if path.startswith("api/"):
                return _problem(404, "No such endpoint.")
            file = (dist / path).resolve()
            inside = file.is_relative_to(dist.resolve()) and file.is_file()
            return FileResponse(file if inside else dist / "index.html", headers=None if inside else {"Cache-Control": "no-cache"})
    return app


#: The first screen needs these. The browser opens when they are ready.
FIRST = ("/api/meta", "/api/regions?product=DISTILLATE")
#: What people usually open next. Calculated in the background, so that the first click does not wait.
NEXT = ("/api/brief", "/api/brief/forecasts", "/api/watchlist", "/api/signals/tightness/board", "/api/inventory/heatmap", "/api/prices/board",
        "/api/regions?product=GASOLINE", "/api/regions?product=CRUDE", "/api/regions?product=JET", "/api/nowcast", "/api/scenario/options",
        "/api/network/assumptions?product=DISTILLATE")


def _open_when_ready(url: str, dataset: Callable[[], str | None], attempts: int = 120) -> None:
    """Load the first screen's data, then open the browser, so the user never sees an empty page.

    Then prepare what people usually open next: now, and again whenever ``dataset`` names a new one, because a refresh starts from nothing.
    """
    import contextlib
    import urllib.error
    import urllib.request
    import webbrowser

    def prepare(*paths: str) -> None:
        for path in paths:
            with contextlib.suppress(OSError):
                urllib.request.urlopen(url + path, timeout=60).read()

    for _ in range(attempts):
        try:
            for path in FIRST:
                with contextlib.suppress(urllib.error.HTTPError):       # a refusal is an answer too, and the screen explains it
                    urllib.request.urlopen(url + path, timeout=30).read()
            break
        except OSError:
            time.sleep(0.5)
    else:
        return
    webbrowser.open(url)
    seen = dataset()
    prepare(*NEXT)
    while True:                                                         # the thread ends with the server
        time.sleep(15)
        if (now := dataset()) != seen:
            seen = now
            prepare(*FIRST, *NEXT)


def _live(settings: config.Settings) -> str | None:
    try:
        return CuratedStore(settings).current_version()
    except (NoCuratedData, OSError):                                    # nothing downloaded yet, or the pointer is being replaced at this moment
        return None


def main(argv: list[str] | None = None) -> None:
    import argparse
    import threading

    import uvicorn

    settings = config.get_settings()
    parser = argparse.ArgumentParser(description="Run BARREL on this computer.")
    parser.add_argument("--host", default=settings.host)
    parser.add_argument("--port", type=int, default=settings.port)
    parser.add_argument("--open", action="store_true", help="open the browser when BARREL is ready")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if args.open:
        threading.Thread(target=_open_when_ready, args=(f"http://127.0.0.1:{args.port}", functools.partial(_live, settings)), daemon=True).start()
    uvicorn.run(create_app(settings, Journal(settings.logs_dir / "requests.jsonl")), host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
