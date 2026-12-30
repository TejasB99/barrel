# How barrels move: routes, days, costs and limits

Researched on 29 December 2026. This note explains `data/reference/logistics.json` and `data/reference/market_hubs.json`.

| File | What it holds |
|---|---|
| `logistics.json` | 42 systems with 148 tariff rates and 86 capacities, 163 routes, 64 corridors, 48 other costs, 24 concepts, 104 places |
| `market_hubs.json` | 41 hubs, 19 of them linked to a BARREL price |

The files use 112 sources. We opened every one on 29 December 2026. Each source has a link and a short quote or a table reference.

**Most route costs are assumptions.** Of 163 route costs, 37 are tariff rates, 18 are calculated from public figures and 108 are assumptions. All 88 ship and barge routes are assumptions, because no public source gives current freight by route. Each assumption has a reason and a low, middle and high value.

## What matters most

* **Colonial costs $3.52 a barrel from Houston to Linden**, plus a loss charge of 18.31 cents. That is 8.8 cents a gallon. The rate to Linden rose 5% on 1 September 2026. Colonial's rates to the Southeast did not change. The FERC index rose only 1.4% that year.
* **The pipeline into Arizona from the east looks full.** SFPP's East Line has a published capacity of 178.5 kb/d. EIA reported 187 kb/d in September 2026. More barrels for Phoenix have to come from Los Angeles, or by rail or truck.
* **A foreign ship can beat Colonial to New York, but not at fourth-quarter 2026 rates.** Our model gives $2.95 a barrel at third-quarter 2026 earnings and $4.46 at fourth-quarter bookings. Colonial costs $3.70 with the loss charge. A Jones Act ship costs about $5.68. The waiver that lets foreign ships make this trip covers cargoes loaded by 14 February 2027.
* **Ships from the Gulf mostly serve Florida and the Southeast, not New York.** In the last 12 months, 97% of the gasoline, diesel and jet that EIA reported by ship from the Gulf to the East Coast went to the Lower Atlantic states.
* **The walk-up rate can be more than double the contract rate.** Pony Express charges $2.51 with a volume deal and $6.30 without one.
* **Midwest crude reaches the West Coast only by rail**, about 167 kb/d. No pipeline crosses the Rockies from the Midwest.
* **Group 3 and New York Harbor are not facilities.** They are price locations that cover many terminals.

## How to read a record

`basis` says where a number comes from. Show it next to the number.

| `basis` | Meaning | `data_class` |
|---|---|---|
| `tariff` | Copied from a filed tariff | REPORTED |
| `source` | Copied from another public source | REPORTED |
| `derived` | Calculated from public figures. `method` says how | DERIVED |
| `assumption` | Our estimate. `reason` says why. Users can edit it | SCENARIO |
| `none` | No public figure was found. This is not zero | UNAVAILABLE |

* **Cost** is the tariff or freight only. Loss, terminal, port, duty and interest costs are in the `handling` list.
* **Low, middle and high.** For tariffs, low is a contract or volume rate and high is the walk-up rate. For ships, they follow ship earnings: 2025, then the third and fourth quarters of 2026, or the closest public figures.
* **Days** cover the trip only. Add up to one cycle to wait for a pipeline slot. Add loading, unloading and any queue for a ship.
* **Capacity** is for all products together. Gasoline, diesel and jet share the line.
* **Default routes.** `default_for_products` marks one route for each corridor, mode and product. Use these in the network model. Corridor rows repeat them under `defaults`. In two corridors (Gulf Coast to East Coast and Gulf Coast to West Coast, both by pipeline) the default cost is a blend of several destinations.
* **Limits.** Use the larger of the published capacity and the highest combined month. Do not add up the highest month of each product, because they did not happen in the same month.

## Pipelines

Dollars a barrel. Three numbers are low / middle / high. Cents a gallon and days use the middle value. Days for Colonial to Linden are published. All other pipeline days are our estimates from length and speed.

