"""Contract of ``deweloperuch_mcp.api.dto.rental_powiats_dto`` with the real answer of
2026-12-25 (tests/fixtures/api/rentals_powiats_20261225.json)."""

import datetime as dt

from deweloperuch_mcp.api.dto.place_names_dto import PlaceNamesDto
from deweloperuch_mcp.api.dto.rental_page_dto import RentalPageDto
from deweloperuch_mcp.api.dto.rental_powiats_dto import RentalPowiatsDto
from deweloperuch_mcp.models.short_term_rentals import RentalLocation, RentalPlace
from support.providers.routes.rentals import RENTAL_PAGES, RENTAL_POWIATS_20261225
from support.providers.rsc import raw

NAMES = PlaceNamesDto.packaged().to_model()
FOUND = RentalPowiatsDto.model_validate_json(RENTAL_POWIATS_20261225.read_bytes())


def test_the_powiats_sum_up_to_poland_on_the_first_and_the_last_day() -> None:
    poland = RentalPageDto.from_payload(raw(RENTAL_PAGES["polska"]), path="polska").to_model(
        RentalLocation("polska"), path="polska"
    )
    powiats = FOUND.to_model(NAMES)

    assert poland.history is not None
    first, latest = poland.history.measurements[0], poland.history.latest
    assert (powiats.first_measured_on, powiats.measured_on) == (
        dt.date(2026, 3, 18),
        dt.date(2026, 11, 28),
    )
    assert powiats.first_measured_on == first.measured_on
    assert powiats.measured_on == latest.measured_on
    assert sum(place.first_count or 0 for place in powiats.places) == first.count == 63869
    assert powiats.listings == latest.count == 66180


def test_every_powiat_is_named_and_a_city_loses_the_word_powiat() -> None:
    places = FOUND.to_model(NAMES).places

    assert len(places) == 376
    assert not [place.name for place in places if place.name.removeprefix("powiat ").isdigit()]
    assert RentalPlace(name="Warszawa", count=8203, first_count=8079, location="warszawa") in places


def test_a_repeated_name_has_no_slug_unless_the_service_gives_it() -> None:
    without = [place.name for place in FOUND.to_model(NAMES).places if place.location is None]
    given = FOUND.to_model(NAMES, {270: "powiat-bielski-slaski"}).places

    assert len(without) == 20 and len(set(without)) == 10
    assert [p.location for p in given if p.name == "powiat bielski"].count(None) == 1
    assert "powiat-bielski-slaski" in {place.location for place in given}
