"""Tests of ``evals/eval_cases.py`` and ``evals/offline_server.py``: every case names real
tools, and the offline server has what its answer needs."""

import json
import re

import pytest
import respx
from mcp.server.mcpserver import MCPServer

from deweloperuch_mcp import bootstrap
from eval_cases import CASES, RENTALS, EvalCase
from offline_server import saved_responses
from support.providers.mcp import TOOLS, call, data

pytestmark = pytest.mark.usefixtures("unix_sockets_for_the_event_loop")


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.name)
def test_a_case_names_real_tools_and_valid_expressions(case: EvalCase) -> None:
    assert {expected.tool for expected in case.calls} | set(case.never_calls) <= set(TOOLS)
    assert case.says or case.calls
    for expression in (*case.says, *case.never_says):
        re.compile(expression)


def test_the_names_of_the_cases_are_unique() -> None:
    assert len({case.name for case in CASES}) == len(CASES)


@pytest.mark.parametrize(
    "case", [c for c in CASES if c.calls and c.calls[0].tool == RENTALS], ids=lambda c: c.name
)
def test_the_numbers_of_a_case_are_in_the_answer_of_the_server(
    server: MCPServer[bootstrap.Session], service: respx.MockRouter, case: EvalCase
) -> None:
    saved_responses(service)
    result = json.dumps(data(call(server, RENTALS, **case.calls[0].arguments)))

    assert [e for e in case.says if e.isdigit() and e not in result] == []


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("search_offers", {"city": "warszawa", "sort": "price_asc"}),
        ("get_transaction_statistics", {"city": "warszawa"}),
        ("get_government_statistics", {"location": "warszawa", "dataset": "unemployment"}),
    ],
)
def test_the_other_tools_answer_too(
    server: MCPServer[bootstrap.Session],
    service: respx.MockRouter,
    tool: str,
    arguments: dict[str, str],
) -> None:
    saved_responses(service)

    assert data(call(server, tool, **arguments))


def test_a_place_without_a_saved_response_is_unknown(
    server: MCPServer[bootstrap.Session], service: respx.MockRouter
) -> None:
    saved_responses(service)

    assert call(server, RENTALS, location="radom").is_error is True
