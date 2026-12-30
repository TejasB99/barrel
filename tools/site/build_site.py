"""Build the public site: one folder that any plain web host can serve, without a server program.

    python tools/site/build_site.py --out output/site                      for Cloudflare, at the root of an address
    python tools/site/build_site.py --out output/site --base barrel        for GitHub Pages, in a sub-folder
    python tools/site/build_site.py --out output/site --only interface     repeat single steps in a finished folder

The steps, in this order:

    data        the public dataset, without figures that may not be passed on (public_data.py)
    geo         the map files, packed
    interface   the same interface as on a computer, built with VITE_SNAPSHOT=1
    engine      Python for the browser, for everything that was not saved (engine.py)
    answers     every saved answer (answers.py, requests.json). This takes the longest, so it comes late
    pages       the page for each screen, the headers, the licences, the status
    checks      sizes, secrets, restricted figures, missing files

The new site is made beside the old one and takes its place only when every check has passed. Nothing is published here.
``ARCHITECTURE.md``, section "The public website", explains how the parts of the site work together.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import gzip
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
FRONTEND = ROOT / "frontend"
sys.path[:0] = [str(HERE), str(ROOT / "tools")]

from package_demo import problems, secrets  # noqa: E402
from serve import sub_folder  # noqa: E402

STEPS = ("data", "geo", "interface", "engine", "answers", "pages", "checks")
#: The pages name the files of these steps, so they are made again after each of them.
NAMED_BY_THE_PAGES = {"geo", "interface", "answers", "pages"}
CODE = "https://github.com/TejasB99/barrel"
#: What Cloudflare allows for one version on the free plan. GitHub Pages allows 1 GB for a site.
MOST_FILES, MOST_BYTES, MOST_IN_ALL = 20_000, 25 * 2**20, 10**9
#: Map files that only the build tools read, and the tiles of the first map design, which nothing draws any more.
NOT_ON_THE_MAP = re.compile(r"^(terrain/|reference/|build_state\.json$|infra/petroleum_ports)")
#: Pictures are packed already.
PACKED_ALREADY = {".webp", ".png", ".jpg", ".woff2"}
KEEP = "public, max-age=31536000, immutable"


def python() -> str:
    """The Python that has BARREL's packages: the project's own on a computer, the running one on GitHub."""
    own = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    return str(own) if own.exists() else sys.executable


def run(command: list[str], **env: str) -> None:
    """Run a part of the build. The names of the two editions never leak from one step into the next."""
    clean = {k: v for k, v in os.environ.items() if k not in {"BARREL_DATA_DIR", "BARREL_EDITION", "VITE_SNAPSHOT", "VITE_GEO"}}
    done = subprocess.run(command, cwd=ROOT, env={**clean, "PYTHONUTF8": "1", **env})
    if done.returncode:
        raise SystemExit(f"This step failed (exit code {done.returncode}), so the site stays as it was: {' '.join(command[:4])}")


class Build:
    def __init__(self, site: Path, base: str, data: Path | None, status: Path | None, workers: int | None, trial: bool):
        self.site, self.base, self.given, self.status, self.workers, self.trial = site, sub_folder(base), data, status, workers, trial
        self.data = data or site.with_name(f"{site.name}-data")
        self.program: dict[str, float] = {}                             # the calculations as they were when the engine was made

    # -- steps ---------------------------------------------------------------------------------------------------------
    def make_data(self) -> None:
        if self.given:
            print(f"   uses the data in {self.given}")
            return
        run([python(), str(HERE / "public_data.py"), "--out", str(self.data)])

    def make_geo(self) -> None:
        """Pack the map files. The folder is named after its content, so a browser keeps the files until one of them changes."""
        source, files = self.data / "geo", {}
        for f in sorted(source.rglob("*")):
            name = f.relative_to(source).as_posix()
            if f.is_file() and not NOT_ON_THE_MAP.search(name):
                raw = f.read_bytes()
                files[name if f.suffix in PACKED_ALREADY else f"{name}.gz"] = raw if f.suffix in PACKED_ALREADY else gzip.compress(raw, 9, mtime=0)
        name = hashlib.sha256(b"".join(k.encode() + hashlib.sha256(v).digest() for k, v in files.items())).hexdigest()[:10]
        shutil.rmtree(self.site / "geo", ignore_errors=True)
        for k, v in files.items():
            target = self.site / "geo" / name / k
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(v)
        print(f"   {len(files)} files, {sum(map(len, files.values())) / 1e6:.1f} MB")

    def make_answers(self) -> None:
        shutil.rmtree(self.site / "snapshot", ignore_errors=True)
        run([python(), str(HERE / "answers.py"), "--out", str(self.site / "snapshot"), *(["--workers", str(self.workers)] if self.workers else [])], **self.env)

    def make_interface(self) -> None:
        out = self.site / ".interface"
        vite = FRONTEND / "node_modules" / "vite" / "bin" / "vite.js"
        if not vite.exists():
            raise SystemExit("The interface's packages are not installed. Run npm ci in the folder frontend.")
        command = ["node", str(vite), "build", "--base", self.base, "--outDir", str(out.resolve()), "--emptyOutDir", "--logLevel", "warn"]
        done = subprocess.run(command, cwd=FRONTEND, env={**os.environ, "VITE_SNAPSHOT": "1", "VITE_GEO": self.geo})
        if done.returncode:
            raise SystemExit("The interface could not be built, so the site stays as it was.")
        shutil.rmtree(self.site / "assets", ignore_errors=True)
        for part in ("assets", "favicon.svg"):
            if (out / part).exists():
                (self.site / part).unlink(missing_ok=True) if (out / part).is_file() else None
                os.replace(out / part, self.site / part)
        # The page as Vite wrote it and the list of chunks. The step "pages" reads both and takes them away.
        os.replace(out / "index.html", self.site / ".page")
        os.replace(out / ".vite" / "manifest.json", self.site / ".chunks.json")
        shutil.rmtree(out)

    def make_engine(self) -> None:
        self.program = program()
        if not (HERE / "engine.py").exists():
            if not self.trial:
                raise SystemExit("tools/site/engine.py is missing. For a trial without an engine, add --trial.")
            print("   left out: there is no engine yet")
            return
        code = "import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); import engine; engine.collect(Path(sys.argv[2]))"
        run([python(), "-c", code, str(HERE), str(self.site.resolve())], **self.env)

    def make_pages(self) -> None:
        for name, to in (("LICENSE", "barrel-licence.txt"), ("THIRD_PARTY_NOTICES.md", "licences.txt")):
            if (ROOT / name).exists():
                shutil.copyfile(ROOT / name, self.site / to)
        for old in self.site.glob("*.html"):
            old.unlink()
        shell, chunks = (self.site / ".page").read_text(encoding="utf-8"), json.loads((self.site / ".chunks.json").read_text(encoding="utf-8"))
        screens = {m[1]: k for k in chunks if (m := re.fullmatch(r"src/workspaces/([a-z-]+)/index\.tsx", k))}
        for screen in screens:
            (self.site / f"{screen}.html").write_text(self.page(shell, chunks, screens, screen), encoding="utf-8", newline="\n")
        # The first screen also answers at the bare address, and for an address that nobody knows. GitHub Pages looks for 404.html, Cloudflare for index.html.
        first = (self.site / "overview.html").read_bytes()
        (self.site / "index.html").write_bytes(first)
        (self.site / "404.html").write_bytes(first)
        (self.site / "_headers").write_text(headers(), encoding="utf-8", newline="\n")
        (self.site / "robots.txt").write_text(ROBOTS, encoding="utf-8", newline="\n")
        (self.site / ".nojekyll").write_bytes(b"")                       # GitHub Pages must serve every file as it is
        write_status(self.site, **self.times())
        for part in (".page", ".chunks.json"):
            (self.site / part).unlink()

    def make_checks(self) -> None:
        then, now = self.program, program()
        changed = sorted(k for k in {**then, **now} if then.get(k) != now.get(k)) if then else []
        if changed:
            print(f"   NOTE: {', '.join(changed[:6])} changed while the site was being built. Its engine may work with other rules than its saved answers. Build it again before you compare the two.")
        found = [*missing_files(self.site, self.base), *too_much(self.site), *leaks(self.site)]
        if (HERE / "check_public.py").exists():
            code = "import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); import check_public; found = check_public.check(Path(sys.argv[2])); print('\\n'.join(found)); sys.exit(1 if found else 0)"
            done = subprocess.run([python(), "-c", code, str(HERE), str(self.site.resolve())], cwd=ROOT, env={**os.environ, "PYTHONUTF8": "1"}, capture_output=True, text=True, encoding="utf-8")
            said = [line for line in (done.stdout or done.stderr).splitlines() if line.strip()]
            if done.returncode:
                found += said[-30:]
            else:
                print("\n".join(f"   {line}" for line in [*said, "No restricted figure was found."]))
        elif not self.trial:
            found.append("tools/site/check_public.py is missing, so nobody has looked for restricted figures")
        if found:
            raise SystemExit("The new site did not pass its checks, so the old one stays:\n" + "\n".join(f"   {x}" for x in found[:30]))

    # -- what the steps share --------------------------------------------------------------------------------------------
    @property
    def env(self) -> dict[str, str]:
        """How the application runs while the site is built: on public figures, and without the internet."""
        return {"BARREL_DATA_DIR": str(self.data.resolve()), "BARREL_EDITION": "public", "BARREL_OFFLINE": "1", "EIA_API_KEY": ""}

    @property
    def geo(self) -> str:
        folders = [f.name for f in (self.site / "geo").iterdir()] if (self.site / "geo").exists() else []
        if len(folders) != 1:
            raise SystemExit("The map files are missing. Run the step geo first.")
        return folders[0]

    @property
    def saved(self) -> Path:
        folders = [f for f in (self.site / "snapshot").iterdir() if f.is_dir()] if (self.site / "snapshot").exists() else []
        if len(folders) != 1:
            raise SystemExit("The saved answers are missing. Run the step answers first.")
        return folders[0]

    def answer(self, key: str) -> Any:
        from answers import file_name

        return json.loads((self.saved / f"{file_name(key)}.json").read_bytes())

    def times(self) -> dict[str, Any]:
        """What ``status.json`` says. The dataset knows when it was made, and the daily update knows more."""
        meta = self.answer("/api/meta")
        last = {r["freq"]: r["period"] for r in meta["releases"]}
        made = datetime.strptime(meta["dataset_version"], "v%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        known = json.loads(self.status.read_text(encoding="utf-8")) if self.status else {}
        fetched = _utc(meta["retrieved_at"]) if meta.get("retrieved_at") else _utc(made.isoformat())
        return {
            "saved": self.saved.name, "dataset": meta["dataset_version"], "refreshed_at": known.get("refreshed_at") or fetched, "checked_at": known.get("checked_at") or fetched,
            "covers": {"week": last["W"], "month": last["M"]}, "failed": known.get("failed"), "built_at": _utc(datetime.now(timezone.utc).isoformat()), "commit": (os.environ.get("GITHUB_SHA") or "")[:12] or None,
        }

    def first_answers(self, screen: str) -> list[str]:
        """Addresses of the answers that a screen asks for when it opens with the usual market. Those that nobody saved are left out."""
        from answers import REQUESTS, _fill, file_name, request_key, usual

        first, place = json.loads(REQUESTS.read_text(encoding="utf-8"))["first"], usual(self.answer)
        names = [file_name(request_key(_fill(t, place))) for t in [*first["frame"], *first.get(screen, [])]]
        return [f"{self.base}snapshot/{self.saved.name}/{n}.json" for n in dict.fromkeys(names) if (self.saved / f"{n}.json").exists()]

    def page(self, shell: str, chunks: dict[str, Any], screens: dict[str, str], screen: str) -> str:
        """The page of one screen: its title, everything that it will ask for first, and the answer that every screen waits for."""
        label, about = _names(screen)
        link = lambda name, **more: f'<link {" ".join(f"{k}={chr(34)}{v}{chr(34)}" for k, v in {**more, "href": self.base + name}.items())}>'
        already = set(re.findall(r'href="([^"]+)"', shell))
        # The figures come first, then the program of the map, so that the graphics chip starts early. The files of the map come last.
        files, first = _closure(chunks, [screens[screen], *([MAP] if screen in WITH_MAP and MAP in chunks else [])]), {"answers": self.first_answers(screen)}
        if screen in WITH_MAP and MAP in chunks:
            heavy = max((f for f in _closure(chunks, [MAP]) if f.endswith(".js")), key=lambda f: (self.site / f).stat().st_size)
            first |= {"after": self.base + heavy, "files": [f"{self.base}geo/{self.geo}/{f}" for f in FIRST_ON_THE_MAP if (self.site / "geo" / self.geo / f).exists()]}
        head = [
            f'<meta http-equiv="Content-Security-Policy" content="{policy(meta=True)}">', '<meta name="referrer" content="no-referrer">',
            f'<script type="application/json" id="barrel-first">{json.dumps(first)}</script>', f"<script>{EARLY}</script>",
            f'<meta name="description" content="{html.escape(about)}">', f'<meta name="barrel-saved" content="{self.saved.name}">', '<meta name="theme-color" content="#101316">',
            f'<meta property="og:title" content="{html.escape(label)} | BARREL">', f'<meta property="og:description" content="{html.escape(about)}">', '<meta property="og:type" content="website">',
        ]
        early = [
            *[link(f, rel="preload", **{"as": "font"}, type="font/woff2", crossorigin="") for f in _fonts(chunks)],
            *[link(f, rel="modulepreload", crossorigin="") for f in files if f.endswith(".js") and self.base + f not in already],
            *[link(f, rel="stylesheet", crossorigin="") for f in files if f.endswith(".css") and self.base + f not in already],
        ]
        meta = json.dumps(self.answer("/api/meta"), separators=(",", ":"), ensure_ascii=False).replace("<", "\\u003c")
        out = re.sub(r"<title>.*?</title>", f"<title>{html.escape(label)} | BARREL</title>", shell, count=1)
        out = out.replace('<meta charset="utf-8" />', '<meta charset="utf-8" />\n    ' + "\n    ".join(head), 1).replace("</head>", "  " + "\n    ".join(early) + "\n  </head>", 1)
        return out.replace('<div id="root"></div>', f'<div id="root"></div>\n    <noscript>BARREL is an application, so it needs JavaScript. The code and the documents are at {CODE}.</noscript>\n    <script type="application/json" id="barrel-meta">{meta}</script>', 1)


#: Fetches the first answers together with the program. An address that names another market or date asks for others. The files of the map follow
#: when its program is here: side by side they would hold up each other. ``siteFile`` in snapshot.ts picks the answers up. The policy names this script
#: by its fingerprint.
EARLY = """{const first=JSON.parse(document.getElementById("barrel-first").textContent),sent=window.barrelSent={},send=files=>{for(const h of files)(sent[h]=fetch(h)).catch(()=>{})};
if(!/[?&](p|r|f|at|asof|mode|scenario)=/.test(location.search))send(first.answers);
if(first.files)document.addEventListener("load",e=>{if(e.target.rel==="modulepreload"&&e.target.getAttribute("href")===first.after)send(first.files)},true)}"""
#: The module that draws the map, and the screens that open with it.
MAP, WITH_MAP = "src/map/MapStage.tsx", ("overview", "map")
#: What the map needs for its first picture, in the order in which it asks.
FIRST_ON_THE_MAP = ("hex/manifest.json.gz", "hex/heights.webp", "base/rivers.geojson.gz", "hex/level0.bin.gz", "hex/level1.bin.gz")


def program() -> dict[str, float]:
    """Every file of the calculations with the time of its last change. On a computer somebody may edit one while the site is built."""
    source = ROOT / "backend" / "barrel"
    return {f.relative_to(source).as_posix(): f.stat().st_mtime for f in source.rglob("*.py")}


def _names(screen: str) -> tuple[str, str]:
    """The label of a screen and the sentence about it, from the file that puts it into the navigation."""
    text = (FRONTEND / "src" / "workspaces" / screen / "meta.ts").read_text(encoding="utf-8")
    found = {k: json.loads(m[1]) for k in ("label", "about") if (m := re.search(rf'\b{k}:\s*("(?:[^"\\]|\\.)*")', text))}
    return found.get("label", "BARREL"), found.get("about", "Physical petroleum markets of the United States")


def _closure(chunks: dict[str, Any], parts: list[str]) -> list[str]:
    """The files of some modules and of everything that they import at once, in the order of loading."""
    out: dict[str, None] = {}

    def add(key: str) -> None:
        c = chunks[key]
        if c["file"] in out:
            return
        out[c["file"]] = None
        for f in c.get("css", []):
            out[f] = None
        for k in c.get("imports", []):
            add(k)

    for p in parts:
        add(p)
    return list(out)


def _fonts(chunks: dict[str, Any]) -> list[str]:
    """The three weights that the page waits for before it draws, see main.tsx."""
    names = {c["file"] for c in chunks.values()} | {a for c in chunks.values() for a in c.get("assets", [])}
    return sorted(n for n in names if re.search(r"ibm-plex-sans-condensed-latin-(400|500|600)-normal[^/]*\.woff2$", n))


# -- headers -----------------------------------------------------------------------------------------------------------
def policy(meta: bool = False) -> str:
    """What the page may load: files of this site, and nothing else. The engine is WebAssembly, so that is allowed. Charts set the ``style`` of single elements."""
    rules = [
        "default-src 'none'", f"script-src 'self' 'wasm-unsafe-eval' 'sha256-{base64.b64encode(hashlib.sha256(EARLY.encode()).digest()).decode()}'", "style-src 'self'", "style-src-attr 'unsafe-inline'", "img-src 'self' data: blob:", "font-src 'self'", "connect-src 'self'",
        "worker-src 'self'", "manifest-src 'self'", "base-uri 'none'", "form-action 'none'",
    ]
    return "; ".join(rules if meta else [*rules, "frame-ancestors 'none'"])             # a page cannot forbid frames by itself, so only the header does


def headers() -> str:
    """The file ``_headers`` for Cloudflare. It applies rules in the order of their addresses, and joins two values for one header unless the first is taken away."""
    return f"""# Written by tools/site/build_site.py. Cloudflare reads this file; GitHub Pages does not, so the pages carry the policy as well.
