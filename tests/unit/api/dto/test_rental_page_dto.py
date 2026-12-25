"""Tests of ``deweloperuch_mcp.api.dto.rental_page_dto``: pages that do not keep to the
contract. The real pages are in tests/contract/api/dto/test_rental_page_dto.py."""

import pytest

from deweloperuch_mcp.api.dto.rental_page_dto import (
    HISTORY,
    RANKING,
    RentalPageDto,
    RentalRankingDto,
    RentalRowDto,
)
from deweloperuch_mcp.models.errors import UnexpectedResponseError
from deweloperuch_mcp.models.short_term_rentals import RentalArea, RentalLocation
from support.providers.routes.rentals import RENTAL_PAGES
from support.providers.rsc import raw

WARSZAWA = raw(RENTAL_PAGES["warszawa"])


def area(payload: bytes) -> RentalArea:
    page = RentalPageDto.from_payload(payload, path="/p")
    return page.to_model(RentalLocation("warszawa"), path="/p")


def changed(old: str, new: str) -> bytes:
    assert old.encode() in WARSZAWA
    return WARSZAWA.replace(old.encode(), new.encode())


@pytest.mark.parametrize(
    ("payload", "said"),
    [
        (changed('"strSections"', '"sections"'), "brak strSections"),
        (changed(f'"id":"{HISTORY}"', '"id":"x"'), f"brak {HISTORY}"),
        (changed(f'"id":"{RANKING}"', '"id":"x"'), f"brak {RANKING}"),
        (changed('"obiekty":8203', '"obiekty":"n/d"'), "obiekty"),
        (changed('"period":"2026-11-28"', '"period":"2026-10-30"'), "pomiary"),
        (changed('"value":2739', '"value":null'), "value"),
    ],
    ids=["sections", "history", "ranking", "count", "a day twice", "place"],
)
def test_a_changed_page_is_an_unexpected_response(payload: bytes, said: str) -> None:
    with pytest.raises(UnexpectedResponseError) as caught:
        area(payload)

    assert said in (caught.value.detail or "")


def test_a_ranking_without_a_readable_date_has_none() -> None:
    found = area(changed("Stan z 26 września 2026", "Stan z 26 IX 2026")).breakdown

    assert found is not None and found.measured_on is None


def test_a_page_without_its_breadcrumb_is_named_by_its_slug() -> None:
    assert area(WARSZAWA.replace(b'\\"position\\"', b'\\"pos\\"')).name == "warszawa"


@pytest.mark.parametrize(
    ("footnote", "omitted"),
    [(None, 0), ("…i 5 kolejnych.", 5), ("…i 1\xa0344 kolejnych.", 1344), ("Inny tekst.", 0)],
)
def test_the_footnote_says_how_many_places_are_not_listed(
    footnote: str | None, omitted: int
) -> None:
    assert RentalRankingDto(views={}, footnote=footnote).omitted == omitted


@pytest.mark.parametrize("href", [None, "/statystyki/wola/transakcje", "https://x.pl/a"])
def test_a_place_without_a_link_to_its_rentals_has_no_location(href: str | None) -> None:
    place = RentalRowDto(key="1", label="Wola", value=3, href=href).place()

    assert (place.name, place.count, place.location, place.district) == ("Wola", 3, None, None)
