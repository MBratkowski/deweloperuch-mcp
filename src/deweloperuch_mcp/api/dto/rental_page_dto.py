"""``RentalPageDto``: the short-term rentals of ``/statystyki/{place}/najem-krotkoterminowy``
(RSC), read from the page's props (``from_payload``) and mapped to the models (``to_model``).

The page is an internal channel of the site's UI, not an API: it may change at any deploy
without notice (D21). What it holds [P 2026-12-25, tests/fixtures/rsc/rentals_*_20261225.rsc,
docs/discovery/pages-rsc.md]:

- ``blocks.strSections``: the ids of its sections; ``str-ranking`` only on a page that lists
  the places of the area (not on those of Sopot and powiat nowosądecki);
- chart specs (``spec``) told apart by their ``id``: the area's history (``HISTORY``), the
  history of its powiat or city (``PARENT_HISTORY``, only on the page of a district or a
  smaller town) and the ranking of places (``RANKING``);
- the breadcrumb (JSON-LD): the names of the place and of what it belongs to;
- ``lead`` of the ranking's section: „Stan z 26 września 2026…”, the only date of the ranking.

The page of a district or a town ranks its siblings, not its own places, so its ranking is
not read. A place without listings (powiat mławski) has no chart but says so (``NOTHING``).
"""

import datetime as dt
import re
from collections.abc import Iterator
from typing import Any, Self

from pydantic import Field

from deweloperuch_mcp.api.dto.dto import DateText, Dto
from deweloperuch_mcp.flight import NOT_FOUND_DIGEST, component_props, error_digests
from deweloperuch_mcp.models.errors import SERVICE_CHANGED, NotFoundError, UnexpectedResponseError
from deweloperuch_mcp.models.short_term_rentals import (
    AreaLevel,
    RentalArea,
    RentalBreakdown,
    RentalHistory,
    RentalLocation,
    RentalMeasurement,
    RentalPlace,
)

HISTORY = "najem-liczba-obiektow-wykres"
PARENT_HISTORY = "najem-liczba-obiektow-wykres-tlo"
RANKING = "str-ranking-obiektow"
RANKING_SECTION = "str-ranking"
NOTHING = "Nie znaleźliśmy obiektów najmu krótkoterminowego"

_CRUMB = re.compile(r'\\"position\\":\d+,\\"name\\":\\"([^"\\]+)\\"')
_CRUMBS_BEFORE, _CRUMBS_AFTER = 2, 1
"""„Strona główna”, „Statystyki” before the place's names, „Najem krótkoterminowy” after."""
_AS_OF = re.compile(r"Stan z (\d{1,2}) (\w+) (\d{4})")
_MONTHS = (
    "stycznia",
    "lutego",
    "marca",
    "kwietnia",
    "maja",
    "czerwca",
    "lipca",
    "sierpnia",
    "września",
    "października",
    "listopada",
    "grudnia",
)
_OMITTED = re.compile(r"i (\d[\d\s]*) kolejnych")
_PAGE = re.compile(r"/statystyki/([a-z0-9-]+)(?:/([a-z0-9-]+))?/najem-krotkoterminowy")


class RentalValuesDto(Dto):
    obiekty: int = Field(ge=0)


class RentalPointDto(Dto):
    period: DateText
    values: RentalValuesDto


class RentalSeriesDto(Dto):
    points: list[RentalPointDto] = Field(min_length=1)


class RentalChartDto(Dto):
    """A chart without switches: its one dataset has the key ``""``."""

    datasets: dict[str, RentalSeriesDto]


class RentalRowDto(Dto):
    """A row of the ranking; ``key`` is the powiat's id on the page of ``polska``."""

    key: str
    label: str
    value: int = Field(ge=0)
    href: str | None = None

    def place(self) -> RentalPlace:
        """The place with what its link says to ask about it with."""
        page = _PAGE.fullmatch(self.href or "")
        location, district = page.groups() if page else (None, None)
        return RentalPlace(
            name=self.label,
            count=self.value,
            location=location,
            district=self.label if district else None,
        )


class RentalRowsDto(Dto):
    rows: list[RentalRowDto]


class RentalRankingDto(Dto):
    """A ranking without switches: its one view has the key ``""``."""

    views: dict[str, RentalRowsDto]
    footnote: str | None = None

    @property
    def omitted(self) -> int:
        """Of „…i 344 kolejnych.”: 344."""
        found = _OMITTED.search(self.footnote or "")
        return int(re.sub(r"\s", "", found[1])) if found else 0


