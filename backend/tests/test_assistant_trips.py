"""The assistant on pipeline tariffs: it reads them from the corridor's own page, with class, date and source."""

from __future__ import annotations

import pytest

from barrel.assistant import engine
from barrel.assistant.engine import AssistantAsk

pytestmark = pytest.mark.data


@pytest.mark.parametrize("question", ["colonial tariff houston to linden", "plantation pipline tariff to greensboro", "What is the FERC rate on Explorer to Chicago?", "transit time colonial houston to nyh", "What is the pipeline tariff from the Gulf Coast to the East Coast for gasoline?"])
def test_a_question_about_a_pipeline_tariff_gets_the_cost_on_file(repo, question):
    a = engine.answer(repo, AssistantAsk(question=question))
    assert a.status == "answered" and a.tool.id == "corridor", a.text
    assert "typical trip" in a.text and "/bbl" in a.text and a.table.rows and a.references
    assert "chart=route" in a.links[0].to and any("no live freight market" in t for t in a.limits)


def test_the_volume_of_a_corridor_is_still_the_volume(repo):
    a = engine.answer(repo, AssistantAsk(question="How much diesel moved from PADD 3 to PADD 1?"))
    assert a.tool.id == "corridor" and "typical trip" not in a.text
