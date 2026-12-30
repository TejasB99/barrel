"""What the daily update says to GitHub: releases, commits and the issue that tells the owner about a failure. No test calls GitHub."""

from __future__ import annotations

import base64
import json
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "site"))

import notes  # noqa: E402
import notify as N  # noqa: E402
import releases as R  # noqa: E402
import update as U  # noqa: E402

REPOSITORY = "owner/barrel"
NOW = datetime(2026, 12, 31, 15, 47, tzinfo=timezone.utc)


class FakeGitHub:
    """Stands in for the program ``gh`` and remembers what it was asked to do."""

    def __init__(self):
        self.calls: list[tuple[list[str], dict | str | None]] = []
        self.answers: dict[str, object] = {}
        self.trouble: list[str] = []                                # the next calls fail with these words
        self.issues: list[dict] = []
        self.naps: list[float] = []
        self.store = R.GitHubStore(REPOSITORY, run=self, sleep=self.naps.append)

    def __call__(self, command, input=None, **_):
        arguments = command[1:]
        body = json.loads(input) if input and arguments[0] == "api" else input
        self.calls.append((arguments, body))
        if self.trouble:
            return subprocess.CompletedProcess(command, 1, "", self.trouble.pop(0))
        answer = self._answer(arguments, body)
        return subprocess.CompletedProcess(command, 0, answer if isinstance(answer, str) else json.dumps(answer), "")

    def _answer(self, a, body):
        if a[:2] == ["api", "--method"]:
            return self._change(a[2], a[3].removeprefix(f"repos/{REPOSITORY}"), body)
        if a[0] == "api" and a[1].startswith(f"repos/{REPOSITORY}/issues?"):
            return [i for i in reversed(self.issues) if i["state"] == "open"]
        key = next((k for k in self.answers if " ".join(a).startswith(k)), None)
        return self.answers[key] if key else ""

    def _change(self, method, path, body):
        if (method, path) == ("POST", "/issues"):
            self.issues.append({"number": len(self.issues) + 1, "state": "open", "user": {"login": N.BOT}, "comments": [], **body})
            return self.issues[-1]
        if not path.startswith("/issues/"):
            return {"html_url": "https://github.com/owner/barrel/pull/9"}
        issue = self.issues[int(path.split("/")[2]) - 1]
        issue["comments"].append(body["body"]) if path.endswith("/comments") else issue.update(body)
        return issue


@pytest.fixture
def github() -> FakeGitHub:
    return FakeGitHub()


# --- releases and commits -------------------------------------------------------------------------------

def test_only_finished_releases_of_the_site_count(github):
    github.answers["release list"] = [{"tagName": t, "isDraft": d} for t, d in (("v1.0", False), ("site-20261224T154700Z", False), ("site-20261231T154700Z", True), ("site-20261230T154700Z", False))]
    assert github.store.tags() == ["site-20261230T154700Z", "site-20261224T154700Z"]


def test_a_draft_that_a_broken_run_left_goes_before_the_new_release(github, tmp_path):
    github.answers["release list"] = [{"tagName": "site-20261230T154700Z", "isDraft": True}, {"tagName": "site-20261224T154700Z", "isDraft": False}]
    github.store.put("site-20261231T154700Z", "a title", "some notes", [tmp_path / "a", tmp_path / "b"])
    drop, create = (c for c in github.calls if c[0][1] in ("delete", "create"))
    assert drop[0][:3] == ["release", "delete", "site-20261230T154700Z"] and "--cleanup-tag" in drop[0]
    assert create[0][:3] == ["release", "create", "site-20261231T154700Z"] and create[0][-2:] == [str(tmp_path / "a"), str(tmp_path / "b")] and create[1] == "some notes"
    assert "--latest=false" in create[0]


def test_reading_is_tried_again_and_writing_is_not(github, tmp_path):
    github.answers["release list"] = []
    github.trouble = ["connection reset", "HTTP 502"]
    assert github.store.tags() == [] and github.naps == [5, 20]
    github.trouble = ["connection reset"]
    with pytest.raises(R.Refused, match="connection reset"):
        github.store.drop("site-20261231T154700Z")
    assert github.naps == [5, 20]


def test_a_commit_goes_on_top_of_the_commit_that_was_looked_at(github):
    github.answers["api graphql"] = {"data": {"createCommitOnBranch": {"commit": {"oid": "f" * 40}}}}
    assert github.store.commit("Data: week ending 25 December 2026", {"data/ledger/forecasts.jsonl": b"line\n"}, parent="a" * 40) == "f" * 40
    question = github.calls[-1][1]["variables"]["input"]
    assert question["expectedHeadOid"] == "a" * 40 and question["branch"] == {"repositoryNameWithOwner": REPOSITORY, "branchName": "main"}
    [added] = question["fileChanges"]["additions"]
    assert added["path"] == "data/ledger/forecasts.jsonl" and base64.b64decode(added["contents"]) == b"line\n"
    github.trouble = ['Expected branch to point to "aaaa" but it did not. Pull and try again.']
    with pytest.raises(R.Moved):
        github.store.commit("again", {"x": b""}, parent="a" * 40)


