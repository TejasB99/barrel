"""The public site: names of saved answers, the status file, the pages and the behaviour of the two hosts. Nothing is built here."""

import gzip
import json
import sys
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools" / "site"), str(ROOT / "tools")]

import answers as A  # noqa: E402
import build_site as S  # noqa: E402
import serve as H  # noqa: E402

CASES = json.loads((ROOT / "tools" / "site" / "names.json").read_text(encoding="utf-8"))


# -- names -------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("case", CASES, ids=lambda c: c["url"])
def test_a_request_has_the_same_name_as_in_the_interface(case):
    """frontend/src/api/snapshot.test.ts reads the same file."""
    key = A.request_key(case["url"], case.get("body"))
    assert (key, A.file_name(key)) == (case["key"], case["name"])


def test_places_are_filled_and_dates_move():
    place = {"week": "2026-12-18", "product": "JET", "spec": {"draws": 500.0}}
    assert A._fill("/api/series?keys=W.stocks_end.{product}.US&start={week-364}&end={week}", place) == "/api/series?keys=W.stocks_end.JET.US&start=2025-12-19&end=2026-12-18"
    assert A._body({"a": "{spec}", "b": ["{product}"], "c": None}, place) == {"a": {"draws": 500.0}, "b": ["JET"], "c": None}


def test_days_follow_the_rules_of_the_screens():
    assert A._opening_days(date(2026, 12, 29)) == ["2027-07-15"] and A._opening_days(date(2027, 2, 1)) == ["2027-07-15"]
    assert A._opening_days(date(2027, 3, 31), 2) == ["2027-07-15", "2027-04-01", "2027-04-02"]
    assert A._week_before("2017-08-26") == "2017-08-25" and A._week_before("2017-08-25") == "2017-08-18"
    assert [A._earlier("2026-09-30", "M", n) for n in (1, 7, 12, 120)] == ["2026-08-31", "2026-02-28", "2025-09-30", "2016-09-30"] and A._earlier("2026-12-18", "W", 520) == "2016-12-30"


def test_the_coverage_tab_opens_with_the_line_that_has_most_gaps():
    """``firstCell`` in workspaces/data/facts.ts makes the same choice."""
    cell = lambda key, region, missing=0, **more: {"key": key, "region": region, "missing": missing, "silent": 0, "status": "complete", "component": "imports", "zeros": 0, "observations": 9, "product": "JET", **more}
    cells = [cell("a", "US"), cell("b", "P1", 2), cell("c", "P1", 5), cell("d", "P1", 90, status="none"), cell("e", "P1", 80, component="product_supplied", zeros=8), cell("f", "P1", 5)]
    assert (A._first_line(cells, "P1"), A._first_line(cells, "P5"), A._first_line([], "P1")) == ("c", "c", None)


def test_the_list_of_requests_can_be_read():
    listed = json.loads(A.REQUESTS.read_text(encoding="utf-8"))
    saved = [ask for line in listed["saved"] for ask in line["ask"]]
    assert [t for page in listed["first"].values() for t in page if t not in saved] == [], "a page fetches something first that nobody saves"
    for line in listed["saved"]:
        assert set(line) == {"screen", "for", "ask"}
        for ask in line["ask"]:
            assert (ask if isinstance(ask, str) else ask["post"]).startswith("/api/"), ask


def test_a_scenario_gets_its_ids_as_in_the_interface():
    spec = {"name": "x", "focus": {"region": "P1"}, "shocks": [{"id": "", "type": "a"}, {"type": "b"}], "responses": None}
    assert A._with_ids(spec) == {"name": "x", "focus": None, "shocks": [{"id": "s1", "type": "a"}, {"id": "s2", "type": "b"}], "responses": None}


# -- status ------------------------------------------------------------------------------------------------------------
def test_the_status_changes_alone_and_keeps_its_shape(tmp_path):
    (tmp_path / "snapshot").mkdir()
    S.write_status(tmp_path, saved="v1-abc", dataset="v1", refreshed_at="2026-12-30T00:16:25Z", checked_at="2026-12-30T00:16:25Z", covers={"week": "2026-12-18", "month": "2026-09-30"}, failed=None, built_at="x", commit=None)
    after = S.write_status(tmp_path, checked_at="2026-12-31T15:45:00Z", failed={"at": "2026-12-31T15:45:00Z", "step": "Download", "reason": "EIA did not answer."})
    assert after == json.loads((tmp_path / "snapshot" / "status.json").read_text(encoding="utf-8"))
    assert after["saved"] == "v1-abc" and after["checked_at"].startswith("2026-12-31") and after["refreshed_at"].startswith("2026-12-30")
    with pytest.raises(ValueError, match="has no colour"):
        S.write_status(tmp_path, colour="red")
    assert [f.name for f in (tmp_path / "snapshot").iterdir()] == ["status.json"]