| System | Trip | $ a barrel | Cents a gallon | Days | Tariff (FERC No.) | Effective |
|---|---|---:|---:|---:|---|---|
| Colonial | Houston to Linden | 3.52 | 8.4 | 18.5 | 99.95.0 | 2026-09-01 |
| Colonial | Houston to Greensboro | 1.67 | 4.0 | 13.0 | 99.95.0 | 2026-09-01 |
| Colonial | Houston to Atlanta | 1.21 | 2.9 | 9.1 | 99.95.0 | 2026-09-01 |
| Products (SE), once Plantation | Baton Rouge to Greensboro | 1.56 / 1.86 / 1.86 | 4.4 | 8.1 | 155.49.0 | 2026-07-01 |
| Explorer | Houston to Hammond | 3.71 | 8.8 | 14.6 | 100.135.0 | 2026-11-01 |
| ONEOK, once Magellan | Houston to Tulsa | 3.00 | 7.1 | 5.5 | 161.67.1 | 2026-07-01 |
| Enterprise TE Products | Beaumont to Griffith | 2.86 / 2.86 / 3.22 | 6.8 | 10.1 | 55.89.0 | 2026-07-01 |
| ONEOK, once Magellan | Tulsa to Dallas | 3.53 | 8.4 | 2.9 | 161.67.1 | 2026-07-01 |
| ONEOK, once Magellan | Tulsa to Minneapolis | 6.09 | 14.5 | 7.5 | 160.59.0 | 2026-08-01 |
| ONEOK, once Magellan | El Dorado to Denver | 2.41 / 2.41 / 2.67 | 5.7 | 4.7 | 163.21.0 | 2026-08-01 |
| Buckeye | Toledo to Pittsburgh | 2.91 / 3.30 / 4.18 | 7.9 | 2.4 | 446.55.0 | 2026-07-01 |
| Laurel | Toledo to Sinking Spring (Reading) | 4.19 / 5.13 / 5.13 | 12.2 | 4.7 | Shipper notebook | 2026-10-03 |
| Buckeye | Linden to Pittsburgh | 2.36 | 5.6 | 3.6 | 442.45.0 | 2026-07-01 |
| NuStar | McKee to Denver | 2.15 / 3.04 / 3.04 | 7.2 | 3.6 | 65.30.0 | 2026-07-01 |
| SFPP | El Paso to Phoenix | 1.52 / 2.07 / 2.07 | 4.9 | 4.4 | 197.27.0 | 2026-07-01 |
| SFPP | Los Angeles to Phoenix | 1.79 | 4.3 | 4.4 | 198.32.0 | 2026-07-01 |
| SFPP and CALNEV | Los Angeles to Las Vegas | 2.55 | 6.1 | 2.9 | 34.17.0 | 2026-07-01 |
| UNEV | Salt Lake City to Las Vegas | 5.17 / 7.46 / 7.46 | 17.8 | 4.4 | 2.20.0 | 2026-07-01 |
| Marketlink (crude) | Cushing to Houston | 0.67 / 1.16 / 2.07 | 2.8 | 4.0 | 3.65.0 | 2026-09-01 |
| Pony Express (crude) | Guernsey to Cushing | 2.35 / 2.51 / 6.30 | 6.0 | 6.3 | 2.79.0 | 2026-03-02 |
| Dakota Access (crude) | Bakken origin to Patoka | 6.40 / 6.40 / 8.81 | 15.2 | 9.8 | 2.17.0 | 2026-07-01 |
| Dakota Access (crude) | Bakken origin to Nederland | 6.70 / 7.92 / 11.08 | 18.9 | 16.1 | 4.16.0 | 2026-07-01 |
| Enbridge (crude) | Hardisty to Griffith | 3.66 / 4.23 / 4.23 | 10.1 | 12.4 | CER No. 17 and 45.51.0 | 2027-01-01 |
| Trans Mountain (crude) | Edmonton to Sumas | 8.17 / 8.90 / 8.95 | 21.2 | 5.5 | Interim Tariff No. 123 | 2026-05-01 |

The Marketlink rate moves each month with the price gap between Cushing and Houston, between a floor and a ceiling. Dakota Access and Pony Express show volume, contract and walk-up rates.

