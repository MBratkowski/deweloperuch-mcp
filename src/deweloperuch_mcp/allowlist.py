"""Read channels of deweloperuch.pl (stdlib only): the one allowlist of the project.

Used by ``recon/probe.py`` (through ``recon/config.py``; ``recon/allowlist.py``
re-exports it) and by the package's HTTP transport, which also refuses ``DUMP_PATHS``.
Every entry comes from the discovery docs; change the docs first, then
this file. tests/recon_scripts/test_probe_allowlist.py keeps both in sync.

- ``API_PATHS``: each ``GET /api/...`` heading of docs/discovery/endpoints.md except
  ``EXCLUDED_API_PATHS``. The query string is not restricted.
- ``PAGE_ROUTES``: the routes in the headings of docs/discovery/pages-rsc.md, fetched
  as RSC. The query string is not restricted.
- ``DUMP_PATHS``: documented read channels (endpoints, pages) that return dumps (D5).
  recon may read them (within its body limit); the package's client never requests them.
- ``LONG_CACHE_PATHS``: the dictionary and index routes of ``API_PATHS`` that the package's
  transport caches for their freshness, at most a day, instead of 300 s (D19).

Placeholders: ``{name}`` is one path segment or the end of one
(``raport-mieszkania-{slug}``); ``{a|b}`` is one of the listed literals.
There are no server actions here: neither probe nor the client sends POST (D1).

Keep this module free of imports outside the standard library: ``recon/`` scripts load
it without installing the package or its dependencies.
"""

import re

API_PATHS = (
    # 1. Lokalizacje i autocomplete
    "/api/popular-search-items",
    "/api/cities",
    "/api/city-lookup",
    "/api/location-search",
    "/api/city-districts",
    "/api/investment-streets",
    "/api/map/city-powiats/{citySlug}",
    "/api/building-outline",
    # 2. Oferty deweloperów
    "/api/developers",
    "/api/investments",
    "/api/offers/city-sales/{citySlug}",
    "/api/map/offer-snapshot/{citySlug}",
    "/api/map/investments",
    "/api/map/investments/visible/{investmentSlug}",
    "/api/investments/{investId}/sale-events",
    "/api/sale-events",
    "/api/offer-count",
    "/api/price-distribution",
    "/api/size-distribution",
    # 3. Transakcje RCN
    "/api/transaction-count",
    "/api/transaction-price-distribution",
    "/api/transaction-size-distribution",
    "/api/map/powiat-stats",
    "/api/map/powiat-investments/{powiatId}",
    "/api/map/powiat-sales/{powiatId}",
    "/api/statystyki/raw-transactions",
    "/api/map/transactions/visible/{investRcnSlug}",
    "/api/sale-events-rcn/batch",
    "/api/map/tx-cities",
    "/api/statystyki/powiat-map-stats",
    # 4. Statystyki
    "/api/monthly-transaction-stats",
    "/api/statystyki/powiat-price-trend",
    "/api/avg-price-trend/city/{citySlug}",
    "/api/avg-price-trend/building/{investRcnId}",
    "/api/city-transaction-stats",
    "/api/announcement-stats",
    "/api/statystyki/gov-map-stats",
    "/api/statystyki/str/polska",
    # 5. Wycena
    "/api/standalone-valuation",
)

EXCLUDED_API_PATHS = (
    # Generates a PDF with its own rate limit; out of the project's scope (CONTRIBUTING.md).
    "/api/valuation-pdf",
)

DUMP_PATHS = (
    # D5: every transaction of a powiat (Sopot 1.6 MB, Warszawa ~80 MB); never in MCP.
    "/api/map/powiat-sales/{powiatId}",
    # D5: prop rawTransactions, every transaction of the city (Warszawa: HTML 12.9 MB).
    # Not the `/mapa` variant: it carries only powiat aggregates.
    "/statystyki/ceny-transakcyjne/{mieszkania|domy}/{city}",
    # D5: its 2.0 successor, every transaction of a city or powiat (never requested).
    "/api/statystyki/raw-transactions",
)

