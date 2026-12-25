"""Contract of ``deweloperuch_mcp.api.dto.rental_page_dto`` with the real pages of
2026-12-25 (tests/fixtures/rsc/rentals_*_20261225.rsc)."""

import datetime as dt

import pytest

from deweloperuch_mcp.api.dto.place_names_dto import PlaceNamesDto
from deweloperuch_mcp.api.dto.rental_page_dto import RentalPageDto
from deweloperuch_mcp.api.queries.name_slug import NameSlug
from deweloperuch_mcp.models.errors import NotFoundError
from deweloperuch_mcp.models.short_term_rentals import (
    AreaLevel,
    RentalArea,
    RentalLocation,
    RentalMeasurement,
)
from support.providers.routes.rentals import RENTAL_PAGES, UNKNOWN_PLACE_PAGE, rentals_path
from support.providers.rsc import raw

SEPTEMBER, NOVEMBER = dt.date(2026, 9, 26), dt.date(2026, 11, 28)


def page(place: str) -> RentalPageDto:
    return RentalPageDto.from_payload(raw(RENTAL_PAGES[place]), path=rentals_path(place))


def area(place: str) -> RentalArea:
    location = RentalLocation(place.split("/")[0])
    return page(place).to_model(location, path=rentals_path(place))


@pytest.mark.parametrize(
    ("place", "name", "level", "parent", "measurements", "latest"),
    [
        ("polska", "Polska", AreaLevel.COUNTRY, None, 8, (NOVEMBER, 66180)),
        ("warszawa", "Warszawa", AreaLevel.POWIAT, None, 8, (NOVEMBER, 8203)),
        ("sopot", "Sopot", AreaLevel.POWIAT, None, 8, (NOVEMBER, 1188)),
        ("powiat-tatrzanski", "powiat tatrzański", AreaLevel.POWIAT, None, 8, (NOVEMBER, 5483)),
        ("powiat-zurominski", "powiat żuromiński", AreaLevel.POWIAT, None, 6, (SEPTEMBER, 1)),
        ("warszawa/wola", "Wola", AreaLevel.LOCALITY, "Warszawa", 1, (SEPTEMBER, 1924)),
        ("zakopane", "Zakopane", AreaLevel.LOCALITY, "powiat tatrzański", 1, (SEPTEMBER, 2942)),
    ],
)
def test_a_place_with_its_measurements(
    place: str,
    name: str,
    level: AreaLevel,
    parent: str | None,
    measurements: int,
    latest: tuple[dt.date, int],
) -> None:
    found = area(place)

    assert (found.name, found.level, found.parent) == (name, level, parent)
    assert found.history is not None
    assert len(found.history.measurements) == measurements
    assert found.history.latest == RentalMeasurement(*latest)


def test_a_powiat_without_listings_has_no_history() -> None:
    found = area("powiat-mlawski")

    assert (found.name, found.history, found.breakdown) == ("powiat mławski", None, None)


@pytest.mark.parametrize(
    ("place", "places", "listings"), [("warszawa", 18, 8144), ("powiat-tatrzanski", 25, 5475)]
)
def test_the_places_have_a_date_of_their_own(place: str, places: int, listings: int) -> None:
    """The sum of the places is not the area's count of the same day (8147, 5527)."""
    found = area(place).breakdown

    assert found is not None
    assert (len(found.places), found.listings, found.omitted) == (places, listings, 0)
    assert found.measured_on == SEPTEMBER


def test_the_page_of_poland_leaves_powiats_out() -> None:
    found = area("polska").breakdown

    assert found is not None
    assert (len(found.places), found.omitted, found.measured_on) == (30, 344, None)


@pytest.mark.parametrize("place", ["sopot", "powiat-nowosadecki", "warszawa/wola", "zakopane"])
def test_places_the_page_does_not_have_are_none(place: str) -> None:
    """Sopot and powiat nowosądecki list none; a district and a town list their siblings,
    which are not places of theirs."""
    assert area(place).breakdown is None


def test_the_slug_of_every_district_is_that_of_its_link() -> None:
    ranking = page("warszawa").ranking
    assert ranking is not None
    rows = ranking.views[""].rows

    assert len(rows) == 18
    for row in rows:
        assert row.href == f"/statystyki/warszawa/{NameSlug.of(row.label)}/najem-krotkoterminowy"
        assert row.place().district == row.label


def test_the_slug_of_a_powiat_is_that_of_its_link_unless_its_name_repeats() -> None:
    names = PlaceNamesDto.packaged().to_model()
    slugs = page("polska").powiat_slugs()

    assert len(slugs) == 30
    differ = {
        slug
        for powiat, slug in slugs.items()
        if slug.removeprefix("powiat-") != NameSlug.of(names.powiat(powiat).removeprefix("powiat "))
    }
    assert differ == {"powiat-bielski-slaski", "powiat-nowodworski-pomorski"}


def test_an_unknown_place_is_not_found() -> None:
    with pytest.raises(NotFoundError):
        RentalPageDto.from_payload(raw(UNKNOWN_PLACE_PAGE), path=rentals_path("x"))
