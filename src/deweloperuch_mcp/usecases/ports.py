"""Ports (D13): how the domain and the use cases see the outside world.

Plain ``typing.Protocol`` classes that speak domain types only. The adapters of
deweloperuch.pl implement them (``deweloperuch_mcp.api``) and
``deweloperuch_mcp.bootstrap`` wires them into the use cases; tests may pass fakes.

Every port raises the domain's errors (``models.errors``): ``NotFoundError`` when the
service does not know what was asked for, ``UnexpectedResponseError`` when its answer
does not match the contract, and the errors of the transport (STOP, limiter, service,
closed session) as they are. The use cases say what each of them is about.
"""

import datetime as dt
from collections.abc import Callable, Mapping
from typing import Protocol, TypeVar

from deweloperuch_mcp.models.building import (
    Building,
    BuildingRef,
    BuildingSlug,
    NeighbourhoodTrend,
)
from deweloperuch_mcp.models.developer_match import DeveloperMatches, DeveloperName, MatchCount
from deweloperuch_mcp.models.developer_profile import DeveloperProfile
from deweloperuch_mcp.models.district import District
from deweloperuch_mcp.models.government_statistics import Dataset, LocationStatistics
from deweloperuch_mcp.models.indicator_ranking import Indicator, IndicatorValues
from deweloperuch_mcp.models.investment import Investment
from deweloperuch_mcp.models.investment_summary import (
    InvestmentMatches,
    InvestmentName,
    InvestmentSummary,
)
from deweloperuch_mcp.models.investment_summary import InvestmentsLimit as SearchLimit
from deweloperuch_mcp.models.location import LocationMatches
from deweloperuch_mcp.models.location_ranking import LocationTransactions, PowiatTransactions
from deweloperuch_mcp.models.market_statistics import CityOffers
from deweloperuch_mcp.models.offer import InvestmentRef, OfferSearchCriteria, OfferSearchPage
from deweloperuch_mcp.models.place import Place
from deweloperuch_mcp.models.price_history import PriceEvent
from deweloperuch_mcp.models.short_term_rentals import RentalArea, RentalBreakdown, RentalLocation
from deweloperuch_mcp.models.transaction_series import (
    Granularity,
    TransactionCity,
    TransactionSeries,
)
from deweloperuch_mcp.models.valuation import Valuation, ValuationSubject
from deweloperuch_mcp.models.values import (
    CitySlug,
    DeveloperSlug,
    DistrictName,
    InvestmentSlug,
    LocationQuery,
    LocationSlug,
    OfferId,
    Slug,
)


class LocationDirectory(Protocol):
    """Cities, districts and streets by a part of their name."""

    def cities(self, query: LocationQuery) -> LocationMatches:
        """Cities whose name contains ``query``, with their offer counts."""
        ...

    def districts_and_streets(self, query: LocationQuery) -> LocationMatches:
        """Districts and streets whose name contains ``query``, with coordinates."""
        ...


class OfferCatalog(Protocol):
    """The offers of developers' price lists."""

    def search(self, criteria: OfferSearchCriteria) -> OfferSearchPage:
        """One page of the offers matching ``criteria``; ``NotFoundError`` when the
        service does not know the city or its district."""
        ...

    def price_events(self, offer_id: OfferId) -> tuple[PriceEvent, ...]:
        """Every price event of one offer, oldest first."""
        ...


class DistrictDirectory(Protocol):
    """The districts in which the service lists offers."""

    def districts(self, city: CitySlug) -> tuple[District, ...]:
        """The districts of ``city``, in the service's order; none when it lists none
        for the city."""
        ...


class InvestmentCatalog(Protocol):
    """Investments with their offers."""

    def investment(self, slug: InvestmentSlug) -> Investment:
        """The investment with every offer (without their events)."""
        ...

    def price_events_of_offers(self, slug: InvestmentSlug) -> Mapping[int, tuple[PriceEvent, ...]]:
        """Offer id -> its price events, oldest first, for every offer of investment ``slug``
        (an empty entry for an offer without events). The service sends them in the answer
        ``investment`` reads: after ``investment`` they cost no request of their own, and an
        ``UnexpectedResponseError`` here is about the events alone. An answer the client
        could not keep is read again and may be a later one, whose offers differ."""
        ...


