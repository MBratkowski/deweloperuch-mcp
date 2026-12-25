"""``NameSlug``: the slug of a district or a powiat in the service's addresses, made from its
name where the service gives only the name (the offers of a district, the short-term
rentals of a district or a powiat)."""

import re
import unicodedata

_WORDS = re.compile(r"[a-z0-9]+")


class NameSlug:
    @staticmethod
    def of(name: str) -> str:
        """The slug of ``name``: ``Praga-Południe``
        -> ``praga-poludnie``; ``""`` for a name without a Latin letter or a digit.

        [W] pages-rsc.md, the district list: the service addresses a district by an ASCII
        slug, while the locations search gives only its name. The slug is made here, without
        a request: Polish letters to ASCII (``ł`` to ``l``, the others without their marks),
        lowercase, each run of other characters one hyphen, none at the ends.

        Evidence (tests/unit/api/queries/test_offers_query.py): it is the service's own slug
        for the 36 districts the service named with one on 2026-10-31, 18 of Warszawa and 18
        of Kraków. For the 18 of Warszawa the whole path is compared with the ``href`` of the
        prop ``items`` of the city's offers list (tests/fixtures/rsc/offers_warszawa_20261031
        .rsc); for both cities the slug with ``{name, slug}`` of ``city-districts``
        (tests/fixtures/api/city_districts_*_tx_20261031.json). The live suite checks it on
        Praga-Południe. The service's rule for districts is not known.

        The client's slugify of an offer's name [P z kodu] (pages-rsc.md, the offer report:
        "Polish characters → ASCII, lowercase, remove everything except ``[a-z0-9\\s-]``,
        spaces → ``-``") gives the same 36 slugs. It differs on what no district seen has:
        it removes punctuation and turns each space into a hyphen, so ``Św.Katarzyny`` is
        ``swkatarzyny`` there and ``sw-katarzyny`` here, ``Praga - Południe``
        ``praga---poludnie`` there and ``praga-poludnie`` here. Which the service would use
        for such a name is not known [H]; a wrong guess reads as an unknown district.

        For the short-term rentals [P 2026-12-25] it is the slug in the links of all 18
        districts of Warszawa and of 28 of the 30 powiats the page of ``polska`` ranks; the
        other two are powiats whose name another one shares (``powiat-bielski-slaski``,
        ``powiat-nowodworski-pomorski``), so a repeated name gives no slug
        (tests/contract/api/dto/test_rental_page_dto.py).
        """
        folded = unicodedata.normalize("NFKD", name.lower().replace("ł", "l"))
        plain = "".join(char for char in folded if not unicodedata.combining(char))
        return "-".join(_WORDS.findall(plain))
