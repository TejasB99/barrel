"""Research assistant: an answer and its evidence, a missing choice, follow-up questions by keyboard, half an answer, and what happens when it goes wrong."""

import re
from urllib.parse import parse_qs, quote, urlsplit

# One test makes the server fail on purpose.
ALLOW = ("503",)
FIRST = "Why are East Coast distillate inventories declining?"


def _query(page) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(page.url).query).items()}


def _calm(page) -> None:
    """The screen is here, and nothing is loading. The keyboard needs both."""
    page.get_by_role("textbox", name="Question").wait_for()
    page.wait_for_function("document.documentElement.dataset.busy === 'false'", timeout=90_000)


def _open(page, base, question, more="") -> None:
    page.goto(f"{base}/assistant?q={quote(question)}{more}")
    _calm(page)


def _panel(page, title):
    return page.locator(f'section[aria-label="{title}"]')


def _inputs(page) -> str:
    """How the question was read: the tool and its inputs, on one line."""
    return " ".join(page.locator("dl").first.inner_text().split())


def _ask(page, base, question, **more) -> dict:
    """The same question to the server, without the screen."""
    reply = page.request.post(f"{base}/api/assistant/ask", data={"question": question, "context": {"product": "DISTILLATE", "region": "P1", "at": None}, "previous": None, "choices": {}} | more)
    assert reply.ok, reply.text()[:200]
    return reply.json()


def test_an_example_question_gives_the_answer_of_the_server_with_its_sources(page, base):
    """Every figure in the sentences is the server's own, and a click on one shows the same number with its origin."""
    page.goto(f"{base}/assistant")
    page.get_by_role("link", name=FIRST).click()
    answer, said = _panel(page, FIRST), _ask(page, base, FIRST)
    answer.wait_for()
    _calm(page)
    text = " ".join(answer.inner_text().split())
    shown = {p["figure"]: p["text"] for passage in [said["headline"], *said["evidence"]] for p in passage["parts"] if p["figure"]}
    assert len(shown) >= 8 and all(x in text for x in shown.values())
    assert _panel(page, "What this rests on").locator("ol li").count() >= len(said["references"]) > 2
    # The table holds the server's rows, and the address holds the question.
    table = page.get_by_role("grid", name=re.compile("^What moved stocks")).locator("tbody tr")
    assert table.count() == len(said["table"]["rows"]) and _query(page)["q"] == FIRST
    stocks = next(f for f in said["figures"] if f["ref"] and f["unit"] == "MMbbl")
    answer.get_by_role("button", name=stocks["text"]).first.click()
    side = page.locator("aside")
    side.get_by_text(re.compile(rf"^{re.escape(stocks['text'].split()[0])}")).first.wait_for()
    side.get_by_text(re.compile(r"PET\.WDISTP11")).first.wait_for()
    # The panel explains a figure of this answer, so it goes away with it.
    page.get_by_role("textbox", name="Question").fill("How tight is East Coast distillate?")
    page.keyboard.press("Enter")
    _panel(page, "How tight is East Coast distillate?").wait_for()
    side.get_by_text(re.compile(r"PET\.WDISTP11")).first.wait_for(state="detached")


def test_a_missing_choice_is_a_button_that_can_be_taken_back(page, base):
    """An incomplete question asks for its missing part. A choice stands in the address, and the top bar follows a choice of product."""
    _open(page, base, "What if receipts fall?")
    page.get_by_role("group", name="How much less?").get_by_role("button", name="100 kb/d").press("Enter")
    page.get_by_text("lower than otherwise").first.wait_for()
    _calm(page)
    assert "Size \u2212100 kb/d" in _inputs(page) and _query(page)["pick-size"] == "100 kb/d"
    page.locator("dl").get_by_role("combobox", name=re.compile("^Product")).click()
    page.get_by_role("option", name=re.compile("^Gasoline")).click()
    page.wait_for_url("**p=GASOLINE**")
    _calm(page)
    assert "East Coast gasoline stocks" in page.locator("[aria-live] p").first.inner_text()
    page.get_by_role("button", name=re.compile("^Undo your choice")).click()
    page.get_by_role("group", name="How much less?").get_by_role("button", name="50 kb/d").wait_for()
    assert "pick-size" not in _query(page)
    # A size that no button offers can be typed. It completes the question.
    page.keyboard.press("q")
    page.keyboard.type("150 kb/d")
    page.keyboard.press("Enter")
    page.get_by_text("lower than otherwise").first.wait_for()
    _calm(page)
    assert "Size \u2212150 kb/d" in _inputs(page) and _query(page)["q"] == "What if receipts fall? 150 kb/d"


