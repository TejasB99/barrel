"""Run a memory-hungry command, a limited number at a time across the whole machine.

    python tools/heavy.py -- npm run build
    python tools/heavy.py -- ./.venv/Scripts/python.exe -m pytest backend/tests/test_flows.py

Browser tests, frontend builds and model training each need several hundred megabytes. Running many at once makes a
laptop swap and slows everything down. This wrapper waits for a free slot, runs the command, then releases the slot.

There are three lanes, so different kinds of work do not wait for each other. Commands that use the project's own
Python (.venv) take the lane "python". Interface tests, type checks and builds (npx, npm, node) take the lane "node".
Everything else takes the lane "browser". In each lane the oldest command goes first. Slots and places in the queue are operating-system file locks, so they are
freed even if a command crashes.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

FOLDER = Path(tempfile.gettempdir()) / "barrel-heavy-slots"
#: How many commands of each lane may run at once. A test of the calculations needs about 250 MB, a browser about 500 MB.
SLOTS = {"browser": 3, "node": 2, "python": 4}
#: The name of a lane in the file names. A new name starts a new queue, for example after a change of the numbers above.
FILES = {"browser": "screen", "node": "node", "python": "python"}
#: A script whose name contains one of these words only builds or tests the interface. It needs no browser.
NODE_WORDS = ("vitest", "build_only", "tsc")
#: What the publication of the site waits for goes first.
FIRST_WORDS = ("tools/site", "/site/", "audit_public", "browser_tests.py done")
#: Work that waited in a queue should not then wait for the processor as well. Windows does not pass this level on to child programs by itself.
PRIORITY = getattr(subprocess, "ABOVE_NORMAL_PRIORITY_CLASS", 0)


def try_lock(handle) -> bool:
    handle.seek(0)
    try:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def lane_of(command: list[str]) -> str:
    if any(".venv" in part for part in command):
        return "python"
    return "node" if command[0] in {"npx", "npm", "node"} or any(word in part for part in command for word in NODE_WORDS) else "browser"


def first_in_queue(lane: str) -> Path | None:
    """The oldest ticket whose owner still runs. Tickets of commands that ended without cleaning up are removed."""
    for ticket in sorted(FOLDER.glob(f"{lane}-queue-*.ticket")):
        try:
            with open(ticket, "a+") as handle:
                if not try_lock(handle):
                    return ticket
            ticket.unlink(missing_ok=True)
        except OSError:
            return ticket
    return None


def wait_for_slot(lane: str, slots: int, seconds: float, ahead: bool = False):
    """An open, locked slot file, or None when the time is over. ``ahead`` puts the ticket before those of the last two hours."""
    mine = FOLDER / f"{lane}-queue-{time.time_ns() - ahead * 7_200 * 10**9}-{os.getpid()}.ticket"
    deadline = time.monotonic() + seconds
    with open(mine, "a+") as place:
        try_lock(place)
        try:
            while True:
                if first_in_queue(lane) in (mine, None):
                    for i in range(slots):
                        handle = open(FOLDER / f"{lane}-place{i}", "a+")
                        if try_lock(handle):
                            return handle
                        handle.close()
                if time.monotonic() > deadline:
                    return None
                time.sleep(1.5)
        finally:
            place.close()
            with contextlib.suppress(OSError):      # another command may be reading this ticket now; it then removes it itself
                mine.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--slots", type=int, help="how many commands may run at once in this lane (default: 3 browsers, 2 interface builds or tests, 4 Python programs)")
    parser.add_argument("--lane", choices=sorted(SLOTS), help="which lane to use (default: decided from the command)")
    parser.add_argument("--wait", type=int, default=540, help="seconds to wait for a slot before giving up")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("no command given")

    FOLDER.mkdir(exist_ok=True)
    lane = args.lane or lane_of(command)
    slot = wait_for_slot(FILES[lane], args.slots or SLOTS[lane], args.wait, any(word in part.replace("\\", "/") for part in command for word in FIRST_WORDS))
    if slot is None:
        print(f"heavy.py: no free slot after {args.wait}s", file=sys.stderr)
        return 75
    with slot:
        return subprocess.run(command, shell=os.name == "nt" and command[0] in {"npm", "npx"}, creationflags=PRIORITY).returncode


if __name__ == "__main__":
    raise SystemExit(main())
