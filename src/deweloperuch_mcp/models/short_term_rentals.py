"""``ShortTermRentals``: how many short-term rental listings a place has, over time, and
where in it they are (D3, D13, D17).

Plain Python. The service counts publicly visible listings about once a month; one listing
is one object. The counts are seasonal (the coast, the mountains) and say nothing about
prices, occupancy or income, which the service does not publish.

A place is an area of one of three levels (``AreaLevel``). ``RentalArea`` is what the
service knows about it: its history (``RentalHistory``) and the places it consists of
(``RentalBreakdown``). ``ShortTermRentals`` is what a result shows: the history, the places
ranked and cut to a limit (``RentalRanking``, D4), and the area's standing among the powiats
of Poland (``RentalStanding``)::

    ranking = RentalRanking.of(area.breakdown, PlacesLimit(20))
    rentals = ShortTermRentals(area=area, ranking=ranking)
"""

import datetime as dt
from dataclasses import dataclass
from enum import StrEnum
from typing import ClassVar

from deweloperuch_mcp.models.errors import ValueName, WholeNumber
from deweloperuch_mcp.models.values import LocationSlug

DEFAULT_PLACES_LIMIT = 20
"""Places a result lists unless asked otherwise."""
PLACES_LIMIT_MAX = 380
"""Most places a result lists: every powiat of Poland."""


class AreaLevel(StrEnum):
    """What kind of place an area is; it decides what is known about it."""

    COUNTRY = "country"
    POWIAT = "powiat"
    """A powiat or a city with powiat rights: it is ranked against the other powiats."""
    LOCALITY = "locality"
    """A district of a city or a smaller town: only a count, without a ranking."""


@dataclass(frozen=True)
class RentalLocation(LocationSlug):
    """``polska``, a powiat (``powiat-tatrzanski``) or a city, as the service writes it."""

    NAME: ClassVar[ValueName] = ValueName.RENTAL_LOCATION

    @property
    def has_districts(self) -> bool:
        """A city may have districts; the country and a powiat have none."""
        return not self.whole_country and not self.value.startswith("powiat-")


@dataclass(frozen=True)
class PlacesLimit:
    """How many places a result lists: 1..``PLACES_LIMIT_MAX``."""

    value: int = DEFAULT_PLACES_LIMIT

    def __post_init__(self) -> None:
        WholeNumber(1, PLACES_LIMIT_MAX).check(ValueName.RENTAL_PLACES_LIMIT, self.value)

    @classmethod
    def parse(cls, value: object) -> "PlacesLimit":
        return cls(value)  # type: ignore[arg-type]  # checked in __post_init__


@dataclass(frozen=True)
class RentalMeasurement:
    """The listings counted on one day."""

    measured_on: dt.date
    count: int

    def __post_init__(self) -> None:
        if self.count < 0:
            raise ValueError(f"ujemna liczba obiektów: {self.count}")


@dataclass(frozen=True)
class CountChange:
    """The difference between two measurements, the later one minus the earlier one."""

    since: dt.date
    difference: int
    percent: float | None
    """Of the earlier count, to one decimal; ``None`` when that count was 0."""

    @classmethod
    def between(cls, earlier: RentalMeasurement, later: RentalMeasurement) -> "CountChange":
        difference = later.count - earlier.count
        percent = round(100 * difference / earlier.count, 1) if earlier.count else None
        return cls(earlier.measured_on, difference, percent)


@dataclass(frozen=True)
class RentalHistory:
    """The measurements of one place, oldest first; at least one."""

    measurements: tuple[RentalMeasurement, ...]

    def __post_init__(self) -> None:
        if not self.measurements:
            raise ValueError("historia bez pomiarów")
        days = [measurement.measured_on for measurement in self.measurements]
        if any(later <= earlier for earlier, later in zip(days, days[1:], strict=False)):
            raise ValueError("pomiary nie rosną albo się powtarzają")

    @property
    def latest(self) -> RentalMeasurement:
        return self.measurements[-1]

    @property
    def change_since_previous(self) -> CountChange | None:
        """``None`` when there is only one measurement."""
        return self._change_since(-2)

    @property
    def change_since_first(self) -> CountChange | None:
        """``None`` when there is only one measurement."""
        return self._change_since(0)

    def _change_since(self, position: int) -> CountChange | None:
        if len(self.measurements) < 2:
            return None
        return CountChange.between(self.measurements[position], self.latest)


