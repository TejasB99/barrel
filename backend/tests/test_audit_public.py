"""The audit before publication. It must find what may not get out, in every disguise, and stay quiet about what may."""

from __future__ import annotations

import base64
import gzip
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from barrel.config import PROJECT_ROOT

sys.path.insert(0, str(PROJECT_ROOT / "tools"))

import audit_public as A  # noqa: E402
import build_notices as N  # noqa: E402

NOBODY = A.Names([])
#: Made up, and put together here. So this file holds nothing that looks like a key, a home folder or a mail address.
KEY = re.sub(r"\W", "", base64.b64encode(hashlib.sha512(b"barrel").digest()).decode())[:40]
HOMES = "C:\\Us" + "ers\\"


def file(content: str | bytes, name: str = "notes.txt", place: str = "files") -> A.File:
    return A.File(place, name, content.encode() if isinstance(content, str) else content)


def secrets(content: str | bytes, own: dict | None = None, **where) -> list[str]:
    return [f.what for part in A.opened(file(content, **where)) for f in A.secrets(part, own or {})]


def private(content: str | bytes, words: A.Names = NOBODY, notes: A.Names = NOBODY, **where) -> list[str]:
    return [f.what for f in A.private(file(content, **where), words, notes)]


# ---------------------------------------------------------------------------
# Secrets
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(("text", "kind"), [
    ("AKIA" + "QWERTYUIOPASDFGH", "Amazon"), ("ghp_" + KEY[:36], "GitHub"), ("github_pat_" + KEY + KEY, "GitHub"), ("AIza" + KEY[:35], "Google"), ("xoxb-" + "1234567890-abcdef", "Slack"), ("https://hooks.slack" + ".com/services/T01/B02/" + KEY[:24], "post messages"),
    ("sk-ant-" + KEY, "language model"), ("npm_" + KEY[:36], "npm"), ("pypi-" + KEY + KEY, "npm"), ("sk_live_" + KEY, "payment"), ("-----BEGIN RSA PRIV" + "ATE KEY-----", "private key"),
    ("eyJ" + KEY[:12] + ".eyJ" + KEY[:20] + "." + KEY[:30], "login token"), ("https://me:pass" + "word9@example.org/x", "password in an address"), ("https://api.example.org/v2/?api_k" + "ey=" + KEY, "key in an address"),
    ("EIA_API_K" + f'EY = "{KEY}"', "called a key"), ("{\"client_sec" + f'ret": "{KEY}"' + "}", "called a key"), ("something " + KEY, "long random text"),
])
def test_the_usual_kinds_of_keys_are_found(text, kind):
    assert any(kind in what for what in secrets(f"one line\n{text}\nanother"))


@pytest.mark.parametrize("text", [
    hashlib.sha256(b"x").hexdigest(), "uses: actions/checkout@" + hashlib.sha1(b"x").hexdigest(), "sha512-" + base64.b64encode(hashlib.sha512(b"x").digest()).decode(),
    "url(data:font/woff2;base64," + base64.b64encode(hashlib.sha512(b"x").digest() * 9).decode() + ")", "https://www.eia.gov/todayinenergy/hurricane-harvey-caused-gulf-coast-refinery-runs-to-drop-2017", "https://example.org/page/" + KEY + "/view",
    "W.stocks_end.DISTILLATE.P1 v20261229T191651Z balance-20261229T182444Z weekly_20261218_89acfddd728e", "EIA_API_KEY: ${{ secrets.EIA_API_KEY }}", 'api_key = ""', "EIA_API_KEY=", "token: str | None = None",
    "123e4567-e89b-12d3-a456-426614174000", "getInitialServerSidePropsForStaticExport2 useSomethingVeryLongIndeed42",
])
def test_fingerprints_names_and_empty_places_are_no_keys(text):
    assert secrets(text) == []


@pytest.mark.parametrize("disguise", [
    lambda k: k, str.lower, lambda k: "x" + k + "y", *(lambda k, n=n: base64.b64encode(b"key="[:n] + k.encode() + b";").decode() for n in range(4)),
    lambda k: base64.urlsafe_b64encode(k.encode()).decode(), lambda k: k.encode().hex(), lambda k: json.dumps({"k": k}),
])
def test_the_real_key_is_found_in_every_spelling(disguise):
    own = {"EIA_API_KEY": A.spellings(KEY)}
    assert any("real value of EIA_API_KEY" in what for what in secrets(f"a {disguise(KEY)} b", own))


