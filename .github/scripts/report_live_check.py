"""Keep one GitHub issue about the daily live check (.github/workflows/live.yml).

A red run opens an issue with the label ``live-check``, or comments on the open one when
something changed since its last report; a green run closes it. The script also decides
whether Claude is started to repair the tools (the job ``repair``). It reads the result
the run left in ``--result`` and calls GitHub through the ``gh`` CLI, never deweloperuch.pl::

    GH_TOKEN=... python .github/scripts/report_live_check.py --repo OWNER/NAME \\
        --exit-code 1 --result live-result --run-url https://... [--can-repair] [--force-repair]

What a run means follows from pytest's exit code (tests/e2e/README.md):

- 0: every tool works;
- 1: a tool does not work, the only kind Claude is started for;
- 3: STOP, the service refused the runner: a person finds the cause, nothing is sent again;
- 4: the service was unavailable: the next daily run checks again;
- anything else, or nothing: the run broke before or outside the tests.

Every report ends with a hidden record of what it said (``Record``). Claude starts once for
a set of failed tests: only when one of them is in no earlier record with a repair, or with
``--force-repair`` (a run started by hand). Records count only in text written by
``github-actions[bot]``, because anyone can comment on an issue of a public repository.

``issue`` and ``repair`` (``true`` or ``false``) go to ``GITHUB_OUTPUT``.
"""

import argparse
import json
import os
import re
import subprocess
import xml.etree.ElementTree as ET
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

LABEL = "live-check"
AUTHOR = "github-actions[bot]"
PASSED, FAILED, STOPPED, UNAVAILABLE, BROKEN = "passed", "failed", "stop", "unavailable", "broken"
KINDS = {"0": PASSED, "1": FAILED, "3": STOPPED, "4": UNAVAILABLE}
TITLES = {
    FAILED: "Daily live check: MCP tools fail against deweloperuch.pl",
    STOPPED: "Daily live check: STOP, deweloperuch.pl refused the runner",
    UNAVAILABLE: "Daily live check: deweloperuch.pl was unavailable",
    BROKEN: "Daily live check: the run broke outside the tests",
}
ADVICE = {
    FAILED: "A tool named below does not work, most often because the service changed.",
    STOPPED: (
        "**Do not run the workflow again.** Disable it in the Actions tab until the cause is "
        "known: every run starts on a fresh machine, which does not remember the STOP. "
        "Claude is not started for a STOP."
    ),
    UNAVAILABLE: (
        "Nothing to repair here: the next daily run checks again and closes this issue when "
        "every tool works."
    ),
    BROKEN: "The run ended without a usable test result. Read its log.",
}
RECORD = re.compile(r"<!-- live-check: (\{.*?\}) -->")
LOG_LINES = 40
MESSAGE_LENGTH = 600
LOG_LENGTH = 6000

Gh = Callable[..., str]
"""Run ``gh`` with these arguments and return its output; raise when it fails."""


@dataclass(frozen=True)
class Failure:
    test: str
    message: str


@dataclass(frozen=True)
class Record:
    """What one report said; hidden in its text for the next runs."""

    kind: str
    tests: list[str]
    repair: bool

    def hidden(self) -> str:
        return f"<!-- live-check: {json.dumps(asdict(self))} -->"


@dataclass(frozen=True)
class Run:
    """The result of one run of the live check."""

    kind: str
    failures: list[Failure]
    log: str
    url: str

    @property
    def tests(self) -> list[str]:
        return sorted(failure.test for failure in self.failures)


@dataclass(frozen=True)
class Repair:
    """Whether Claude can be started (a credential is set) and whether a person asked."""

    possible: bool
    forced: bool


def failures(junit: Path) -> list[Failure]:
    """The failed and broken tests of pytest's JUnit report; none without a report."""
    if not junit.is_file():
        return []
    found = []
    for case in ET.parse(junit).getroot().iter("testcase"):
        for problem in (*case.findall("failure"), *case.findall("error")):
            test = f"{case.get('classname', '')}::{case.get('name', '')}"
            found.append(Failure(test, problem.get("message", "")))
            break
    return found


def read_run(exit_code: str, result: Path, url: str) -> Run:
    log = result / "pytest.log"
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines() if log.is_file() else []
    return Run(
        kind=KINDS.get(exit_code, BROKEN),
        failures=failures(result / "junit.xml"),
        log="\n".join(lines[-LOG_LINES:])[-LOG_LENGTH:],
        url=url,
    )


