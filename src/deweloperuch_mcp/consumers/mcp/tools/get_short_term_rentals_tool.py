"""``GetShortTermRentalsTool``: how many short-term rental listings a place has."""

from typing import Annotated

from mcp.types import CallToolResult
from pydantic import Field

from deweloperuch_mcp.consumers.mcp.presenters.get_short_term_rentals_mcp_presenter import (
    GetShortTermRentalsMcpPresenter,
    ShortTermRentalsResult,
)
from deweloperuch_mcp.consumers.mcp.support.calls import SessionContext, run, session_of
from deweloperuch_mcp.consumers.mcp.support.inputs import OptionalChoice, whole_or
from deweloperuch_mcp.consumers.mcp.support.tool_base import ToolBase
from deweloperuch_mcp.models.short_term_rentals import DEFAULT_PLACES_LIMIT, PLACES_LIMIT_MAX
from deweloperuch_mcp.usecases.get_short_term_rentals import GetShortTermRentalsRequest

Limit = Annotated[int, Field(ge=1, le=PLACES_LIMIT_MAX)]


class GetShortTermRentalsTool(ToolBase):
    # Facts below are [P 2026-12-25] (tests/fixtures/rsc/rentals_*_20261225.rsc,
    # tests/fixtures/api/rentals_powiats_20261225.json): 8 measurements since 2026-03-18 for
    # Poland, powiats and cities with powiat rights, one (2026-09-26) for districts and
    # smaller towns; no prices, occupancy or income anywhere on the pages. A full list of
    # powiats (374) is about 55 thousand characters.
    name = "get_short_term_rentals"
    title = "Najem krótkoterminowy"
    description = """\
Zwraca liczbę obiektów najmu krótkoterminowego (ogłoszeń noclegów jak na Airbnb czy \
Booking) w Polsce, powiecie, mieście albo dzielnicy: ile ich jest, jak zmienia się ich \
liczba i gdzie jest ich najwięcej. Dla polska daje ranking powiatów. Najmu \
długoterminowego nie ma w żadnym narzędziu; ceny mieszkań dają search_offers i \
get_transaction_statistics.

Zwraca count z measured_on, measurements (wszystkie pomiary), change_since_previous, \
change_since_first; dla powiatu i miasta na prawach powiatu także share_of_poland_pct i \
position_in_poland; places (ranking powiatów, dzielnic albo miejscowości: count, share_pct, dla \
powiatów też first_count i change) z total, returned, truncated; hint, note i stats_url \
(link dla użytkownika).

Ograniczenia: nie ma cen za noc, obłożenia ani przychodów, więc nie wyliczaj z tego \
opłacalności najmu. Pomiary są mniej więcej co miesiąc od marca 2026 i zależą od sezonu: \
nie nazywaj zmiany między miesiącami trendem. Dzielnice i mniejsze miejscowości mają jeden \
pomiar, zwykle starszy niż miasto lub powiat."""

    async def __call__(
        self,
        location: Annotated[
            str,
            Field(
                title="Miejsce",
                description=(
                    "polska (cały kraj i ranking powiatów), powiat (powiat-tatrzanski, "
                    "powiat-pucki) albo miasto lub miejscowość (warszawa, zakopane): nazwa "
                    "małymi literami bez polskich znaków, z myślnikami zamiast spacji. Powiat, "
                    "którego nazwa się powtarza, ma dopisek, np. powiat-bielski-slaski. Slugi "
                    "zwraca pole location w places."
                ),
            ),
        ],
        ctx: SessionContext,
        district: Annotated[
            str | None,
            OptionalChoice,
            Field(
                title="Dzielnica",
                description=(
                    "Nazwa dzielnicy miasta z location, np. Wola albo Praga-Południe; tylko z "
                    "miastem. Brak = całe miasto z listą dzielnic (do porównania dzielnic "
                    "wystarczy jedno takie wywołanie)."
                ),
            ),
        ] = None,
        limit: Annotated[
            Limit,
            whole_or(DEFAULT_PLACES_LIMIT),
            Field(
                title="Liczba miejsc",
                description=(
                    "Ile pierwszych miejsc rankingu places zwrócić, 1–380, domyślnie 20. "
                    "380 = wszystkie powiaty (ok. 55 tys. znaków): tylko gdy użytkownik chce "
                    "pełnych danych."
                ),
            ),
        ] = DEFAULT_PLACES_LIMIT,
    ) -> Annotated[CallToolResult, ShortTermRentalsResult]:
        session = session_of(ctx)

        def get() -> ShortTermRentalsResult:
            request = GetShortTermRentalsRequest.parse(
                location=location, district=district, limit=limit
            )
            return GetShortTermRentalsMcpPresenter().present(
                session.get_short_term_rentals.execute(request)
            )

        return await run(get)
