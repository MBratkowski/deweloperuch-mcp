# Entities, identifiers, relations

The service has two independent data "worlds" that connect only through location:

```
 PRIMARY MARKET: OFFERS                          TRANSACTIONS: RCN (GUGiK)
 ----------------------                          -------------------------
 Developer                                       Powiat (powiat_rcn_id)
  developer_id:int, slug                          | 1..n
  | 1..n                                          v
  v                                              SourceRcn (source_rcn_id, e.g. 9 = Warsaw)
 Investment   (slug = global ID)                  |
  invest_id:int, slug, city_slug,                 v
  lat/lng, status active|archived                InvestRcn  = BUILDING / ADDRESS
  | 1..n                                          invest_rcn_id:int, slug "street-x-12-city",
  v                                               kind flat|house, lat/lng
 Sale        = OFFER (unit in the price list)     | 1..n
  sale_id:int, name "D1.1.1.4",                   v
  amount, size, status active|archived          SaleRcn    = UNIT / PROPERTY
  | 1..n                                          sale_rcn_id:int, name = EGiB unit id
  v                                               "146517_9.5795.356_BUD.239_LOK"
 SaleEvent   = PRICE EVENT                        | 1..n
  sale_event_id:int, event_type,                  v
  amount, event_date, source                    SaleEventRcn = TRANSACTION
                                                  sale_event_rcn_id:int, amount, amount_sqm,
                                                  date, buyer/seller, classification,
                                                  marketType, additionalData (raw RCN)

 Shared location: City (city_slug) - District (name) - Street (name)
                  City -> Powiat: /api/map/city-powiats/{city}
 Link between offers and RCN: valuation / unit report
                  (transactions within a radius of the investment's lat/lng)
```

## Identifiers

| Entity | ID | Where used | Stability |
|---|---|---|---|
| City | `city_slug` (ASCII) | page paths, `citySlug`/`city` in the API | [P] stable; `polska` = whole country (pages only) |
| District | name (`Mokotów`); since 2.0 also an ASCII `slug` (`pradnik-bialy`, `mokotow`, `praga-poludnie`) | `city-districts`; the route `/ceny-ofertowe/{city}/{district}/mieszkania` (slug); `filterDistrict` on the 1.0 list (name) | [P] no numeric ID; `city-districts` returns `{name, slug, count}` [P 2026-10-30, `api.city_districts.transactions`]; the 2.0 pages link district routes by slug (`/…/{city}/bemowo/…`) [P 2026-10-30, saved scan pages]. 2.0 [P 2026-10-31]: the offer list of a district is the route with the **slug** (`/ceny-ofertowe/warszawa/mokotow/mieszkania`, 959 offers); `filterDistrict` (name or slug) on the city list no longer returns a list. In `map/offer-snapshot` and in `sales[].invest` the district is the **name** (`Mokotów`, `Praga-Południe`), `""` when the investment has none. The package makes the district's slug from its name (`OffersQuery._district_slug`, [W]); it equals the service's slug for all 72 districts of Warszawa, Kraków and Wrocław [P 2026-10-31, fixtures], see [pages-rsc.md](pages-rsc.md), district list |
| Powiat | `powiat_rcn_id` (int) | `map/powiat-*`, `powiat-price-trend`, `filterPowiat` | [P] |
| Developer | `slug` (+ `developer_id`) | pages, `developer=`, `filterDeveloper=` | [P] slug used everywhere; `developer_id` auxiliary (sometimes `0` in props [P]) |
| Investment | `slug` (+ `invest_id`) | `map/investments/visible/{slug}`, pages | [P] the slug resolves an investment without city/developer. Older slugs without a city suffix (`smolna`), newer with a suffix (`mokotow-sportowy-13-warszawa`) [P] |
| Investment (num) | `invest_id` | `visible/{slug}`, `/api/investments/{id}/sale-events` (404 since 2.0, section 8 of [endpoints.md](endpoints.md)) | [P] |
| Sale (offer) | `sale_id` (int) | `/api/sale-events?saleId=`, `ev` of `visible/{slug}`, `sale-sparklines?ids=` (2.0, code only) | [P]; `fetchBatchPriceChartData` is not in the 2.0 client |
| Sale → page | `raport-mieszkania-{slugify(name)}` | report URL | [W] collision risk |
| InvestRcn (building) | `slug` and `invest_rcn_id` | slug: pages + `map/transactions/visible/{slug}`; id: `avg-price-trend/building/{id}`, `transaction-count?investRcnId=` | [P] both needed |
| SaleRcn (unit) | `sale_rcn_id` | `sale-events-rcn/batch?ids=` | [P] |
| SaleEventRcn | `sale_event_rcn_id`; externally `additionalData.transactionId` (`PL.PZGIK.…`) | — | [P] |