def test_a_key_with_signs_is_found_in_an_address():
    key = "a+b/c=d&e f!" + KEY[:8]
    assert any("real value" in what for what in secrets("?k=a%2Bb%2Fc%3Dd%26e%20f%21" + KEY[:8], {"X": A.spellings(key)}))


def test_archives_are_opened():
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("deep/config.py", "x = 1\n" * 50 + KEY)
    own = {"EIA_API_KEY": A.spellings(KEY)}
    found = [f for part in A.opened(file(gzip.compress(packed.getvalue()), "engine.gz", "site")) for f in A.secrets(part, own)]
    assert found and found[0].where == "site: engine.gz > content > deep/config.py"


def test_the_report_names_the_place_and_never_the_value():
    text = A.Report(list(A.secrets(file(f"\n\nKEY = '{KEY}'"), {"EIA_API_KEY": A.spellings(KEY)}))).text()
    assert "notes.txt" in text and "EIA_API_KEY" in text and "Do not publish yet" in text
    assert KEY not in text and KEY.lower() not in text.lower()


def test_the_keys_of_this_computer_are_read_from_the_settings(tmp_path, monkeypatch):
    for name in list(A.os.environ):
        if re.search("KEY|TOKEN|SECRET|PASSWORD", name):
            monkeypatch.delenv(name)
    (tmp_path / ".env").write_text(f"# a comment\nEIA_API_KEY='{KEY}'\nBARREL_PORT=8787\n", encoding="utf-8")
    (tmp_path / ".env.example").write_text(f"OTHER={KEY[::-1]}\n", encoding="utf-8")
    assert set(A.own_secrets(tmp_path)) == {"EIA_API_KEY"}, "a short value is no secret, and the template has only empty places"


# ---------------------------------------------------------------------------
# Private things
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(("text", "found"), [
    (HOMES + "jane\\project", True), (json.dumps(HOMES + "jane\\project"), True), ("C:/Us" + "ers/jane/project", True), ("/ho" + "me/jane/project", True), ("/Us" + "ers/jane/project", True),
    ("C:/Us" + "ers/somebody/x", False), ("https://example.com/ho" + "me/page/x", False), ("/ho" + "me/runner/work/barrel/x", False), ("the users/123 page", False), ("C:\\Data\\my_prices.csv", False),
])
def test_a_home_folder_is_found(text, found):
    assert ("a home folder" in private(text)) is found


def test_names_count_as_whole_words():
    words = A.Names(["Acme Widgets", "Jane"])
    assert private("Made at ACME WIDGETS.", words) and private("by jane", words) and private("ok", words, name="docs/jane-notes.md")
    assert not private("acme widgetsmith, janet", words)


def test_the_names_of_this_computer_need_no_list(monkeypatch, tmp_path):
    monkeypatch.setattr(A, "_user", lambda: "JaneDoe")
    monkeypatch.setattr(A.platform, "node", lambda: "LAPTOP-7")
    words = A.private_words(Path("C:/Secret Plans/Deep/barrel"), tmp_path / "words.txt")
    for text in ("c:\\secret plans\\deep\\barrel\\x", "file:///C:/Secret%20Plans/Deep/barrel", "by janedoe", "on LAPTOP-7"):
        assert private(text, words), text
    monkeypatch.setattr(A, "_user", lambda: "runner")
    monkeypatch.setattr(A.platform, "node", lambda: "runner")
    monkeypatch.delenv("USERDOMAIN", raising=False)
    assert A.private_words(Path("/home/runner/work/barrel/barrel"), tmp_path / "words.txt").texts == [], "a computer in the cloud has nothing to hide"


def test_a_public_page_does_not_point_to_a_document_at_home(tmp_path):
    (tmp_path / "docs").mkdir()
    for name in ("README.md", "PLAN_FOR_MAY.md", "docs/list.csv"):
        (tmp_path / name).write_text("x", encoding="utf-8")
    notes = A.documents_at_home(["README.md"], tmp_path)
    assert private("see PLAN_FOR_MAY.md", notes=notes) and private("section 2 of plan_for_may", notes=notes) and private("docs/list.csv", notes=notes)
    assert not private("see README.md, and a list of plans for May", notes=notes)