class CityOffersSource(Protocol):
    """Every active offer of a city, compact, for the market summary (D20)."""

    def city_offers(self, city: CitySlug) -> CityOffers:
        """The offers of one city (never the whole country); ``NotFoundError`` when the
        service does not know the city."""
        ...


class DeveloperDirectory(Protocol):
    """Developers' profiles."""

    def developer(self, slug: DeveloperSlug, city: CitySlug) -> DeveloperProfile:
        """The profile in ``city`` (or the whole country); ``NotFoundError`` when the
        service does not know the developer (or the city)."""
        ...


class Clock(Protocol):
    """Today's date, for what depends on it (the windows of price flags)."""

    def today(self) -> dt.date: ...


class GovernmentStatisticsSource(Protocol):
    """The government statistics (GUS, NBP) a location has on the service."""

    def location_statistics(self, location: LocationSlug, dataset: Dataset) -> LocationStatistics:
        """Every dataset the service publishes for ``location``.

        Raises ``NotFoundError`` when the service does not know the location and
        ``UnexpectedResponseError`` when it does not answer as agreed, also when it shows
        ``dataset`` for the location but its data cannot be read (the other datasets do
        not matter for that).
        """
        ...


class PageLinks(Protocol):
    """Addresses of the service's public pages, for people (D12): ``None`` when one of
    the identities they need is missing. Never an address of data (no ``/api/``)."""

    def offers_list(self, criteria: OfferSearchCriteria) -> str | None:
        """The list of offers with the same criteria, order and page."""
        ...

    def investment(self, investment: InvestmentRef) -> str | None:
        """The investment's page."""
        ...

    def developer(self, investment: InvestmentRef) -> str | None:
        """The profile of the investment's developer."""
        ...

    def developer_in(self, city: str | None, developer_slug: str | None) -> str | None:
        """A developer's profile in ``city`` (a city slug or ``polska``)."""
        ...

    def government_statistics(self, location: LocationSlug, section: str | None) -> str | None:
        """The statistics of ``location``, at ``section`` when it is one."""
        ...


Status = TypeVar("Status", covariant=True)


class StopControl(Protocol[Status]):
    """The STOP every process of the package and ``recon/`` keeps to (D2): its record in
    the shared limiter. Local and offline; ``Status`` is the record's state as the
    limiter reports it (the use cases only pass it on)."""

    def status(self) -> Status:
        """The state at once, without waiting for the limiter's lock."""
        ...

    def clear(
        self, *, wait_limit: float, notice_after: float, on_wait: Callable[[], None] | None
    ) -> Status:
        """Remove the record; returns what it held. For people only."""
        ...


class DeveloperSearch(Protocol):
    """Developers by a part of their name."""

    def developers(self, name: DeveloperName, count: MatchCount) -> DeveloperMatches:
        """At most ``count`` developers whose name matches ``name``, in the service's
        order, with how many match in all and whether there are more."""
        ...


class DeveloperLinks(Protocol):
    """The profile page of a developer, for people (D12): ``None`` when the slug cannot
    make an address. Never an address of data."""

    def developer_profile(self, developer_slug: str, city: CitySlug) -> str | None:
        """The developer's profile in ``city`` (``polska``: the whole country)."""
        ...


class InvestmentDirectory(Protocol):
    """Investments as the service lists them for a search."""

    def in_city(self, city: CitySlug) -> tuple[InvestmentSummary, ...]:
        """Every investment of ``city`` the service lists, with its developer, offer
        counts and averages, in the service's order."""
        ...

    def by_name(self, name: InvestmentName, limit: SearchLimit) -> InvestmentMatches:
        """Investments whose name contains ``name``, across the country, in the service's
        order: at most ``limit`` of them (fewer if the service gives fewer), with how many
        match in all."""
        ...