**Note on naming**: in the RCN world the backend calls a building "invest" and a unit "sale". In the props of building pages the field is even named `invest_id`, though it holds `invest_rcn_id` [P]. The domain model should use the names `Building`, `Unit`, `Transaction`.

## Value dictionaries (observed)

| Field | Values | Source |
|---|---|---|
| Investment/Sale `status` | `active`, `archived` | [P] |
| `SaleEvent.event_type` | `OFFER_EVENT`, `ARCHIVED_EVENT`, `RESTORED_EVENT` | [P]. `OFFER_EVENT` = every asking-price entry in the history (price changes too), not only the first price [P 2026-10-10, `api.sale_events.price_history`]; no separate type for a price change was observed |
| `ev` event type index (2.0, 3rd item of an `ev` row, and of a `sale-sparklines` row) | 0 `OFFER_EVENT`, 1 `ARCHIVED_EVENT`, 2 `RESTORED_EVENT` | [P z kodu] module `80026` of chunks `6994`, `4010`; [P 2026-10-30] 0, 1 and 2 matched `/api/sale-events?saleId=33103` event for event (`api.sale_events.v2`); 5 `SQM_EVENT` (the area changed) [P 2026-12-24] matched `/api/sale-events?saleId=273955`; 3 `SOLD_EVENT`, 4 `RESERVED_EVENT` [P z kodu 2026-12-24] module `80026` of build `kkdZmu3oLYVWrTnd62OEr`, never seen in an answer (T88) |
| `ev` source index (2.0, 4th item of an `ev` row) | 0 `ANNOUCMENT_PR`, 1 `ANNOUCMENT`, 2 `ANNOUCMENT_OD`, 3 `DANEGOVPL`, 4 `archive_stale_sales`, 5 `""` | [P z kodu] the same module; [P 2026-10-30] 0, 1 and 5 matched `sale-events` (33103); 4 occurs in 16 archived events of `nowy-czechow` but was not compared with `sale-events`; 2 and 3 were not seen |
| `last_event_type` (offer list) | `PRICE_INCREASE`, `PRICE_DECREASE`, `NO_CHANGE`, `NEW_OFFER` (new offer, `total_events: 1`) | [P]; `NEW_OFFER` [P 2026-10-10, `page.offers_list.sort_desc`], on 2.0 [P 2026-10-31, round B2: among the 125 rows read; not in the raw fixtures] |
| `kind` (`location-search`) | `city`, `district`, `street` | [P 2026-10-10] |
| Slug alphabet (city, investment, developer) | `[a-z0-9-]`: 166 of 168 slugs in the samples; exceptions only in the reports map (`Metro-Art`, `Forrest`, a different entity type) | [W] |
| `SaleEvent.source` | `ANNOUCMENT` (sic), `ANNOUCMENT_PR`, `""`; `event_data` may contain `{"source":"scraper_pr"}` | [P]; also `ANNOUCMENT_OD`, `DANEGOVPL`, `archive_stale_sales` [P z kodu 2026-10-30] |
| `variant` (`cities`, `city-districts`, `popular-search-items`, `city-lookup` as `source`) | absent = offers, `transactions` = RCN transactions; the 2.0 client also sends `offers` explicitly | [P 2026-10-30] `cities` and `city-districts` with `transactions`; `offers` [P z kodu] |
| price-change filter (URL) | `decrease`, `increase`, `no_change` | [P z kodu] |
| `classification` (RCN) | `transakcja`, `udzial`, `anomalia_down`, `anomalia_up`, `hurt`, `rzadowa`, `egzekucja`, `bonifikata` | [P] (Warsaw, Sopot) |
| `filterClassification` (URL) | none (= `transakcja`), `anomalie`, `wszystkie` | [P z kodu] |
| `marketType` | `pierwotny`, `wtorny` | [P] |
| `buyerType` / `sellerType` | `osobaFizyczna`, `osobaPrawna` | [P]; others [H] |
| `transactionType` | `wolnyRynek` | [P]; others [H] |
| `type` (RCN) | `mieszkalna` (unit), `mieszkalny` (building/house) | [P] |
| `kind` (addresses) | `flat`, `house` | [P] |
| `is_flipped` | bool, marks a resale within a short time [H] | [P] |
| `participation` | share fraction, e.g. `1/1` | [P] |
| `radiusLevel` (valuation) | `sasiedztwo`, `okolica` | [P 2026-10-15]; others [H] |
| `blocks.govSections` ids (government statistics page) | `gus-mieszkania`, `gus-formy-budownictwa`, `gus-srednia-powierzchnia`, `gus-prs` (`polska`, `7-miast`), `gus-demografia` (`eurostat-demografia` on `polska`), `gus-wiek`, `gus-bezrobocie`, `gus-wynagrodzenia` (not on `7-miast`), `nbp` (`nbp-grid` on `polska`) | [P 2026-10-31, fixtures] |
| `spec` `id` (chart specs) | government statistics: `gus-formy-wykres`, `gus-powierzchnia-wykres`, `gus-demografia-wykres`, `eurostat-demografia-wykres` (`polska`), `gus-bezrobocie-wykres`, `gus-bezrobocie-miasta-wykres` (`7-miast`), `gus-wynagrodzenia-roczne-wykres` (cities), `gus-wynagrodzenia-wykres` (`polska`); developer page: `ceny-w-miastach`, `rozklad-metrazy`, `oferty-wg-metrazu`, `tempo-sprzedazy-wykres` (their order differs per page) | [P 2026-10-31, fixtures] |

