"""Measure the server: how much memory it takes while people use it, and which calls are slow.

    ./.venv/Scripts/python.exe tools/measure_api.py                    every endpoint twice from an empty memory, then 2,000 varied calls
    ./.venv/Scripts/python.exe tools/measure_api.py --calls 300        a shorter run
    ./.venv/Scripts/python.exe tools/measure_api.py --calls 0          only the first and second calls
    ./.venv/Scripts/python.exe tools/measure_api.py --backend FOLDER   another copy of the code, to compare two versions

The script starts its own copy of the server on port 8799 and stops it at the end, also after an error. It never calls
an endpoint that saves a file. The result goes to ``data/work/api-measurement.json``.

Two times are given for a call. *Waiting* is what a person notices, and it grows when other programs keep the computer
busy. *Work* is the processor time of the server alone, so two runs can be compared even on a busy computer.
"""

from __future__ import annotations

import argparse
import ctypes
import gzip
import json
import os
import socket
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from api_calls import Call, Calls  # noqa: E402

PYTHON = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
#: The server, plus one thread that listens to this script. "fresh" forgets everything that was worked out, as a new dataset does. The server ends when the script ends.
#: They talk over a local connection, because on Windows a thread that waits for standard input stops numpy and pyarrow from loading. The calls stay out of the request log.
SERVER = """
import gc, os, socket, sys, threading
def listen(talk):
    from barrel.store import repo
    print(os.getpid(), file=talk, flush=True)
    for line in talk:
        with repo._repo_lock:
            repo._repo = None
        gc.collect()
        print("done", file=talk, flush=True)
    os._exit(0)
import uvicorn
from barrel.api.main import create_app
app = create_app()
threading.Thread(target=listen, args=(socket.create_connection(("127.0.0.1", int(sys.argv[2]))).makefile("rw"),), daemon=True).start()
uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]), log_level="warning")
"""


class Server:
    """This script's own copy of the server."""

    def __init__(self, port: int, backend: Path):
        self.base = f"http://127.0.0.1:{port}"
        with socket.create_server(("127.0.0.1", 0)) as door:
            door.settimeout(300)
            self.process = subprocess.Popen([str(PYTHON), "-X", "utf8", "-c", SERVER, str(port), str(door.getsockname()[1])], cwd=backend, stdin=subprocess.DEVNULL,
                                            env={"BARREL_DATA_DIR": str(ROOT / "data"), **os.environ})
            self.line = door.accept()[0]
        self.talk = self.line.makefile("rw")
        self.pid = int(self.talk.readline())                 # the .venv's python.exe starts a second process, and that one is the server
        self.handle = ctypes.windll.kernel32.OpenProcess(0x1010, False, self.pid) if os.name == "nt" else None

    def __enter__(self) -> "Server":
        for _ in range(60):
            try:
                self.send(Call("GET /api/openapi.json", "/api/openapi.json"))
                return self
            except urllib.error.URLError:
                time.sleep(0.5)
        self.__exit__()
        raise SystemExit("The server did not start.")

    def __exit__(self, *_) -> None:
        self.talk.close()
        self.line.shutdown(socket.SHUT_RDWR)
        self.process.wait(30)

    def fresh(self) -> None:
        """Forget every result, as after a refresh, and load the dataset again."""
        print("fresh", file=self.talk, flush=True)
        self.talk.readline()
        self.send(Call("GET /api/data/refresh", "/api/data/refresh"))

    def send(self, call: Call) -> tuple[int, bytes]:
        data = json.dumps(call.body).encode() if call.body is not None else None
        headers = {"Accept-Encoding": "gzip", **({"Content-Type": "application/json"} if data else {})}          # as a browser asks
        request = urllib.request.Request(self.base + call.path, data=data, method=call.endpoint.split()[0], headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=300) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def get(self, path: str):
        answer = self.send(Call(f"GET {path}", path))[1]
        return json.loads(gzip.decompress(answer) if answer.startswith(b"\x1f\x8b") else answer)

    def timed(self, call: Call) -> dict:
        work, start = self.work(), time.perf_counter()
        status, answer = self.send(call)
        return {"status": status, "waiting": time.perf_counter() - start, "work": self.work() - work, "kb": len(answer) / 1000}

    # -- the operating system's figures for the server's process -----------------
    def memory(self) -> float:
        """Private memory in MB: what the server itself needs, without files that several programs share."""
        if os.name != "nt":
            return next(int(line.split()[1]) / 1000 for line in Path(f"/proc/{self.pid}/status").read_text().splitlines() if line.startswith("VmRSS"))
        numbers = (ctypes.c_size_t * 11)()                   # PROCESS_MEMORY_COUNTERS_EX. The last field is the private memory
        size = ctypes.sizeof(numbers) - ctypes.sizeof(ctypes.c_size_t)
        ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(self.handle), numbers, size)
        return numbers[9] / 1e6

    def work(self) -> float:
        """Processor time of the server so far, in seconds."""
        if os.name != "nt":
            fields = Path(f"/proc/{self.pid}/stat").read_text().rsplit(")", 1)[1].split()
            return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")
        times = (ctypes.c_uint64 * 4)()                      # created, ended, kernel, user: in units of 100 ns
        at = [ctypes.byref(times, 8 * i) for i in range(4)]
        ctypes.windll.kernel32.GetProcessTimes(ctypes.c_void_p(self.handle), *at)
        return (times[2] + times[3]) / 1e7


