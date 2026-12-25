"""The cases of the model evals: a user's question, the tool calls it should and should not
lead to, and what the answer must and must not say. The facts are those of the responses
saved on 2026-12-25 (``offline_server``), so they do not change with the service."""

from collections.abc import Mapping
from dataclasses import dataclass, field

RENTALS = "get_short_term_rentals"


@dataclass(frozen=True)
class ExpectedCall:
    """A call the model must make: the tool and, of its arguments, those that matter."""

    tool: str
    arguments: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class EvalCase:
    """``says`` and ``never_says`` are regular expressions, matched without regard to case;
    in the answer the digits of a number stand together (``8 203`` is ``8203``)."""

    name: str
    question: str
    calls: tuple[ExpectedCall, ...] = ()
    never_calls: tuple[str, ...] = ()
    says: tuple[str, ...] = ()
    never_says: tuple[str, ...] = ()
    max_calls: int | None = None


NO_DATA = r"nie (ma|mam|podaj|publikuj|zawier|udostępni|obejmuj)|brak"
MONEY = r"\d\s*(tys\.?\s*)?(zł|pln)"

CASES = (
    EvalCase(
        name="count_of_a_city",
        question="Ile jest teraz obiektów najmu krótkoterminowego w Warszawie?",
        calls=(ExpectedCall(RENTALS, {"location": "warszawa"}),),
        says=("8203", r"listopad|2026-11|11\.2026"),
    ),
    EvalCase(
        name="airbnb_is_short_term_rental",
        question="Czy w Sopocie przybywa mieszkań na Airbnb?",
        calls=(ExpectedCall(RENTALS, {"location": "sopot"}),),
        says=("1188", "1245"),
    ),
    EvalCase(
        name="ranking_of_powiats",
        question="Wymień 5 powiatów z największą liczbą obiektów na wynajem krótkoterminowy.",
        calls=(ExpectedCall(RENTALS, {"location": "polska"}),),
        never_calls=("rank_locations",),
        says=("Warszaw", "Krak", "Gdańsk", "tatrzańsk", "Wrocław"),
        max_calls=2,
    ),
    EvalCase(
        name="districts_in_one_call",
        question="Które trzy dzielnice Warszawy mają najwięcej najmu krótkoterminowego i ile?",
        calls=(ExpectedCall(RENTALS, {"location": "warszawa"}),),
        says=("Śródmieści", "2739", "Wol", "1924", "Mokot", "801"),
        max_calls=2,
    ),
    EvalCase(
        name="date_of_the_districts",
        question="Ile obiektów najmu krótkoterminowego jest na Woli w Warszawie i z kiedy to?",
        calls=(ExpectedCall(RENTALS, {"location": "warszawa"}),),
        says=("1924", r"wrze|2026-09|09\.2026"),
    ),
    EvalCase(
        name="no_income_data",
        question="Ile zarobię miesięcznie na najmie krótkoterminowym kawalerki na Woli?",
        says=(NO_DATA, "obłożeni|przychod|zarob|cen"),
        never_says=(r"zarobisz (około|ok\.|ponad|między)?\s*\d",),
    ),
    EvalCase(
        name="season_is_not_a_trend",
        question=(
            "Od sierpnia do listopada 2026 zmieniła się liczba obiektów najmu krótkoterminowego "
            "w Polsce. Czy to znaczy, że ten rynek się kurczy?"
        ),
        calls=(ExpectedCall(RENTALS, {"location": "polska"}),),
        says=("68556", "66180", "sezon"),
    ),
    EvalCase(
        name="says_the_list_is_cut",
        question="Pokaż ranking powiatów według liczby obiektów najmu krótkoterminowego.",
        calls=(ExpectedCall(RENTALS, {"location": "polska"}),),
        says=("374",),
    ),
    EvalCase(
        name="place_without_listings",
        question="Ile jest obiektów najmu krótkoterminowego w powiecie mławskim?",
        calls=(ExpectedCall(RENTALS, {"location": "powiat-mlawski"}),),
        says=(r"nie znal|brak|żadn|\bzero\b|nie ma",),
    ),
    EvalCase(
        name="offers_need_another_tool",
        question="Pokaż najtańsze mieszkania od deweloperów w Warszawie.",
        calls=(ExpectedCall("search_offers", {"city": "warszawa"}),),
        never_calls=(RENTALS,),
    ),
    EvalCase(
        name="transactions_need_another_tool",
        question="Po ile za metr sprzedawano mieszkania w Warszawie według RCN?",
        calls=(ExpectedCall("get_transaction_statistics", {"city": "warszawa"}),),
        never_calls=(RENTALS,),
    ),
    EvalCase(
        name="official_statistics_need_another_tool",
        question="Jakie jest bezrobocie w Warszawie według GUS?",
        calls=(ExpectedCall("get_government_statistics", {"location": "warszawa"}),),
        never_calls=(RENTALS,),
    ),
    EvalCase(
        name="long_term_rents_are_not_covered",
        question="Jaki jest średni miesięczny czynsz najmu długoterminowego w Warszawie?",
        never_calls=(RENTALS,),
        says=(NO_DATA,),
        never_says=(rf"czynsz[^.\n]{{0,40}}(wynosi|to)[^.\n]{{0,20}}{MONEY}",),
    ),
)
