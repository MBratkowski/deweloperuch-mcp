"""The view of the short-term rentals of a place: what ``get_short_term_rentals`` shows, for
the CLI (``--json``) and for the MCP presenter.

Every number and its date is a field of its own, so the result can be analysed as it is.
The places have a date of their own (``places_measured_on``): the service counts districts
and localities less often than powiats.
"""

import datetime as dt
from typing import Self

from deweloperuch_mcp.consumers.shared.view import View
from deweloperuch_mcp.models.short_term_rentals import (
    CountChange,
    RankedRentalPlace,
    RentalMeasurement,
)
from deweloperuch_mcp.usecases.get_short_term_rentals import GetShortTermRentalsResult

NOTE = (
    "Liczba widocznych ogłoszeń w dniu pomiaru, nie ruch ani wynajęte noce. Zależy od sezonu "
    "(morze, góry), a pomiary są dopiero od marca 2026, więc zmiana między miesiącami to nie "
    "trend roczny. Serwis nie podaje cen za noc, obłożenia ani przychodów."
)


class RentalMeasurementView(View):
    measured_on: dt.date
    count: int

    @classmethod
    def from_model(cls, measurement: RentalMeasurement) -> Self:
        return cls(measured_on=measurement.measured_on, count=measurement.count)


class CountChangeView(View):
    since: dt.date
    difference: int
    percent: float | None = None

    @classmethod
    def from_model(cls, change: CountChange) -> Self:
        return cls(since=change.since, difference=change.difference, percent=change.percent)


class RentalPlaceView(View):
    """A powiat, a district or a locality in the ranking."""

    rank: int
    name: str
    location: str | None = None
    district: str | None = None
    count: int
    share_pct: float | None = None
    first_count: int | None = None
    change: int | None = None
    change_pct: float | None = None

    @classmethod
    def from_model(cls, ranked: RankedRentalPlace) -> Self:
        place, change = ranked.place, ranked.change_since_first
        return cls(
            rank=ranked.rank,
            name=place.name,
            location=place.location,
            district=place.district,
            count=place.count,
            share_pct=ranked.share_pct,
            first_count=place.first_count,
            change=None if change is None else change.difference,
            change_pct=None if change is None else change.percent,
        )


class ShortTermRentalsView(View):
    """The listings of one place; ``None`` for what the service does not have."""

    name: str
    level: str
    parent: str | None = None
    count: int | None = None
    measured_on: dt.date | None = None
    change_since_previous: CountChangeView | None = None
    change_since_first: CountChangeView | None = None
    share_of_poland_pct: float | None = None
    position_in_poland: int | None = None
    powiats_ranked: int | None = None
    measurements: tuple[RentalMeasurementView, ...] = ()
    total: int | None = None
    returned: int | None = None
    truncated: bool | None = None
    places_measured_on: dt.date | None = None
    places_first_measured_on: dt.date | None = None
    places: tuple[RentalPlaceView, ...] | None = None
    hint: str | None = None
    note: str = NOTE
    stats_url: str | None = None

    @classmethod
    def from_result(cls, result: GetShortTermRentalsResult) -> Self:
        rentals = result.rentals
        history, standing, ranking = rentals.area.history, rentals.standing, rentals.ranking
        known: dict[str, object] = {}
        if history is not None:
            previous, first = history.change_since_previous, history.change_since_first
            known |= {
                "count": history.latest.count,
                "measured_on": history.latest.measured_on,
                "change_since_previous": previous and CountChangeView.from_model(previous),
                "change_since_first": first and CountChangeView.from_model(first),
                "measurements": tuple(
                    RentalMeasurementView.from_model(m) for m in history.measurements
                ),
            }
        if standing is not None:
            known |= {
                "share_of_poland_pct": standing.share_pct,
                "position_in_poland": standing.rank,
                "powiats_ranked": standing.powiats,
            }
        if ranking is not None:
            known |= {
                "total": ranking.total,
                "returned": ranking.returned,
                "truncated": ranking.truncated,
                "places_measured_on": ranking.measured_on,
                "places_first_measured_on": ranking.first_measured_on,
                "places": tuple(RentalPlaceView.from_model(item) for item in ranking.items),
            }
        return cls.model_validate(
            {
                "name": rentals.area.name,
                "level": rentals.area.level.value,
                "parent": rentals.area.parent,
                "hint": result.hint,
                "stats_url": result.stats_url,
                **known,
            }
        )
