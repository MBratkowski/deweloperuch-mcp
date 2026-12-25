"""Tests of ``evals/run_evals.py`` with the model faked."""

import pytest

import run_evals
from eval_cases import CASES
from eval_grading import EvalRunError, ToolCall, Transcript


def test_the_model_gets_only_the_offline_server() -> None:
    asked = run_evals.command(CASES[0], "haiku")

    assert asked[:3] == ["claude", "-p", CASES[0].question]
    assert "--strict-mcp-config" in asked and asked[asked.index("--tools") + 1] == ""
    assert "offline_server.py" in asked[asked.index("--mcp-config") + 1]
    assert asked[-2:] == ["--model", "haiku"]


@pytest.mark.parametrize(("answer", "code"), [("8203, listopad", 0), ("Nie wiem.", 1)])
def test_the_exit_code_says_whether_every_run_passed(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], answer: str, code: int
) -> None:
    calls = (ToolCall("get_short_term_rentals", {"location": "warszawa"}),)
    monkeypatch.setattr(run_evals, "ask", lambda *_: Transcript(calls, answer))

    assert run_evals.main(["--case", "count_of_a_city", "--runs", "2"]) == code
    assert f"{0 if code else 2} of 2 passed" in capsys.readouterr().out


def test_evals_that_cannot_run_are_not_a_failed_model(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def refused(*_: object) -> Transcript:
        raise EvalRunError("not signed in")

    monkeypatch.setattr(run_evals, "ask", refused)

    assert run_evals.main([]) == 2
    assert "not signed in" in capsys.readouterr().err