@pytest.mark.parametrize(("name", "found"), [
    (".env", True), (".env.local", True), (".env.example", False), ("data/work/x.log", True), ("data/user/prices/a.csv", True), ("data/reference/events.csv", False), ("docs/private/words.txt", True), ("model.pkl", True),
])
def test_files_that_belong_at_home(name, found):
    assert bool(private("x", name=name)) is found


def test_a_word_in_the_package_of_somebody_else_does_not_stop_the_publication():
    """FastAPI thanks its sponsors, and NumPy shows a home folder in an example. A name of this computer still stops it: then a package was built here."""
    words, package = A.Names(["Acme Widgets"], computer=["LAPTOP-7"]), "engine/packages.1.zst > /lib/python3.14/site-packages/x/METADATA"
    found = lambda text, name=package: [f.stops for f in A.private(file(text, name, "site"), words, NOBODY)]
    assert found("thanks to Acme Widgets") == [False] and found("see '/home/gui" + "do/data.txt'") == [False]
    assert found("made on laptop-7") == [True] and found("Acme Widgets, made on laptop-7") == [True]
    assert found("thanks to Acme Widgets", "engine/barrel.1.zst > /barrel/backend/barrel/config.pyc") == [True]


def test_an_empty_file_is_worth_a_look():
    """A slip in a command line leaves such files, and nobody notices them before they are public."""
    found = [*A.private(file("", "it map_drawer"), NOBODY, NOBODY), *A.private(file("", "backend/barrel/core/__init__.py"), NOBODY, NOBODY)]
    assert [(f.where, f.stops) for f in found] == [("it map_drawer", False)]


def test_a_mail_address_is_found_but_not_the_one_that_nobody_reads():
    mail = "jane" + "@" + "mail.org"
    assert "a mail address" in private(f"write to {mail}")
    assert private("1+jane" + "@" + "users.noreply.github.com, me" + "@" + "example.com, git" + "@" + "github.com:x/y.git") == []
    assert private(f"(c) {mail}", name="THIRD_PARTY_NOTICES.md") == []


# ---------------------------------------------------------------------------
# Git
# ---------------------------------------------------------------------------
@pytest.fixture
def project(tmp_path):
    if not shutil.which("git"):
        pytest.skip("Git is not on this computer.")

    def git(*args, mail="1+x" + "@" + "users.noreply.github.com"):
        subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=x", "-c", f"user.email={mail}", "-c", "core.autocrlf=false", "-c", "commit.gpgsign=false", *args], check=True, capture_output=True)

    git("init", "-q")
    (tmp_path / ".gitignore").write_text("*.log\n", encoding="utf-8")
    (tmp_path / "a.py").write_text(f"key = '{KEY}'\n", encoding="utf-8")
    (tmp_path / "old.log").write_text("x", encoding="utf-8")
    git("add", ".gitignore", "a.py")
    git("add", "-f", "old.log")
    git("commit", "-q", "-m", "first")
    (tmp_path / "a.py").write_text("key = None\n", encoding="utf-8")
    (tmp_path / "new.py").write_text("x = 1\n", encoding="utf-8")
    return tmp_path, git


def test_what_git_would_store(project):
    root, _ = project
    (root / "today.log").write_text("x", encoding="utf-8")
    assert A.stored(root) == [".gitignore", "a.py", "new.py", "old.log"], "new files that no rule keeps out belong to it"
    assert A.kept_against_the_rules(root) == ["old.log"], "a rule does not remove a file that Git has already"


def test_a_key_stays_in_the_history(project):
    root, git = project
    git("commit", "-q", "-am", "second")
    now = {A.fingerprint((root / n).read_bytes()) for n in A.stored(root)}
    old = list(A.history(root, now))
    assert [f.name for f in old] == ["a.py"] and KEY.encode() in old[0].data
    assert A.at(old[0], 0) == "in the history: a.py, line 1"
    assert {f.name for f in A.history(root)} == {".gitignore", "a.py", "old.log"} and len(list(A.history(root))) == 4


def test_a_commit_must_not_carry_a_real_address(project):
    root, git = project
    mail = "jane" + "@" + "mail.org"
    git("commit", "-q", "-am", "by Jane", mail=mail)
    assert list(A.commits(root)) == [], "a stranger may sign with an address of their own"
    assert [f.what.partition(" in ")[0] for f in A.commits(root, A.Names(["Jane"]))] == ["a name or a folder of the owner"]
    git("-c", f"user.name={A.OWNER.decode()}", "commit", "-q", "--allow-empty", "-m", "third", mail=mail)
    assert ["real mail address of the owner" in f.what for f in A.commits(root)] == [True]


