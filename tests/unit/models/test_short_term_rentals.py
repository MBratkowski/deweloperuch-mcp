"""Tests of ``deweloperuch_mcp.models.short_term_rentals``. The counts of Warszawa, Kraków
and Gdańsk are the service's own [P 2026-12-24]."""

import datetime as dt

import pytest

from deweloperuch_mcp.models.errors import InvalidValueError, ValueName
from deweloperuch_mcp.models.short_term_rentals import (
    DEFAULT_PLACES_LIMIT,
    PLACES_LIMIT_MAX,
    CountChange,
    PlacesLimit,
    RentalHistory,
    RentalMeasurement,
    RentalPlace,
    RentalRanking,
)

MARCH, OCTOBER, NOVEMBER = dt.date(2026, 3, 18), dt.date(2026, 10, 30), dt.date(2026, 11, 28)


def history(*counts: tuple[dt.date, int]) -> RentalHistory:
    return RentalHistory(tuple(RentalMeasurement(day, count) for day, count in counts))


def place(name: str, count: int) -> RentalPlace:
    return RentalPlace(name=name, history=history((NOVEMBER, count)))


def test_the_changes_are_those_the_service_shows() -> None:
    warszawa = history((MARCH, 8079), (OCTOBER, 8294), (NOVEMBER, 8203))

    assert warszawa.latest == RentalMeasurement(NOVEMBER, 8203)
    assert warszawa.change_since_previous == CountChange(OCTOBER, -91, -1.1)
    assert warszawa.change_since_first == CountChange(MARCH, 124, 1.5)


def test_one_measurement_has_no_change() -> None:
    wola = history((dt.date(2026, 9, 26), 1924))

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
    places = [place("Gdańsk", 5566), place("Warszawa", 8203), place("Kraków", 6275)]

    ranking = RentalRanking.of(places, PlacesLimit(2))

    assert [(item.rank, item.place.name) for item in ranking.items] == [
        (1, "Warszawa"),
        (2, "Kraków"),
    ]
    assert (ranking.total, ranking.returned, ranking.truncated) == (3, 2, True)


def test_the_share_is_of_every_place_not_only_those_shown() -> None:
    ranking = RentalRanking.of([place("A", 60), place("B", 30), place("C", 10)], PlacesLimit(1))

    assert ranking.items[0].share_pct == 60.0


def test_equal_counts_share_a_rank_and_go_by_name() -> None:
    places = [place("D", 1), place("C", 5), place("B", 5), place("A", 9)]

    ranked = [(i.rank, i.place.name) for i in RentalRanking.of(places, PlacesLimit()).items]

    assert ranked == [(1, "A"), (2, "B"), (2, "C"), (4, "D")]


def test_places_without_listings_are_not_ranked() -> None:
    ranking = RentalRanking.of([place("A", 0), place("B", 0)], PlacesLimit())

    assert (ranking.items, ranking.total, ranking.truncated) == ((), 0, False)


def test_the_limit_is_twenty_by_default_and_every_powiat_at_most() -> None:
    assert PlacesLimit().value == DEFAULT_PLACES_LIMIT == 20
    assert PlacesLimit.parse(380).value == PLACES_LIMIT_MAX == 380


@pytest.mark.parametrize("value", [0, 381, True, "20", None])
def test_a_limit_out_of_range_is_refused(value: object) -> None:
    with pytest.raises(InvalidValueError) as refused:
        PlacesLimit.parse(value)

    assert refused.value.value is ValueName.RENTAL_PLACES_LIMIT