**Colonial's structure.** Line 1 carries gasoline and Line 2 carries diesel and jet, both from Houston to Greensboro. Line 3 goes on to Linden and Line 4 to Maryland. In 2016 EIA put Lines 1 and 2 at 2,530 kb/d together and Line 3 at 885 kb/d. A cycle is five days, and there are 72 in a year. A trip from Houston to New York Harbor takes 14 to 24 days, with an average of 18.5.

**Line space** is described as a concept only. Prices for it are private. The one open price we found is Explorer's auction: 25 cents a barrel for its northern segment in September 2025.

## Which regions connect

Brackets mean EIA reports only traces, so we give no cost.

| From, down. To, across. | East Coast (P1) | Midwest (P2) | Gulf Coast (P3) | Rockies (P4) | West Coast (P5) |
|---|---|---|---|---|---|
| **East Coast (P1)** |  | pipe, ship, (rail) | (pipe), ship, (rail) | none | ship, (rail) |
| **Midwest (P2)** | pipe, ship, rail |  | pipe, ship, rail | pipe, rail | rail |
| **Gulf Coast (P3)** | pipe, ship, (rail) | pipe, ship, (rail) |  | pipe, (rail) | pipe, ship, rail |
| **Rockies (P4)** | rail | pipe, rail | pipe, rail |  | pipe, rail |
| **West Coast (P5)** | (ship), (rail) | (rail) | ship, (rail) | (rail) |  |

Pipeline and ship flows of gasoline, diesel and jet on the main corridors, in kb/d. These are EIA totals for each corridor. No source splits them by pipeline.

| Corridor | Mode | Average, last 12 months | Highest month | Published capacity |
|---|---|---:|---:|---:|
| Gulf Coast (P3) to East Coast (P1) | pipe | 2,737 | 2,925 (2026-02) | 3,250 |
| Gulf Coast (P3) to East Coast (P1) | ship | 850 | 1,055 (2026-04) | none public |
| East Coast (P1) to Midwest (P2) | pipe | 305 | 375 (2025-08) | none public |
| Gulf Coast (P3) to Midwest (P2) | pipe | 196 | 434 (2022-07) | none public |
| Gulf Coast (P3) to West Coast (P5) | pipe | 176 | 187 (2026-09) | 178.5 |
| Gulf Coast (P3) to West Coast (P5) | ship | 42 | 131 (2026-04) | none public |
| Midwest (P2) to East Coast (P1) | pipe | 100 | 124 (2026-01) | 140.2 |
| Midwest (P2) to Gulf Coast (P3) | pipe | 100 | 120 (2022-02) | none public |
| Midwest (P2) to Rockies (P4) | pipe | 93 | 140 (2023-01) | none public |
| Rockies (P4) to West Coast (P5) | pipe | 56 | 69 (2022-11) | none public |
| Rockies (P4) to Midwest (P2) | pipe | 34 | 44 (2026-09) | none public |
| Gulf Coast (P3) to Rockies (P4) | pipe | 8 | 18 (2025-06) | none public |

Crude by pipeline: Midwest to Gulf Coast 1,825 kb/d, Rockies to Midwest 974, Gulf Coast to Midwest 735. Crude by ship from the Gulf to the East Coast averaged 146 and reached 336 in July 2026, the highest in five years.

EIA counts a barrel once at each border it crosses. Gulf Coast products for Tennessee pass through Georgia, so they count from P3 to P1 and again from P1 to P2.

## Ships

**These costs come from a model, not from market quotes.** The model adds what the ship earns in a day, fuel, port and canal costs for a round trip, and divides by the barrels carried. Earnings come from Scorpio Tankers and Frontline results, and from Argus and the Congressional Research Service (CRS) for Jones Act ships. Fuel use comes from the International Maritime Organization. Distances come from NOAA and NGA Pub. 151. Days are at 12.5 knots; the files also give 14 and 11 knots.

