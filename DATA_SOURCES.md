# Data sources

Every balance, stock level, movement and price that comes with BARREL is from one free file of the US Energy Information Administration (EIA). The file needs no key and no account. Three more EIA files give EIA's own forecast, demand by state and the list of refineries. Weather, interest rates and maps come from other open sources, most of them US government agencies.

Three points matter most:

* **BARREL uses only sources that anybody can open free of charge.** You can add prices that you have a licence for, and they stay on your computer. See [Load your own prices](#load-your-own-prices).
* **A refresh cannot damage the data you have.** A *refresh* downloads what has changed. New data goes live only when it passes every critical check. See [How to refresh](#how-to-refresh).
* **Prices are the one part that is not free to pass on.** EIA republishes spot and futures prices with the permission of private companies. Ask these companies before you sell the product or pass on its data. See [Settle before commercial use](#settle-before-commercial-use).

The *register* of datasets, `data/reference/dataset_registry.json`, holds the address of each licence page, a quotation from it, the full credit text and the known limits. It covers every source of the figures and of the map. The pages were read on 29 December 2026. The screen "Data and methods" shows the register together with the date of each file on your computer. While BARREL runs, `http://127.0.0.1:8787/api/data/sources` returns the same.

Counts in this document are those of 29 December 2026.

| Related question | Document |
|---|---|
| What can public data not show? | [LIMITATIONS.md](LIMITATIONS.md) |
| What exists for each product and region, and where are the gaps? | [DATA_COVERAGE.md](DATA_COVERAGE.md) |
| What does each table and column mean? | [DATA_DICTIONARY.md](DATA_DICTIONARY.md) |
| How does a refresh work inside? | [ARCHITECTURE.md](ARCHITECTURE.md) |

**Contents**

1. [The sources at a glance](#the-sources-at-a-glance)
2. [How to refresh](#how-to-refresh)
3. [Sources of figures, one by one](#sources-of-figures-one-by-one)
4. [Sources of the maps](#sources-of-the-maps)
5. [Reference files](#reference-files)
6. [Load your own prices](#load-your-own-prices)
7. [Sources that BARREL does not use](#sources-that-barrel-does-not-use)
8. [Settle before commercial use](#settle-before-commercial-use)

---

## The sources at a glance

### Figures

A refresh downloads all but the last two. BARREL asks for those only when a screen needs them.

| Source | What it gives | Published | How BARREL gets it | Licence or terms | Credit to show |
|---|---|---|---|---|---|
| [EIA petroleum file (PET)](#eia-petroleum-file-pet) | Supply, demand, stocks, movements between regions, trade by country, refinery runs, retail prices | Weekly report on Wednesday. Monthly report after about two months | One file, no key | Public domain, apart from the prices in the next row. EIA asks for a credit | Source: U.S. Energy Information Administration (month and year of publication) |
| [Spot and futures prices](#spot-and-futures-prices) | 11 spot prices, and 12 futures prices until 5 April 2024 | Every business day, a few days late | Inside the petroleum file | **Not in the public domain.** EIA republishes them with the permission of Refinitiv and CME Group: see [point 1](#settle-before-commercial-use) | Spot prices: Refinitiv, an LSEG business. Futures prices: CME Group. Republished by the U.S. Energy Information Administration with permission. |
| [EIA API](#eia-api-optional), optional | The newest week, on release day | With each weekly report | Requests with your own free key | EIA API Terms of Service: name EIA as the source, do not present changed content as EIA's, do not suggest that EIA endorses the product | The same |
| [EIA Short-Term Energy Outlook (STEO)](#eia-short-term-energy-outlook-steo) | EIA's own forecast | Monthly | One file, no key | Public domain, apart from the past months of [four market prices](#settle-before-commercial-use). EIA asks for a credit | Source: U.S. Energy Information Administration, Short-Term Energy Outlook (month and year of publication) |
| [EIA State Energy Data System (SEDS)](#eia-state-energy-data-system-seds) | Yearly demand by state and sector | Yearly, 13 to 18 months after the year ends | One file, no key | Public domain. EIA asks for a credit | Source: U.S. Energy Information Administration, State Energy Data System (month and year of publication) |
| [EIA Refinery Capacity Report](#eia-refinery-capacity-report) | Capacity of every refinery and its process units on 1 January | Yearly, in June | One Excel file | Public domain. EIA asks for a credit | Source: U.S. Energy Information Administration, Refinery Capacity Report (June 2026) |
| [NOAA Climate Prediction Center (CPC)](#noaa-degree-days-cpc-and-ncei) | Heating and cooling degree days for each state, and a seven-day forecast | Daily, about two days late | Text files | Public domain. Do not claim it as your own, imply endorsement or present changed content as official | Source: NOAA Climate Prediction Center. Regional averages by BARREL. |
| [NOAA National Centers for Environmental Information (NCEI)](#noaa-degree-days-cpc-and-ncei) | The long climate record that BARREL checks CPC against | Monthly, about a week after the month ends | Two text files | A citation is the only condition | Vose, Russell S.; Applequist, Scott; Squires, Mike; Durre, Imke; Menne, Matthew J.; Williams, Claude N., Jr.; Fenimore, Chris; Gleason, Karin; Arndt, Derek (2014): NOAA Monthly U.S. Climate Divisional Database (NClimDiv). Heating and cooling degree days by state. NOAA National Climatic Data Center. doi:10.7289/V5M32STR [access date]. |
| [US Treasury](#us-treasury-bill-rates) | Yields of 4-, 13- and 26-week bills | Every business day | One file for each year | Creative Commons Zero, according to the Treasury's record on data.gov. The Treasury's own page states no licence | Source: U.S. Department of the Treasury |
| [National Weather Service (NWS)](#live-weather-warnings-and-storms) | Weather warnings in force now | Continuously | Live request, at most every 15 minutes | Open data, free for any purpose | Source: NOAA National Weather Service |
| [National Hurricane Center (NHC)](#live-weather-warnings-and-storms) | Position and strength of active storms | With each advisory | Live request, at most every 15 minutes | Public domain. Do not change it and then present it as official | Source: NOAA National Hurricane Center |

### Maps

BARREL's own tools download these sources and store the result in `data/geo`. The application draws the stored files and asks no map server.

| Source | What it gives | Date of the data, and how often it is renewed | Licence or terms | Credit to show |
|---|---|---|---|---|
| [EIA map files](#eia-map-files) | Pipeline routes, product terminals, crude rail terminals, reserve sites, position of most refineries | Pipelines January 2020, product terminals September 2021, rail 2017 to 2018, the rest January 2021. Irregular | "None (public use)" in the files. EIA asks for a credit | Source: U.S. Energy Information Administration, U.S. Energy Atlas |
| [EIA Biofuels Plant Production Capacity Report](#biofuel-plants) | Ethanol, biodiesel and renewable diesel plants | 1 January 2026. Yearly, in September | Public domain. EIA asks for a credit | Source: U.S. Energy Information Administration, U.S. Biofuels Plant Production Capacity Report (September 2026) |
| [Bureau of Transportation Statistics (BTS)](#crude-terminals-and-terminal-capacities) | Crude terminals and tank farms, capacity of product terminals | February to April 2021. Irregular | US government work, free for any public use. BTS asks for a credit | Source: U.S. Department of Transportation, Bureau of Transportation Statistics, National Transportation Atlas Database |
| [US Army Corps of Engineers](#waterways-docks-and-cargo-ports) | Waterways that carry petroleum, docks, cargo ports | Tonnage 2023 (yearly), network of September 2025, docks of November 2026 | Tonnage and docks: no use restrictions, but not for local maps. Network: public domain according to BTS, which also distributes it | Source: U.S. Army Corps of Engineers |
| US Department of Energy | Address and highest design delivery rate of the four crude reserve sites | March 2025 and March 2026. Irregular | Public domain, credit requested | Source: U.S. Department of Energy |
| US Environmental Protection Agency (EPA) | Position of biofuel plants and some refineries | Reporting year 2023. Yearly | Public domain | Source: U.S. Environmental Protection Agency, Greenhouse Gas Reporting Program |
| [US Census Bureau](#borders-places-and-terrain) | State and county shapes, shores, population of cities and states | Shapes and shores 2021, cities 1 July 2025, states 1 April 2020 | Free to use, credit required | Source: U.S. Census Bureau. For the people of each state: Source: U.S. Census Bureau, 2020 Census |
| [Natural Earth](#borders-places-and-terrain) | Other countries, lakes, rivers, foreign cities | Irregular | Public domain, no credit needed | Made with Natural Earth |
| [US Geological Survey (USGS)](#borders-places-and-terrain) | Place names. Aerial images, used only to read positions | Names 2 November 2026. Images of mixed age | Names: no constraints. Images: public domain for the lower 48 states, licensed for Alaska | Names: Source: U.S. Geological Survey, Geographic Names Information System. Images: Source: U.S. Geological Survey, The National Map, and U.S. Department of Agriculture |
| [Terrain Tiles on AWS](#borders-places-and-terrain) | Heights and sea depths | Made in 2017 from surveys of 2000 to 2010 | A mix. The tiles that BARREL uses name only public-domain sources. Their makers ask for a credit | Terrain: SRTM and GMTED2010 data courtesy of the U.S. Geological Survey, ETOPO1 data from the U.S. National Oceanic and Atmospheric Administration, tiles by Mapzen |
| [USGS land cover (NLCD and RCMAP)](#borders-places-and-terrain) | Forest, farmland, desert and towns on the hexagon map | Lower 48 states 2021, Alaska 2016, Hawaii 2001, bare ground 2025 | US government work. The service that delivers it states no fees and no access constraints | Source: U.S. Geological Survey. The register and the window "Sources" on the map have the citations |
| [Bureau of Ocean Energy Management (BOEM)](#offshore-platforms-and-oil-fields) | Offshore platforms in federal waters | 29 December 2026. BOEM updates it daily | US government work. BOEM states no licence, only a disclaimer | Source: Bureau of Ocean Energy Management |
| [EIA oil field outlines](#offshore-platforms-and-oil-fields) | Shale plays and basins | Plays December 2021, basins May 2011 | "None (public use)" in the file of the plays. EIA asks for a credit | Source: U.S. Energy Information Administration, Enverus DrillingInfo Inc., the U.S. Geological Survey |
| [NHC storm history (HURDAT2)](#storm-history) | Tracks of past storms | Seasons to 2025. Yearly, in spring | Public domain | Source: NOAA National Hurricane Center, HURDAT2 |

### Facts collected by hand

* **Tariffs, market hubs, market events and refinery events** come from about 470 public web pages. The files that use them name each page.
* **Gasoline rules** come from about 270 pages of the federal government, the states and pipeline companies.
* **Yields and costs of refinery units** come from 65 pages. EIA's give most of the yields, and company reports the running costs.
* **Release dates** come from EIA's schedules and notices.
* **Factors for refinery complexity** come from a journal article under the licence CC BY 4.0, which requires this credit: Refinery complexity factors: Mark J. Kaiser, A review of refinery complexity applications, Petroleum Science 14, 167-194 (2017), https://doi.org/10.1007/s12182-016-0137-y, licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). BARREL uses the 1998 factors of Table 3 unchanged.

See [Reference files](#reference-files).

**Credits.** The last column of the tables gives the words that the owner asks for. Put the month of the report in place of "(month and year of publication)", and the day of your copy in place of "[access date]". The screen "Data and methods" prints each credit with these dates filled in.

---

## How to refresh

The first start downloads the data, about 76 MB. If the download is blocked, BARREL offers [a small reference set](#without-any-download). Only a packed copy, made with `./package.ps1`, already contains the data. After that, BARREL refreshes only when you ask. You can keep working while a refresh runs.

| You want to | Do this |
|---|---|
| Get the newest data | `./refresh.ps1`, or double-click `refresh.cmd` |
| Get only some sources | `./refresh.ps1 -Only weather, rates`. The names are in [the table below](#where-each-source-is-handled) |
| Rebuild although nothing has changed | `./refresh.ps1 -Force` |
| Rebuild from the files already on this computer, without a download | `./refresh.ps1 -Offline` |
| Look at BARREL when nothing can be downloaded | `./refresh.ps1 -Fallback` builds [a small reference set](#without-any-download) |

**When a new week arrives.** The top bar counts down to the next EIA report. From the release time on, it says "New report is due".

* **With an EIA key**, a refresh can add the new week on release day. Get a [free key](https://www.eia.gov/opendata/register.php) and write it in the file `.env` as `EIA_API_KEY`.
* **Without a key**, the week arrives the next morning, when EIA has updated its file. A refresh before then finds nothing new, although the top bar already asks for one.

**What a refresh does**

1. It asks each server whether its file has changed and downloads only what is new. It keeps each file exactly as received in `data/raw/`.
2. It builds a complete new dataset beside the old one and checks it.
3. It switches over in one step. The five newest datasets stay on disk.
4. It renews the results that rest on the new figures: the fair-value models, BARREL's estimate of the next weekly report and the check of the forecast models. The forecast models themselves change only when you run `./train.ps1`.

**Which sources run.** If the checksum of EIA's petroleum file or outlook file has changed, all sources run. A new refinery report or a new year of state demand is picked up then. Otherwise only two kinds of source run: weather and interest rates, once they are older than 20 hours, and every source that the last refresh could not check. If nothing is due, the refresh ends with "No newer data found".

All sources also run after a source has failed, after a change in the list of series, and when you have a key and a new week is due.

**Two kinds of check.** A *critical* check stops data from going live. Other checks only warn. On 29 December 2026 only one check did not pass. It warns that refinery capacity has changed since the list of 1 January 2026.

**What happens when something fails**

| Fault | What BARREL does |
|---|---|
| A file cannot be downloaded, or cannot be used | Uses its last good copy. The refresh and the top bar name the source and the day of that copy. When a server does not answer or reports a fault of its own, BARREL first tries three times |
| A file is not out yet, such as the refinery report in early summer | Uses the edition before it. That is no fault, and nothing warns |
| The EIA petroleum file fails a critical check | Rejects the whole refresh. Your data stays as it was. The reasons are in `data/curated/last_failed_build.json` |
| Another source fails, or fails a critical check | Keeps all earlier tables of that source and updates the others. Old and new tables of one source are never mixed. The next refresh tries the source again |
| A check that only warns fails | Publishes the data and lists the check under "Data freshness" in the top bar |
| A step after the data fails, such as the update of the fair-value models | Keeps the data and the earlier result. The next refresh repeats the step, even if it finds no newer data |

**Read the last lines that a refresh prints.** They begin with one of these words:

* **FAILED**: a source or a later step failed, or BARREL could not check a source. The line names it, and for a source also the day of the copy in use. The same line stands under "Data freshness" in the top bar, which then says "Refresh incomplete". The next refresh tries again.
* **LOOK**: a new figure moved far more than usual. A slip in EIA's table and a real shock look the same, so open EIA's page.
* **note**: normal news, for example that EIA has not published the next week yet.

**Exit codes.** A scheduler sees only this number:

| Code | Meaning |
|---|---|
| 0 | Everything was done. That includes "No newer data found" |
| 1 | There is no new data. The data you had stays in use |
| 2 | The data is live, but something failed: a source, or a step that updates the models. The lines with FAILED say what |

**Earlier editions.** EIA offers no past editions of its weekly figures for download. BARREL therefore keeps its own copies in `data/vintages/`. It saves one for each new petroleum file and each new week, once the data has passed its checks and is live. A copy holds the last 70 weeks, without prices. The first dates from 29 December 2026.

### Without any download

If every download is blocked and there is no data yet, `./start.ps1` offers a small reference set, so that you can look at BARREL. `./refresh.ps1 -Fallback` builds the same set. It holds 106 EIA figures that were collected before BARREL's first download:

* Weekly stocks of gasoline, distillate and jet fuel in each of the five regions, for the six weeks to 18 December 2026.
* The distillate balance of the East Coast and the Gulf Coast for September 2026.

**These figures are not current.** The top bar and the balance screen say so. BARREL adds no US total and no other period to them, and the forecasts stay off. A screen that needs more says that it has no data. The set never replaces downloaded data, and each later start tries the download again.

### Where each source is handled

This table is for engineers. The first column gives the name for `-Only`.

| Name | Sources | Code in `backend/barrel` | Files in `data/raw` | Tables |
|---|---|---|---|---|
| `eia_petroleum` | EIA petroleum file, EIA API | `connectors/eia_bulk.py`, `connectors/eia_api.py`, `ingest/normalize.py`, `ingest/checks.py` | `eia_bulk/PET.zip`, `eia_api/` | `series`, `obs`, `trade_series`, `trade_obs`, `balance_residuals` |
| `eia_steo` | EIA outlook | `ingest/build.py` | `eia_bulk/STEO.zip` | `steo_series`, `steo_obs` |
| `refineries` | EIA Refinery Capacity Report | `connectors/refineries.py` | `eia_refcap/` | `refineries`, `refinery_units` |
| `weather` | CPC, NCEI | `connectors/weather.py` | `noaa_cpc/`, `noaa_ncei/` | `degree_days` |
| `state_demand` | EIA state data | `connectors/eia_seds.py` | `eia_bulk/SEDS.zip` | `state_demand` |
| `rates` | US Treasury | `connectors/treasury.py` | `us_treasury/` | `rates` |
| Not part of a refresh | NWS, NHC | `connectors/hazards.py` | `nws_alerts/`, `nhc_live/` | None |

Each folder in `data/raw` has a file `_manifest.json` with the address, time, size and checksum of every download. Each dataset has a file `build_report.json` with every check and its result.

* **For a firewall.** A refresh asks `www.eia.gov`, `ftp.cpc.ncep.noaa.gov`, `www.ncei.noaa.gov` and `home.treasury.gov`, and with a key also `api.eia.gov`. Live warnings come from `api.weather.gov` and `www.nhc.noaa.gov`. All use HTTPS. The assistant contacts nobody, unless you connect a language model to it. Then your question goes to the address that you set (`BARREL_ASSISTANT_MODEL_URL`).
* **To add a source**, see the example in [ARCHITECTURE.md](ARCHITECTURE.md#what-would-change-at-a-trading-house).

---

## Sources of figures, one by one

If a source cannot be reached, its last good copy stays in use, as [How to refresh](#how-to-refresh) explains. The sections below mention only the exceptions.

### EIA petroleum file (PET)

This file feeds every balance, stock level, movement and price. The spot and futures prices in it belong to others: see [the next section](#spot-and-futures-prices).

* **Where.** `https://www.eia.gov/opendata/bulk/PET.zip`, 55 MB.
* **What BARREL takes.** About 12,100 of 181,000 series: some 3,700 for balances, prices, stocks by state and the quality of crude, and 8,400 for trade by country. Crude imports by country cover the United States only. Imports of products by country also cover regions.
* **Outside the dataset.** The test of the refinery process model needs further monthly series from the same file: the feed of each unit, the gravity and sulfur of the crude, and its cost. `python -m barrel.refining.inputs` stores them in `data/models/refining/`. The tab "Calibration" says when this table is behind the newest yields, and names the command.
* **How series are chosen.** `data/reference/eia_series_map.csv` names each one with EIA's code, title and unit. A refresh follows that list and never guesses from a title.
* **How far back.** The first weekly figures are from August 1982, regional monthly figures from January 1981, spot prices from January 1986 and trade by country from January 1993. Many series start later: see [DATA_COVERAGE.md](DATA_COVERAGE.md).
* **New edition.** EIA updates its bulk files at 5 a.m. and 3 p.m. Eastern. A new week appears the morning after the weekly report.
* **Critical checks:**
  * Every series that the balances, the forecasts or the map need is still there, in its old unit. Series that EIA had already ended do not count.
  * At most 2% of all series are missing or have a new unit. Smaller losses only warn. Trade by country has a separate test of the same kind.
  * At most 1% of the series end earlier than before, or 2% in trade by country, and the number of figures falls by at most 3%. The first series that ends earlier brings a warning with its name.
  * No figure appears twice, and a missing figure stays missing.
  * At least 95% of the monthly balances since 2010 close within 10 thousand barrels.
  * Movements between regions cancel out, and regional stocks add up to the US total. Both must hold within 10 thousand barrels in 99% of cases.
  * Closing stocks equal opening stocks plus the reported change, within 10 thousand barrels, in at least 93% of cases since 2010.
* **Result on 29 December 2026.** No series was missing. 99.90% of 9,648 monthly balances closed.
* **What no check covers.** The figures of trade by country are not tested. BARREL only makes sure that the series are there and reach as far as before.
* **Comparison with separate figures.** BARREL holds 106 EIA figures that did not come from this file. They must match within 2% plus 10 thousand barrels, which leaves room for later revisions. All 106 matched exactly on 29 December 2026. This test only warns.
* **Known problems.** The weekly report rests on a sample of companies. EIA publishes no weekly demand or exports for a region. The file holds today's revised history, not past editions. Its futures prices stop on 5 April 2024. [LIMITATIONS.md](LIMITATIONS.md#2-delays-and-revisions) says how large the effects are.

### Spot and futures prices

* **Where.** Inside EIA's petroleum file: 11 daily spot prices with their weekly averages, and the first four NYMEX contracts of WTI, RBOB and heating oil until 5 April 2024.
* **Whose they are.** EIA's page [Daily Prices](https://www.eia.gov/todayinenergy/prices.php) says that EIA republishes them with permission: spot prices from Refinitiv, futures from CME Group. Retail prices and first purchase prices of crude come from EIA's own surveys and are in the public domain.
* **Where BARREL names the supplier.** On the price board and in the price history, in the trace that opens behind a price, and in the file `DATA_NOTICE.txt` of a packed copy.
* **Before you pass them on**, see [Settle before commercial use](#settle-before-commercial-use).

### EIA API (optional)

* **Where.** `https://api.eia.gov/v2/petroleum/`, seven tables of weekly figures. It needs a [free key](https://www.eia.gov/opendata/register.php).
* **Used for.** The newest week, on release day. BARREL then also takes the API's figures for the week before, because they are EIA's later statement. All older weeks and all prices still come from the petroleum file.
* **New edition.** BARREL asks only when EIA's calendar says that a new week is due.
* **Checks.** BARREL adds the week only if two conditions hold. At least 97% of the series of the week before are out. And at least 90% of the API's figures for the week before agree with the petroleum file.
* **Known problem.** EIA limits the number of requests and can suspend a key.
* **If it cannot be reached.** The new week arrives with the petroleum file of the next morning.

Your key stays in `.env`. BARREL does not write it into the download records or the logs.

### EIA Short-Term Energy Outlook (STEO)

* **Where.** `https://www.eia.gov/opendata/bulk/STEO.zip`, 5 MB. [About the outlook](https://www.eia.gov/outlooks/steo/).
* **What BARREL takes.** All 1,469 monthly series. They start in January 1974 at the earliest and run to December 2027.
* **Used for.** EIA's forecast beside BARREL's own, and crude output by producing area.
* **New edition.** Monthly, on the first Tuesday after the first Thursday.
* **Critical checks.** They look at the 41 series that the forecasts and the map show. If one fails, BARREL keeps the outlook it had.
  * Every series is there, and none has a gap between its first and its last month.
  * No series ends earlier than in the last edition, and at least 97% of its months are still there.
  * No value leaves a wide range around the last edition: from a third of the lowest value to three times the highest.
* **Another test, which only warns.** The history stays close to that of the last edition. EIA sometimes redefines a series for good, and that must not block every later edition.
* **Known problem.** The file holds the latest issue only. BARREL cannot show what an older issue said, so it cannot measure how good past outlooks were.

### EIA State Energy Data System (SEDS)

* **Where.** `https://www.eia.gov/opendata/bulk/SEDS.zip`, 9.5 MB. [About SEDS](https://www.eia.gov/state/seds/).
* **What BARREL takes.** Yearly demand for seven products in 50 states and the District of Columbia, by sector, from 1960 to 2024. Propane starts in 2010. Biodiesel and renewable diesel start in 2021.
* **Used for.** The demand by state on the map, and the demand behind each gasoline grade on the screen about gasoline rules.
* **Use with care.** Every state figure is labelled ESTIMATED, because EIA shares out the national total and does not measure states. No balance and no forecast uses these figures.
* **New edition.** Yearly, 13 to 18 months after the year ends. EIA updates it fuel by fuel.
* **Critical checks.** Every state is there, the states add up to the United States, and the sectors add up to the state total. BARREL also refuses the file if EIA drops or renames a series or changes its unit.
* **Second test, which only warns.** The US totals must match the monthly balance within 0.5%. All 124 product-years matched on 29 December 2026.
* **Known problems.** The states of a region do not add up to that region's own demand: in 2024 the gap was 43% for distillate on the West Coast. EIA's survey of distillate and residual fuel sales ended with 2020, so later shares rest on models.

### EIA Refinery Capacity Report

* **Where.** `refcap26.xlsx` on [EIA's report page](https://www.eia.gov/petroleum/refinerycapacity/).
* **What BARREL takes.** 130 refineries on 1 January 2026: owner, town, crude capacity and the capacity of each process unit. EIA released the report on 26 June 2026.
* **New edition.** From June each year BARREL also tries the next file name. The file itself must say that it is survey 820 and name its year. Until EIA publishes it, BARREL uses the report of the year before. That is no fault, and nothing warns.
* **Critical checks.** The number of plants and their crude capacity equal EIA's own totals, for the United States and every region. Every plant has a position inside a rectangle around its state. The shares add up to one.
* **Other tests, which only warn.** 1,095 totals by kind of unit equal EIA's published totals. Regional capacity matches EIA's monthly figures for January and for the latest month.
* **One warning is on now.** By September 2026, capacity had fallen by 32 thousand barrels a day on the East Coast and by 143 thousand on the West Coast. EIA does not name the plants.
* **Known problems.** The report shows one day of the year. It never says what a refinery runs, and it gives no positions.
* **If a new report lists a plant without a position**, BARREL keeps the old list until somebody adds the position. `tools/match_refineries.py` lists such plants and explains the steps.

**Positions** are in `data/reference/refinery_locations.csv`. EIA's refinery map of January 2021 gives 111 of them. For the other 19 plants that map was wrong or had no point. They use EPA records (13), aerial images (4), the Census Bureau's address service (1) and a Texas permit (1). Every position was compared with a second source, four of them by eye on aerial images. For the other 126 the two sources lie 0.3 km apart at the median and 1.8 km at most.

### NOAA degree days (CPC and NCEI)

A *heating degree day* is one degree Fahrenheit of daily mean temperature below 65 °F, for one day. A *cooling degree day* is one degree above.

* **Where.** CPC: [degree days weighted by population](https://ftp.cpc.ncep.noaa.gov/htdocs/degree_days/weighted/). NCEI: [climate division files](https://www.ncei.noaa.gov/monitoring-content/data/us/climdiv/monthly/current/).
* **Used for.** Heating and cooling need by region from 1991, the normal for each day, and seven days of forecast.
* **What BARREL calculates.** It averages the states of a region by their population in the 2020 Census. It takes the normal from 1991 to 2020. It then corrects the normal, because CPC's readings turned colder in 2020 and 2022 without explanation. For the models it also works out the normal that could have been known on each day. [LIMITATIONS.md](LIMITATIONS.md#9-the-weather-history-has-breaks) says how large the change is, and which result lacks the correction.
* **New edition.** CPC adds a day each morning, about two days late. BARREL checks older years again every 90 days. For NCEI it takes the newest date in the file names.
* **Critical check.** The values are in a believable range.
* **Other tests, which only warn.** They look for gaps, stuck readings, wrong months, and drift against NCEI and against CPC's printed weekly report.
* **Known problems.** There are no daily figures for Alaska or Hawaii. Some months in CPC's archive are wrong, and BARREL leaves those empty. CPC does not revise.

### US Treasury bill rates

* **Where.** [Daily Treasury bill rates](https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_bill_rates), one CSV file for each year from 2002.
* **Used for.** The default interest rate in the arbitrage worksheet. BARREL takes the "coupon equivalent" yield of the 4-, 13- or 26-week bill, whichever is closest to the length of the deal.
* **New edition.** Every business day. Past years are checked again every 180 days.
* **Critical check.** One value for each day and term, and none at a weekend.
* **Other tests, which only warn.** The two published forms of each rate agree within 0.03 points. The newest rate is at most seven days old.
* **Known problem.** A bill rate is close to the lowest cost of money. A trading company pays more, so the worksheet lets you add a margin.

### Live weather warnings and storms

* **Where.** `https://api.weather.gov/alerts/active` (NWS) and `https://www.nhc.noaa.gov/CurrentStorms.json` (NHC).
* **Used for.** Active tropical storms, and warnings that can disturb petroleum supply or demand: tropical storms, winter storms, cold, heat, floods and wind.
* **Not part of the dataset.** BARREL asks at most every 15 minutes and keeps no history. `./start.ps1 -Offline` stops these requests.
* **Known problem.** A warning describes the weather. It says nothing about whether a refinery, pipeline or terminal is running, and BARREL never uses it that way.
* **If it cannot be reached.** BARREL shows its last copy and says how old it is. With no copy, it says that it does not know. It never shows an empty list, because that would mean "no warnings".

---

## Sources of the maps

A refresh does not touch the maps. To look for newer copies, run these tools from the project folder with the project's own Python, for example `./.venv/Scripts/python.exe -X utf8 tools/build_geo.py --refresh`. If a publisher cannot be reached, the files in `data/geo` stay as they are.

| Tool | Builds | Run it |
|---|---|---|
| `tools/build_geo.py --refresh` | Borders, places, pipelines, terminals, plants, waterways, terrain | When a publisher issues a new edition |
| `tools/hexworld/build.py --refresh` | Hexagon terrain, offshore platforms, oil fields | The same |
| `tools/build_storms.py` | Storm history | Each spring |

**What `--refresh` cannot do.** Some addresses name a year: Census shapes, city populations, EPA records and land cover. For a newer edition of these, change the address in the tool. If a pipeline file holds a different number of segments than before, the tool stops until somebody has looked at the new edition.

**Dates.** The tools read the edition from the source: from the name of the file, the day it was packed, or what a map service says about its data. A source that states no date gets the day of the copy, and the words say "Copied on". If a service no longer names the year of its tonnage, the tool stops. EIA's biofuel workbook does not name its edition, so `data/geo/reference/biofuel_plant_sites.json` holds the date from EIA's page. A newer workbook is called "Workbook of" its day until somebody adds the new date. The cards of the map hold the date of their file as text. After a refresh, run the interface tests: they name each card that still shows an old date.

`data/geo/manifest.json` lists every map file of all three tools with its sources, editions, licences and credits. The window "Sources" on the map shows this list. `tools/build_geo.py --check` compares every file with it, and a test fails if a file is missing from it.

### EIA map files

* **Where.** Zip files under `https://www.eia.gov/maps/map_data/`.
* **What BARREL takes.** Routes of 236 crude, 329 product and 133 natural gas liquids pipeline segments, all dated January 2020. 1,474 product terminals of September 2021. 94 crude rail terminals of 2017 to 2018. The four crude reserve sites.
* **Why the dates are old.** EIA closed its live map services to the public. They answer "Token Required", and BARREL does not try to get round that. The open files hold older copies of the same layers.
* **What BARREL changed.** It moved, added and joined no route. It corrected 13 terminals whose points were plainly wrong, for example one 1,000 km from its town. `data/geo/reference/position_fixes.json` gives the reason for each.
* **Known problems.** The routes are general: EIA says not to use them at scales beyond 1:1,000,000. The files give no capacity, flow or direction. Operators are those of January 2020.

### Crude terminals and terminal capacities

* **Where.** The [pipeline terminal list](https://services.arcgis.com/xOi1kZaI0eWDREZv/arcgis/rest/services/NTAD_Intermodal_Freight_Facilities_Pipeline_Terminals/FeatureServer/0) of the Bureau of Transportation Statistics.
* **What BARREL takes.** 188 crude terminals and tank farms. For product terminals it adds capacity where the list names the same company within 1 km: 638 of the 1,474 terminals match, and **608 have a capacity**.
* **Known problems.** The list is partial. Enbridge's terminal at Cushing is missing, and at least one capacity looks like a unit error. Do not add the capacities up.

### Waterways, docks and cargo ports

* **Where.** The map services of the US Army Corps of Engineers: [waterways](https://services7.arcgis.com/n1YM8pTrFmm7L4hs/ArcGIS/rest/services/Waterway_Networks/FeatureServer/1), [tonnage](https://services7.arcgis.com/n1YM8pTrFmm7L4hs/ArcGIS/rest/services/Link_Tonnages/FeatureServer/0) and [docks](https://services7.arcgis.com/n1YM8pTrFmm7L4hs/ArcGIS/rest/services/Docks/FeatureServer/0).
* **What BARREL takes.** The 1,023 waterway links that carried at least one million short tons of petroleum in 2023, about 20 thousand barrels a day. The map joins them into 539 lines. 1,180 docks whose stated purpose names oil or a product. The 150 largest cargo ports.
* **Petroleum ports.** The Corps' docks also decide where the hexagon map keeps a port on dry land: at the middle one of the docks that handle petroleum in each port, and in every hexagon with three or more.
* **Check.** The number of records received equals the service's own count.
* **Known problems.** Neighbouring links count the same cargo again, so do not add them up. The Corps updates dock records at different times, and some name a former owner. Port tonnage covers every kind of cargo.

### Biofuel plants

* **Where.** [EIA's plant list](https://www.eia.gov/biofuels/capacity/) for 1 January 2026: 189 ethanol, 45 biodiesel and 19 renewable diesel and other plants. Total capacity equals EIA's own totals.
* **Positions.** EIA's list has none. BARREL uses EPA records for 193 plants, EIA's map of 2021 for 49 and aerial images for 5. Six plants are placed at the centre of their town and marked so. `data/geo/reference/biofuel_plant_sites.json` records each choice.
* **New edition.** Yearly, in September. A new plant stays off the map until somebody adds its position.

### Borders, places and terrain

* **States, counties and regions** come from the Census Bureau's [boundary files of 2021](https://www.census.gov/geographies/mapping-files/time-series/geo/cartographic-boundary.html). That is the last edition with Connecticut's eight counties, which federal fuel rules name. BARREL simplifies the shapes. [LIMITATIONS.md](LIMITATIONS.md#11-the-map-dates-positions-and-drawings) says by how much.
* **Shores** of the lower 48 states and Hawaii come from the county shapes and the Census Bureau's [water areas of 2021](https://www2.census.gov/geo/tiger/TIGER2021/AREAWATER/).
* **Other countries, lakes and rivers** come from [Natural Earth](https://www.naturalearthdata.com/). Rivers are drawn for appearance and do not show where a barge can go.
* **Cities** come from the Census Bureau, the US Geological Survey and Natural Earth.
* **Heights** come from the open [Terrain Tiles on AWS](https://registry.opendata.aws/terrain-tiles/). They are decoration. Do not calculate pipeline pressure or flood risk from them.
* **Ground cover** on the hexagon map comes from two [US Geological Survey datasets](https://www.mrlc.gov/): the National Land Cover Database and, for bare ground, RCMAP.
* **Aerial images** of the US Geological Survey were used only to read positions. BARREL stores no image.

### Offshore platforms and oil fields

* **Platforms.** 688 from the [Bureau of Ocean Energy Management](https://www.data.boem.gov/Main/RawData.aspx): major structures without a removal date, and every structure in at least 1,000 feet of water. The list does not say whether a platform produces. Platforms in state waters are missing.
* **Oil fields.** Outlines of 29 shale plays and 32 basins from [EIA](https://www.eia.gov/maps/maps.htm). There is none for Alaska, Nevada, Florida, or the Austin Chalk and Mississippian plays.

### Storm history

* **Where.** [HURDAT2](https://www.nhc.noaa.gov/data/#hurdat), the storm record of the National Hurricane Center.
* **What BARREL takes.** 155 storms since 2000 that came within 150 nautical miles of a Gulf or Atlantic state with winds of at least 34 knots.
* **Known problem.** The Center corrects each track after the storm. It is not what people knew on the day.

---

## Reference files

These files are part of the project, in `data/reference`. A refresh reads them and does not change them. Each file names its sources.

| File | What it holds | Where it comes from | How it stays current |
|---|---|---|---|
| `dataset_registry.json` | The register: publisher, address, licence, credit and limits of each dataset | Licence pages read on 29 December 2026 | By hand |
| `eia_series_map.csv` | About 12,100 EIA series with BARREL's name for each | EIA's own series titles | `tools/build_series_map.py`, then review the changes |
| `definition_changes.json` | 11 dates on which EIA changed what a series holds, and the winter whose weekly exports it calls wrong, with EIA's words. An average that holds such figures carries a note: see [METHODOLOGY.md](METHODOLOGY.md#when-eia-changes-a-definition) | EIA's explanatory notes for the [monthly and annual reports](https://www.eia.gov/petroleum/supply/monthly/pdf/psmnotes.pdf) and for the [weekly report](https://www.eia.gov/petroleum/supply/weekly/pdf/appendixb.pdf), its [method for weekly exports](https://www.eia.gov/petroleum/supply/weekly/pdf/appendixd.pdf), and the notes under two of its tables | By hand, when EIA announces a change |
| `release_calendar.json` | When EIA published each report | See [Release calendar](#release-calendar) | `tools/build_release_calendar.py`, every few months and always in December |
| `refinery_locations.csv` | Position of 130 refineries, with the evidence | See [EIA Refinery Capacity Report](#eia-refinery-capacity-report) | `tools/match_refineries.py`, after each new report |
| `refinery_parents.csv` | Tidy names for 57 refinery owners | EIA's capacity report | By hand |
| `nelson_factors.json` | Factors for the refinery complexity index | See [Refinery complexity](#refinery-complexity) | By hand |
| `padd_weather_weights.json` | The weight of each state in its region's weather, and the correction for forecasts | 2020 Census. BARREL measured the correction | By hand, then refresh the weather |
| `trade_partners.csv` | 226 trading partners: code, trade region and position on the map | Names and most codes from EIA. 146 positions from Natural Earth, 80 set by hand | By hand |
| `logistics.json` | Pipeline systems, tariffs, capacities, route costs and handling costs | See [Transport costs and market hubs](#transport-costs-and-market-hubs) | By hand |
| `market_hubs.json` | 41 pricing and storage hubs, and which public price belongs to each | The same | By hand |
| `refining_process.json` | Yields, loads and limits of refinery units, 25 crudes, rules for outages, and running costs | 65 public pages of EIA, EPA, refining companies and others. See [Refinery yields and costs](#refinery-yields-and-costs) | By hand |
| `gasoline_specs.json`, `gasoline_spec_areas.csv` | 52 gasoline rules, 80 waivers of EPA, 46 answers of states, pipeline grades, and the counties of each rule | See [Gasoline rules](#gasoline-rules) | By hand, at least once a year before summer |
| `events.json` | 42 market events from 2005 to 2026 | See [Market and refinery events](#market-and-refinery-events) | By hand |
| `refinery_events.json` | More than 100 fires, outages, closures, restarts, sales and conversions of refineries, and planned maintenance | The same | By hand |
| `redistribution.json` | Who owns each series, table and file, and whether the public website may show it, with proof | EIA's and other owners' terms | By hand, when a file or series is added |
| `fallback_observations.json` | 106 EIA figures: 90 weekly stock levels and 16 lines of monthly distillate balances | EIA figures collected before BARREL's first download | Fixed. A refresh uses them as a test. They become data only when [nothing can be downloaded](#without-any-download) |

### Release calendar

BARREL needs the time at which each figure became public. Without it, a view of a past date could show a figure too early.

* **Weekly report.** 1,308 weeks from January 2002 to January 2028. EIA's own archive of past reports is closed to automated tools. Most past dates therefore come from the list of EIA's newsletter "This Week in Petroleum", which came out after the weekly report on the same day. The rest come from EIA's schedules and press releases.
* **Monthly report.** 218 months from January 2008 to October 2026, from EIA's notices and schedule. EIA gives the day but not the hour, so BARREL assumes noon.
* **Retail prices.** EIA publishes them on Tuesday. The file holds the 12 weeks from January 2026 to January 2028 in which a holiday moves them to Wednesday.
* **Dates that are missing.** No open page gives a date for 50 past weeks and 8 months. 46 of the weeks end between 31 October 2025 and 23 October 2026. EIA's normal schedule applies there.
* **One date rests on a news report**: the week ending 19 December 2025.

[LIMITATIONS.md](LIMITATIONS.md#how-sure-the-release-times-are) says how certain these times are.

### Refinery complexity

The complexity index compares a refinery's process units with its crude capacity. It is ESTIMATED. The factors are those of 1998, the last that were published openly. They come from an article in the journal *Petroleum Science* 14 (2017), [doi:10.1007/s12182-016-0137-y](https://doi.org/10.1007/s12182-016-0137-y), under the licence CC BY 4.0. That licence requires a credit: its exact words stand under [Facts collected by hand](#facts-collected-by-hand). Two kinds of unit have no published factor and are left out: solvent deasphalting and sulfur recovery. One factor, for hydrotreating, is a choice, and the file explains it.

### Transport costs and market hubs

`logistics.json` and `market_hubs.json` rest on 160 public pages: filed tariffs, EIA, company results, price reporters' public method pages and others. All but one were opened on 29 December 2026. Each source has a link, and either a short quotation or the table or section that was used.

`logistics.json` holds 42 transport systems with 201 filed tariff rates, and 165 routes with a cost. Every cost says what it rests on:

* 38 are copied from a filed tariff and labelled REPORTED.
* 20 are calculated from public figures and labelled DERIVED.
* 107 are BARREL's own estimates, labelled SCENARIO. They include all 88 ship and barge costs, because no public source gives current freight by route. The file gives the reason for each, and you can edit it.

**A second check.** A second reader compared each record with its source on the same day. A record that agreed, or was corrected, carries the mark `verified`. Nine route costs that rest on a source carry none. Seven are Colonial Pipeline's, because its newest tariff refuses automated readers. The other two are crude lines from Platteville, Colorado.

**Who uses the file.** The network model, the marginal barrel, the transport of crude in the refinery margin, the filed tariffs in the arbitrage worksheet, and the notes beside a corridor. [SCENARIO_ASSUMPTIONS.md](SCENARIO_ASSUMPTIONS.md#transport-costs-in-the-network) lists the costs that the network uses.

Many product pipeline capacities come from two EIA studies of 2016 and 2017. [LIMITATIONS.md](LIMITATIONS.md#10-most-transport-costs-are-assumptions) says how far off the estimates can be.

**When to update.** Most pipeline rates change on 1 July. Ship earnings change every quarter. The waiver that lets foreign ships carry cargo between US ports covers cargoes loaded by 14 February 2027.

**Hub prices.** `market_hubs.json` links 19 of its 41 hubs to a public price, but only four have their own: the US Gulf Coast, New York Harbor, Cushing and Los Angeles. The other 15 borrow the price of their wider area or of the nearest market, and the file says which. The remaining 22 hubs have none. Among them are Chicago, Group 3, Greensboro, the Pacific Northwest, Midland, St. James and all hubs abroad.

### Refinery yields and costs

`refining_process.json` feeds the process model and the refinery margin. Most yields of units come from EIA's refinery model for its Annual Energy Outlook, and most loads from EIA's monthly figures. Company reports give the running costs, and Valero's quarterly figure the cost of renewable fuel credits (in `backend/barrel/refining/credit_costs.json`). Each number is marked as published, with its source, or as an assumption, with its reason. A second reader checked the records on 29 December 2026. [SCENARIO_ASSUMPTIONS.md](SCENARIO_ASSUMPTIONS.md#every-setting-of-the-process-model) lists every setting.

### Gasoline rules

`gasoline_specs.json` holds the rules, and `gasoline_spec_areas.csv` has one row for each county that a rule covers, with its first and last day. They come from the Code of Federal Regulations, EPA's pages and waiver letters, state law, and the documents of pipeline companies. A second reader checked every rule and county on 29 December 2026. 33 records could not be confirmed, such as answers of states that nobody could find. BARREL then says "unknown".

### Market and refinery events

`events.json` and `refinery_events.json` hold about 750 dated facts from about 310 public pages: EIA, the Department of Energy, the National Hurricane Center, the Chemical Safety Board, trade press and company statements. Each fact names its source. Each source has a link and a quotation of at most 25 words.

* **First public date.** An event has the latest date by which it was public, so that a past view does not show it too early. 19 refinery events have none. For most of them, the only source is a safety board report that came out years later.
* **Refinery status.** BARREL states the condition of a plant only from a source that is at most 45 days old. On 29 December 2026 that held for five plants. For every other plant the status is "Unknown".

---

## Load your own prices

You can add prices that you have a licence for, such as assessments from a price reporter. They then appear in the table of spot prices under "Yours". The arbitrage worksheet accepts them as origin or destination price, and the marginal barrel as the price at an origin.

**How to do it.** Open the screen "Prices and arbitrage" and press "Import prices". Choose a CSV file, drop it on the text box, or paste the lines. BARREL checks every line at once and saves nothing until you press "Import". The same window lists the series you have stored and lets you remove them.

**The file** needs these four columns, in any order:

```text
date,series,value,unit
2026-12-22,My price,2.0000,$/gal
```

The price in this example is invented.

| Rule | Detail |
|---|---|
| Date | Written as YYYY-MM-DD, from 1970 to today. No future dates: enter a forward price in the arbitrage worksheet instead |
| Series | Your own name, 1 to 60 characters |
| Unit | `$/bbl`, `$/gal` or `c/gal`. One unit for each series |
| Value | A number with a decimal point. A blank value is skipped as missing and never read as zero |
| Size | At most 5 MB, 200,000 lines and 100 series |

* **All or nothing.** If one line is wrong, BARREL saves nothing and lists the problems by line number. It refuses prices above $1,000 a barrel, because they almost always have the wrong unit. It warns about prices at or below zero, and about prices that triple or fall by two thirds from one date to the next.
* **A second import** of the same series adds new days and replaces days that you send again. Tick "Remove the stored prices of these series first" to start afresh.
* **Privacy.** Your prices are stored in `data/user/prices/` on your computer. BARREL never sends them anywhere, and the packed copy of the application leaves them out.
* **In a view of a past date**, BARREL treats each of your prices as known on the day it carries.

**From a script.** Run these three lines in PowerShell while BARREL runs, with your own path. They only check the file. Take out `check_only = $true` to save the prices.

```powershell
$file = [IO.File]::ReadAllText("C:\Data\my_prices.csv")
$body = @{ text = $file; check_only = $true } | ConvertTo-Json
Invoke-RestMethod "http://127.0.0.1:8787/api/prices/import" -Method Post -ContentType "application/json" -Body $body
```

Add `replace = $true` to replace a whole series. `/api/prices/imports` lists your series, and a `DELETE` request to `/api/prices/imports/` followed by the id of a series removes it.

---

## Sources that BARREL does not use

| Source | What it would have given | Why not | Used instead |
|---|---|---|---|
| Paid services, such as price reporters and cargo tracking | Prices at more places, ship movements, stocks in single terminals | BARREL uses free public sources only | EIA's prices and regional figures. [LIMITATIONS.md](LIMITATIONS.md#1-what-public-data-cannot-show) lists the gaps. You can [load prices](#load-your-own-prices) that you pay for |
| FRED, the data service of the Federal Reserve Bank of St. Louis | Prices and interest rates in one place | Its terms bar the use of its content to develop software or train machine learning models. They also bar copies in another database, and commercial use needs consent | EIA and the US Treasury directly |
| EIA's [Petroleum Supply Annual](https://www.eia.gov/petroleum/supply/annual/) | EIA's final figures for each year | The petroleum file holds them already. For 2010 to 2025, the 12 months in the file add up to EIA's figure for the year in 99.9% of 21,687 cases, and stocks at the end of December are always those of the year. To repeat the check, run `python tools/compare_methods.py annual` | The monthly figures of the petroleum file |
| EIA's monthly company-level import files (survey EIA-814) | Each month's crude imports by company, with the refinery that takes them, the country of origin, and the gravity and sulfur of the crude. That would be reported supply for single refineries near the coast. It would not cover crude from the United States | **Not checked yet.** Nobody has opened one of these files for BARREL. The fields named here come from general knowledge of the survey. Before use, somebody must open a file, confirm the fields, and match EIA's site numbers to BARREL's refineries | Imports by country for a whole region, and EIA's gravity and sulfur of the crude run by PADD and refining district. BARREL therefore names no supplier of a single refinery |
| EIA's archive of past weekly and monthly reports | Figures as first published, and exact release dates | EIA's `robots.txt` closes the archive to automated tools | EIA's schedules and notices for the dates. BARREL's own copies from December 2026 |
| EIA's release-day server (`ir.eia.gov`) | The weekly report within minutes | It refused access: "Access Restricted" | The EIA API on release day |
| A list of 242 petroleum ports on the Department of Transportation's map service | Position of ports in the United States, Canada and Mexico | It states no licence, and the terms of its source, the FracTracker Alliance, bar commercial resale. Its records are of 2012 and 2014. The first version of the map used it | Docks and principal ports of the Army Corps of Engineers |
| EIA's live map services | Newer pipelines, terminals and ports | Closed to the public: "Token Required" | Older copies that EIA offers as open files |
| The US government's yearly schedule of economic releases | Official release dates | It lists only one EIA report, on natural gas storage | EIA's own schedules |
| EIA's surveys of fuel sales by state | Sales by state, measured directly | EIA stopped them. The last year is 2020 | EIA's State Energy Data System |
| Copies of EIA map layers on other organisations' pages | Newer map layers | Origin and terms are unclear | EIA's open files |
| Pages that block automated readers, such as company filings at the SEC, pipeline incident data at PHMSA, the International Energy Agency and press release services | More detail on events | BARREL's sources must be open to the tools that read them | Other public pages for the same events |

BARREL takes trade by country from EIA. It reads no trade statistics of the Census Bureau and no OpenStreetMap data.

---

## Settle before commercial use

On 29 December 2026 the register marked 32 of the 35 datasets in use as free to pass on, also for profit, most of them with a credit. The other three are the spot and futures prices (point 1), the Geological Survey's aerial images of Alaska, which carry a licence, and EPA's web pages about gasoline, which EPA offers for non-commercial use. BARREL stores no image and copies no page. It records only the limits and dates of the rules.

1. **Spot and futures prices.** EIA's page [Daily Prices](https://www.eia.gov/todayinenergy/prices.php) says that EIA republishes such prices with permission: spot prices from Refinitiv, futures from CME Group. EIA's [reuse page](https://www.eia.gov/about/copyrights_reuse.php) says that material of private owners needs their written permission. All spot and futures prices in BARREL come from EIA. Get permission, or replace them with prices you have a licence for, before you pass them on. The packed copy that `./package.ps1` makes includes them, and its file `DATA_NOTICE.txt` says so.
   * **EIA's outlook holds some of them too.** The past months of WTI, Brent, propane at Mont Belvieu and Henry Hub are averages of Refinitiv's prices, as the notes under its Table 2 say. The months ahead are EIA's own forecast.
   * **The public website leaves them out.** `data/reference/redistribution.json` has a rule for each series, table and file, with its owner and the page that proves it. `tools/site/public_data.py` makes the public data from that list, and a file without a rule stops it. `tools/site/check_public.py` then searches the finished site for closed series and figures. [METHODOLOGY.md](METHODOLOGY.md#what-the-public-website-shows-instead) says what stands in their place.
2. **Facts from companies, price reporters and the trade press.** The files for transport costs, hubs and events quote these pages briefly and link to them. The terms of the pages are not recorded.
3. **Land cover and offshore platforms.** Both are works of the US government, which are free of copyright in the United States. BARREL found no licence page for either. The register quotes what the download service and the disclaimer say.
4. **Credits.** Show the credits from the tables above. `data/geo/manifest.json` holds those of the map.
5. **Legal review.** No lawyer has read the terms.
