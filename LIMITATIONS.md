# Limitations: what to know before you rely on a figure

BARREL uses free public data only. Such data describes regions well. It says little about single pipelines, terminals, refineries or deals.

Five limits can change a decision:

* **Weekly figures are first estimates.** EIA's monthly report follows about two months later and often differs. Since 2021 the average gap for US distillate has been 3% in demand, 5% in exports and 2% in stocks.
* **The forecasts are tested only on past data.** One week ahead, the average miss of the typical forecast was about 6% smaller than that of a simple rule. Twelve weeks ahead it was 13% to 20% smaller, depending on the rule. The record of estimates that were written down before a report began on 29 December 2026, and none of them had an outcome yet.
* **Nothing in BARREL predicts prices.** No fair-value model beat "no change". The market signals say nothing reliable about later prices.
* **Prices are published assessments, not offers.** Freight and fees in BARREL are your own figures or estimates.
* **"What if" answers rest on assumptions.** How fast the market responds, how a plant reacts to a lost unit and what a ship costs today have no public source ([section 14](#14-what-if-answers-rest-on-assumptions)).

The sizes in this document were measured on 29 December 2026 from dataset `v20261229T191651Z`, unless another date is given. The latest week in that dataset ends on 18 December 2026, and the latest month is September 2026. EIA is the US Energy Information Administration. [METHODOLOGY.md](METHODOLOGY.md) explains how each figure is calculated, and [DATA_SOURCES.md](DATA_SOURCES.md) where it comes from.

## Find your question

The most serious limits come first.

| If you want to | Know this first | Section |
|---|---|---|
| Follow one pipeline, terminal, ship or deal | No source in BARREL reports it | [1](#1-what-public-data-cannot-show) |
| Act on a weekly figure | The monthly report often differs, by 1% to 12% on average | [2](#2-delays-and-revisions) |
| Test an idea on past data | A view of the past shows today's revised figures | [2](#2-delays-and-revisions) |
| Use weekly demand of a region | EIA publishes none. BARREL shows one implied line instead | [3](#3-a-weekly-regional-balance-has-one-implied-line) |
| Act on a forecast, a signal or a gap to fair value | Look at its test result first. Some do not beat a simple rule | [4](#4-forecasts-fair-value-and-signals) |
| Decide whether an arbitrage pays | The margin is only as good as the costs you enter | [5](#5-prices-are-benchmarks-not-transactions) |
| Use demand by state | It is an estimate. For West Coast distillate, the states add up to 43% more than the region | [6](#6-demand-by-state-is-an-estimate) |
| Explain a small change in demand | Demand is what is left over, so errors in other lines end up in it | [7](#7-demand-is-what-is-left-over) |
| Know whether a refinery is running today | BARREL cannot tell you | [8](#8-refinery-capacity-is-that-of-one-day) |
| Relate demand to the weather | The weather source changed in 2020 and 2022. BARREL corrects the normal for this, but not for similar past weeks | [9](#9-the-weather-history-has-breaks) |
| Use a transport cost | Two in three are assumptions, among them every ship | [10](#10-most-transport-costs-are-assumptions) |
| Read a route or a symbol on the map | Pipeline routes date from January 2020, and some drawings are only illustrations | [11](#11-the-map-dates-positions-and-drawings) |
| Use the lists of market and refinery events | They were collected by hand and are not complete | [12](#12-events-and-other-facts-collected-by-hand) |
| Test an outage, a storm or a cut | It is hypothetical and works on whole regions. It says nothing about a real site | [13](#13-outages-are-hypothetical) |
| Act on a scenario, a reverse stress test, the network or the marginal barrel | No price reacts in the model, and key assumptions have no public source | [14](#14-what-if-answers-rest-on-assumptions) |
| Read what one refinery makes or earns | Only its capacity is reported. Expect a miss of five points of crude or more | [15](#15-output-and-margin-of-one-refinery-are-estimates) |
| Decide whether a gasoline may be delivered | The rule file is of 29 December 2026. "Unknown" means that you must ask | [16](#16-gasoline-rules-are-of-one-day-and-have-gaps) |
| Learn from a past event | Somebody chose it later, and the figures are today's | [17](#17-the-replay-and-the-autopsy-look-back) |

## How BARREL marks doubt

Every figure has one of six *data classes*. The class says how a figure was made. It does not say how accurate the figure is.

| Data class | Meaning | Example, and its weak point |
|---|---|---|
| REPORTED | Published directly by a verified source | Weekly stocks. EIA may still correct them |
| DERIVED | Calculated with fixed arithmetic from reported observations | Implied net outflow of a region. It carries the errors of every input |
| ESTIMATED | Produced by an analytical model or a proxy | Demand by state. Nobody measures it |
| FORECAST | A statement about a future period from a documented model | Stocks four weeks ahead |
| SCENARIO | A hypothetical assumption you control, or a result that depends on one | The margin of an arbitrage |
| UNAVAILABLE | Not reliably available from public sources | The tariff a shipper really paid |

On screen, `n/r` means "not reported". A missing figure stays missing and is never shown as zero. A sum with a missing part is marked as incomplete. On the map, a region without a figure is hatched.

---

## 1. What public data cannot show

**BARREL's sources do not report the volume of a single pipeline, terminal or deal. BARREL leaves such figures out.**

| Not in BARREL's public sources | What BARREL has instead |
|---|---|
| The volume on one pipeline, ship or train | Movements between regions by month: by pipeline, by tanker and barge, and for some products by rail |
| Trucks between regions | Nothing. EIA does not measure them. A barrel trucked to another region counts as demand in the region it left |
| What a pipeline can carry | A published capacity for 35 of 42 transport systems, many of them from EIA studies of 2016 and 2017. There is none for CALNEV, Olympic, Yellowstone, Northwest Products or Cenex, for example. The route map holds no capacity at all |
| Stocks in one terminal | Stocks by region, for three parts of the East Coast, and for crude at Cushing. By month, stocks of distillate, gasoline and residual fuel oil in each state. For 608 of 1,474 product terminals, the size of the tanks from a list of 2021, but never what is in them |
| What one refinery runs today | Its capacity on 1 January 2026, and the weekly runs of its region. For the crude it runs, only the average gravity and sulfur of its refining district by month |
| Contract terms, prices for line space, private deals | Nothing |
| Where ships are and what they carry | Nothing. The ships on the map are drawings |

**How large.** The missing barrels cannot be measured. Inside the figures that BARREL does hold, EIA marks 23,742 of 1.6 million as missing, 1,179 of them since January 2025. [DATA_COVERAGE.md](DATA_COVERAGE.md) lists the gaps for each product and region.

**What BARREL does.** It leaves these fields empty or says that they are unavailable. Beside a movement between regions it shows the highest month of the last five years, and says that this is not a capacity.

**Trade by country has two limits of its own.** The country is the one that is reported for the cargo. An imported cargo can hold oil from elsewhere, and an exported one can be resold at sea. BARREL holds crude imports by country for the United States only, not for each region.

---

## 2. Delays and revisions

**Figures are days to months old. Weekly figures differ from the monthly ones that follow. A view of the past shows today's numbers.**

### How old each figure is

| Figure | When it is published | Newest on 29 December 2026 |
|---|---|---|
| Weekly stocks, refinery runs, production, US demand | Wednesday, 10:30 a.m. Eastern, for the week that ended on Friday. Without an EIA key, BARREL gets it the next morning | Week ending 18 December 2026 |
| Monthly balances, movements, trade by country | After about two months | September 2026 |
| Spot prices | After a few business days | 22 December 2026 |
| Heating and cooling degree days | After about two days | 27 December 2026 |
| Refinery capacity | Once a year, in June | 1 January 2026 |
| Demand by state | 13 to 18 months after the year ends | 2024 |

### The weekly report often differs from the monthly report

**What it is.** The weekly report rests on a sample of companies. The monthly report is more complete.

**How large.** This table compares the two for the 69 months from January 2021 to September 2026.

| United States | Average gap | In percent | Against the monthly figure, the weekly one was on average | Largest gap |
|---|---:|---:|---|---|
| Demand, finished gasoline | 146 kb/d | 1.6% | 72 kb/d too low | 465 kb/d, September 2023 |
| Demand, distillate | 120 kb/d | 3.1% | 69 kb/d too low | 387 kb/d, September 2022 |
| Demand, jet fuel | 37 kb/d | 2.3% | 21 kb/d too low | 87 kb/d, April 2021 |
| Exports, distillate | 63 kb/d | 5.2% | 6 kb/d too high | 288 kb/d, December 2021 |
| Exports, crude oil | 194 kb/d | 5.1% | 39 kb/d too low | 855 kb/d, January 2022 |
| Imports, distillate | 17 kb/d | 9.0% | 5 kb/d too low | 68 kb/d, January 2021 |
| Imports, jet fuel | 15 kb/d | 12.2% | 5 kb/d too low | 50 kb/d, July 2025 |
| Imports, crude oil | 153 kb/d | 2.4% | 25 kb/d too low | 582 kb/d, June 2026 |
| Production, distillate | 74 kb/d | 1.5% | 56 kb/d too low | 235 kb/d, May 2025 |
| Field production, crude oil | 226 kb/d | 1.8% | 154 kb/d too low | 670 kb/d, March 2023 |
| Stocks, gasoline | 2.5 MMbbl | 1.1% | 2.2 MMbbl too low | 6.6 MMbbl, June 2026 |
| Stocks, distillate | 2.5 MMbbl | 2.0% | 2.3 MMbbl too low | 6.7 MMbbl, August 2025 |
| Stocks, jet fuel | 0.7 MMbbl | 1.7% | 0.5 MMbbl too low | 2.3 MMbbl, December 2024 |
| Stocks, commercial crude oil | 3.8 MMbbl | 0.9% | 2.2 MMbbl too high | 15.4 MMbbl, January 2026 |

kb/d is thousand barrels a day, and MMbbl is million barrels. For the comparison, weekly rates were averaged over the days of each month, and weekly stocks were read on a straight line between the two nearest Fridays. In a region, the gap in distillate stocks was 2% to 4%.

**What BARREL does.** It compares a week only with other weeks, and a month only with other months. Do the same: a weekly stock level set against a monthly one looks 2 MMbbl too low for US gasoline or distillate. The forward balance has to join the two reports. It adds the usual gap and labels those months ESTIMATED.

### A view of the past shows today's figures

**What it is.** The control "As of" hides everything published after the date you choose. The figures that remain are today's, because EIA closes its archive of past reports to automated tools. BARREL cannot show what a figure looked like before EIA revised it.

**How large.** Not known yet. BARREL has kept its own copy of the weekly figures since 29 December 2026, so it had one copy to compare. All tests of models have the same weakness: in real use, a model would have seen less accurate data.

**What follows the date only in part.** BARREL holds one edition of the refinery list, and one of EIA's outlook, which gives crude output by basin. A view of 2024 still shows the refineries of 1 January 2026. For a basin it shows the newest month that was known then, with today's estimate. In both cases the map says so. Transport costs exist in the edition of 29 December 2026 only. The network and the marginal barrel use them for every month, and say so. The results of the data checks always describe the whole dataset. For past dates, the forward balance leaves out EIA's own outlook.

### How sure the release times are

A view of the past needs the moment at which each figure became public. For the 1,303 weekly reports for weeks from January 2002 to 18 December 2026, that moment is known as follows:

| What is known | Reports |
|---|---:|
| EIA states the day, and the hour is stated or is EIA's standard hour | 755 |
| The day is known, and the hour is assumed. All but one are from before 2009 | 314 |
| Holiday weeks: only the latest possible time is known | 184 |
| No open page gives the date, so EIA's normal schedule applies. 46 of these weeks end between 31 October 2025 and 23 October 2026 | 50 |

* **Before 2002** BARREL applies today's normal schedule.
* **Monthly report.** EIA states the day. BARREL assumes noon.
* **Spot prices.** EIA does not say when it posts them. BARREL assumes 1 p.m. on the third business day after the price.
* **Two known weak spots.** The report for the week ending 28 November 2025 was late, and BARREL uses the normal time, which is too early. The date for the week ending 19 December 2025 rests on a news report.

**What BARREL does.** In a holiday week it takes the latest possible time, so it shows a figure too late rather than too early. Beside each release time it says how that time is known, for example "date from EIA, hour assumed" or "latest possible time, may have been earlier".

---

## 3. A weekly regional balance has one implied line

**EIA publishes weekly demand and exports for the United States only. For a region, BARREL shows demand and net shipments as one sum, not one by one.**

**What it is.** For a product in one of the five regions (PADDs), EIA gives weekly production, imports and stocks. BARREL solves for the rest and calls it "Implied net outflow":

```text
implied net outflow = production + imports - stock change
                    = demand + exports - net receipts from other regions
```

A high figure can mean strong demand, strong exports or few arrivals. The weekly data cannot tell you which. For crude oil in a region, the implied line is "Implied receipts and field production". RBOB and CBOB have an implied line in every balance, monthly and weekly, because EIA publishes no exports, demand or supply adjustment for them. Blending components as a whole have one by week.

**How large.** Averaged over each month, the implied line differed from the monthly report as follows (January 2021 to September 2026):

| Region | Distillate, monthly average | Average gap | Jet fuel, monthly average | Average gap |
|---|---:|---:|---:|---:|
| East Coast | 396 kb/d | 38 kb/d (9.6%) | 117 kb/d | 21 kb/d (18%) |
| Midwest | 1,181 kb/d | 29 kb/d (2.5%) | 280 kb/d | 10 kb/d (3.7%) |
| Gulf Coast | 2,883 kb/d | 62 kb/d (2.2%) | 884 kb/d | 28 kb/d (3.2%) |
| Rocky Mountains | 204 kb/d | 12 kb/d (5.8%) | 36 kb/d | 4 kb/d (12%) |
| West Coast | 475 kb/d | 15 kb/d (3.1%) | 499 kb/d | 19 kb/d (3.8%) |

These are averages of a whole month. A single week is less certain.

**What BARREL does.** It names the line "implied". It shows no residual, because a balance with a solved line always closes and proves nothing. For a region it gives weekly days of supply only for crude oil and ethanol. For other products the balance, the map and the market signals show days of cover instead. That figure rests on the implied line and on older monthly receipts, so it is labelled ESTIMATED.

---

## 4. Forecasts, fair value and signals

**In tests on past data the forecasts beat simple rules, by a modest margin at short range. Fair value and the signals describe the market. They do not predict prices.**

### What holds for every test

* **No record in real use yet.** BARREL writes its estimates down before a report and scores them afterwards. The first 30 date from 29 December 2026. On that day none had an outcome.
* **Revised data.** The tests use today's figures with the original release dates.
* **No news.** An outage, a storm or a change of policy counts only once it reaches the data.
* **Settings come from earlier years.** Forecast methods were chosen on 2015 to 2021 and tested from January 2022. Fair value was tuned up to the end of 2019 and tested from January 2020.
* **Some test results had been seen before.** One rule for choosing forecast methods was replaced after its results for stocks since 2022 were known. Three earlier kinds of fair-value range were replaced after they had failed in the test weeks. Such tests are weaker evidence.

### Weekly forecasts, 1 to 12 weeks ahead

BARREL forecasts 81 weekly series. For 77 of them the early years chose an average of models, and for 4 a simple rule such as "no change". The table shows the typical (median) result of the 77 in the test. The average miss is the mean absolute error.

| Weeks ahead | 1 | 4 | 8 | 12 |
|---|---:|---:|---:|---:|
| Cut in the average miss, against the simple rule that did best up to 2021 | 6.3% | 13% | 15% | 20% |
| The same, against the simple rule that did best in the test years, picked with hindsight | 5.7% | 11% | 13% | 13% |
| Series in which that second gain is statistically clear | 71% | 64% | 52% | 47% |
| Weeks in which the direction of the change was right, all 81 series | 67% | 71% | 74% | 75% |

"Statistically clear" means p below 0.05 in a Diebold-Mariano test, corrected for overlapping weeks and for the number of forecasts tested.

For US stocks the gain is uneven. This is the average miss in million barrels, for BARREL and for the simple rule that did best up to 2021:

| Weeks ahead | 1 | 4 | 8 | 12 |
|---|---:|---:|---:|---:|
| Gasoline | 1.94 against 2.09 | 4.41 against 4.60 | 6.37 against 6.17 | 6.55 against 7.02 |
| Distillate | 1.81 | 4.08 | 5.35 | 5.71 |
| Jet fuel | 0.74 against 0.77 | 1.29 against 1.52 | 1.69 against 1.98 | 1.60 against 2.00 |
| Commercial crude oil | 3.97 against 4.41 | 8.24 against 9.34 | 12.92 against 14.50 | 14.79 against 16.20 |

* For US distillate stocks the models did not beat the simple rule by at least 2% in the early years. So BARREL shows the rule, which is the average change over the same weeks of the last five years.
* For US gasoline stocks eight weeks ahead, the simple rule did better in the test.
* For US commercial crude one week ahead, "no change" missed by 4.10 MMbbl. Against that, BARREL's gain is only 3%.

**Ranges.** The 80% range held the outcome in 84% of weeks for the typical series, and in 71% to 96% across all series.

### Estimate of the next EIA report

This estimate is made one hour before the report, when the weather of the whole week is known. In 257 weeks since January 2022:

| United States | Average miss | Simple rule | "No change" | Direction right |
|---|---:|---:|---:|---:|
| Gasoline stocks | 1.87 MMbbl | 2.09 | 2.47 | 73% |
| Distillate stocks | 1.62 MMbbl | 1.82 | 1.98 | 70% |
| Jet fuel stocks | 0.72 MMbbl | 0.77 | 0.77 | 64% |
| Commercial crude stocks | 3.91 MMbbl | 4.40 | 4.11 | 60% |
| Refinery utilization | 1.07 points | 1.19 | 1.19 | 64% |

These are the models of 30 December 2026. They start with the report for the week ending 1 January 2027. The simple rule is again the one that did best up to 2021. BARREL cannot compare its estimates with surveys of analysts, because those are not public.

### Forward balance, up to six months ahead

The test holds 102 to 118 forecasts for each distance since January 2022. The gain shrinks with distance. Six months ahead, the typical line beat its simple rule by 5%, and only equalled the best simple rule picked with hindsight. Average misses for US stocks six months ahead, in MMbbl:

| | Forward balance | Simple rule |
|---|---:|---:|
| Gasoline | 5.8 | 7.2 |
| Distillate | 8.7 | 8.0 |
| Jet fuel | 2.3 | 2.7 |
| Commercial crude oil | 16.1 | 18.1 |

For distillate, "no change" did better. So in months 4 to 6 the live forecast moves to it in three steps. The forward balance holds the Strategic Petroleum Reserve at its latest level. It does not know about planned refinery work, new pipelines or trade policy.

### Fair value of the ULSD spread, New York over Gulf Coast

**No model beat "no change".** In 354 test weeks since January 2020, the model on show missed by 5.0 cents a gallon on average. Assuming the last known spread missed by 2.8. The model did not clearly beat the long-run average either (5.1). Its error depends on the year: 1.2 cents in 2021 and 16.5 in 2022. Its 80% range held in 78% of the weeks, but in only 63% of those in 2025. Its 95% range held in only 90%, so treat that one as too narrow. Every range falls behind when the market changes quickly.

BARREL shows the model to describe what was usual in similar conditions. A gap to fair value is not a forecast and not a reason to trade. BARREL says so beside the result.

### Signals

| Signal | What the tests say |
|---|---|
| Tightness score | It does not lead prices. Across 24 markets, the typical correlation with the price move of the next four weeks was −0.10: a tight market was followed by slightly lower prices, if anything. None was clearly positive and 10 were clearly negative. The weights of its parts are a judgement |
| Similar periods (historical analogs) | In 288 tests, what followed the closest past weeks was a better guide than all earlier weeks in 40, and showed no clear difference in 248. Against a simple rule it was better in 1 and worse in 115 |
| Market regimes | They describe. They do not say what follows. In 14 of 24 markets the regimes are stable, in 8 fairly stable and in 2 unstable: US gasoline and US jet fuel. In those two, another set of regimes fits the same weeks about as well |
| Alerts on unusual figures | They describe. They do not explain a figure or say what follows. In a test on 59 weekly flows since 2010, 75% of the lasting steps that BARREL reported still held in the next quarter |

[METHODOLOGY.md](METHODOLOGY.md) explains each method and test.

---

## 5. Prices are benchmarks, not transactions

**A price in BARREL is an assessment for prompt delivery at one place. It is not an offer you can deal on.**

**What it is.** BARREL has 11 daily spot prices, all from EIA. EIA does not say how many trades stand behind a price.

| Place | Prices in BARREL | Not available free of charge |
|---|---|---|
| Crude oil | WTI at Cushing, Brent | Daily prices of any Gulf Coast crude, such as LLS, MEH or Mars. For LLS and Mars, EIA publishes a monthly average at the lease, and BARREL shows it beside the daily prices |
| New York Harbor | Conventional gasoline, ULSD, heating oil | RBOB, jet fuel |
| Gulf Coast | Conventional gasoline, ULSD, jet fuel, propane at Mont Belvieu | |
| Los Angeles | RBOB, CARB diesel | |
| Chicago and Group 3 | None | All products |
| Everywhere | | Residual fuel oil, freight, line space, renewable fuel credits (RINs), futures after 5 April 2024 |

**What follows from that**

* Gulf Coast cracks use WTI at Cushing or Brent, so they include a location gap.
* New York and Gulf Coast gasoline is conventional gasoline, not RBOB.
* Gasoline and ULSD prices include the cost of RINs. Jet fuel and heating oil prices do not. Part of the gap between them is the credits.
* Grades differ between places, so a regional spread can include a quality difference.

**What BARREL does.** It marks a price that needs a second look, for one of these reasons:

* The price has not moved for at least five trading days.
* Its gap to another price has been exactly the same for at least five trading days.
* Its last move was larger than 99.5% of the daily moves in five years.
* It is more than five days older than the newest price on the board.

BARREL keeps the negative WTI price of 20 April 2020 and leaves that day out of volatility. You can [load your own prices](DATA_SOURCES.md#load-your-own-prices).

**The arbitrage worksheet** never calls a margin executable. You enter freight, storage and fees. For some pipelines you can choose the filed tariff instead. A cost you leave empty counts as zero, and the result names it. The default interest rate is a US Treasury bill rate, which is close to the lowest cost of money. Hedging, demurrage, batch sizes, taxes and line space are left out. If you import gasoline or diesel, enter the cost of RINs under other costs. Prices that you load yourself count as known on the day they carry.

**On the public website** there are no spot prices, because BARREL may not pass them on. EIA's own averages stand in, and each screen names them. [METHODOLOGY.md](METHODOLOGY.md#what-the-public-website-shows-instead) lists them. Know this before you use them:

* One average covers the whole country and a whole month. It says nothing about the gap between two places, or about one day.
* EIA asked refiners for their product prices until March 2022. Since then it estimates the averages itself.
* The refinery margin uses the present month. Until that month is over, its prices are EIA's forecast.

---

## 6. Demand by state is an estimate

**Use state demand to compare states. For the demand of a region, use the monthly balance.**

**What it is.** EIA's State Energy Data System shares out national demand by sales, tax and survey data. Nobody measures demand in a state. The survey behind diesel and heating oil ended with the year 2020. Fuel counts where it was sold or loaded, not where it was burned.

**How large.** The states of a region do not add up to that region's demand in the monthly balance. In 2024 the difference was:

| Region | Distillate | Gasoline |
|---|---:|---:|
| East Coast | +2% | +3% |
| Midwest | −11% | −8% |
| Gulf Coast | −4% | +9% |
| Rocky Mountains | −9% | +10% |
| West Coast | +43% (524 against 366 kb/d) | −3% |

For jet fuel the difference is at most 2%, except in the Rocky Mountains (+18%).

**What BARREL does.** It labels every state figure ESTIMATED.

**Renewable diesel is outside "distillate".** In California, biodiesel and renewable diesel made up 46% of all diesel demand in 2024. Add them if you mean all diesel. Regional balances for biodiesel are complete only from 2023.

---

## 7. Demand is what is left over

**The accounts close. That proves the arithmetic, not the accuracy of each line.**

**What it is.** EIA does not measure consumption. "Product supplied" is supply minus exports and stock change. BARREL calls it implied demand. An error in any other line ends up in it. EIA also adds a line of its own, the supply adjustment, where crude oil or gasoline would not close otherwise.

**How large**

* **BARREL's residual is tiny.** 99.90% of 9,648 monthly balances since 2010 close within 10 thousand barrels for the month. EIA rounds every line to a thousand barrels, so small differences are normal. Since January 2018 every balance closes. The largest gap since 2015 was 17 kb/d, for West Coast crude in July 2017.
* **Weekly US balances** for distillate, jet fuel and residual fuel oil close within 1.3 kb/d in 99% of weeks.
* **EIA's adjustment is not tiny.** For US crude oil it averaged 257 kb/d in size from January 2021 to September 2026, or 1.6% of refinery inputs. The largest was 599 kb/d in August 2021. For Gulf Coast crude it averaged 301 kb/d, and for US finished gasoline 109 kb/d.

**What BARREL does.** It shows the residual and EIA's adjustment as separate lines. It marks a month that does not close. There are four since 2016, all in 2017.

---

## 8. Refinery capacity is that of one day

**The refinery list describes 1 January 2026. It does not say what runs today.**

**What it is.** EIA publishes the capacity of each refinery once a year. The list gives 128 plants as operating and 2 as idle on that day. EIA publishes monthly capacity by region only.

**How large.** By September 2026, regional capacity had changed by −32 kb/d on the East Coast and −143 kb/d on the West Coast. EIA does not name the plants behind a change. One known case is Benicia in California: the list shows it as operating, and it closed in March 2026.

**What BARREL does**

* It shows the date of the list, and a check warns that regional capacity has changed since.
* It never treats a weather warning as an outage. The warning says nothing about whether a plant is running.
* It says "unknown" for the state of a plant, unless a public source of the last 45 days gives one.
* It leaves out of all totals a plant that has closed since the list.
* It labels the complexity index ESTIMATED. The index uses factors of 1998, the last that were published openly. It is 1.4 points lower on average than the figures that companies give for ten refineries, but it ranks them almost the same (rank correlation 0.95).

---

## 9. The weather history has breaks

**The daily degree days come from a source whose readings turned colder in 2020 and 2022 without explanation. BARREL corrects the normal for this, but not where it looks for similar past weeks.**

A *degree day* measures how far a day's mean temperature lies below 65 °F (heating) or above it (cooling).

**What it is.** The daily figures of the Climate Prediction Center (CPC) turned colder than the official climate record in January 2020 in the West, and in June 2022 everywhere. They are not revised afterwards.

**How large.** Without a correction, US weather since June 2022 would look 3.6% too cold in heating and 11% too cool in cooling. With it, both agree with the climate record within 0.2%.

**What BARREL does.** It moves the normal of 1991 to 2020 to CPC's level at the time. A departure from normal in BARREL can therefore differ from CPC's own. In the week to 25 December 2026, BARREL showed 24 heating degree days below normal and CPC 37. CPC also uses an older normal, 1981 to 2010.

**What the models use.** The forecasts, the estimate of the next report and fair value must not know later years. So they have a normal of their own: the average of all earlier years, on CPC's level as it could be known on that day. It follows a change at the source only over about a year. In the year after June 2022, the models therefore saw the weather as slightly too cold. From July 2022 to December 2026, US heating demand was 9.4% below this normal, and 9.3% below the first one ([METHODOLOGY.md](METHODOLOGY.md#21-weather)).

**Other limits**

* 1.4% of the days by region are left empty, because the archive is wrong in those months.
* Alaska and Hawaii are missing. The West Coast figures cover 96.6% of that region's people.
* The normal on the screens includes later years for dates before 2021, and its correction looks up to two years ahead. No model uses it.
* Similar periods compare the weather with the five years before, without a correction. So weather looks slightly colder there than it was, for five years after each break.
* States count by population. That suits heating in general, but heating oil is mainly a Northeast fuel. The forecasts of US distillate use East Coast weather for that reason. Similar past weeks use the national figure, because a test found no gain ([METHODOLOGY.md](METHODOLOGY.md#21-weather)).

---

## 10. Most transport costs are assumptions

**No public source gives current ship freight by route. The cost file says for each route what its cost rests on.**

**How large.** The file `data/reference/logistics.json` holds a cost for 165 routes:

| Routes | Filed tariff | Calculated from public figures | Assumption |
|---|---:|---:|---:|
| Pipeline (53) | 38 | 9 | 6 |
| Ship and barge (88) | 0 | 0 | 88 |
| Rail (23) | 0 | 11 | 12 |
| Truck (1) | 0 | 0 | 1 |

* The method for ship freight came within 13% of a public rate in four of five fair tests, and 36% too high in the fifth, Houston to Los Angeles. There is no fair test for large tankers or for trips over 5,000 nautical miles.
* Most pipeline costs are filed rates. The price of line space comes on top and is private.
* **Some rates of Colonial Pipeline may be old.** Its newer tariff (from 1 October 2026) refused automated readers. So seven of its route costs could not be confirmed, among them Houston to Linden. The marginal barrel says so and trusts them less.
* Transit times are public for Colonial and Products (SE) only. The others come from length and speed, and may be too short.
* The middle ship costs use earnings of the third quarter of 2026. Rates for the fourth quarter were higher, near the high end of the range.
* Sanctions and extra import tariffs are not included. Fuel credits (RINs) on an import are a round example.

**What BARREL does.** It labels assumptions SCENARIO and gives the reason for each. The arbitrage worksheet fills in a filed tariff only if you choose one. The network and the marginal barrel use all routes, and you can change each cost. Pipeline rates usually change on 1 July and ship earnings every quarter, so check the dates in the file.

---

## 11. The map: dates, positions and drawings

**The map mixes layers of different years. Volumes on it are reported. Many shapes are drawings.**

### Dates

| Layer | Date of the data | Know this |
|---|---|---|
| Pipelines: crude, products, natural gas liquids | January 2020 | EIA has closed its newer map to the public. Lines built, sold or shut since then are not shown |
| Product terminals | September 2021 | 1,474 terminals. Tank capacity is known for 608 |
| Crude terminals | February 2021 | Not complete. Enbridge's terminal at Cushing is missing, so do not add the capacities up |
| Crude rail terminals | 2017 to 2018 | Many may be idle now |
| Cargo ports | Tonnage of 2023 | The tonnage covers every kind of cargo, not only petroleum |
| Docks | Edition of November 2026 | Records of mixed age. Some name a former owner |
| Waterways | Tonnage of 2023 | Neighbouring links count the same cargo again |
| Refineries, biofuel plants | 1 January 2026 | See section 8 |
| Offshore platforms | 29 December 2026 | The list does not say whether a platform produces. Platforms in state waters are missing |

### Positions

* **Pipeline routes are general.** EIA says not to use them at scales beyond 1:1,000,000. Never use them for navigation or digging.
* **Refineries** are placed well: for 126 of 130 plants a second source confirms the position, with a median distance of 0.3 km and a largest of 1.8 km.
* **Product terminals.** A check found 13 points that were plainly wrong, and they were corrected. Smaller errors may remain.
* **Biofuel plants.** Six stand at the centre of their town.
* **State borders** are simplified: 95% of the outline lies within 0.5 km of the source in the lower 48 states, and within 4 km in Alaska.

### Drawings

BARREL uses three kinds of line and says which one applies:

| Kind | Drawn as | Meaning |
|---|---|---|
| Observed | Solid line | A source reports it |
| Estimated | Long dashes | A model or proxy produced it |
| Illustrative | Dots | Drawn to help you read the map. No source reports it at that place or time |

* A **movement between regions** shows a reported volume on an illustrative path. It is not the route of a pipeline.
* **Tankers and barges** stand for a volume. None is a real vessel.
* A **refinery** shows the kinds of unit it reports. Their arrangement, the tanks and the flare are illustrative.
* A **tank** for a region shows the stocks of the whole region, not of one site.
* A **pumpjack** stands for 100,000 barrels a day of its basin, not for a well.
* **Hexagons** show terrain. In the mode "Fundamentals" each takes the colour of its whole region, so it has no market figure of its own. A large one is about 42 km across and a small one about 14 km, so narrow strips of land and some coastal towns fall on water.

---

## 12. Events and other facts collected by hand

**The lists of events help you to remember what happened. They are not complete, and a missing event does not mean that nothing happened.**

* **Refinery events.** Many entries state no lost output, because no public source gives it. Years before 2025 are less complete. 19 entries have no date on which the event became public.
* **First public date.** It is the latest date by which a source shows that an event was known. The market may have known earlier.
* **Current state of a refinery.** The file gives one only from a source that is at most 45 days old. On 29 December 2026 that held for six entries. For all other plants the state is unknown, which does not mean "operating".
* **Storm tracks** are corrected after each storm. They are not what people knew on the day.
* **Trading partners.** The position of 80 of 226 partners on the map was set by hand. It affects the drawing only.

**What BARREL does.** Each fact names its source with a link, so you can check it.

---

## 13. Outages are hypothetical

**BARREL describes markets and calculates hypothetical outages. It gives no instructions for disrupting real infrastructure.**

* **What a scenario does.** It takes barrels away from a region, or from the capacity that a refinery reports to EIA, and works out what that does to stocks, supply and cover.
* **What it does not do.** It says nothing about how a site works, where it is weak or how it fails. The map shows only positions and names that public agencies publish.
* **The assistant refuses such questions.** If you ask how to damage, enter or stop a real site, it says no before it chooses a tool. No language model sees the question, even if you have connected one.

**What BARREL does.** Every scenario and every reverse stress test repeats this rule in its limits. A test asks the assistant such questions and fails if one gets another answer.

---

## 14. "What if" answers rest on assumptions

**A scenario says what follows from its assumptions. [SCENARIO_ASSUMPTIONS.md](SCENARIO_ASSUMPTIONS.md) lists each one, and what changes if it is wrong.**

**Scenarios and reverse stress tests**

* **No price reacts.** In a real shortage, prices would change demand, imports and refinery runs.
* **Help can fail to come.** The responses assume that barrels can be had elsewhere. In spring 2022 they could not: East Coast distillate stocks fell from 42.0 MMbbl at the end of 2021 to 21.0 in May 2022, while imports and receipts fell as well.
* **The size of the miss.** BARREL ran five past losses of Gulf Coast refining again. For Gulf Coast gasoline, the largest gap in stocks was 8.9 MMbbl on average, and 8.1 in reality. For US distillate it was 7.3 against 14.5. In a single event the engine showed between a quarter of the real gap and almost three times as much.
* **Small shocks drown in the baseline.** The path without a shock can itself be wrong by some MMbbl a month ahead. The screen says how much.
* **Too much crude piles up.** In six past losses, crude stocks rose by only 38% of the crude that was not run. The engine leaves all of it in the tanks.
* **Tank bottoms are not public.** The lowest level since 2010 stands in, so the model can call a shortage too early.
* **Cold** has a clear effect on distillate demand only on the East Coast. Elsewhere past winters show none that chance could not explain.

**Network and marginal barrel**

* The highest month of five years stands in for a capacity. It is not one.
* The network sees five points. It cannot tell Phoenix from Seattle, and it can pass a barrel through a region although two pipelines do not meet.
* A shadow price is a result of the model, not a market price.
* Every foreign barrel starts at the same hypothetical price. Published prices exist for New York Harbor, the Gulf Coast and Los Angeles only.
* The marginal barrel is a worked example, not a quote. For diesel, heating oil and jet fuel it checks no specification.

---

## 15. Output and margin of one refinery are estimates

**Only the capacity of each unit is reported. The crude, the loads, the output and the margin of a single plant are worked out from averages.**

**How large.** This compares the process model with EIA's yields of the five PADDs in the first nine months of 2026. The average miss was 1.0 points of crude for gasoline, 1.0 for diesel and 0.8 for jet fuel. Six owners publish the yields of one refinery. There the model missed diesel and jet fuel together by 5.1 points on average and by 7.8 at worst.

* **Weak spots.** The model makes too little fuel gas and sells too much propane, butane and naphtha. It fits four small districts poorly, above all New Mexico.
* **Outages.** How far a plant cuts crude when one unit stops is mostly judgement.
* **The margin** leaves out freight to the buyer, premium grades, hedges, taxes, interest and investment. Products without a public price, such as fuel oil, asphalt and naphtha, have a stand-in with a wide range.

**What BARREL does.** It labels these results ESTIMATED, shows the test on the tab "Calibration", and lets you change every number.

---

## 16. Gasoline rules are of one day and have gaps

**The rule file was checked on 29 December 2026. It is no legal advice.**

* **Unknown stays unknown.** Nobody could find out how some states answered EPA's waivers of 2026. There the limit has two ends, and a blend between them gets the answer "unknown".
* **Pipelines.** For Wolverine, Badger and Olympic no grades are public. Colonial's page refuses automated readers, so its dates for 2027 are missing. BARREL counts its grades for the federal season, 1 May to 15 September.
* **Winter.** The table of pressure classes in the standard ASTM D4814 is not public. BARREL counts all winter gasoline as one grade.
* **Summer 2027 is open.** A federal law of December 2026 on gasoline with 15% ethanol may or may not override limits of the states.
* **Demand behind a grade** is an estimate: EIA's demand by state, split by population.

---

## 17. The replay and the autopsy look back

* **The figures are today's.** The blind replay hides what was not yet public. It cannot show what a number looked like before EIA revised it.
* **Prices run late.** EIA does not say when it posts a spot price. The blind replay counts it as public three working days later, while traders saw market prices the same day.
* **The choice of events is hindsight.** People built the library later, from public sources.
* **An autopsy proves no cause.** Its expected path knows the season and nothing else. Other news of the same weeks also shows up as a gap. By chance alone, about one price in ten stands out.

---

## 18. The morning brief and the assistant

* **The brief** ranks changes by how unusual they are. Among about 130 measures a few look unusual in any week, and a one-week move can reverse in the next report.
* **The assistant** knows a fixed list of words and tools. It asks back or says no when a question goes beyond them. If you connect a language model, that model gets the text of your question.
* **A refinery in one region, stocks in another: do not ask the assistant.** It can read such a question as a cut in deliveries between the two regions, and take the crude that the refinery does not run for lost fuel. The answer is then many times too large. The screen "Scenarios" gets it right. Every answer of the assistant says which scenario it ran, so read that sentence.