| Route | Ship | Nautical miles | Days | $ a barrel: low / middle / high |
|---|---|---:|---:|---:|
| Houston to Port Everglades | MR, Jones Act | 972 | 3.2 | 3.01 / 3.43 / 3.80 |
| Houston to New York Harbor | MR, Jones Act | 1,916 | 6.4 | 4.97 / 5.68 / 6.29 |
| Houston to New York Harbor (waiver) | MR | 1,916 | 6.4 | 2.44 / 2.95 / 4.46 |
| Houston to Los Angeles by the Panama Canal | MR, Jones Act | 4,525 | 17.1 | 10.00 / 13.40 / 14.67 |
| Houston to Los Angeles by the Panama Canal (waiver) | MR | 4,525 | 17.1 | 7.35 / 10.60 / 13.40 |
| Saint John to Boston | MR | 286 | 1.0 | 0.97 / 1.15 / 1.68 |
| Saint John to New York Harbor | MR | 486 | 1.6 | 1.15 / 1.37 / 2.02 |
| Rotterdam to New York Harbor | MR | 3,391 | 11.3 | 3.77 / 4.58 / 6.97 |
| Augusta to New York Harbor | MR | 4,241 | 14.1 | 4.53 / 5.53 / 8.42 |
| Jamnagar (Sikka port) to New York Harbor by the Cape | LR2 | 11,459 | 38.2 | 5.53 / 10.03 / 24.71 |
| Jubail to New York Harbor by the Cape | LR2 | 11,910 | 39.7 | 5.72 / 10.40 / 25.61 |
| Ulsan to Los Angeles | MR | 5,229 | 17.4 | 5.42 / 6.62 / 10.11 |
| Singapore to Los Angeles | LR2 | 7,867 | 26.2 | 3.99 / 7.14 / 17.50 |
| Jubail to Houston | VLCC crude | 12,625 | 42.1 | 4.37 / 8.80 / 27.47 |
| Houston to Rotterdam | MR | 5,059 | 16.9 | 5.27 / 6.43 / 9.82 |
| Houston to Cartagena | MR | 1,630 | 5.4 | 2.18 / 2.64 / 3.97 |
| Houston to Tuxpan | MR | 577 | 1.9 | 1.23 / 1.47 / 2.18 |
| Corpus Christi to Ulsan | VLCC crude | 15,658 | 52.2 | 5.31 / 10.74 / 33.60 |

How the model compares with published figures. Fair tests use the ship earnings and fuel price of the year each figure was published:

| Route | Model | Published | Difference | Reading |
|---|---:|---|---:|---|
| Houston to New York, Jones Act MR | 5.77 | $5 to $6 | +5% | Fair test |
| Houston to Port Canaveral, foreign MR | 1.33 | $1.23 | +8% | Fair test |
| Houston to Saint John, foreign MR | 2.21 | $2 | +10% | Fair test |
| Seattle to Los Angeles, Jones Act MR | 3.90 | $4 to $5 | -13% | Fair test |
| Houston to Los Angeles, Jones Act MR | 13.62 | $10 | +36% | Fair test |
| Houston to Port Everglades, Jones Act MR | 3.29 | $3.29 |  | Not a test. We set two inputs to match it |
| Houston to New York, foreign MR | 1.84 | $1.84 |  | Not a test. Solved for ship earnings |
| Houston to Los Angeles, saving from a foreign ship | 2.99 | about $2.8 |  | Cannot settle it |
| Saint John to Boston, foreign MR | 0.77 | $1.20 |  | Cannot settle it |
| Middle East Gulf to Los Angeles, VLCC crude | 8.14 | about $2.30, from Iraq |  | Cannot settle it |

In five fair tests against published figures, four come within 13%. The other, Houston to Los Angeles through the Panama Canal, is 36% too high. No fair test covers large tankers or trips over 5,000 nm, so treat those as rough. The file gives the conditions and a note for each line.

We widened two ranges to include a published figure that the model missed: the low case for Houston to Los Angeles on a Jones Act ship ($10.00) and the high case for Seattle to Los Angeles ($5.00). Jones Act day rates are close to those of 2014, so these figures are still a fair guide. Foreign MRs earn about three times as much as in 2014, so we did not widen their ranges.

**The high case is not extreme.** Frontline had booked 68% of its fourth-quarter VLCC days at $562,600 a day. In the third quarter it earned $148,500.

## Rail and barge

