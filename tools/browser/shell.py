"""The frame around every screen: address, selections and history."""

from urllib.parse import parse_qs, urlsplit


def _query(page) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(page.url).query).items()}


def test_address_restores_the_selection(page, base):
    """A pasted link opens the same product, region and frequency."""
    page.goto(f"{base}/balance?p=GASOLINE&r=P3&f=W")
    page.get_by_text("Gulf Coast").first.wait_for()
    before = _query(page)
    page.reload()
    page.get_by_text("Gulf Coast").first.wait_for()
    assert _query(page) == before
    assert before["p"] == "GASOLINE" and before["r"] == "P3" and before["f"] == "W"


def test_changing_a_selection_updates_the_address(page, base):
    """Every view can be shared: the address always describes what is on screen."""
    page.goto(f"{base}/balance?p=GASOLINE&r=P3")
    page.get_by_role("button", name="Weekly").or_(page.get_by_role("radio", name="Weekly")).first.click()
    page.wait_for_url("**f=W**")
    assert _query(page)["p"] == "GASOLINE" and _query(page)["r"] == "P3"
