"""Write the table "State of the project" in README.md. Every figure in it comes from a file or a command, not from memory.

    ./.venv/Scripts/python.exe -X utf8 tools/readme_facts.py           the data and the ledger. The line about the tests stays as it is
    ./.venv/Scripts/python.exe -X utf8 tools/readme_facts.py --test    also run every test, and write down how many passed

Run it before a publication. With ``--test`` it takes some minutes and stops if a test fails.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
START, END = "<!-- facts: tools/readme_facts.py writes this table -->", "<!-- end of facts -->"
MONTHS = "January February March April May June July August September October November December".split()


def day(d: date) -> str:
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def data() -> str:
    """What the checks of the live dataset say."""
    folder = ROOT / "data" / "curated"
    checks = json.loads((folder / (folder / "CURRENT").read_text(encoding="utf-8").strip() / "build_report.json").read_text(encoding="utf-8"))["checks"]
    passed, warned = sum(c["ok"] for c in checks), [c["name"] for c in checks if not c["ok"]]
    closed = re.search(r"([\d.]+%) of (\d+)", next(c["detail"] for c in checks if c["name"] == "monthly balances close within rounding"))
    rest = f". Only a warning is left: \"{warned[0]}\"" if len(warned) == 1 else f". {len(warned)} warnings are left" if warned else ""
    shorter = "A first start runs fewer checks, because some compare with an earlier dataset"
    return f"{passed} of {len(checks)} checks pass{rest}. {closed[1]} of {int(closed[2]):,} monthly balances close within rounding. {shorter}"


def record() -> str:
    """How many estimates were written down before a report, and how many of them have an outcome."""
    lines = lambda name: [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()] if (path := ROOT / "data" / "ledger" / name).exists() else []
    made, known = lines("forecasts.jsonl"), lines("outcomes.jsonl")
    since = date.fromisoformat(min(x["created_at"] for x in made)[:10])
    return f"Trained, and tested on later years. The live record began on {day(since)}: {len(made)} estimates, {len(known) or 'none'} with an outcome yet"


def tests() -> str:
    """Run every test and count. A failed test stops the script."""
    def passed(command: list[str], folder: Path, pattern: str) -> int:
        done = subprocess.run(command, cwd=folder, capture_output=True, text=True, encoding="utf-8", errors="replace", shell=command[0] == "npx" and sys.platform == "win32")
        said = re.sub(r"\x1b\[[0-9;]*m", "", done.stdout)
        if done.returncode:
            raise SystemExit("A test failed, so README.md stays as it is:\n" + "\n".join((said + done.stderr).splitlines()[-25:]))
        return int(re.findall(pattern, said)[-1])

    server = passed([sys.executable, "-X", "utf8", "-m", "pytest", "backend/tests", "-q", "-p", "no:cacheprovider"], ROOT, r"(\d+) passed")
    screens = passed(["npx", "vitest", "run"], ROOT / "frontend", r"Tests\s+(\d+) passed")
    return f"{server:,} tests of the calculations and the server and {screens:,} of the interface passed on {day(date.today())}"


def table(old: str, run: bool) -> str:
    kept = re.search(r"^\| Tests \| (.+?) \|", old, re.M)
    rows = [
        ("Local application", "Every screen opens and works. The research assistant can still misread a question about a refinery that stops. Ask it on the screen *Scenarios*", "`.\\start.cmd`"),
        ("Data", data(), "*Data and methods*, tab *Checks*"),
        ("Forecasts", record(), "[MODEL_VALIDATION.md](MODEL_VALIDATION.md)"),
        ("Tests", tests() if run else kept[1] if kept else "Not counted yet", "`./test.ps1`"),
        ("Website and daily update", "Built and tested on one computer, not published yet", "[docs/OPERATIONS.md](docs/OPERATIONS.md)"),
    ]
    site = re.search(r"^\| Website and daily update \| (.+?) \|", old, re.M)          # a person decides when it is online
    return "\n".join(["| Part | State | How to check it |", "|---|---|---|", *(f"| {part} | {site[1] if site and part.startswith('Website') else state} | {how} |" for part, state, how in rows)])


def main() -> int:
    p = argparse.ArgumentParser(description="Write the state of the project into README.md.")
    p.add_argument("--test", action="store_true", help="run every test and count")
    args = p.parse_args()
    text = README.read_text(encoding="utf-8")
    if text.count(START) != 1 or text.count(END) != 1:
        raise SystemExit("README.md has lost the two marks around the table. Bring them back from the history.")
    before, rest = text.split(START)
    old, after = rest.split(END)
    new = table(old, args.test)
    README.write_text(f"{before}{START}\n\nOn {day(date.today())}:\n\n{new}\n\n{END}{after}", encoding="utf-8", newline="\n")
    print(new)
    return 0


if __name__ == "__main__":
    sys.exit(main())
