# Short-term rentals: design

Approved by the user on 2026-12-25 (the plan of 2026-12-24, with "remember evals and clean architecture").

## Why

To build awareness of the short-term rental market and to extract its data for further analysis. Not to estimate rental profitability: the service publishes no nightly prices, occupancy or income.

## What the user gets

One MCP tool, `get_short_term_rentals`, and one CLI command, `deweloperuch stats rentals` (with `--json`). `location` is `polska`, a powiat or a city; `district` is optional.

| Place | Count and date | History | Share of Poland, rank | List of places |
|---|---|---|---|---|
| Poland | yes | every measurement | no | every powiat: first and latest count, change, share |
| Powiat, city with powiat rights | yes | every measurement | yes | its districts or localities, latest count |
| District, smaller town | yes | what the service has (one measurement on 2026-12-24) | no | no |

- `limit` cuts the list of places: 20 by default, up to all 380 powiats. `total`, `returned` and `truncated` say what was cut (D4). If the service itself cuts a list, `total` counts the places it left out and the hint says so.
- What the captured pages added (2026-12-25): some places have no list of places (Sopot, powiat nowosądecki) and one powiat no listings at all; the pages leave out measurements of 0, so a place whose last measurement is older than the country's gets no share or rank. Each case has a hint.
- Dates and numbers are separate fields. `stats_url` links to the service's page.
- A note says that the counts are seasonal and that there are no prices, occupancy or income.

## Non-goals

The full history of every powiat in one call; single listings and map points; rental profitability; a county ranking inside `rank_locations`.

## Approaches

1. **One tool of its own (chosen).** One question, one place to describe the limits of the data.
2. A dataset of `get_government_statistics`. Rejected: these are the service's own measurements, not official statistics.
3. An indicator of `rank_locations`. Rejected: it ranks 66 cities, and has no history or districts.

## Architecture (D13, D16, D17)

- `models/short_term_rentals.py`: measurements, changes, the ranking and its cut. No service names.
- `usecases/get_short_term_rentals.py`: request, result, hints; a new port in `usecases/ports.py`.
- `api/`: one adapter over two channels, each with its DTO: the page `/statystyki/{place}/najem-krotkoterminowy` (RSC) and `/api/statystyki/str/polska` (all powiats: `powiatDates`, `powiaty[{id, n, first}]`; names from the packaged table).
- `consumers/`: a shared view, an MCP tool and presenter, a CLI command and presenter.
- Both channels go to the discovery docs first, then to `allowlist.py`. Parsers are written against captured payloads only, never against a guessed shape.

Known trap: ten powiat names occur more than once (e.g. `powiat bielski`), so a name does not identify a powiat. The slug (`powiat-bielski-slaski`) must come from the service.

## Evals

The repository has no model evals yet; this adds them for this tool, outside the default test run.

- Cases: a question, the tool calls expected or forbidden, and facts the answer must or must not contain.
- The model talks to the real MCP server over captured payloads, so an eval sends nothing to the service.
- Covered: choosing this tool for counts, districts and the powiat ranking; not choosing it for offers, transaction prices or GUS data; saying plainly that there is no income data; not calling a seasonal difference a trend; saying when a list is cut.
- Grading is by code, on tool calls and facts, not by another model.

## Tests

Models and use case (unit), DTOs against captured payloads (contract), MCP and CLI goldens, the tool snapshot, and one live smoke test, which PR 19 will require of every tool.
