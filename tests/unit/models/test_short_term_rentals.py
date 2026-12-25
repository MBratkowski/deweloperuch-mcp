"""Tests of ``deweloperuch_mcp.models.short_term_rentals``. The counts of Warszawa are the
service's own [P 2026-12-24]."""

import datetime as dt

import pytest

from deweloperuch_mcp.models.errors import InvalidValueError, ValueName
from deweloperuch_mcp.models.short_term_rentals import (
    DEFAULT_PLACES_LIMIT,
    PLACES_LIMIT_MAX,
    CountChange,
    PlacesLimit,
    RentalBreakdown,
    RentalLocation,
    RentalMeasurement,
    RentalPlace,
    RentalRanking,
    RentalStanding,
)
from support.fakes.rentals import MARCH, NOVEMBER, POWIATS, SEPTEMBER, history

OCTOBER = dt.date(2026, 10, 30)


def breakdown(omitted: int = 0, **counts: int) -> RentalBreakdown:
    return RentalBreakdown(
        places=tuple(RentalPlace(name=name, count=count) for name, count in counts.items()),
        measured_on=SEPTEMBER,
        omitted=omitted,
    )


def test_the_changes_are_those_the_service_shows() -> None:
    warszawa = history((MARCH, 8079), (OCTOBER, 8294), (NOVEMBER, 8203))

    assert warszawa.latest == RentalMeasurement(NOVEMBER, 8203)
    assert warszawa.change_since_previous == CountChange(OCTOBER, -91, -1.1)
    assert warszawa.change_since_first == CountChange(MARCH, 124, 1.5)


def test_one_measurement_has_no_change() -> None:
    wola = history((SEPTEMBER, 1924))

    assert wola.change_since_previous is None
    assert wola.change_since_first is None


def test_a_change_from_zero_has_no_percent() -> None:
    assert history((MARCH, 0), (NOVEMBER, 3)).change_since_first == CountChange(MARCH, 3, None)


@pytest.mark.parametrize(
    "days", [(), (NOVEMBER, MARCH), (MARCH, MARCH)], ids=["none", "backwards", "twice"]
)
def test_a_history_is_not_empty_and_goes_forward(days: tuple[dt.date, ...]) -> None:
    with pytest.raises(ValueError, match="pomiar"):
        history(*((day, 1) for day in days))


def test_a_count_is_not_negative() -> None:
    with pytest.raises(ValueError, match="ujemna"):
        RentalMeasurement(MARCH, -1)


def test_the_ranking_goes_by_the_latest_count_and_says_what_it_cut() -> None:
    ranking = RentalRanking.of(POWIATS, PlacesLimit(2))

    assert [(item.rank, item.place.name, item.share_pct) for item in ranking.items] == [
        (1, "powiat a", 60.0),
        (2, "powiat b", 30.0),
    ]
    assert (ranking.total, ranking.listed, ranking.returned) == (3, 3, 2)
    assert ranking.truncated is True
    assert (ranking.first_measured_on, ranking.measured_on) == (MARCH, NOVEMBER)


def test_a_powiat_has_its_change_since_the_first_measurement() -> None:
    changes = [i.change_since_first for i in RentalRanking.of(POWIATS, PlacesLimit()).items]

    assert changes == [
        CountChange(MARCH, 10, 20.0),
        CountChange(MARCH, 30, None),
        CountChange(MARCH, -10, -50.0),
    ]


def test_equal_counts_share_a_rank_and_go_by_name() -> None:
    ranking = RentalRanking.of(breakdown(D=1, C=5, B=5, A=9, E=0), PlacesLimit())

    assert [(i.rank, i.place.name) for i in ranking.items] == [
        (1, "A"),
        (2, "B"),
        (2, "C"),
        (4, "D"),
    ]
    assert all(item.change_since_first is None for item in ranking.items)


def test_places_the_service_does_not_list_are_counted_but_leave_no_shares() -> None:
    ranking = RentalRanking.of(breakdown(omitted=7, A=9, B=1), PlacesLimit())

    assert (ranking.total, ranking.listed, ranking.truncated) == (9, 2, True)
    assert [item.share_pct for item in ranking.items] == [None, None]


def test_a_breakdown_without_listings_is_an_empty_ranking() -> None:
    ranking = RentalRanking.of(breakdown(A=0, B=0), PlacesLimit())

    assert (ranking.items, ranking.total, ranking.truncated) == ((), 0, False)


def test_the_standing_is_among_the_powiats_with_listings() -> None:
    assert RentalStanding.of(RentalMeasurement(NOVEMBER, 30), POWIATS) == RentalStanding(2, 3, 30.0)


def test_there_is_no_standing_against_another_day() -> None:
    assert RentalStanding.of(RentalMeasurement(SEPTEMBER, 30), POWIATS) is None


def test_the_limit_is_twenty_by_default_and_every_powiat_at_most() -> None:
    assert PlacesLimit().value == DEFAULT_PLACES_LIMIT == 20
    assert PlacesLimit.parse(380).value == PLACES_LIMIT_MAX == 380


@pytest.mark.parametrize("value", [0, 381, True, "20", None])
def test_a_limit_out_of_range_is_refused(value: object) -> None:
    with pytest.raises(InvalidValueError) as refused:
        PlacesLimit.parse(value)

    assert refused.value.value is ValueName.RENTAL_PLACES_LIMIT


@pytest.mark.parametrize(
    ("location", "districts"), [("polska", False), ("powiat-pucki", False), ("Warszawa", True)]
)
def test_only_a_city_has_districts(location: str, districts: bool) -> None:
    assert RentalLocation.parse(location).has_districts is districts
