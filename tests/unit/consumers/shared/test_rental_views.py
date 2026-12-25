"""Tests of ``deweloperuch_mcp.consumers.shared.rental_views``."""

from deweloperuch_mcp.consumers.shared.rental_views import ShortTermRentalsView
from deweloperuch_mcp.usecases.get_short_term_rentals import (
    GetShortTermRentals,
    GetShortTermRentalsRequest,
)
from support.fakes.rentals import FakeRentals, FakeRentalsLinks


def test_every_number_and_date_is_a_field_of_its_own() -> None:
    result = GetShortTermRentals(FakeRentals(), FakeRentalsLinks()).execute(
        GetShortTermRentalsRequest.parse(location="polska", limit=1)
    )

    shown = ShortTermRentalsView.from_result(result).model_dump(mode="json", exclude_none=True)

    assert (shown.pop("note"), shown.pop("hint")) != ("", "")
    assert shown == {
        "name": "Polska",
        "level": "country",
        "count": 100,
        "measured_on": "2026-11-28",
        "change_since_previous": {"since": "2026-03-18", "difference": 29, "percent": 40.8},
        "change_since_first": {"since": "2026-03-18", "difference": 29, "percent": 40.8},
        "measurements": [
            {"measured_on": "2026-03-18", "count": 71},
            {"measured_on": "2026-11-28", "count": 100},
        ],
        "total": 3,
        "returned": 1,
        "truncated": True,
        "places_measured_on": "2026-11-28",
        "places_first_measured_on": "2026-03-18",
        "places": [
            {
                "rank": 1,
                "name": "powiat a",
                "location": "powiat-a",
                "count": 60,
                "share_pct": 60.0,
                "first_count": 50,
                "change": 10,
                "change_pct": 20.0,
            }
        ],
        "stats_url": "rentals:polska",
    }