LONG_CACHE_PATHS = (
    # D19: dictionary and index routes, cached for their s-maxage (else max-age) minus Age,
    # at most a day; every other route keeps the 300 s of D2.
    "/api/cities",
    "/api/city-lookup",
    "/api/city-districts",
    "/api/investments",
    "/api/developers",
    "/api/map/tx-cities",
    "/api/avg-price-trend/city/{citySlug}",
    "/api/statystyki/powiat-map-stats",
    "/api/statystyki/gov-map-stats",
    "/api/statystyki/str/polska",
)

PAGE_ROUTES = (
    # Ceny ofertowe
    "/ceny-ofertowe/{city}/mieszkania",
    "/ceny-ofertowe/{city}/inwestycje",
    "/ceny-ofertowe/{city}/deweloperzy",
    "/ceny-ofertowe/{city}/deweloperzy/{developerSlug}",
    "/ceny-ofertowe/{city}/deweloperzy/{developerSlug}/{investmentSlug}",
    "/ceny-ofertowe/{city}/deweloperzy/{developerSlug}/{investmentSlug}/raport-mieszkania-{slug}",
    "/ceny-ofertowe/{city}/deweloperzy/{developerSlug}/{investmentSlug}/raport-inwestycji",
    "/ceny-ofertowe/{city}/mapa",
    "/ceny-ofertowe/{city}/{district}/mieszkania",
    # Ceny transakcyjne (RCN)
    "/ceny-transakcyjne/{city}/{mieszkania|domy|adresy}",
    "/ceny-transakcyjne/{city}/{adresy|domy}/{investRcnSlug}",
    "/ceny-transakcyjne/polska/miasta",
    # Statystyki
    "/statystyki/ceny-transakcyjne/{mieszkania|domy}/{city}",
    "/statystyki/ceny-transakcyjne/{type}/{city}/mapa",
    "/statystyki/statystyki-rzadowe/{location}",
    "/statystyki/portale-ogloszeniowe/{type}/{region}",
    "/statystyki/{location}/transakcje",
    "/statystyki/{location}/dane-rzadowe",
    "/statystyki/{location}/najem-krotkoterminowy",
    "/statystyki/{city}/{district}/najem-krotkoterminowy",
    # Inne
    "/zglos-dewelopera/mapa-zgloszen",
)

_PLACEHOLDER = re.compile(r"\{([^{}/]*)\}")


def compile_template(template: str) -> re.Pattern[str]:
    """Regex that fully matches the paths ``template`` stands for."""
    parts = []
    end = 0
    for match in _PLACEHOLDER.finditer(template):
        parts.append(re.escape(template[end : match.start()]))
        inner = match.group(1)
        if "|" in inner:
            parts.append("(?:" + "|".join(re.escape(alt) for alt in inner.split("|")) + ")")
        else:
            parts.append("[^/]+")
        end = match.end()
    parts.append(re.escape(template[end:]))
    return re.compile("".join(parts))


_API = tuple((template, compile_template(template)) for template in API_PATHS)
_EXCLUDED = tuple((template, compile_template(template)) for template in EXCLUDED_API_PATHS)
_PAGES = tuple((template, compile_template(template)) for template in PAGE_ROUTES)
_DUMPS = tuple((template, compile_template(template)) for template in DUMP_PATHS)
_LONG_CACHE = tuple((template, compile_template(template)) for template in LONG_CACHE_PATHS)


def _first_match(path: str, patterns: tuple[tuple[str, re.Pattern[str]], ...]) -> str | None:
    return next((template for template, regex in patterns if regex.fullmatch(path)), None)


def match_api(path: str) -> str | None:
    """The ``API_PATHS`` entry that ``path`` (without query) matches, if any."""
    return _first_match(path, _API)


def match_excluded_api(path: str) -> str | None:
    """The ``EXCLUDED_API_PATHS`` entry that ``path`` (without query) matches, if any."""
    return _first_match(path, _EXCLUDED)


def match_page(path: str) -> str | None:
    """The ``PAGE_ROUTES`` entry that ``path`` (without query) matches, if any."""
    return _first_match(path, _PAGES)


def match_dump(path: str) -> str | None:
    """The ``DUMP_PATHS`` entry that ``path`` (without query) matches, if any."""
    return _first_match(path, _DUMPS)


def match_long_cache(path: str) -> bool:
    """Whether ``path`` (without query) is one of ``LONG_CACHE_PATHS`` (D19)."""
    return _first_match(path, _LONG_CACHE) is not None
