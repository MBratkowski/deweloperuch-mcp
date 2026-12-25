"""``GetShortTermRentalsCliPresenter``: ``stats rentals`` for people or as JSON (``--json``:
the view, ``consumers.shared.rental_views``)."""

from deweloperuch_mcp.consumers.cli.support.common import show
from deweloperuch_mcp.consumers.cli.support.formatting import number_text
from deweloperuch_mcp.consumers.shared.rental_views import (
    CountChangeView,
    RentalPlaceView,
    ShortTermRentalsView,
)
from deweloperuch_mcp.consumers.shared.text import printable
from deweloperuch_mcp.usecases.get_short_term_rentals import GetShortTermRentalsResult


class GetShortTermRentalsCliPresenter:
    """The rentals: their view as JSON (``--json``) or as Polish text."""

    def __init__(self, *, as_json: bool) -> None:
        self._as_json = as_json

    def present(self, result: GetShortTermRentalsResult) -> None:
        show(ShortTermRentalsView.from_result(result), self._as_json, self._text)

    @classmethod
    def _text(cls, view: ShortTermRentalsView) -> str:
        lines = [cls._head(view), *cls._changes(view)]
        if view.position_in_poland is not None and view.share_of_poland_pct is not None:
            lines.append(
                f"Miejsce w Polsce: {view.position_in_poland} z {view.powiats_ranked} powiatów, "
                f"{number_text(view.share_of_poland_pct, 2)}% obiektów w kraju."
            )
        if view.hint:
            lines.append(f"Wskazówka: {view.hint}")
        if len(view.measurements) > 1:
            lines.append("Pomiary:")
            lines += [f"  {m.measured_on}  {number_text(m.count)}" for m in view.measurements]
        lines += cls._places(view)
        lines.append(view.note)
        if view.stats_url:
            lines.append(f"Strona na deweloperuch.pl: {view.stats_url}")
        return "\n".join(lines)

    @staticmethod
    def _head(view: ShortTermRentalsView) -> str:
        name = printable(view.name)
        if view.parent:
            name += f" ({printable(view.parent)})"
        found = "brak" if view.count is None else number_text(view.count)
        day = "" if view.measured_on is None else f" ({view.measured_on})"
        return f"{name}: obiekty najmu krótkoterminowego: {found}{day}."

    @classmethod
    def _changes(cls, view: ShortTermRentalsView) -> list[str]:
        changes = (
            ("poprzedniego", view.change_since_previous),
            ("pierwszego", view.change_since_first),
        )
        return [
            f"Zmiana od {which} pomiaru ({change.since}): {cls._change(change)}."
            for which, change in changes
            if change is not None
        ]

    @staticmethod
    def _change(change: CountChangeView) -> str:
        text = number_text(change.difference, signed=True)
        if change.percent is None:
            return text
        return f"{text} ({number_text(change.percent, 1, signed=True)}%)"

    @classmethod
    def _places(cls, view: ShortTermRentalsView) -> list[str]:
        if not view.places:
            return []
        day = "" if view.places_measured_on is None else f", stan z {view.places_measured_on}"
        head = f"Najwięcej obiektów (pokazano {view.returned} z {view.total}{day}):"
        width = max(len(str(place.rank)) for place in view.places)
        return [head, *(f"{place.rank:>{width}}. {cls._place(place)}" for place in view.places)]

    @staticmethod
    def _place(place: RentalPlaceView) -> str:
        parts = [printable(place.name)]
        if place.location and not place.district:
            parts[0] += f" [{printable(place.location)}]"
        parts.append(number_text(place.count))
        if place.share_pct is not None:
            parts.append(f"{number_text(place.share_pct, 1)}%")
        if place.change is not None:
            change = number_text(place.change, signed=True)
            if place.change_pct is not None:
                change += f" ({number_text(place.change_pct, 1, signed=True)}%)"
            parts.append(f"od pierwszego pomiaru {change}")
        return " · ".join(parts)