| Trip | Mode | Cargo | Miles | Days | $ a barrel: low / middle / high | Basis |
|---|---|---|---:|---:|---:|---|
| Midwest (Illinois) to New York Harbor | Rail | Ethanol | 984 | 4.5 | 3.23 / 4.33 / 5.65 | From EPA's cost study |
| Midwest (Illinois) to Dallas | Rail | Ethanol | 817 | 4.1 | 1.89 / 2.53 / 3.30 | From EPA's cost study |
| Midwest (Illinois) to Los Angeles | Rail | Ethanol | 2,086 | 6.6 | 6.89 / 9.23 / 12.00 | From EPA's cost study |
| Midwest and North Dakota to Los Angeles | Rail | Renewable diesel | 1,541 | 5.6 | 10.50 / 14.07 / 16.00 | From EPA's cost study |
| Bakken origin to Anacortes | Rail | Crude | 1,114 | 4.7 | 9.00 / 11.00 / 15.00 | Assumption |
| Bakken origin to Port Arthur | Rail | Crude | 1,667 | 5.8 | 10.00 / 12.25 / 16.00 | Assumption |
| Bakken origin to Philadelphia | Rail | Crude | 1,863 | 6.2 | 12.00 / 15.00 / 19.00 | Assumption |
| Baton Rouge to Cincinnati | Barge | Products | 1,234 | 12.9 | 3.00 / 5.00 / 8.50 | Assumption |
| Wood River to New Orleans | Barge | Products | 1,062 | 10.4 | 2.50 / 4.00 / 7.00 | Assumption |
| New York Harbor to Albany | Barge | Products | 145 | 2.4 | 0.75 / 1.50 / 3.00 | Assumption |

Ethanol and renewable diesel costs come from EPA's 2026 cost study, which uses 2017 dollars. We added EPA's 34% to reach 2026 dollars. They are for whole trains between large terminals. We found no public barge rate for petroleum products and no recent public rate for crude by rail.

## Other costs

A selection. The file has 48: 24 from tariffs, 12 from other sources, 1 derived and 11 assumptions. They are choices, not a list to add up.

| Item | Value | Unit | Basis |
|---|---:|---|---|
| Colonial product loss charge | 0.1831 | $ a barrel | Tariff |
| Products (SE) loss charge | 0.25 | % of cargo value | Tariff |
| Explorer tender deduction | 0.05 | % of volume | Tariff |
| Loss on a tanker voyage | 0.2 | % of cargo value | Source |
| Colonial fee for unused space, Lines 1 and 2 | 0.88 | $ a barrel | Tariff |
| Explorer market price for priority space, northern segment | 0.25 | $ a barrel | Tariff |
| Pipeline to barge or ship, US Gulf Coast | 0.735 | $ a barrel | Source |
| Receive, store and load at an independent products terminal | 0.25 / 0.4 / 0.75 | $ a barrel | Assumption |
| Leased products tank, one month | 0.3 / 0.5 / 0.9 | $ a barrel a month | Assumption |
| Colonial demurrage | 0.25 | $ a barrel a day | Tariff |
| Ship waiting time: MR product tanker, foreign flag | 0.073 / 0.104 / 0.193 | $ a barrel a day | Assumption |
| Harbor maintenance fee | 0.125 | % of cargo value | Source |
| Federal petroleum tax (Superfund) | 0.18 | $ a barrel | Source |
| Import duty: gasoline, blendstock and jet fuel | 0 / 0.525 / 0.525 | $ a barrel | Source |
| Import duty: diesel and heating oil | 0 / 0.105 / 0.105 | $ a barrel | Source |

Partners with a trade deal, such as Canada, Mexico, South Korea and Singapore, pay no duty. Extra tariffs under other laws are not included. Check them on the day.

## Hubs

Each hub has a type and one plain sentence. `price_series` links it to a BARREL price only where one exists, and `fit` says how good the match is:

* `hub`: the price is for this place.
* `region`: the price covers a wider area.
* `nearest`: the price is for another market. San Francisco is the only case. It uses Los Angeles.

**Group 3** is a price location for barrels in ONEOK's system, which used to be Magellan's. Argus sets the price at Tulsa, so we draw it there. **New York Harbor** covers many terminals, mostly in northern New Jersey. Linden, where Colonial ends, is one place inside it.

