"""``ShortTermRentals``: how many short-term rental listings a place has, over time, and
where in it they are (D3, D13, D17).

Plain Python. The service counts publicly visible listings about once a month; one listing
is one object. The counts are seasonal (the coast, the mountains) and say nothing about
prices, occupancy or income, which the service does not publish.

A place has a ``RentalHistory`` (its measurements) and, unless it is the smallest unit, the
places it consists of (``RentalPlace``), ranked by their latest count and cut to a limit
(``RentalRanking``, D4)::

    ranking = RentalRanking.of(places, PlacesLimit(20))
    rentals = ShortTermRentals(name="Polska", history=history, ranking=ranking)
"""

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass

from deweloperuch_mcp.models.errors import ValueName, WholeNumber

DEFAULT_PLACES_LIMIT = 20
"""Places a result lists unless asked otherwise."""
PLACES_LIMIT_MAX = 380
"""Most places a result lists: every powiat of Poland."""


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
    """A powiat, a district or a locality in a ranking."""

    name: str
    history: RentalHistory
    """What the ranking knows: the first and the latest measurement of a powiat, only the
    latest of a district or a locality."""

    @property
    def count(self) -> int:
        return self.history.latest.count


@dataclass(frozen=True)
class RankedRentalPlace:
    """A place with its position; places with equal counts share it (1, 2, 2, 4)."""

    rank: int
    place: RentalPlace
    share_pct: float
    """Of the listings of every place ranked, to one decimal."""


@dataclass(frozen=True)
class RentalRanking:
    """The places with the most listings and how many places there were (D4)."""

    items: tuple[RankedRentalPlace, ...]
    total: int
    """Places with at least one listing, before the cut to the limit."""

    @classmethod
    def of(cls, places: Iterable[RentalPlace], limit: PlacesLimit) -> "RentalRanking":
        """Most listings first, then by name; places without listings are left out."""
        ordered = sorted(
            (place for place in places if place.count), key=lambda p: (-p.count, p.name)
        )
        every = sum(place.count for place in ordered)
        ranks: dict[int, int] = {}
        for position, place in enumerate(ordered, start=1):
            ranks.setdefault(place.count, position)
        items = tuple(
            RankedRentalPlace(ranks[place.count], place, round(100 * place.count / every, 1))
            for place in ordered[: limit.value]
        )
        return cls(items, len(ordered))

    @property
    def returned(self) -> int:
        return len(self.items)

    @property
    def truncated(self) -> bool:
        """More places have listings than shown."""
        return self.total > self.returned


@dataclass(frozen=True, kw_only=True)
class ShortTermRentals:
    """The short-term rentals of one place."""

    name: str
    history: RentalHistory
    ranking: RentalRanking | None = None
    """The places it consists of; ``None`` for a district or a small town."""