def test_a_conversation_needs_no_mouse(page, base):
    """Q goes to the line, a short question follows on from the answer, the up arrow brings one back, and the transcript opens an old answer again."""
    page.goto(f"{base}/assistant")
    _calm(page)
    page.keyboard.press("q")
    page.keyboard.type("How tight is East Coast distillate?")
    page.keyboard.press("Enter")
    _panel(page, "How tight is East Coast distillate?").wait_for()
    _calm(page)
    page.keyboard.type("and on the Gulf Coast?")
    page.keyboard.press("Enter")
    _panel(page, "and on the Gulf Coast?").wait_for()
    _calm(page)
    assert "Region Gulf Coast" in _inputs(page) and "Product Distillate" in _inputs(page) and "tightness" in _inputs(page)
    line = page.get_by_role("textbox", name="Question")
    page.keyboard.press("ArrowUp")
    page.keyboard.press("ArrowUp")
    assert line.input_value() == "How tight is East Coast distillate?"
    page.keyboard.press("Escape")
    assert line.input_value() == ""
    # The newest question stands on top. The arrow keys walk the list.
    log = _panel(page, "Transcript").locator("ol button")
    assert log.count() == 2 and log.first.inner_text().startswith("and on the Gulf Coast?")
    log.first.focus()
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    _panel(page, "How tight is East Coast distillate?").wait_for()
    _calm(page)
    assert "Region East Coast" in _inputs(page) and log.count() == 2
    page.reload()
    _panel(page, "How tight is East Coast distillate?").wait_for()
    assert log.count() == 2
    # What was pressed with the keyboard goes away with the old answer. The question line has the keyboard then.
    in_line = "document.activeElement.getAttribute('aria-label') === 'Question'"
    _panel(page, "Next steps").get_by_role("button", name="All questions").press("Enter")
    page.wait_for_function(in_line)
    page.get_by_role("link", name=FIRST).press("Enter")
    _panel(page, FIRST).wait_for()
    _calm(page)
    page.wait_for_function(in_line)


def test_what_a_question_keeps_from_the_one_before_stands_on_one_line(page, base):
    """A follow-up about a scenario keeps all of its inputs. One line says so, and not a remark beside each of them."""
    _open(page, base, "What happens if East Coast receipts fall by 100 kb/d?")
    page.keyboard.press("q")
    page.keyboard.type("which region is hit hardest?")
    page.keyboard.press("Enter")
    page.get_by_text("is hit hardest").first.wait_for()
    _calm(page)
    said = _inputs(page)
    assert said.count("rom the question before") == 1 and "Region: East Coast; " in said and "Asked Where it hurts most" in said


def test_another_answer_starts_at_its_top_also_on_a_phone(page, base):
    """A phone shows one long column. The next answer must not open in the middle, and the list of old questions must not pull the screen down to itself."""
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(f"{base}/assistant")
    _calm(page)
    top = lambda: page.locator("[aria-live] p").first.bounding_box()["y"]
    for press in (lambda: page.get_by_role("link", name=FIRST).click(), lambda: _panel(page, "Next steps").locator("section", has_text="Ask next").get_by_role("link").first.click()):
        before = page.url
        press()
        page.wait_for_url(lambda url: url != before)
        page.locator("[aria-live] p").first.wait_for()
        _calm(page)
        page.wait_for_function("document.querySelector('[aria-live] p').getBoundingClientRect().top < innerHeight")
        assert 0 < top() < 844


def test_a_question_can_be_stopped_and_a_failure_tried_again(page, base):
    """Esc stops a slow question and puts its words back in the line. An error says what happened, and "Try again" brings the answer."""
    state, held = {"now": "slow"}, []

    def reply(route):
        if state["now"] == "slow":
            held.append(route)
        elif state["now"] == "broken":
            route.fulfill(status=503, json={"error": "BARREL is busy."})
        else:
            route.fallback()

    page.route("**/api/assistant/ask**", reply)
    page.goto(f"{base}/assistant")
    _calm(page)
    page.keyboard.press("q")
    page.keyboard.type("What is the price of WTI?")
    page.keyboard.press("Enter")
    page.get_by_role("button", name="Stop").wait_for()
    page.keyboard.press("Escape")
    line = page.get_by_role("textbox", name="Question")
    page.get_by_role("button", name="Stop").wait_for(state="detached")
    held.pop().abort()
    assert line.input_value() == "What is the price of WTI?" and "q" not in _query(page)
    state["now"] = "broken"
    page.keyboard.press("Enter")
    page.get_by_text("BARREL is busy.").wait_for()
    state["now"] = "fine"
    page.get_by_role("button", name="Try again").click()
    page.get_by_text("WTI crude at Cushing was").first.wait_for()


def test_what_it_cannot_answer_leads_to_what_it_can(page, base):
    """A refusal is plain, shows no table, and its suggestion is a question that has an answer. An answer to a part of the question says so and offers the other part."""
    _open(page, base, "What are New England ethanol stocks?", "&p=ETHANOL&r=P1A")
    page.get_by_text("I cannot answer that from the data here. EIA does not publish New England ethanol stocks.").first.wait_for()
    assert page.get_by_role("grid").count() == 0
    page.get_by_role("link", name="What are East Coast ethanol stocks?").click()
    page.get_by_text("East Coast ethanol stocks were").first.wait_for()
    # A page of the same view opens from the answer, and the question is still here on the way back.
    _panel(page, "Next steps").get_by_role("link", name="Inventories", exact=True).click()
    page.wait_for_url("**/inventories**")
    assert _query(page)["p"] == "ETHANOL"
    page.go_back()
    page.get_by_text("East Coast ethanol stocks were").first.wait_for()
    # A stress test covers one region. The screen names it right under the answer, and a button tests the other one.
    _open(page, base, "How much distillate would the Gulf Coast have to lose before East Coast stocks hit a record low?")
    said = page.locator("[aria-live]").first
    assert said.locator("p").first.inner_text().startswith("The East Coast would have to lose")
    assert "This one tests the East Coast." in said.locator("p").nth(1).inner_text() and "It leaves out the Gulf Coast." in said.locator("p").nth(1).inner_text()
    page.get_by_role("button", name="Gulf Coast instead").click()
    page.get_by_text("The Gulf Coast would have to lose").first.wait_for()
    _calm(page)
    assert "It leaves out the East Coast." in said.locator("p").nth(1).inner_text() and _query(page)["pick-region"] == "P3"