class TransactionStatisticsSource(Protocol):
    """Prices of the RCN transactions of flats in a city over time."""

    def transaction_series(
        self, city: TransactionCity, granularity: Granularity
    ) -> TransactionSeries:
        """Every period the service has for ``city``, oldest first (none when it has no
        data for it).

        Raises ``NotFoundError`` when the service does not know the city and
        ``UnexpectedResponseError`` when its answer does not match the contract.
        """
        ...


class TransactionStatisticsLinks(Protocol):
    """The address of the service's public page of a city's transaction statistics, for
    people (D12); ``None`` when it cannot be built. Never an address of data."""

    def transaction_statistics(self, city: TransactionCity) -> str | None:
        """The page of the transaction prices of flats in ``city``."""
        ...


class TransactionRankingSource(Protocol):
    """The transactions of every city or powiat, as the service sums them up."""

    def cities(self) -> tuple[LocationTransactions, ...]:
        """Every city (towns and villages included) the service ranks, in any order."""
        ...

    def powiats(self) -> PowiatTransactions:
        """Every powiat on each market the service has figures for, over one period."""
        ...


class CityIndicatorSource(Protocol):
    """The official indicators (GUS, NBP) of the cities with powiat rights."""

    def indicator(self, indicator: Indicator) -> IndicatorValues:
        """Every city's latest value of ``indicator`` (``None`` where the service has
        none), with the period of the values."""
        ...


class RankingLinks(Protocol):
    """The service's page of a ranking, for people (D12): ``None`` when there is none.
    Never an address of data (no ``/api/``)."""

    def city_ranking(self) -> str | None:
        """The service's ranking of cities."""
        ...

    def government_statistics(self, location: LocationSlug, section: str | None) -> str | None:
        """A city's page of government statistics, at ``section`` when it has one."""
        ...


class BuildingCatalog(Protocol):
    """Buildings of the price register with their units and transactions."""

    def building(self, slug: BuildingSlug) -> Building:
        """The building with every unit and its transactions; ``NotFoundError`` when the
        service does not know ``slug``."""
        ...

    def neighbourhood_trend(self, building: Building) -> NeighbourhoodTrend:
        """The price per m² of the transactions around ``building``, every quarter."""
        ...


class BuildingPageLinks(Protocol):
    """The page of a building, for people (D12): ``None`` when an identity it needs is
    missing. Never an address of data (no ``/api/``)."""

    def building(self, building: BuildingRef) -> str | None:
        """The building's page with its transactions."""
        ...


class ValuationSource(Protocol):
    """Valuations of flats from the transactions (RCN) around them."""

    def valuation(self, subject: ValuationSubject) -> Valuation:
        """The service's estimate for ``subject`` with its comparable transactions; a
        valuation without an estimate (``estimated_value`` ``None``) when the service
        gives none."""
        ...


class PlaceDirectory(Protocol):
    """Places (cities, towns, villages) by their slug, as the service's widest dictionary
    knows them; asked only after a "not found", to say what it was about."""

    def lookup(self, slug: Slug) -> Place | None:
        """The place whose slug is ``slug``; ``None`` when the service knows no such place."""
        ...


class ShortTermRentalsSource(Protocol):
    """Short-term rental listings, as the service counts them about once a month."""

    def country(self) -> RentalArea:
        """Poland: its history and every powiat with its first and latest count."""
        ...

    def place(self, location: RentalLocation, district: DistrictName | None) -> RentalArea:
        """A powiat, a city, a town or a district of a city; ``NotFoundError`` when the
        service does not know it."""
        ...

    def powiats(self) -> RentalBreakdown:
        """Every powiat of Poland the service has counted."""
        ...


class ShortTermRentalsLinks(Protocol):
    """The service's page of the short-term rentals of a place, for people (D12); ``None``
    when it cannot be built. Never an address of data."""

    def short_term_rentals(
        self, location: RentalLocation, district: DistrictName | None
    ) -> str | None:
        """The page of ``location`` or of its ``district``."""
        ...
