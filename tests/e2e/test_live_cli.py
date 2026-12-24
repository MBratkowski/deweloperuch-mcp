"""Live: the ``deweloperuch`` CLI, one process per command (no shared cache: sparingly).

Commands that send requests run the CLI's entry point with httpx's request log in a file,
so the suite can count them (``live.run_cli``); offline ones also run the installed
script. Exit codes are public API (D11): 0, 2 input, 3 STOP and 4 service error (both
end the session), 7 not found. Output is text for people: no tracebacks, no control
characters.
"""

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from deweloperuch_mcp.identity import BASE_URL
from support.e2e.live import SERVICE_CHANGED, Budget, Run, run_cli, run_script

pytestmark = pytest.mark.live

UNKNOWN_CITY = "nieistniejace-miasto"
UNKNOWN_DEVELOPER = "nieistniejacy-deweloper-e2e"
PAGES = BASE_URL + "/ceny-ofertowe"
STATS = BASE_URL + "/statystyki"
FILTERS = ("--price-max", "900000", "--area-min", "30", "--sort", "price_asc")
EVENT_LINE = re.compile(
    r"  \d{4}-\d{2}-\d{2}  "
    r"(?:cena|wycofanie|przywrócenie|metraż|sprzedaż|rezerwacja) +\S.*"
)
"""A price event under its offer (``OfferCliPresenter.event_line``)."""

Cli = Callable[..., Run]


@pytest.fixture(scope="module")
def cli(budget: Budget, tmp_path_factory: pytest.TempPathFactory) -> Cli:
    logs = tmp_path_factory.mktemp("cli")

    def run(*args: str) -> Run:
        return run_cli(budget, logs, *args)

    return run


def ok(run: Run) -> str:
    assert run.code == 0, (run.code, run.stderr)
    assert run.stderr == ""
    run.readable()
    return run.stdout


@pytest.fixture(scope="module")
def offers(cli: Cli) -> dict[str, Any]:
    """``offers search krakow`` with filters, as JSON (the domain model)."""
    run = cli("offers", "search", "krakow", *FILTERS, "--json")
    data: dict[str, Any] = json.loads(ok(run))
    assert run.sent == 1
    return data


@pytest.fixture(scope="module")
def offer(offers: dict[str, Any]) -> dict[str, Any]:
    assert offers["items"], "brak ofert dla filtrów e2e"
    found: dict[str, Any] = offers["items"][0]
    return found


def test_locations_search_as_text(cli: Cli) -> None:
    run = cli("locations", "search", "Kraków")

    lines = ok(run).splitlines()
    assert lines[0].startswith("Lokalizacje: ")
    assert any(line.startswith("miasto") and "Kraków [krakow]" in line for line in lines)
    assert lines[-1] == "W nawiasach [] slug miasta dla: deweloperuch offers search CITY_SLUG"
    assert run.sent == 2


def test_locations_search_as_json(cli: Cli) -> None:
    run = cli("locations", "search", "Gdańsk", "--json")

    data = json.loads(ok(run))
    assert {"total", "returned", "truncated", "hint", "items"} <= set(data)
    assert any(i["kind"] == "city" and i["name"] == "Gdańsk" for i in data["items"])
    assert run.sent == 2


def test_offers_search_with_filters_as_json(offers: dict[str, Any]) -> None:
    items = offers["items"]
    assert (offers["page"], offers["per_page"], offers["returned"]) == (1, 10, len(items))
    values = [item["price"] for item in items if item["price"] is not None]
    assert values == sorted(values) and all(price <= 900_000 for price in values)
    assert all(item["area_m2"] >= 30 for item in items if item["area_m2"] is not None)
    assert all(item["offer_id"] > 0 and item["investment_slug"] for item in items)
    # Links (D12): the list with the filters as sent, each offer's investment page.
    assert offers["list_url"] == (
        f"{PAGES}/krakow/mieszkania?filterPrice=0-900000&filterSize=30-9999"
        "&sortBy=amount&sortOrder=asc&perPage=10"
    )
    for item in items:
        assert item["investment_url"] == (
            f"{PAGES}/{item['city_slug']}/deweloperzy/{item['developer_slug']}/"
            f"{item['investment_slug']}"
        )