class RentalPageDto(Dto):
    history: RentalChartDto | None
    ranking: RentalRankingDto | None
    names: list[str]
    """Of the breadcrumb: the place last, what it belongs to before it."""
    part_of_powiat: bool
    """A district or a smaller town: the page compares it with its powiat or city."""
    as_of: str | None = None

    @classmethod
    def from_payload(cls, payload: str | bytes, *, path: str) -> Self:
        """The data of the page at ``path``. ``NotFoundError`` for a page Next.js answers
        with ``notFound()``; ``UnexpectedResponseError`` for one without its sections or
        without a chart they promise."""
        text = payload.decode("utf-8", "replace") if isinstance(payload, bytes) else payload
        page = _PageProps.of(payload)
        if page.sections is None:
            raise cls._without_sections(payload, path)
        history, ranking = page.charts.get(HISTORY), page.charts.get(RANKING)
        if history is None and NOTHING not in text:
            raise _missing(path, HISTORY)
        if ranking is None and RANKING_SECTION in page.sections:
            raise _missing(path, RANKING)
        return Dto.validated(
            cls,
            {
                "history": history,
                "ranking": ranking,
                "names": _CRUMB.findall(text)[_CRUMBS_BEFORE:-_CRUMBS_AFTER],
                "part_of_powiat": PARENT_HISTORY in page.charts,
                "as_of": page.as_of,
            },
            path,
        )

    def to_model(self, location: RentalLocation, *, path: str) -> RentalArea:
        level = self._level(location)
        names = [self._shown(name) for name in self.names]
        try:
            history = self._history()
        except (KeyError, ValueError) as err:  # no dataset "", or a day twice
            raise UnexpectedResponseError(
                f"Dane o najmie krótkoterminowym na stronie serwisu są niespójne. "
                f"{SERVICE_CHANGED}",
                detail=f"{path} (spec {HISTORY}): {err!r}",
            ) from err
        return RentalArea(
            name="Polska" if location.whole_country else (names or [location.value])[-1],
            level=level,
            parent=names[-2] if level is AreaLevel.LOCALITY and len(names) > 1 else None,
            history=history,
            breakdown=None if level is AreaLevel.LOCALITY else self._breakdown(),
        )

    def powiat_slugs(self) -> dict[int, str]:
        """The slugs of the powiats the page of ``polska`` ranks, by their ids."""
        rows = [] if self.ranking is None else self._rows(self.ranking)
        slugs = {row.key: row.place().location for row in rows}
        return {int(key): slug for key, slug in slugs.items() if slug and key.isdecimal()}

    def _level(self, location: RentalLocation) -> AreaLevel:
        if location.whole_country:
            return AreaLevel.COUNTRY
        return AreaLevel.LOCALITY if self.part_of_powiat else AreaLevel.POWIAT

    def _history(self) -> RentalHistory | None:
        if self.history is None:
            return None
        days = [(self._day(p.period), p) for p in self.history.datasets[""].points]
        return RentalHistory(
            tuple(RentalMeasurement(day, p.values.obiekty) for day, p in days if day is not None)
        )

    def _breakdown(self) -> RentalBreakdown | None:
        if self.ranking is None:
            return None
        return RentalBreakdown(
            places=tuple(row.place() for row in self._rows(self.ranking)),
            measured_on=self._as_of(),
            omitted=self.ranking.omitted,
        )

    def _as_of(self) -> dt.date | None:
        """„Stan z 26 września 2026” -> 2026-09-26; ``None`` for a text without a date."""
        found = _AS_OF.search(self.as_of or "")
        if found is None or found[2] not in _MONTHS:
            return None
        try:
            return dt.date(int(found[3]), _MONTHS.index(found[2]) + 1, int(found[1]))
        except ValueError:
            return None

    @staticmethod
    def _rows(ranking: RentalRankingDto) -> list[RentalRowDto]:
        view = ranking.views.get("")
        return [] if view is None else view.rows

    @staticmethod
    def _shown(crumb: str) -> str:
        """„Powiat łosicki” -> „powiat łosicki”, as every other tool writes it."""
        return "p" + crumb[1:] if crumb.startswith("Powiat ") else crumb

    @staticmethod
    def _without_sections(
        payload: str | bytes, path: str
    ) -> NotFoundError | UnexpectedResponseError:
        if NOT_FOUND_DIGEST in error_digests(payload):
            return NotFoundError(
                "Serwis nie zna żądanych danych (strona nie istnieje).",
                detail=f"{path}: strona zgłasza {NOT_FOUND_DIGEST}",
            )
        return _missing(path, "strSections")


class _PageProps:
    """The props of one page that the DTO reads."""

    def __init__(self, props: Iterator[tuple[str, Any]]) -> None:
        self.sections: list[Any] | None = None
        self.charts: dict[str, Any] = {}
        self.as_of: str | None = None
        for name, value in props:
            if name == "blocks" and isinstance(value, dict):
                self._add_sections(value.get("strSections"))
            elif name == "spec" and isinstance(value, dict):
                self.charts.setdefault(str(value.get("id")), value)
            elif name == "lead" and isinstance(value, str) and _AS_OF.search(value):
                self.as_of = value

    @classmethod
    def of(cls, payload: str | bytes) -> Self:
        return cls(component_props(payload))

    def _add_sections(self, sections: object) -> None:
        if isinstance(sections, list):
            self.sections = sections


def _missing(path: str, what: str) -> UnexpectedResponseError:
    return UnexpectedResponseError(
        f"Na stronie serwisu brakuje oczekiwanych danych. {SERVICE_CHANGED}",
        detail=f"{path}: brak {what}",
    )