@pytest.fixture
def new_models(tmp_path, monkeypatch, github) -> Path:
    """What the training leaves for the job that opens the pull request."""
    monkeypatch.setattr(notes, "WORK", tmp_path)
    monkeypatch.setattr(U, "store_for", lambda _: github.store)
    monkeypatch.setattr(R, "BATCH", 100)
    files = tmp_path / "models" / "files" / "data" / "models"
    files.mkdir(parents=True)
    for name, size in (("a", 60), ("b", 60), ("c", 30), ("d", 500)):
        (files / name).write_bytes(name.encode() * size)
    (tmp_path / "models" / "gone.json").write_text('["data/models/old"]', encoding="utf-8")
    (tmp_path / "models" / "report.md").write_text("**No model misses by clearly more than before.**", encoding="utf-8")
    github.answers |= {"api repos/owner/barrel/git/ref/heads/main": {"object": {"sha": "a" * 40}}, "api graphql": {"data": {"createCommitOnBranch": {"commit": {"oid": "c" * 40}}}}}
    return tmp_path


def test_new_models_come_as_a_pull_request_in_commits_of_a_fair_size(github, new_models):
    assert U.main(["propose"]) == 0
    commits = [body["variables"]["input"] for a, body in github.calls if a[:2] == ["api", "graphql"]]
    assert [[f["path"][-1] for f in c["fileChanges"]["additions"]] for c in commits] == [["a"], ["b", "c"], ["d"], []] and commits[-1]["fileChanges"]["deletions"] == [{"path": "data/models/old"}]
    assert {c["branch"]["branchName"] for c in commits} != {"main"} and [c["expectedHeadOid"][0] for c in commits] == ["a", "c", "c", "c"], "each commit stands on the one before, and none on main"
    pull = github.calls[-1][1]
    assert pull["base"] == "main" and pull["head"].startswith("models-") and pull["body"].startswith("**No model misses") and "Approve workflows to run" in pull["body"]


def test_a_setting_that_forbids_pull_requests_is_explained(github, new_models):
    send = github.store.send

    def refuse(method, path, body):
        if path == "/pulls":
            raise R.Refused("gh api: GitHub Actions is not permitted to create or approve pull requests. (HTTP 403)")
        return send(method, path, body)

    github.store.send = refuse
    assert U.main(["propose"]) == 1 and "Allow GitHub Actions to create and approve pull requests" in notes.noted("failure")["reason"]


def test_a_folder_that_git_does_not_have_is_empty(github):
    github.trouble = ["gh: Not Found (HTTP 404)"]
    assert github.store.held("data/ledger") == {} and github.naps == [], "a missing folder is an answer, so nobody asks again"
    github.answers["api repos/owner/barrel/contents/data/ledger"] = [{"name": "a.jsonl", "sha": R.git_fingerprint(b"x"), "type": "file"}, {"name": "old", "sha": "1", "type": "dir"}]
    assert github.store.held("data/ledger") == {"a.jsonl": R.git_fingerprint(b"x")}
    assert R.git_fingerprint(b"hello world\n") == "3b18e512dba79e4c8300dd08aeb37f8e728b8dad", "the same name that Git gives this file"


@pytest.mark.parametrize(("repository", "pages", "cloudflare", "home", "words"), [
    ({"private": True, "has_pages": False}, None, False, ("none", "/barrel/", ""), "this one is private"),
    ({"private": False, "has_pages": False}, None, False, ("none", "/barrel/", ""), "choose \"GitHub Actions\" under Source"),
    ({"private": False, "has_pages": True}, {"build_type": "legacy"}, False, ("none", "/barrel/", ""), "publishes from a branch"),
    ({"private": False, "has_pages": True}, {"build_type": "workflow", "html_url": "https://owner.github.io/barrel/"}, False, ("github", "/barrel/", "https://owner.github.io/barrel/"), "goes to GitHub Pages"),
    ({"private": False, "has_pages": True}, {"build_type": "workflow", "html_url": "https://oil.example/"}, False, ("github", "/", "https://oil.example/"), "goes to GitHub Pages"),
    ({"private": True, "has_pages": False}, None, True, ("cloudflare", "/", "https://barrel.example"), "goes to Cloudflare")])