/*
  Content-Security-Policy: {policy()}
  Referrer-Policy: no-referrer
  X-Content-Type-Options: nosniff
  X-Frame-Options: DENY
  Cross-Origin-Opener-Policy: same-origin
  Cross-Origin-Resource-Policy: same-origin
  Strict-Transport-Security: max-age=31536000
  Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=(), browsing-topics=()

# These names change with their content.
/assets/*
  Cache-Control: {KEEP}
/engine/*
  Cache-Control: {KEEP}
/geo/*
  Cache-Control: {KEEP}
/snapshot/*
  Cache-Control: {KEEP}

# These do not.
/engine/manifest.json
  ! Cache-Control
  Cache-Control: no-cache
/snapshot/status.json
  ! Cache-Control
  Cache-Control: no-cache
"""


ROBOTS = "User-agent: *\nDisallow: /snapshot/\nDisallow: /engine/\nDisallow: /geo/\n"


# -- status ------------------------------------------------------------------------------------------------------------
def _utc(text: str) -> str:
    return datetime.fromisoformat(text).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write_status(site: Path, **changes: Any) -> dict[str, Any]:
    """Change ``snapshot/status.json`` of a site and nothing else. For a run without new data: ``write_status(site, checked_at="…", failed=None)``."""
    path = site / "snapshot" / "status.json"
    now = {**(json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}), **changes}
    unknown = set(now) - {"saved", "dataset", "refreshed_at", "checked_at", "covers", "failed", "built_at", "commit"}
    if unknown:
        raise ValueError(f"status.json has no {', '.join(sorted(unknown))}. SiteStatus in frontend/src/api/snapshot.ts lists its fields.")
    draft = path.with_suffix(".new")
    draft.write_text(json.dumps(now, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    os.replace(draft, path)
    return now


# -- checks ------------------------------------------------------------------------------------------------------------
def missing_files(site: Path, base: str) -> list[str]:
    """Every address in a page must have a file behind it."""
    out = []
    for page in site.glob("*.html"):
        text = page.read_text(encoding="utf-8").split('<script type="application/json"')[0]
        for address in re.findall(r'(?:href|src)="([^"]+)"', text):
            if not address.startswith(base) or not (site / address.removeprefix(base)).is_file():
                out.append(f"{page.name} names {address}, and there is no such file")
    return out


def too_much(site: Path) -> list[str]:
    files = [f for f in site.rglob("*") if f.is_file()]
    size = sum(f.stat().st_size for f in files)
    out = [f"{f.relative_to(site).as_posix()} has {f.stat().st_size / 2**20:.1f} MiB. Cloudflare allows 25 for one file" for f in files if f.stat().st_size > MOST_BYTES]
    if len(files) > MOST_FILES:
        out.append(f"{len(files):,} files. Cloudflare allows {MOST_FILES:,} for one version")
    if size > MOST_IN_ALL:
        out.append(f"{size / 1e9:.2f} GB. GitHub Pages allows 1 GB for a site")
    print(f"   {len(files):,} files, {size / 1e6:.0f} MB")
    return out


def leaks(site: Path) -> list[str]:
    """Keys from .env and paths of a home folder, also inside packed files."""
    keys, out = secrets(), []
    for f in site.rglob("*"):
        if f.is_file():
            data = f.read_bytes()
            out += problems(f.relative_to(site).as_posix(), gzip.decompress(data) if f.suffix == ".gz" and data[:2] == b"\x1f\x8b" else data, keys)
    return out


# -- the build ---------------------------------------------------------------------------------------------------------
@contextlib.contextmanager
def timed(step: str) -> Iterator[None]:
    start = time.monotonic()
    print(f"{step}", flush=True)
    yield
    print(f"   {time.monotonic() - start:.0f} s", flush=True)


def build(out: Path, base: str = "/", data: Path | None = None, status: Path | None = None, workers: int | None = None, only: list[str] | None = None, trial: bool = False) -> None:
    """Make the site beside ``out`` and put it there at the end. ``only`` repeats single steps in the finished folder."""
    site = out if only else out.with_name(f"{out.name}-new")
    if only and not out.exists():
        raise SystemExit(f"There is no site in {out} yet. Build it once without --only.")
    if not only:
        shutil.rmtree(site, ignore_errors=True)
    site.mkdir(parents=True, exist_ok=True)
    if only and NAMED_BY_THE_PAGES & set(only):
        only = [*only, "interface", "pages"]
    b = Build(site, base, data, status, workers, trial)
    if only and not data:
        b.data = out.with_name(f"{out.name}-new-data")                 # the data that the whole build left there
    for step in STEPS:
        if not only or step in only:
            with timed(step):
                getattr(b, f"make_{step}")()
    if not only:
        old = out.with_name(f"{out.name}-old")
        shutil.rmtree(old, ignore_errors=True)
        if out.exists():
            os.replace(out, old)
        os.replace(site, out)
        shutil.rmtree(old, ignore_errors=True)
    print(f'The site is in {out}. To look at it: python tools/site/serve.py "{out}"' + ("" if b.base == "/" else f" --base {b.base.strip('/')} --host github"))


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, default=ROOT / "output" / "site")
    p.add_argument("--base", default="/", help="folder of the web address, such as barrel")
    p.add_argument("--data", type=Path, help="a finished public data folder. Without it, one is made from data/")
    p.add_argument("--status", type=Path, help="a file with refreshed_at, checked_at and failed, from the daily update")
    p.add_argument("--workers", type=int, help="processes that work out the saved answers, about 400 MB each")
    p.add_argument("--only", nargs="+", choices=STEPS, metavar="STEP", help=f"repeat only these steps in the finished folder: {', '.join(STEPS)}")
    p.add_argument("--trial", action="store_true", help="go on without the engine or the search for restricted figures. Not for publication")
    args = p.parse_args()
    build(args.out, args.base, args.data, args.status, args.workers, args.only, args.trial)
    return 0


if __name__ == "__main__":
    sys.exit(main())
