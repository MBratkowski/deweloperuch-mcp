"""The real MCP server over stdio, answering from the responses saved in tests/fixtures: an
eval sends nothing to deweloperuch.pl. A page or route without a saved response is a 404.

``run_evals.py`` starts it; it can also be connected to any MCP client by hand:
``uv run python evals/offline_server.py``.
"""

import sys
import tempfile
from pathlib import Path

import respx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))

from deweloperuch_mcp import bootstrap
from deweloperuch_mcp.consumers.mcp.server import build_server
from deweloperuch_mcp.throttle import RequestLimiter
from support.golden.mcp import every_route
from support.providers.routes.rentals import UNKNOWN_PLACE_PAGE, rental_routes
from support.providers.routes.transactions import transaction_routes


def saved_responses(router: respx.MockRouter) -> None:
    every_route(router)
    transaction_routes(router)
    rental_routes(router)
    router.route().respond(
        404, content=UNKNOWN_PLACE_PAGE.read_bytes(), headers={"Content-Type": "text/x-component"}
    )


def main() -> None:
    with (
        tempfile.TemporaryDirectory() as lock_dir,
        respx.mock(assert_all_called=False) as router,
    ):
        saved_responses(router)
        limiter = RequestLimiter(
            Path(lock_dir), min_interval=0, testing_only_allow_fast_interval=True
        )
        build_server(lambda: bootstrap.Session(limiter=limiter)).run("stdio")


if __name__ == "__main__":
    main()
