"""The golden cases of ``deweloperuch stats rentals`` (tests/golden/cli/<case>.json)."""

from support.golden.cli import Case, case
from support.providers.routes.rentals import UNKNOWN_PLACE, rental_routes

CMD = ("stats", "rentals")

CASES: dict[str, Case] = {
    "help_stats_rentals": case(*CMD, "--help"),
    "stats_rentals_polska": case(*CMD, "polska", "--limit", "5", service=rental_routes),
    "stats_rentals_polska_json": case(
        *CMD, "polska", "--limit", "2", "--json", service=rental_routes
    ),
    "stats_rentals_warszawa": case(*CMD, "warszawa", service=rental_routes),
    "stats_rentals_district": case(*CMD, "warszawa", "--district", "Wola", service=rental_routes),
    "stats_rentals_without_listings": case(*CMD, "powiat-mlawski", service=rental_routes),
    "stats_rentals_unknown_place": case(*CMD, UNKNOWN_PLACE, service=rental_routes),
    "stats_rentals_limit_0": case(*CMD, "polska", "--limit", "0"),
}
