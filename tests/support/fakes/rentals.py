"""Fakes of the ports of the short-term rentals."""

import datetime as dt

from deweloperuch_mcp.models.short_term_rentals import (
    AreaLevel,
    RentalArea,
    RentalBreakdown,
    RentalHistory,
    RentalLocation,
    RentalMeasurement,
    RentalPlace,
)
from deweloperuch_mcp.models.values import DistrictName

MARCH, SEPTEMBER, NOVEMBER = (
    dt.date(2026, 3, 18),
    dt.date(2026, 9, 26),
    dt.date(2026, 11, 28),
)


def history(*counts: tuple[dt.date, int]) -> RentalHistory:
    return RentalHistory(tuple(RentalMeasurement(day, count) for day, count in counts))


POWIATS = RentalBreakdown(
    places=(
        RentalPlace(name="powiat a", count=60, first_count=50, location="powiat-a"),
        RentalPlace(name="powiat b", count=30, first_count=0, location="powiat-b"),
        RentalPlace(name="powiat c", count=10, first_count=20),
        RentalPlace(name="powiat d", count=0, first_count=1, location="powiat-d"),
    ),
    measured_on=NOVEMBER,
    first_measured_on=MARCH,
)

POWIAT = RentalArea(
    name="powiat b",
    level=AreaLevel.POWIAT,
    history=history((MARCH, 0), (NOVEMBER, 30)),
    breakdown=RentalBreakdown(
        places=(RentalPlace(name="Miasto", count=29, location="miasto"),), measured_on=SEPTEMBER
    ),
)


class FakeRentals:
    """``ShortTermRentalsSource``: ``area`` for every place; remembers its calls."""

    def __init__(self, area: RentalArea = POWIAT, error: Exception | None = None) -> None:
        self.area = area
        self.error = error
        self.calls: list[str] = []

    def country(self) -> RentalArea:
        self.calls.append("country")
        return RentalArea(
            name="Polska",
            level=AreaLevel.COUNTRY,
            history=history((MARCH, 71), (NOVEMBER, 100)),
            breakdown=POWIATS,
        )

    def place(self, location: RentalLocation, district: DistrictName | None) -> RentalArea:
        self.calls.append(f"place {location} {None if district is None else district.text}")
        if self.error is not None:
            raise self.error
        return self.area

    def powiats(self) -> RentalBreakdown:
        self.calls.append("powiats")
        return POWIATS


class FakeRentalsLinks:
    """``ShortTermRentalsLinks``: an address that repeats what it was asked for."""

    def short_term_rentals(
        self, location: RentalLocation, district: DistrictName | None
    ) -> str | None:
        return f"rentals:{location}" + ("" if district is None else f"/{district.text}")