## Normalization needed in the DTO → domain layer [P]

- Amounts/areas: `number` or `string` (`"amount": "994012"`, `"size": "55.25"`), depending on the endpoint.
- Coordinates: `number` or `string`.
- Dates: `YYYY-MM-DD`, ISO `…T00:00:00.000Z`, `YYYY-MM`, `YYYY-Qn`, epoch ms as a string (`announcement-stats`). The `ev` rows of `visible/{slug}` use `YYYY-MM-DD` and integer amounts, while `sale-events` for the same events uses ISO dates and string amounts [P 2026-10-30].
- `avg_*` fields may contain a median (`city-transaction-stats`) [H]. `avgPriceSqm` of `avg-price-trend/city` is a median [P 2026-10-30, see [endpoints.md](endpoints.md)].
- `floor` of an offer in `visible/{slug}` is a string: `""` for archived offers, a floor number as text for active ones [P 2026-10-30, `nowy-czechow`].
- Empty values: `""` instead of `null` (`street`, `district`, `source`, `event_data`). `map/offer-snapshot` investments have `district: ""` too (63 of the 11,672 Warszawa sales belong to the one investment without a district) [P 2026-10-31].
- Positional rows: the sales of `map/offer-snapshot` are 7-element arrays `[sale_id, invest_id, 0, amount, price_per_m2, size, start_amount_difference]` (whole numbers come as integers, fractions as floats; position 6 too: 81 of the 11,672 Warszawa rows are fractions [P 2026-10-31]), and `ev` rows of `visible/{slug}` are `[date, amount, type index, source index]`; both are decoded by position [P 2026-10-30, 2026-10-31].
- Chart specs on the 2.0 pages carry counts as display strings: `extra: "60"` and `sub: "4 inwestycje"` in the rows of the developer page's `ceny-w-miastach` spec, `value: "4"` in their `tip.rows`; only `value` (the PLN/m² of the city) is a number [P 2026-10-31]. Counts of 1,000 or more in them are grouped with U+00A0 (`"1 816"`, `"18 568 zł/m²"`) [P 2026-10-31, `developer_dom_development_warszawa_20261031.rsc`]; the wages' ratio to the country's average in the government charts is the text of `notes` (`"144,1 % średniej krajowej"`) [P 2026-10-31].