# ---------------------------------------------------------------------------
# Rights to the data
# ---------------------------------------------------------------------------
def test_a_data_file_needs_a_rule_that_lets_it_out():
    found = {f.where: f.what for f in A.rights(["data/geo/base/us_states.geojson", "data/models/fairvalue/x.json", "data/reference/unheard_of.json", "README.md"])}
    assert set(found) == {"data/models/fairvalue/x.json", "data/reference/unheard_of.json"}
    assert "keeps it at home" in found["data/models/fairvalue/x.json"] and "nobody has decided" in found["data/reference/unheard_of.json"]


@pytest.fixture(scope="module")
def market(tmp_path_factory):
    """Made-up prices in the layout of the real dataset."""
    data, days, walk = tmp_path_factory.mktemp("data"), pd.bdate_range("2024-01-01", periods=400), np.random.default_rng(5)
    values = {"D.price_spot.WTI.Cushing, OK": np.round(70 + walk.normal(0, 1.1, 400).cumsum(), 2), "D.price_spot.ULSD.NYH": np.round(2.4 + walk.normal(0, 0.03, 400).cumsum(), 3),
              "W.stocks_end.DISTILLATE.P1": np.round(30 + walk.normal(0, 0.8, 400).cumsum(), 3)}
    values["D.price_spot.ULSD.USGC"] = np.round(values["D.price_spot.ULSD.NYH"] - 0.2 - walk.normal(0, 0.03, 400).cumsum(), 3)
    folder = data / "curated" / "v1"
    folder.mkdir(parents=True)
    (data / "curated" / "CURRENT").write_text("v1", encoding="utf-8")
    pd.DataFrame({"key": list(values), "kind": ["price", "price", "stock", "price"], "unit": ["$/bbl", "$/gal", "MMbbl", "$/gal"]}).to_parquet(folder / "series.parquet")
    pd.concat([pd.DataFrame({"key": k, "period": days, "value": v}) for k, v in values.items()]).to_parquet(folder / "obs.parquet")
    wti, ulsd, stocks, _ = values.values()
    return A.Prices(data), days, wti, ulsd, stocks


def looked(market, name: str, content) -> list[str]:
    return [f.what for part in A.opened(file(content, name)) for f in market[0].look(part)]


def _parquet(**columns) -> bytes:
    out = io.BytesIO()
    pd.DataFrame(columns).to_parquet(out)
    return out.getvalue()


def _npz(**arrays) -> bytes:
    out = io.BytesIO()
    np.savez(out, **arrays)
    return out.getvalue()


@pytest.mark.parametrize(("name", "content"), [
    ("a list", lambda d, w, u: ("x.json", json.dumps({"values": list(w[50:60])}))),
    ("days with prices", lambda d, w, u: ("x.json", json.dumps([{"at": f"{a:%Y-%m-%d}", "price": float(b)} for a, b in zip(d[50:60], w[50:60])]))),
    ("cents a gallon", lambda d, w, u: ("x.json", json.dumps({"v": [round(float(x) * 100, 1) for x in u[90:100]]}))),
    ("dollars a barrel", lambda d, w, u: ("x.json", json.dumps({"v": [round(float(x) * 42, 2) for x in u[90:100]]}))),
    ("two decimals", lambda d, w, u: ("x.json", json.dumps({"v": [round(float(x), 2) for x in u[90:130]]}))),
    ("code", lambda d, w, u: ("x.py", f"PRICES = {[float(x) for x in w[200:210]]}")),
    ("a table", lambda d, w, u: ("x.csv", "\n".join(f"{a:%Y-%m-%d},{b}" for a, b in zip(d[10:20], w[10:20])))),
    ("parquet", lambda d, w, u: ("x.parquet", _parquet(week=np.arange(30), level=w[30:60]))),
    ("a model file", lambda d, w, u: ("x.npz", _npz(inputs=np.column_stack([np.arange(40.0), w[40:80]])))),
])
def test_a_row_of_market_prices_is_found_by_its_values(market, name, content):
    _, days, wti, ulsd, _ = market
    assert any("row of market prices" in w for w in looked(market, *content(days, wti, ulsd))), name