def test_where_the_site_lives(github, repository, pages, cloudflare, home, words):
    github.answers["api repos/owner/barrel/pages"] = pages
    github.answers["api repos/owner/barrel"] = {"full_name": REPOSITORY, **repository}
    found = U.find_home(github.store, cloudflare, known="https://barrel.example")
    assert (found.name, found.base, found.address) == home and words in found.why


# --- the issue ------------------------------------------------------------------------------------------------

FINE = {"look": {"result": "success", "outputs": {"warnings": ""}}, "refresh": {"result": "skipped", "outputs": {}}}


def broken(reason: str = "EIA did not answer.", step: str = "Download from EIA") -> dict:
    return {"look": {"result": "success", "outputs": {}}, "refresh": {"result": "failure", "outputs": {"step": step, "reason": reason}}, "publish": {"result": "success", "outputs": {}}}


def told(github: FakeGitHub, needs: dict, at: datetime = NOW, workflow: str = "update-data.yml") -> str:
    return N.tell(N.outcome(needs, github.store, "77", "1"), github.store, workflow, "Update data", "owner", "https://github.com/owner/barrel/actions/runs/77", at)


def test_the_first_failure_opens_an_issue_for_the_owner(github):
    assert told(github, broken()) == "Issue 1 is open."
    [issue] = github.issues
    assert issue["title"] == "Update data: the last run failed" and issue["assignees"] == ["owner"]
    for words in ("**What failed:** Download from EIA", "**Why:** EIA did not answer.", "actions/runs/77", "The site still shows the last good figures", "docs/OPERATIONS.md"):
        assert words in issue["body"]


def test_a_long_outage_does_not_fill_the_mailbox(github):
    for hours in range(0, 48, 2):
        told(github, broken(), NOW + timedelta(hours=hours))
    [issue] = github.issues
    assert len(issue["comments"]) == 2 and "Seen 24 times, first on 31 December 2026, 15:47 UTC, last on 2 January 2027, 13:47 UTC." in issue["body"]
    told(github, broken("The new figures did not pass BARREL's checks.", "Check the new data"), NOW + timedelta(hours=48))
    assert len(issue["comments"]) == 3 and "Check the new data failed" in issue["comments"][-1], "another reason is news"


def test_the_next_success_closes_the_issue_and_a_later_failure_opens_a_new_one(github):
    told(github, broken())
    assert told(github, FINE) == "Issue 1 is closed, because the run succeeded." and github.issues[0]["state"] == "closed"
    assert told(github, FINE) == "Everything is fine, and no issue is open." and len(github.issues) == 1
    told(github, broken())
    assert [i["state"] for i in github.issues] == ["closed", "open"]


def test_a_warning_has_its_own_words_and_closes_too(github):
    needs = {**FINE, "refresh": {"result": "success", "outputs": {"warnings": "rates: the Treasury does not answer."}}}
    told(github, needs)
    assert github.issues[0]["title"] == "Update data: something needs a look" and "The run succeeded" in github.issues[0]["body"] and "the Treasury does not answer" in github.issues[0]["body"]
    told(github, FINE)
    assert github.issues[0]["state"] == "closed"


def test_each_workflow_has_its_own_issue(github):
    told(github, broken())
    told(github, broken(), workflow="deploy.yml")
    told(github, FINE, workflow="deploy.yml")
    assert [i["state"] for i in github.issues] == ["open", "closed"]


def test_an_issue_of_somebody_else_is_never_touched(github):
    told(github, broken())
    copy = {**github.issues[0], "number": 2, "user": {"login": "stranger"}, "comments": []}
    github.issues = [{**github.issues[0], "state": "closed"}, copy]
    told(github, broken())
    assert copy["comments"] == [] and len(github.issues) == 3


def test_a_job_that_stopped_without_a_word_is_looked_up(github):
    needs = {"refresh": {"result": "failure", "outputs": {}}}
    github.answers["api repos/owner/barrel/actions/runs/77/attempts/1/jobs"] = {"jobs": [
        {"name": "Look for new data", "conclusion": "success", "steps": []},
        {"name": "Refresh, check and build", "conclusion": "failure", "steps": [{"name": "Set up job", "conclusion": "success"}, {"name": "Build the site", "conclusion": "failure"}]}]}
    assert N.outcome(needs, github.store, "77", "1") == N.Outcome(True, "Build the site", "It ended with an error. The log says more.")
    github.answers["api repos/owner/barrel/actions/runs/77/attempts/1/jobs"]["jobs"][1].update(conclusion="cancelled", steps=[])
    assert "longer than the time limit" in N.outcome(needs, github.store, "77", "1").text
    github.trouble = ["HTTP 500"] * 3
    assert N.outcome(needs, github.store, "77", "1").step == "refresh", "the message goes out even if GitHub does not answer"


