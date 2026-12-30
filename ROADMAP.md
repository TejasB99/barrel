# Roadmap: what a next version would add

BARREL's limits come mostly from its data, not from its methods. It uses free public sources, and these say little about single cargoes, plants, pipelines and freight. So the most useful next steps replace a public stand-in with licensed data.

Nothing on this page exists in BARREL today, and nothing here is promised. The order is a judgement of value for a trading desk that deals in US products.

**How to read it.** *Effort* covers the work on BARREL only, not the purchase of data: small means days, medium means weeks, large means months. Supplier names are examples of who sells such data. Nobody has compared their quality, prices or terms for BARREL.

## The order in short

| | Next step | Needs a licence | Effort | The decision that it changes |
|---|---|---|---|---|
| 1 | [Licensed prices and forward curves](#1-licensed-prices-and-forward-curves) | yes | medium | Is an arbitrage open on the day the cargo arrives? |
| 2 | [Cargo tracking](#2-cargo-tracking) | yes | large | How many barrels reach the East Coast in the next two weeks? |
| 3 | [Refinery outages](#3-refinery-outages) | yes | medium | How much supply is really down, and until when? |
| 4 | [Ship freight and pipeline line space](#4-ship-freight-and-pipeline-line-space) | yes | small | Which route is cheapest today? |
| 5 | [Which refinery imports which crude](#5-which-refinery-imports-which-crude) | no | medium | Which plants suffer when one crude stops? |
| 6 | [A message when something changes](#6-a-message-when-something-changes) | no | small | Do you notice a move at 10:31 or in the evening? |
| 7 | [Forecasts tested on first figures](#7-forecasts-tested-on-first-figures) | no, but time | medium | How far can you trust a forecast in real use? |
| 8 | [A network model for several products and months](#8-a-network-model-for-several-products-and-months) | helps | large | Move diesel or gasoline through a full pipeline, now or next month? |
| 9 | [Refinery margins for more crudes and grades](#9-refinery-margins-for-more-crudes-and-grades) | partly | large | Which crude is worth most to a given plant? |
| 10 | [The other side of the ocean](#10-the-other-side-of-the-ocean) | partly | large | Will a European cargo sail for New York at all? |
| 11 | [Several users](#11-several-users) | no | large | Can a desk rely on the same scenario and the same prices? |

## 1. Licensed prices and forward curves

**Today.** BARREL has 11 daily spot prices from EIA, a few business days late, and no futures after 5 April 2024. The arbitrage worksheet compares prices of the same day. You can load your own prices from a file, or type a forward price.

**What it would add.** Daily assessments for the places that are missing: Chicago, Group 3, RBOB and jet fuel in New York, Gulf Coast crudes, residual fuel oil and renewable fuel credits (RINs). Futures for each delivery month. A feed that arrives by itself after each close.

**What it needs.** A licence from a price reporter such as Argus, OPIS or S&P Global Commodity Insights, and from the exchange, CME Group. The contract must allow use in models and on screens. On our side: one import function for the feed, a table that keeps each curve as it stood on its day, and a screen for curves.

**What it changes.** The worksheet could compare today's price at the origin with the forward price for the day of arrival. In a falling market, a cargo can look profitable on today's prices and lose money when it lands. Fair value could also be tested on more spreads than the one between New York and the Gulf Coast.

## 2. Cargo tracking

**Today.** EIA reports imports by region each week, but demand, exports and movements of a region only by month, about two months late. So a weekly balance of a region has one *implied line*: BARREL works it out from the others. The ships on the map are drawings.

**What it would add.** Cargoes by ship, product, origin, destination and expected arrival, with Jones Act voyages from the Gulf Coast to the East Coast.

**What it needs.** A licence from a tracking service such as Kpler or Vortexa. Ask whether it separates US coastal voyages from imports. The hard part is the matching: product names, ports to regions, and a test against EIA's monthly figures.

**What it changes.** Weekly exports and coastal receipts would come from ships, so the implied line would shrink to pipelines and demand. You would see a gap in arrivals before it shows in stocks.

## 3. Refinery outages

**Today.** The state of a refinery is "unknown", unless a public source of the last 45 days says otherwise. Capacity is that of 1 January. Weekly refinery runs exist for whole regions only.

**What it would add.** Planned and unplanned outages by process unit, with start, expected end and lost volume.

**What it needs.** A licence from an outage service such as IIR Energy. BARREL's process model already works out what a stopped unit costs in gasoline, diesel and jet fuel, so the new work is the matching of plants and units, and a rule for reports that change.

**What it changes.** Today you type an outage into a scenario. With such a feed, the scenario would start from the outages in force. Planned maintenance could also enter the forecast for the next months, which knows nothing about it now.

## 4. Ship freight and pipeline line space

**Today.** BARREL's file of transport costs has 165 routes (30 December 2026). For 38 it holds the tariff that the pipeline filed, and 20 are worked out from public figures. The other 107 are assumptions, among them all 88 ship and barge routes.

**What it would add.** Daily freight for the main tanker routes, rates for Jones Act ships and barges, and the price of line space on Colonial.

**What it needs.** A licence, for example from the Baltic Exchange for foreign tankers. Jones Act rates and line space come from brokers and price reporters. The effort is small: the file has a low, a middle and a high cost for each route, and each has its source.

**What it changes.** The ranking on the screen "Marginal barrel", and the network model's answer to the question where one more barrel is worth most. For a foreign ship from Houston to New York, BARREL's low and high cases lie $2.02 a barrel apart. That gap alone can decide whether a trade pays.

## 5. Which refinery imports which crude

**Today.** For the crude of a single plant BARREL uses the average of its region, corrected for the plant's units. It names no supplier.

**What it would add.** For each month and importing company: country, port of entry, volume, gravity, sulfur and the plant that processes the crude.

**What it needs.** No licence. EIA publishes these files, and [its note on the fields](https://www.eia.gov/petroleum/imports/companylevel/cli_note.php) lists all of them. The work is to match company names and plants to BARREL's list. The files do not cover crude from the United States, and EIA leaves out what it had to estimate.

**What it changes.** If crude from one country stops, you see which plants ran it and what quality they must replace. The estimated yields of coastal plants would rest on their own imports.

## 6. A message when something changes

**Today.** On your own computer a person starts the refresh. Alerts and the watchlist wait until you open BARREL.

**What it would add.** A refresh at release time, followed by a mail or a chat message: how far the report was from the estimate, which alerts are new, and what moved on your watchlist.

**What it needs.** No data and no licence. A timetable on the computer, a place to send to, and a rule that keeps the number of messages low.

**What it changes.** The first minutes after a report. The brief is written already; it would reach you instead of waiting for you.

## 7. Forecasts tested on first figures

**Today.** Every test uses today's revised figures with the original release dates, because EIA closes its archive of past reports to automated tools. In real use a model sees less accurate figures, so its misses may be larger than the test shows. By how much, nobody knows yet.

**What it would add.** Models that learn from, and are tested on, the figures as first published.

**What it needs.** Mostly time. BARREL has stored a copy of each weekly report since 29 December 2026. A first test needs about 100 reports, which is about two years. EIA's permission to read its archive, or a supplier of past editions, would shorten the wait. Surveys of analysts, which news agencies sell, would add a harder rival than the simple rules of today.

**What it changes.** How much weight an estimate deserves before a report. The *ledger*, BARREL's record of estimates written down before each report, answers the same question one week at a time.

## 8. A network model for several products and months

**Today.** The network model finds the cheapest movements for one product in one month. Gasoline, diesel and jet fuel share pipelines, but each is solved alone. Where the capacity of a line is public, the model counts only the room that the other products leave. It does not plan stocks for later months.

**What it would add.** All products in one model, with shared pipeline capacity, several months in a row, and the cost of holding stocks.

**What it needs.** The present solver can do this. The missing part is data: how full each line is, and forward prices for the value of stocks. Without step 1 and step 4, the result would rest on more assumptions than today.

**What it changes.** Whether to ship now or store, and which product should have scarce pipeline space.

## 9. Refinery margins for more crudes and grades

**Today.** The process model knows nine crudes, such as Bakken, Mars and Cold Lake Blend, and mixes of them for each region. Each rests on an open *assay*, the laboratory analysis of a crude. No open assay of WTI Midland was found, so Bakken stands in for all light shale crude. The model uses average yields for each unit, makes one average gasoline, and leaves out the cost of removing sulfur.

**What it would add.** The crudes that a desk trades and the model lacks, above all WTI Midland. Separate gasoline grades with their octane and vapor pressure. The cost of removing sulfur. A search for the best mix of crudes.

**What it needs.** More assays. Some producers publish them, and libraries are sold. The model would become an optimisation, which needs tests against real plants. Only a few owners publish yields.

**What it changes.** The screen "Refineries" already says what a crude is worth to a plant. But sour crude looks too good there, because the cost of removing sulfur is missing. With it, the figure could support a choice between two crudes, and show when a plant should switch from gasoline to diesel.

## 10. The other side of the ocean

**Today.** BARREL knows what the United States imports and exports, and to which countries. It shows no stocks, demand or product prices abroad.

**What it would add.** Stocks in Northwest Europe and Singapore, refinery runs abroad, and product prices at the main foreign hubs.

**What it needs.** Some statistics are public. Most weekly stocks and all price assessments need licences. Each source has its own units and product names, so the effort is large.

**What it changes.** The screen "Marginal barrel" ranks a foreign barrel only after you type its price, or accept a hypothetical one. With real prices it could say whether a cargo would sail for New York or go elsewhere.

## 11. Several users

**Today.** BARREL serves one person on one computer and has no login.

**What it would add.** Sign-on, roles, shared scenarios and watchlists, a record of who changed what, and a rule for who may see which licensed source.

**What it needs.** A server and people to run it. [ARCHITECTURE.md](ARCHITECTURE.md#what-would-change-at-a-trading-house) lists what would change.

**What it changes.** Two people who discuss a scenario look at the same one. Licensed data make this step necessary, because most contracts limit who may see them.

## Which public stand-in each licence would replace

| Figure | What BARREL uses today | What would replace it |
|---|---|---|
| Weekly demand and exports of a region | One implied line, worked out from the others | Cargo tracking (2) for the exports. Sales of fuel terminals, from a data supplier, for the demand |
| Price at the time of arrival | Your own entry, or today's spot price | Forward curves (1) |
| Daily prices in the Midwest, and of jet fuel and RBOB in New York | Nothing. The screens say so | Price assessments (1) |
| Cost of renewable fuel credits | In refinery margins, the average of the last quarter that one refiner has published. On imports, a round example | Price assessments (1) |
| Prices of fuel oil, naphtha and other products without a public price | A share of another price, with a wide range | Price assessments (1) |
| Ship and barge freight | Assumptions, each with its reason | Freight assessments and broker rates (4) |
| Price of pipeline space | Left out | Price reporters and brokers (4) |
| Demand by state | EIA's yearly figures, 13 to 18 months after the year ends | Sales of fuel terminals, from a data supplier |
| State of a refinery | "Unknown", or a public report of the last 45 days | Outage service (3) |
| What one pipeline carries, what one terminal holds | Left out | Flow sensors and satellite pictures of tanks, sold by specialised firms |
| Complexity of a refinery | An index with factors of 1998, the last that were open | The newer factors, which are sold |
| Pipeline routes | EIA's map of January 2020 | A commercial map of pipelines |
| Expectation of the market before a report | Nothing | Surveys of analysts (7) |

[LIMITATIONS.md](LIMITATIONS.md) says how large the effect of each stand-in is today.

## What would not help

* **A more complex forecast model on the same data.** Boosted trees, random forests and several statistical models were tried. The gain over simple rules stays modest. [MODEL_VALIDATION.md](MODEL_VALIDATION.md) has the results.
* **A model that promises to predict prices.** On public data, none of the fair-value models beat "no change".
* **A chat model that writes the answers.** The assistant answers from fixed tools, so each figure has a source. A language model may choose the tool, but not write the figures.
