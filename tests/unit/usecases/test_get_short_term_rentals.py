"""Tests of ``deweloperuch_mcp.usecases.get_short_term_rentals``."""

import dataclasses
from typing import Any

import pytest

from deweloperuch_mcp.models.errors import InvalidInputError, NotFoundError
from deweloperuch_mcp.models.short_term_rentals import AreaLevel, RentalArea, RentalStanding
from deweloperuch_mcp.usecases.get_short_term_rentals import (
    GetShortTermRentals,
    GetShortTermRentalsRequest,
    GetShortTermRentalsResult,
)
from support.fakes.rentals import POWIAT, SEPTEMBER, FakeRentals, FakeRentalsLinks, history


def execute(fake: FakeRentals, **given: Any) -> GetShortTermRentalsResult:
    return GetShortTermRentals(fake, FakeRentalsLinks()).execute(
        GetShortTermRentalsRequest.parse(**given)
    )


def test_poland_is_ranked_by_powiat_and_has_no_standing() -> None:
    fake = FakeRentals()

    found = execute(fake, location="polska", limit=2)

    assert fake.calls == ["country"]
    assert found.rentals.standing is None
    assert found.rentals.ranking is not None and found.rentals.ranking.returned == 2
    assert found.hint == (
        "Pokazano 2 z 3 miejsc z największą liczbą obiektów; więcej pokaże większe limit "
        "(najwyżej 380)."
    )
    assert found.stats_url == "rentals:polska"


def test_a_powiat_stands_among_the_powiats() -> None:
    fake = FakeRentals()

    found = execute(fake, location="powiat-b")

    assert fake.calls == ["place powiat-b None", "powiats"]
    assert found.rentals.standing == RentalStanding(2, 3, 30.0)
    assert found.hint is None


def test_a_district_costs_no_request_for_the_powiats() -> None:
    wola = RentalArea(
        name="Wola", level=AreaLevel.LOCALITY, parent="Miasto", history=history((SEPTEMBER, 5))
    )
    fake = FakeRentals(wola)

    found = execute(fake, location="miasto", district="Wola")

    assert fake.calls == ["place miasto Wola"]
    assert (found.rentals.standing, found.rentals.ranking, found.hint) == (None, None, None)
    assert found.stats_url == "rentals:miasto/Wola"


def test_an_older_last_measurement_says_why_there_is_no_standing() -> None:
    old = dataclasses.replace(POWIAT, history=history((SEPTEMBER, 1)))

    hint = execute(FakeRentals(old), location="powiat-b").hint

    assert hint is not None and "może tu nie być żadnych obiektów" in hint


def test_a_place_without_listings_says_so() -> None:
    fake = FakeRentals(dataclasses.replace(POWIAT, history=None, breakdown=None))

    hint = execute(fake, location="powiat-b").hint

    assert fake.calls == ["place powiat-b None"]
    assert hint is not None and hint.startswith("Serwis nie znalazł w tym miejscu żadnych")


def test_a_powiat_without_a_list_of_places_says_so() -> None:
    hint = execute(
        FakeRentals(dataclasses.replace(POWIAT, breakdown=None)), location="powiat-b"
    ).hint

    assert hint == "Serwis nie podaje podziału tego miejsca na dzielnice ani miejscowości."


def test_places_the_service_does_not_list_are_not_offered() -> None:
    assert POWIAT.breakdown is not None
    cut = dataclasses.replace(POWIAT, breakdown=dataclasses.replace(POWIAT.breakdown, omitted=4))

    hint = execute(FakeRentals(cut), location="powiat-b").hint

    assert hint == (
        "Pokazano 1 z 5 miejsc z największą liczbą obiektów; pozostałych serwis nie wymienia."
    )


@pytest.mark.parametrize(
    ("given", "said"),
    [
        ({"location": "x"}, "powiat-bielski-slaski"),
        ({"location": "warszawa", "district": "Xyz"}, "location=warszawa bez district"),
    ],
)
def test_an_unknown_place_says_what_to_give(given: dict[str, str], said: str) -> None:
    fake = FakeRentals(error=NotFoundError("nie ma"))

    with pytest.raises(NotFoundError) as caught:
        execute(fake, **given)

    assert said in str(caught.value)


@pytest.mark.parametrize(
    ("given", "said"),
    [
        ({"location": "Kraków"}, "location: oczekiwano polska, powiat"),
        ({"location": "warszawa", "district": "W"}, "district"),
        ({"location": "warszawa", "limit": 381}, "limit musi być liczbą całkowitą"),
        ({"location": "polska", "district": "Wola"}, "district działa tylko z miastem"),
        ({"location": "powiat-pucki", "district": "Hel"}, "district działa tylko z miastem"),
    ],
)
def test_a_refusal_names_the_parameter(given: dict[str, Any], said: str) -> None:
    with pytest.raises(InvalidInputError) as caught:
        GetShortTermRentalsRequest.parse(**given)

    assert said in str(caught.value)