def test_offers_search_with_filters_as_text(cli: Cli) -> None:
    run = cli("offers", "search", "krakow", *FILTERS)

    lines = ok(run).splitlines()
    assert lines[0].startswith("Pasujące oferty: ")
    assert any(line.startswith("[") and " PLN" in line for line in lines)
    assert f"Ta lista na deweloperuch.pl: {PAGES}/krakow/mieszkania?" in run.stdout
    assert any(line.startswith(f"    {PAGES}/") and "/deweloperzy/" in line for line in lines)
    assert lines[-1] == (
        "Szczegóły oferty: deweloperuch offers get OFFER_ID --investment INVESTMENT_SLUG"
    )
    assert run.sent == 1


def test_offers_get(cli: Cli, offer: dict[str, Any]) -> None:
    run = cli("offers", "get", str(offer["offer_id"]), "--investment", offer["investment_slug"])

    lines = ok(run).splitlines()
    assert lines[0].startswith(f"[{offer['offer_id']}] ")
    assert any(line.startswith("Historia ceny (") for line in lines)
    assert f"Strona inwestycji: {offer['investment_url']}" in lines
    assert any(line.startswith(f"Profil dewelopera: {PAGES}/") for line in lines)
    assert run.sent == 2  # the investment and the price history


def test_investments_get_with_a_limit_and_history(cli: Cli, offer: dict[str, Any]) -> None:
    """``--history``: each offer's line is followed by its price events, which the 2.0
    service sends in the investment's own answer [P 2026-10-30]: still one request."""
    run = cli("investments", "get", offer["investment_slug"], "--limit", "2", "--history")

    lines = ok(run).splitlines()
    assert f"[{offer['investment_slug']}]" in lines[0]
    assert lines[1] == f"Strona inwestycji: {offer['investment_url']}"
    assert any(line.startswith("Oferty: aktywne ") for line in lines)
    starts = [index for index, line in enumerate(lines) if line.startswith("[")]
    assert 1 <= len(starts) <= 2
    for start, end in zip(starts, [*starts[1:], len(lines)], strict=True):
        events = lines[start + 1 : end]
        assert events and all(EVENT_LINE.fullmatch(line) for line in events), lines[start:end]
    assert run.sent == 1


def test_offers_search_of_an_unknown_city(cli: Cli) -> None:
    run = cli("offers", "search", UNKNOWN_CITY)

    assert run.code == 7, (run.code, run.stderr)
    assert run.stdout == ""
    run.readable()
    lines = run.stderr.splitlines()
    assert lines[0] == (
        f"Błąd: Nie znaleziono miejscowości o city_slug {UNKNOWN_CITY!r}. Jeśli slug nie "
        "pochodzi z search_locations, weź go stamtąd; jeśli pochodzi, serwis nie ma dla "
        "niej tych danych: powiedz to użytkownikowi i nie ponawiaj."
    )
    assert "polska" not in lines[0]
    assert SERVICE_CHANGED not in run.stderr
    assert lines[1].startswith("Szczegóły: ")
    assert "<html" not in run.stderr.lower() and "<!doctype" not in run.stderr.lower()
    assert run.sent == 2  # the list and the place's lookup [P 2026-11-02]


def test_stats_government_as_text(cli: Cli) -> None:
    run = cli("stats", "government", "warszawa", "unemployment")

    lines = ok(run).splitlines()
    assert lines[0] == "Stopa bezrobocia rejestrowanego · Warszawa [warszawa]"
    assert lines[1].startswith("Źródło: GUS · miesięcznie · okresy: pokazano 12 z ")
    assert f"Strona na deweloperuch.pl: {STATS}/warszawa/dane-rzadowe#gus-bezrobocie" in lines
    assert "  [1] Stopa bezrobocia (%)" in lines
    header = next(i for i, line in enumerate(lines) if line.startswith("Okres "))
    rows = lines[header + 1 :]
    assert len(rows) == 12 and all(row[:7].count("-") == 1 for row in rows), rows
    assert run.sent == 1


def test_offers_search_of_the_whole_country_sends_nothing(cli: Cli) -> None:
    """[P 2026-10-29] the service's list of Poland is a list of cities: exit code 2, no
    request."""
    run = cli("offers", "search", "polska")

    assert run.code == 2, (run.code, run.stderr)
    assert run.stderr.startswith("Błąd: city=polska nie działa przy wyszukiwaniu ofert")
    assert run.sent == 0


