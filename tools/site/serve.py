"""Serve a finished site on this computer the way its host would.

    python tools/site/serve.py output/site                                    as Cloudflare Workers Static Assets
    python tools/site/serve.py output/site --host github --base /barrel/      as GitHub Pages, in a sub-folder

The two hosts differ in what a visitor notices: how they answer an unknown address, which headers they send, what they
compress and how long a browser may keep a file. This server copies those rules from their documentation:

* https://developers.cloudflare.com/workers/static-assets/headers/
* https://developers.cloudflare.com/workers/static-assets/routing/single-page-application/
* https://developers.cloudflare.com/speed/optimization/content/compression/
* https://docs.github.com/en/pages

Tests use ``serving``: ``with serving(site) as address: ...``. It listens on this computer only.
"""

from __future__ import annotations

import argparse
import contextlib
import gzip
import hashlib
import http.server
import mimetypes
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator
from urllib.parse import unquote, urlsplit

KINDS = {
    ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8",
    ".geojson": "application/geo+json; charset=utf-8", ".svg": "image/svg+xml", ".txt": "text/plain; charset=utf-8", ".wasm": "application/wasm", ".webp": "image/webp", ".png": "image/png",
    ".woff2": "font/woff2", ".gz": "application/gzip", ".webmanifest": "application/manifest+json", ".xml": "application/xml",
}
#: What each host compresses by itself, among the types that this site has. GitHub does not document its list, so only the plain cases count here.
PACKED = {
    "cloudflare": ("text/html", "text/javascript", "text/css", "text/plain", "application/json", "application/geo+json", "image/svg+xml", "application/wasm", "application/manifest+json", "application/xml"),
    "github": ("text/html", "text/javascript", "text/css", "text/plain", "application/json", "image/svg+xml", "application/xml"),
}
#: Read by the host, never sent to a visitor.
PRIVATE = {"_headers", "_redirects", ".assetsignore"}


@dataclass
class Rule:
    pattern: str
    detach: set[str] = field(default_factory=set)
    assign: list[tuple[str, str]] = field(default_factory=list)

    def matches(self, path: str) -> bool:
        return re.fullmatch(re.sub(r"\\\*", ".*", re.sub(r":[A-Za-z]\w*", "[^/]+", re.escape(self.pattern))), path) is not None


def read_headers(text: str) -> list[Rule]:
    """The rules of a ``_headers`` file in the order in which Cloudflare applies them: by the bytes of their pattern, not by their place in the file."""
    rules: dict[str, Rule] = {}
    here: Rule | None = None
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if len(line) > 2000:
            raise ValueError(f"_headers, line {number}: Cloudflare allows 2,000 characters in a line, and this one has {len(line):,}.")
        if not line[0].isspace():
            here = rules.setdefault(line.strip(), Rule(line.strip()))
        elif here is None:
            raise ValueError(f"_headers, line {number}: a header stands before the first address.")
        elif line.strip().startswith("!"):
            here.detach.add(line.strip().removeprefix("!").strip().lower())
        else:
            name, _, value = line.strip().partition(":")
            here.assign.append((name.strip(), value.strip()))
    if len(rules) > 100:
        raise ValueError(f"_headers has {len(rules)} rules. Cloudflare allows 100.")
    return sorted(rules.values(), key=lambda r: r.pattern.encode())


def sub_folder(text: str) -> str:
    """The folder of a web address, with a slash at both ends. Git Bash turns ``/barrel/`` into a path of Windows, so the name alone will do."""
    name = text.strip("/")
    if ":" in name or "\\" in name:
        raise SystemExit(f"{text} is a path on this computer, not a folder of a web address. Git Bash changes /barrel/ in this way. Leave the slashes out: --base barrel")
    return f"/{name}/" if name else "/"