def test_other_figures_are_not_taken_for_prices(market):
    _, days, wti, _, stocks = market
    assert looked(market, "x.json", json.dumps({"stocks": list(stocks), "shares": [0.8, 0.85, 0.9, 0.95, 1.0, 0.9, 0.8, 0.7], "flat": [70.0] * 40})) == []
    assert looked(market, "x.json", json.dumps([float(wti[3]), float(wti[4]), 5.0, 6.0, 7.0])) == [], "two prices in a row can be chance"
    assert not len(market[0]._prints([3, 7, 8, 9, 7], 4, 5)) and len(market[0]._prints([3.12, 7.31, 8, 9.27, 7.44], 4, 5)) == 1


def test_a_price_beside_its_own_day_is_found(market):
    _, days, wti, ulsd, _ = market
    day, price = days[100], float(wti[100])
    text = f"line one\nOn {day.day} {day:%B %Y} WTI cost ${price:.2f} a barrel."
    found = list(market[0].look(file(text)))
    assert [f.what.partition(".")[0] for f in found] == ["a market price beside its own day"] and "line 2" in found[0].where
    assert looked(market, "x.md", f"{day:%Y-%m-%d}: {float(ulsd[100]) * 42:.2f} $/bbl")
    assert looked(market, "x.md", f"On {days[101]:%Y-%m-%d} stocks were {price + 7.77:.2f} MMbbl.") == []
    same = f"{price:.2f}"
    assert looked(market, "x.md", f"On {day:%Y-%m-%d} stocks were {same} MMbbl.") == [] and looked(market, "x.json", json.dumps({"day": f"{day:%Y-%m-%d}", "value": price, "unit": "kb/d"}, indent=4)) == []
    assert looked(market, "data/models/signals/x.json", json.dumps({"day": f"{day:%Y-%m-%d}", "effect": price})) == []


def test_a_real_price_as_an_example_is_worth_a_look(market):
    """Comments and tests once held the price of the day on which they were written."""
    _, _, wti, ulsd, _ = market
    found = lambda text: [f.stops for f in market[0].look(file(text, "x.py"))]
    assert found(f'"""Short enough for a table: "${wti[-1]:.2f}/bbl"."""') == [False] and found(f"# ${ulsd[-1]:.3f}/gal") == [False]
    assert found('"""Short enough for a table: "$12.34/bbl"."""') == []


def test_a_spread_is_as_closed_as_its_prices(market):
    prices = market[0]
    apart = (prices.spreads["ULSD_NYH_USGC"] / 0.42).round(2)                                                       # cents a gallon, as the screens show it
    assert any("row of market prices" in w for w in looked(market, "x.json", json.dumps({"values": list(apart.iloc[60:72])})))
    barrel = prices.spreads["ULSD_NYH_USGC"].round(3)
    day = next(d for d in barrel.index if len(f"{abs(barrel[d]):.3f}".replace(".", "").strip("0")) >= 4)
    assert looked(market, "x.test.ts", f"{{ name: 'NYH less USGC', day: '{day}', unit: '$/bbl', value: {barrel[day]:.3f} }}")
    assert looked(market, "x.json", f'{{"day": "{day}", "cost": {barrel[day]:.3f}, "unit": "$/bbl"}}') == [], "a tariff that happens to cost the same"


def test_chance_does_not_count_in_a_large_file(market):
    """Among many thousand slow figures, eight will sometimes look like eight prices with three digits."""
    _, _, wti, ulsd, _ = market
    few, filler = [round(float(x), 2) for x in ulsd[90:98]], list(np.round(np.random.default_rng(1).uniform(200, 900, 9000), 1))
    assert not any("row of market prices" in w for w in looked(market, "x.json", json.dumps(filler + few)))
    assert any("row of market prices" in w for w in looked(market, "x.json", json.dumps(filler + [float(x) for x in wti[50:80]])))


@pytest.mark.parametrize(("sentence", "found"), [
    ("Brent rose from $" + "56 to $78 a barrel in a week.", True), ("WTI traded as low as -$" + "56.78/b that day", True), ("Gulf spot diesel jumped 22 cents" + " a gallon.", True), ("At $" + "3.10 a gallon, the NYMEX contract was high", True),
    ("Brent spot reached $5" + "67 and exports hit a record.", True), ("WTI spot was $5" + "6.78 on 2 December.", True), ("WTI Midland costs WTI minus $1.39.", False), ("WTI futures cover 1,000 barrels, and the fee is $4.", False),
    ("The NYH \u2212 USGC spread fell to 21.50" + " c/gal.", True), ("The crack rose to 28.45" + " $/bbl", True), ("The spread was wrong by 5.2 c/gal on average.", False), ("a spread of 12.34 c/gal", False),
    ("Colonial costs $3.52 a barrel from Houston to Linden.", False), ("What happens if WTI rises $10 a barrel?", False), ("Refiners paid $0.34 a barrel less than WTI.", False), ("Retail diesel passed $6 a gallon.", False),
    ("WTI in $/bbl, ULSD in $/gal", False), ("The spot price is missing. Pipelines take $2 a barrel.", False),
])
def test_a_sentence_that_quotes_a_market_price(sentence, found):
    assert bool(list(A.quotes(file(sentence)))) is found


