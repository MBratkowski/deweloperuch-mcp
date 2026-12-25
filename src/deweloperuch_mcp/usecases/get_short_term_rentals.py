"""Use case ``GetShortTermRentals``: how many short-term rental listings a place has, how
that changed, where in it they are and how it stands among the powiats of Poland."""

from dataclasses import dataclass
from typing import Self

from deweloperuch_mcp.models.errors import InvalidInputError
from deweloperuch_mcp.models.short_term_rentals import (
    DEFAULT_PLACES_LIMIT,
    PLACES_LIMIT_MAX,
    AreaLevel,
    PlacesLimit,
    RentalArea,
    RentalLocation,
    RentalRanking,
    RentalStanding,
    ShortTermRentals,
)
from deweloperuch_mcp.models.values import DistrictName
from deweloperuch_mcp.usecases.ports import ShortTermRentalsLinks, ShortTermRentalsSource
from deweloperuch_mcp.usecases.support.arguments import ParameterCheck
from deweloperuch_mcp.usecases.support.failures import ReportedAs

DISTRICT_NEEDS_A_CITY = (
    "district działa tylko z miastem w location (np. location=warszawa, district=Wola); dla "
    "polska i powiatów pomiń district."
)


@dataclass(frozen=True, kw_only=True)
class GetShortTermRentalsRequest:
    """The place and how many of the places in it to show, checked (``parse``) before
    anything is sent."""

    location: RentalLocation
    district: DistrictName | None = None
    limit: PlacesLimit = PlacesLimit()

    @classmethod
    def parse(
        cls, *, location: object, district: object = None, limit: object = DEFAULT_PLACES_LIMIT
    ) -> Self:
        """Checked in this order: location, district, limit; then that a district comes
        with a city. A refusal names the parameter (``InvalidInputError``)."""
        with ParameterCheck():
            request = cls(
                location=RentalLocation.parse(location),
                district=DistrictName.parse(district),
                limit=PlacesLimit.parse(limit),
            )
        if request.district is not None and not request.location.has_districts:
            raise InvalidInputError(DISTRICT_NEEDS_A_CITY)
        return request

    @property
    def subject(self) -> str:
        """``warszawa`` or ``Wola (warszawa)``, for messages."""
        where = self.location.value
        return where if self.district is None else f"{self.district.text} ({where})"


@dataclass(frozen=True, kw_only=True)
class GetShortTermRentalsResult:
    """The rentals with the service's page that shows them (D12)."""

    rentals: ShortTermRentals
    stats_url: str | None

    @property
    def hint(self) -> str | None:
        """What is missing and why, and what to do when the list is cut (D4)."""
        area = self.rentals.area
        if area.history is None:
            return (
                "Serwis nie znalazł w tym miejscu żadnych obiektów najmu krótkoterminowego i "
                "nie podaje daty pomiaru."
            )
        said = [self._no_standing(area), self._no_places(area), self._cut()]
        return " ".join(part for part in said if part) or None

    def _no_standing(self, area: RentalArea) -> str | None:
        """[P 2026-12-25] the page of a powiat leaves out measurements without listings
        (powiat żuromiński: the last one of 2026-09-26, while the country's data of
        2026-11-28 has 0 for it); a page not refreshed yet would look the same [W]."""
        if area.level is not AreaLevel.POWIAT or self.rentals.standing is not None:
            return None
        return (
            "Ostatni pomiar tego miejsca ma inną datę niż ostatni pomiar kraju, dlatego nie ma "
            "udziału ani miejsca w kraju. Serwis pomija pomiary, w których nic nie znalazł, "
            "więc count może być nieaktualne: teraz może tu nie być żadnych obiektów."
        )

    def _no_places(self, area: RentalArea) -> str | None:
        if area.level is not AreaLevel.POWIAT or self.rentals.ranking is not None:
            return None
        return "Serwis nie podaje podziału tego miejsca na dzielnice ani miejscowości."

    def _cut(self) -> str | None:
        ranking = self.rentals.ranking
        if ranking is None or not ranking.truncated:
            return None
        shown = f"Pokazano {ranking.returned} z {ranking.total} miejsc z największą liczbą obiektów"
        if ranking.listed > ranking.returned:
            return f"{shown}; więcej pokaże większe limit (najwyżej {PLACES_LIMIT_MAX})."
        return f"{shown}; pozostałych serwis nie wymienia."


class GetShortTermRentals:
    """One page of the service per place and, for the country and a powiat, the counts of
    every powiat; the domain ranks and cuts them (D4)."""

    def __init__(self, source: ShortTermRentalsSource, links: ShortTermRentalsLinks) -> None:
        self._source = source
        self._links = links

    def execute(self, request: GetShortTermRentalsRequest) -> GetShortTermRentalsResult:
        with ReportedAs(
            f"Najem krótkoterminowy dla {request.subject!r}", not_found=self._unknown(request)
        ):
            area = (
                self._source.country()
                if request.location.whole_country
                else self._source.place(request.location, request.district)
            )
            standing = self._standing(area)
        ranking = (
            None if area.breakdown is None else RentalRanking.of(area.breakdown, request.limit)
        )
        return GetShortTermRentalsResult(
            rentals=ShortTermRentals(area=area, ranking=ranking, standing=standing),
            stats_url=self._links.short_term_rentals(request.location, request.district),
        )

    def _standing(self, area: RentalArea) -> RentalStanding | None:
        if area.level is not AreaLevel.POWIAT or area.history is None:
            return None
        return RentalStanding.of(area.history.latest, self._source.powiats())

    @staticmethod
    def _unknown(request: GetShortTermRentalsRequest) -> str:
        city = request.location.value
        if request.district is not None:
            return (
                f"Serwis nie ma danych o najmie krótkoterminowym dla dzielnicy "
                f"{request.district.text!r} w {city!r}. Nazwy dzielnic, które zna, pokaże to "
                f"samo zapytanie z location={city} bez district; jeśli i ono się nie uda, slug "
                "miasta jest błędny."
            )
        return (
            f"Serwis nie ma danych o najmie krótkoterminowym dla {city!r}. Podaj polska, powiat "
            "(np. powiat-tatrzanski) albo miasto (np. warszawa) małymi literami, bez polskich "
            "znaków, z myślnikami. Powiat, którego nazwa się powtarza, ma dopisek, np. "
            "powiat-bielski-slaski. Slug miasta podaje search_locations. Jeśli nazwa jest "
            "poprawna, nie ponawiaj; powiedz to użytkownikowi."
        )
