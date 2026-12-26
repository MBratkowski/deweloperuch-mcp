"""What deweloperuch.pl offers, in names that do not change from deploy to deploy (D7).

Pure functions over what ``scan_bundles.py`` has already downloaded; nothing here sends a
request. Each gives a set of short names, so two scans can be compared as sets and only a
new kind of page, link or data source shows up, never another city, article or build:

- ``api_base_path``: ``/api/sale-events?saleId=${t}`` -> ``/api/sale-events``;
- ``page_route``: a route's chunk -> ``/ceny-ofertowe/[city]/mieszkania``;
- ``link_patterns``: the links of a page -> ``/statystyki/*/transakcje``. The statistics
  are served by one catch-all route, so a new section shows only in the links.

Keep this file parseable by Python 3.9, like the script that imports it.
"""

import re
from collections.abc import Iterable
from urllib.parse import unquote

from flight import flight_from_html

_APP_CHUNKS = "/_next/static/chunks/app/"
_PAGE_FILE = re.compile(r"page(?:-[0-9a-f]+)?\.js")
# Whole links only: an attribute of the HTML, or a prop of the decoded flight data.
_HREF_ATTRIBUTE = re.compile(r"""\bhref=(["'])(/[^"'`\\\s<>]*)\1""")
_HREF_PROP = re.compile(r'"href":"(/[^"\'`\\\s<>]*)"')
_PLACE_ROOTS = ("ceny-ofertowe", "ceny-transakcyjne", "statystyki")
"""First segments whose next segment is a place: ``/statystyki/{place}/…``."""
_COLLECTIONS = ("adresy", "deweloperzy", "domy", "inwestycje", "mieszkania")
"""Sections whose sub-pages are single entities (one developer, one building)."""
_NOT_PAGES = ("_next", "api", "cdn-cgi")


def api_base_path(literal: str) -> str:
    """An ``/api/...`` literal without its query and the parts filled in at run time.

    The rest of a template literal holds minified identifiers, which every build renames.
    """
    return re.split(r"\?|\$\{", literal, maxsplit=1)[0].rstrip("/")


def page_route(chunk: str) -> "str | None":
    """The route whose page a chunk holds; ``None`` for any other chunk.

    Route groups ``(name)`` and parallel slots ``@name`` are not part of the address.
    """
    path = unquote(chunk)
    if not path.startswith(_APP_CHUNKS):
        return None
    *folders, file = path[len(_APP_CHUNKS) :].split("/")
    if not _PAGE_FILE.fullmatch(file):
        return None
    return "/" + "/".join(part for part in folders if part[0] not in "(@")


def link_patterns(html: str) -> "set[str]":
    """The kinds of pages a page links to, with ``*`` for places, entities and numbers.

    The flight data is decoded first: its ``push`` chunks end anywhere, also in the middle
    of a link, which would otherwise look like a new kind of page.
    """
    try:
        flight = flight_from_html(html)
    except ValueError:  # a push chunk that is not a JSON string
        flight = ""
    hrefs = [href for _, href in _HREF_ATTRIBUTE.findall(html)] + _HREF_PROP.findall(flight)
    found = (link_pattern(href) for href in hrefs)
    return {pattern for pattern in found if pattern is not None}


def link_pattern(href: str) -> "str | None":
    """The kind of page behind a link of the site; ``None`` for files and other hosts."""
    if href.startswith("//"):
        return None
    parts = [part for part in re.split(r"[?#]", href, maxsplit=1)[0].split("/") if part]
    if not parts:
        return "/"
    root, *rest = parts
    if root in _NOT_PAGES or "." in parts[-1]:
        return None
    if root not in _PLACE_ROOTS:
        return f"/{root}/*" if rest else f"/{root}"
    return "/" + "/".join([root, *_below_a_place_root(rest)])


def _below_a_place_root(parts: "list[str]") -> Iterable[str]:
    """``[place, (district,) section, …]``: the place and the district become ``*``."""
    if len(parts) < 2:
        return ["*"] * len(parts)
    _place, section, *rest = parts
    if section in _COLLECTIONS or not rest:
        return ["*", section, *["*"] * len(rest)]
    # A district and its section, or a section and its part: the same shape for both.
    return ["*", "*", *("*" if part.isdigit() else part for part in rest)]
