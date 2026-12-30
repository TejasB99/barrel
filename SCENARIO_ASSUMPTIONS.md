# Scenario assumptions: what BARREL assumes, and what changes an answer

Six tools in BARREL answer "what if" questions: scenarios, reverse stress tests, the refinery process model, the refinery margin, the network of the five regions, and the supply options for the next barrel. Each answer rests on assumptions. This document lists them, with value, range, source and effect.

* **Nothing here is a forecast.** A result says what follows from its assumptions. It does not say that something will happen.
* **You can change the assumptions on the screen.** [Where to change them](#where-to-change-an-assumption) names the place for each tool. Your changes stay with you: on your computer, or in your browser if you use the website.
* **A few assumptions decide most answers.** The next section shows which.
* **Some have no public source.** BARREL then chose a value and says why. [The weakest ones](#the-weakest-assumptions) are listed together.

`tools/build_docs.py` writes this file from dataset `v20261230T102917Z` and the files in `data/reference`. Do not edit it by hand. The latest week of data ends on 18 December 2026, and the latest month is September 2026. Values taken from the data move with each refresh, so the screens can show newer ones.

[METHODOLOGY.md](METHODOLOGY.md) explains the calculations, and [LIMITATIONS.md](LIMITATIONS.md) what they cannot say.

## What decides the answer

One example for each tool. BARREL moved the assumptions to both ends of their ranges. This is what moved the answer most:

| Tool | Example | Assumption that matters most | Answer at its low and high end |
|---|---|---|---|
| Scenarios | Gulf Coast refinery outage: largest gap in Gulf Coast gasoline stocks, −1.14 MMbbl | Days until buyers get less | −0.42 to −1.87 MMbbl |
| Scenarios | East Coast distillate receipts: largest gap in East Coast distillate stocks, −1.27 MMbbl | Size of the shock | −0.99 to −1.55 MMbbl |
| Scenarios | Gulf Coast hurricane: largest gap in Gulf Coast gasoline stocks, −8.35 MMbbl | Crude runs lost | −3.07 to −17.2 MMbbl |
| Reverse stress test | How much distillate supply can the East Coast lose before stocks reach the lowest level on record: 238 kb/d | Stocks above or below the starting path | 121 to 355 kb/d |
| Process model | Gulf Coast yields: 46.6% gasoline, 32.2% diesel, 10.8% jet fuel | Catalytic cracker: share that runs for diesel instead of gasoline | One of the three moves by up to 6.2 points |
| Refinery margin | Cash margin of the Gulf Coast as one plant | Renewable fuel credits (RINs) | Margin changes by +6.5 to 0 $/bbl |
| Network | Lowest cost of supplying distillate in September 2026 | All transport costs together, at the low or the high end of their ranges | Cost changes by −34% to +39.2% |
| Supply options | Cheapest source of ULSD for New York Harbor | Freight on the water and the price at foreign origins | Another source wins in 4 of 8 tests |

## How to read the tables

* **Low, central (or usual, or middle) and high.** The central value gives the answer. The other two show how far it can move. A range that comes from data holds past values. A range that BARREL chose is a judgement.
* **Class** is the label of the screen: REPORTED (published), DERIVED (arithmetic on published figures), ESTIMATED (a model or a stand-in) and SCENARIO (chosen, by BARREL or by you).
* **Units.** kb/d is thousand barrels a day, MMbbl million barrels, and $/bbl US dollars for a barrel of 42 gallons.


## 1. Scenarios

A scenario starts from a *baseline*, the path that stocks would take without a shock. It adds shocks and responses of the market, day by day.

**How ranges become a band.** BARREL runs the scenario 500 times (you can choose 400 to 2,000). Each run draws the uncertain assumptions at random between their low and high values, most often near the central one (a triangular distribution). It also takes one past error of the baseline from the same time of year. Eight in ten runs lie inside the band on the chart. The random numbers are fixed, so the same scenario always gives the same band.

### What you enter

Every shock also has a start, a length (14 days unless you change it, at most 180) and a recovery: at once, the same amount each day, or fast at first and then slow. The table shows the other numbers. "Starts with" is only the value in the empty form. It says nothing about what is likely.

| Shock | Number | Starts with | Allowed | Unit | Note |
|---|---|---|---|---|---|
| Refinery outage | Crude capacity | – | 1 to 2,000 | kb/d | Needed unless you choose a refinery. |
|  | Share of the plant that stops | 100 | 0.1 to 100 | % |  |
|  | Utilization before the outage | – | 1 to 110 | % | Leave out for the region's latest four-week average. |
| Process unit outage | Crude capacity | – | 1 to 2,000 | kb/d | Size of a hypothetical plant with the region's average mix of units. Leave out for a real refinery. |
|  | Share of the unit still running | 0 | 0 to 99 | % |  |
|  | Utilization before the outage | – | 1 to 110 | % |  |
| Lower refinery utilization | Fall in utilization | 5 | 0.1 to 100 | points |  |
| Movement between regions | Size of the cut | 100 | 0.1 to 10,000 | kb/d |  |
| Import cut | Size of the cut | 100 | 0.1 to 10,000 | kb/d |  |
| Import delay | How late they arrive | 10 | 1 to 90 | days |  |
|  | Share of imports that is late | 100 | 0.1 to 100 | % |  |
| Export change | Extra exports | 200 | −10,000 to 10,000 | kb/d |  |
| Demand change | Extra demand | 5 | −100 to 200 | % |  |
| Cold snap | Degrees colder than normal | 10 | 0.5 to 40 | °F | Average over each day. One degree is one extra heating degree day a day. |
| Hurricane | Crude runs lost | 27 | 0 to 100 | % |  |
|  | Imports lost | 35 | 0 to 100 | % |  |
|  | Exports lost | 35 | 0 to 100 | % |  |
|  | Shipments to other regions lost | 12 | 0 to 100 | % |  |
|  | Crude production lost | 8 | 0 to 100 | % |  |
|  | Local fuel demand lost | 0 | 0 to 100 | % |  |
|  | Recovery of ports, pipelines and fields | 7 | 0 to 180 | days |  |
| Gasoline grade switch | Gasoline output lost | 3 | 0 to 50 | % | Summer gasoline can hold less butane, so the same plants make less. |
|  | Gasoline imports that miss the new grade | 15 | 0 to 100 | % |  |
| Supply change | Change in supply | −100 | −10,000 to 10,000 | kb/d |  |

**Where a size is in percent,** it is a share of the flow in the baseline, BARREL's projection of stocks and flows without a shock.

### The range around your own numbers

BARREL also tests each number that you enter at a low and a high value. That shows how much the result depends on it. Ranges that only show this stay out of the 80% band, because you know best how sure you are.

| Number | Range that BARREL tests | Part of the 80% band | Why |
|---|---|---|---|
| Size of a shock | 80% to 120% of your value | No | The range of 20% either way only shows how much the result depends on it. |
| Days at full size | 80% to 120% of your value | No | The range of 20% either way only shows how much the result depends on it. |
| Days to recover | 50% to 150% of your value | Yes | BARREL assumes recovery could take half as long or half as long again. |
| Days late | 70% to 130% of your value | No | The range of 30% either way only shows how much the result depends on it. |
| Result of the process model for a unit outage | 75% to 125% of your value | Yes | BARREL's refinery process model gives the change in each product. |
| Crude runs lost in a hurricane | 11.9 to 54.5%, the range of past storms | No | In 6 past storm episodes, Gulf Coast crude runs fell by 12% to 55% against the usual for the season in the worst week. |
| Imports, exports, shipments or crude output lost in a hurricane | 80% to 120% of your value | No | The range only shows how much the result depends on it. |
| Gasoline output lost in a grade switch | 50% to 150% of your value | No | BARREL's assumption unless you changed it. |

### What BARREL fills in

These values come from the data. The examples are those of the ready-made scenarios. A scenario for another region or month takes the figures of that region and month.

| Assumption | Low | Central | High | Unit | Class | Where it comes from |
|---|---|---|---|---|---|---|
| Weight of the baseline's own error in the band | 1 | 1 | 1 | times | ESTIMATED | 1 uses the errors that this baseline method made from the same time of year since 2010. 0 leaves them out, so that the band shows only the scenario's own assumptions. |
| Gulf Coast refinery utilization | 89.2 | 100 | 100 | % | ESTIMATED | The region's four-week average to 18 December 2026, applied to this plant. EIA does not publish rates for single refineries. The range is the lowest and highest week of the last year. The regional figure is above 100%, so BARREL uses 100% for one plant. |
| Gulf Coast gasoline yield | 44.1 | 44.6 | 45.1 | % | DERIVED | Average of EIA's reported yields for January 2024, 2025 and 2026. The range is the lowest and highest of those months. EIA counts barrels made from crude and unfinished oils only, not ethanol or other blendstocks. |
| Gulf Coast distillate yield | 31.4 | 31.6 | 31.9 | % | DERIVED | Average of EIA's reported yields for January 2024, 2025 and 2026. The range is the lowest and highest of those months. EIA counts barrels made from crude and unfinished oils only, not ethanol or other blendstocks. |
| Gulf Coast jet fuel yield | 9.9 | 10.3 | 10.9 | % | DERIVED | Average of EIA's reported yields for January 2024, 2025 and 2026. The range is the lowest and highest of those months. EIA counts barrels made from crude and unfinished oils only, not ethanol or other blendstocks. |
| Ethanol in East Coast gasoline | 10.4 | 10.6 | 10.7 | % | DERIVED | Ethanol blended as a share of gasoline demand in the baseline. Ethanol is not part of gasoline stocks until it is blended, so it covers this share of any change in demand. |
| Extra East Coast distillate demand for each degree | 15.7 | 20.4 | 25.2 | kb/d per °F | ESTIMATED | Measured on 76 winter months from January 2010 to March 2026, with month and winter effects removed (standard error 3.7). The data is monthly, so a short cold spell could act faster or slower than this. Sources: EIA implied demand and NOAA population-weighted degree days. |
| Part of a gap that suggested responses close in a month | 25.9 | 59.6 | 75.5 | % | ESTIMATED | Measured on 181 months since 2010 in 15 markets (five regions, three fuels). In the month after a loss, higher output, imports and receipts and lower exports made up 60% of it in the median market. The range leaves out the slowest and the fastest tenth of these markets. At 100%, every response runs at its largest size until the gap is closed. A response whose size you enter does so at any pace. |

### Values by region

Utilization is the average of the latest four weeks, with the range of the last year. Yields are barrels of a product from 100 barrels of crude, from EIA's reports for the calendar months from December to January in the last three years. The last column says how much heating demand one colder degree adds, with its 80% range. BARREL measures it on winter months since 2010.

| Region | Utilization, % | Gasoline yield, % | Distillate yield, % | Jet fuel yield, % | Distillate demand, kb/d for each °F |
|---|---|---|---|---|---|
| East Coast | 92 (68.3 to 95.3) | 47.4 | 28.8 | 11.4 | 20.4 (15.7 to 25.2) |
| Midwest | 97.9 (84.2 to 104) | 53.2 | 30.6 | 7.17 | 1.24 (−0.262 to 2.74) |
| Gulf Coast | 100 (89.2 to 101) | 44.5 | 32.2 | 10.4 | 2.75 (−1.95 to 7.46) |
| Rocky Mountain | 94.4 (67.2 to 103) | 49.5 | 33.7 | 5.63 | 0.528 (−0.017 to 1.07) |
| West Coast | 89.8 (77 to 95.2) | 49.9 | 19.6 | 20.4 | −2.22 (−4.58 to 0.147) |

**No clear link** for the Midwest, the Gulf Coast, the Rocky Mountains and the West Coast: chance alone could explain the effect that past winters show there. BARREL says so if you use a cold snap in one of them.

### How low stocks can go

Nobody publishes how much oil a region's tanks need in order to work. BARREL takes the lowest weekly level since 2010 instead. Below it, the model counts demand that is not met, or crude runs that stop. Where stocks were lower before that year, the older level is the low end of the range.

| Lowest level, MMbbl | Gasoline | Distillate | Jet fuel | Crude |
|---|---|---|---|---|
| East Coast | 45.1 (Nov 2012) | 19.3 (Aug 2026) | 6.47 (Apr 2022) | 6.53 (Mar 2023) |
| Midwest | 41 (Oct 2026) | 21.9 (Nov 2014) | 5.45 (Nov 2015) | 78 (Jul 2014) |
| Gulf Coast | 65.1 (Sep 2012) | 33.5 (Apr 2012) | 8.9 (Dec 2022) | 132 (Dec 2011) |
| Rocky Mountain | 5.5 (Sep 2011) | 2.51 (Oct 2011) | 0.458 (Jan 2010) | 12.4 (Jun 2011) |
| West Coast | 24.1 (May 2012) | 9.8 (May 2025) | 6.83 (Jul 2014) | 41.9 (Dec 2026) |

### How the market responds

BARREL suggests responses for the largest shortages. Each one starts after a delay, builds up and never passes a limit. **No public source measures these times.** They are BARREL's judgement, so check them first.

| Response | Starts after, days | Days to full size | Reason |
|---|---|---|---|
| More imports | 14 / 21 / 35 | 7 / 14 / 21 | About ten days to arrange a cargo, then about 11 days at sea, as from Rotterdam to New York. From eastern Canada it can be sooner. |
| More from another region | 7 / 12 / 20 | 3 / 7 / 14 | Time to nominate and ship barrels by pipeline or barge. |
| Higher refinery runs | 3 / 7 / 14 | 3 / 7 / 14 | Time to buy crude and change the operating plan. |
| Fewer exports | 3 / 7 / 14 | 3 / 7 / 14 | Cargoes already sold usually load as planned, so a cut takes time. |
| Lower demand | 3 / 7 / 14 | 3 / 7 / 14 | Buyers need time to react. |
| More imports, West Coast | 21 / 28 / 42 | 7 / 14 / 21 | About ten days to arrange a cargo, then about 17 days at sea, as from South Korea to Los Angeles. |

The three numbers are low, central and high.

**The limit** is half of the room that the last five years show, tested from a quarter of that room to all of it. The room is the distance between the baseline and the most helpful value of the same calendar months: the highest for imports and receipts, the lowest for exports. For refinery runs it is the best four weeks. This is what the market has done, not a measured capacity. Three things can leave less room:

* Gasoline, distillate and jet fuel share the pipelines and ships between two regions, so they share the room there.
* A region helps only as far as its own stocks stay above their lowest level on record.
* All suggested responses together close a gap only at the speed of the past: see "Part of a gap that suggested responses close in a month" above.

**Off until you switch it on:** lower demand (0.5% / 1% / 3% of demand), and shipping less to a neighbour, because that only moves the shortage. Fewer exports are off where higher exports caused the shortage, or where buyers abroad already share the loss. If a region's tanks run dry, BARREL switches both kinds of cut in shipments on by itself.

The room for imports and exports on 18 December 2026, in kb/d:

| Region | Product | Imports now | Highest for the season | Exports now | Lowest for the season |
|---|---|---|---|---|---|
| East Coast | Gasoline | 268 | 618 | 9 | 1 |
| East Coast | Distillate | 165 | 361 | 54 | 1 |
| East Coast | Jet fuel | 14 | 86 | 27 | 0 |
| Midwest | Gasoline | 19 | 34 | 9 | 3 |
| Midwest | Distillate | 13 | 23 | 2 | 0 |
| Midwest | Jet fuel | 0 | 0 | 10 | 0 |
| Gulf Coast | Gasoline | 27 | 76 | 892 | 743 |
| Gulf Coast | Distillate | 6 | 10 | 1,259 | 769 |
| Gulf Coast | Jet fuel | 6 | 4 | 315 | 123 |
| Rocky Mountain | Distillate | 12 | 18 | 0 | 0 |
| West Coast | Gasoline | 70 | 218 | 18 | 16 |
| West Coast | Distillate | 9 | 26 | 161 | 48 |
| West Coast | Jet fuel | 50 | 122 | 24 | 13 |

"Now" is the average of the baseline over the next 90 days. The highest and the lowest are those of the same calendar months in the last five years. For Gulf Coast jet fuel imports the baseline is already beyond that value, so there is no room left.

### Who goes short after a refinery loss

If "Share the loss with buyers" is on, a loss of refinery output also cuts shipments to other regions and exports. Otherwise the region's own tanks cover it first.

| Assumption | Low | Central | High | Unit | Class | Where it comes from |
|---|---|---|---|---|---|---|
| Lost refinery output shared with buyers | 80 | 100 | 100 | % | ESTIMATED | At 100%, every buyer goes short, and the region's own tanks cover only the part of local demand. At 0% they cover the whole loss. In 6 large losses of Gulf Coast refining since 2005, the region's own tanks covered between none and 29% of the missing fuel over two months. In practice contracts decide who gets less. The range only shows how much the result depends on this. |
| How much harder a shared loss hits exports than other regions | 1.28 | 2.28 | 4.65 | times | ESTIMATED | In 6 large losses of Gulf Coast refining since 2005, exports fell 1.3 to 4.7 times as much as shipments to other regions, both in percent. The median is 2.3. At 1, both fall by the same percentage. |
| Days until buyers get less | 0 | 7 | 18 | days | SCENARIO | BARREL's assumption: barrels already on their way still arrive, and cargoes already sold usually load. Until then the region's own tanks cover the whole loss. By pipeline from Houston, the fastest trip to Atlanta takes about 7 days, and the average trip to New York Harbor 18.5 days. |

### What past storms did

The form for a hurricane starts with 27% of Gulf Coast runs lost, falling back to nothing over the recovery. BARREL tests the whole range of the past episodes:

| Episode | Largest weekly fall in crude runs | Crude not run in eight weeks, MMbbl |
|---|---|---|
| Katrina and Rita, 2005 | 54.5% | 117 |
| Gustav and Ike, 2008 | 50% | 73 |
| Isaac, 2012 | 11.9% | 19 |
| Harvey, 2017 | 37.3% | 76.8 |
| Laura, 2020 | 21.6% | 35.6 |
| Ida, 2021 | 20.3% | 30.5 |

### The ready-made scenarios

| Scenario | What happens | Where the size comes from |
|---|---|---|
| Gulf Coast refinery outage | A hypothetical 300 kb/d refinery on the Gulf Coast stops for 14 days. Buyers in other regions and abroad share the loss. | 300 kb/d is an example. 5 of the Gulf Coast's 52 refineries have a crude capacity between 250 and 350 kb/d. |
| East Coast distillate receipts | Distillate that reaches the East Coast from other regions falls by 100 kb/d for 14 days. With no response, stocks end 1.4 MMbbl below baseline. | The cut is 11% of what the East Coast receives from other regions in the baseline (911 kb/d). |
| Catalytic cracker against hydrocracker | The same hypothetical 300 kb/d Gulf Coast refinery loses one unit for 14 days: first its catalytic cracker, then its hydrocracker. | Both plants have the Gulf Coast's average mix of units. The process model works out what each one loses. |
| Summer gasoline demand | East Coast gasoline demand is 5% higher than the baseline for 60 days from 1 June. | The largest rise in East Coast summer demand from one year to the next since 2010 was 5.0%, in 2025. This leaves out the pandemic years. |
| Gulf Coast hurricane | A storm stops 27% of Gulf Coast refining and 35% of its imports and exports for a week. Ports and pipelines recover in a week, and refineries over six. Buyers in other regions and abroad share the loss. | In 6 past storm episodes, Gulf Coast refineries ran 19 to 117 MMbbl less crude over the next eight weeks than is usual for the season. The median is 54 MMbbl. This storm takes away about 54 MMbbl. |
| East Coast cold snap | The East Coast is 10°F colder than normal for 10 days in January. | The East Coast had 6 spells this cold since 2010. The coldest 10 days ended on 7 January 2018, 17°F colder than normal. |
| Late gasoline imports | Gasoline cargoes due on the East Coast over 14 days arrive 10 days late. No barrel is lost. | Imports are 10% of East Coast gasoline demand in the baseline (281 of 2,876 kb/d). The delay is BARREL's example. |
| Export pull on distillate | Foreign buyers take 200 kb/d more distillate from the Gulf Coast for 30 days. | In the last five years, monthly exports rose by 200 kb/d or more 3 times from one month to the next. The largest rise was 283 kb/d, in July 2022. After 9 of 9 such rises since 2010, exports were still higher a month later than before the rise, so BARREL does not expect them to fall below the baseline afterwards. |

### What matters most in each of them

BARREL moves one assumption at a time to its low and its high value and works out the largest gap to the baseline again, in MMbbl. The screen shows the same ranking for your own scenario, under "What matters most".

| Scenario | Largest gap in | MMbbl | First | Second | Third |
|---|---|---|---|---|---|
| Gulf Coast refinery outage | Gulf Coast gasoline | −1.14 | Days until buyers get less: 0 days to 18 days gives −0.42 to −1.87 | Crude capacity of the plant: 240 kb/d to 360 kb/d gives −0.92 to −1.37 | Days at full size: 11.2 days to 16.8 days gives −1.06 to −1.21 |
| East Coast distillate receipts | East Coast distillate | −1.27 | Size of the shock: 80 kb/d to 120 kb/d gives −0.99 to −1.55 | Days at full size: 11.2 days to 16.8 days gives −1.05 to −1.44 | Fewer East Coast distillate exports: starts after: 3 days to 14 days gives −1.16 to −1.38 |
| Gulf Coast catalytic cracker outage | Gulf Coast gasoline | −0.54 | Days until buyers get less: 0 days to 18 days gives −0.2 to −0.89 | Process model result: 0.75 times to 1.25 times gives −0.41 to −0.68 | Days at full size: 11.2 days to 16.8 days gives −0.5 to −0.57 |
| Gulf Coast hydrocracker outage | Gulf Coast distillate | −0.13 | Days until buyers get less: 0 days to 18 days gives −0.04 to −0.22 | Process model result: 0.75 times to 1.25 times gives −0.1 to −0.16 | Lost refinery output shared with buyers: 80% to 100% gives −0.15 to −0.13 |
| Summer gasoline demand | East Coast gasoline | −3.82 | Part of a gap that suggested responses close in a month: 25.9% to 75.5% gives −6.14 to −2.78 | Size of the shock: 4% to 6% gives −3.03 to −4.62 | Days at full size: 48 days to 72 days gives −3.58 to −4 |
| Gulf Coast hurricane | Gulf Coast gasoline | −8.35 | Crude runs lost: 11.9% to 54.5% gives −3.07 to −17.2 | Days until buyers get less: 0 days to 18 days gives −5.67 to −14.1 | Days to recover: 21 days to 63 days gives −6.94 to −9.06 |
| East Coast cold snap | East Coast distillate | −2.01 | Extra East Coast distillate demand for each degree: 15.67 kb/d per °F to 25.21 kb/d per °F gives −1.54 to −2.49 | Degrees colder than normal: 8 °F to 12 °F gives −1.61 to −2.42 | Days at full size: 8 days to 12 days gives −1.63 to −2.38 |
| Late gasoline imports | East Coast gasoline | −2.59 | Days late: 7 days to 13 days gives −1.82 to −3.35 | Share of imports that is late: 80% to 100% gives −2.07 to −2.59 | Higher East Coast refinery runs, for gasoline: starts after: 3 days to 14 days gives −2.56 to −2.6 |
| Export pull on distillate | Gulf Coast distillate | −6 | Size of the shock: 160 kb/d to 240 kb/d gives −4.8 to −7.2 | Days at full size: 24 days to 36 days gives −4.8 to −7.2 | – |

## 2. Reverse stress tests

A reverse test starts from an outcome, such as a level of stocks, and works out the change that leads to it.

| Question | Usual target | Usual length, days | What the answer measures |
|---|---|---|---|
| How much supply can the region lose before stocks reach the target? | Five-year low | 30 | Loss of supply |
| How much extra supply keeps stocks at or above the target? | Days of supply (20 days) | 60 | Extra supply |
| How much extra demand can the region absorb before stocks reach the target? | Five-year low | 30 | Extra demand |
| What import rate brings stocks to the target by the last day? | Starting level | 60 | Import rate |
| How much more must the region produce to bring stocks to the target by the last day? | Five-year average | 60 | Extra production |

The targets you can choose:

| Target | Meaning |
|---|---|
| Five-year low | The lowest level for the same week in the last five years. |
| Five-year average | The average level for the same week in the last five years. |
| Lowest on record | The lowest weekly level since 2010. |
| A level of your own | Any level in MMbbl that you choose. |
| Days of supply | Stocks divided by average daily demand, as in the balance. For crude, demand is refinery runs. |
| Starting level | Stocks on the day before the change begins. |

If stocks are already below the five-year low, BARREL asks about the lowest level on record instead and says so. Extra supply gets 7 days before the target counts, or 30 if stocks are below the target when it starts.

**Ranges.** The example is East Coast distillate:

| Assumption | Low | Central | High | Unit | Class | Where it comes from |
|---|---|---|---|---|---|---|
| Loss of supply: days it lasts | 24 | 30 | 36 | days | SCENARIO | This is the usual length for this question. The range of 20% either way only shows how much the answer depends on it. |
| Stocks above or below the starting path | −3.5 | 0 | 3.51 | MMbbl | ESTIMATED | 0 keeps BARREL's path. The range is how far eight in ten past baselines were from the outcome on the last day. The 80% range of the answer uses those past errors in full. |
| Target, as a share of the lowest level on record | 95 | 100 | 105 | % | SCENARIO | The lowest weekly level since 2010. The range of 5% either way only shows how much the answer depends on the target. |
| Extra supply: days it starts late | 0 | 0 | 7 | days | SCENARIO | BARREL tests what happens if the first extra barrel comes up to a week later than planned. |
| Target days of supply | 19 | 20 | 21 | days | SCENARIO | This is the usual value for this question. The range of 5% either way only shows how much the answer depends on it. |
| East Coast distillate demand for days of supply | 1,253 | 1,383 | 1,497 | kb/d | ESTIMATED | The baseline average while the change lasts. The range is the lowest and highest average of the same calendar months in 2022 to 2026. |

**What matters most.** Answers for East Coast distillate, in kb/d:

| Question | Answer | 80% range | First | Second |
|---|---|---|---|---|
| How much distillate supply can the East Coast lose before stocks reach the lowest level on record? | 238 | 121 to 355 | Stocks above or below the starting path: 121 to 355 | Loss of supply: days it lasts: 325 to 211 |
| How much extra distillate supply does the East Coast need to keep stocks at or above 20 days of supply? | 48.7 | 0 to 271 | Stocks above or below the starting path: 608 to 0 | East Coast distillate demand for days of supply: 0 to 152 |
| How much extra distillate demand can the East Coast absorb before stocks reach the lowest level on record? | 238 | 121 to 355 | Stocks above or below the starting path: 121 to 355 | Extra demand: days it lasts: 325 to 211 |
| What rate of distillate imports does the East Coast need for stocks to end at their starting level? | 244 | 168 to 322 | Target, as a share of their starting level: 220 to 268 | Import rate: days it starts late: 244 to 252 |
| How much more distillate must the East Coast produce for stocks to end at the five-year average? | 85.8 | 13.7 to 179 | Stocks above or below the starting path: 177 to 14.8 | Target, as a share of the five-year average: 60.2 to 111 |

## 3. Refinery process model

The model follows a barrel of crude through the units of a refinery. Most of its numbers are published averages of EIA for each kind of unit. **No public source says which crude one refinery runs, how full its units are or what it buys.** For a single plant, BARREL uses averages of its region and a rule for the crude.

The Gulf Coast makes 46.6 barrels of gasoline, 32.2 of diesel and heating oil and 10.8 of jet fuel from 100 barrels of crude in the model. This table moves one setting at a time to the low and the high end of its range. The effects are in the same unit:

| Setting | Low | Usual | High | Unit | Basis | Gasoline | Diesel | Jet fuel |
|---|---|---|---|---|---|---|---|---|
| Catalytic cracker: share that runs for diesel instead of gasoline | 0 | 0 | 100 | % of feed | Assumption | 0 / −6.2 | 0 / +2.5 | 0 / +0.8 |
| Hydrocracker: share of diesel-range feed | 0 | 22.5 | 100 | % of hydrocracker feed | Published | −2.3 / +1.3 | +1.6 / −5.8 | +0.5 / −1.9 |
| Hydrocracker: share that runs for naphtha instead of diesel | 0 | 20 | 100 | % of hydrocracker feed | Assumption | −0.8 / +3.3 | +1 / −4.1 | +0.3 / −1.4 |
| Reformer: octane of reformate | 90 | 100 | 100 | research octane | Assumption | −3.9 / 0 | – | – |
| Light gasoil that goes to diesel | 0 | 0 | 100 | % of the swing cut | Assumption | 0 / −3.8 | 0 / +2.7 | 0 / +0.9 |
| Share of jet in the output of jet and diesel | 16.3 | 25.1 | 25.1 | % of jet, kerosene and distillate output | Published | – | +3.8 / 0 | −3.8 / 0 |
| Heavy end of naphtha that goes to jet and diesel | 0 | 100 | 100 | % of the swing cut | Assumption | – | −3.6 / 0 | −1.2 / 0 |
| Lowest octane of the gasoline | 84.9 | 85.5 | 87 | (R+M)/2 of the blendstock before ethanol | Published | +1.3 / −2.8 | – | – |
| Highest vapor pressure of the gasoline | 7.7 | 10.1 | 10.1 | psi | Published | −2.6 / 0 | – | – |
| Light naphtha: octane | 58.7 | 62.9 | 69.1 | (R+M)/2 | Published | −0.9 / +1.7 | – | – |
| Propylene that goes to alkylation | 0 | 33 | 60 | % of FCC propylene | Assumption | −1.5 / +0.9 | – | – |
| Vacuum gasoil | 16.7 | 18.1 | 18.1 | volume % of crude | Assumption | −1 / 0 | +0.2 / 0 | +0.1 / 0 |

**When a unit stops,** the plant also cuts crude, because the feed of the unit has no home. How far it cuts is mostly judgement: few public reports say it. The table shows a plant of 300 kb/d with the average units of the Gulf Coast, at 100% of capacity, in kb/d:

| Unit that stops | Barrels of crude cut for each barrel of lost feed (range) | Crude | Gasoline | Diesel | Jet fuel |
|---|---|---|---|---|---|
| Crude unit | All of it | −300 | −77 | −76 | −29 |
| Vacuum unit | 1.5 (0 to 2.9) | −149 | −44 | −42 | −14 |
| Catalytic cracker | 1 (0 to 2.5) | −74 | −64 | −27 | −9 |
| Hydrocracker | 0.5 (0 to 1) | −17 | −3 | −16 | −5 |
| Coker | 0.25 (0 to 1) | −11 | −9 | −11 | −4 |
| Reformer | 0.5 (0 to 2.5) | −26 | −67 | −10 | −3 |
| Alkylation unit | 0.5 (0 to 2) | −8 | −25 | −2 | −1 |
| Isomerization unit | 0 (0 to 0.5) | 0 | −5 | 0 | 0 |
| Naphtha hydrotreater | 0.5 (0 to 2.5) | −26 | −67 | −10 | −3 |
| Kerosene hydrotreater | 0 (0 to 1) | 0 | 0 | 0 | 0 |
| Diesel hydrotreater | 0.25 (0 to 2) | −14 | −4 | −3 | −1 |
| Gasoil hydrotreater | 0.25 (0 to 1) | −9 | −2 | −3 | −1 |

Other rules of an outage:

| Setting | Low | Usual | High | Unit | Basis |
|---|---|---|---|---|---|
| Spare capacity that other units can use | 0 | 25 | 100 | % of the gap between base feed and highest sustained load | Assumption |
| Lost feed that the plant buys when the crude or vacuum unit stops | 0 | 50 | 100 | % of the feed lost downstream of a CDU or VDU | Assumption |
| Reformer hydrogen that other sources replace | 30 | 70 | 100 | % of lost reformer hydrogen | Assumption |
| Lowest octane of the gasoline during an outage | 81 | 85.5 | 85.5 | (R+M)/2 of the blendstock before ethanol | Assumption |

The model has 189 settings for the average US plant: 135 are published values and 54 are assumptions. [All of them](#every-setting-of-the-process-model) stand at the end of this document.

## 4. Refinery margin

The margin is the worth of the products less crude, transport, credits and running cost. The example is the Gulf Coast.

| Cost | Low | Usual | High | Unit | Basis | Source | Note |
|---|---|---|---|---|---|---|---|
| Transport of crude to the refinery | 0.65 | 1.05 | 3.26 | $/bbl of crude | Filed tariff | [Seaway Crude Pipeline Company LLC](https://www.enterpriseproducts.com/media-library/epd/7f6a34b3-058e-4352-96c7-22ef837c3ee9.pdf) | Cushing, OK to Houston, TX by pipeline. Filed tariff. |
| Natural gas | – | 4.46 | – | $/thousand cubic feet | EIA's outlook |  | EIA's outlook for December 2026, average for industrial users in the US. Large refineries often pay less. |
| Electric power | – | 8.61 | – | cents per kWh | EIA's outlook |  | EIA's outlook for December 2026, average for industrial users in the US. |
| Cash operating cost at the energy prices of 2025 | 4.3 | 4.8 | 6.5 | $/bbl of total feed | Assumption | [Valero Energy Corporation](https://investorvalero.com/news/news-details/2026/Valero-Energy-Reports-2025-Fourth-Quarter-and-Full-Year-Results/default.aspx) | Between Valero's Gulf Coast ($4.56) and Chalmette ($5.55). |
| Share of it that moves with throughput | 5 | 25 | 40 | % of cash operating cost | Assumption |  | The build-up gives about 30%, but part of the energy use does not fall with throughput. The two company cases above suggest almost nothing in the short run. |
| Money set aside for large maintenance | 0 | 0 | 1.5 | $/bbl of total feed | Assumption | [Phillips 66](https://s22.q4cdn.com/128149789/files/doc_financials/2025/q4/Phillips-66-Fourth-Quarter-2025-Earnings-Presentation-FINAL.pdf) | Left out unless you add it. Phillips 66 spent $0.83 per barrel in 2025 and Par Pacific about $1.48. |
| Renewable fuel credits (RINs) | 6.11 | 14.3 | 14.3 | $/bbl of gasoline and diesel | Assumption | [Valero Energy Corporation](https://investorvalero.com/news/news-details/2026/Valero-Energy-Reports-Third-Quarter-2026-Results/default.aspx) | What Valero worked out for the third quarter of 2026, the newest figure in BARREL. The range holds the last four quarters. |

**Stand-ins for missing prices.** EIA has spot prices for gasoline, diesel and jet fuel at a few hubs. For everything else a rule stands in. The range is a share of the value that the rule gives:

| Product or bought feed | Rule | Range | Why |
|---|---|---|---|
| Residual fuel oil | 90% of Brent | 80% to 127% | EIA publishes no free fuel oil price now. From 2012 to 2021, US refiners sold residual fuel oil at 90% of the Brent price on average. Yearly averages ran from 72% to 114%. |
| Propane, propylene and butanes | Propane, Mont Belvieu | 100% to 150% | The price of propane stands for the whole group. Propylene and butanes usually cost more, so this is on the low side. |
| Naphtha for sale | 90% of USGC gasoline | 88.9% to 117% | BARREL's assumption. EIA has only a yearly naphtha price, for buyers. It was 89% to 109% of Gulf Coast gasoline from 2012 to 2024. A refinery gets less than the buyer pays. The prices of gasoline and diesel hold the cost of renewable fuel credits (RINs). This product needs none, so BARREL takes that cost out. |
| Asphalt | Brent | 70% to 140% | BARREL's assumption. EIA has only a yearly price for buyers, delivered, and it stops in 2024. It was about 120% to 190% of Brent since 2015. A refinery gets less than that. |
| Petroleum coke | Fixed at $16 a barrel | 50% to 140% | EIA has only a yearly price for power plants, delivered. It was $8 to $23 a barrel from 2015 to 2024, and $16 in 2024. It does not follow crude. |
| Sulfur and other products | Half the fuel oil price | 0% to 200% | BARREL's assumption: half the price of fuel oil. This group mixes sulfur, which is worth little, with slurry oil, which sells close to fuel oil. |
| Unfinished gasoil for sale | Midway between WTI and the average of Gulf Coast gasoline and diesel | 85% to 115% | BARREL's assumption. No free price exists. Gasoil for crackers is worth more than crude and less than the products made from it. The prices of gasoline and diesel hold the cost of renewable fuel credits (RINs). This product needs none, so BARREL takes that cost out. |
| Gasoil | Midway between WTI and the average of Gulf Coast gasoline and diesel | 85% to 115% | BARREL's assumption. No free price exists. Gasoil for crackers is worth more than crude and less than the products made from it. The prices of gasoline and diesel hold the cost of renewable fuel credits (RINs). This product needs none, so BARREL takes that cost out. |
| Isobutane | 120% of Propane | 83.3% to 133% | BARREL's assumption. No free price exists. Butanes hold about 13% more heat per gallon than propane, and they can go into gasoline. |
| Normal butane | 120% of Propane | 83.3% to 133% | BARREL's assumption. No free price exists. Butanes hold about 13% more heat per gallon than propane, and they can go into gasoline. |
| Natural gasoline | 85% of USGC gasoline | 82.4% to 112% | BARREL's assumption. No free price exists. Natural gasoline has a lower octane than finished gasoline. The prices of gasoline and diesel hold the cost of renewable fuel credits (RINs). This product needs none, so BARREL takes that cost out. |
| Residue | 90% of Brent | 80% to 127% | EIA publishes no free fuel oil price now. From 2012 to 2021, US refiners sold residual fuel oil at 90% of the Brent price on average. Yearly averages ran from 72% to 114%. |
| Naphtha | 90% of USGC gasoline | 88.9% to 117% | BARREL's assumption. EIA has only a yearly naphtha price, for buyers. It was 89% to 109% of Gulf Coast gasoline from 2012 to 2024. A refinery gets less than the buyer pays. The prices of gasoline and diesel hold the cost of renewable fuel credits (RINs). This product needs none, so BARREL takes that cost out. |
| Jet fuel, the East Coast (PADD 1) | Gulf Coast jet plus the gap between NYH ULSD and Gulf Coast ULSD | 93% to 107% | EIA publishes no free jet price here. Jet and diesel come from the same part of the barrel, so the regional gap of diesel stands in for that of jet. |
| Gasoline, the Midwest (PADD 2) | Conventional gasoline, Gulf Coast | 100% to 100% | EIA publishes no free spot price for this region. The Gulf Coast price stands in. |
| Jet fuel, the Midwest (PADD 2) | Jet fuel, Gulf Coast | 100% to 100% | EIA publishes no free spot price for this region. The Gulf Coast price stands in. |
| Diesel and heating oil, the Midwest (PADD 2) | ULSD, Gulf Coast | 100% to 100% | EIA publishes no free spot price for this region. The Gulf Coast price stands in. |

**What matters most.** Change of the cash margin in $/bbl of crude, if one cost goes to the end of its range:

| Cost | Low end | High end |
|---|---|---|
| Renewable fuel credits (RINs) | +6.5 | 0 |
| All stand-in prices together | −1.4 | +2.9 |
| Transport of crude to the refinery | +0.4 | −2.2 |
| Cash operating cost at the energy prices of 2025 | +0.5 | −1.8 |
| Money set aside for large maintenance | 0 | −1.6 |
| Share of the operating cost that moves with throughput | 0 | 0 |

The share that moves with throughput counts only when the plant runs less than usual. The smaller it is, the more a slowdown costs.

**Prices move the margin more,** because in a month they usually change by much more than $1. The tab "Economics" shows by how much. If one published price rises by $1 a barrel and the others stay, the margin changes by:

| Price | $/bbl of crude |
|---|---|
| WTI crude, Cushing | −1.01 |
| Conventional gasoline, Gulf Coast | +0.51 |
| ULSD, Gulf Coast | +0.32 |
| Jet fuel, Gulf Coast | +0.11 |
| Brent crude, North Sea | +0.03 |
| Propane, Mont Belvieu | +0.02 |

## 5. Network

The network model looks for the cheapest pattern of movements that gives each of the five regions what it received in a month.

**Limits.** A flow can rise to its highest month of the last 5 years. Where a source publishes a capacity and the other products leave less room, the lower figure counts. **That month is not a capacity.** Two rules hold flows up. Barrels that cross a border both ways stay. And ships keep what they landed in the Lower Atlantic states, because no products pipeline from the Gulf Coast reaches Florida.

**Costs of last resort.** These four costs are not prices. They only set the order in which the model gives way when trips alone cannot supply a region. The first three stand above the dearest trip in the model:

| Change | $/bbl for distillate | Why |
|---|---|---|
| Change stocks | 20 | No public price shows what a barrel in tank is worth next month. BARREL puts the cost above every single trip in the model. So stocks change only when trips cannot do the job, or when several in a row would cost more. |
| Change exports | 25 | No public figure shows what it costs to break or add an export sale. BARREL puts it above the cost of using stocks. |
| Change refinery output | 30 | No public figure shows what it costs a refiner to change its yield for one product. BARREL puts it above the cost of changing exports. |
| Leave demand unmet | 100 | A penalty, not a price. It has to be far above every other cost, so the model leaves demand unmet only when nothing else is possible. |

**Fees and charges on a trip:**

| Charge | Low | Middle | High | Unit | Basis | Source | Note |
|---|---|---|---|---|---|---|---|
| Losses on a ship | 0.2 | 0.2 | 0.2 | % of cargo value | Public source | [Argus Media](https://www.argusmedia.com/-/media/project/argusmedia/mainsite/english/documents-and-files/methodology/argus-us-products.pdf) | The loss that Argus allows for in its delivered prices for South American ports. |
| Cargo insurance | 0.015 | 0.05 | 0.05 | % of cargo value | Public source | [Argus Media](https://www.argusmedia.com/-/media/project/argusmedia/mainsite/english/documents-and-files/methodology/argus-us-products.pdf) | The insurance cost that Argus uses in its delivered prices for South American ports. |
| Harbor maintenance fee | 0.125 | 0.125 | 0.125 | % of cargo value | Public source | [Electronic Code of Federal Regulations](https://www.ecfr.gov/api/versioner/v1/full/2026-12-01/title-19.xml?part=24&section=24.24), [US Customs Service, in the Federal Register](https://www.govinfo.gov/content/pkg/FR-1998-05-01/html/98-11644.htm) | A US federal charge on cargo loaded or unloaded at a covered port. |
| Import duty, distillate | 0 | 0.105 | 0.105 | $/bbl | Public source | [U.S. International Trade Commission](https://hts.usitc.gov/reststop/search?keyword=2710.19.11), [U.S. International Trade Commission](https://hts.usitc.gov/reststop/file?release=currentRelease&filename=General%20Note%203) | The normal US duty of 10.5 cents a barrel on oils testing 25 degrees API or more. |
| Import duty, gasoline and jet fuel | 0 | 0.525 | 0.525 | $/bbl | Public source | [U.S. International Trade Commission](https://hts.usitc.gov/reststop/search?keyword=2710.12.15), [U.S. International Trade Commission](https://hts.usitc.gov/reststop/search?keyword=2710.12.18) | The normal US duty of 52.5 cents a barrel. |
| Federal petroleum tax | 0.18 | 0.18 | 0.18 | $/bbl | Public source | [Internal Revenue Service](https://www.irs.gov/instructions/i6627) | Paid once: on domestic crude at the refinery, or on imported products at entry. |
| Loading onto a ship, Gulf Coast | 0.735 | 0.735 | 0.735 | $/bbl | Public source | [Argus Media](https://www.argusmedia.com/-/media/project/argusmedia/mainsite/english/documents-and-files/methodology/argus-us-products.pdf) | The cost that Argus assesses for moving product from the pipeline market onto a barge or ship. |
| Loading onto a ship, San Francisco | 0.63 | 0.63 | 0.63 | $/bbl | Public source | [Argus Media](https://www.argusmedia.com/-/media/project/argusmedia/mainsite/english/documents-and-files/methodology/argus-us-products.pdf) |  |
| Terminal at the destination (marginal barrel only) | 0.25 | 0.4 | 0.75 | $/bbl | Assumption | [Enterprise Refined Products Company LLC](https://www.enterpriseproducts.com/media-library/epd/1c73e20f-b708-4292-ad87-868a78818bfc.pdf), [CALNEV Pipe Line LLC (Kinder Morgan)](https://www.kindermorgan.com/item/Tariff/CALNEV/181) | Most terminal contracts are private. The range sits around the posted charges at Enterprise ($0.37 to $0.59) and North Las Vegas ($0.54). |
| Inspection (marginal barrel only) | 0.02 | 0.03 | 0.05 | $/bbl | Assumption |  | No public rate was found. Inspectors charge by the job, so the cost a barrel is small on a full cargo and larger on a barge. |
| Interest while in transit | 5.5 | 7 | 9 | % a year | Assumption |  | Each company borrows at its own rate. BARREL's worksheet starts from Treasury bill rates; most traders pay more than that. |
| Renewable fuel credits on an import | 2.52 | 5.88 | 10.1 | $/bbl | Hypothetical example |  | A round example. 14% of each gallon needs a credit that costs $1.00. The range runs from 12% at $0.50 to 16% at $1.50. No free source gives the price |

**The price of a foreign barrel is an example.** No free source gives it. It starts at the Gulf Coast price less the fuel credits, so the two cancel until you type a price.

**What matters most.** Change in the lowest total cost for September 2026, if one thing changes:

| If | Distillate | Gasoline | Jet fuel |
|---|---|---|---|
| Demand 5% lower in every region | +22.7% | −13.4% | +27% |
| Demand 5% higher in every region | +22% | +25% | +17.2% |
| Every limit 10% lower | +0.2% | +1.8% | +0.4% |
| Every limit 10% higher | −0.3% | −0.9% | −0.3% |
| No import above its 12-month high | +0.6% | +0.5% | +0.9% |
| Ship and barge freight 25% higher | +3.8% | +7.1% | +6.5% |
| Barrels from overseas $5 cheaper at the origin | −4.4% | −15.9% | −7.5% |
| Fuel credits on imports 50% dearer | +11% | +13% | – |
| Every cost at the low end of its range | −34% | −32.7% | −32.9% |
| Every cost at the high end of its range | +39.2% | +38.1% | +40.6% |
| Half of every movement fixed by contract | +2.7% | +5.8% | +0.2% |

Lower demand can raise the cost: a region then has barrels too many, and the model pays a cost of last resort to store or export them.

**Freight and tariffs.** 37 of the 45 transport costs in the model are assumptions, among them every ship and barge. [The list](#transport-costs-in-the-network) stands at the end of this document.

## 6. Supply options for the next barrel

The marginal barrel uses the transport costs and charges of section 5. It adds the time until a barrel lands:

| Way | Days until loading: low / middle / high | Basis | Why |
|---|---|---|---|
| Pipeline | 0 / 2.5 / 5 | Worked out from public figures | Products pipelines pump each grade once in a five-day cycle, so a batch waits up to five days for its slot. Lines close nominations before that, so check the carrier's calendar. |
| Tanker and barge | 5 / 10 / 15 | Assumption | Time to find a ship, reach the dock and load. No public source gives it, so enter your own if you have a ship in place. |
| Rail | 3 / 7 / 14 | Assumption | Time to line up rail cars. No public source gives it. Travel times for trains already include loading and unloading. |
| Truck | 1 / 2 / 5 | Assumption | Time to line up trucks. No public source gives it. |

One to three days to unload a ship. The freight model allows three to four port days for loading and unloading together.

| Setting | Starts with | Note |
|---|---|---|
| Volume | 300 thousand barrels | One medium-range tanker |
| Days over which it is lifted | 30 | This turns the volume into a rate that the history of a route can be compared with |
| Price at the origin | The last published spot price of that market | Where there is none, a hypothetical price stands beside the option, and BARREL does not rank it until you accept that price or type your own |

**What matters most.** Example: 300 thousand barrels of ULSD for New York Harbor, ordered on 29 December 2026. BARREL changes one thing at a time and looks which option is the cheapest then:

| If | What happens |
|---|---|
| Every cost at the low end of its range | Houston, TX, Tanker to New York Harbor on a foreign ship under the waiver becomes the cheapest. |
| Every cost at the high end of its range | The same option stays the cheapest. |
| Ship and barge freight 25% lower | Houston, TX, Tanker to New York Harbor on a foreign ship under the waiver becomes the cheapest. |
| Ship and barge freight 25% higher | The same option stays the cheapest. |
| Every trip takes its longest time | The same option stays the cheapest. |
| Example prices where none is public | Saint John, New Brunswick, Tanker to New York Harbor becomes the cheapest. Its price at the origin is hypothetical. |
| The same, fuel credits 50% lower | Saint John, New Brunswick, Tanker to New York Harbor becomes the cheapest. Its price at the origin is hypothetical. |
| The same, fuel credits 50% higher | The same option stays the cheapest. |

## Where to change an assumption

| Tool | Screen | What you can change |
|---|---|---|
| Scenarios | "Scenarios", view "Scenario", tab "Assumptions" | Any row: low, central and high value. The 80% band and the ranking follow |
| Reverse stress test | "Scenarios", view "Reverse stress test", tab "Assumptions" | The same. Question, target, start, length and the largest change you allow stand beside the answer |
| Process model | "Refineries", tab "Process model" | Crude run, crude, gasoline against diesel, extra gain or loss, each unit on or off, and every setting behind the button "Assumptions" |
| Refinery margin | "Refineries", tab "Economics" | Every cost, every price, and the way of the crude to the plant |
| Network | "Marginal barrel", tab "Network" | Cost, limit and minimum of each movement, demand, the price at each origin, fuel credits, the share fixed by contract, and the costs of last resort |
| Supply options | "Marginal barrel", tab "Supply options" | The price at each origin, every cost line, travel time, the wait to load, and the volume you can get |

Some limits are fixed in the code: the length of the horizon (364 days at most), the number of shocks (12), and the rule that stocks never fall below the lowest level on record without unmet demand. You can change that lowest level itself.

## The weakest assumptions

No public source supports these. Test them first if an answer matters to you:

1. **How fast the market responds.** All delays and build-up times in section 1 are judgement.
2. **How far a plant cuts crude when one unit stops.** Few public reports say it, and it decides the loss of diesel and jet fuel.
3. **Freight on the water.** BARREL works it out from ship earnings, distances and fuel. Nobody publishes today's rate for a route.
4. **What a foreign barrel costs at its origin,** and what fuel credits cost. Both are round examples.
5. **The crude, the unit loads and the purchases of a single refinery.** They are averages or rules.
6. **The costs of last resort in the network.** Only their order means something.

## Long tables

### Transport costs in the network

The cost of the trip alone, in $/bbl, before fees. Costs are those of December 2026, for every month that you look at.

| Movement | Typical trip | Products | Low | Middle | High | Basis |
|---|---|---|---|---|---|---|
| East Coast to the Gulf Coast by tanker and barge | Philadelphia, PA to Port Arthur, TX | distillate, gasoline and jet fuel | 4.83 | 5.52 | 6.1 | Assumption |
| East Coast to the Midwest by pipeline | Atlanta, GA to Nashville, TN | distillate, gasoline and jet fuel | 0.28 | 0.34 | 0.34 | Worked out from public figures |
| East Coast to the Midwest by tanker and barge | Pittsburgh (Coraopolis), PA to Catlettsburg, KY | distillate and gasoline | 1 | 2 | 3.75 | Assumption |
| East Coast to the West Coast by tanker and barge | New York Harbor to Los Angeles, CA | jet fuel | 6.68 | 7.82 | 11.2 | Assumption |
| Gulf Coast to the East Coast by pipeline | Houston, TX to Greensboro, NC | distillate, gasoline and jet fuel | 1.21 | 2.34 | 3.52 | Assumption |
| Gulf Coast to the East Coast by tanker and barge | Houston, TX to Port Everglades (Fort Lauderdale), FL | distillate, gasoline and jet fuel | 3.01 | 3.43 | 3.8 | Assumption |
| Gulf Coast to the Midwest by pipeline | Houston, TX to Hammond, IN | distillate, gasoline and jet fuel | 3.71 | 3.71 | 3.71 | Filed tariff |
| Gulf Coast to the Midwest by tanker and barge | Baton Rouge, LA to Cincinnati, OH | distillate, gasoline and jet fuel | 3 | 5 | 8.5 | Assumption |
| Gulf Coast to the Rocky Mountain region by pipeline | McKee refinery area (Sunray), TX to Denver, CO | distillate and gasoline | 2.15 | 3.04 | 3.04 | Filed tariff |
| Gulf Coast to the West Coast by pipeline | El Paso, TX to Phoenix, AZ | distillate, gasoline and jet fuel | 2.07 | 4.88 | 7.97 | Assumption |
| Gulf Coast to the West Coast by tanker and barge | Houston, TX to Los Angeles, CA | distillate, gasoline and jet fuel | 7.35 | 10.6 | 13.4 | Assumption |
| Midwest to the East Coast by pipeline | Toledo, OH to Pittsburgh (Coraopolis), PA | distillate, gasoline and jet fuel | 2.91 | 3.3 | 4.18 | Filed tariff |
| Midwest to the East Coast by tanker and barge | Catlettsburg, KY to Pittsburgh (Coraopolis), PA | distillate, gasoline and jet fuel | 1 | 2 | 3.75 | Assumption |
| Midwest to the Gulf Coast by pipeline | Tulsa, OK to Dallas, TX | distillate, gasoline and jet fuel | 3.53 | 3.53 | 3.53 | Filed tariff |
| Midwest to the Gulf Coast by tanker and barge | Wood River, IL to New Orleans, LA | distillate, gasoline and jet fuel | 2.5 | 4 | 7 | Assumption |
| Midwest to the Rocky Mountain region by pipeline | El Dorado, KS to Denver, CO | distillate, gasoline and jet fuel | 2.41 | 2.41 | 2.67 | Filed tariff |
| Rocky Mountain to the Midwest by pipeline | Casper, WY to Rapid City, SD | distillate, gasoline and jet fuel | 2.66 | 3.32 | 3.32 | Filed tariff |
| Rocky Mountain to the West Coast by pipeline | Salt Lake City, UT to Las Vegas, NV | distillate and gasoline | 5.17 | 7.46 | 7.46 | Filed tariff |
| Rocky Mountain to the West Coast by pipeline | Salt Lake City, UT to Spokane, WA | jet fuel | 3.5 | 5 | 8 | Assumption |
| West Coast to the Gulf Coast by tanker and barge | Los Angeles, CA to Houston, TX | distillate, gasoline and jet fuel | 10 | 13.4 | 14.7 | Assumption |
| Canada to the Midwest | Regina, Saskatchewan to Fargo, ND | distillate and gasoline | 4 | 7 | 12 | Assumption |
| Caribbean to the East Coast | Willemstad, Curacao to New York Harbor | gasoline and jet fuel | 2.31 | 2.79 | 4.21 | Assumption |
| Caribbean to the Gulf Coast | Willemstad, Curacao to Houston, TX | distillate and gasoline | 2.45 | 2.97 | 4.48 | Assumption |
| Caribbean to the West Coast | Freeport, Bahamas to Los Angeles, CA | gasoline | 6 | 6.98 | 9.85 | Assumption |
| Central America to the Gulf Coast | Cartagena, Colombia to Houston, TX | gasoline | 2.18 | 2.64 | 3.97 | Assumption |
| Eastern Canada to the East Coast | Saint John, New Brunswick to Boston, MA | distillate, gasoline and jet fuel | 0.97 | 1.15 | 1.68 | Assumption |
| India to the East Coast | Jamnagar (Sikka port), India to New York Harbor | distillate, gasoline and jet fuel | 5.53 | 10 | 24.7 | Assumption |
| India to the Gulf Coast | Jamnagar (Sikka port), India to Houston, TX | gasoline | 5.83 | 10.6 | 26.1 | Assumption |
| India to the West Coast | Jamnagar (Sikka port), India to Los Angeles, CA | distillate, gasoline and jet fuel | 5.18 | 9.38 | 23.1 | Assumption |
| Mediterranean to the East Coast | Augusta, Italy to New York Harbor | distillate, gasoline and jet fuel | 4.53 | 5.53 | 8.42 | Assumption |
| Mediterranean to the Gulf Coast | Augusta, Italy to Houston, TX | gasoline | 5.95 | 7.27 | 11.1 | Assumption |
| Mexico to the East Coast | Tuxpan, Mexico to New York Harbor | distillate, gasoline and jet fuel | 2.5 | 3.03 | 4.58 | Assumption |
| Middle East to the East Coast | Jubail, Saudi Arabia to New York Harbor | distillate, gasoline and jet fuel | 5.72 | 10.4 | 25.6 | Assumption |
| Middle East to the Gulf Coast | Jubail, Saudi Arabia to Houston, TX | gasoline and jet fuel | 6.03 | 11 | 27.1 | Assumption |
| Middle East to the West Coast | Jubail, Saudi Arabia to Los Angeles, CA | gasoline | 5.58 | 10.1 | 25 | Assumption |
| Northeast Asia to the Gulf Coast | Ulsan, South Korea to Houston, TX | gasoline and jet fuel | 8.75 | 13 | 19.2 | Assumption |
| Northeast Asia to the West Coast | Ulsan, South Korea to Los Angeles, CA | distillate, gasoline and jet fuel | 5.42 | 6.62 | 10.1 | Assumption |
| Northwest Europe to the East Coast | Rotterdam, Netherlands to New York Harbor | distillate, gasoline and jet fuel | 3.77 | 4.58 | 6.97 | Assumption |
| Northwest Europe to the Gulf Coast | Rotterdam, Netherlands to Houston, TX | gasoline and jet fuel | 5.27 | 6.43 | 9.82 | Assumption |
| Northwest Europe to the West Coast | Rotterdam, Netherlands to Los Angeles, CA | gasoline and jet fuel | 7.46 | 10.9 | 15.9 | Assumption |
| Singapore and Southeast Asia to the West Coast | Singapore to Los Angeles, CA | gasoline and jet fuel | 3.99 | 7.14 | 17.5 | Assumption |
| South America to the East Coast | Cartagena, Colombia to New York Harbor | distillate, gasoline and jet fuel | 2.38 | 2.88 | 4.35 | Assumption |
| South America to the Gulf Coast | Cartagena, Colombia to Houston, TX | distillate, gasoline and jet fuel | 2.18 | 2.64 | 3.97 | Assumption |
| Western Canada to the Rocky Mountain region | Calgary, Alberta to Billings, MT | distillate and gasoline | 6 | 10 | 16 | Assumption |
| Western Canada to the West Coast | Vancouver (Westridge), British Columbia to San Francisco, CA | distillate, gasoline and jet fuel | 1.44 | 1.73 | 2.58 | Assumption |

### Every setting of the process model

Values for the average US plant. A plant of a region starts from the averages of that region for its unit loads, its crude, its purchases and its share of jet fuel. The screen shows those values.

#### Operation

| Setting | Unit of the plant | Low | Usual | High | Measured in | Source |
|---|---|---|---|---|---|---|
| Crude unit: usual load | Crude unit | 85.4 | 85.4 | 85.4 | % of stream-day capacity | [U.S. Energy Information Administration](https://www.eia.gov/opendata/bulk/PET.zip) |
| Crude unit: highest load that it can hold | Crude unit | 92.6 | 94.8 | 96.4 | % of stream-day capacity | [U.S. Energy Information Administration](https://www.eia.gov/petroleum/refinerycapacity/refcap26.xlsx) |
| Vacuum unit: usual load | Vacuum unit | 65 | 80 | 92 | % of stream-day capacity | Assumption |
| Vacuum unit: highest load that it can hold | Vacuum unit | 88 | 92 | 95 | % of stream-day capacity | Assumption |
| Coker: usual load | Coker | 75.7 | 75.7 | 75.7 | % of stream-day capacity | [U.S. Energy Information Administration](https://www.eia.gov/opendata/bulk/PET.zip) |
| Coker: highest load that it can hold | Coker | 89.7 | 92 | 95.1 | % of stream-day capacity | [U.S. Energy Information Administration](https://www.eia.gov/petroleum/refinerycapacity/refcap26.xlsx) |
| Gasoil hydrotreater: usual load | Gasoil hydrotreater | 65 | 80 | 92 | % of stream-day capacity | Assumption |
| Gasoil hydrotreater: highest load that it can hold | Gasoil hydrotreater | 88 | 92 | 95 | % of stream-day capacity | Assumption |
| Catalytic cracker: usual load | Catalytic cracker | 79.8 | 79.8 | 79.8 | % of stream-day capacity | [U.S. Energy Information Administration](https://www.eia.gov/opendata/bulk/PET.zip) |
| Catalytic cracker: highest load that it can hold | Catalytic cracker | 92 | 93.9 | 95.5 | % of stream-day capacity | [U.S. Energy Information Administration](https://www.eia.gov/petroleum/refinerycapacity/refcap26.xlsx) |
| Hydrocracker: usual load | Hydrocracker | 76.3 | 76.3 | 76.3 | % of stream-day capacity | [U.S. Energy Information Administration](https://www.eia.gov/opendata/bulk/PET.zip) |
| Hydrocracker: highest load that it can hold | Hydrocracker | 90 | 92.9 | 95.9 | % of stream-day capacity | [U.S. Energy Information Administration](https://www.eia.gov/petroleum/refinerycapacity/refcap26.xlsx) |
| Naphtha hydrotreater: usual load | Naphtha hydrotreater | 65 | 80 | 92 | % of stream-day capacity | Assumption |
| Naphtha hydrotreater: highest load that it can hold | Naphtha hydrotreater | 88 | 92 | 95 | % of stream-day capacity | Assumption |
| Reformer: usual load | Reformer | 78.4 | 78.4 | 78.4 | % of stream-day capacity | [U.S. Energy Information Administration](https://www.eia.gov/opendata/bulk/PET.zip) |
| Reformer: highest load that it can hold | Reformer | 90 | 92.5 | 95.2 | % of stream-day capacity | [U.S. Energy Information Administration](https://www.eia.gov/petroleum/refinerycapacity/refcap26.xlsx) |
| Isomerization unit: usual load | Isomerization unit | 65 | 80 | 92 | % of stream-day capacity | Assumption |
| Isomerization unit: highest load that it can hold | Isomerization unit | 88 | 92 | 95 | % of stream-day capacity | Assumption |
| Alkylation unit: usual load | Alkylation unit | 65 | 80 | 92 | % of stream-day capacity | Assumption |
| Alkylation unit: highest load that it can hold | Alkylation unit | 88 | 92 | 95 | % of stream-day capacity | Assumption |
| Kerosene hydrotreater: usual load | Kerosene hydrotreater | 65 | 80 | 92 | % of stream-day capacity | Assumption |
| Kerosene hydrotreater: highest load that it can hold | Kerosene hydrotreater | 88 | 92 | 95 | % of stream-day capacity | Assumption |
| Diesel hydrotreater: usual load | Diesel hydrotreater | 65 | 85 | 92 | % of stream-day capacity | Assumption |
| Diesel hydrotreater: highest load that it can hold | Diesel hydrotreater | 88 | 92 | 95 | % of stream-day capacity | Assumption |
| Hydrocracker: share of diesel-range feed | Hydrocracker | 0 | 34.2 | 100 | % of hydrocracker feed | [U.S. Energy Information Administration](https://www.eia.gov/petroleum/refinerycapacity/refcap26.xlsx) |
| Hydrocracker: share that runs for naphtha instead of diesel | Hydrocracker | 0 | 20 | 100 | % of hydrocracker feed | Assumption |
| Catalytic cracker: share that runs for diesel instead of gasoline | Catalytic cracker | 0 | 0 | 100 | % of feed | Assumption |
| Reformer: octane of reformate | Reformer | 90 | 100 | 100 | research octane | Assumption |
| Asphalt plant: usual load |  | 51 | 51 | 51 | % of asphalt capacity | [U.S. Energy Information Administration](https://www.eia.gov/opendata/bulk/PET.zip) |
| Extra volume gain of the whole plant, or loss if negative |  | −1 | 0 | 1 | % of crude | Assumption |

#### Crude

| Setting | Unit of the plant | Low | Usual | High | Measured in | Source |
|---|---|---|---|---|---|---|
| Propane and butane |  | 2.23 | 2.69 | 3.28 | volume % of crude | Assumption |
| Light naphtha |  | 6.56 | 7.89 | 8.77 | volume % of crude | Assumption |
| Heavy naphtha |  | 19.4 | 20.5 | 21.6 | volume % of crude | Assumption |
| Kerosene |  | 11.1 | 11.9 | 12.7 | volume % of crude | Assumption |
| Diesel |  | 13.4 | 14.3 | 15.2 | volume % of crude | Assumption |
| Atmospheric gasoil |  | 7.72 | 8.65 | 8.74 | volume % of crude | Assumption |
| Vacuum gasoil |  | 17.4 | 18.6 | 19 | volume % of crude | Assumption |
| Vacuum residue |  | 14.7 | 15.6 | 17.9 | volume % of crude | Assumption |
| Heavy end of naphtha, 325 to 375 °F |  | 3.74 | 4.68 | 5.61 | volume % of crude | Assumption |
| Light end of diesel, 500 to 550 °F |  | 4.3 | 4.78 | 5.26 | volume % of crude | Assumption |
| Light end of gasoil, 650 to 700 °F |  | 3.97 | 4.42 | 4.86 | volume % of crude | Assumption |
| Carbon residue of the vacuum residue |  | 18.7 | 22 | 25.3 | weight % of vacuum residue | Assumption |
| Propane in the propane and butane cut |  | 18.6 | 33.5 | 59.8 | volume % of the LPG cut | [Equinor](https://www.equinor.com/energy/crude-oil-assays) |
| Isobutane in the propane and butane cut |  | 12.5 | 14.8 | 17.9 | volume % of the LPG cut | [Equinor](https://www.equinor.com/energy/crude-oil-assays) |
| Normal butane in the propane and butane cut |  | 27.5 | 51.7 | 68.9 | volume % of the LPG cut | [Equinor](https://www.equinor.com/energy/crude-oil-assays) |

#### Yields of the units

| Setting | Unit of the plant | Low | Usual | High | Measured in | Source |
|---|---|---|---|---|---|---|
| FCC gasoline | Catalytic cracker | 51.5 | 56.6 | 57.3 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Light cycle oil | Catalytic cracker | 15.8 | 15.9 | 19.7 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Slurry oil | Catalytic cracker | 9.16 | 10.6 | 13.1 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Butylenes | Catalytic cracker | 8.31 | 9.71 | 9.9 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Propylene | Catalytic cracker | 7.72 | 8.71 | 9.14 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Catalyst coke | Catalytic cracker | 4.33 | 4.4 | 6.95 | volume % of feed | [U.S. Energy Information Administration](https://www.eia.gov/opendata/bulk/PET.zip) |
| Normal butane | Catalytic cracker | 4.23 | 5 | 5.53 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Propane | Catalytic cracker | 2.61 | 2.81 | 2.81 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Isobutane | Catalytic cracker | 1.13 | 1.3 | 1.43 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Fuel gas | Catalytic cracker | 0.74 | 1.1 | 1.46 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Hydrogen sulfide | Catalytic cracker | 0.01 | 0.99 | 0.99 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Volume gain | Catalytic cracker | 15.9 | 17.1 | 18.1 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Hydrocracked diesel | Hydrocracker | 53.9 | 53.9 | 54.8 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Hydrocracked heavy naphtha | Hydrocracker | 30.7 | 31.4 | 36.8 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Hydrocracked kerosene | Hydrocracker | 10.7 | 10.7 | 10.9 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Hydrocracked light naphtha | Hydrocracker | 12.1 | 12.1 | 12.1 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Hydrogen sulfide | Hydrocracker | 0.29 | 2.05 | 2.17 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Isobutane | Hydrocracker | 3.88 | 3.88 | 3.88 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Propane | Hydrocracker | 1.83 | 1.83 | 1.83 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Normal butane | Hydrocracker | 1.91 | 1.91 | 1.91 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Fuel gas | Hydrocracker | 0.316 | 0.316 | 0.316 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Volume gain | Hydrocracker | 13.3 | 18.1 | 19.6 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Hydrogen that it uses | Hydrocracker | 8.23 | 9.88 | 12.6 | volume % of feed, fuel oil equivalent barrels | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Coker gasoil | Coker | 28 | 32.7 | 38.8 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Petroleum coke | Coker | 16.2 | 26.6 | 34.6 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Coker distillate | Coker | 21.3 | 25 | 29.8 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Coker naphtha | Coker | 14 | 16 | 18.5 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Fuel gas | Coker | 7.95 | 9.43 | 10.4 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Hydrogen sulfide | Coker | 0.14 | 1.11 | 1.27 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Volume gain | Coker | 9.45 | 10.9 | 13.8 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Reformate | Reformer | 83.1 | 84 | 87.9 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Hydrogen | Reformer | 5.76 | 5.76 | 6.99 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Propane | Reformer | 1.9 | 4.08 | 4.45 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Fuel gas | Reformer | 2.28 | 3.59 | 3.89 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Normal butane | Reformer | 1.08 | 2.49 | 2.73 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Isobutane | Reformer | 0.91 | 1.56 | 1.68 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Volume gain | Reformer | 0.45 | 1.51 | 2.2 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Isomerate | Isomerization unit | 99.5 | 99.5 | 99.5 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Propane | Isomerization unit | 1.62 | 1.62 | 1.62 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Isobutane | Isomerization unit | 1.21 | 1.21 | 1.21 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Fuel gas | Isomerization unit | 0.12 | 0.12 | 0.12 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Normal butane | Isomerization unit | 0.05 | 0.05 | 0.05 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Volume gain | Isomerization unit | 2.45 | 2.45 | 2.45 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Hydrogen that it uses | Isomerization unit | 0.83 | 0.83 | 0.83 | volume % of feed, fuel oil equivalent barrels | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Treated gasoil | Gasoil hydrotreater | 98.9 | 98.9 | 99.2 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Naphtha (by-product) | Gasoil hydrotreater | 3.1 | 3.1 | 3.2 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Hydrogen sulfide | Gasoil hydrotreater | 0.21 | 2.11 | 4.55 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Propane | Gasoil hydrotreater | 0.15 | 0.18 | 0.18 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Normal butane | Gasoil hydrotreater | 0.11 | 0.13 | 0.13 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Isobutane | Gasoil hydrotreater | 0.1 | 0.12 | 0.12 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Fuel gas | Gasoil hydrotreater | 0.1 | 0.1 | 0.12 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Volume gain | Gasoil hydrotreater | 2.76 | 4.66 | 7.39 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Hydrogen that it uses | Gasoil hydrotreater | 0.21 | 2.11 | 4.55 | volume % of feed, fuel oil equivalent barrels | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Treated kerosene | Kerosene hydrotreater | 101 | 101 | 101 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Hydrogen sulfide | Kerosene hydrotreater | 0.02 | 0.29 | 0.56 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Naphtha (by-product) | Kerosene hydrotreater | 0.23 | 0.23 | 0.23 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Propane | Kerosene hydrotreater | 0.02 | 0.02 | 0.02 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Isobutane | Kerosene hydrotreater | 0.01 | 0.01 | 0.01 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Normal butane | Kerosene hydrotreater | 0.01 | 0.01 | 0.01 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Fuel gas | Kerosene hydrotreater | 0.01 | 0.01 | 0.01 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Volume gain | Kerosene hydrotreater | 0.97 | 1.52 | 1.68 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Hydrogen that it uses | Kerosene hydrotreater | 1.14 | 1.72 | 2.3 | volume % of feed, fuel oil equivalent barrels | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Treated diesel | Diesel hydrotreater | 97.8 | 98.2 | 98.7 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Naphtha (by-product) | Diesel hydrotreater | 2.46 | 2.47 | 2.49 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Hydrogen sulfide | Diesel hydrotreater | 0.06 | 1.06 | 1.63 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Propane | Diesel hydrotreater | 0.17 | 0.18 | 0.18 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Fuel gas | Diesel hydrotreater | 0.14 | 0.14 | 0.14 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Isobutane | Diesel hydrotreater | 0.12 | 0.13 | 0.13 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Normal butane | Diesel hydrotreater | 0.12 | 0.12 | 0.12 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Volume gain | Diesel hydrotreater | 0.98 | 2.3 | 3.38 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Hydrogen that it uses | Diesel hydrotreater | 1.31 | 2.12 | 3.03 | volume % of feed, fuel oil equivalent barrels | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Treated diesel from cracked feed | Diesel hydrotreater | 95.7 | 95.7 | 96.9 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Naphtha (by-product) from cracked feed | Diesel hydrotreater | 4.58 | 6.34 | 6.34 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Hydrogen sulfide from cracked feed | Diesel hydrotreater | 0.05 | 0.49 | 5.31 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Propane from cracked feed | Diesel hydrotreater | 0.32 | 0.45 | 0.45 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Fuel gas from cracked feed | Diesel hydrotreater | 0.27 | 0.38 | 0.38 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Isobutane from cracked feed | Diesel hydrotreater | 0.23 | 0.32 | 0.32 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Normal butane from cracked feed | Diesel hydrotreater | 0.22 | 0.31 | 0.31 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Volume gain from cracked feed | Diesel hydrotreater | 2.2 | 3.99 | 8.81 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Hydrogen that it uses from cracked feed | Diesel hydrotreater | 3.07 | 5.6 | 5.9 | volume % of feed, fuel oil equivalent barrels | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Treated naphtha | Naphtha hydrotreater | 100 | 100 | 100 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Fuel gas | Naphtha hydrotreater | 0.21 | 0.22 | 0.23 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Hydrogen sulfide | Naphtha hydrotreater | 0 | 0.06 | 0.13 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Volume gain | Naphtha hydrotreater | 0.21 | 0.28 | 0.36 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Hydrogen that it uses | Naphtha hydrotreater | 0.21 | 0.24 | 0.28 | volume % of feed, fuel oil equivalent barrels | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Treated naphtha from coker naphtha | Naphtha hydrotreater | 100 | 100 | 100 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Fuel gas from coker naphtha | Naphtha hydrotreater | 3.72 | 3.86 | 3.86 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Hydrogen sulfide from coker naphtha | Naphtha hydrotreater | 0.09 | 0.92 | 0.92 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Volume gain from coker naphtha | Naphtha hydrotreater | 3.81 | 4.78 | 4.79 | volume % of feed | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Hydrogen that it uses from coker naphtha | Naphtha hydrotreater | 3.75 | 4.2 | 4.2 | volume % of feed, fuel oil equivalent barrels | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Butylenes for a barrel of alkylate from butylenes | Alkylation unit | – | 0.575 | – | barrels | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Isobutane for a barrel of alkylate from butylenes | Alkylation unit | – | 0.65 | – | barrels | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Propylene for a barrel of alkylate from propylene | Alkylation unit | – | 0.567 | – | barrels | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Isobutane for a barrel of alkylate from propylene | Alkylation unit | – | 0.734 | – | barrels | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |

#### Blending

| Setting | Unit of the plant | Low | Usual | High | Measured in | Source |
|---|---|---|---|---|---|---|
| Share of jet in the output of jet and diesel |  | 17.9 | 27 | 27.2 | % of jet, kerosene and distillate output | [U.S. Energy Information Administration](https://www.eia.gov/opendata/bulk/PET.zip) |
| Heavy end of naphtha that goes to jet and diesel |  | 0 | 100 | 100 | % of the swing cut | Assumption |
| Light end of diesel that may go to jet |  | 0 | 100 | 100 | % of the swing cut | Assumption |
| Light gasoil that goes to diesel |  | 0 | 0 | 100 | % of the swing cut | Assumption |
| Most residue in catalytic cracker feed |  | 0 | 10 | 20 | % of FCC feed | Assumption |
| Slurry oil sold for other uses than fuel oil |  | 0 | 20 | 50 | % of slurry oil | Assumption |
| Own butane that can become isobutane |  | 0 | 90 | 100 | % of the plant's own normal butane | Assumption |
| Propylene that goes to alkylation | Alkylation unit | 0 | 33 | 60 | % of FCC propylene | Assumption |
| Lowest octane of the gasoline |  | 84.9 | 85.5 | 87 | (R+M)/2 of the blendstock before ethanol | [U.S. Energy Information Administration](https://www.eia.gov/outlooks/aeo/nems/documentation/lfmm/pdf/LFMM_AEO2025.pdf) |
| Highest vapor pressure of the gasoline |  | 7.7 | 10.1 | 10.1 | psi | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Cracked gasoline: octane |  | 82.5 | 83.3 | 84 | (R+M)/2 | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Cracked gasoline: vapor pressure |  | 7.1 | 7.1 | 7.1 | psi | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Reformate: octane |  | 94.2 | 94.2 | 94.2 | (R+M)/2 | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Reformate: vapor pressure |  | 3.6 | 3.6 | 3.6 | psi | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Alkylate from butylenes: octane |  | 94 | 94 | 94 | (R+M)/2 | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Alkylate from butylenes: vapor pressure |  | 4.6 | 4.6 | 4.6 | psi | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Alkylate from propylene: octane |  | 88.8 | 88.8 | 88.8 | (R+M)/2 | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Alkylate from propylene: vapor pressure |  | 5.8 | 5.8 | 5.8 | psi | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Isomerate: octane |  | 81.5 | 81.5 | 81.5 | (R+M)/2 | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Isomerate: vapor pressure |  | 13.2 | 13.2 | 13.2 | psi | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Hydrocracked light naphtha: octane |  | 84.5 | 84.5 | 84.5 | (R+M)/2 | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Hydrocracked light naphtha: vapor pressure |  | 11.1 | 11.1 | 11.1 | psi | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Natural gasoline: octane |  | 72.5 | 72.5 | 72.5 | (R+M)/2 | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Natural gasoline: vapor pressure |  | 12 | 12 | 12 | psi | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Butane: octane |  | 90.2 | 90.2 | 90.2 | (R+M)/2 | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Butane: vapor pressure |  | 59 | 59 | 59 | psi | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Light naphtha: octane |  | 58.7 | 62.9 | 69.1 | (R+M)/2 | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Light naphtha: vapor pressure |  | 9.2 | 11.6 | 13.9 | psi | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |
| Heavy naphtha: octane |  | 50 | 60 | 68 | (R+M)/2 | Assumption |
| Heavy naphtha: vapor pressure |  | 1.9 | 2.1 | 2.2 | psi | [U.S. Energy Information Administration](https://github.com/EIAgov/NEMS) |

#### Purchases

| Setting | Unit of the plant | Low | Usual | High | Measured in | Source |
|---|---|---|---|---|---|---|
| Gasoil bought |  | 1.47 | 1.47 | 1.47 | % of crude input | [U.S. Energy Information Administration](https://www.eia.gov/opendata/bulk/PET.zip) |
| Isobutane bought |  | 1.52 | 1.52 | 1.52 | % of crude input | [U.S. Energy Information Administration](https://www.eia.gov/opendata/bulk/PET.zip) |
| Normal butane bought |  | 0.86 | 0.86 | 0.86 | % of crude input | [U.S. Energy Information Administration](https://www.eia.gov/opendata/bulk/PET.zip) |
| Natural gasoline bought |  | 0.54 | 0.54 | 0.54 | % of crude input | [U.S. Energy Information Administration](https://www.eia.gov/opendata/bulk/PET.zip) |
| Gasoil that the crackers lack and the plant buys |  | 0 | 0 | 100 | % of the missing gasoil | Assumption |

#### Outages

| Setting | Unit of the plant | Low | Usual | High | Measured in | Source |
|---|---|---|---|---|---|---|
| Spare capacity that other units can use |  | 0 | 25 | 100 | % of the gap between base feed and highest sustained load | Assumption |
| Lost feed that the plant buys when the crude or vacuum unit stops |  | 0 | 50 | 100 | % of the feed lost downstream of a CDU or VDU | Assumption |
| Reformer hydrogen that other sources replace |  | 30 | 70 | 100 | % of lost reformer hydrogen | Assumption |
| Lowest octane of the gasoline during an outage |  | 81 | 85.5 | 85.5 | (R+M)/2 of the blendstock before ethanol | Assumption |
| Vacuum unit: crude not run for each barrel of lost feed | Vacuum unit | 0 | 1.5 | 2.9 | barrels of crude not run per barrel of unit feed lost | Assumption |
| Catalytic cracker: crude not run for each barrel of lost feed | Catalytic cracker | 0 | 1 | 2.5 | barrels of crude not run per barrel of unit feed lost | Assumption |
| Hydrocracker: crude not run for each barrel of lost feed | Hydrocracker | 0 | 0.5 | 1 | barrels of crude not run per barrel of unit feed lost | Assumption |
| Coker: crude not run for each barrel of lost feed | Coker | 0 | 0.25 | 1 | barrels of crude not run per barrel of unit feed lost | Assumption |
| Reformer: crude not run for each barrel of lost feed | Reformer | 0 | 0.5 | 2.5 | barrels of crude not run per barrel of unit feed lost | Assumption |
| Alkylation unit: crude not run for each barrel of lost feed | Alkylation unit | 0 | 0.5 | 2 | barrels of crude not run per barrel of unit feed lost | Assumption |
| Isomerization unit: crude not run for each barrel of lost feed | Isomerization unit | 0 | 0 | 0.5 | barrels of crude not run per barrel of unit feed lost | Assumption |
| Naphtha hydrotreater: crude not run for each barrel of lost feed | Naphtha hydrotreater | 0 | 0.5 | 2.5 | barrels of crude not run per barrel of unit feed lost | Assumption |
| Kerosene hydrotreater: crude not run for each barrel of lost feed | Kerosene hydrotreater | 0 | 0 | 1 | barrels of crude not run per barrel of unit feed lost | Assumption |
| Diesel hydrotreater: crude not run for each barrel of lost feed | Diesel hydrotreater | 0 | 0.25 | 2 | barrels of crude not run per barrel of unit feed lost | Assumption |
| Gasoil hydrotreater: crude not run for each barrel of lost feed | Gasoil hydrotreater | 0 | 0.25 | 1 | barrels of crude not run per barrel of unit feed lost | Assumption |