# -- pages and headers -------------------------------------------------------------------------------------------------
def test_a_page_that_names_a_missing_file_is_noticed(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "a.js").write_text("", encoding="utf-8")
    (tmp_path / "index.html").write_text('<script src="/barrel/assets/a.js"></script><link href="/barrel/assets/b.css"><script type="application/json" id="x">{"href":"href=\\"/none\\""}</script>', encoding="utf-8")
    assert S.missing_files(tmp_path, "/barrel/") == ["index.html names /barrel/assets/b.css, and there is no such file"]


def test_the_policy_allows_nothing_but_this_site():
    for rules in (S.policy(), S.policy(meta=True)):
        assert "http:" not in rules and "https:" not in rules and "'unsafe-eval'" not in rules and "*" not in rules
        assert "default-src 'none'" in rules and "connect-src 'self'" in rules
        assert not any(r.strip().startswith("script-src") and "'unsafe-inline'" in r for r in rules.split(";"))
    assert "frame-ancestors 'none'" in S.policy() and "frame-ancestors" not in S.policy(meta=True)


def test_the_headers_file_keeps_to_the_rules_of_cloudflare():
    rules = H.read_headers(S.headers())
    assert [r.pattern for r in rules] == sorted((r.pattern for r in rules), key=str.encode) and rules[0].pattern == "/*"


# -- hosts -------------------------------------------------------------------------------------------------------------
@pytest.fixture
def site(tmp_path):
    for name, text in {"index.html": "<h1>first</h1>", "404.html": "<h1>first</h1>", "balance.html": "<h1>balance</h1>", "_headers": S.headers(), "assets/a.js": "let a = 1; " * 20,
                       "snapshot/status.json": '{"saved": "x"}' + " " * 80, "snapshot/v1/abc.json": "{}" + " " * 80}.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    return tmp_path


def _ask(address, **headers):
    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None

    try:
        with urllib.request.build_opener(Stay).open(urllib.request.Request(address, headers=headers), timeout=10) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def test_the_site_at_cloudflare(site):
    with H.serving(site) as at:
        assert _ask(f"{at}/balance?p=JET")[2] == b"<h1>balance</h1>"
        status, headers, body = _ask(f"{at}/no-such-screen")
        assert (status, body) == (200, b"<h1>first</h1>") and "default-src 'none'" in headers["Content-Security-Policy"] and headers["X-Frame-Options"] == "DENY"
        for other in ("/balance.html", "/balance/"):
            status, headers, _ = _ask(at + other)
            assert (status, headers["Location"]) == (307, "/balance")
        assert "immutable" in _ask(f"{at}/assets/a.js")[1]["Cache-Control"] and "immutable" in _ask(f"{at}/snapshot/v1/abc.json")[1]["Cache-Control"]
        assert _ask(f"{at}/snapshot/status.json")[1]["Cache-Control"] == "no-cache"
        assert _ask(f"{at}/_headers")[2] == b"<h1>first</h1>"
        small = _ask(f"{at}/assets/a.js", **{"Accept-Encoding": "gzip"})
        assert small[1]["Content-Encoding"] == "gzip" and gzip.decompress(small[2]).startswith(b"let a")
        assert _ask(f"{at}/assets/a.js", **{"If-None-Match": small[1]["ETag"]})[0] == 304


def test_the_site_at_github(site):
    with H.serving(site, "/barrel/", "github") as at:
        assert at.endswith("/barrel")
        assert _ask(f"{at}/balance")[::2] == (200, b"<h1>balance</h1>")
        status, headers, body = _ask(f"{at}/no-such-screen")
        assert (status, body) == (404, b"<h1>first</h1>") and "Content-Security-Policy" not in headers and headers["Cache-Control"] == "max-age=600"
        assert _ask(at)[0] == 301 and _ask(at.removesuffix("/barrel") + "/balance")[0] == 404


def test_headers_that_cloudflare_would_refuse():
    with pytest.raises(ValueError, match="2,000"):
        H.read_headers("/*\n  X-Long: " + "a" * 2000)
    joined = H.read_headers("/a/*\n  Cache-Control: one\n/a/b\n  ! Cache-Control\n  Cache-Control: two\n")
    assert [(r.pattern, r.detach, r.assign) for r in joined] == [("/a/*", set(), [("Cache-Control", "one")]), ("/a/b", {"cache-control"}, [("Cache-Control", "two")])]