def first_and_second(server: Server, calls: Calls) -> list[dict]:
    """The call that a screen makes first, from an empty memory, and the same call again."""
    rows = []
    for endpoint in calls.endpoints():
        call = calls.few(endpoint, 1)[0]
        server.fresh()
        first, second = server.timed(call), server.timed(call)
        rows.append({"call": str(call), "first": first, "second": second})
        print(f"  {first['work']:7.2f} {first['waiting']:7.2f}   {second['work']:6.2f} {second['waiting']:6.2f}  {first['status']}  {call}", flush=True)
    return rows


def use(server: Server, calls: Calls, count: int, seed: int) -> dict:
    """Many varied calls. Says how the memory grows, after which endpoints, and how long the last calls take when they are repeated."""
    memory, grown, waits, sent, failed = [server.memory()], defaultdict(float), defaultdict(list), [], defaultdict(int)
    for i, call in enumerate(calls.varied(count, seed), 1):
        before, t = server.memory(), server.timed(call)
        grown[call.endpoint] += server.memory() - before
        waits[call.endpoint].append(t["work"])
        sent.append(call)
        if t["status"] >= 500:
            failed[str(call)] = t["status"]
        if i % 100 == 0:
            memory.append(server.memory())
            print(f"  {i:5d} calls  {memory[-1]:6.0f} MB", flush=True)
    again = {name: server.timed(c)["work"] for name, c in {str(c): c for c in sent[-200:]}.items()}        # as somebody does who goes back to what was on screen
    return {
        "memory_mb": [round(m) for m in memory], "grown_mb": {k: round(v) for k, v in sorted(grown.items(), key=lambda x: -x[1])},
        "work_median": {k: round(statistics.median(v), 3) for k, v in waits.items()}, "work_total": round(sum(map(sum, waits.values()))), "failed": failed,
        "repeat": {"calls": len(again), "median": statistics.median(again.values()), "slowest": sorted(((round(work, 2), name) for name, work in again.items()), reverse=True)[:10]},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--calls", type=int, default=2000, help="how many varied calls to make")
    parser.add_argument("--port", type=int, default=8799)
    parser.add_argument("--backend", type=Path, default=ROOT / "backend", help="the folder that holds the package barrel")
    parser.add_argument("--seed", type=int, default=1, help="another number gives other calls")
    parser.add_argument("--skip-first", action="store_true", help="leave out the first and second calls")
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "work" / "api-measurement.json")
    args = parser.parse_args()

    result: dict = {"measured_at": time.strftime("%Y-%m-%d %H:%M")}
    with Server(args.port, args.backend) as server:
        calls = Calls(server.get)
        result["start_mb"] = round(server.memory())
        print(f"Memory after the start: {result['start_mb']} MB")
        if not args.skip_first:
            print("First and second call of every endpoint, in seconds: work and waiting, twice")
            result["calls"] = first_and_second(server, calls)
            server.fresh()
        if args.calls:
            print(f"{args.calls} varied calls")
            result["use"] = use(server, calls, args.calls, args.seed)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=1), encoding="utf-8")

    slow = [r for r in result.get("calls", []) if r["first"]["work"] > 1.5 or r["second"]["work"] > 0.3]
    print(f"\n{len(slow)} endpoints work longer than 1.5 s on the first call or 0.3 s on the second:")
    for r in sorted(slow, key=lambda r: -r["first"]["work"]):
        print(f"  {r['first']['work']:6.2f} {r['second']['work']:6.2f}  {r['call']}")
    if "use" in result:
        u = result["use"]
        print(f"Memory: {result['start_mb']} MB at the start, {u['memory_mb'][-1]} MB after {args.calls} calls, {max(u['memory_mb'])} MB at most.")
        print("Grew most after:", ", ".join(f"{k} {v} MB" for k, v in list(u["grown_mb"].items())[:8]))
        print(f"Repeated calls: median {u['repeat']['median'] * 1000:.0f} ms of work, slowest {', '.join(f'{work} s {name}' for work, name in u['repeat']['slowest'][:5])}. Errors of the server: {dict(u['failed']) or 'none'}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
