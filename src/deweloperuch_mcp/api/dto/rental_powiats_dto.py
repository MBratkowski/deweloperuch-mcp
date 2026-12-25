"""``RentalPowiatsDto``: ``GET /api/statystyki/str/polska`` [P 2026-12-25]
(tests/fixtures/api/rentals_powiats_20261225.json), the short-term rental listings of every
powiat.

``powiatDates`` are the days of the measurements, oldest first; a row has the powiat's
``id``, ``n`` (the count of the last day) and ``first`` (of the first day): the sums of both
equal the counts of Poland on those two days [P 2026-12-25]. 376 of the 380 powiats have a
row; powiat mławski, one of the four without, has no listings on its page either. The rows
name no powiat: the names come from the packaged table (``PlaceNamesDto``). ``hexes`` and
``hexSnapshots`` (the map) are not read.
"""

from collections import Counter
from collections.abc import Mapping

from pydantic import Field

from deweloperuch_mcp.api.dto.dto import DateText, Dto
from deweloperuch_mcp.api.queries.name_slug import NameSlug
from deweloperuch_mcp.models.location_ranking import PlaceNames
from deweloperuch_mcp.models.short_term_rentals import RentalBreakdown, RentalPlace

_POWIAT = "powiat "


class RentalPowiatRowDto(Dto):
    id: int
    n: int = Field(ge=0)
    first: int | None = Field(ge=0)


class RentalPowiatsDto(Dto):
    powiatDates: list[DateText] = Field(min_length=1)
    powiaty: list[RentalPowiatRowDto] = Field(min_length=1)

    def to_model(
        self, names: PlaceNames, slugs: Mapping[int, str] | None = None
    ) -> RentalBreakdown:
        """``slugs``: the slugs the service itself gives (by the powiat's id), for the ones
        a name does not tell."""
        given = slugs or {}
        repeated = {name for name, times in Counter(names.powiats.values()).items() if times > 1}
        return RentalBreakdown(
            places=tuple(
                self._place(row, names, repeated=repeated, slug=given.get(row.id))
                for row in self.powiaty
            ),
            measured_on=self._day(self.powiatDates[-1]),
            first_measured_on=self._day(self.powiatDates[0]),
        )

    @staticmethod
    def _place(
        row: RentalPowiatRowDto, names: PlaceNames, *, repeated: set[str], slug: str | None
    ) -> RentalPlace:
        """A city with powiat rights is ``powiat Warszawa`` in the table and ``Warszawa``
        here, as on the service's page. A name several powiats share gives no slug: the
        service adds a suffix to it (``powiat-bielski-slaski``) that the name does not have
        [P 2026-12-25]."""
        named = names.powiat(row.id)
        city = named.removeprefix(_POWIAT)
        name = city if city[:1].isupper() else named
        known = row.id in names.powiats and named not in repeated
        return RentalPlace(
            name=name,
            count=row.n,
            first_count=row.first,
            location=slug or (NameSlug.of(name) if known else None),
        )
