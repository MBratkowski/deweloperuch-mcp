"""recon/service_surface.py: names of what the service offers, stable between deploys."""

import pytest

from service_surface import api_base_path, link_pattern, link_patterns, page_route
from support.fakes.scanner_site import flight_push
from support.paths import RSC_FIXTURES

APP = "/_next/static/chunks/app/"


@pytest.mark.parametrize(
    ("literal", "path"),
    [
        ("/api/cities?q=", "/api/cities"),
        ("/api/sale-events?saleId=${t}", "/api/sale-events"),
        ("/api/investments/${t.toString()}/sale-events", "/api/investments"),
        ("/api/map/powiat-sales/", "/api/map/powiat-sales"),
        ("/api/map/tx-cities", "/api/map/tx-cities"),
    ],
)
def test_api_paths_lose_what_every_build_renames(literal: str, path: str) -> None:
    assert api_base_path(literal) == path


@pytest.mark.parametrize(
    ("chunk", "route"),
    [
        (APP + "page-0123456789abcdef.js", "/"),
        (
            APP + "%28powierzchnie%29/statystyki/%5B...path%5D/page-0123456789abcdef.js",
            "/statystyki/[...path]",
        ),
        (APP + "(a)/%40tytul/ceny-ofertowe/[city]/page-01234567.js", "/ceny-ofertowe/[city]"),
        (APP + "wycena/layout-0123456789abcdef.js", None),
        ("/_next/static/chunks/main-0123456789abcdef.js", None),
    ],
)
def test_page_routes_from_chunk_names(chunk: str, route: str | None) -> None:
    assert page_route(chunk) == route


@pytest.mark.parametrize(
    ("href", "pattern"),
    [
        ("/", "/"),
        ("/analizy/", "/analizy"),
        ("/analizy/ceny-w-listopadzie", "/analizy/*"),
        ("/statystyki/polska/oferty/strona/2", "/statystyki/*/*/strona/*"),
        ("/statystyki/warszawa/oferty?x=1#y", "/statystyki/*/oferty"),
        ("/ceny-ofertowe/warszawa", "/ceny-ofertowe/*"),
        ("/ceny-ofertowe/warszawa/deweloperzy/atal/a/b", "/ceny-ofertowe/*/deweloperzy/*/*/*"),
        ("//example.com/a", None),
        ("/_next/static/css/a.css", None),
        ("/api/cities", None),
        ("/analizy/rss.xml", None),
    ],
)
def test_link_patterns_name_kinds_of_pages(href: str, pattern: str | None) -> None:
    assert link_pattern(href) == pattern


def test_links_are_read_from_attributes_and_from_escaped_flight_data() -> None:
    html = (
        r'<a href="/wycena">x</a><script>self.__next_f.push([1,"{\"href\":\"/o-nas\"}"])</script>'
    )

    assert link_patterns(html) == {"/wycena", "/o-nas"}


def test_a_link_cut_between_two_flight_chunks_is_read_whole() -> None:
    """[P 2026-12-26] The first scheduled scan recorded such a half, ``/ceny-tran``."""
    html = flight_push('1:{"href":"/ceny-tran') + flight_push('sakcyjne/polska/miasta"}\n')

    assert link_patterns(html) == {"/ceny-transakcyjne/*/miasta"}


def test_real_pages_give_few_patterns_whatever_the_place() -> None:
    """Pages of ten places and powiats: hundreds of links, no place among the patterns."""
    pages = [
        flight_push(path.read_text(encoding="utf-8")) for path in RSC_FIXTURES.glob("rentals_*.rsc")
    ]

    assert set().union(*map(link_patterns, pages)) == {
        "/",
        "/analizy",
        "/ceny-ofertowe/*/deweloperzy",
        "/ceny-ofertowe/*/inwestycje",
        "/ceny-ofertowe/*/mapa",
        "/ceny-ofertowe/*/miasta",
        "/ceny-ofertowe/*/mieszkania",
        "/ceny-transakcyjne/*/*/mieszkania",
        "/ceny-transakcyjne/*/adresy",
        "/ceny-transakcyjne/*/mapa",
        "/ceny-transakcyjne/*/miasta",
        "/ceny-transakcyjne/*/mieszkania",
        "/kalkulator-kredytu-hipotecznego",
        "/kalkulator-oszczedzania",
        "/kalkulator-refinansowania-kredytu",
        "/o-nas",
        "/statystyki",
        "/statystyki/*/*/najem-krotkoterminowy",
        "/statystyki/*/*/transakcje",
        "/statystyki/*/najem-krotkoterminowy",
        "/statystyki/*/transakcje",
        "/wycena",
    }
