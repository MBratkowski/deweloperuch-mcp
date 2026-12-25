"""``ShortTermRentalsApi``: the short-term rental listings of a place, the
``ShortTermRentalsSource`` port, over two channels [P 2026-12-25]: the page
``/statystyki/{place}/najem-krotkoterminowy`` (RSC, ``RentalPageDto``) and
``/api/statystyki/str/polska`` (``RentalPowiatsDto``), which the page of ``polska`` loads
for its map. The page of ``polska`` ranks only 30 powiats, the endpoint has them all.
"""

from functools import partial

from deweloperuch_mcp.api.dto.place_names_dto import PlaceNamesDto
from deweloperuch_mcp.api.dto.rental_page_dto import RentalPageDto
from deweloperuch_mcp.api.dto.rental_powiats_dto import RentalPowiatsDto
from deweloperuch_mcp.api.http.json_endpoint import JsonEndpoint
from deweloperuch_mcp.api.http.rsc_page import RscPage
from deweloperuch_mcp.api.http.transport import HttpClient
from deweloperuch_mcp.api.queries.name_slug import NameSlug
from deweloperuch_mcp.models.errors import NotFoundError
from deweloperuch_mcp.models.short_term_rentals import RentalArea, RentalBreakdown, RentalLocation
from deweloperuch_mcp.models.values import WHOLE_COUNTRY, DistrictName

RENTAL_POWIATS = "/api/statystyki/str/polska"


class ShortTermRentalsApi:
    """``usecases.ports.ShortTermRentalsSource`` of the service: one request per page and
    one for the powiats; repeats are answered by the client's cache (D2, D19).
    ``rentals_page`` and ``rental_powiats`` are its resources as the service sends them."""

    def __init__(self, http: HttpClient) -> None:
        self._http = http

    def country(self) -> RentalArea:
        """The page's history with the endpoint's powiats; the page's links give the slugs
        of the powiats it ranks, also of two whose names repeat."""
        poland = RentalLocation(WHOLE_COUNTRY)
        path = self._page(poland.value)
        page = self.rentals_page(path)
        area = page.to_model(poland, path=path)
        powiats = self.rental_powiats().to_model(
            PlaceNamesDto.packaged().to_model(), page.powiat_slugs()
        )
        return RentalArea(name=area.name, level=area.level, history=area.history, breakdown=powiats)

    def place(self, location: RentalLocation, district: DistrictName | None) -> RentalArea:
        path = self.path(location, district)
        if path is None:
            raise NotFoundError(
                "Serwis nie zna żądanych danych (strona nie istnieje).",
                detail=f"dzielnica bez sluga: {district}",
            )
        return self.rentals_page(path).to_model(location, path=path)

    def powiats(self) -> RentalBreakdown:
        return self.rental_powiats().to_model(PlaceNamesDto.packaged().to_model())

    def rentals_page(self, path: str) -> RentalPageDto:
        """An unknown place or district is a 404 whose body is a flight stream
        [P 2026-12-25], a ``NotFoundError`` of the transport."""
        decode = partial(RentalPageDto.from_payload, path=path)
        return RscPage(self._http, path, unknown_404=True).read(decode)

    def rental_powiats(self) -> RentalPowiatsDto:
        """``GET /api/statystyki/str/polska`` [P 2026-12-25], without a query."""
        return JsonEndpoint(self._http, RENTAL_POWIATS).get(RentalPowiatsDto)

    @classmethod
    def path(cls, location: RentalLocation, district: DistrictName | None = None) -> str | None:
        """``/statystyki/{location}[/{district}]/najem-krotkoterminowy`` [P 2026-12-25];
        ``None`` for a district whose name gives no slug."""
        if district is None:
            return cls._page(location.value)
        slug = NameSlug.of(district.text)
        return cls._page(location.value, slug) if slug else None

    @staticmethod
    def _page(*place: str) -> str:
        segments = "/".join(HttpClient.segment(part) for part in place)
        return f"/statystyki/{segments}/najem-krotkoterminowy"