@dataclass(frozen=True, kw_only=True)
class RentalPlace:
    """A powiat, a district or a locality an area consists of, with its latest count."""

    name: str
    count: int
    first_count: int | None = None
    """The count of the first measurement; ``None`` where only the latest one is known."""
    location: str | None = None
    """The slug to ask about the place with (``RentalLocation``); ``None`` when unknown."""
    district: str | None = None
    """The district of ``location`` the place is."""


@dataclass(frozen=True, kw_only=True)
class RentalBreakdown:
    """The places an area consists of, in any order, and when they were measured."""

    places: tuple[RentalPlace, ...]
    measured_on: dt.date | None
    """``None`` when the service does not say. May be older than the area's latest
    measurement."""
    first_measured_on: dt.date | None = None
    """The day of every ``first_count``."""
    omitted: int = 0
    """Smaller places the service counts but does not list."""

    @property
    def listings(self) -> int:
        return sum(place.count for place in self.places)


@dataclass(frozen=True, kw_only=True)
class RentalArea:
    """What the service knows about one place."""

    name: str
    level: AreaLevel
    parent: str | None = None
    """The city of a district or the powiat of a town."""
    history: RentalHistory | None
    """``None``: the service has found no listing there."""
    breakdown: RentalBreakdown | None = None


@dataclass(frozen=True)
class RankedRentalPlace:
    """A place with its position; places with equal counts share it (1, 2, 2, 4)."""

    rank: int
    place: RentalPlace
    share_pct: float | None
    """Of the listings of every place, to one decimal; ``None`` when some are not listed."""
    change_since_first: CountChange | None = None


@dataclass(frozen=True, kw_only=True)
class RentalRanking:
    """The places with the most listings and how many places there were (D4)."""

    items: tuple[RankedRentalPlace, ...]
    total: int
    """Places with at least one listing, before the cut to the limit."""
    listed: int
    """Of them, those the service lists: the most a larger limit can show."""
    measured_on: dt.date | None
    first_measured_on: dt.date | None = None

    @classmethod
    def of(cls, breakdown: RentalBreakdown, limit: PlacesLimit) -> "RentalRanking":
        """Most listings first, then by name; places without listings are left out."""
        ordered = sorted(
            (place for place in breakdown.places if place.count), key=lambda p: (-p.count, p.name)
        )
        ranks: dict[int, int] = {}
        for position, place in enumerate(ordered, start=1):
            ranks.setdefault(place.count, position)
        every = None if breakdown.omitted else breakdown.listings
        return cls(
            items=tuple(
                RankedRentalPlace(
                    rank=ranks[place.count],
                    place=place,
                    share_pct=None if every is None else round(100 * place.count / every, 1),
                    change_since_first=cls._change(place, breakdown),
                )
                for place in ordered[: limit.value]
            ),
            total=len(ordered) + breakdown.omitted,
            listed=len(ordered),
            measured_on=breakdown.measured_on,
            first_measured_on=breakdown.first_measured_on,
        )

    @staticmethod
    def _change(place: RentalPlace, breakdown: RentalBreakdown) -> CountChange | None:
        first, latest = breakdown.first_measured_on, breakdown.measured_on
        if place.first_count is None or first is None or latest is None:
            return None
        return CountChange.between(
            RentalMeasurement(first, place.first_count), RentalMeasurement(latest, place.count)
        )

    @property
    def returned(self) -> int:
        return len(self.items)

    @property
    def truncated(self) -> bool:
        """More places have listings than shown."""
        return self.total > self.returned


@dataclass(frozen=True)
class RentalStanding:
    """A powiat among the powiats of Poland, by the listings of one day."""

    rank: int
    powiats: int
    """Powiats with at least one listing."""
    share_pct: float
    """Of the listings of Poland, to two decimals (a small powiat has under 0.1%)."""

    @classmethod
    def of(cls, latest: RentalMeasurement, powiats: RentalBreakdown) -> "RentalStanding | None":
        """``None`` when the powiats were measured on another day, or without listings."""
        if latest.measured_on != powiats.measured_on or not powiats.listings:
            return None
        counts = [place.count for place in powiats.places if place.count]
        return cls(
            rank=1 + sum(count > latest.count for count in counts),
            powiats=len(counts),
            share_pct=round(100 * latest.count / powiats.listings, 2),
        )


@dataclass(frozen=True, kw_only=True)
class ShortTermRentals:
    """The short-term rentals of one place, as a result shows them."""

    area: RentalArea
    ranking: RentalRanking | None = None
    """The places it consists of; ``None`` when the service does not list them."""
    standing: RentalStanding | None = None
    """Only for a powiat or a city with powiat rights."""