# ---------------------------------------------------------------------------
# Licences, sizes, links and workflows
# ---------------------------------------------------------------------------
def test_the_notices_name_every_package_and_every_dataset():
    assert N.missing() == [], "run ./.venv/Scripts/python.exe -X utf8 tools/build_notices.py"


def test_a_missing_package_is_noticed():
    text = N.FILE.read_text(encoding="utf-8")
    name, version = next(iter(N.python_locked().items()))
    assert any(name in gap for gap in N.missing(re.sub(rf"^\| \[{re.escape(name)}\].*$", "", text, flags=re.M)))
    assert any(name in gap for gap in N.missing(text.replace(f"| {version} |", "| 0.0.0 |"))), "an old version counts as missing"


def test_a_licence_that_nobody_has_read_stops_the_notices():
    works = [N.Work("good", "1", "MIT AND (Apache-2.0 OR BSD-3-Clause)", None), N.Work("strange", "2", "AGPL-3.0-only", None)]
    assert N.unknown(works) == ["strange 2: AGPL-3.0-only"]


def test_sizes_and_numbers_of_files_have_limits():
    assert [f.where for f in A.sizes({"big.bin": 60 * A.MB, "small.bin": A.MB}, "files")] == ["big.bin"]
    assert [f.where for f in A.sizes({"big.bin": 26 * A.MB}, "site")] == ["site: big.bin"]
    assert any("20,001 files" in f.what for f in A.sizes({str(i): 1 for i in range(20_001)}, "site"))


def test_a_link_must_lead_to_a_public_file_and_a_heading(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "README.md").write_text(
        "# The `start`\n[good](docs/a.md#two-words) [folder](docs) [web](https://example.com/x)\n[gone](docs/b.md)\n[wrong](docs/a.md#three)\n![picture](docs/p.png)\n[down](#the-start)\n```\n[no link](x.md)\n```\n", encoding="utf-8")
    (tmp_path / "docs" / "a.md").write_text("# A\n## Two words\n## Two words\n[up](../README.md) [second](#two-words-1)\n", encoding="utf-8")
    found = list(A.links(["README.md", "docs/a.md"], tmp_path))
    assert [(f.where, f.stops) for f in found] == [("README.md, line 3", True), ("README.md, line 4", False), ("README.md, line 5", True)]


def test_a_workflow_uses_fixed_actions_and_small_rights(tmp_path):
    folder = tmp_path / ".github" / "workflows"
    folder.mkdir(parents=True)
    pinned = "actions/checkout@" + "a" * 40
    (folder / "good.yml").write_text(f"on: push\npermissions:\n  contents: read\njobs:\n  x:\n    steps:\n      - uses: {pinned} # v4\n      - uses: ./.github/actions/own\n", encoding="utf-8")
    (folder / "bad.yml").write_text("on:\n  pull_request_target:\njobs:\n  x:\n    permissions: write-all\n    steps:\n      - uses: actions/checkout@v4\n", encoding="utf-8")
    found = [(f.where.rpartition("/")[2], f.what) for f in A.workflows([".github/workflows/good.yml", ".github/workflows/bad.yml"], tmp_path)]
    assert {where.partition(",")[0] for where, _ in found} == {"bad.yml"} and len(found) == 4


def test_the_report_says_what_stops_and_what_does_not():
    look = A.Report([A.Finding(A.LINKS, f"page {i}", "an old link", stops=False) for i in range(20)])
    assert "Nothing stops the publication." in look.text() and "20 worth a look" in look.text() and "and 8 more" in look.text() and not look.stops
    stop = A.Report([A.Finding(A.PRIVATE, "a.md", "a home folder")])
    assert "Do not publish yet. 1 finding stops it." in stop.text() and stop.stops
