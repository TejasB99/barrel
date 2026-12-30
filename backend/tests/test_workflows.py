"""The workflows at GitHub: which jobs follow which result, and rules that keep keys and prices where they belong.

``test_update.py`` tries out what the steps do. Here nothing runs: the tests read the files in ``.github``. They need PyYAML,
which "Check the program" installs for them.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

pytest.importorskip("yaml")
sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[2] / "tools" / "site")]

import workflow_model as W  # noqa: E402

FILES = {p.name: W.load(p) for p in sorted(W.WORKFLOWS.glob("*.yml"))}
PARTS = {p.parent.name: W.load(p) for p in sorted(W.ACTIONS.glob("*/action.yml"))}
HOME = {"home": "github", "base": "/barrel/", "address": "https://owner.github.io/barrel/", "release": "site-20261224T154700Z"}
DAILY = {"event": {"schedule": "41 17 * * *"}}


# --- which jobs follow which result -----------------------------------------------------------------------

def update(look: dict | str, refresh="success", record="true", **run) -> dict:
    """A run of update-data.yml. ``look`` holds what the first job says, or "failure"."""
    def ends(job, _):
        if job == "look":
            return look if isinstance(look, str) else ("success", {**HOME, "news": "false", "show": "false", "checked": "2026-12-30T22:41:00Z", **look})
        return {"refresh": refresh, "publish/record": ("success", {"go": record})}.get(job, "success")

    return W.play("update-data.yml", ends, **run)


def ran(done: dict) -> set[str]:
    return {job for job, d in done.items() if d["result"] != "skipped"}


def test_nothing_new_shows_only_the_time_of_the_look():
    done = update({"show": "true"})
    assert ran(done) == {"look", "publish", "publish/pages", "report"}
    given = done["publish"]["inputs"]
    assert given["new"] is False and given["checked"] == "2026-12-30T22:41:00Z" and given["failed-step"] == ""


def test_an_extra_look_with_nothing_due_ends_at_once():
    assert ran(update({})) == {"look", "report"}


def test_news_leads_through_the_records_to_the_site():
    done = update({"news": "true"})
    assert ran(done) == {"look", "refresh", "publish", "publish/record", "publish/pages", "report"} and done["publish"]["inputs"]["new"] is True


@pytest.mark.parametrize(("refresh", "step"), [(("failure", {"step": "Check the new data", "reason": "a sum is wrong"}), "Check the new data"), ("failure", "Refresh the data"), ("cancelled", "Refresh the data")])
def test_a_failed_refresh_shows_the_old_site_with_a_note(refresh, step):
    done = update({"news": "true"}, refresh=refresh)
    assert ran(done) == {"look", "refresh", "publish", "publish/pages", "report"}, "no record, no release"
    assert done["publish"]["inputs"]["new"] is False and done["publish"]["inputs"]["failed-step"] == step


def test_without_an_answer_from_eia_the_site_is_left_alone_and_the_owner_hears_of_it():
    assert ran(update("failure")) == {"look", "report"}


def test_a_first_refresh_that_fails_has_no_site_to_show():
    assert ran(update({"news": "true", "release": ""}, refresh="failure")) == {"look", "refresh", "report"}


def test_a_site_without_an_address_is_stored_and_not_published():
    done = update({"news": "true", "home": "none", "release": ""})
    assert ran(done) == {"look", "refresh", "publish", "publish/record", "report"}


def test_a_run_that_another_one_overtook_publishes_nothing():
    assert ran(update({"news": "true"}, record="false")) == {"look", "refresh", "publish", "publish/record", "report"}


def test_the_secrets_of_cloudflare_choose_the_other_job():
    assert ran(update({"news": "true", "home": "cloudflare", "base": "/"})) >= {"publish/record", "publish/cloudflare"}


def test_a_run_that_somebody_stopped_says_nothing():
    assert ran(update({"news": "true"}, stopped=True)) == set()


def program(home: dict | None = None, build="success", inputs: dict | None = None) -> dict:
    """A run of deploy.yml."""
    return W.play("deploy.yml", lambda job, _: {"home": ("success", {**HOME, **(home or {})}), "build": build, "publish/record": ("success", {"go": "true"})}.get(job, "success"), inputs=inputs, event={"event_name": "push"})


def test_a_new_program_is_built_and_published():
    assert ran(program()) == {"home", "build", "publish", "publish/record", "publish/pages", "report"}
    assert ran(program(build="failure")) == {"home", "build", "report"}


@pytest.mark.parametrize("home", [{"release": ""}, {"home": "none"}])
def test_without_data_or_an_address_nothing_is_built(home):
    assert ran(program(home)) == {"home", "report"}


def test_going_back_builds_nothing():
    assert ran(program(inputs={"release": "site-20261224T154700Z"})) == {"home", "back", "publish", "publish/record", "publish/pages", "report"}


# --- rules for every file ----------------------------------------------------------------------------------

def jobs():
    return [(f"{file}: {name}", job) for file, w in FILES.items() for name, job in w["jobs"].items() if "uses" not in job]


def steps():
    return [(where, step) for where, job in [*jobs(), *((f"action {k}", v["runs"]) for k, v in PARTS.items())] for step in job["steps"]]


def test_foreign_actions_are_pinned_and_name_their_version():
    lines = [(p.name, line) for p in (*W.WORKFLOWS.glob("*.yml"), *W.ACTIONS.glob("*/action.yml")) for line in p.read_text(encoding="utf-8").splitlines() if re.search(r"\buses:", line)]
    assert len(lines) > 30
    assert [x for x in lines if not re.search(r"uses: (\./|[\w-]+/[\w/-]+@[0-9a-f]{40} # v\d+\.\d+\.\d+$)", x[1])] == []
    pins = {re.search(r"uses: ([\w/-]+)@(\w{40}) # (v[\d.]+)", line)[1].split("/")[1]: line.split("@")[1] for _, line in lines if "@" in line}
    assert all(line.split("@")[1] == pins[re.search(r"uses: ([\w/-]+)@", line)[1].split("/")[1]] for _, line in lines if "@" in line), "one version of an action everywhere"


def test_every_job_has_a_time_limit_and_only_the_rights_that_it_names():
    for file, w in FILES.items():
        assert w["permissions"] in ({}, {"contents": "read"}), file
    for where, job in jobs():
        assert job.get("timeout-minutes"), where
        if job["runs-on"] == "ubuntu-slim":
            assert job["timeout-minutes"] <= 15, f"{where}: the small computer stops every job after 15 minutes"


def test_no_command_holds_an_expression():
    """A title, a branch name or a reason inside a command could become a command. In a variable it stays a text."""
    assert [where for where, step in steps() if "${{" in step.get("run", "")] == []


def test_a_job_that_may_write_installs_nothing():
    for where, job in jobs():
        rights = job.get("permissions", {})
        if "write" in (rights.get("contents"), rights.get("issues"), rights.get("pull-requests")):
            assert not re.search(r"pip install|npm |npx |\./\.github/actions", str(job["steps"])), where
            assert "secrets." not in str(job["steps"]), where


def test_each_key_is_seen_only_where_it_is_needed():
    seen = {(where, step.get("name")) for where, step in steps() for value in (step.get("env") or {}).values() if "secrets." in str(value) and "!= ''" not in str(value)}
    assert seen == {("update-data.yml: look", "Look for new data at EIA"), ("update-data.yml: refresh", "Download and check the new data"), ("publish.yml: cloudflare", "Publish at Cloudflare"), ("train.yml: train", "Download and check the data")}
    assert "secrets" not in (W.WORKFLOWS / "ci.yml").read_text(encoding="utf-8").replace("Secrets, licences", "").replace("no secret", "")


def test_the_program_of_a_stranger_never_meets_a_key():
    assert {file for file, w in FILES.items() if "pull_request" in (w["on"] if isinstance(w["on"], dict) else {})} == {"ci.yml"}
    assert not any("pull_request_target" in str(w["on"]) for w in FILES.values())
    assert all(step["with"]["persist-credentials"] is False for _, step in steps() if str(step.get("uses", "")).startswith("actions/checkout@"))


def test_nothing_that_belongs_to_others_leaves_the_computer_of_a_run():
    """Whoever opens a pull request can read a cache, and in a public repository everybody can load the files of a run."""
    kept = [line.strip() for _, step in steps() if re.search(r"actions/(cache|upload-)", str(step.get("uses", ""))) for line in step["with"]["path"].splitlines()]
    assert "data/raw/eia_bulk/SEDS.zip" in kept and "output/update/parcel" in kept
    # EIA's outlook holds past averages of WTI, Brent and propane that belong to Refinitiv, so it stays home like the petroleum file.
    assert [p for p in kept if re.fullmatch(r"data(/raw)?(/eia_bulk|/eia_api|/curated|/models|/user)?/?\**", p) or "PET.zip" in p or "STEO.zip" in p] == []


def test_the_timetable_follows_eastern_time_and_the_daily_look_is_one_of_its_lines():
    lines = FILES["update-data.yml"]["on"]["schedule"]
    assert {x["timezone"] for x in lines + FILES["train.yml"]["on"]["schedule"]} == {"America/New_York"}
    daily = next(step for _, step in steps() if step.get("name") == "Look for new data at EIA")["env"]["DAILY"]
    said = lambda schedule: W.evaluate(daily, {"github": {"event": {"schedule": schedule}, "event_name": "schedule"}})
    assert [x["cron"] for x in lines if said(x["cron"])] == ["41 17 * * *"]
    # The report comes at 10:30, or at 12:00 in a holiday week. A look follows soon after both, on each day on which it can come.
    looks = {(int(h), int(x["cron"].split()[0])) for x in lines if x["cron"].endswith("3-5") for h in x["cron"].split()[1].split(",")}
    assert {(10, 47), (12, 17)} <= looks and all(minute % 60 not in (0, 30) for _, minute in looks)


def test_both_workflows_that_publish_wait_for_each_other():
    for file in ("update-data.yml", "deploy.yml"):
        assert FILES[file]["concurrency"] == {"group": "site", "cancel-in-progress": False, "queue": "max"}, "without queue: max a look at EIA pushes out a program that waits"


def test_every_command_of_a_workflow_exists():
    import update

    known = update._parser()._subparsers._group_actions[0].choices
    used = {m for _, step in steps() for m in re.findall(r"tools/site/update\.py (\w+)", step.get("run", ""))}
    assert used >= {"home", "check", "fetch", "refresh", "forecast", "validate", "reuse", "visit", "pack", "record", "restore", "take", "status", "live", "run", "why", "train", "propose"} and used <= known.keys()
    for where, step in steps():
        for name, rest in re.findall(r"tools/site/update\.py (\w+)(.*)", step.get("run", "")):
            assert [o for o in re.findall(r"(?<!\S)--[\w-]+", rest.split(" -- ")[0]) if o not in known[name]._option_string_actions] == [], where
    scripts = {m for _, step in steps() for m in re.findall(r"\b(tools/[\w/]+\.py)\b", step.get("run", ""))}
    assert [s for s in scripts if not (W.ROOT / s).exists()] == []


def test_every_option_in_a_command_exists():
    """Other parts of BARREL own these programs. Without this test, a renamed option would show only at GitHub."""
    seen = set()
    for where, step in steps():
        for program, rest in re.findall(r"\b(tools/(?!site/update\.py)[\w/]+\.py)\b(.*)", step.get("run", "")):
            code = (W.ROOT / program).read_text(encoding="utf-8")
            unknown = [o for o in re.findall(r"(?<!\S)--[\w-]+", rest) if f'"{o}"' not in code]
            assert not unknown, f"{where}: {program} does not know {unknown}"
            seen.add(program)
    assert seen >= {"tools/site/build_site.py", "tools/site/engine_test.py", "tools/audit_public.py"}


def test_the_visit_knows_its_trips_and_options():
    import update

    code = (W.ROOT / "tools/site/visit.py").read_text(encoding="utf-8")
    assert [t for t in (*update.DATA_TRIPS, *update.PROGRAM_TRIPS) if f"def {t}(" not in code] == []
    assert [o for o in ("--base", "--host", "--no-pictures", "--trip") if f'"{o}"' not in code] == []
