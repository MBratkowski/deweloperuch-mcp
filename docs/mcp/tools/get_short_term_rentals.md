# `get_short_term_rentals`
> Zwraca liczbę obiektów najmu krótkoterminowego (ogłoszeń noclegów jak na Airbnb czy Booking) w Polsce, powiecie, mieście albo dzielnicy: ile ich jest, jak zmienia się ich liczba i gdzie jest ich najwięcej. Dla polska daje ranking powiatów. Najmu długoterminowego nie ma w żadnym narzędziu; ceny mieszkań dają search_offers i get_transaction_statistics.
>
> Zwraca count z measured_on, measurements (wszystkie pomiary), change_since_previous, change_since_first; dla powiatu i miasta na prawach powiatu także share_of_poland_pct i position_in_poland; places (ranking powiatów, dzielnic albo miejscowości: count, share_pct, dla powiatów też first_count i change) z total, returned, truncated; hint, note i stats_url (link dla użytkownika).
>
> Ograniczenia: nie ma cen za noc, obłożenia ani przychodów, więc nie wyliczaj z tego opłacalności najmu. Pomiary są mniej więcej co miesiąc od marca 2026 i zależą od sezonu: nie nazywaj zmiany między miesiącami trendem. Dzielnice i mniejsze miejscowości mają jeden pomiar, zwykle starszy niż miasto lub powiat.

Title: „Najem krótkoterminowy”. Annotations: `readOnlyHint=true`, `openWorldHint=true`. Shared rules: [MCP overview](../README.md).

How many short-term rental listings there are in a place, how the number changes and where most of them are. For awareness and for extracting data for further analysis, not for estimating rental profit: the service publishes only counts.

## Parameters
| Name | Type | Required | Default | Description |
|---|---|---|---|---|
| `location` | string | yes | | „polska (cały kraj i ranking powiatów), powiat (powiat-tatrzanski, powiat-pucki) albo miasto lub miejscowość (warszawa, zakopane): nazwa małymi literami bez polskich znaków, z myślnikami zamiast spacji. Powiat, którego nazwa się powtarza, ma dopisek, np. powiat-bielski-slaski. Slugi zwraca pole location w places.” |
| `district` | string or null | no | null | „Nazwa dzielnicy miasta z location, np. Wola albo Praga-Południe; tylko z miastem. Brak = całe miasto z listą dzielnic (do porównania dzielnic wystarczy jedno takie wywołanie).” |
| `limit` | integer 1-380 | no | `20` | „Ile pierwszych miejsc rankingu places zwrócić, 1–380, domyślnie 20. 380 = wszystkie powiaty (ok. 55 tys. znaków): tylko gdy użytkownik chce pełnych danych.” |

## Result
A structured result and the same compact JSON in the content; `null` fields are omitted.

| Field | Description |
|---|---|
| `name`, `level`, `parent` | The place; `country`, `powiat` (also a city with powiat rights) or `locality` (a district, a town); the city or the powiat of a locality. |
| `count`, `measured_on` | The latest number of listings and its day. Absent when the service found none. |
| `measurements` | Every measurement the service publishes, oldest first: `measured_on`, `count`. |
| `change_since_previous`, `change_since_first` | `since`, `difference`, `percent` (absent when the earlier count is 0). Absent with one measurement. |
| `share_of_poland_pct`, `position_in_poland`, `powiats_ranked` | Powiats and cities with powiat rights: the share of the country's listings and the place among the powiats that have any. |
| `places` | The powiats (`polska`), districts or localities with the most listings: `rank`, `name`, `count`, `share_pct`, `location` and `district` (what to pass to the next call); for powiats also `first_count`, `change`, `change_pct`. |
| `places_measured_on`, `places_first_measured_on` | The days of the counts in `places`. For districts and localities it is often older than `measured_on`. |
| `total`, `returned`, `truncated`, `hint` | All places with listings, those returned, whether some are missing and how to see them. |
| `note` | What the counts are not: no nightly prices, occupancy or income; they depend on the season. |
| `stats_url` | The page on deweloperuch.pl: give it to the user as a link. |