def fenced(text: str) -> str:
    """``text`` as a code block that it cannot close: no mentions, links or markup."""
    longest = max((len(ticks) for ticks in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}text\n{text}\n{fence}"


def report(run: Run, record: Record, can_repair: bool) -> str:
    """The text of the issue or comment about a red run."""
    parts = [ADVICE[run.kind], f"Run: {run.url}"]
    if record.repair:
        parts.append("Claude was started to repair it; its pull request will link this issue.")
    elif run.kind == FAILED and not can_repair:
        parts.append(
            "Claude was not started: the repository has neither the Actions secret "
            "`CLAUDE_CODE_OAUTH_TOKEN` nor `ANTHROPIC_API_KEY` (CONTRIBUTING.md)."
        )
    if run.failures:
        listed = (f"{found.test}\n    {found.message[:MESSAGE_LENGTH]}" for found in run.failures)
        parts.append("Failed tests:\n\n" + fenced("\n".join(listed)))
    if run.log:
        parts.append(
            "<details><summary>End of the log</summary>\n\n" + fenced(run.log) + "\n\n</details>"
        )
    return "\n\n".join([*parts, record.hidden()])


def records(issue: dict[str, Any]) -> list[Record]:
    """The records in ``issue``, oldest first, from the texts this workflow wrote."""
    texts = [issue, *issue["comments"]]
    return [
        Record(**json.loads(found))
        for text in texts
        if text["user"]["login"] == AUTHOR
        for found in RECORD.findall(text["body"] or "")
    ]


def needs_repair(run: Run, earlier: Sequence[Record], repair: Repair) -> bool:
    if run.kind != FAILED or not repair.possible:
        return False
    attempts = [record for record in earlier if record.repair]
    attempted = {test for record in attempts for test in record.tests}
    return repair.forced or not attempts or not set(run.tests) <= attempted


def open_issue(gh: Gh, repo: str) -> dict[str, Any] | None:
    """The open issue of this workflow (the oldest one) with its comments."""
    query = f"repos/{repo}/issues?state=open&labels={LABEL}&sort=created&direction=asc&per_page=100"
    for issue in json.loads(gh("api", query)):
        if issue["user"]["login"] == AUTHOR and "pull_request" not in issue:
            pages = json.loads(
                gh(
                    "api",
                    "--paginate",
                    "--slurp",
                    f"repos/{repo}/issues/{issue['number']}/comments?per_page=100",
                )
            )
            return {**issue, "comments": [comment for page in pages for comment in page]}
    return None


def comment(gh: Gh, repo: str, number: int, body: str) -> None:
    gh("api", f"repos/{repo}/issues/{number}/comments", "-f", f"body={body}")


def create(gh: Gh, repo: str, title: str, body: str) -> int:
    about = "The daily live check of every MCP tool (live.yml)"
    gh("label", "create", LABEL, "--repo", repo, "--force", "--description", about)
    fields = ("-f", f"title={title}", "-f", f"body={body}", "-f", f"labels[]={LABEL}")
    return int(json.loads(gh("api", f"repos/{repo}/issues", *fields))["number"])


def update(gh: Gh, repo: str, run: Run, repair: Repair) -> tuple[int | None, bool]:
    """Bring the issue up to date with ``run``; its number and whether to start Claude."""
    issue = open_issue(gh, repo)
    if run.kind == PASSED:
        if issue is not None:
            comment(gh, repo, issue["number"], f"Every tool works again: {run.url}")
            gh("api", "-X", "PATCH", f"repos/{repo}/issues/{issue['number']}", "-f", "state=closed")
        return None, False
    earlier = records(issue) if issue is not None else []
    record = Record(run.kind, run.tests, needs_repair(run, earlier, repair))
    body = report(run, record, repair.possible)
    if issue is None:
        return create(gh, repo, TITLES[run.kind], body), record.repair
    number = int(issue["number"])
    last = earlier[-1] if earlier else None
    if record.repair or last is None or (last.kind, last.tests) != (record.kind, record.tests):
        comment(gh, repo, number, body)
    return number, record.repair


def run_gh(*arguments: str) -> str:
    done = subprocess.run(["gh", *arguments], check=True, stdout=subprocess.PIPE, encoding="utf-8")
    return done.stdout


def main(argv: Sequence[str] | None = None, gh: Gh = run_gh) -> int:
    parser = argparse.ArgumentParser(description="Report the daily live check in an issue.")
    parser.add_argument("--repo", required=True)
    parser.add_argument("--exit-code", default="", help="pytest's; empty: it never ran")
    parser.add_argument("--result", type=Path, required=True, help="with junit.xml, pytest.log")
    parser.add_argument("--run-url", required=True)
    parser.add_argument("--can-repair", action="store_true", help="a Claude credential is set")
    parser.add_argument("--force-repair", action="store_true", help="even after an earlier try")
    given = parser.parse_args(argv)

    run = read_run(given.exit_code, given.result, given.run_url)
    number, repair = update(gh, given.repo, run, Repair(given.can_repair, given.force_repair))
    output = f"issue={number or ''}\nrepair={str(repair).lower()}\n"
    print(output, end="")
    if path := os.environ.get("GITHUB_OUTPUT"):
        with Path(path).open("a", encoding="utf-8") as file:
            file.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
