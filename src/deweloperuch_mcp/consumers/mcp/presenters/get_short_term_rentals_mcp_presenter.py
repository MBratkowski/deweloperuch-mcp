"""``GetShortTermRentalsMcpPresenter``: ``get_short_term_rentals``' result for a model (the
view's names, D3) and its output schema (``ShortTermRentalsResult``)."""

from pydantic import Field

from deweloperuch_mcp.consumers.mcp.support.mcp_model import McpModel
from deweloperuch_mcp.consumers.shared.rental_views import ShortTermRentalsView
from deweloperuch_mcp.usecases.get_short_term_rentals import GetShortTermRentalsResult

# Class docstrings would become schema descriptions for the model: comments instead.


class RentalMeasurementItem(McpModel):
    measured_on: str = Field(description="Dzień pomiaru (RRRR-MM-DD).")
    count: int = Field(description="Liczba obiektów tego dnia.")


class CountChangeItem(McpModel):
    since: str = Field(description="Dzień pomiaru, z którym porównano ostatni.")
    difference: int = Field(description="Różnica liczby obiektów (ujemna = mniej).")
    percent: float | None = Field(None, description="Różnica w procentach.")


class RentalPlaceItem(McpModel):
    rank: int = Field(description="Miejsce w rankingu; równe liczby mają to samo miejsce.")
    name: str = Field(description="Nazwa powiatu, dzielnicy albo miejscowości.")
    location: str | None = Field(
        None,
        description=(
            "Wartość parametru location, która pokaże to miejsce dokładniej. Brak: kilka "
            "powiatów ma tę samą nazwę, a slug nie jest znany."
        ),
    )
    district: str | None = Field(None, description="Wartość parametru district, gdy to dzielnica.")
    count: int = Field(description="Liczba obiektów w dniu places_measured_on.")
    share_pct: float | None = Field(
        None, description="Udział w sumie wszystkich miejsc tej listy, także niepokazanych (%)."
    )
    first_count: int | None = Field(
        None, description="Liczba obiektów w dniu places_first_measured_on (tylko powiaty)."
    )
    change: int | None = Field(None, description="count minus first_count.")
    change_pct: float | None = Field(None, description="Ta zmiana w procentach.")


class ShortTermRentalsResult(McpModel):
    name: str = Field(description="Nazwa miejsca.")
    level: str = Field(
        description=(
            "country (Polska), powiat (powiat albo miasto na prawach powiatu) albo locality "
            "(dzielnica albo mniejsza miejscowość)."
        )
    )
    parent: str | None = Field(
        None, description="Miasto dzielnicy albo powiat miejscowości (tylko locality)."
    )
    count: int | None = Field(
        None,
        description=(
            "Liczba obiektów w ostatnim pomiarze (measured_on). Brak: serwis nic tu nie znalazł."
        ),
    )
    measured_on: str | None = Field(None, description="Dzień ostatniego pomiaru (RRRR-MM-DD).")
    change_since_previous: CountChangeItem | None = Field(
        None, description="Zmiana od poprzedniego pomiaru; brak przy jednym pomiarze."
    )
    change_since_first: CountChangeItem | None = Field(
        None, description="Zmiana od pierwszego pomiaru; brak przy jednym pomiarze."
    )
    share_of_poland_pct: float | None = Field(
        None, description="Udział w obiektach całej Polski (%), tylko powiat."
    )
    position_in_poland: int | None = Field(
        None, description="Miejsce wśród powiatów wg liczby obiektów, tylko powiat."
    )
    powiats_ranked: int | None = Field(
        None, description="Liczba powiatów, w których są obiekty (mianownik position_in_poland)."
    )
    measurements: list[RentalMeasurementItem] = Field(
        description="Wszystkie pomiary tego miejsca, od najstarszego."
    )
    total: int | None = Field(
        None, description="Wszystkie miejsca z obiektami na liście places, przed obcięciem."
    )
    returned: int | None = Field(None, description="Pozycje w places: pierwsze z rankingu.")
    truncated: bool | None = Field(
        None, description="true: miejsc jest więcej, niż pokazano; co dalej, mówi hint."
    )
    places_measured_on: str | None = Field(
        None,
        description=(
            "Dzień pomiaru w places; dla dzielnic i miejscowości zwykle starszy niż measured_on."
        ),
    )
    places_first_measured_on: str | None = Field(
        None, description="Dzień pomiaru first_count (tylko powiaty)."
    )
    places: list[RentalPlaceItem] | None = Field(
        None,
        description=(
            "Ranking miejsc składowych od największej liczby obiektów: powiaty Polski, "
            "dzielnice miasta albo miejscowości powiatu. Brak: serwis ich nie podaje."
        ),
    )
    hint: str | None = Field(
        None, description="Czego brakuje i dlaczego oraz co zrobić, gdy lista jest obcięta."
    )
    note: str = Field(description="Czego te liczby nie mówią: przekaż to użytkownikowi.")
    stats_url: str | None = Field(
        None, description="Strona z tymi danymi na deweloperuch.pl: podaj ją jako link."
    )


class GetShortTermRentalsMcpPresenter:
    """The rentals as their view has them (``ShortTermRentalsView``), described for a
    model."""

    def present(self, result: GetShortTermRentalsResult) -> ShortTermRentalsResult:
        return ShortTermRentalsResult.model_validate(
            ShortTermRentalsView.from_result(result).model_dump(mode="json")
        )
