"""Pack BARREL into one zip file that opens on another computer without downloading data.

    python tools/package_demo.py                 build output/package/barrel-demo-<data date>.zip
    python tools/package_demo.py --with-python-packages   add the Python packages, so it installs offline
    python tools/package_demo.py --test ZIP      unpack a zip in a temporary folder, start it and check it

The file list below names what goes in. Everything else stays out: keys, downloaded raw files, saved
work and personal settings. The script stops if a packed file holds a key or the path of a home folder.
It adds DATA_NOTICE.txt: whose data the copy holds, and what a receiver may do with it.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "package"

#: Documents for a reader. Plans and working notes stay at home: `.gitignore` names the public documents, and a test compares the two lists.
DOCUMENTS = ("README.md", "ARCHITECTURE.md", "METHODOLOGY.md", "DATA_SOURCES.md", "DATA_COVERAGE.md", "DATA_DICTIONARY.md", "MODEL_VALIDATION.md",
             "SCENARIO_ASSUMPTIONS.md", "LIMITATIONS.md", "DECISIONS.md", "ROADMAP.md", "THIRD_PARTY_NOTICES.md")
FILES = (
    *DOCUMENTS, "LICENSE", ".env.example", "requirements.txt", "requirements.lock.txt",
    "start.ps1", "start.cmd", "refresh.ps1", "refresh.cmd", "train.ps1", "train.cmd", "tools/scripts/common.ps1",
)
FOLDERS = {
    "backend/barrel": ("*.py", "*.json", "*.csv", "*.html", "*.css", "*.txt"),
    "docs/screenshots": ("*.png", "*.webp"),
    "frontend/dist": ("*",),
    "data/reference": ("*",),
    "data/geo": ("*",),
    "data/models": ("*",),
    "data/ledger": ("*",),
    "data/vintages": ("*",),
    "vendor/wheels": ("*.whl",),
}
# Old hillshade tiles of the first map design, build notes nobody needs at run time, and models that a training has not finished.
LEAVE_OUT = re.compile(r"(^|/)(__pycache__|\.pytest_cache)/|^data/geo/terrain/|^data/geo/build_state\.json$|^data/models/(.*/)?\.")
NOTICE = "DATA_NOTICE.txt"
PACKED_ALREADY = {".parquet", ".webp", ".png", ".woff2", ".whl", ".zip", ".gz"}


def secrets() -> list[bytes]:
    """Every value in .env that could be a key."""
    path = ROOT / ".env"
    if not path.exists():
        return []
    values = [line.partition("=")[2].strip().strip("\"'") for line in path.read_text(encoding="utf-8").splitlines() if "=" in line and not line.lstrip().startswith("#")]
    return [v.encode() for v in values if len(v) >= 12]


def chosen() -> list[Path]:
    """The files to pack, as paths under the project folder."""
    files = [ROOT / f for f in FILES if (ROOT / f).is_file()]
    for folder, patterns in FOLDERS.items():
        for pattern in patterns:
            files += [f for f in (ROOT / folder).rglob(pattern) if f.is_file()]
    current = ROOT / "data" / "curated" / "CURRENT"
    version = current.read_text(encoding="utf-8").strip()
    files += [current, *(f for f in (current.parent / version).rglob("*") if f.is_file())]
    unique = sorted(set(files))
    return [f for f in unique if not LEAVE_OUT.search(f.relative_to(ROOT).as_posix())]


def problems(name: str, data: bytes, keys: list[bytes]) -> list[str]:
    found = []
    if any(k in data for k in keys):
        found.append(f"{name} holds a key from .env")
    if Path(name).suffix not in PACKED_ALREADY and re.search(rb"[A-Za-z]:(\\\\|\\|/)+Users(\\\\|\\|/)+\w+", data):
        found.append(f"{name} names a home folder")
    return found


def notice() -> str:
    """What the receiver may do with the data in this copy, from the register of sources."""
    register = json.loads((ROOT / "data" / "reference" / "dataset_registry.json").read_text(encoding="utf-8"))["datasets"]
    used = [d for d in register if d["status"] == "in_use"]
    ask = [d for d in used if d["commercial_redistribution"] in ("restricted", "unknown") and d["raw_source"]]      # BARREL downloads these, so the copy holds them
    credits = dict.fromkeys(d["attribution_text"] for d in used if d["commercial_redistribution"] == "yes_with_attribution")
    return "\n".join([
        "The data in this copy of BARREL", "",
        f"Most figures are public. This copy holds the data of {data_date()} and does not update itself. No lawyer has checked these notes.", "",
        "Ask the owner before you pass these on or sell a product that shows them:", "",
        *(line for d in ask for line in (f"* {d['name']}. Owner: {d['publisher']}", f"  {d['licence']}", f"  Terms: {d['licence_url']}", "")),
        "Keep these credits when you pass the rest on:", "", *(f"* {c}" for c in credits), "",
        "The screen Data and methods gives the licence of every source. The file data/reference/dataset_registry.json holds the same facts.", ""])


def data_date() -> str:
    version = (ROOT / "data" / "curated" / "CURRENT").read_text(encoding="utf-8").strip()
    return f"{version[1:5]}-{version[5:7]}-{version[7:9]}"


def fetch_wheels() -> None:
    target = ROOT / "vendor" / "wheels"
    target.mkdir(parents=True, exist_ok=True)
    python = ROOT / ".venv" / "Scripts" / "python.exe"
    subprocess.run(
        [str(python), "-m", "pip", "--isolated", "download", "--quiet", "--disable-pip-version-check", "--only-binary", ":all:",
         "--index-url", "https://pypi.org/simple", "-d", str(target), "-r", str(ROOT / "requirements.lock.txt")],
        check=True,
    )


def build(with_packages: bool) -> Path:
    if not (ROOT / "frontend" / "dist" / "index.html").exists():
        raise SystemExit("The interface is not built. Run ./package.ps1, which builds it first.")
    if with_packages:
        fetch_wheels()
    keys, bad = secrets(), []
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / f"barrel-demo-{data_date()}.zip"
    draft = target.with_suffix(".part")
    files, size = chosen(), 0
    with zipfile.ZipFile(draft, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in files:
            name, data = f.relative_to(ROOT).as_posix(), f.read_bytes()
            if not with_packages and name.startswith("vendor/"):
                continue
            bad += problems(name, data, keys)
            size += len(data)
            z.writestr(zipfile.ZipInfo.from_file(f, f"barrel/{name}"), data, zipfile.ZIP_STORED if f.suffix in PACKED_ALREADY else zipfile.ZIP_DEFLATED)
        z.writestr(f"barrel/{NOTICE}", notice())
    if bad:
        draft.unlink()
        raise SystemExit("Not packed:\n  " + "\n  ".join(bad[:20]))
    os.replace(draft, target)
    print(f"  {target}\n  {len(files):,} files, {size / 1e6:,.0f} MB, {target.stat().st_size / 1e6:,.0f} MB as a zip")
    return target


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def get(url: str, timeout: float = 30) -> bytes:
    with urllib.request.urlopen(url, timeout=timeout) as r:  # noqa: S310 - this computer only
        return r.read()


def test(package: Path) -> int:
    """Start the package the way a reader would, without internet data, and ask it real questions."""
    with tempfile.TemporaryDirectory(prefix="barrel-demo-", ignore_cleanup_errors=True) as folder:
        with zipfile.ZipFile(package) as z:
            z.extractall(folder)
        home, port = Path(folder) / "barrel", free_port()
        env = {k: v for k, v in os.environ.items() if not k.startswith(("BARREL_", "EIA_"))}
        started, note = time.perf_counter(), Path(folder) / "start.log"
        log = note.open("wb")
        server = subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(home / "start.ps1"), "-Port", str(port), "-NoBrowser", "-Offline"],
            env=env, stdout=log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
        )
        base, meta = f"http://127.0.0.1:{port}", None
        while time.perf_counter() - started < 600 and server.poll() is None:
            try:
                meta = json.loads(get(f"{base}/api/meta", 3))
                break
            except OSError:
                time.sleep(1)
        try:
            if meta is None:
                print("  The package did not start.\n", note.read_text(encoding="utf-8", errors="replace")[-2000:])
                return 1
            print(f"  Started in {time.perf_counter() - started:.0f} s. App {meta['app_version']}.")
            page = get(base)
            checks = {"interface": b"<div id=" in page}
            for path in ("/api/balance?product=DISTILLATE&region=P1", "/api/map/refineries", "/api/brief", "/geo/hex/manifest.json"):
                try:
                    checks[path] = len(get(base + path)) > 100
                except OSError as e:
                    checks[path] = False
                    print(f"  {path}: {e}")
            for name, ok in checks.items():
                print(f"  {'ok  ' if ok else 'FAIL'} {name}")
            return 0 if all(checks.values()) else 1
        finally:
            # Ctrl+Break reaches the script and the server it started, and nothing else.
            server.send_signal(signal.CTRL_BREAK_EVENT)
            try:
                server.wait(20)
            except subprocess.TimeoutExpired:
                server.terminate()
            log.close()


def main() -> int:
    p = argparse.ArgumentParser(description="Pack BARREL for another computer.")
    p.add_argument("--with-python-packages", action="store_true", help="add the Python packages (about 200 MB), so the first start needs no internet")
    p.add_argument("--test", metavar="ZIP", type=Path, help="start a finished package and check it")
    args = p.parse_args()
    if args.test:
        return test(args.test)
    build(args.with_python_packages)
    return 0


if __name__ == "__main__":
    sys.exit(main())
