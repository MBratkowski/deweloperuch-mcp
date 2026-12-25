"""``deweloperuch stats rentals``: the short-term rental listings of a place. The command
parses its request and executes the use case in a session (``call``: a package error ends
the run with its code), then hands the result to its presenter. Registered in the ``stats``
group by ``consumers.cli.app``."""

from typing import Annotated

import typer

from deweloperuch_mcp.bootstrap import Session
from deweloperuch_mcp.consumers.cli.presenters.get_short_term_rentals_cli_presenter import (
    GetShortTermRentalsCliPresenter,
)
from deweloperuch_mcp.consumers.cli.support.common import JsonFlag, call
from deweloperuch_mcp.models.short_term_rentals import DEFAULT_PLACES_LIMIT
from deweloperuch_mcp.usecases.get_short_term_rentals import (
    GetShortTermRentalsRequest,
    GetShortTermRentalsResult,
)


def stats_rentals(
    ctx: typer.Context,
    location: Annotated[
        str,
        typer.Argument(
            help="polska, powiat (np. powiat-tatrzanski) albo miasto (np. warszawa, zakopane)."
        ),
    ],
    district: Annotated[
        str | None,
        typer.Option(help="Dzielnica miasta, np. Wola.", show_default=False),
    ] = None,
    limit: Annotated[
        int,
        typer.Option(help="Ile miejsc rankingu pokazać, 1–380 (380: wszystkie powiaty)."),
    ] = DEFAULT_PLACES_LIMIT,
    as_json: JsonFlag = False,
) -> None:
    """Pokaż, ile jest obiektów najmu krótkoterminowego w Polsce, powiecie, mieście albo
    dzielnicy, jak zmieniała się ich liczba i gdzie jest ich najwięcej."""

    def get(session: Session) -> GetShortTermRentalsResult:
        request = GetShortTermRentalsRequest.parse(
            location=location, district=district, limit=limit
        )
        return session.get_short_term_rentals.execute(request)

    result = call(ctx, get)
    GetShortTermRentalsCliPresenter(as_json=as_json).present(result)
