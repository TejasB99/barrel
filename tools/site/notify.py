"""Tell the owner how a run ended: one issue on GitHub for each workflow, and only while something is wrong.

    NEEDS='{"refresh": {"result": "failure", "outputs": {"step": "...", "reason": "..."}}}' python tools/site/notify.py

The last job of a workflow calls this with the results of the other jobs. The first failure opens an issue and assigns it to the
owner of the repository. GitHub sends a mail for that. While the issue is open, a new failure adds a comment; the same failure as
before adds one comment a day at most, so that a long outage does not fill a mailbox. The next success closes the issue.

A run can also succeed and still leave a warning, for example that a small source did not answer. That goes the same way, with
other words. The issue itself keeps the count, in a line that readers do not see.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import releases as R  # noqa: E402
from notes import redact, summary, utc  # noqa: E402

BOT = "github-actions[bot]"
QUIET = timedelta(hours=20)                 # the same failure is told again after this time
MARK = re.compile(r"<!-- barrel (\{.*?\}) -->")
GUIDE = "docs/OPERATIONS.md"

#: What a failure means for readers, by the file name of the workflow.
MEANING = {
    "update-data.yml": "The site still shows the last good figures. If new figures were there and could not be used, the page says that the last refresh failed.",
    "deploy.yml": "The site still shows the program from before. The daily update of the figures goes on.",
    "train.yml": "The models in use stay as they are.",
}


@dataclass(frozen=True)
class Outcome:
    failed: bool
    step: str
    text: str                               # the reason of a failure, or the warnings

    @property
    def fine(self) -> bool:
        return not self.failed and not self.text


def outcome(needs: dict[str, dict[str, Any]], github: R.GitHubStore, run: str, attempt: str) -> Outcome:
    """How the other jobs ended. A job that stopped without a word is looked up at GitHub: it knows the step at least."""
    broken = {name: job for name, job in needs.items() if job["result"] not in ("success", "skipped")}
    if not broken:
        warnings = dict.fromkeys(w for job in needs.values() if (w := (job.get("outputs") or {}).get("warnings", "").strip()))
        return Outcome(False, "", " ".join(warnings))
    for job in broken.values():
        told = job.get("outputs") or {}
        if told.get("step"):
            return Outcome(True, told["step"], told.get("reason") or "The log says more.")
    return _looked_up(github, run, attempt) or Outcome(True, next(iter(broken)), "This part stopped before it could say why. The log says more.")


def _looked_up(github: R.GitHubStore, run: str, attempt: str) -> Outcome | None:
    try:
        jobs = github.api(f"/actions/runs/{run}/attempts/{attempt}/jobs?per_page=100")["jobs"]
    except (R.Refused, ValueError, KeyError):
        return None                         # the message must go out even if GitHub does not answer this question
    for job in jobs:
        if job.get("conclusion") in (None, "success", "skipped", "neutral"):
            continue
        step = next((s["name"] for s in job.get("steps", []) if s.get("conclusion") in ("failure", "cancelled", "timed_out")), job["name"])
        why = "It ended with an error. The log says more." if job["conclusion"] == "failure" else "It took longer than the time limit, or GitHub stopped it."
        return Outcome(True, step, why)
    return None


def _quiet(text: str) -> str:
    """Text from a log, without calling anybody by name and without a hidden line of its own."""
    return redact(text).replace("@", "@\u200b").replace("<!--", "<! --")


def body(found: Outcome, workflow: str, run_address: str, now: datetime, times: int, told: datetime, key: str, first: str) -> str:
    """The text of the issue. The hidden last line is for the next run."""
    state = json.dumps({"workflow": workflow, "times": times, "told": utc(told), "key": key, "first": first})
    if found.failed:
        lines = [f"**What failed:** {found.step}", "", f"**Why:** {_quiet(found.text)}", "", f"**The run:** {run_address}", "",
                 f"**What this means:** {MEANING.get(workflow, 'Nothing that is in use changed.')}", "",
                 f"**What to do:** Often nothing. The next run tries again, and this issue closes itself when it works. If it fails for longer than a day, read \"When something fails\" in {GUIDE}."]
    else:
        lines = ["The run succeeded, but something needs a look.", "", f"**What:** {_quiet(found.text)}", "", f"**The run:** {run_address}", "",
                 f"This issue closes itself after a run without a warning. {GUIDE} explains the messages."]
    lines += ["", f"Seen {times} {'time' if times == 1 else 'times'}, first on {_words(first)}, last on {_words(utc(now))}.", "", f"<!-- barrel {state} -->"]
    return "\n".join(lines)


def _words(moment: str) -> str:
    at = datetime.fromisoformat(moment)
    return f"{at.day} {at:%B %Y, %H:%M} UTC"


def tell(found: Outcome, github: R.GitHubStore, workflow: str, title: str, owner: str, run_address: str, now: datetime) -> str:
    """Open, extend or close the issue of this workflow. Returns what was done, in one sentence."""
    issue, state = _open_issue(github, workflow)
    if found.fine:
        if issue is None:
            return "Everything is fine, and no issue is open."
        github.send("POST", f"/issues/{issue['number']}/comments", {"body": f"This works again: {run_address}"})
        github.send("PATCH", f"/issues/{issue['number']}", {"state": "closed", "state_reason": "completed"})
        return f"Issue {issue['number']} is closed, because the run succeeded."
    heading = f"{title}: the last run failed" if found.failed else f"{title}: something needs a look"
    key = hashlib.sha256(f"{found.failed}{found.step}{re.sub(r'[0-9]+', '#', found.text)}".encode()).hexdigest()[:16]
    if issue is None:
        text = body(found, workflow, run_address, now, 1, now, key, utc(now))
        made = github.send("POST", "/issues", {"title": heading, "body": text, "assignees": [owner]})
        return f"Issue {made['number']} is open."
    times, told = int(state.get("times", 1)) + 1, datetime.fromisoformat(state["told"])
    again = key != state.get("key") or now - told >= QUIET
    if again:
        what = f"{found.step} failed. {_quiet(found.text)}" if found.failed else _quiet(found.text)
        github.send("POST", f"/issues/{issue['number']}/comments", {"body": f"{'Failed again' if found.failed else 'Again'}: {what}\n\n{run_address}"})
    github.send("PATCH", f"/issues/{issue['number']}", {"title": heading, "body": body(found, workflow, run_address, now, times, now if again else told, key, state.get("first", utc(now)))})
    return f"Issue {issue['number']} was open already" + (" and has a new comment." if again else ". It is the same problem, so only the count went up.")


def _open_issue(github: R.GitHubStore, workflow: str) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """The open issue that an earlier run made for this workflow. Nobody else's issue counts, whatever it says."""
    for issue in github.api("/issues?state=open&sort=created&direction=desc&per_page=100"):
        found = MARK.search(issue.get("body") or "")
        if issue["user"]["login"] != BOT or not found:
            continue
        try:
            state = json.loads(found[1])
        except ValueError:
            continue
        if state.get("workflow") == workflow:
            return issue, state
    return None, {}


def main() -> int:
    e = os.environ
    repository, run, attempt = e["GITHUB_REPOSITORY"], e["GITHUB_RUN_ID"], e.get("GITHUB_RUN_ATTEMPT", "1")
    github = R.GitHubStore(repository)
    workflow = e["GITHUB_WORKFLOW_REF"].split("@")[0].rsplit("/", 1)[-1]        # owner/name/.github/workflows/update-data.yml@refs/heads/main
    found = outcome(json.loads(e["NEEDS"]), github, run, attempt)
    done = tell(found, github, workflow, e["GITHUB_WORKFLOW"], e["GITHUB_REPOSITORY_OWNER"], f"{e.get('GITHUB_SERVER_URL', 'https://github.com')}/{repository}/actions/runs/{run}", datetime.now(timezone.utc))
    print(done)
    summary(done)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
