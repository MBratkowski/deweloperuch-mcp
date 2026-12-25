"""Asks a model the questions of ``eval_cases`` and grades what it did (``eval_grading``).

    uv run python evals/run_evals.py [--case NAME ...] [--runs N] [--model MODEL]

The model is Claude Code (``claude -p``, signed in on this machine), with the offline MCP
server as its only tools. A run costs tokens of that account and sends nothing to
deweloperuch.pl. Exit code: 0 every run passed, 1 some did not, 2 the evals could not run.
"""

import argparse
import json
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

from eval_cases import CASES, EvalCase
from eval_grading import SERVER, EvalRunError, Transcript, problems

OFFLINE_SERVER = Path(__file__).resolve().parent / "offline_server.py"
TIMEOUT_S = 300


def command(case: EvalCase, model: str | None) -> list[str]:
    """No built-in tools, no settings, plugins or other MCP servers of the user."""
    servers = {SERVER: {"command": sys.executable, "args": [str(OFFLINE_SERVER)]}}
    asked = ["claude", "-p", case.question, "--output-format", "stream-json", "--verbose"]
    asked += ["--strict-mcp-config", "--mcp-config", json.dumps({"mcpServers": servers})]
    asked += ["--tools", "", "--allowedTools", f"mcp__{SERVER}", "--setting-sources", ""]
    asked += ["--no-session-persistence"]
    return asked if model is None else [*asked, "--model", model]


def ask(case: EvalCase, model: str | None) -> Transcript:
    # An empty folder: no CLAUDE.md or code of this repository to read the answer from.
    with tempfile.TemporaryDirectory() as folder:
        try:
            done = subprocess.run(
                command(case, model),
                cwd=folder,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=TIMEOUT_S,
                check=False,
            )
        except FileNotFoundError as missing:
            raise EvalRunError("no `claude` command: install Claude Code") from missing
        except subprocess.TimeoutExpired as late:
            raise EvalRunError(f"no answer within {TIMEOUT_S} s") from late
    return Transcript.from_stream(done.stdout.splitlines())


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Model evals of the MCP tools (offline data).")
    parser.add_argument("--case", action="append", choices=[case.name for case in CASES])
    parser.add_argument("--runs", type=int, default=1, help="how many times to ask each question")
    parser.add_argument("--model", help="a model of Claude Code; its default when not given")
    options = parser.parse_args(argv)
    asked = passed = 0
    for case in CASES:
        if options.case and case.name not in options.case:
            continue
        for _ in range(options.runs):
            try:
                transcript = ask(case, options.model)
            except EvalRunError as error:
                print(f"cannot run {case.name}: {error}", file=sys.stderr)
                return 2
            found = problems(case, transcript)
            asked += 1
            passed += not found
            print(f"{'FAIL' if found else 'ok  '} {case.name}")
            if found:
                calls = [(call.tool, dict(call.arguments)) for call in transcript.calls]
                print("\n".join(f"     {problem}" for problem in found))
                print(f"     calls: {calls}\n     answer: {transcript.answer}")
    print(f"{passed} of {asked} passed")
    return 0 if passed == asked else 1


if __name__ == "__main__":
    raise SystemExit(main())
