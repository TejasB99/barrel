# How BARREL calculates what it shows

BARREL is an application for the physical oil market of the United States. It turns public data into balances, inventory comparisons, market signals, price spreads and forecasts, and answers "what if" questions. Its main source is the US Energy Information Administration (EIA).

This document defines each result so that you can repeat it. Each section stands alone. It gives the question, the inputs, the formula, the reasons for the choices, and what the result does not say.

Four points hold for everything:

* **Every figure says what it is:** reported, derived (calculated from reported figures), estimated, forecast, scenario or unavailable.
* **A missing figure stays missing.** The few exceptions are in [section 1](#1-rules-that-hold-everywhere).
* **A view of the past hides what was not yet public.** It shows today's revised figures, because EIA's first versions are not available to automated tools.
* **A weekly forecast uses a model only where the model beat simple rules.** Otherwise it uses the best simple rule and says so.

| If you want to check | Read |
|---|---|
| whether the barrels add up | Sections [3](#3-the-balance) and [4](#4-monthly-against-weekly-balances) |
| what "tight" means | Sections [7](#7-seasonal-comparison) and [9](#9-tightness-score) |
| what an arbitrage margin includes | Section [15](#15-arbitrage-and-freight) |
| how a forecast is made, and when a model is not used | Sections [17](#17-weekly-forecasts) and [19](#19-nowcast-and-its-ledger) |
| what a scenario does with a lost barrel | Sections [25](#25-scenarios) and [22](#22-refinery-process-model) |
| what a shadow price means | Section [27](#27-network-the-cheapest-way-to-supply-five-regions) |
| how the tests keep out later knowledge | Sections [1](#1-rules-that-hold-everywhere), [16](#16-fair-value-of-the-new-york-to-gulf-coast-ulsd-spread) and [17](#17-weekly-forecasts) |
| what BARREL cannot know | Section [35](#35-limits-to-keep-in-mind) |

Related questions have their own documents:

| Question | Document |
|---|---|
| How good are the models, and compared with what? | [MODEL_VALIDATION.md](MODEL_VALIDATION.md) |
| Which assumptions stand behind a scenario, and what if they are wrong? | [SCENARIO_ASSUMPTIONS.md](SCENARIO_ASSUMPTIONS.md) |
| How large are the known errors and gaps? | [LIMITATIONS.md](LIMITATIONS.md) |
| Where do the figures come from? | [DATA_SOURCES.md](DATA_SOURCES.md) |
| What exists for each product and region, and where are the gaps? | [DATA_COVERAGE.md](DATA_COVERAGE.md) |
| What does each table, column and code mean? | [DATA_DICTIONARY.md](DATA_DICTIONARY.md) |
| How do the parts of the program work together? | [ARCHITECTURE.md](ARCHITECTURE.md) |

File names such as `analytics/balances.py` are relative to `backend/barrel/`. The worked examples use the data of 29 and 30 December 2026. The latest week in it ends on 18 December 2026, and the latest month is September 2026. EIA may revise these figures later.

## Contents

**Foundations**

1. [Rules that hold everywhere](#1-rules-that-hold-everywhere)
2. [Units and conversions](#2-units-and-conversions)

**Supply, demand and stocks**

3. [The balance](#3-the-balance)
4. [Monthly against weekly balances](#4-monthly-against-weekly-balances)
5. [Days of supply](#5-days-of-supply)
6. [Regions and net domestic receipts](#6-regions-and-net-domestic-receipts)
7. [Seasonal comparison](#7-seasonal-comparison)
8. [Stock changes and what explains them](#8-stock-changes-and-what-explains-them)

**Market signals**

9. [Tightness score](#9-tightness-score)
10. [Alerts on unusual figures](#10-alerts-on-unusual-figures)
11. [Market regimes](#11-market-regimes)
12. [Historical analogs](#12-historical-analogs)

**Movements and prices**

13. [Regional flows](#13-regional-flows)
14. [Prices, spreads and cracks](#14-prices-spreads-and-cracks)
15. [Arbitrage and freight](#15-arbitrage-and-freight)
16. [Fair value of the New York to Gulf Coast ULSD spread](#16-fair-value-of-the-new-york-to-gulf-coast-ulsd-spread)

**Forecasts and weather**

17. [Weekly forecasts](#17-weekly-forecasts)
18. [Forward balance](#18-forward-balance)
19. [Nowcast and its ledger](#19-nowcast-and-its-ledger)
20. [Model monitoring](#20-model-monitoring)
21. [Weather](#21-weather)

**Refining and rules**

22. [Refinery process model](#22-refinery-process-model)
23. [Refinery margin](#23-refinery-margin)
24. [Gasoline specifications](#24-gasoline-specifications)

**What if**

25. [Scenarios](#25-scenarios)
26. [Reverse stress tests](#26-reverse-stress-tests)
27. [Network: the cheapest way to supply five regions](#27-network-the-cheapest-way-to-supply-five-regions)
28. [Marginal barrel](#28-marginal-barrel)

**Looking back, and reading the result**

29. [Historical replay](#29-historical-replay)
30. [Market autopsy](#30-market-autopsy)
31. [Morning brief](#31-morning-brief)
32. [The map](#32-the-map)
33. [Research assistant](#33-research-assistant)

**Reference**

34. [Where to find the code and its tests](#34-where-to-find-the-code-and-its-tests)
35. [Limits to keep in mind](#35-limits-to-keep-in-mind)

---

## 1. Rules that hold everywhere

### Words used in this document

| Word | Meaning |
|---|---|
| PADD | Petroleum Administration for Defense District, one of the five regions in which EIA reports. [Section 6](#6-regions-and-net-domestic-receipts) lists them. |
| kb, kb/d, MMbbl | Thousand barrels, thousand barrels a day, million barrels |
| ULSD | Ultra-low sulfur diesel |
| SPR | Strategic Petroleum Reserve, the government's crude stocks |
| Build, draw | A rise in stocks, a fall in stocks |
| Revision | A change that EIA makes later to a figure it has already published |
| Point in time | What was public at a moment you choose |
| Origin week | The last week covered by the newest weekly report when a forecast is made |
| Horizon | The number of weeks between the origin week and the week that is forecast |
| Walk-forward | A test that moves through history. At each step, a model learns only from what was public before that step. |
| MAE | Mean absolute error, the average size of a miss |

### Every figure has a data class

| Class | Meaning | Example |
|---|---|---|
| REPORTED | One series, as EIA publishes it. Prices that you import carry this class too. | Distillate stocks on the East Coast |
| DERIVED | Fixed arithmetic on reported figures | Total gasoline imports, the sum of two series |
| ESTIMATED | The result of a model or a proxy | Days of cover for a region |
| FORECAST | A statement about a future period from a documented model | Stocks four weeks ahead |
| SCENARIO | An assumption you control, or a result that depends on one | The margin of an arbitrage, the stocks after an outage ([section 25](#25-scenarios)) |
| UNAVAILABLE | Not reliably available from public sources | What a shipper paid for transport |

A figure from EIA is REPORTED only if it is exactly one published series with a plus sign. The sum of two series is DERIVED.

### Every figure from EIA can be traced

For any figure in a balance, BARREL returns the source series, the published value, the conversion and the release date. If EIA has changed a weekly figure since BARREL first saw it, the earlier values stand beside it. For example, open this address while BARREL runs:

```text
http://127.0.0.1:8787/api/lineage?ref=balance:M.DISTILLATE.P1.net_receipts@2026-09-30
```

The answer names EIA's series `PET.MDINRP11.M` and its published value, 20,509 thousand barrels. Divided by the 30 days of September, that is 683.6 kb/d. It was released on 30 November 2026 at noon Eastern time.

### A missing figure stays missing

BARREL does not replace a missing figure with zero or with its neighbour. A few calculations need a rule for gaps, and each section explains its own:

* A country that EIA does not list had no trade that month, if the listed countries add up to EIA's total ([section 13](#13-regional-flows)).
* In an average of regional flows, a month that EIA left blank counts as nothing moved ([section 13](#13-regional-flows)).
* An explained stock change counts only what is known. It marks a line that is missing in one of the two periods as incomplete ([section 8](#8-stock-changes-and-what-explains-them)).
* The forward balance treats a month that EIA left blank as zero, because EIA's own balance closes without it ([section 18](#18-forward-balance)).
* Models need a rule for a missing input. In the weekly forecasts, regressions treat it as average and decision trees learn what to do with it. Analogs treat it as average. Fair value gives no estimate for a week with a missing input.

### A view of the past shows only what was public then

Each observation has a release time. If you choose an earlier date, BARREL hides everything released after it. On screen, this is the control "As of". In the API, it is the parameter `as_of`. The replay moves through such views week by week ([section 29](#29-historical-replay)). A date without a time means 23:59 Eastern time.

The figures themselves are today's figures. EIA's past versions are not available to automated tools. So a view of the past cannot show what a number looked like before EIA revised it.

BARREL saves its own copy of the last 70 weeks with every new data file from EIA. The first copy dates from 29 December 2026. The API path `/api/data/revisions` lists what EIA changed between the two newest copies. The ledger of estimates uses the copies to find the figure that EIA published first ([section 19](#19-nowcast-and-its-ledger)).

A few lists, such as the refinery list, exist in one edition only. [LIMITATIONS.md](LIMITATIONS.md#2-delays-and-revisions) names them.

| Data | Counted as public |
|---|---|
| Weekly Petroleum Status Report. The week ends on a Friday. | The next Wednesday, 10:30 a.m. Eastern |
| The same, with a federal holiday on Monday, Tuesday or Wednesday | Thursday, noon. Friday, noon, if Christmas or New Year's Day falls on the Tuesday or Wednesday. |
| Petroleum Supply Monthly | The last business day of the second month after the data month, noon |
| Daily spot prices | The third business day after the price, 1 p.m. This is BARREL's assumption, because prices reach EIA's site a few business days late. |
| Observed weather | Two days later ([section 21](#21-weather)) |

Dates from EIA's own pages replace these rules. BARREL marks every release time with how it is known, for example "date and time from EIA" or "by EIA's usual schedule". [LIMITATIONS.md](LIMITATIONS.md#how-sure-the-release-times-are) counts the cases.

### A year has 52 fixed positions

Seasonal comparisons need the same week in every year. Calendar week numbers jump at year ends and sometimes create a week 53. BARREL uses the day of the year instead:

```text
position = min( (day of year - 1) // 7 + 1, 52 )        29 February is not counted
```

Position 52 covers days 358 to 365. If two weeks of one year share a position, their mean stands for it. Only the chart of that year itself ends with its last report.

### Settings come from early years, tests from later years

| Model | Years used to choose settings | Test years |
|---|---|---|
| Weekly forecasts, forward balance, nowcast | 2015 to 2021 | From January 2022 |
| Fair value | June 2014 to December 2019 | From January 2020 |

Forecasts have to beat simple rules such as "no change". Where they do not, BARREL shows the simple rule instead of the model. Fair value has no such switch. It describes a relationship, and BARREL always shows it beside four simple estimates.

Sections 16 to 19 say where a test result had been seen before the final test. Such a test is weaker evidence. [MODEL_VALIDATION.md](MODEL_VALIDATION.md#what-was-already-known-about-the-test-years) lists the cases.

---

## 2. Units and conversions

`core/units.py` holds one definition for each conversion.

| Quantity | Unit | Conversion |
|---|---|---|
| Monthly flow | kb/d | EIA's thousand barrels for the month, divided by the actual days of that month (28 to 31) |
| Weekly flow | kb/d | As published |
| Stocks | MMbbl | Thousand barrels divided by 1,000 |
| Volume from a rate | MMbbl | kb/d × days ÷ 1,000. For example, 100 kb/d for 14 days is 1.4 MMbbl. |
| Price | `$/bbl` | One barrel is 42 US gallons. So 1 `$/gal` is 42 `$/bbl`, and 1 `c/gal` is 0.42 `$/bbl`. |
| Refinery utilization | % | EIA's figure: gross inputs divided by operable capacity |

BARREL stores EIA's published value beside the converted one, so you can trace every figure back.

If EIA drops a series or changes its unit, the refresh leaves that series out and names it. In two cases the refresh is rejected instead, and the old data stays in use:

* The balances, the forecasts or the map need the series, and EIA was still adding to it.
* More than 2% of the series are affected. Imports and exports by country are counted on their own, so one lost country only brings a warning.

---

## 3. The balance

**Question.** Where did the barrels come from, where did they go, and does the account close?

**Inputs.** EIA's Petroleum Supply Monthly and Weekly Petroleum Status Report. Code: `analytics/balances.py`.

### The identity

Every flow is in kb/d. A positive net stock change is a build.

```text
  field production + refinery and blender net production + ethanol blended
+ biofuels plant net production + imports + net domestic receipts
+ supply adjustment + transfers to crude oil supply
- refinery and blender net inputs - exports - product supplied
= net stock change
```

No balance uses every line. Total petroleum uses all of them except ethanol blended. The other products use these lines in a monthly balance:

| Product | Supply lines | Disposition lines |
|---|---|---|
| Crude oil | Field production, imports, net receipts, adjustment, transfers | Refinery inputs, exports, product supplied |
| Total motor gasoline | Gasoline output without ethanol, ethanol blended, biofuels plants, imports, net receipts, adjustment | Exports, product supplied |
| Distillate, jet fuel, residual fuel oil, finished gasoline, and single grades such as ULSD | Refinery and blender net production, biofuels plants, imports, net receipts, adjustment | Exports, product supplied |
| Gasoline blending components, ethanol, biodiesel, renewable diesel, other biofuels | Biofuels plants, imports, net receipts, adjustment | Refinery and blender net inputs, exports, product supplied |
| RBOB and CBOB, the main blending components, for reformulated and conventional gasoline | Imports, net receipts, adjustment less exports (implied) | Refinery and blender net inputs |

Distillate is diesel and heating oil of every sulfur grade. ULSD is part of it, so never add the two.

### What the lines mean

* **Product supplied (implied demand)** is what EIA has left when it has counted every other line. It approximates demand. Nobody measures it directly.
* **Supply adjustment** is EIA's correction for known measurement gaps. It is not an observed barrel. Crude oil has no product supplied, so there the adjustment closes the account. Until December 2008 the adjustment of ethanol also holds the output of ethanol plants. EIA gave that output its own line in January 2009.
* **Transfers to crude oil supply** are unfinished oils and gas liquids blended into crude. EIA reports them separately from 2022.
* **Net domestic receipts** are receipts from other PADDs minus shipments to them. The balance also shows both parts, for information. They do not count again in total supply.
* **Refinery and blender net production** can be negative, when more of a product is reprocessed than made.

### The residual tests the arithmetic, not the measurement

```text
residual = total supply - total disposition - net stock change
```

In a monthly balance, the net stock change is EIA's published figure, not ending stocks minus beginning stocks. A small residual shows that BARREL holds every line, with the right sign and unit.

It does not show that EIA measured well. EIA works out product supplied from the other lines, or for crude oil the adjustment. So an error in any line ends up there and not in the residual.

EIA rounds every line to a whole thousand barrels, so small residuals are normal. BARREL accepts up to 10 thousand barrels over the period. If the residual is larger and a line is missing, BARREL marks it as incomplete.

Some weekly balances lack a line, and so does every balance of RBOB and CBOB. BARREL then solves for it, and the balance closes by construction. That proves nothing, so BARREL shows no residual there and says why ([section 4](#4-monthly-against-weekly-balances)).

A separate test works out 90 balances a second time, straight from EIA's bulk file and without BARREL's own calculation (`backend/tests/test_balances_raw.py`). Every line must match the balance on screen: since January 2005 by month, and over ten years by week.

### Example: distillate, East Coast, September 2026

```text
Beginning stocks                               20.885 MMbbl
  Refinery and blender net production             269.3 kb/d
  Biofuels plant net production                     0.0
  Imports                                          97.6
  Net domestic receipts                           683.6      776.8 received, 93.2 shipped
  Supply adjustment                        not reported
Total supply                                    1,050.5
  Exports                                           2.9
  Product supplied (implied demand)             1,025.9
Total disposition                               1,028.8
Net stock change, as EIA reports it                21.7
Reconciliation residual                           -0.03      1 thousand barrels over the month
Ending stocks                                  21.537 MMbbl
```

The residual comes from unrounded lines, so you cannot see it in the rounded ones above. The stocks agree too: 21.73 kb/d over 30 days is 0.652 MMbbl, and 20.885 + 0.652 = 21.537.

### Total gasoline is one consolidated balance

EIA reports finished gasoline and blending components separately. Most components are later blended into finished gasoline. Adding the two productions would count those barrels twice. BARREL nets them:

```text
gasoline output without ethanol
    = finished gasoline production - blending component inputs - ethanol inputs
ethanol blended      = ethanol inputs at refiners and blenders
every other line     = finished gasoline + blending components
```

Ethanol has its own line because it adds volume to the gasoline pool without being refined from crude.

Which gasoline a place may take on a day is another question: [section 24](#24-gasoline-specifications) answers it.

You can open the output line to see who made the finished gasoline: refineries or blenders. EIA reports the two apart since January 2005 by month and June 2010 by week.

For the East Coast in September 2026, in kb/d:

```text
430.0 output without ethanol + 323.6 ethanol blended + 375.1 imports + 1,934.7 net receipts
- 30.8 adjustment - 6.1 exports - 2,992.0 product supplied = 34.5 net stock change
```

You can open the first line to see its parts. Refineries made 54.7 and blenders 3,106.7 of finished gasoline. They used 2,407.8 of blending components and 323.6 of ethanol to do so.

### What it does not say

* A balance shows which lines moved. It does not show why.
* EIA's movements between PADDs leave out trucks, and for petroleum products also rail. A barrel that leaves a PADD that way counts as demand in the PADD it left.

---

## 4. Monthly against weekly balances

**Question.** What can the weekly report say, and what has to wait for the monthly one?

The monthly balance is complete for the United States and for every PADD. It arrives about two months late. The weekly balance is quick, but EIA draws it from a sample of companies and leaves lines out. It publishes weekly demand and exports for the United States only, and no weekly movements between PADDs. Where a line is missing, BARREL solves for it and calls it implied.

| Weekly balance | Lines that EIA publishes, besides stocks | What closes it |
|---|---|---|
| US distillate, jet fuel, residual fuel oil | Production, imports, exports, product supplied | Nothing is missing. BARREL shows the residual. |
| US total gasoline | Production, ethanol blended, imports, exports, and for finished gasoline the adjustment and product supplied | Component adjustment (implied) |
| US crude oil | Field production, imports, refinery inputs, exports | Adjustment and transfers (implied) |
| US ethanol | Production, imports, inputs, and exports since May 2023 | Adjustment and other use (implied) |
| US ULSD, and finished products and ethanol in a PADD | Production and imports. For gasoline also ethanol blended, for ethanol also inputs. | Implied net outflow |
| Crude oil in a PADD | Commercial imports, refinery inputs | Implied receipts and field production |
| Gasoline blending components, RBOB and CBOB | Imports, refinery and blender net inputs | US: adjustment less exports (implied). PADD: implied net receipts and adjustment, also less exports. |

The implied lines follow from the identity:

```text
PADD product:  implied net outflow = production + imports - net stock change
                                   = demand + exports - net domestic receipts
                                     - EIA's adjustment - biofuels plant production

PADD crude:    implied receipts and field production
                                   = refinery inputs + net stock change - commercial imports

US crude:      adjustment and transfers (implied)
                                   = refinery inputs + exports + net stock change
                                     - field production - imports
```

Blending components, RBOB and CBOB in a PADD follow the rule for crude oil.

Three implied lines hold more than their names say:

* **Crude oil in a PADD.** The line is net of exports. It also holds EIA's adjustment, transfers and, on the Gulf Coast, oil released from the SPR.
* **US gasoline before June 2010.** The line also holds EIA's adjustment for finished gasoline, and it is net of exports. Since then EIA publishes both every week, so each has its own line. In the week ending 18 December 2026 the adjustment was +180 kb/d, and the implied line was −93 kb/d.
* **US ethanol.** Before 26 May 2023 the line also holds exports, because EIA published none by week.

**Example.** East Coast distillate, week ending 18 December 2026. Stocks rose from 26.308 to 27.488 MMbbl, which is 168.6 kb/d. Production of 277 kb/d and imports of 82 kb/d make 359 kb/d of supply. So the implied net outflow is 359 − 168.6 = 190.4 kb/d. It is far below East Coast demand, because receipts from the Gulf Coast are already taken off.

Other differences between the two:

| | Monthly | Weekly |
|---|---|---|
| Net stock change | EIA's published figure | (ending − beginning stocks) × 1,000 ÷ 7 |
| Crude stocks in the balance | With the SPR | US: with the SPR. PADD: commercial stocks only. |
| Demand for gasoline | Finished gasoline plus blending components | Finished gasoline |

Beginning stocks are the ending stocks of the period before. If that period is missing, beginning stocks stay empty.

**What it does not say.** The two reports often differ for the same month. [LIMITATIONS.md](LIMITATIONS.md#the-weekly-report-often-differs-from-the-monthly-report) gives the size of the gap for the main lines.

---

## 5. Days of supply

**Question.** How long would stocks last if nothing came in?

The answer depends on what counts as leaving. So BARREL shows two measures:

```text
days of supply             = ending stocks (MMbbl) × 1,000 ÷ use in the region (kb/d)
days of cover, all outflow = ending stocks (MMbbl) × 1,000 ÷ everything that leaves (kb/d)
```

| | Days of supply | Days of cover, all outflow |
|---|---|---|
| What leaves | Product supplied. For crude oil and ethanol it is refinery and blender net inputs, because refiners and blenders use them up. | Use in the region, exports, and shipments to other PADDs |
| Monthly figures | United States and each PADD | The same |
| Weekly figures | United States, except ULSD. In a PADD only crude oil and ethanol, because EIA publishes no weekly demand there. | Gasoline, distillate, ULSD, jet fuel and residual fuel oil. Crude oil for the United States only. |

* **Weekly figures** divide by the average of the last four weeks. EIA defines its own days of supply in this way.
* **Crude stocks** are commercial stocks, without the SPR.
* **The weekly cover of a PADD is ESTIMATED.** It needs receipts from other PADDs, which EIA publishes only by month ([section 9](#9-tightness-score)).
* **Gasoline blending components, RBOB and CBOB have neither measure.** EIA publishes what blenders use less what refineries make, never use alone. Total gasoline has both measures.
* **The cover of total petroleum** leaves out refinery inputs, because that oil comes back as products.

**Example.** In September 2026, Gulf Coast distillate had 53.1 days of supply: 43.6 MMbbl at a local demand of 822 kb/d. It had only 14.4 days of cover, because another 1,398 kb/d went abroad and 815 kb/d to other PADDs.

US crude oil had 25.1 days of supply in that month (421.5 MMbbl at 16,788 kb/d). It had 24.4 days in the week ending 18 December 2026 (423.3 MMbbl at 17,375 kb/d, the average of four weeks).

**What it does not say.** Neither measure is a forecast, because barrels keep coming in. Days of supply alone makes a region that ships much of its output look better covered than it is.

---

## 6. Regions and net domestic receipts

**Question.** What does each region take from the others?

| Code | Region | Balance |
|---|---|---|
| US | United States | Monthly and weekly |
| P1 | East Coast (PADD 1) | Monthly, and weekly with one implied line |
| P1A, P1B, P1C | New England, Central Atlantic, Lower Atlantic: the three parts of the East Coast | None. EIA publishes inventories, prices, and monthly receipts by tanker and barge from the Gulf Coast. |
| P2 | Midwest (PADD 2) | As P1 |
| P3 | Gulf Coast (PADD 3) | As P1 |
| P4 | Rocky Mountain (PADD 4) | As P1 |
| P5 | West Coast (PADD 5) | As P1 |
| CUSHING | Cushing, Oklahoma | None. EIA publishes only crude inventories. |
| States | Each state, with Alaska and Hawaii | None. EIA publishes month-end stocks of distillate, gasoline and residual fuel oil at refineries, terminals and gas plants. Oil in pipelines is left out, so the states add up to less than a region's stocks. Gasoline starts in January 2005, when EIA began to list blending components by state. |

```text
net domestic receipts of a PADD = receipts from other PADDs - shipments to other PADDs
```

Receipts and shipments cover pipelines, tankers and barges, and for crude oil and biofuels also rail. Over the five PADDs they cancel out, so the national balance has no such line.

You can open receipts, shipments and net receipts and see the movements behind them, region by region. If they miss the published figure by more than 1 kb/d in a month on screen, the difference appears as "Not itemised by EIA". In 2009 it held nearly all net receipts of ethanol, because EIA itemised rail movements only from January 2010. Imports and exports open into the six countries that moved most in the 12 months to the date on screen.

Each data refresh runs these tests on the main products. Their results are in [DATA_COVERAGE.md](DATA_COVERAGE.md).

| Test | Passes if |
|---|---|
| Monthly balances close | At least 95% of the balances since 2010 close within 10 thousand barrels |
| Net receipts cancel | In 99% of the months since 2010, the five PADDs sum to zero within 10 thousand barrels |
| Regional stocks add up | In 99% of all weeks and months, the PADDs sum to the US figure within 10 thousand barrels |
| Stocks follow the flows | In at least 93% of the months since 2010, closing stocks equal opening stocks plus the reported change, within 10 thousand barrels |

If one of these tests fails, the refresh is rejected and the old data stays in use.

---

## 7. Seasonal comparison

**Question.** Is this figure high or low for the time of year?

**Inputs.** Any weekly or monthly series. Code: `analytics/seasonality.py`.

BARREL makes two comparisons on purpose.

| Comparison | Built from | Used for |
|---|---|---|
| Five-year average and range | The same week in each of the five years before | The convention traders know |
| Percentile and z-scores | The same weeks, plus two weeks on either side: up to 25 values | Ranking. Five values are too few to rank against. |

Monthly series use the same month in five years for both. Every value in the history of a week is at least 50 weeks older than that week.

```text
deviation       = value - average                          also shown in percent of the average
percentile      = 100 × (values below + ½ × values equal) ÷ number of values
z-score         = (value - mean) ÷ standard deviation      sample standard deviation, n - 1
robust z-score  = (value - median) ÷ (1.4826 × MAD)
MAD             = median of | each value - median |
```

Two values are equal if they agree to nine decimals. Otherwise the order in which a figure was added up could decide its rank.

The robust z-score uses the median and the median absolute deviation (MAD). One freak week in the history hardly moves them. For a normal distribution, 1.4826 × MAD equals the standard deviation.

### Example: East Coast distillate stocks, 18 December 2026

The value is 27.488 MMbbl. The week has position 51.

| Same position | 17 Dec 2021 | 23 Dec 2022 | 22 Dec 2023 | 20 Dec 2024 | 19 Dec 2025 | Average |
|---|---|---|---|---|---|---|
| MMbbl | 42.745 | 34.086 | 30.204 | 34.295 | 28.478 | 33.962 |

* Deviation: 27.488 − 33.962 = −6.474 MMbbl, or −19.1%. The value is below the five-year range.
* Percentile: 1 of the 25 pooled values is lower, so 100 × 1 ÷ 25 = 4.
* Robust z-score: the pooled median is 34.086 and the MAD is 2.999. So (27.488 − 34.086) ÷ (1.4826 × 2.999) = −1.48.

### Choices

* **Five years** by default. You can choose 3 to 15. At least 60% of the years, and never fewer than three, must have data. That means three of five years, or six of ten. Tables and charts follow the same rule.
* **The pandemic counts as history** unless you leave it out. The option removes 13 March 2020 to 30 June 2021 from what counts as normal. It never hides what was reported. For 2026 it affects only the first half of 2021, because the five years are 2021 to 2025.
* **Crude is judged on commercial stocks.** The SPR moves by policy, so it says little about the market.
* **A streak** counts builds (positive) or draws (negative) in a row up to the latest period.

The seasonal chart shows the average and range of the chosen years, and the range of ten years. Both cover the whole year, including weeks still to come, and use only years before the one shown.

### When EIA changes a definition

EIA sometimes changes what a series holds and does not carry the change back through all the years. An average that reaches back across such a date mixes figures that do not compare. BARREL keeps the dates in `data/reference/definition_changes.json`, each with EIA's own words and the address of the page. The balance marks an average that is affected, and the note beside it says what changed. The history chart marks the date. The old figures stay as EIA published them. Code: `analytics/definitions.py`.

| From | Series | What changed |
|---|---|---|
| January 2005 | Monthly stocks of crude oil, and total stocks | Oil held where it is produced (lease stocks) is left out |
| January 2009 | Adjustment of ethanol | The output of ethanol plants has a line of its own |
| January 2011 | Adjustment of biodiesel | The output of biodiesel plants has a line of its own |
| January 2011 | Monthly adjustment and demand of distillate and ULSD | Biodiesel that was blended into diesel without a report is added |
| Week ending 26 August 2016 | Weekly exports and weekly demand, United States | Exports come from customs records. Until then EIA used a model of the monthly figures |
| January 2020 | Monthly stocks of residual fuel oil | What pipelines hold is left out |
| January 2021 | Monthly adjustment and demand of distillate and ULSD | The unreported biodiesel is no longer added |
| January 2021 | Demand for biodiesel, renewable diesel and other biofuels | EIA shows it. Until then it set demand to zero |
| January 2021 | Total stocks | Natural gas liquids that large storage operators hold for end users are included |
| January 2022 | Adjustment of crude oil, and of all oil | Transfers to crude oil supply have a line of their own |
| Week ending 26 May 2023 | Weekly exports of gasoline | Blending components are included |

On 29 December 2026 two of these still touch a five-year average: the adjustment of crude oil, up to the figures for December 2026, and weekly gasoline exports, up to May 2028.

**Weeks that EIA calls wrong.** A processing error made EIA's weekly exports too low from November 2021 to February 2022, and its weekly demand too high ([notes of the weekly report](https://www.eia.gov/petroleum/supply/weekly/pdf/appendixb.pdf), note 6). EIA has not corrected these weeks and advises caution when you compare years. In BARREL's data, total weekly exports in those months are 1.0 to 2.0 million barrels a day below EIA's own monthly figures. A five-year average holds these weeks each winter up to February 2027. It carries the same mark and a note.

### What it does not say

"Normal" means the last five years. If stocks have fallen for years, normal has fallen with them. [Section 8](#8-stock-changes-and-what-explains-them) shows how far.

---

## 8. Stock changes and what explains them

**Question.** How fast are stocks moving, is that normal, and which lines explain it?

### Reading an inventory

Code: `analytics/inventory.py`. The table gives the weekly definitions. Monthly series use one month instead of four weeks, and three months instead of 13 weeks.

| Measure | Definition |
|---|---|
| Change | Stocks minus stocks one week earlier. Empty if the week before is missing. |
| Normal change | Average change at the same position in the five years before |
| Pace | Sum of the last four changes × 1,000 ÷ 28, in kb/d |
| Cumulative deviation | Sum of (change − normal change) over 13 weeks |
| Typical miss of the seasonal pattern | Average size of the four-week sum of (change − normal change), over the last 260 weeks |
| Rank of the latest change | Percentile among the changes of all earlier years, two weeks either side. Needs 25 values. |
| How far normal has moved | Average level of the last five full years against the five before them, in percent. If you leave out the pandemic, it is left out here too, and each week is averaged over its five years first. |
| Last time this low (or high) | The most recent earlier year with lower stocks at this time of year, or higher if stocks are above average |
| When stocks would meet the five-year low | The first of the next 26 weeks in which level + pace × time is at or below the five-year low for that week |

The last measure is arithmetic. It extends the recent pace in a straight line and is not a forecast.

**Example.** East Coast distillate, 18 December 2026:

* Stocks rose 1.180 MMbbl in a week in which they normally fall 0.370. That ranks at the 77th percentile of comparable weeks in 36 years.
* Over four weeks they rose 3.270 MMbbl, against a normal 2.772. The pace is 116.8 kb/d.
* Over 13 weeks they rose 5.314 MMbbl, against a normal 1.457. The cumulative deviation is +3.857.
* Stocks are still below the five-year low for the week (28.478). No year since 1990 had less at this time of year.
* Normal itself has moved. Stocks averaged 32.3 MMbbl from 2021 to 2025 and 50.4 from 2016 to 2020, which is 36% less.

A table also lists the same week in the last 20 years, with what stocks did over the next four and eight weeks.

### From beginning to ending stocks

A bar chart turns each line into a volume. A gap of 0.0005 MMbbl or more appears as "Rounding and residual".

```text
step of a line (MMbbl) = sign × rate (kb/d) × days in the period ÷ 1,000
```

### Why the change differs from another period

You can compare with the period before, the same period a year earlier, or the five-year average for the time of year.

```text
contribution of a line = sign × (rate now - rate in the reference)
unexplained            = difference in net stock change - sum of the contributions
```

BARREL compares daily rates, not volumes, so months of different length are comparable.

The five-year average uses the same years for every line, and at least three. Otherwise a line with a short history would seem to explain a change that is not there. For crude oil the average starts in 2022, when EIA first reported transfers. If years are left out, BARREL names the years it used.

**Example.** In September 2026, East Coast distillate stocks built by 21.7 kb/d. The five-year average for September is a draw of 38.9 kb/d. The difference is +60.6 kb/d:

| Line | September 2026 | Five-year average | Contribution, kb/d |
|---|---:|---:|---:|
| Net domestic receipts | 683.6 | 753.4 | −69.8 |
| Product supplied (implied demand) | 1,025.9 | 1,086.5 | +60.6 |
| Refinery and blender net production | 269.3 | 219.6 | +49.7 |
| Exports | 2.9 | 37.8 | +34.9 |
| Imports | 97.6 | 112.4 | −14.8 |
| Sum | | | +60.6 |

### What it does not say

This is arithmetic. It shows which lines moved, not why they moved.

---

## 9. Tightness score

**Question.** How tight is this market for the time of year, on one scale from 0 to 100?

**Inputs.** Weekly stocks and flows since 2003. Scores start in 2010. They cover gasoline, distillate, jet fuel, crude oil, ULSD and residual fuel oil. Code: `analytics/tightness.py` and `analytics/signal_features.py`.

### The five parts

Each part is a seasonal percentile from [section 7](#7-seasonal-comparison), turned so that 100 is always the tight end.

| Part | Weight | Tight when |
|---|---:|---|
| Inventories | 35% | Low |
| Days of cover | 25% | Low |
| Four-week stock change | 20% | Low: stocks draw more, or build less, than usual |
| Supply, four-week average | 10% | Low |
| Outflow, four-week average | 10% | High |

```text
p     = percentile                 if a high value is tight
      = 100 - percentile           if a low value is tight
score = Σ weight × p ÷ Σ weight    over the parts that have data

points of a part = its share of the weight in use × (p - 50)        all points + 50 = score
```

Below 20 is very loose, below 40 loose, below 60 balanced, below 80 tight, and from 80 very tight.

BARREL also shows where a score stands among all weekly scores since 2010. That percentile follows the rule of section 7: an equal score counts half.

### How supply, outflow and cover are built

| | Supply | Outflow |
|---|---|---|
| US products | Production + imports | Product supplied + exports |
| Products in a PADD, and US ULSD | Production + imports | Implied: supply − net stock change |
| US crude | Field production + imports + oil released from the SPR | Refinery inputs + exports |
| Crude in a PADD | Implied: refinery inputs + net stock change | Refinery inputs |

* Gasoline production here is finished production minus blending component inputs, so it includes ethanol.
* Weekly exports of single products start in June 2010. Before that, US outflow is supply minus net stock change.
* Crude stocks are commercial stocks everywhere.

```text
days of cover = stocks × 1,000 ÷ four-week average outflow
```

The weekly balance shows the same measure as "Days of cover, all outflow" ([section 5](#5-days-of-supply)).

For products in a PADD, the implied outflow already has receipts from other regions taken off. Cover would look far too long for a region that lives on a pipeline. So BARREL adds back the average gross receipts of the latest 12 months that EIA had published by then: the barrels of the year divided by its days. That makes regional cover an ESTIMATED figure.

### Example: East Coast distillate, 18 December 2026

| Part | Value | Five-year average | Percentile | p | Weight × p |
|---|---:|---:|---:|---:|---:|
| Inventories | 27.488 MMbbl | 33.962 | 4 | 96 | 33.6 |
| Days of cover | 23.2 days | 28.4 | 12 | 88 | 22.0 |
| Four-week stock change | +3.270 MMbbl | +2.772 | 56 | 44 | 8.8 |
| Supply | 363.8 kb/d | 420.9 | 24 | 76 | 7.6 |
| Outflow | 247.0 kb/d | 321.9 | 36 | 36 | 3.6 |
| **Score** | | | | | **75.6, tight** |

### Why these weights, and how much they matter

Levels carry 60% and flows 40%. A low level leaves no buffer, whatever the flows do next. The stock change gets half of the flow weight, because it is what supply and outflow add up to.

The weights are a judgement. Nobody publishes a true tightness from which to learn them. BARREL therefore shows how much each score depends on them:

* the range from the 5th to the 95th percentile of the score under 1,000 random sets of weights, drawn evenly from all possible sets
* the score without each part
* the score with equal weights, with levels only (60/40) and with flows only (40/30/30)

In the example, the range is 50 to 83. Equal weights give 68, levels only 93 and flows only 51. So the East Coast is tight because stocks are low, not because of recent flows. You can also set your own weights.

### What the score leaves out, and why

Twelve inputs were considered for the score. Eight of them are inside the five parts:

| Input | Part of the score that holds it |
|---|---|
| Inventory deviation | Inventories |
| Days of supply | Days of cover |
| Inventory momentum | Four-week stock change |
| Domestic production changes, import availability | Supply. It counts imports that arrived. EIA publishes nothing about cargoes that could still come |
| Export pressure, product supplied changes | Outflow. For crude, refinery runs take the place of product supplied |
| Seasonal demand | Outflow, and every other part: each one is compared with the same weeks of earlier years |

The other four stand beside the score. Each has its own percentile, the reason why it is left out, and the score that it would give with a tenth of the weight. Code: `analytics/tightness_context.py`.

| Reading | Definition | Tight when | Why it is left out |
|---|---|---|---|
| Refinery utilization | Four-week average | Low for products, high for crude | It is counted already. What refineries make is part of supply, and what they run is the outflow of crude |
| Dependence on other regions | Receipts as a share of supply, over the latest 12 months published by then | High | It is an exposure, not a condition. It moves once a month, about two months late, and days of cover already counts average receipts |
| Disruptions | Events of the library for this region and product that began in the last 13 weeks and were public | High | People chose the events later, and the library holds more of the recent years. A weight would lift today's score against the past for that reason alone |
| Regional price | The spread that fits the market ([section 12](#how-a-week-is-described)) | High | The score is tested against prices. A price inside it would pass that test by itself |

BARREL also tested them. Each reading got a tenth of the weight, taken from the five parts. Then the test compared the old and the new score on the same weeks since 2010. The change in the rank correlation has a 95% range from the block bootstrap described below, with the same blocks for both scores.

| With a tenth of the weight | Score moves by, typical week | Weeks that change their band | Link with prices four weeks later changes clearly | Link with the spread now changes clearly |
|---|---:|---:|---|---|
| Refinery utilization | 3.0 points | 16% | 1 of 24 markets, lower | 0 of 24 |
| Dependence on other regions | 3.6 points | 19% | 1 of 20, higher | 3 of 20 higher, 3 lower |
| Disruptions | 2.1 points | 11% | 0 of 24 | 1 of 24, higher |
| Regional price | 2.8 points | 16% | 2 of 24, lower | Not tested, because it is the spread itself |

Chance alone gives about one clear change in 20 markets, and no link with later prices moved by more than 0.03. So none of the four makes the score say more. Each would make it harder to check by hand.

### Missing parts

A score needs data for at least half of the weight. The remaining weights are scaled up. For New England, the Central Atlantic and the Lower Atlantic only inventories and the four-week stock change exist, so they carry 64% and 36%.

### What it does not say

* **It does not predict prices.** BARREL tests this for the four main products, in the United States and each PADD. The test is the rank correlation between the score and the price change over the next four weeks. Its 95% range comes from a block bootstrap (blocks of 26 weeks, 1,000 draws).
* It is relative to five years. A steady trend, such as rising crude output, holds a part near one end.
* A percentile from 25 values moves in steps of about 4 points. Small changes in a score mean little.
* In a PADD, supply, outflow and stock change are not three independent facts, because one of them is implied by the others.

---

## 10. Alerts on unusual figures

**Question.** Which figures are unusual this week, compared with what, and for how long?

**Inputs.** Weekly stocks, four-week stock changes and flows of the four main products, by region, and crude stocks at Cushing. Imports, exports, demand and outflow are four-week averages, because single weeks jump about. Alerts start in 2010, and those on unusual combinations in 2016. Code: `analytics/anomalies.py`.

Three detectors work side by side, because each finds something the others miss.

### Seasonal extreme

It uses the robust z-score from [section 7](#7-seasonal-comparison). An alert opens when three things are true:

1. The robust z-score is at least 3 in size.
2. The value is outside the range of the pooled comparable weeks.
3. The gap to the median is large enough to matter to the market:

| Measure | Smallest gap |
|---|---|
| Stocks | 5% of normal stocks |
| Four-week stock change | 4% of normal stocks |
| Flows | 3% of the market's offtake: average outflow over 52 weeks, plus average receipts for products in a PADD |
| Refinery utilization | 3 percentage points |

It closes after two weeks in a row below 2. The entry level is higher than the exit level, so an alert does not flicker. An alert that returns in the same direction within four weeks is the same alert.

### Level shift

This finds a lasting step in a flow, such as a closed refinery, even when no single week is extreme.

```text
y        = weekly value - seasonal shape
           shape: 5-week centred mean - 53-week centred mean, averaged over the last five years
m1, m2   = mean of 52 weeks, mean of the m weeks after them        m = 6 to 26
n1, n2   = number of weeks with data behind m1 and m2              at least 80% and 90% of the weeks
r        = lag-1 autocorrelation of the 52 weeks
rho      = r + (1 + 3r) ÷ n1, held between 0 and 0.9               small-sample correction
c        = (1 + rho) ÷ (1 - rho)                                   weeks per week of new information
s²       = pooled variance ÷ max(1 - c ÷ n1, 0.4)
size     = | m2 - m1 | ÷ √( s² × c × (1/n1 + 1/n2) )               largest over all m
```

An alert opens at a size of 5, if the step also passes the smallest gap above. On made-up series of pure noise, that level gives less than one alert per series in ten years. An alert stays on until the four-week average has come halfway back, or for 26 weeks. After that the new level counts as normal.

The correction matters. Weekly flows carry over from one week to the next, so a noisy series looks like a series of steps without it.

### Unusual combination

An Isolation Forest looks at all measures of a region at once. It finds weeks in which the mix is odd although each measure looks ordinary.

* Inputs: the robust z-scores of every watched measure, held within ±6. A missing one counts as normal.
* Model: 100 trees on samples of 256 weeks, for each region, fitted again at the end of each year on earlier weeks only.
* Score: `2^(-average path length ÷ expected path length)`. Weeks that few cuts can separate score high.
* An alert opens at the 99th percentile of the scores that earlier weeks got when they were new. It closes after two weeks in a row below the 95th.
* The reasons are the measures whose return to normal lowers the score most.

### Rivals that were tested

**Bayesian change points.** The method of Adams and MacKay (2007) keeps, for every week, the probability that the level changed 6 to 26 weeks ago. The test ran it on the same 59 weekly flows since 2010, tuned to raise about as many alerts as the test above. A step counts as real if the average of the next 13 weeks lies closer to the new level than to the old one.

| Method | Alerts | New level held in the next quarter | Typical delay |
|---|---:|---:|---:|
| Level shift, in use | 115 | 75% | 10 weeks |
| Bayesian, with week-to-week carry-over removed | 112 | 73% | 9 weeks |
| Bayesian, weeks taken as independent | 180, its lowest number | 64% | 11 weeks |

The Bayesian method finds steps one week sooner and no more reliably. It also needs a guess of how often steps happen. So BARREL keeps the simpler test.

To repeat this comparison and those of the next two sections, run `python tools/compare_methods.py`.

### What an alert shows

**Confidence** follows a fixed rule. Three points or more is high, two is medium, less is low.

| Points | For |
|---|---|
| 2 | A seasonal extreme or unusual combination that has lasted four weeks or more |
| 1 | The same, for two or three weeks |
| 3 | A level shift that has held for four weeks or more since it was found |
| 2 | A newer level shift |
| +1 | A seasonal peak of 4.5 or more |
| +1 | A level shift that agrees with a seasonal extreme |
| −1 | A latest week that is back inside the exit level |

**Contributing lines** compare four-week averages with the average of the same weeks in the last five years. They add up to how much faster stocks moved than normal. The part that national lines do not explain has its own line, "Unaccounted for".

### What it does not say

An alert says that a figure is unusual, not why. A one-week alert is often sampling noise. A steady trend can hold a z-score high for months. Past alerts use today's revised data.

---

## 11. Market regimes

**Question.** Which kind of market is this, and how long do such spells last?

**Inputs.** Three weekly measures for the four main products, in the United States and each PADD, from 2008. Code: `analytics/regimes.py`, fitted by `analytics/train_signals.py`.

| Measure | Definition |
|---|---|
| Stocks | Robust z-score of stocks |
| Trend | Change in that z-score over 13 weeks |
| Outflow | Robust z-score of the four-week average outflow |

Beyond a size of 2, the z-scores of stocks and outflow count for less and less, so that one freak week cannot own a state: `2 + ln(size − 1)`. A size of 3 becomes 2.7, and 10 becomes 4.2. An earlier version cut them off at ±4 instead. That put all extreme weeks on one value, and in 7 of the 24 markets the model took this heap for a regime of its own.

Supply is left out on purpose. In most markets outflow is supply minus stock change, so supply would count the same fact twice.

### The model

A hidden Markov model assumes that each week belongs to one of a few states. Each state has its own normal distribution for each measure, and fixed chances of moving to the others. The probability of each state uses only weeks up to the one shown:

```text
p(t) ∝ [ p(t-1) × transition matrix ] × density of this week's measures in each state
```

Each model is fitted by maximum likelihood, on measures standardised over the weeks it learns from. The fit starts 60 times from random weeks and once from last year's solution, and the most likely result wins. In every step of a fit, the variance of a measure within a state stays at or above 0.1, where 1 is the variance over all weeks. So no state can shrink onto a few equal weeks.

### How many states

From 2 to 4, as many as the data can tell apart. A number counts only if it passes three checks:

* Each state holds at least 5% of the weeks.
* At least a fifth of the random starts find the same states. Two results are the same if their adjusted Rand index is 0.8 or more.
* Every other set of states that a start found fits clearly worse: `gap = 2 × (log likelihood of the best set − log likelihood of the best different set) ÷ c` is at least 6. On the scale of Kass and Raftery (1995), 6 is strong evidence and 2 is the least that counts.

Of these numbers, BARREL takes the one with the lowest corrected Bayesian information criterion (BIC):

```text
corrected BIC = -2 × log likelihood ÷ c + k × ln(n ÷ c)
c = (1 + rho) ÷ (1 - rho)                     weeks per week of new information
k = s(s - 1) + (s - 1) + 2 × s × 3            parameters of a model with s states
n = number of weeks
```

`rho` is the lag-1 autocorrelation of what the four-state model leaves unexplained. It is averaged over the three measures and held between 0 and 0.95. Plain BIC treats neighbouring weeks as independent and keeps adding states.

Two rules keep the number steady. If no number passes, BARREL uses two states, which claim the least. The number of the year before stays while its own gap is at least 2 and no other number is better by 6 points.

### Keeping later knowledge out

* The model is fitted again at the end of each year, on earlier weeks only, once it has 260 of them. The first model dates from the end of 2012, and for gasoline in a PADD from the end of 2018.
* Each week is judged by the model in force at the time.
* BARREL reports a switch only after the new state has led for two weeks in a row.

### Names

Names follow from the averages of each state, by a fixed rule:

| Average z-score | Word |
|---|---|
| Stocks ≤ −1.5, ≤ −0.5, in between, ≥ 0.5, ≥ 2.5 | Very low, low, normal, high, very high stocks |
| Trend ≤ −0.5, ≥ 0.5 | Falling, rising |
| Outflow ≤ −0.5, ≥ 0.5 | Weak outflow, strong outflow |
| Neither trend nor outflow | Steady |

If the outflow lies below the middle of comparable weeks but above their average, or the reverse, the name leaves it out. If two states earn the same name, their stocks against the average tell them apart, in percent.

The expected length of a regime is `1 ÷ (1 − chance of staying)` weeks.

### How far to trust a regime

Two things can go wrong. Each yearly refit can move weeks from one state to another. And another set of states can fit the same weeks about as well, so that the result depends on where the fit began. The verdict counts both, and a market must pass both tests:

| Verdict | Earlier weeks that kept their state | The states against every other set |
|---|---|---|
| Stable | At least 85% in a typical refit, and at least 60% in the worst one | Gap of at least 6, found by at least a fifth of the starts |
| Fairly stable | At least 70% in a typical refit | Gap of at least 2 |
| Unstable | Fewer | Smaller |

On 30 December 2026, 14 of 24 markets were stable, 8 fairly stable and 2 unstable: US gasoline and US jet fuel. There, another pair of regimes fits about as well, so the headline tells the reader not to rely on them. The first test alone would miss this. It would call both stable, because their weeks mostly kept their state.

The second test needs enough starts. An earlier version used 20. For US gasoline and US crude that was too few, so luck decided how many regimes BARREL showed. Between 60 and 100 starts, the newest model of no market changed.

### A rival that was tested

**Clustering** sorts each week by itself, without looking at the week before. The test used its form with probabilities, a Gaussian mixture. It learned from the same weeks as each yearly model and had the same number of groups. Then both had to say how likely each week of the following year was, before seeing it. The hidden Markov model did better in all 24 markets. In the typical one its log density was 0.37 higher for each week. It also changed state 2.6 times a year instead of 5.8. So the order of the weeks holds information that clustering throws away.

### What it does not say

Regimes describe. They are not causes and not forecasts. The model assumes that weeks within a state are independent, which they are not, so its probabilities look more certain than they should. When stocks today stand clearly elsewhere than the name suggests, BARREL says so.

---

## 12. Historical analogs

**Question.** When did this market last look like this, and what followed?

**Inputs.** Weekly data since 2008 for the four main products, in the United States and each PADD. Code: `analytics/analogs.py`.

### How a week is described

Most features are robust z-scores against the five years before that week, held within ±5:

* Stocks, and the four-week stock change
* Four-week averages of supply, imports, outflow and refinery utilization, and of exports for the United States
* The change in the spot price over four weeks, and a price spread

Two features are different:

* For distillate, heating degree days in the region ([section 21](#21-weather)) over four weeks, minus the average of the same weeks in the five years before, divided by the standard deviation of that gap in earlier weeks
* Time of year, as √2 × sine and √2 × cosine of the position in the year, so that late December lies close to early January

Imports are left out where a region imports almost none: jet fuel in PADDs 2, 3 and 4, distillate in PADD 3 and gasoline in PADD 4.

EIA has spot prices for gasoline and diesel in three markets only, so several regions share a price:

| Market | Price | Spread |
|---|---|---|
| Gasoline and distillate on the East Coast | New York Harbor | Minus the Gulf Coast price |
| Gasoline and distillate on the West Coast | Los Angeles | Minus the Gulf Coast price |
| Gasoline and distillate elsewhere, and jet fuel everywhere | Gulf Coast | Minus WTI |
| Crude oil | WTI | Minus Brent |

### Distance

```text
u, v = features of two weeks, standardised with the mean and spread of every fourth earlier week

Mahalanobis (default)   d = √( (u - v)' C⁻¹ (u - v) )
                        C = (1 - δ) S + δ × (trace S ÷ p) × I
Euclidean               d = √( (u - v)' (u - v) )
```

`S` is the covariance of the standardised features, `p` their number, and `δ` the shrinkage of Ledoit and Wolf (2004). The Mahalanobis distance allows for features that move together, so one story told by two measures counts once. The shrinkage steadies the covariance, because a few hundred overlapping weeks cannot pin it down.

### Which weeks can match

* Only weeks more than 26 weeks before the chosen one.
* Chosen weeks lie at least 13 weeks apart, so that one episode cannot fill the list.
* At least 156 earlier weeks must be available.
* A week with more than 15% of its features missing cannot match.
* The list holds 10 weeks by default. You can ask for 5 to 25.

**Similarity** is the share of ordinary pairs of earlier weeks that lie further apart than this match. The pairs come from every fourth week and lie at least 16 weeks apart. **Match quality** is the share of past weeks whose own best match was no closer than today's best one. Above 75% the match is close, below 25% it is weak.

### What happened next

For 1, 2, 4 and 8 weeks after each match, BARREL shows:

* the change in stocks against normal, in percentage points of normal
* the percent change in the spot price, from the day the report came out
* the change in the spread, from the same day, in `$/bbl`

Each comes with the median, the 10th and 90th percentiles and the share of rises. Beside them stands the same summary for all earlier weeks. If the two look alike, the analogs add nothing.

### How the method is tested

The test replays the method every second week, using only earlier weeks. It asks two questions:

1. Is the range of what followed the analogs a better guide than the range of all earlier weeks? The measure is the continuous ranked probability score (CRPS), which rates a whole range of outcomes. BARREL uses its small-sample form, so that ten weeks can be compared fairly with hundreds.
2. Is the middle analog a better single guess than a simple rule? The rule says that stocks drift back to normal and prices stay where they are.

Differences are tested with Diebold-Mariano statistics and Newey-West errors. The Benjamini-Hochberg procedure at 5% allows for the large number of tests. BARREL shows the result with every answer.

An earlier version compared the weather with the normal of 1991 to 2020. For weeks before 2021 that normal knew later years, and its correction looked up to two years ahead. This flattered the test: 15 of the 72 results for distillate counted as better, against 10 now.

### Rivals that were tested

The same test ran with other ways to find similar weeks, in all 24 markets and for the same weeks:

| Way to find similar weeks | Typical error against the distance in use | Clearly better or worse |
|---|---:|---|
| Plain Euclidean distance | +0.1% | In none of 288 tests |
| Dimension reduction: principal components that hold 80% of the variance | +0.3% | In none |
| The path of the last 13 weeks instead of the latest reading | +0.5% | In none |
| The same path with dynamic time warping, which may bend it by up to 3 weeks | +0.4% | In none |

None helps, so BARREL keeps the Mahalanobis distance. It needs no choice of how many components to keep or how far a path may bend. The plain distance stays on offer.

### What it does not say

Analogs are history, not a forecast. Ten matches are a small sample. The features do not see news, and they do not see the forward curve, because EIA's futures prices end in April 2024.

The weather record turned colder in the West in January 2020 and everywhere in June 2022 ([section 21](#21-weather)). The weather feature does not correct for this. So in the five years after each break, the weather looks slightly colder than it was.

---

## 13. Regional flows

**Question.** Which regions and countries supply a region, and how much does it depend on them?

**Inputs.** The Petroleum Supply Monthly: movements between PADDs, imports by country of origin and exports by destination. Of all this, EIA publishes only US crude imports from 21 countries weekly, and BARREL does not use them. Code: `analytics/flows.py`, `flow_data.py`, `flow_sankey.py` and `flow_routes.py`.

| Status | What |
|---|---|
| Reported | Movements between two PADDs by all modes, by pipeline, by tanker and barge, and for crude oil and biofuels by rail. Receipts of the three parts of the East Coast by tanker and barge from the Gulf Coast. Trade by country. Gross receipts and shipments. |
| Calculated | Total gasoline (finished plus blending components). "Not itemised by mode" (all modes minus the three published ones). Shares, averages and indices. |
| Assumed | The point on a map where a country appears: its main oil port or hub. EIA does not name the Canadian province, so trade with Canada goes to the east or the west according to the US region that borders it. |
| Not in EIA's data | Which pipeline, ship or train carried a barrel, what the shipper paid, and trucks. How imports and exports travelled, except rail to and from Canada, which BARREL does not hold. |

**No movement is estimated.** If EIA does not report one, it stays empty.

EIA leaves a month blank when it has nothing to report. The movements that it does list then still add up to the region's total receipts, in more than 99% of these cases since 2010. So in an average over several months or years, a blank month counts as nothing moved. Otherwise a corridor that runs now and then would look too busy. Months before EIA began to list a flow are left out.

### What is known about the routes

EIA reports how much moved between two regions, not on which line. For each corridor, BARREL therefore lists what other public records say, separately from the volume:

* the pipelines on record along the corridor, and the products they carry
* a typical cost and the days in transit, as in [section 27](#27-network-the-cheapest-way-to-supply-five-regions)
* for a few corridors, a published pipeline capacity

Every figure has its class, date and source. All costs of ships and barges are assumptions. About half of the pipeline costs are filed tariffs. The others are worked out from tariffs or assumed ([DATA_SOURCES.md](DATA_SOURCES.md#transport-costs-and-market-hubs)).

BARREL gives no volume to a named line, because no public source supports one. A view of the past leaves out pipelines and figures without a public record from before that date.

### Countries that are not listed

EIA lists only countries with trade. For each month BARREL adds up the listed countries:

* If they reach EIA's published total within 10 thousand barrels, a country that is not listed had no trade.
* If they fall short, somebody is missing from the list. An unlisted country is then unknown and stays empty.

BARREL holds crude imports by country for the United States only. So it cannot say how concentrated a region's crude supply is. EIA also lists countries by region, but by where the refinery is, not by where the crude entered. BARREL does not use those lists.

### Shares and dependence

```text
supply of a region     = own production + ethanol blended (gasoline) + imports + gross receipts
share of a source      = volume from the source ÷ supply
own production cover   = own production ÷ implied demand          for crude: ÷ refinery inputs
                                                                  for biofuels: ÷ blending and other use
concentration          = 10,000 × Σ share²                        Herfindahl index
equal-sized sources    = 10,000 ÷ concentration of outside sources
```

Supply here uses gross receipts, not net ones, because the question is where barrels come from. Stock draws, EIA's adjustment and transfers are not sources, so they are left out.

BARREL shows no shares for parts of gasoline, such as RBOB, or for total petroleum. Refineries turn one part into another there, so a barrel would count twice.

An average over several months weights each month by its days.

There are two concentration indices. The outside index covers imports and receipts from other regions. The full index also counts own production and ethanol. Barrels from countries that are not listed count as one source.

### How the flow diagram balances

The diagram starts from the monthly balance. It replaces net receipts with the movements behind them, and trade totals with the countries behind them.

1. **One region:** sources on the left, the region in the middle, uses on the right.
2. **The whole country:** two layers in the middle, what each region supplies and what each region uses. Movements cross from one layer to the other, so the diagram has no loops.
3. A line that EIA reports as negative sits on the other side, with a note.
4. A region that ships more than it makes and imports passes on barrels it received. A pair of nodes, "Received and shipped on", shows them.
5. If the listed countries miss EIA's total by 1 kb/d or more, the gap has its own link.
6. Everything left over goes into one link, "Rounding and unexplained".

Every node that has links on both sides must balance within 0.000001 kb/d. Otherwise BARREL returns an error instead of a diagram. So the diagram always balances. **The size of "Rounding and unexplained" is what tests the data.**

Separate checks compare the movements with EIA's published receipts, shipments and net receipts over 60 months, with a tolerance of 10 thousand barrels. They prove that the series are read correctly. They do not prove that EIA measured well.

### What it does not say

* A line on a map is not a route.
* A corridor does not always show where a barrel was made. EIA counts a barrel at every regional border it crosses, so a barrel from the Gulf Coast that passes through the East Coast to Tennessee counts twice.
* The highest month of the last five years is not a capacity. A flow can level off because moving more does not pay, not because the line is full.
* The country is the one reported for the cargo. An imported cargo can hold oil from other countries, and an exported one can be resold at sea.

---

## 14. Prices, spreads and cracks

**Question.** What does a barrel cost in one place against another, and is that unusual?

**Inputs.** EIA's daily spot prices. Refinitiv supplies them, and EIA republishes them with permission: [DATA_SOURCES.md](DATA_SOURCES.md#spot-and-futures-prices) says what that means for you. Code: `analytics/pricing.py`. Beside them stand two tables of averages (`analytics/price_context.py`): crude at the lease by month, and premium gasoline at the pump by week.

| Market | Prices |
|---|---|
| Crude oil | WTI at Cushing, Brent (physical cargoes, not the futures contract) |
| New York Harbor (NYH) | Conventional gasoline, ULSD, heating oil |
| US Gulf Coast (USGC) | Conventional gasoline, ULSD, jet fuel |
| Los Angeles (LA) | RBOB gasoline, CARB diesel |
| Mont Belvieu | Propane |

### Spreads

A spread is a weighted sum of prices in `$/bbl`. It exists only on days when every price in it was published, so a holiday in one market never creates a false move.

| Group | Spreads | Quoted in |
|---|---|---|
| Regional | NYH − USGC ULSD, NYH − USGC gasoline, LA − USGC diesel, LA − USGC gasoline | `c/gal` |
| Crude | WTI − Brent | `$/bbl` |
| Product against product | USGC jet − ULSD (regrade), NYH heating oil − ULSD | `c/gal` |
| Cracks | USGC gasoline, ULSD and jet on WTI and on Brent. NYH gasoline and ULSD on Brent. | `$/bbl` |
| Refining margin proxies | 3-2-1 on the USGC (WTI, Brent) and in NYH (Brent). 5-3-2 on the USGC (WTI, Brent). | `$/bbl` |

```text
crack = product - crude
3-2-1 = (2 × gasoline + 1 × ULSD) ÷ 3 - crude
5-3-2 = (3 × gasoline + 2 × ULSD) ÷ 5 - crude
```

### Statistics

| Statistic | Definition |
|---|---|
| Percentile | Rank among every earlier daily value in one year, five years or the whole history. Ties count half. Needs 200 values. |
| Seasonal comparison | [Section 7](#7-seasonal-comparison) on weekly averages. A week still in progress is left out. |
| Volatility | Standard deviation of `ln(price today ÷ price yesterday)` over 60 trading days, × √252 |
| Daily swing of a spread | Standard deviation of daily changes over 60 trading days. A spread can be zero or negative, so percentages do not work. |
| Correlation | Between the daily changes of the two sides of a spread, over 60 trading days |

The WTI price fell below zero on 20 April 2020. BARREL keeps it as published but leaves it out of volatility.

### Monthly and weekly averages

Two tables stand apart from the daily prices. No spread, crack or forecast uses them.

| Table | What it is | Compared with |
|---|---|---|
| Crude at the lease, monthly | What the first buyer paid where the crude was produced, averaged over the month. It covers Light Louisiana Sweet (LLS), Heavy Louisiana Sweet, Mars, WTI, West Texas Sour, Wyoming Sweet, Alaska North Slope and all US crude. EIA publishes it about two months after the month. | WTI at the lease in the same month |
| Premium gasoline at the pump, weekly | Average prices on Monday, with taxes, for the United States, each PADD and California | Regular gasoline in the same place and week |

**Example.** In September 2026, LLS cost 99.77 $/bbl at the lease, 2.82 $/bbl more than WTI. On 21 December 2026, premium cost 4.366 $/gal, 1.042 $/gal more than regular.

A price at the lease is not a price at a hub: moving the crude there comes on top. EIA also publishes it by PADD, by state and by gravity, which BARREL does not hold. EIA stopped publishing sales by grade in March 2022, so it does not say how much premium is sold.

### Warnings about the data

BARREL flags a price or spread for one of these reasons:

* A price has not changed for at least five trading days.
* The gap between two places has been exactly the same for at least five trading days, although the prices moved. One price is then probably set from the other.
* The last move was larger than 99.5% of the moves in five years.
* It is more than five calendar days older than the newest price.

### What it does not say

* **These are gross cracks.** What a refinery keeps after crude transport, credits and running cost is in [section 23](#23-refinery-margin). Gasoline and ULSD prices include the cost of renewable fuel credits (RINs). Jet fuel and heating oil prices do not, so their cracks are not directly comparable.
* A regional gap can include a difference in grade. The NYH gasoline price is conventional gasoline, not RBOB.
* EIA has no daily price for Gulf Coast crude, only monthly averages. USGC cracks therefore use WTI at Cushing or Brent, and leave out the cost of moving crude.
* EIA's daily spot prices do not cover NYH RBOB or jet fuel, Chicago or Group 3 products, residual fuel oil, freight or RINs. Its futures prices end on 5 April 2024. So BARREL has none of these.

You can import your own prices from a CSV file with the columns `date, series, value, unit`. They stay on your computer, in `data/user/prices/`, and BARREL shows them as your import. [DATA_SOURCES.md](DATA_SOURCES.md#load-your-own-prices) explains the file.

### What the public website shows instead

Spot and futures prices belong to private companies. EIA shows them with permission, and that permission does not pass to BARREL. So the public website has none. Where it can, it takes a price that EIA collects or estimates itself, and it says which one.

| Where | On your own computer | On the public website |
|---|---|---|
| Price board, foot of the overview, answers of the assistant | Spot prices by day | US wholesale averages by month with EIA's forecast, crude at the lease by month, prices at the pump by week |
| Arbitrage worksheet | A spot price on each side | You type both prices, or load them from a file |
| Marginal barrel | The spot price at the origin | You type it. The example beside it is the US average of the month, less fuel credits for a foreign barrel |
| Cheapest way to supply every region | The Gulf Coast price values the cargo | The US average of the same month |
| Refinery margin | Spot prices at the hub of the region | US averages for the present month. Until it is over, they are EIA's forecast |
| Fair value of the ULSD spread | Shown | Left out |
| Forecasts and the next report | The models read spot prices | The same figures. They are worked out beforehand on the full data, and the effect of prices is one figure |
| Similar weeks | Prices are two of the features | Compared without prices |
| Replay and autopsy | Spot prices and prices at the pump | Prices at the pump |

**Where the averages come from.** EIA's Short-Term Energy Outlook. Crude is what refiners paid for a barrel, delivered (`RACPUUS`). Gasoline (`MGWHUUS_$`), diesel (`DSWHUUS_$`), heating oil (`D2WHUUS_$`), jet fuel (`JKTCUUS_$`) and residual fuel oil (`RFTCUUS_$`) are prices of refiners. EIA asked for these product prices until March 2022 and has estimated them since. From the month in which an outlook comes out, each figure is EIA's forecast.

**What stays out.** The outlook also has WTI, Brent, propane at Mont Belvieu and Henry Hub. Their past months are averages of private spot prices, as the notes under EIA's Table 2 say. So the public website holds only the months that EIA forecasts.

---

## 15. Arbitrage and freight

**Question.** What would a barrel earn if it moved from one place to another?

Code: `analytics/arbitrage.py`. Everything is in `$/bbl`, for one barrel loaded at the origin.

```text
margin   = (destination price + quality adjustment) × (1 - losses)
           - origin price - freight - tariff - storage - terminal fees - other costs - interest

interest = origin price × yearly rate × days ÷ 365          you can choose 360
storage  = monthly rate × storage days ÷ 30
days     = transit days + storage days
```

* The quality adjustment is positive if your cargo is worth more than the quoted grade.
* Interest runs on the origin price only, because freight and fees are taken as paid on delivery.

Prices at which the margin is zero:

```text
break-even destination = (origin + interest + handling) ÷ (1 - losses) - quality adjustment
break-even origin      = ((destination + quality adjustment) × (1 - losses) - handling)
                         ÷ (1 + yearly rate × days ÷ 365)
break-even freight     = freight + margin

handling = freight + tariff + storage + terminal fees + other costs
```

**Example with invented figures.** Origin 100.00, destination 104.00, freight 1.50, losses 0.2%, interest 4% a year, 14 days of transit. Interest is 100 × 0.04 × 14 ÷ 365 = 0.15. The margin is 104.00 × 0.998 − 100.00 − 1.50 − 0.15 = 2.14. Freight could rise to 3.64 before the move loses money.

### Transport costs

**Ship freight is always your input here.** What one voyage costs today is not public. The network and the marginal barrel start from estimates instead ([sections 27](#27-network-the-cheapest-way-to-supply-five-regions) and [28](#28-marginal-barrel)).

**Pipeline tariffs are public,** because pipelines must file them. BARREL holds the tariffs of more than 30 trips ([DATA_SOURCES.md](DATA_SOURCES.md#transport-costs-and-market-hubs)). It lists those for your product, first the ones that join the places of your two prices. If you choose a trip, BARREL fills in three inputs that you left empty:

| Input | Value |
|---|---|
| Tariff | What a typical shipper pays, plus any fixed charge for losses |
| Transit | The days of a typical trip |
| Losses | The share of the barrels that the pipeline keeps, if its tariff states one |

BARREL warns you if the pipeline starts or ends elsewhere than your prices, or if the tariff came into force after your loading date. All of them came into force in 2026, so a view of an earlier year offers none. A tariff leaves out the price of line space, which is private.

You enter every other cost yourself. A cost you leave empty counts as zero, and the answer names it.

### Interest

The default rate is a US Treasury bill yield (coupon equivalent) from the last business day up to loading. BARREL takes the bill whose term (4, 13 or 26 weeks) is closest to the number of days. You add your own credit margin. A bill yield alone is close to the lowest cost of money, not a trader's.

### Two different questions

| Label | Sale price | Meaning |
|---|---|---|
| Spot comparison | Today's spot price at the destination | Not an arbitrage you can execute. The barrel is sold later, at a price nobody knows yet. |
| Forward estimate | A price you enter for the sale date | Real only if you can sell or hedge at that price |

BARREL never labels a margin as executable.

### How sure is the margin?

* **Sensitivities** recalculate the margin when one input moves: prices or freight by 1 `c/gal`, interest by one point, transit by five days, losses by 0.1%.
* **Price risk** shows how far the destination price moved over the same number of days in the last five years (10th, 50th and 90th percentile). It also shows how often it fell by enough to wipe out the margin. The daily starting points overlap, so this is history and not a probability.
* **History** applies the same costs to every day of the last five years. It compares the margin at that day's price with the margin at the price on the sale date.

### What it does not say

* The result leaves out hedging costs, demurrage, minimum batch sizes, taxes and pipeline space. An importer of gasoline or diesel may also owe renewable fuel credits.
* If the two prices are for different grades, part of the gap is quality. BARREL then asks you for a quality adjustment. If they are for different products, it says that the margin is not a location arbitrage.

---

## 16. Fair value of the New York to Gulf Coast ULSD spread

**Question.** What has ULSD in New York Harbor usually cost over the Gulf Coast when stocks, runs, imports and weather looked like this?

BARREL explains weekly averages of the NYH − USGC ULSD spread, in `c/gal`. A week here runs from the day of EIA's weekly report to the day before the next one. Code: `analytics/fairvalue.py`, fitted by `analytics/train_fairvalue.py`.

### Inputs

Each input holds only what was public when the report came out. The weather normal is the one that could have been worked out on the day ([section 21](#21-weather)). The history starts in June 2010. A week with a missing input gets no estimate.

| Input | Definition | Expected effect on the spread |
|---|---|---|
| East Coast distillate stocks | % above the five-year average | Narrows it |
| Gulf Coast distillate stocks | % above the five-year average | Widens it |
| East Coast days of cover | As in [section 9](#9-tightness-score) | Narrows it |
| East Coast distillate production | Four-week average minus normal | Narrows it |
| East Coast distillate imports | Four-week average minus normal | Open. Imports add supply, but a wide spread also attracts them. |
| East Coast refinery utilization | Four-week average | Open |
| US distillate exports | Four-week average minus 52-week average | Open |
| East Coast heating degree days | Above normal, over two weeks | Widens it |
| Gulf Coast ULSD price | Average of the last five published days | Open |
| Time of year | A sine and a cosine | Open |

### Models

| Model | Settings tried |
|---|---|
| Linear regression | None |
| Ridge regression | Penalty 0.03 to 2 |
| Additive curves (GAM): one smooth curve for each input | Smoothness 10 to 10,000 |
| Gradient boosting: small decision trees. An input with an expected effect may act only in that direction. | 60 to 150 trees, 4 or 8 leaves |

The model on show had the lowest root mean squared error up to the end of 2019. On 30 December 2026 this was ridge regression with a penalty of 0.3:

```text
estimate     = training average + Σ coefficient × (input - its mean) ÷ its standard deviation
coefficients = (X'X + penalty × n × I)⁻¹ X'(y - training average)
```

Each term of the sum is shown as the contribution of that input. It is measured from the average training week, not from zero.

### Walk-forward design

* The first model learns from 156 weeks. Later ones use all earlier weeks.
* Four empty weeks separate the last lesson from the first estimate.
* The model is fitted again every four weeks. While the settings were being chosen, it was every 13 weeks.
* Four simple estimates stand beside it: the last daily spread, the average of the past year, the long-run average and the seasonal average.

The first simple estimate has an advantage. A trader sees the last spread on a screen, but EIA posts it days later, so the models do not have it. This makes the comparison harder for them.

### Range

```text
swing        = average absolute daily move of the spread over 20 days, at least 0.05 c/gal
scaled error = (actual - estimate) ÷ swing^a
range        = estimate + quantile of the last W scaled errors × swing^a

left out     = share of those errors beyond the range        starts at 20% for the 80% range
               + g × 20%                                      after each published result inside the range
               - g × 80%                                      after each one outside
```

* **Quantiles.** Half of the share left out lies at each end. So the 80% range starts with the 10th and 90th percentiles, and the 95% range with the 2.5th and 97.5th. The quantile q of n errors is the value at rank q × (n + 1).
* **Learning from misses.** After a week outside, the range covers more of the past errors. After a week inside, it covers slightly fewer. The two balance when the range holds 80% of the weeks. This is adaptive conformal inference (Gibbs and Candès, 2021). It uses only results that were public at the time.
* **Data.** A range needs 40 past errors that were public at the time.
* **Settings.** On 30 December 2026 they were a = 0.5, W = 52 weeks and g = 0.02. All 45 combinations were tried: a = 0, 0.5 or 1, W = 52, 104 or 156, and g = 0, 0.01, 0.02, 0.05 or 0.1.
* **Choice.** The settings with the lowest sum of Winkler scores for both ranges up to the end of 2019 win. That score adds a penalty for each miss to the width, so a range cannot win by being very wide. All combinations are rated on the same 183 weeks, those for which every one of them has a range.

**Result.** In the 354 test weeks since January 2020, the 80% range held the spread in 78% and the 95% range in 90%. By year, the 80% range held between 63% (2025) and 90% (2024). BARREL shows the measured share beside the range.

**Seen before.** Three earlier kinds of 80% range held only 69%, 64% and 68% of the test weeks and were replaced. So the test of the present one is not fully independent.

### Checks on the relationship

The results of these checks are in [MODEL_VALIDATION.md](MODEL_VALIDATION.md):

* a rebuild of past inputs, to show that nothing published later leaks in
* a regression with errors that allow for autocorrelation
* tests for stationarity and collinearity
* a test for a break at an unknown date, with a block bootstrap
* a test of whether past gaps to fair value have closed

### What it does not say

Fair value is what was usual in similar conditions. **A gap to fair value is not a forecast and not a reason to trade.** The effects are links in past data, not causes: stocks, runs and imports also react to the spread.

---

## 17. Weekly forecasts

**Question.** What will the next reports show, 1, 4, 8 and 12 weeks ahead, and how sure is that?

Code: `forecasting/targets.py`, `features.py`, `models.py`, `validation.py`, `train.py` and `weekly.py`.

### Timing

A forecast is made when a weekly report comes out, on a Wednesday. The origin week ended on the Friday before. So a one-week forecast is about the week that ends two days later, and EIA publishes the answer a week after the forecast.

### What is forecast

| Measure | Products | Regions | Series |
|---|---|---|---:|
| Closing stocks | Gasoline, distillate, jet fuel, commercial crude | US and five PADDs | 24 |
| Imports | The same | US and five PADDs, except five with almost none | 19 |
| Production | Finished gasoline, distillate, jet fuel. Crude field production for the US. | US and five PADDs | 19 |
| Crude runs, refinery utilization | Crude | US and five PADDs | 12 |
| Exports | All four | US | 4 |
| Product supplied (implied demand) | Finished gasoline, distillate, jet fuel | US | 3 |

That makes 81 series and 324 forecasts. There is no forecast of demand, exports or field production for a PADD. EIA publishes no weekly figure for them, so nobody could check one.

A series gets no forecast if more than half of its weeks from June 2010 to 2021 are zero.

### Every model predicts the same quantity

```text
move   = (outcome - anchor) ÷ scale

anchor = latest value                     stocks, production, runs, utilization
       = latest four-week average         demand, imports, exports

scale  = the larger of  1.4826 × median surprise,  0.25 × 1.2533 × mean surprise,
         and 0.002 × mean level           over the last 156 weeks
surprise = | value - anchor one week earlier |
```

The scale is the size of a typical weekly surprise. It puts all series on one footing, so that one model can learn from many of them. Weekly trade and demand jump about, so their moves start from a four-week average.

### Inputs

There are 46 inputs. `FEATURES` in `forecasting/features.py` lists them all. "Against normal" means against the five years before, in typical surprises. Two groups have their own measure:

* **Prices** are compared with the past year, in standard deviations.
* **Weather** is compared with the average of all earlier years since 1991, on the level that the source had at the time ([section 21](#21-weather)).

| Group | Number | Content |
|---|---:|---|
| Time of year | 11 | The five-year average, median and last-year move over the same weeks. Sine and cosine terms. Public holidays. |
| Level against normal | 3 | Against the five-year average, the last 52 weeks and a year ago |
| Recent moves | 6 | Over 1, 4 and 13 weeks, and the three weekly moves before |
| Supply and demand flows | 12 | Production, imports, crude runs, implied outflow, US demand and US exports |
| Stocks elsewhere | 3 | United States, Gulf Coast, East Coast |
| Prices | 4 | Refining margin, New York over Gulf Coast, Brent over WTI, and the price trend |
| Weather | 7 | Heating and cooling demand against normal, seen so far and normally ahead |

The tree models also get the region and the product as inputs.

No forecast of the weather is used. A day that is not yet public counts as normal. National distillate uses East Coast weather, because heating oil is a Northeast fuel.

### Models

The simple rules:

| Rule | Forecast |
|---|---|
| Last value | The latest figure |
| Same as last year | Stocks: the latest level plus last year's change over the same weeks. Flows: the figure for the same week last year. |
| Five-year average change | The anchor plus the average move over the same weeks in the last five years |
| Four-week average | The average of the last four weeks |

The models:

| Model | Fitted for | Settings |
|---|---|---|
| Ridge regression on the season only | Each series | Penalty 0.03 |
| Ridge regression on all inputs | Each series | Penalty 0.1, 0.3, 1, 3, 10, 30 or 100 |
| Exponential smoothing of the gap to the five-year average | Each series | 34 settings, with and without a fading trend |
| SARIMAX: an ARIMA model of the weekly change with seasonal terms | Six headline series | Order (2, 1, 1), three pairs of sine and cosine terms |
| Random forest (LightGBM) | All series of a measure together | 100 trees with up to 63 leaves |
| Gradient boosting (LightGBM), which predicts the median | All series of a measure together | 200 trees with up to 15 leaves, learning rate 0.04 |
| Average of the best three | Each measure and horizon | Equal weights |

Extreme outcomes are pulled in before a model learns from them, so that the spring of 2020 does not shape every later forecast. The limit is 3 robust standard deviations (1.4826 × MAD, [section 7](#7-seasonal-comparison)) from the median for ridge regression, and 6 for trees. Ridge regression also pulls in its inputs, at 3 standard deviations.

### How the method is chosen

1. Models are fitted again each January, on outcomes that were public by then. Data starts in 1996.
2. They forecast 2015 to 2021. The three with the lowest relative error form the average, for each measure and horizon. A simple rule can be one of the three. SARIMAX cannot, because it covers six series only.

```text
relative error = mean over the series of ( MAE of the model ÷ MAE of the best simple rule )
```

3. A series uses the average if it beat the best simple rule by at least 2% in those years, over the four horizons together. Otherwise it uses the simple rule.
4. The years from 2022 are forecast once, with these choices fixed.
5. If the simple rule beat the average in that test, the live forecast switches to the rule and says so.

Averaging three models held up better than picking one winner for each series. This was settled by choosing on 2015 to 2018 and checking on 2019 to 2021.

**Seen before.** An earlier version chose a method for each horizon, and its stock results since 2022 had been seen once. Trials on 2015 to 2021 alone decided the change.

On 30 December 2026, 304 of the 324 forecasts used the average. Ridge regression, gradient boosting and random forest form it for most measures. For exports it consists mostly of simple rules. The other 20 forecasts used one simple rule: 4 for stocks, 8 for production and 8 for exports.

### Is a gain more than luck?

BARREL compares the absolute misses of a forecast, week by week, with those of the simple rule that was hardest to beat since 2022. The test is that of Diebold and Mariano, with Newey-West weights for the weeks that overlap, and with the small-sample correction of Harvey, Leybourne and Newbold.

With 324 forecasts, some look good by luck alone. So the p-values of all weekly forecasts are corrected together, by the method of Benjamini and Hochberg. A gain counts as clear if the corrected value is below 0.05: of such results, no more than 5% are expected to be luck. The figures of the nowcast are corrected in the same way. Every screen uses the corrected values.

**The penalty of the ridge regression.** An earlier grid ended at 10, and exports chose that end for every horizon. With 30 and 100 added, exports still take 10 one week ahead, and 100 further ahead. There ridge regression is not part of the average, so no forecast of exports changed by more than 0.1%. No other measure chose another penalty. At 100, almost nothing is left of the inputs, so a wider grid would change nothing.

### Ranges

```text
half-width = k-th smallest of the last n absolute errors        k = ⌈ (n + 1) × level ⌉
range      = forecast ± half-width × scale now                  levels 80% and 95%
```

The errors come from the same method at the same horizon, in typical surprises, and were public when the forecast was made. n is 260 weeks, or fewer if there are not enough, but at least 52. This is a conformal range. It assumes nothing about the shape of the errors, but it does assume that the near future resembles the last five years. The lower end stops at zero.

A regional utilization range can pass 100%. EIA's own weekly figure does so at times, because refiners can run above their rated capacity for a while.

### Reasons

The drivers of a forecast add up to its move. For ridge regression, a driver is coefficient × input. For trees, it is the change in the expected value at each split, credited to the input that splits.

### What it does not say

* The forecasts know nothing about news. An outage counts only once it is in the data.
* They are trained and tested on revised data.
* After a change at the weather source, they see the weather as slightly too cold or too warm for up to a year ([section 21](#21-weather)).
* For a past date you see the forecast that a model trained that January would have made.
* Lines between 1, 4, 8 and 12 weeks are drawn straight. They are not separate forecasts.

---

## 18. Forward balance

**Question.** What will the monthly balance look like over the next six months, with every line adding up?

It covers gasoline, distillate, jet fuel and crude oil, for the United States and each PADD. Code: `forecasting/forward.py` and `forward_train.py`.

EIA's monthly figures come out two months late, so the forecast starts with months that are already over.

### Step 1. Months the weekly report has covered

```text
month = average of the weekly figures over its days
      + usual gap between the two surveys (mean of the last 12 months)
```

A week counts for the seven days up to its Friday. A month that is over and fully covered is ESTIMATED. Later months are FORECAST. A month that is partly covered mixes this figure with step 2, by the share of its days.

### Step 2. Later months, and lines without weekly data

Each line follows one of ten simple patterns. The pattern with the lowest MAE from 2015 to 2021 wins.

```text
R = average of the last three months      c3  = average change from a year ago, last three months
L = same month last year                  g3  = average gap to the five-year average, last three months
N = five-year average for the month       g12 = the same gap over the last 12 months

R      L      N      N + g3      N + g3 ÷ 2      N + g12      N + (g3 + g12) ÷ 2
L + c3      L + c3 ÷ 2      (R + N + g3 + L + c3) ÷ 3
```

The last months include those estimated in step 1, if the weekly reports cover at least half of their days. A line without any barrels for a year stays at zero.

Three plain rules stand beside it: the latest value, the same as last year, and the five-year average. BARREL takes the one that did best from 2015 to 2021. If it has beaten the pattern since 2022, the live forecast uses it and says so. On 30 December 2026 that was so for 33 of 180 lines.

### Step 3. Stocks

For 12 weeks, stocks follow the weekly forecasts of [section 17](#17-weekly-forecasts), plus the usual gap between the two surveys. After that, a fixed share of the gap to the five-year average remains each month. The shares are chosen on 2015 to 2021. On 30 December 2026 they were 0.95 for crude oil, 0.9 for gasoline, and 0.8 for distillate and jet fuel. The SPR stays at its last weekly level, because its moves are policy decisions.

**A simple rule can take over from month 4.** The weekly forecasts reach 12 weeks, so they carry the first months. For months 4 to 6, the same three rules stand beside the path: the latest level, the same plus last year's change, and the same plus the average change of five years. BARREL takes the one that did best in those months from 2015 to 2021. If it has beaten the path there since 2022, it takes over in the live forecast: a third in month 4, two thirds in month 5, and alone in month 6. The table shows where that happened on 30 December 2026.

| Closing stocks, months 4 to 6 | Rule | Average miss since 2022 without it | With it |
|---|---|---:|---:|
| United States, distillate | Latest level | 7.94 MMbbl | 7.36 MMbbl |
| East Coast, distillate | Latest level | 4.95 MMbbl | 4.39 MMbbl |
| West Coast, jet fuel | Average change of five years | 0.90 MMbbl | 0.76 MMbbl |

This is hindsight, because the same years decided the change. The three steps are not: from 2015 to 2021, they missed by less than a change at once for 23 of the 24 stock series. The stock change takes the difference between path and rule. In step 4, the flows that are hardest to forecast move with it. The screen names the line that moves most.

### Step 4. Make it add up

First the regional stocks are made to sum to the United States, with the same least-squares method as below. That fixes every stock change. Then the flows move by the least amount that satisfies three rules:

1. In each PADD, supply minus disposition equals the stock change.
2. Net receipts of the five PADDs sum to zero.
3. For each line, the PADDs sum to the United States.

```text
minimise    Σ (x*ᵢ - xᵢ)² ÷ vᵢ      subject to  A x* = b
solution    x* = x - V A' (A V A')⁻¹ (A x - b)
```

`x` holds the forecasts before this step, and `A x = b` states the three rules. `V` is the diagonal matrix of the variances `vᵢ`. Each is the mean squared error of the last 60 forecasts of that line, made equally far ahead and in the same part of the month.

**A line that has been hard to forecast therefore moves more than one that has not.** A line that cannot be negative is held at zero, and the rest is solved again.

Stocks lead and flows follow, because stocks have been the most accurate part.

### Ranges

They follow the rule of [section 17](#17-weekly-forecasts), with the last 60 errors of the balanced forecast, or at least 24. The errors are in barrels, not in typical surprises. Each line has its own range, so ranges do not add up across lines.

### Beside it: EIA's own outlook

BARREL shows EIA's Short-Term Energy Outlook next to its forecast where EIA publishes the same line. For the United States these are the main lines, with imports and exports as one net figure. For a PADD they are only the stocks of gasoline and distillate. BARREL stores the latest outlook only, so it is hidden for past dates.

### What it does not say

The forecast does not know about planned refinery work, new pipelines or trade policy.

**Seen before.** The first test results had been seen before the release calendar and the code were changed. The test was then run again. The gain over the simple rule was 17.6% both times for closing stocks, and 11.4% and then 11.1% for flows. EIA has shown transfers to crude oil supply on their own only since 2022. The months before are unknown, so the test of this line starts in 2022.

---

## 19. Nowcast and its ledger

**Question.** What will the next weekly report show?

The nowcast covers closing stocks (24 series) and refinery utilization (6 series). Code: `forecasting/nowcast.py`, `nowcast_train.py` and `ledger.py`.

### Why it can beat a one-week forecast

Both are about the same week. A one-week forecast is made when the last report comes out. The nowcast can wait until one hour before the next report. By then the whole week's weather is public, and so are most of its prices.

### How an estimate is made

1. The models of [section 17](#17-weekly-forecasts) get every input that is public now.
2. The three models that did best from 2015 to 2021 are averaged. Their weights are zero or more and add up to 1. They come from least squares on the same years, once for all series of a measure, without the largest 1% of moves. Weights below 5% are dropped.
3. A series uses this average if it beat the best simple rule by at least 2% in those years. Otherwise it uses the rule: no change, the five-year average change, or last year's change. As in section 17, the live estimate switches to the rule if the rule did better since 2022.
4. The five PADDs must add up to the United States. For utilization, the US figure is their average weighted by capacity.

```text
gap       = US change - Σ share × PADD change          share = 1 for stocks, capacity share for utilization
change*ᵢ  = changeᵢ - gap × wᵢ sᵢ ÷ Σ wⱼ sⱼ²            s = 1 for the US, -share for a PADD
wᵢ        = average squared miss of estimate i
```

An estimate that usually misses by more moves by more.

In the models trained on 30 December 2026, the average for stocks is 67% ridge regression and 33% gradient boosting. For utilization it is 60% gradient boosting and 40% random forest. One stock series and two utilization series use "no change".

**New models never replace an estimate that is already written down.** If the ledger holds one for the next report, new models start with the report after it. Until then the earlier models serve, with the inputs that they learned with. The model card names the first report, and the data screen says so too.

### Range and chance of a build

Both come from the nowcast's own misses over the last 260 weeks.

```text
range            as in section 17
chance of a rise = (number of past misses that would still leave a rise + 1) ÷ (n + 2)
```

The chance never reaches 0% or 100%, because the past does not prove that. BARREL calls the direction high confidence from 80%, medium from 65% and otherwise low. Beside it stands how often such calls were right since 2022.

### The ledger

A backtest can be repeated until it looks good. A forecast written down before the event cannot. The ledger keeps the second kind.

| Rule | Reason |
|---|---|
| Lines are added and never changed. A newer estimate is a new line. | Nothing can be improved afterwards |
| The ledger sets the time itself. A line made before the report is `prospective`. Any other line is `retrospective`. | Nobody can choose the label |
| If one report has several estimates, the last one before the report counts | One result for each report |
| The outcome is the figure EIA published first, not a later revision. If BARREL has no copy of it, the line says so and holds the current figure. | The first figure is what the market saw |
| Backtests never go in, and the two kinds never share an accuracy figure | Different evidence |

Each line ends with the SHA-256 hash of its own text, which includes the hash of the line before it. Changing, moving or removing a line breaks the chain. A third file records the length and last hash after each write, so cutting lines off the end also shows.

Somebody who rewrites all three files could still hide a change. The answer is the fingerprint, which is the hash of the newest checkpoint. Keep a copy elsewhere and compare it later.

BARREL writes to the ledger after each refresh that renews EIA's figures or the weather, and after each training of the forecasts or the nowcast. It adds the estimates for the next report, and the outcomes of earlier ones. You can also do this yourself, from the `backend` folder:

```text
python -m barrel.forecasting.nowcast                        print the estimates for the next report
python -m barrel.forecasting.nowcast --record               write them to the ledger before the report
python -m barrel.forecasting.ledger --seen FINGERPRINT      check the ledger against a copy you kept
```

The first 30 estimates date from 29 December 2026, for the report of the next day. The ledger says something about accuracy only after many reports.

### What it does not say

* There is no comparison with analyst surveys, because BARREL has no free source for them.
* The weekly report is itself an estimate from a sample. Part of every miss is noise in the report.

**Seen before.** The test years are not entirely fresh. The one-week forecast uses the same kinds of model, and its results since 2022 were already known.

---

## 20. Model monitoring

**Question.** Do the models still work as well as they did in the test, and when must they be trained again?

Code: `forecasting/monitoring.py` and `monitoring_market.py`. The check covers the weekly forecasts, the nowcast, the forward balance, fair value and the market signals. Nobody publishes a true regime or a true tightness, so for the signals it checks the age and the inputs, and gives the test that stands in for a miss.

| Check | What it compares | Unusual if |
|---|---|---|
| Recent misses | MAE over the last 26 reports, against the MAE from 2022 until then | It is at least 15% larger, and larger than in 95% of the earlier stretches of 26 reports |
| Ranges | Share of the last 52 outcomes inside the 80% range | It lies outside 80% ± 1.96 × √(0.16 × horizon ÷ 52), which is what luck explains |
| Inputs | The last 52 weeks of each input, against the years before | Its stability index is above 0.25, and above 95% of its own values since 2010 |

The population stability index (PSI) measures how far a distribution has moved:

```text
PSI = Σ (a - b) × ln(a ÷ b)          over five bins, each holding a fifth of the earlier weeks
a, b = share of the last 52 weeks, and of the earlier weeks, in the bin
```

Half a week is added to each bin, so that an empty one does not give an infinite result. The usual limit of 0.25 raises many false alarms with only 52 values. That is why each input is also compared with its own past.

Models need training again when one of these is true:

* Recent misses are unusual for all series of a measure together. For one series alone, an unusual miss is often chance.
* The models are more than a year old. The test never used an older one.
* Their inputs have changed in the code, or BARREL knows other release times for past reports.
* EIA has revised more than 5% of the past figures since training, each by more than a tenth of a typical weekly surprise.
* For the forward balance: the weekly models have been replaced, or EIA has revised figures in more than 5% of its lines.

Every model card also holds a fingerprint of each file of code that shapes the figures, and the versions of the main packages. The check names what has changed since. That alone is no reason to train, because the stored models still work. But a new training can then give other figures. A corrected comment or sentence does not count as a change (`core/provenance.py`).

The market signals follow the calendar, because their yearly models learn from whole years. They are due again when the first report of a new year is out, and overdue from February. The signals screen and the data screen then show the same note with the command, `.\train.ps1 -Only signals`. BARREL never trains them by itself.

Unusual inputs alone are not a reason. The forward balance has too few outcomes to compare recent misses. A new month is no reason to train it again: it starts from the newest reports by itself. Only its ranges and the choice of patterns stay as they were at training.

BARREL repeats the check after each refresh that renews EIA's figures or the weather, and after each training of the forecasts or the nowcast. You can also run `./train.ps1 -Check` in the project folder. It trains nothing.

**What it does not say.** The misses here come from backtests. Only the ledger holds estimates that were made before a report.

---

## 21. Weather

**Question.** How much heating and cooling did a region need, compared with normal?

**Inputs.** Daily heating and cooling degree days for each state, from the Climate Prediction Center (CPC) of the US National Oceanic and Atmospheric Administration. Data starts in 1991. Code: `connectors/weather.py`.

```text
heating degree days (HDD) = max(0, 65 °F - mean temperature)
cooling degree days (CDD) = max(0, mean temperature - 65 °F)

region = Σ state value × state population ÷ Σ state population
```

CPC weights each state's value by where its people live. BARREL weights the states by the population of the 2020 Census, for all years. The weights are in `data/reference/padd_weather_weights.json`. Alaska and Hawaii are not covered. A region stays empty on a day when states with more than 5% of its people are missing.

A week is the sum of Saturday to Friday, to match EIA's week. A day counts as public two days later, or on the date of the file where CPC is known to have published late.

Population is a poor guide for national distillate, because heating oil is mainly a Northeast fuel. That is why the weekly forecasts and the nowcast of US distillate use East Coast weather.

The analogs keep the national figure for US distillate, because a test gave no reason to change it. It replayed 703 weeks since the end of June 2013 with both kinds of weather. With East Coast weather, the error in what followed similar weeks fell by 0.6% for stocks. It rose by 1.1% for prices and by 0.3% for spreads. These are averages over the four horizons. None of the 12 single differences was a clear gain. The two methods also ask different questions: a forecast of stocks needs the weather that moves heating oil, and an analog compares the whole national market.

### Normal

Normal is the 1991 to 2020 average for each calendar day, smoothed over 31 days with triangular weights.

CPC's figures became colder than the official climate record in January 2020 in the West, and in June 2022 everywhere. Without a correction, US weather since June 2022 would look 3.6% too cold in heating demand and 11% too cool in cooling demand. BARREL therefore moves the normal to the level of CPC's figures at the time. The official record comes from the National Centers for Environmental Information (NCEI):

```text
normal of a month = NCEI's average for 1991 to 2020 + usual distance at the time
usual distance    = median of (CPC - NCEI) for that calendar month, over the five years around the date
```

The daily normals are shifted by the gap between this level and CPC's own 1991 to 2020 average for the month. From the middle of one month to the middle of the next, the shift follows a straight line. A region stays empty in a month in which CPC strays more than 1 °F from its usual distance. For the United States and the East Coast the limit is 0.5 °F.

### The normal of the time

That normal knows later years. Before 2021 it includes years still to come, and its correction looks up to two years ahead. A model that is tested on the past must not see that. So there is a second normal, which could have been worked out on each day:

```text
normal of the time = average of the same day in all years before, since 1991, smoothed over 31 days
                     + change in CPC's temperatures since those years
change             = mean over the last 12 months of [ (CPC - NCEI) - average of (CPC - NCEI) for that calendar month in the years before ]
```

The change is in °F. BARREL splits it into heating and cooling by their share in the normal of the day. A month of NCEI's record counts as public on the 10th of the next month, which is an assumption. After a sudden change at the source, this normal needs about a year to follow in full.

**Why 12 months.** BARREL tried 2 to 24 months, means and medians, and compared each month's departure from normal with that of NCEI's own record. With the mean of 12 months, the gap was smallest from 2005 to 2021, the years that decided. Since 2022 it was 0.33 degree days a day, against 0.57 without the correction. `tools/compare_methods.py weather` repeats the comparison for the means.

| Demand against normal, July 2022 to December 2026 | First normal | Normal of the time | Without a correction |
|---|---:|---:|---:|
| Heating, United States | −9.3% | −9.4% | −5.8% |
| Cooling, United States | +15.3% | +10.5% | +2.5% |
| Heating, West Coast | −6.0% | −5.8% | +3.2% |

For cooling the first two differ, because the normal of the time also holds the hot summers since 2020.

### Which method uses which normal

| Used in | Normal |
|---|---|
| Screens, scenarios, replay | The first one, 1991 to 2020 on CPC's level at the time |
| Weekly forecasts, nowcast, fair value | The normal of the time |
| Analogs | Their own: the average of the same weeks in the five years before, without a correction |

### What the correction changed

Until 30 December 2026, the weekly forecasts and the nowcast had no correction, and fair value used the first normal. All were then trained again on the same figures, with and without the change, and compared on the same past reports since 2022:

| | Change of the average miss | More than luck? |
|---|---:|---|
| Weekly forecasts, all 324 | −0.03% (better in 167, worse in 137) | No |
| Weekly forecasts of refinery utilization | −0.18% | Only 12 weeks ahead (p = 0.04) |
| Nowcast of closing stocks | −0.02% | No |
| Nowcast of refinery utilization | +0.15% | No |
| Fair value, test weeks since 2020 | Less than 0.1 cents a gallon (5.0 before and after) | No |

So the correction made no forecast clearly better or worse. BARREL uses it because the inputs, and the reasons beside each forecast, now describe the weather as it was. Fair value no longer knows later years, and its average miss did not change by a tenth of a cent. These results since 2022 had been seen before the choice, so they are weaker evidence.

### What it does not say

Degree days describe the need for heating and cooling, not fuel burned.

The normal of the time has two small gaps. The months that are left out were found with the record of all years, and NCEI's record is today's edition. [LIMITATIONS.md](LIMITATIONS.md#9-the-weather-history-has-breaks) shows how large the breaks in the weather history are.

---

## 22. Refinery process model

**Question.** What does a refinery make from a barrel of crude, and what changes when a unit stops?

**Inputs.** The capacity of each unit from EIA's Refinery Capacity Report, EIA's regional averages for 2025, and published yields for each kind of unit (`data/reference/refining_process.json`). Code: `refining/process.py`, `calibration.py`, `inputs.py` and `directory.py`.

This is a yield model, not a simulator. It solves no temperatures, pressures or catalysts. It keeps a volume balance:

```text
crude + bought feeds and hydrogen + processing gain = products + gas and coke that the plant burns
```

The gain comes from the units, and the products from the streams between them. So the balance tests one against the other.

### How a run works

1. The crude unit splits the crude into eight cuts, from propane to vacuum residue. The shares come from the assay of the crude.
2. Vacuum residue goes to the asphalt plant and the coker. What they cannot take is sold as fuel oil. Coker yields follow the carbon residue of the feed.
3. The hydrocracker and the catalytic cracker share the gasoil.
4. Heavy naphtha goes through the reformer. Butylenes and part of the propylene become alkylate.
5. The model blends one average gasoline within a limit for octane and one for vapor pressure. Naphtha that does not fit is sold.
6. Kerosene and diesel-range oil split into jet fuel and diesel by the share that the region had in 2025.

The crude unit runs what you ask for. No other unit takes more than the highest load that it can hold. If feed is still waiting, the answer names that unit as a bottleneck. On the screen you can change the crude run, the crude, the split between gasoline and diesel, each unit and every other setting.

### What stands in for one plant

EIA reports the capacity of each unit. It does not report what one plant runs, so BARREL estimates the rest:

| Not public for one plant | What BARREL uses |
|---|---|
| Crude run | Capacity × the latest weekly utilization of its PADD |
| Crude | The average crude of its refining district, moved towards light or heavy crude until it holds the residue that the coker and the asphalt plant need. All sites of a district together still run its average crude |
| Unit loads and share of jet fuel | The averages of its region |
| Bought feeds | The gasoil that its crackers lack for a usual load. Nothing else, until you enter it |

All results for one plant are therefore ESTIMATED. Capacity stays REPORTED. A site that has closed since EIA's list is left out of the totals.

### When a unit stops

```text
crude not run = crude cut of the unit × feed that finds no home
```

BARREL first runs the plant with every unit, then takes the lost capacity away. Other units take over up to a quarter of the gap between their usual and their highest load. The plant stops buying gasoil before it cuts crude. What still has no home is sold unfinished or as fuel oil.

**Example.** A plant of 300 kb/d with the average units of the Gulf Coast, at full crude capacity, in kb/d:

| Unit that stops | Crude | Gasoline | Diesel | Jet fuel |
|---|---:|---:|---:|---:|
| Catalytic cracker | −74 | −64 | −27 | −9 |
| Hydrocracker | −17 | −3 | −16 | −5 |

So the loss of a catalytic cracker hits gasoline most, and the loss of a hydrocracker hits diesel. How far a plant cuts crude is mostly judgement. [SCENARIO_ASSUMPTIONS.md](SCENARIO_ASSUMPTIONS.md#3-refinery-process-model) gives the values and their ranges.

### How the model is tested

For each region and year since 2011, the model gets what EIA reports as input: crude run, feed of the main units, gravity and sulfur of the crude, and bought feeds. Its yields then stand against EIA's. The settings come from 2025, so that year proves nothing. The months after it are the test. No setting is moved to fit it.

Average miss over the five PADDs in January to September 2026, in barrels from 100 barrels of crude:

| | Gasoline | Diesel and heating oil | Jet fuel |
|---|---:|---:|---:|
| Process model | 1.0 | 1.0 | 0.8 |
| US average yields used for every PADD | 2.2 | 3.3 | 4.0 |
| The PADD's own yields of a year earlier | 1.1 | 0.6 | 0.6 |

For six refineries the owner publishes yields. There the model missed diesel and jet fuel together by 5.1 points on average and by 7.8 at worst. This test is weaker: these figures led to two of the rules for single plants, on the crude of the plant in Hawaii and on plants without a vacuum unit. No setting was fitted to them. The tab "Calibration" shows every region and year.

### What it does not say

* It does not state the output of a single refinery. Expect a miss of five points or more there.
* It is no forecast of next month's yields. Last year's own yields are closer for diesel and jet fuel. Use the model to see what a change in units, crude or runs does.
* It makes too little fuel gas: 2.4 barrels from 100 barrels of crude in 2025, where EIA reports 3.9. It sells too much propane, butane and naphtha instead.
* It fits four small districts poorly, above all New Mexico. A few sites set their yields.

---

## 23. Refinery margin

**Question.** What is left of a barrel when the crude and the bills are paid?

**Inputs.** Volumes from [section 22](#22-refinery-process-model), prices from [section 14](#14-prices-spreads-and-cracks), and costs from company reports, tariffs and EIA's outlook. Code: `refining/economics.py`.

```text
gross product worth = Σ product × price
gross margin        = gross product worth - crude - transport of crude - other feeds
contribution margin = gross margin - renewable fuel credits - costs that move with throughput
cash margin         = contribution margin - costs that stay when the plant slows down
```

* **Products** are priced at the hub of the region: New York Harbor, the Gulf Coast or Los Angeles. For the Midwest and the Rocky Mountains the Gulf Coast price stands in.
* **Products without a public price** get a stand-in, such as a share of the Brent price for fuel oil. Each one is marked ESTIMATED, has a range, and can be replaced by your price.
* **Crude** costs WTI plus the average gap between WTI and what refiners in the region paid over the last 12 months that EIA has published. That gap includes transport, so BARREL takes a typical tariff out and shows it on its own line. Other crudes cost more or less by EIA's import prices for each gravity.
* **Renewable fuel credits (RINs)** count for every barrel of gasoline and diesel, because the spot prices contain them. The value is the one that Valero worked out for its latest quarter. Of all costs, this one moves the margin most: see [SCENARIO_ASSUMPTIONS.md](SCENARIO_ASSUMPTIONS.md#4-refinery-margin).
* **Running cost** comes from company reports for 2025. BARREL takes the energy prices of 2025 out of it and puts today's in. About a quarter moves with throughput. So an outage raises the cost of the barrels that are left.

Four views stand beside the margin:

* the effect of a move in each price
* the same plant on other crudes
* simple and complex plants side by side
* the gross margin of the same run at the prices of past months.

**What it does not say.** This is not the profit of a refinery. Freight to the buyer, premium grades, hedges, taxes, interest and investment are left out. The prices are those of one day, and the volumes are estimates. On the public website, US averages of the month take the place of the spot prices ([section 14](#what-the-public-website-shows-instead)).

---

## 24. Gasoline specifications

**Question.** Which gasoline may be sold where, on which day? And can this blend be delivered there?

**Inputs.** Two files made by hand from federal and state rules, EPA's waivers and pipeline documents: `gasoline_specs.json` holds the rules, and `gasoline_spec_areas.csv` the counties of each rule since its first day. Code: `analytics/specs.py` and the `specs_*.py` files beside it.

The main limit is the *Reid vapor pressure* (RVP, in psi): how easily the gasoline evaporates. In summer it must be low.

### How the rules combine

1. The federal limit of 9.0 psi holds in summer in every county of the lower 48 states. Local rules come on top, and **the strictest one in season wins.**
2. **A federal waiver lifts federal enforcement only.** A state rule stands until the state acts. Where nobody could find out what the state did, the limit is unknown.
3. Gasoline with 10% ethanol may have 1 psi more where the rules allow it. Blends of up to 15% get the same only if every rule in season says so.
4. **An unknown limit still says something.** If a state either kept 9.0 psi or followed EPA to 10.0, a blend at 9.0 is legal and one at 10.5 is not. The answer is "unknown" only between the two.

### Four layers that never mix

| Layer | What it holds | Effect on the legal answer |
|---|---|---|
| Federal | RVP season, reformulated gasoline (RFG), sulfur, waivers | Decides |
| State | Lower limits, own recipes (California, Arizona), winter oxygen, ethanol rules | Decides |
| Date along the chain | Refineries, terminals and stations change on different days | You choose the level |
| Pipeline | The grades that an operator publishes | None. It is commercial practice and stands on its own |

**The answer for a blend** is "no" if one check fails, "unknown" if none fails but one cannot be decided, and otherwise "yes". Each check names its rule and source. If you do not give a pressure after ethanol, BARREL works with a range, because ethanol does not add the same to every base.

**BARREL never infers a pipeline's grade from the law.** For Wolverine, Badger and Olympic it found no public grades, so their answer is "unknown". Where a document names a grade but no dates, as Colonial's does, the grade counts for the federal season only.

### How split the market is

An *area* is a group of counties in one state with the same limits on every day of a year. A *grade* is what a supplier has to make, such as ordinary summer CBOB or summer RBOB. BARREL counts the grades that each PADD needs on each day. The demand behind a grade is EIA's yearly demand by state, split by the population of the counties, so it is ESTIMATED.

**Example.** On 15 July 2027, terminals need 9 different grades. The Gulf Coast alone needs 5. In winter most of them merge into one.

### What it does not say

* It is no legal advice. The rule file was checked on 29 December 2026, and the screen lists what could still change.
* In winter the pressure classes of the standard ASTM D4814 apply. Their table is not public, so BARREL counts winter gasoline as one grade. The true number is higher.
* A view of a past date hides rules and waivers that were not yet public. It does not know rules that nobody wrote down, and says so.

---

## 25. Scenarios

**Question.** What happens to stocks if something changes, and what would close the gap?

**Inputs.** Weekly stocks, monthly balances and movements, EIA's yields, and the assumptions that you set. Code: `scenario/engine.py`, `baseline.py`, `shocks.py`, `responses.py` and `evidence.py`. [SCENARIO_ASSUMPTIONS.md](SCENARIO_ASSUMPTIONS.md) lists every assumption.

The model has five regions and four products: gasoline, distillate, jet fuel and crude oil. It moves day by day, for 120 days unless you choose another length. Everything is hypothetical, so results carry the class SCENARIO.

```text
closing stocks = opening stocks + supply lines - disposition lines + unmet demand
```

Stocks are never moved directly. Every change goes through a line of the balance. After each run, BARREL rebuilds every closing stock from the lines and compares.

### The baseline

**Stocks** start at the latest weekly report. For 12 weeks they follow the weekly forecasts of [section 17](#17-weekly-forecasts). After that comes the average change over the same weeks of the last five years.

**Flows** start from the average of the latest three months and move with the season. In a test from 2012 to 2026, three to six months ahead, this missed by 22% less than the latest month alone, and for movements between regions by 10% less. The two methods do not agree exactly, so one line, the "balancing term", takes up the difference. It is the same with and without a shock.

### The shocks

Up to 12 shocks can run together. There are 12 kinds:

| Part of the market | Shocks |
|---|---|
| Refining | Outage of a refinery, outage of one unit, lower utilization, switch of the gasoline grade |
| Movement and trade | Cut of a movement, import cut, import delay, export change |
| Demand | Demand change, cold snap |
| Several at once | Hurricane, general change of supply |

Three rules hold:

* **A lost barrel of crude reaches products only through yields.** 300 kb/d of lost crude runs is never 300 kb/d of lost gasoline.
* **A change of a movement changes both ends.** Barrels that do not leave the Gulf Coast stay in its tanks.
* **Nothing is lost twice.** If two shocks hit the same plant or flow, BARREL stops at what is there and says so.

**Example, 30 December 2026.** A Gulf Coast refinery of 300 kb/d stops for 14 days. It would have run full, like the region. EIA's yields for January turn 4.20 MMbbl of crude into the loss of each product:

| | Yield | kb/d | MMbbl in 14 days |
|---|---:|---:|---:|
| Gasoline | 44.6% | 134 | 1.87 |
| Distillate | 31.6% | 95 | 1.33 |
| Jet fuel | 10.3% | 31 | 0.43 |

### Who goes short

Without further choice, the region's own tanks cover the loss. "Share the loss with buyers" passes it on instead. After some days, shipments to other regions and exports fall as well. Exports fall about twice as hard, because they did so after six large losses since 2005. In the example, 1.23 MMbbl less goes to other regions and 1.72 MMbbl less goes abroad.

### How the market responds

BARREL suggests up to five kinds of help: more imports, more from another region, higher runs elsewhere, fewer exports and, if you switch it on, lower demand. Each one

* starts after a delay and builds up
* stops at a limit: half of the room between the baseline and the most helpful month of the last five years at that time of year. Fuels that share a route share its room
* works only while stocks are below the baseline.

All of them together close a gap at the speed of the past. BARREL measured it: in the median market, extra supply made up 60% of a loss within the next month. You can change each response or enter your own.

### The floor

Nobody publishes how much oil the tanks of a region need in order to work. BARREL uses the lowest weekly level since 2010. Below it, the model counts unmet demand. If crude runs out, refineries run less, and every product falls with them.

### Range, and what matters most

* **The band** comes from 500 runs. Each draws the uncertain assumptions from their ranges and takes one past error of the baseline from the same time of year. Eight in ten runs lie inside. The sizes and lengths that you enter stay fixed.
* **The ranking** "What matters most" moves one assumption at a time to both ends of its range.

In the example, the gap in Gulf Coast gasoline is 1.14 MMbbl, with a band from 0.74 to 1.74. The baseline itself can be wrong by 4.2 MMbbl that far ahead. So a gap of this size may not stand out in the weekly data, and the screen says so.

### How the engine did on past losses

BARREL ran five past losses of Gulf Coast refining again: Harvey (2017), Laura (2020), the freeze of February 2021, Ida (2021) and the cold of December 2022. The engine knew what was public the day before, and how far runs then fell. Largest gap in stocks, average of the five, in MMbbl:

| | Engine | Reality |
|---|---:|---:|
| Gulf Coast gasoline | 8.9 | 8.1 |
| US gasoline | 13.5 | 12.1 |
| East Coast gasoline | 6.2 | 3.5 |
| Gulf Coast distillate | 6.4 | 7.2 |
| US distillate | 7.3 | 14.5 |

Averages flatter the engine. In a single event it showed between a quarter of the real gap (US distillate in December 2022) and almost three times as much (East Coast gasoline in February 2021). To see each one, run `python -m barrel.scenario.track_record` in the `backend` folder.

### What it does not say

* **There are no prices in the model.** In a real shortage, prices would change demand, imports and runs.
* **Help can fail to come.** In spring 2022, East Coast distillate stocks fell to a low while imports and receipts fell too and Gulf Coast exports rose. Switch the responses off to test such a market.
* The crude build after an outage is too high. In six past losses, crude stocks rose by only 38% of the crude that was not run.
* Regions are single points. A shortage inside a region does not show.
* Every event is hypothetical. The model knows nothing about how a site works or fails.

---

## 26. Reverse stress tests

**Question.** How large must a change be before stocks reach a level that you choose?

Code: `scenario/reverse.py`. A steady change of x kb/d moves stocks by x thousand barrels on each day. So one equation answers all five questions:

```text
x = distance between stocks and target (thousand barrels) ÷ days since the change began
```

| Question | Which day decides |
|---|---|
| How much supply can the region lose? How much extra demand can it absorb? | The day with the smallest x |
| How much extra supply does it need to stay at the target? | The day with the largest x, once the target counts |
| Which import rate, or how much more production, does it need by a date? | The last day |

For gasoline demand, ethanol covers its share, because it is not part of gasoline stocks. For a target in days of supply, extra demand also raises the target.

**The engine checks the answer.** BARREL turns it into an ordinary scenario and runs it. Stocks must touch the target within 5 thousand barrels. If a limit of the engine breaks the equation, the engine searches for the answer itself, and the screen says so.

**Example, 30 December 2026.** East Coast distillate stocks were already below their five-year low, so the target is the lowest level on record, 19.3 MMbbl. For a loss of 30 days from 1 January:

```text
loss of supply = (26,455 - 19,318) ÷ 30 = 238 kb/d          80% range: 121 to 355
```

**What it does not say.** The change is the same on every day, and real losses are not. The first answer has no response of the market. A second one shows how much larger the loss could be with the responses that BARREL suggests.

---

## 27. Network: the cheapest way to supply five regions

**Question.** Could the same barrels have reached the same regions for less, and what is one more barrel worth in each?

**Inputs.** EIA's movements and imports of one month, and the transport costs of `data/reference/logistics.json`. Code: `scenario/network_lp.py`, `network_data.py` and `network_report.py`. It covers gasoline, distillate, ULSD and jet fuel.

This is a linear programme, solved with HiGHS:

```text
minimise    Σ cost of a trip × barrels
            + fuel credits and price at the origin, for foreign barrels
            + cost of changing stocks, exports or refinery output + penalty × unmet demand

subject to  every region receives the net volume that it received in the month, plus demand that you add
            no flow is above its limit, or below what only that route can deliver
            all imports of a region together stay within their highest month
```

* **Limits** are the highest month of five years, or the room in a published capacity if that is less. The highest month is a record, not a capacity.
* **Barrels that cross a border both ways stay.** They serve different places. A model that cancelled them would find a saving that is not real.
* **The month as it happened meets every rule.** So the model can never cost more than the month, unless you change the rules.

**Shadow prices.** The shadow price of a region is the change in total cost for one more barrel of demand there. Read the other way, it is what one more barrel would save. A negative one means that the extra barrel has to move on. The solver gives it, and BARREL checks it: it adds and removes 1 kb/d and solves again. **It is a result of this model, not a market price.**

**Checks without the solver.** After each solution BARREL adds up the cost flow by flow, tests every rule from the flows alone, and works out the same cost from the shadow prices. If both ends agree, no cheaper pattern exists.

**Example.** The trips that supplied distillate in September 2026 cost about $117.5 million at the costs of December 2026. The cheapest pattern costs $108.7 million, 7.5% less.

**What it does not say.** The gap is not a mistake of the market. It measures what the model leaves out: contracts, line space, grades, prices at the origin, places inside a region, and timing. Costs are today's for every month. The model sees one month alone and plans no stocks.

---

## 28. Marginal barrel

**Question.** Where does the next barrel come from, what does it cost when it lands, and when does it arrive?

Code: `scenario/marginal.py`. You choose the destination, the grade, the volume, the dates and the ways of transport.

```text
landed cost = price at the origin + transport + terminal + handling + interest + losses
              + quality + duty and fees + other
arrival     = order date + wait to load + travel + unloading
```

* **Each cost line** is a fixed amount plus a share of the cargo's price. Losses, insurance and interest grow with the price. So BARREL can solve exactly for the price at the origin below which an option would win.
* **The volume** that a route supports is its highest month in five years less what moved last. This is history, not an offer.
* **The grade.** For gasoline, BARREL asks the rules of [section 24](#24-gasoline-specifications) whether the grade may be delivered on the day it lands. For other products it says "not checked".
* **Rank.** Options that arrive in time, may be delivered and have room are ranked by landed cost. BARREL fills your volume from the cheapest up. The marginal barrel is the last one needed.

**No price, no rank.** Published prices exist for New York Harbor, the Gulf Coast and Los Angeles only. Any other origin is listed with the cost of its trip and a hypothetical price beside it. It joins the ranking when you accept that price or type your own.

**Confidence** follows a fixed score. An estimated freight lowers it, and so does a tariff that could not be confirmed. The same holds for a price that is old, hypothetical or for another grade, a foreign ship that needs a waiver, a wide range of the trip's cost, a missing cost line, and a route that has hardly been used. The reasons stand beside the word.

**What it does not say.** This is a worked example, not a quote. Nobody has offered the barrels. The price will move before they land, and freight and line space change every day.

---

## 29. Historical replay

**Question.** What could somebody have known in that week?

Code: `analytics/replay.py`, `events.py` and `decisions.py`. The replay moves week by week through stocks, balances, movements, prices, weather and documented events. It has two modes:

| Mode | What it shows |
|---|---|
| Blind | Only what was public when EIA published the report of that week |
| Research | Every figure in the week it describes. That is hindsight, and the screen says so |

**How blind stays blind**

* Averages, ranges and alerts use earlier data only. Alerts are worked out again for each week.
* Monthly figures are the newest month that EIA had released, about two months back.
* A price counts as public three working days later, so blind prices run about a week behind.
* The scale of a chart or of a line on the map uses only what was known so far. A scale can give away a peak.
* An event appears on the day it became public, under a plain title such as "Severe cold". Its name, end and summary stay hidden, because they can give away the result. A fact appears when its source came out.

Tests change everything that came out later and check that nothing visible moves.

**Your calls.** In blind mode you can write down which way a figure will move, 1 to 26 weeks ahead. The entry never changes. BARREL works out the result only when you reveal it. The score compares you with "no change" and with the usual change for the season. It leaves out a call for a week whose future you had already seen.

**What it does not say.** The figures are today's revised ones on their original release dates. It is a replay of revised history, not a true point-in-time replay. Somebody chose the events later, because they turned out to matter.

---

## 30. Market autopsy

**Question.** What did one event or large move do to the market, and what supports a cause?

Code: `analytics/autopsy.py`, `autopsy_paths.py` and the files beside them. You can start from one of 149 documented events or from a large move in the data (`analytics/moves.py`).

**The expected path** answers "is this more than the season and the usual noise?":

```text
expected path = level before the event + usual change for the time of year
                (the middle one of 25 earlier paths: the same weeks one to five years before, two weeks either side)
band          = held 80% of the misses that this method made in the five years before the event
abnormal      = at least twice as far from the path as the edge of the band, and large enough to matter
```

Nothing after the starting week goes into the path or the band.

**Ten steps:** conditions before, first changes, production, movements, stocks, prices, other regions, lead and lag, signals at the time, and recovery. Each one keeps three things apart:

| Column on the screen | What it may hold |
|---|---|
| What the data show | Figures, and dated statements with a source |
| What they may mean | A reading by a fixed rule, always worded as a possibility |
| What supports a cause | A source that names a cause, or a comparison between places. If there is neither, the step says so |

**Lead and lag** compares weekly changes without their season over the five years before the event, at shifts of up to six weeks. It is association and never shows that one figure drives another.

**What it does not say.** Many figures move together, so ten abnormal figures are not ten pieces of evidence. By chance alone, about one price in ten passes the test. A late week of the band rests on about five independent years.

---

## 31. Morning brief

**Question.** What changed in the latest report, and how unusual is it?

Code: `analytics/brief.py` and the `brief_*.py` files beside it. The brief stands on the screen "Overview". It ranks about 130 measures by one rule, so that a small market can come before a big one:

```text
surprise = (change of the week - usual change) ÷ usual spread          a robust z-score, as in section 7
rank     = share of the last 520 weeks with a surprise at least as large in the same series
```

The usual change is the middle one of the same weeks in five years, two weeks either side. A rank of 7% reads as "about 1 week in 14".

* **Size counts too.** A change must reach 0.14 MMbbl, 20 kb/d, 1 point of utilization, 5 points of tightness, 1 c/gal or $0.50/bbl.
* **One line for one piece of news.** The country and a region that move the same way share a line. So do output that follows refinery runs and a tightness score that follows stocks.
* **The first sentence says how busy the report was.** In the report for 18 December 2026, 2 of 94 weekly measures moved further from usual than in nine weeks out of ten. A normal week has about 8.
* **Contributing lines** are arithmetic. They add up to the change and say nothing about a cause.
* Around the list stand levels far from normal, monthly movements, forecasts that moved, events of the last six weeks, reports that are due, and your watchlist.

You can save the brief as an HTML page that prints cleanly.

**What it does not say.** An unusual change is no cause and no forecast. Among 130 measures, a few look unusual in any week.

---

## 32. The map

**Question.** What is data on the map, and what is a drawing?

One map has four modes. Changing the mode keeps the place, the product, the date and the scenario.

| Mode | Shows |
|---|---|
| Hex World | The country as a model of hexagons: terrain, plants, tanks and ships |
| Terminal | A plain map with true coasts and borders, sites and pipelines |
| Fundamentals | One measure, with one colour for each reporting region |
| Flows | Movements between regions, sea lanes and pipelines |

Every layer that shows data says whether it is observed (a source reports it), estimated (a model made it) or illustrative (drawn to help the reader). Many mix the two:

| Drawing | From data | Illustration |
|---|---|---|
| Refineries | Place, crude capacity, and which units the plant has | How the units stand, tanks and flare. Lamps follow the utilization of the whole region, not of the plant |
| Tanks of a region | Reported stocks against the range of ten years | The place. The tanks stand for the whole region |
| Movements between regions | The monthly volume, as the width of the band | The path. EIA does not report a route |
| Imports and exports | The monthly volume | The sea lane |
| Ships | How many: each stands for the same volume, which the legend names | Each single ship. None is a real vessel |
| Pipelines, terminals, ports, docks | The place, from public maps. Movement in a line only where a source states the direction | Nothing |
| Pumpjacks | One for each 100 kb/d of the crude output of a basin | The place inside the basin |
| Hexagons | Ground cover and height. In "Fundamentals", the colour of the whole region's figure | A hexagon has no market figure of its own |

Results of a scenario and the options of the marginal barrel are drawn as estimated. [LIMITATIONS.md](LIMITATIONS.md#11-the-map-dates-positions-and-drawings) gives the date of each layer.

---

## 33. Research assistant

**Question.** Where does an answer in plain words come from?

Code: `assistant/`. The assistant is a grammar with fixed word lists, not a language model:

1. It reads products, regions, measures, dates and sizes from the question. It corrects spelling against the words it knows, and says so.
2. Fixed rules pick one of about 50 tools. A tool calls the same functions as the screens.
3. If a part is missing, it asks for that part. If no tool fits, it says that it cannot answer.

* **Every figure carries a reference** to its series, balance line or calculation. The answer names the tool, its inputs, and which inputs came from the question, from the screen or from a default.
* **Nothing in a question is run.** Tools receive names from a list, numbers and dates. There is no SQL and no shell.
* **Some questions are refused.** Asked how to damage, enter or stop a real site, it says no before it chooses a tool.

**An optional language model** can help to choose a tool. It is off unless you connect one yourself: set `BARREL_ASSISTANT_MODEL=on` and `BARREL_ASSISTANT_MODEL_URL` in the environment before you start BARREL (`assistant/model.py` describes the format; `.env` is not read for these two). It gets the question and the list of tools, and only when BARREL's own rules find no tool. It sees no data, writes no part of the answer, and its choice passes the same checks.

**What it does not say.** It answers only what its tools cover. It reads up to 400 characters. It can misread a question about a refinery in one region and stocks in another ([LIMITATIONS.md](LIMITATIONS.md#18-the-morning-brief-and-the-assistant)).

---

## 34. Where to find the code and its tests

Code is in `backend/barrel/` and tests are in `backend/tests/`. Every path of the API starts with `/api`. While BARREL runs, `http://127.0.0.1:8787/api/openapi.json` lists all paths. The port is 8787 unless you set `BARREL_PORT`. Commands that start with `python` need the project's own Python, `.venv/Scripts/python.exe`.

To check the examples of sections 3 and 8, open these two addresses:

```text
http://127.0.0.1:8787/api/balance?product=DISTILLATE&region=P1&freq=M&at=2026-09-30&periods=1
http://127.0.0.1:8787/api/balance/attribution?product=DISTILLATE&region=P1&freq=M&at=2026-09-30&versus=average
```

| Section | Code | API path, after `/api` | Tests |
|---|---|---|---|
| 1. Point in time, calendar | `store/repo.py`, `core/calendar.py` | `/meta`, `/series`, `/lineage`, `/data/revisions` | `test_calendar.py`, `test_api_core.py`, `test_data_ops.py` |
| 2. Units | `core/units.py`, `ingest/normalize.py` | | `test_units.py` |
| 3 to 6. Balance | `analytics/balances.py`, `ingest/checks.py` | `/balance`, `/balance/detail`, `/balance/export.csv` | `test_balances.py`, `test_ingest.py` |
| 7. Seasonal comparison | `analytics/seasonality.py`, `analytics/definitions.py` | `/seasonal`, `/seasonal/history`, `/inventory/heatmap` | `test_seasonality.py`, `test_definitions.py` |
| 8. Stock changes | `analytics/inventory.py`, `analytics/balances.py` | `/inventory/reading`, `/inventory/same-week`, `/balance/waterfall`, `/balance/attribution` | `test_inventory_detail.py`, `test_balances.py` |
| 9. Tightness | `analytics/tightness.py`, `tightness_context.py`, `signal_features.py` | `/signals/tightness`, `/signals/tightness/board` | `test_tightness.py`, `test_tightness_context.py`, `test_signal_features.py` |
| 10. Alerts | `analytics/anomalies.py` | `/signals/anomalies` | `test_anomalies.py` |
| 11. Regimes | `analytics/regimes.py`, `train_signals.py` | `/signals/regimes` | `test_regimes.py` |
| 12. Analogs | `analytics/analogs.py`, `train_signals.py` | `/signals/analogs` | `test_analogs.py`, `test_signals.py` |
| 13. Flows | `analytics/flows.py`, `flow_data.py`, `flow_sankey.py`, `flow_routes.py` | `/flows/network`, `/flows/sankey`, `/flows/corridor`, `/flows/dependency`, `/flows/trade` | `test_flows.py` |
| 14. Prices | `analytics/pricing.py`, `price_import.py` | `/prices/board`, `/prices/spreads`, `/prices/history`, `/prices/import` | `test_pricing.py`, `test_price_import.py`, `test_api_prices.py` |
| 15. Arbitrage | `analytics/arbitrage.py`, `scenario/logistics.py`, `connectors/treasury.py` | `/prices/arbitrage`, `/prices/arbitrage/tariffs` | `test_arbitrage.py`, `test_seds_treasury.py` |
| 16. Fair value | `analytics/fairvalue.py`, `train_fairvalue.py` | `/prices/fair-value` | `test_fairvalue.py` |
| 17. Weekly forecasts | `forecasting/targets.py`, `features.py`, `models.py`, `validation.py`, `train.py`, `weekly.py` | `/forecast/targets`, `/forecast/fan`, `/forecast/validation` | `test_forecasting_features.py`, `test_forecasting_models.py`, `test_forecasting_validation.py`, `test_forecasting_api.py` |
| 18. Forward balance | `forecasting/forward.py`, `forward_train.py`, `steo.py` | `/forecast/forward-balance` | `test_forecasting_forward.py` |
| 19. Nowcast and ledger | `forecasting/nowcast.py`, `nowcast_train.py`, `ledger.py` | `/nowcast`, `/nowcast/history`, `/ledger` | `test_nowcast.py`, `test_nowcast_api.py`, `test_ledger.py` |
| 20. Model monitoring | `forecasting/monitoring.py`, `monitoring_market.py`, `core/provenance.py` | `/monitoring` | `test_monitoring.py`, `test_monitoring_market.py`, `test_provenance.py` |
| 21. Weather | `connectors/weather.py`, `core/normals.py` | | `test_weather.py` |
| 22. Process model | `refining/process.py`, `calibration.py`, `inputs.py`, `directory.py` | `/refineries`, `/refining/run`, `/refining/compare`, `/refining/parameters`, `/refining/calibration` | `test_refining_process.py`, `test_refining_calibration.py`, `test_refining_directory.py`, `test_api_refining.py` |
| 23. Refinery margin | `refining/economics.py` | `/refining/economics` | `test_refining_economics.py` |
| 24. Gasoline specifications | `analytics/specs.py`, `specs_*.py` | `/specs/map`, `/specs/area/{id}`, `/specs/compatibility`, `/specs/calendar`, `/specs/changes`, `/specs/fragmentation` | `test_specs.py`, `test_api_specs.py` |
| 25. Scenarios | `scenario/engine.py`, `baseline.py`, `shocks.py`, `responses.py`, `evidence.py`, `results.py` | `/scenario/run`, `/scenario/compare`, `/scenario/templates`, `/scenario/options`, `/scenario/saved` | `test_scenario_engine.py`, `test_scenario_history.py`, `test_scenario_rules.py`, `test_scenario_meetings.py`, `test_scenario_api.py` |
| 26. Reverse stress tests | `scenario/reverse.py` | `/scenario/reverse` | `test_scenario_reverse.py` |
| 27. Network | `scenario/network_lp.py`, `network_data.py`, `network_report.py` | `/network/assumptions`, `/network/optimize` | `test_network_lp.py`, `test_api_network.py` |
| 28. Marginal barrel | `scenario/marginal.py`, `logistics.py`, `specification.py` | `/marginal/options`, `/marginal/run` | `test_marginal.py`, `test_api_network.py` |
| 29. Replay | `analytics/replay.py`, `events.py`, `decisions.py` | `/replay/frames`, `/replay/decisions`, `/events` | `test_replay.py`, `test_events.py`, `test_decisions.py`, `test_api_replay.py` |
| 30. Autopsy | `analytics/autopsy*.py`, `moves.py` | `/autopsy/{event_id}`, `/events/moves` | `test_autopsy.py`, `test_autopsy_paths.py`, `test_moves.py` |
| 31. Morning brief | `analytics/brief*.py`, `watchlist.py` | `/brief`, `/brief/forecasts`, `/brief/export.html`, `/watchlist` | `test_brief.py` |
| 32. Map | `analytics/map_data.py`, `map_events.py`. Drawing: `frontend/src/map/` | `/map/...` | `test_map.py`, and the tests beside each layer in `frontend/src/map/` |
| 33. Assistant | `assistant/` | `/assistant/ask`, `/assistant/examples` | `test_assistant.py`, `test_assistant_trips.py`, `test_safety.py` |

### Which models are fitted, and when

| Models | When to fit them | Stored in |
|---|---|---|
| Fair value | Automatic, after each refresh that renews EIA's figures or the weather | `data/models/fairvalue/` |
| Alerts (combinations), regimes, tests of analogs and scores | Once a year, in January. The signals screen says when they are due | `data/models/signals/` |
| Weekly forecasts, nowcast | At least once a year, or when [section 20](#20-model-monitoring) asks for it | `data/models/weekly/`, `data/models/nowcast/` |
| Forward balance | With the weekly forecasts, because it is tested with them. A new month alone is no reason | `data/models/forward/` |

Scenarios, reverse stress tests, the network, the marginal barrel and the process model store no fitted model. They calculate when you ask. The process model needs one table of EIA series beside the dataset, `data/models/refining/`, which `python -m barrel.refining.inputs` makes again.

Only the first is automatic. For the others, run `./train.ps1` in the project folder, or `python -m barrel.training` in the `backend` folder. Between trainings, BARREL applies the stored models to each new week. The models of one stage go live together or not at all: a training that fails leaves the earlier ones in use. Every training ends by writing [MODEL_VALIDATION.md](MODEL_VALIDATION.md) again.

Models are stored as numbers in JSON, Parquet and NumPy files, with the dataset version and the training date. Every random step starts from a fixed seed. `tools/repeat_training.py` trains a second time and compares every figure. BARREL keeps the five newest versions of the dataset, so you can repeat a training on the same data only while its version is still there.

---

## 35. Limits to keep in mind

These limits touch almost every result above. [LIMITATIONS.md](LIMITATIONS.md) gives their size.

* **Revised data.** Every test and every view of the past uses today's figures with the original release dates. A model that ran in real time would have seen less accurate data.
* **Demand is implied.** Product supplied is EIA's balancing item. Errors in any other line end up in it.
* **Weekly regional balances have one implied line.** EIA publishes no weekly regional demand, exports or movements.
* **Normal means five years.** Most comparisons rest on 25 values. Neighbouring weeks are alike, so these hold less information than 25 separate facts.
* **Some prices and costs are missing.** BARREL has no current ship freight, no price of pipeline space, no renewable fuel credits (RINs) and no forward curve. It leaves them empty or asks you for them.
* **Links are not causes.** Signals, regimes, analogs, fair value and the autopsy describe what has gone together in the past.
* **"What if" answers rest on assumptions.** The speed of the market's response, the crude that a plant cuts in an outage and freight on the water have no public source. [SCENARIO_ASSUMPTIONS.md](SCENARIO_ASSUMPTIONS.md#the-weakest-assumptions) names the weakest ones.
* **No price reacts.** Scenarios move barrels, not prices.
* **One refinery is an estimate.** Only its capacity is reported.