class Site:
    """The files of a site and the rules of a host."""

    def __init__(self, folder: Path, base: str, host: str):
        self.folder, self.base, self.host = folder.resolve(), sub_folder(base), host
        rules = self.folder / "_headers"
        self.rules = read_headers(rules.read_text(encoding="utf-8")) if host == "cloudflare" and rules.exists() else []
        self.packed: dict[tuple[Path, int], tuple[bytes, bytes | None, str]] = {}
        self.asked: list[tuple[int, str]] = []

    def file(self, path: str) -> Path | None:
        """The file for an address, or None. Both hosts find ``balance.html`` for ``/balance``."""
        inside = unquote(path).lstrip("/")
        if inside in PRIVATE:
            return None
        for name in ("index.html" if not inside else inside, f"{inside}.html", f"{inside.rstrip('/')}/index.html"):
            f = (self.folder / name).resolve()
            if f.is_file() and f.is_relative_to(self.folder):
                return f
        return None

    def answer(self, path: str) -> tuple[int, Path | None, str | None]:
        """Status, file and the place of a redirect."""
        if not path.startswith(self.base):
            return (301, None, self.base) if path + "/" == self.base else (404, None, None)
        inside = path[len(self.base) - 1:]
        # Cloudflare sends a reader from /balance.html and /balance/ to /balance, so each page has one address.
        if self.host == "cloudflare" and inside != "/" and inside.endswith((".html", "/")) and (page := self.file(inside.rstrip("/"))) and page.suffix == ".html":
            return 307, None, self.base + inside.strip("/").removesuffix(".html").removesuffix("index")
        if found := self.file(inside):
            return 200, found, None
        if self.host == "cloudflare":
            return 200, self.file("/"), None                                     # not_found_handling: single-page-application
        missing = self.folder / "404.html"
        return 404, missing if missing.exists() else None, None

    def headers(self, path: str, kind: str, tag: str) -> dict[str, str]:
        out = {"Content-Type": kind, "ETag": tag, "Cache-Control": "public, max-age=0, must-revalidate" if self.host == "cloudflare" else "max-age=600"}
        if self.host == "github":
            out["Access-Control-Allow-Origin"] = "*"
        set_here: set[str] = set()
        for rule in self.rules:
            if not rule.matches(path):
                continue
            for name in rule.detach:
                out = {k: v for k, v in out.items() if k.lower() != name}
                set_here.discard(name)
            for name, value in rule.assign:
                known = next((k for k in out if k.lower() == name.lower()), None)
                if known and name.lower() in set_here:
                    out[known] += f", {value}"                                   # two rules for one header are joined, as Cloudflare does it
                else:
                    out.pop(known or "", None)
                    out[name] = value
                set_here.add(name.lower())
        return out

    def content(self, f: Path, kind: str) -> tuple[bytes, bytes | None, str]:
        key = f, f.stat().st_mtime_ns                                            # a test may publish the site again while it is served
        if key not in self.packed:
            data = f.read_bytes()
            small = gzip.compress(data, 6) if kind.split(";")[0] in PACKED[self.host] and len(data) >= 48 else None
            self.packed[key] = data, small, f'"{hashlib.md5(data).hexdigest()}"'
        return self.packed[key]


def _handler(site: Site) -> type[http.server.BaseHTTPRequestHandler]:
    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        disable_nagle_algorithm = True

        def do_GET(self) -> None:
            path = urlsplit(self.path).path
            status, f, place = site.answer(path)
            site.asked.append((status, self.path))
            if f is None:
                self.send_response(status)
                if place:
                    self.send_header("Location", place)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            kind = KINDS.get(f.suffix) or mimetypes.guess_type(f.name)[0] or "application/octet-stream"
            data, small, tag = site.content(f, kind)
            known = status == 200 and self.headers.get("If-None-Match") in (tag, f"W/{tag}")
            body = small if small is not None and "gzip" in self.headers.get("Accept-Encoding", "") else data
            self.send_response(304 if known else status)
            for name, value in site.headers(path[len(site.base) - 1:], kind, tag).items():
                self.send_header(name, value)
            if body is small and not known:
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Vary", "Accept-Encoding")
            self.send_header("Content-Length", "0" if known else str(len(body)))
            self.end_headers()
            if self.command != "HEAD" and not known:
                with contextlib.suppress(ConnectionError):
                    self.wfile.write(body)

        do_HEAD = do_GET

        def log_message(self, *args) -> None:
            pass

    return Handler


class _Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128

    def handle_error(self, request, address) -> None:
        pass                                    # a browser that closes a connection early is no fault of the site


@contextlib.contextmanager
def serving(site: Path, base: str = "/", host: str = "cloudflare", port: int = 0) -> Iterator[str]:
    """The site on this computer for as long as the block runs. Gives its address, without a slash at the end."""
    if not (site / "index.html").exists():
        raise SystemExit(f"There is no site in {site}. Build one with: python tools/site/build_site.py --out {site}")
    rules = Site(site, base, host)
    server = _Server(("127.0.0.1", port), _handler(rules))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}{rules.base}".rstrip("/")
    finally:
        server.shutdown()
        server.server_close()


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("site", type=Path)
    p.add_argument("--base", default="/", help="sub-folder of the address, such as barrel")
    p.add_argument("--host", choices=sorted(PACKED), default="cloudflare")
    p.add_argument("--port", type=int, default=8900)
    args = p.parse_args()
    with serving(args.site, args.base, args.host, args.port) as address, contextlib.suppress(KeyboardInterrupt):
        print(f"{address}/  (press Ctrl+C to stop)", flush=True)
        threading.Event().wait()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
