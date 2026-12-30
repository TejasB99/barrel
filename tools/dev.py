"""Run the API and the interface's development server together, for work on BARREL itself.

    python tools/dev.py                  start both and stay running
    python tools/dev.py restart          restart the API after a change to backend code, and wait until it answers
    python tools/dev.py stop             stop both
    python tools/dev.py status           say what is running

One pair of servers serves everyone who is working on the project, which saves memory.
Commands reach the running copy through small files in ``data/work``, so nobody has to
stop a process they did not start. To use the finished application, run ``start.ps1``.

What the servers print goes to ``data/work/dev-api.log`` and ``dev-web.log``. The API also writes one line of JSON for each
request to ``data/work/logs/requests.jsonl``: its name, its duration and its result.
"""

from __future__ import annotations

import contextlib
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "data" / "work"
RESTART, STOP = WORK / "dev-restart", WORK / "dev-stop"
API_PORT, WEB_PORT = int(os.environ.get("BARREL_PORT", "8787")), 5173
API, WEB = f"http://127.0.0.1:{API_PORT}/api/meta", f"http://127.0.0.1:{WEB_PORT}/"
PYTHON = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
FULL = 2_000_000        # bytes. A log of this size makes room for a new one at the next start


def answers(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            return r.status == 200
    except urllib.error.HTTPError:
        return True         # it answered, even if the answer was an error
    except OSError:
        return False


def wait_for(url: str, seconds: float) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if answers(url):
            return True
        time.sleep(0.4)
    return False


def log_file(name: str):
    """What a server prints. A full file moves to ``NAME.1.log`` in place of the one before, so the logs never fill the disk."""
    path = WORK / f"{name}.log"
    if path.exists() and path.stat().st_size > FULL:
        with contextlib.suppress(PermissionError):      # the server that just stopped may still hold it. The next start tries again
            os.replace(path, WORK / f"{name}.1.log")
    return open(path, "a", encoding="utf-8")


def start_api() -> subprocess.Popen:
    log = log_file("dev-api")
    return subprocess.Popen([str(PYTHON), "-X", "utf8", "-m", "barrel.api.main", "--port", str(API_PORT)], cwd=ROOT / "backend", stdout=log, stderr=log)


def start_web() -> subprocess.Popen:
    log = log_file("dev-web")
    vite = ROOT / "frontend" / "node_modules" / "vite" / "bin" / "vite.js"
    return subprocess.Popen(["node", str(vite), "--port", str(WEB_PORT), "--strictPort", "--host", "127.0.0.1"], cwd=ROOT / "frontend", stdout=log, stderr=log)


def serve() -> int:
    if answers(API) or answers(WEB):
        print("Already running. Use: python tools/dev.py restart")
        return 0
    WORK.mkdir(parents=True, exist_ok=True)
    for f in (RESTART, STOP):
        f.unlink(missing_ok=True)
    api, web = start_api(), start_web()
    print(f"API {API_PORT}, interface {WEB_PORT}. Logs: data/work/dev-api.log and dev-web.log", flush=True)
    try:
        while not STOP.exists():
            if RESTART.exists():
                RESTART.unlink(missing_ok=True)
                api.terminate()
                api.wait(10)
                api = start_api()
            if api.poll() is not None:
                print("The API stopped. Starting it again in 5 seconds; see data/work/dev-api.log.", flush=True)
                time.sleep(5)
                api = start_api()
            if web.poll() is not None:
                print("The interface server stopped. Starting it again in 5 seconds; see data/work/dev-web.log.", flush=True)
                time.sleep(5)
                web = start_web()
            time.sleep(0.5)
    finally:
        for p in (api, web):
            p.terminate()
        STOP.unlink(missing_ok=True)
    print("Stopped.")
    return 0


def restart() -> int:
    if not answers(WEB):
        print("The development servers are not running.")
        return 1
    RESTART.touch()
    end = time.monotonic() + 15
    while RESTART.exists() and time.monotonic() < end:
        time.sleep(0.2)
    time.sleep(0.5)
    if not wait_for(API, 60):
        print("The API did not come back. Read data/work/dev-api.log.")
        return 1
    print("The API restarted.")
    return 0


def main() -> int:
    command = sys.argv[1] if len(sys.argv) > 1 else "serve"
    if command == "serve":
        return serve()
    if command == "restart":
        return restart()
    if command == "stop":
        STOP.touch()
        return 0
    if command == "status":
        print(f"API: {'running' if answers(API) else 'not running'}. Interface: {'running' if answers(WEB) else 'not running'}.")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
