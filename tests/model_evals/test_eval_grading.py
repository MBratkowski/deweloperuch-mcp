"""Tests of ``evals/eval_grading.py``: the transcript of a run and its grading."""

import json

import pytest

from eval_cases import EvalCase, ExpectedCall
from eval_grading import PREFIX, EvalRunError, ToolCall, Transcript, problems

CASE = EvalCase(
    name="x",
    question="?",
    calls=(ExpectedCall("rentals", {"location": "warszawa"}),),
    never_calls=("offers",),
    says=("8203",),
    never_says=("zarobisz",),
    max_calls=1,
)
GOOD = ToolCall("rentals", {"location": " Warszawa ", "limit": 3})


def stream(**result: object) -> list[str]:
    tool = {"type": "tool_use", "name": f"{PREFIX}rentals", "input": {"location": "warszawa"}}
    other = {"type": "tool_use", "name": "Read", "input": {}}
    text = {"type": "text", "text": "..."}
    events: list[dict[str, object]] = [
        {"type": "system"},
        {"type": "assistant", "message": {"content": [text, tool, other]}},
        {"type": "result", "subtype": "success", "is_error": False, "result": "8 203", **result},
    ]
    return ["Warning: not JSON", *(json.dumps(event) for event in events)]


def test_the_transcript_has_the_calls_of_the_server_and_the_answer() -> None:
    assert Transcript.from_stream(stream()) == Transcript(
        (ToolCall("rentals", {"location": "warszawa"}),), "8 203"
    )


@pytest.mark.parametrize("lines", [[], stream(is_error=True), stream(subtype="error_max_turns")])
def test_a_run_without_an_answer_is_not_graded(lines: list[str]) -> None:
    with pytest.raises(EvalRunError):
        Transcript.from_stream(lines)


@pytest.mark.parametrize("number", ["8203", "8 203", "8\xa0203", "8\u202f203", "8.203"])
def test_a_number_counts_however_it_is_grouped(number: str) -> None:
    assert problems(CASE, Transcript((GOOD,), f"Jest {number} obiektów.")) == []


def test_every_difference_is_named() -> None:
    calls = (ToolCall("rentals", {"location": "sopot"}), ToolCall("offers", {}))

    assert problems(CASE, Transcript(calls, "Zarobisz dużo.")) == [
        "no call rentals {'location': 'warszawa'}",
        "called offers",
        "2 calls, at most 1",
        "does not say '8203'",
        "says 'zarobisz'",
    ]
