"""The issue about the daily live check (.github/scripts/report_live_check.py, run by
.github/workflows/live.yml), offline: GitHub is ``FakeGitHub``, which answers the script's
``gh`` calls from memory."""

from pathlib import Path
from typing import Any

import pytest

import report_live_check as check
from support.fakes.github_issues import REPO, FakeGitHub
from support.paths import LIVE_WORKFLOW

RUN = "https://github.com/MBratkowski/deweloperuch-mcp/actions/runs/1"
OFFERS = "tests.e2e.test_live_mcp::test_offers"
MARKET = "tests.e2e.test_live_mcp::test_market"


@pytest.fixture
def github() -> FakeGitHub:
    return FakeGitHub()


@pytest.fixture
def day(github: FakeGitHub, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Report one run; returns what the workflow reads from ``GITHUB_OUTPUT``."""

    def report(code: str, *failed: str, options: tuple[str, ...] = ("--can-repair",)) -> str:
        result = tmp_path / "result"
        result.mkdir(exist_ok=True)
        cases = "".join(
            '<testcase classname="{}" name="{}"><failure message="Serwis mógł się zmienić"/>'
            "</testcase>".format(*test.split("::"))
            for test in failed
        )
        (result / "junit.xml").write_text(
            f'<testsuites><testsuite><testcase classname="a" name="ok"/>{cases}</testsuite>'
            "</testsuites>",
            encoding="utf-8",
        )
        (result / "pytest.log").write_text("first\nlast line of the log\n", encoding="utf-8")
        output = tmp_path / "output"
        output.write_text("", encoding="utf-8")
        monkeypatch.setenv("GITHUB_OUTPUT", str(output))
        given = ["--repo", REPO, "--exit-code", code, "--result", str(result), "--run-url", RUN]
        assert check.main([*given, *options], github) == 0
        return output.read_text(encoding="utf-8")

    return report


def test_a_failed_tool_opens_an_issue_and_starts_the_repair(github: FakeGitHub, day: Any) -> None:
    assert day("1", OFFERS) == "issue=1\nrepair=true\n"

    [issue] = github.issues
    assert issue["title"] == check.TITLES[check.FAILED]
    for part in (OFFERS, "Serwis mógł się zmienić", RUN, "last line of the log", "was started"):
        assert part in issue["body"]


@pytest.mark.parametrize(
    ("code", "kind"),
    [
        ("3", check.STOPPED),
        ("4", check.UNAVAILABLE),
        ("2", check.BROKEN),
        ("", check.BROKEN),
    ],
)
def test_other_red_runs_open_an_issue_without_a_repair(
    github: FakeGitHub, day: Any, code: str, kind: str
) -> None:
    assert day(code, OFFERS, options=("--can-repair", "--force-repair")).endswith("repair=false\n")

    assert github.issues[0]["title"] == check.TITLES[kind]
    assert check.ADVICE[kind] in github.issues[0]["body"]


def test_a_run_without_a_result_is_reported(github: FakeGitHub, tmp_path: Path) -> None:
    given = ["--repo", REPO, "--exit-code", "", "--result", str(tmp_path / "none")]

    assert check.main([*given, "--run-url", RUN], github) == 0

    assert github.issues[0]["title"] == check.TITLES[check.BROKEN]


def test_a_green_run_closes_the_issue_and_opens_none(github: FakeGitHub, day: Any) -> None:
    assert day("0") == "issue=\nrepair=false\n"
    assert github.issues == []

    day("4")
    assert day("0") == "issue=\nrepair=false\n"
    assert github.issues[0]["state"] == "closed"
    assert "works again" in github.issues[0]["said"][-1]["body"]


def test_the_same_failure_the_next_day_adds_nothing(github: FakeGitHub, day: Any) -> None:
    day("1", OFFERS, MARKET)

    assert day("1", MARKET, OFFERS) == "issue=1\nrepair=false\n"
    assert len(github.issues) == 1 and github.issues[0]["said"] == []


def test_another_failed_test_starts_the_repair_again(github: FakeGitHub, day: Any) -> None:
    day("1", OFFERS)

    assert day("1", OFFERS, MARKET) == "issue=1\nrepair=true\n"
    assert day("1", MARKET) == "issue=1\nrepair=false\n"  # tried; a changed report all the same
    assert len(github.issues[0]["said"]) == 2


def test_a_failure_after_an_outage_starts_the_repair(github: FakeGitHub, day: Any) -> None:
    day("4")

    assert day("1", OFFERS) == "issue=1\nrepair=true\n"


def test_a_run_by_hand_starts_the_repair_again(day: Any) -> None:
    day("1", OFFERS)

    assert day("1", OFFERS, options=("--can-repair", "--force-repair")).endswith("repair=true\n")


def test_without_a_credential_the_issue_says_so_and_the_repair_waits(
    github: FakeGitHub, day: Any
) -> None:
    assert day("1", OFFERS, options=()) == "issue=1\nrepair=false\n"
    assert "CLAUDE_CODE_OAUTH_TOKEN" in github.issues[0]["body"]

    assert day("1", OFFERS) == "issue=1\nrepair=true\n"  # the secret was added


def test_failed_run_without_failed_tests_is_repaired_once(day: Any) -> None:
    """Exit code 1 without a failed test: the request counter broke or the budget ran out."""
    assert day("1").endswith("repair=true\n")
    assert day("1").endswith("repair=false\n")


def test_what_other_people_write_does_not_count(github: FakeGitHub, day: Any) -> None:
    stranger = check.Record(check.FAILED, [OFFERS], repair=True).hidden()
    github.add("stranger", "not ours", stranger)
    day("4")
    github.say(github.issues[1], "stranger", stranger)

    assert day("1", OFFERS) == "issue=2\nrepair=true\n"


def test_quoted_text_cannot_leave_its_code_block() -> None:
    assert check.fenced("a\n```\n@someone") == "````text\na\n```\n@someone\n````"


def test_the_workflow_uses_the_script_and_its_instructions() -> None:
    workflow = LIVE_WORKFLOW.read_text(encoding="utf-8")
    root = LIVE_WORKFLOW.parents[2]

    for path in (".github/scripts/report_live_check.py", ".github/repair-live-check.md"):
        assert path in workflow and (root / path).is_file()
