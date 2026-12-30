"""Questions in plain English, answered by a fixed set of read-only tools."""

from __future__ import annotations

from fastapi import APIRouter

from ...assistant import engine
from ...assistant.engine import AssistantAnswer, AssistantAsk, AssistantExamples
from ..deps import RepoAt

router = APIRouter(prefix="/assistant", tags=["assistant"])


@router.post("/ask", response_model=AssistantAnswer)
def ask(repo: RepoAt, question: AssistantAsk) -> AssistantAnswer:
    """Answer one question from the data, ask for a missing part, or say plainly that BARREL cannot answer.

    The question is only read. It is never run, never part of a query and never part of a file name.
    """
    return engine.answer(repo, question)


@router.get("/examples", response_model=AssistantExamples)
def examples() -> AssistantExamples:
    """The example questions, the tools and whether a language model is on."""
    return engine.examples()