BARREL has no price for Chicago, Group 3, the Pacific Northwest, the Southeast or any foreign hub.

## What we checked

* Every tariff rate and capacity appears in the source we cite. For wide tariff tables we also checked the row and the column. That check found two rates taken from the wrong row (both to Pittsburgh instead of Coraopolis, under 2 cents apart). Both are fixed.
* Every source, place, system, route, product and region id in the files exists.
* Every low value is at or below the middle, and every middle at or below the high.
* Every assumption has a reason. Every other number has a source.
* Every quote has 25 words or fewer and appears in its source.
* Every price key and EIA series key exists in store `v20261229T181233Z`. The price units match too.
* Our 12-month averages and highest months come from the same store.
* A separate script recalculated all 237 model-based ship costs from the published formula. The largest gap was half a cent.
* Statements that rank trade partners match the store. This check corrected one: Northwest Europe is only just ahead of Eastern Canada as a source of East Coast gasoline imports.

## What is missing or weak

* Colonial blocks automated readers, so some of its pages could not be opened. A newer rate sheet (FERC 99.96.0) may apply from 1 October 2026. The rates here are from 99.95.0, effective 1 September 2026.
* No tariff was opened for 16 systems or groups. Products: TW Products; Phillips 66's lines; Olympic; HF Sinclair's Artesia to El Paso lines; Yellowstone; Northwest Products; Cenex; Seminoe and Pioneer. Crude: Express and Platte; Saddlehorn, Grand Mesa and White Cliffs; the Bridger lines; Basin; Capline; Diamond, Red River and Cushing South; Gray Oak, Cactus II and EPIC; Zydeco and Bayou Bridge. Seaway has rates inside Texas only, not from Cushing. Wolverine, Badger and West Shore have no entry.
* No public capacity was found for CALNEV; Olympic; HF Sinclair's Artesia to El Paso lines; Yellowstone; Northwest Products; Cenex.
* Many products pipeline capacities come from EIA studies of 2016 and 2017.
* Only Colonial has public transit times. Other pipeline times come from length and speed.
* No current public source gives tanker freight by route, tank barge rates, crude by rail rates, tank rent or inspection fees. These are marked as assumptions.
* Pipeline space (line space) prices are private. BARREL has none.
* The canal authorities' toll sheets would not open. Panama auction fees are not included.
* Extra import tariffs, sanctions and renewable fuel obligations are not included in any cost.
* The point for Jamnagar is approximate, and Karachi or Okha stands in for it in distance tables.
* BARREL's store has crude imports by country for the whole US only, so crude flows by country are not shown for single regions.
* About 4% of exports (287 of 7,361 kb/d) and 4% of product imports (39 of 970 kb/d) have no cost here. The largest gaps are exports to West Africa (95 kb/d), which has no region id, and to partners that BARREL groups as Other (80 kb/d). The remaining 113 kb/d of exports is many small flows.
* Between regions, three flows of 1 kb/d or more have no cost: crude by pipeline from PADD 1 to PADD 2 (3.9 kb/d) and back (6.5 kb/d), and renewable diesel by rail from PADD 3 to PADD 2 (1.1 kb/d).

## Keep it up to date

| When | What to change |
|---|---|
| Now | Look for Colonial's FERC No. 99.96.0. It may replace the rates here from 1 October 2026 |
| Every month | Marketlink's rate. It moves with the price gap between Cushing and Houston |
| Every quarter | Ship earnings in `freight_model`. They set all three cases on 77 of the 81 ship routes. `model_sets` on each route lists the cases to recalculate |
| 1 January 2027 | Products (SE) moves to FERC No. 155.50.0, with the same local rates. Enbridge's joint tolls here start on this date |
| 14 February 2027 | The Jones Act waiver ends unless the government extends it. Then turn off routes with `flag_rule` set to `waiver` |
| 1 April 2027 | Colonial's loss charge. The current one applies until 31 March 2027 |
| 1 July each year | Most pipeline rates change with the FERC index |

When you change ship earnings, also change the ship routes and the corridor defaults, because they store the results. The project has no builder for these two files, so edit the JSON directly.
