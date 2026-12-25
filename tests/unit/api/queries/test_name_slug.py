"""Tests of ``deweloperuch_mcp.api.queries.name_slug``."""

import pytest

from deweloperuch_mcp.api.queries.name_slug import NameSlug


@pytest.mark.parametrize(
    ("name", "slug"),
    [
        ("Praga-Południe", "praga-poludnie"),
        ("Śródmieście", "srodmiescie"),
        ("powiat łódzki wschodni", "powiat-lodzki-wschodni"),
        ("Bielsko-Biała", "bielsko-biala"),
        (" - ", ""),
    ],
)
def test_the_slug_of_a_name(name: str, slug: str) -> None:
    assert NameSlug.of(name) == slug