def test_offers_search_with_a_wrong_page_size_sends_nothing(cli: Cli) -> None:
    run = cli("offers", "search", "krakow", "--per-page", "7")

    assert run.code == 2, (run.code, run.stderr)
    assert "per-page" in run.stderr
    assert "Traceback" not in run.stderr
    assert run.sent == 0


def test_stop_status_is_offline(cli: Cli) -> None:
    """A STOP that holds ends the session (exit 3, ``live.run_cli``); none: exit 0."""
    run = cli("stop", "status")

    assert ok(run).splitlines()[0].startswith(("Brak STOP", "STOP wygasł"))
    assert run.sent == 0


def test_the_installed_script_runs_offline() -> None:
    """The ``deweloperuch`` script itself (the other tests run its entry point)."""
    run = run_script("deweloperuch", "stop", "status")

    assert run.code == 0, (run.code, run.stderr)
    run.readable()


def test_skill_install_is_offline(cli: Cli, tmp_path: Path) -> None:
    """`skill install --dir`: the package's agent skill into a folder, 0 requests; the
    copy is the one `skill path` names, and `skill show` prints its SKILL.md."""
    run = cli("skill", "install", "--dir", str(tmp_path))

    folder = tmp_path / "deweloperuch-cli"
    assert ok(run).startswith(f"Zainstalowano skill deweloperuch-cli w {folder} ")
    assert run.sent == 0
    packaged = Path(ok(run_script("deweloperuch", "skill", "path")).strip())
    for name in ("SKILL.md", "REFERENCE.md", "EXAMPLES.md"):
        assert (folder / name).read_bytes() == (packaged / name).read_bytes()
    shown = ok(run_script("deweloperuch", "skill", "show"))
    assert shown == (packaged / "SKILL.md").read_text(encoding="utf-8")


def test_stats_market_as_text(cli: Cli) -> None:
    """`stats market sopot`: a small city (8 offers in its offer snapshot [P 2026-10-31]),
    1 request; the head line ends with the day of the data, and the first of the largest
    developers is shown by its name and slug."""
    run = cli("stats", "market", "sopot")

    lines = ok(run).splitlines()
    head = r"Rynek ofert \[sopot\] · aktywne oferty: .+ · stan na \d{4}-\d{2}-\d{2}\."
    assert re.fullmatch(head, lines[0]), lines[0]
    assert lines[1] == f"Te oferty na deweloperuch.pl: {PAGES}/sopot/mieszkania?perPage=10"
    assert lines[2].split() == ["min", "p25", "mediana", "p75", "max"]
    assert lines[3].startswith("Cena (PLN)")
    top = next(i for i, line in enumerate(lines) if line.startswith("Najwięcej ofert ("))
    assert re.fullmatch(r"  \S.* \[[a-z0-9-]+\] · oferty .+", lines[top + 1]), lines[top + 1]
    assert run.sent == 1


def test_developers_get_in_a_city_as_json(cli: Cli, offer: dict[str, Any]) -> None:
    """The developer of the first offer in Kraków, `--json`: 1 request."""
    slug = offer["developer_slug"]

    run = cli("developers", "get", slug, "--city", "krakow", "--json")

    data = json.loads(ok(run))
    assert (data["developer"]["developer_slug"], data["city_slug"]) == (slug, "krakow")
    assert data["developer_url"] == f"{PAGES}/krakow/deweloperzy/{slug}"
    assert data["investments"] and {i["city_slug"] for i in data["investments"]} == {"krakow"}
    assert data["cities"]
    assert run.sent == 1


def test_developers_get_of_an_unknown_developer(cli: Cli) -> None:
    """[P 2026-10-31] the page of an unknown developer in Warsaw answers 200 with Next.js's
    404 marker: exit code 7 and where slugs come from, never a changed service. The place's
    lookup [P 2026-11-02] finds Warsaw, so the message names it: 2 requests."""
    run = cli("developers", "get", UNKNOWN_DEVELOPER, "--city", "warszawa")

    assert run.code == 7, (run.code, run.stderr)
    assert run.stdout == ""
    run.readable()
    lines = run.stderr.splitlines()
    assert lines[0].startswith("Błąd: Miejscowość 'Warszawa' istnieje, ale serwis nie ma "), lines
    assert "search_developers" in lines[0] and "city=polska" in lines[0]
    assert SERVICE_CHANGED not in run.stderr
    assert run.sent == 2
