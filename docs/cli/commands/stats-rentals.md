# `deweloperuch stats rentals`
Shows how many short-term rental listings there are in Poland, a powiat, a city or a district, how the number changes and where most of them are. Equivalent to the MCP tool [`get_short_term_rentals`](../../mcp/tools/get_short_term_rentals.md), which describes the data and its limits.

## Usage
```
deweloperuch stats rentals [OPTIONS] {location}
```

## Arguments and options
| Name | Type | Default | Description |
|---|---|---|---|
| `location` | str | required | `polska`, a powiat (`powiat-tatrzanski`) or a city (`warszawa`, `zakopane`). |
| `--district` | str | not given | A district of the city, e.g. `Wola`. |
| `--limit` | int | `20` | How many places of the ranking to show, 1–380 (380: all powiats). |
| `--json` | flag | off | Print the result as JSON (the domain model, `null` included). |
| `--help` | flag | | Show the help. |

## Exit codes
See the [exit code table](../README.md#exit-codes). Most common: 0, 2 (a bad `location`, `--limit` outside 1–380, `--district` with `polska` or a powiat), 3 STOP, 4 service error, 6 the service changed, 7 an unknown place.

## Examples
```
deweloperuch stats rentals polska --limit 380 --json > rentals.json
deweloperuch stats rentals powiat-tatrzanski
deweloperuch stats rentals warszawa --district Wola
```

Output of `stats rentals polska --limit 5` (`tests/golden/cli/stats_rentals_polska.json`):

```
Polska: obiekty najmu krótkoterminowego: 66 180 (2026-11-28).
Zmiana od poprzedniego pomiaru (2026-10-30): -674 (-1%).
Zmiana od pierwszego pomiaru (2026-03-18): +2 311 (+3,6%).
Wskazówka: Pokazano 5 z 374 miejsc z największą liczbą obiektów; więcej pokaże większe limit (najwyżej 380).
Pomiary:
  2026-03-18  63 869
  2026-05-25  64 480
  2026-06-26  66 118
  2026-07-22  66 312
  2026-08-28  68 556
  2026-09-26  67 042
  2026-10-30  66 854
  2026-11-28  66 180
Najwięcej obiektów (pokazano 5 z 374, stan z 2026-11-28):
1. Warszawa [warszawa] · 8 203 · 12,4% · od pierwszego pomiaru +124 (+1,5%)
2. Kraków [krakow] · 6 275 · 9,5% · od pierwszego pomiaru +371 (+6,3%)
3. Gdańsk [gdansk] · 5 566 · 8,4% · od pierwszego pomiaru +201 (+3,7%)
4. powiat tatrzański [powiat-tatrzanski] · 5 483 · 8,3% · od pierwszego pomiaru +417 (+8,2%)
5. Wrocław [wroclaw] · 2 888 · 4,4% · od pierwszego pomiaru -96 (-3,2%)
Liczba widocznych ogłoszeń w dniu pomiaru, nie ruch ani wynajęte noce. Zależy od sezonu (morze, góry), a pomiary są dopiero od marca 2026, więc zmiana między miesiącami to nie trend roczny. Serwis nie podaje cen za noc, obłożenia ani przychodów.
Strona na deweloperuch.pl: https://deweloperuch.pl/statystyki/polska/najem-krotkoterminowy
```

_Source: `src/deweloperuch_mcp/consumers/cli/commands/stats_rentals_commands.py`, `src/deweloperuch_mcp/consumers/cli/presenters/get_short_term_rentals_cli_presenter.py`_