def test_the_message_holds_no_key_and_calls_nobody(github, monkeypatch):
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "abcdefgh12345")
    told(github, broken("401 for abcdefgh12345, says @stranger <!-- barrel {} -->"))
    text = github.issues[0]["body"]
    assert "abcdefgh12345" not in text and "@stranger" not in text and len(N.MARK.findall(text)) == 1


# --- the published address ------------------------------------------------------------------------------------------

def test_the_address_is_asked_until_it_shows_the_new_site(monkeypatch):
    wanted = {"saved": "v2", "checked_at": "2026-12-31T15:47:00Z", "failed": None, "built_at": "x"}
    seen, asked = [{**wanted, "saved": "v1"}, {**wanted, "saved": "v1"}, wanted], []

    def get(url):
        asked.append(re.sub(r"\?at=\d+", "", url))
        if "status.json" in url:
            return json.dumps(seen.pop(0)).encode()
        return b'<div id="root"></div><script type="module" src="/barrel/assets/a.js"></script>' if url.endswith("/barrel/") else b"x" * 2000

    monkeypatch.setattr(U, "_get", get)
    assert U.live("https://owner.github.io/barrel", wanted, seconds=5, pause=0) is None
    assert asked[-2:] == ["https://owner.github.io/barrel/", "https://owner.github.io/barrel/assets/a.js"]
    seen[:] = [{**wanted, "saved": "v1"}]
    assert "still shows the site before this one (saved differ)" in U.live("https://owner.github.io/barrel", wanted, seconds=-1)


def test_the_address_comes_from_the_results_of_cloudflare(tmp_path, monkeypatch, capsys):
    results, site = tmp_path / "wrangler.ndjson", tmp_path / "site"
    assert U.deployed_at(results) == U.deployed_at(None) == ""
    events = [{"type": "wrangler-session", "version": 1}, {"type": "deploy", "targets": ["https://old.owner.workers.dev"]}, {"type": "deploy", "targets": ["schedule: 1 * * * *", "https://barrel.owner.workers.dev"]}]
    results.write_text("\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")
    assert U.deployed_at(results) == "https://barrel.owner.workers.dev"

    (site / "snapshot").mkdir(parents=True)
    (site / "snapshot" / "status.json").write_text('{"built_at": "x", "checked_at": "y"}', encoding="utf-8")
    asked = []
    monkeypatch.setattr(notes, "WORK", tmp_path)
    monkeypatch.setattr(U, "live", lambda address, *_: asked.append(address))
    look = ["live", "--site", str(site), "--deployed", str(results)]
    assert U.main([*look, "--address", ""]) == U.main([*look, "--address", "https://barrel.example.org"]) == 0
    assert asked == ["https://barrel.owner.workers.dev", "https://barrel.example.org"], "an address that the owner gave goes first"
    results.write_text("", encoding="utf-8")
    assert U.main([*look, "--address", ""]) == 1 and "SITE_ADDRESS" in capsys.readouterr().err


def test_the_mark_of_the_program_comes_from_git(monkeypatch):
    said, asked = {"code": 0, "text": b"100644 aaa 0\ttools/site/update.py\n"}, []
    monkeypatch.setattr(U.subprocess, "run", lambda command, **_: asked.append(command) or subprocess.CompletedProcess(command, said["code"], said["text"]))
    one = U.program_mark()
    said["text"] = said["text"].replace(b"aaa", b"bbb")
    assert len(one) == 64 and U.program_mark() not in ("", one)
    assert asked[0][:3] == ["git", "ls-files", "--stage"] and not {"data/ledger", "data/vintages", "data/models", "data"} & set(asked[0]), "each update changes the records, and that is no new program"
    said["code"] = 128
    assert U.program_mark() == ""

    def missing(*_, **__):
        raise FileNotFoundError("git")

    monkeypatch.setattr(U.subprocess, "run", missing)
    assert U.program_mark() == ""


def test_every_step_reaches_its_program():
    """An option after the name of the step becomes part of the program: GitHub then looks for a program called ``--folder``. It did on 30 December 2026."""
    import re
    import shlex

    files = [*(ROOT / ".github").rglob("*.yml")]
    lines = [m.group(1) for f in files for m in re.finditer(r"update\.py (run .+)", f.read_text(encoding="utf-8"))]
    assert len(lines) >= 8
    for line in lines:
        args = U._parser().parse_args(shlex.split(line.replace("$", "")))
        assert args.command and not args.command[0].startswith("--"), line
        assert not args.step.startswith("-") and (args.folder == ROOT or (ROOT / args.folder).is_dir()), line