## Data limitations
- Measurements are about monthly, since 2026-03-18, so no two of them are a year apart yet: a change between months is mostly the season. A district or a smaller town has one measurement (2026-09-26).
- The pages leave out a measurement of 0. When the last measurement of a powiat is older than the country's, it has no share or position and the hint says that there may be no listings now.
- Some places have no list of districts or localities (seen: Sopot, Bielsko-Biała, powiat nowosądecki); powiat mławski has no listings at all. The hint says so.
- The places need not add up to `count`, also on the same day (Warszawa: 8,144 in the districts, 8,147 in the history).
- Ten powiat names occur twice. Such a powiat has no `location` in the ranking unless the service links it (`powiat-bielski-slaski`).
- The service does not say on the page which portals it counts.
- Requests: 1 for a district or a town, 2 for Poland, a powiat or a city with powiat rights (the page and the counts of all powiats, cached for up to 24 h, D19). Sources: [pages-rsc.md](../../discovery/pages-rsc.md), [endpoints.md](../../discovery/endpoints.md).
- Size: about 140 characters per powiat.

## Errors
| Situation | Message |
|---|---|
| `location` that is not a slug | `location: oczekiwano polska, powiat (np. powiat-tatrzanski) albo miasto lub miejscowość (np. warszawa, zakopane), małymi literami, bez polskich znaków, z myślnikami zamiast spacji; podano 'Kraków'.` |
| `district` without a city | `district działa tylko z miastem w location (np. location=warszawa, district=Wola); dla polska i powiatów pomiń district.` |
| Unknown place | `Serwis nie ma danych o najmie krótkoterminowym dla 'nieznane-miejsce-xyz'. Podaj polska, powiat (np. powiat-tatrzanski) albo miasto (np. warszawa) małymi literami, bez polskich znaków, z myślnikami. Powiat, którego nazwa się powtarza, ma dopisek, np. powiat-bielski-slaski. Slug miasta podaje search_locations. Jeśli nazwa jest poprawna, nie ponawiaj; powiedz to użytkownikowi.` |
| Unknown district | `Serwis nie ma danych o najmie krótkoterminowym dla dzielnicy 'Nieznana' w 'warszawa'. Nazwy dzielnic, które zna, pokaże to samo zapytanie z location=warszawa bez district; jeśli i ono się nie uda, slug miasta jest błędny.` |
| `limit` outside 1-380 | `Błędny argument narzędzia get_short_term_rentals: limit musi być liczbą całkowitą z zakresu 1–380, podano 381. Popraw i ponów; nic nie zostało wysłane.` |
| STOP, other service error | As in the [MCP overview](../README.md#errors). |

## Example
`{"name": "get_short_term_rentals", "arguments": {"location": "warszawa", "limit": 3}}` (`tests/golden/mcp/rentals_warszawa.json`, the last 2 of 8 measurements):

```json
{
  "name": "Warszawa",
  "level": "powiat",
  "count": 8203,
  "measured_on": "2026-11-28",
  "change_since_previous": {
    "since": "2026-10-30",
    "difference": -91,
    "percent": -1.1
  },
  "change_since_first": {
    "since": "2026-03-18",
    "difference": 124,
    "percent": 1.5
  },
  "share_of_poland_pct": 12.39,
  "position_in_poland": 1,
  "powiats_ranked": 374,
  "measurements": [
    {
      "measured_on": "2026-10-30",
      "count": 8294
    },
    {
      "measured_on": "2026-11-28",
      "count": 8203
    }
  ],
  "total": 18,
  "returned": 3,
  "truncated": true,
  "places_measured_on": "2026-09-26",
  "places": [
    {
      "rank": 1,
      "name": "Śródmieście",
      "location": "warszawa",
      "district": "Śródmieście",
      "count": 2739,
      "share_pct": 33.6
    },
    {
      "rank": 2,
      "name": "Wola",
      "location": "warszawa",
      "district": "Wola",
      "count": 1924,
      "share_pct": 23.6
    },
    {
      "rank": 3,
      "name": "Mokotów",
      "location": "warszawa",
      "district": "Mokotów",
      "count": 801,
      "share_pct": 9.8
    }
  ],
  "hint": "Pokazano 3 z 18 miejsc z największą liczbą obiektów; więcej pokaże większe limit (najwyżej 380).",
  "note": "Liczba widocznych ogłoszeń w dniu pomiaru, nie ruch ani wynajęte noce. Zależy od sezonu (morze, góry), a pomiary są dopiero od marca 2026, więc zmiana między miesiącami to nie trend roczny. Serwis nie podaje cen za noc, obłożenia ani przychodów.",
  "stats_url": "https://deweloperuch.pl/statystyki/warszawa/najem-krotkoterminowy"
}
```

_Source: `src/deweloperuch_mcp/consumers/mcp/tools/get_short_term_rentals_tool.py`, `src/deweloperuch_mcp/consumers/mcp/presenters/get_short_term_rentals_mcp_presenter.py`, `src/deweloperuch_mcp/usecases/get_short_term_rentals.py`, `tests/snapshots/mcp_tools.json`_
