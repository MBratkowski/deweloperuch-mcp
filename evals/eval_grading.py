"""What a model did with a question, and whether it is what the case expects. Code only: no
other model judges the answer."""

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from eval_cases import EvalCase, ExpectedCall

SERVER = "deweloperuch"
PREFIX = f"mcp__{SERVER}__"
_INSIDE_A_NUMBER = re.compile(r"(?<=\d)[\s.](?=\d{3}(?!\d))")
"""A group separator of thousands: a space of any kind or a dot."""


class EvalRunError(Exception):
    """The model did not run to the end, so there is nothing to grade."""


@dataclass(frozen=True)
class ToolCall:
    tool: str
    arguments: Mapping[str, object]


@dataclass(frozen=True)
class Transcript:
    calls: tuple[ToolCall, ...]
    answer: str

    @classmethod
    def from_stream(cls, lines: Iterable[str]) -> "Transcript":
        """The output of ``claude -p --output-format stream-json --verbose``."""
        calls: list[ToolCall] = []
        for line in lines:
            if not line.startswith("{"):
                continue
            event = json.loads(line)
            if event.get("type") == "assistant":
                calls += [
                    ToolCall(block["name"].removeprefix(PREFIX), block["input"])
                    for block in event["message"]["content"]
                    if block["type"] == "tool_use" and block["name"].startswith(PREFIX)
                ]
            if event.get("type") == "result":
                if event.get("is_error") or event.get("subtype") != "success":
                    raise EvalRunError(str(event.get("result") or event.get("subtype")))
                return cls(tuple(calls), str(event["result"]))
        raise EvalRunError("the model gave no result")


def problems(case: EvalCase, transcript: Transcript) -> list[str]:
    """What differs from the case; nothing when the model passed."""
    answer = _INSIDE_A_NUMBER.sub("", transcript.answer)
    used = [call.tool for call in transcript.calls]
    found = [
        f"no call {expected.tool} {dict(expected.arguments)}"
        for expected in case.calls
        if not any(_matches(expected, call) for call in transcript.calls)
    ]
    found += [f"called {tool}" for tool in case.never_calls if tool in used]
    if case.max_calls is not None and len(used) > case.max_calls:
        found.append(f"{len(used)} calls, at most {case.max_calls}")
    found += [f"does not say {p!r}" for p in case.says if not re.search(p, answer, re.I)]
    found += [f"says {p!r}" for p in case.never_says if re.search(p, answer, re.I)]
    return found


def _matches(expected: ExpectedCall, call: ToolCall) -> bool:
    return call.tool == expected.tool and all(
        str(call.arguments.get(name)).strip().lower() == value
        for name, value in expected.arguments.items()
    )
