# Model validation

How far can you trust each model in BARREL, an application for US physical oil markets? Every forecast was tested on past data that it had not seen, and compared with simple rules such as "no change" or "the same as last year". Regimes and other signals describe the market. They were tested in other ways, which their sections explain. [METHODOLOGY.md](METHODOLOGY.md) explains how the models work.

`tools/build_validation_doc.py` writes this file from the stored test results in `data/models`. Do not edit it by hand. Every training writes it again. The newest week in the live dataset ends on 18 December 2026.

## In short

* **Use the weekly forecasts of closing stocks, product supplied, production, imports, crude runs and refinery utilization.** Since 2022, their average miss was 9% to 21% smaller than that of the simple rule that had done best before. It was 8% to 15% smaller than that of the rule that turned out best. The gain grows with the horizon: for stocks it is 6% at 1 week and 17% at 12 weeks.
* **National stocks gain less than regional ones.** On closing stocks, the average miss was 7% smaller for the United States. For the PADDs, EIA's five regions, it was 11% to 15% smaller. For US commercial crude 4 weeks ahead, that is 8.2 million barrels instead of 9.3. For US gasoline closing stocks, the gain could be luck. For US distillate closing stocks, BARREL shows a simple rule, because the models did not beat it by 2% in 2015 to 2021. Since then, the models would have missed by 11% less.
* **Do not rely on the weekly forecast of exports.** A simple rule does about as well.
* **The 80% ranges of the weekly forecasts are about right now, but they failed in the pandemic.** Since 2022 they held 82% to 86% of outcomes. In forecasts made in 2020 for 12 weeks ahead, they held 71% of stock levels and only 55% of crude runs.
* **The monthly balance is useful for where stocks will stand, not for whether one month builds or draws.** Its average miss on closing stocks was 18% smaller than that of the best simple rule (9% smaller for the United States). On the stock change within one month it was 1% larger.
* **The nowcast of the next weekly report is a little better than simple rules.** Its average miss on stocks was 8% smaller than that of the best simple rule. It called the direction right in 65% of cases, against 57% for the five-year average change.
* **The price model does not beat the last known price.** Fair value of the New York to Gulf Coast ULSD spread missed by 5.0 cents a gallon on average. Assuming no change missed by 2.8 cents. Use it to ask whether the spread looks normal, never as a forecast.
* **Regimes, analogs, unusual combinations and the tightness score describe the market. They do not forecast it.** The middle outcome after similar weeks was a better guess than a simple rule in 1 of 288 tests, and a worse one in 115. The regimes of US gasoline and US jet fuel are unstable, so do not rely on them.
* **Nothing has been proven live yet.** All of this is backtesting on today's revised data, because EIA's first releases are not open to automated tools. Results in real time may be weaker. By how much is not known. The ledger, which keeps estimates written down before a report, has no outcome yet. No model has been tested as a trading rule.

## Summary

| Model | Question | How far ahead | Skill against the best simple rule | Against the rule that turned out best | 80% range held | Verdict |
|---|---|---|---|---|---|---|
| Weekly closing stocks | Where will closing stocks stand? | 1, 4, 8 and 12 weeks | 12% (6% at 1 week, 17% at 12) | 9% | 82% | **Use it.** BARREL shows a simple rule instead for US distillate closing stocks. For US gasoline closing stocks, the gain could be luck. |
| Weekly product supplied | How high will US implied demand be? | 1, 4, 8 and 12 weeks | 15% (12% at 1 week, 21% at 12) | 13% | 86% | **Use it.** |
| Weekly production | How much will refiners, blenders and US oil fields produce? | 1, 4, 8 and 12 weeks | 20% (10% at 1 week, 25% at 12) | 12% | 84% | **Use it.** BARREL shows a simple rule instead for Gulf Coast finished gasoline production and US crude field production. |
| Weekly imports | How much will arrive from abroad? | 1, 4, 8 and 12 weeks | 9% (5% at 1 week, 13% at 12) | 8% | 84% | **Use it.** |
| Weekly exports | How much will leave the United States? | 1, 4, 8 and 12 weeks | 4% (0% at 1 week, 6% at 12) | 0% | 84% | **Context only:** it is hardly better than a simple rule. BARREL shows a simple rule instead for US jet fuel exports and US crude exports. |
| Weekly crude runs | How much crude will refineries run? | 1, 4, 8 and 12 weeks | 21% (6% at 1 week, 32% at 12) | 14% | 86% | **Use it.** |
| Weekly refinery utilization | How full will refineries run? | 1, 4, 8 and 12 weeks | 20% (5% at 1 week, 29% at 12) | 15% | 86% | **Use it.** |
| Monthly closing stocks | Where will stocks stand at the end of each month? | 1 to 6 months | 18% | 13% | 84% | **Use it.** From month 4, it does not beat the simple rule for West Coast jet fuel, East Coast distillate and US distillate, so the rule takes over there. |
| Monthly flows | What will production, trade, demand and runs be? | 1 to 6 months | 9% | −1% | 84% | **Use with care:** another simple rule did about as well. |
| Monthly stock change | Will stocks build or draw in one given month? | 1 to 6 months | −1% | −3% | 83% | **Context only:** it does not beat the best simple rule. |
| Nowcast of closing stocks | What closing stocks will the next report show? | Next report | 8% | 7% | 80% | **Use it.** BARREL shows a simple rule instead for Rocky Mountain jet fuel closing stocks. |
| Nowcast of refinery utilization | What refinery utilization will the next report show? | Next report | 4% | 4% | 82% | **Use with care:** the gain is small. BARREL shows a simple rule instead for East Coast refinery utilization and West Coast refinery utilization. |
| Fair value of the New York to Gulf Coast ULSD spread | What has ULSD in New York usually cost over the Gulf Coast in conditions like these? | The week after the report | −82% (against no change) | −82% | 78% | **Context only:** it does not beat "no change". |
| Market regimes | Which kind of market is this, and how long do such spells last? | The present | Not a forecast, so there is nothing to beat | – | None given | **Context only:** a description. Rated stable in 14, fairly stable in 8 and unstable in 2 of 24 markets. Do not rely on it for US gasoline and US jet fuel. |
| Historical analogs | When did this market last look like this, and what followed? | 1, 2, 4 and 8 weeks | Range of outcomes: better in 40 of 288 tests. Single guess: better in 1, worse in 115 | – | Not measured | **Context only:** history, not a forecast. |
| Unusual combinations | In which weeks is the mix of all figures of a region odd? | The present | Cannot be tested: no list of truly odd weeks exists | – | None given | **Context only:** a prompt to look closer. |
| Tightness score | How tight is this market against the last five years? | The present | A high score came before higher prices over 4 weeks in 0 of 24 markets | – | None given | **Context only:** a summary of today's figures. |

**Average miss** is the mean absolute error (MAE): the average size of a miss, in barrels, points or cents. **Skill** says how much smaller it is than the average miss of the best simple rule. A skill of 10% means that a typical miss of 1.0 million barrels becomes 0.9. Zero or less means that the simple rule does as well or better. For a group of series, it comes from the geometric mean of their error ratios, so each series counts the same.

**The best simple rule** is the one that did best in 2015 to 2021, because a trader could have chosen it in advance. The next column takes the rule that turned out best since 2022, which is harder to beat. On the screen, BARREL's sentences about a forecast use this harder comparison, so the gain there is often smaller than here.

**80% range held** (coverage) is the share of outcomes that fell inside the range. It should be near 80%. Much less means that the range is too narrow.

**The verdict** follows three checks. Their limits are a judgement, and were set after the tests had run:

1. The skill is at least 5%.
2. The skill is still at least 2% against the simple rule that turned out best in the test years.
3. In at least half of the forecasts that use a model, the gain is clearly more than luck. The monthly results cannot be checked for this.

**Use it:** all checks hold. **Use with care:** the first or the second holds. **Context only:** neither holds, or the result is not a forecast.

**Other words.** Horizon: the number of weeks between the latest report week and the week that is forecast. Measure: what is forecast, for example closing stocks or imports. Product supplied: EIA's measure of implied demand, not of measured consumption. Nowcast: an estimate of the next weekly report. PADD: one of the five regions in which EIA reports. ULSD: ultra-low sulfur diesel. MMbbl: million barrels. kb/d: thousand barrels a day. c/gal: cents a gallon.

## Contents

1. [How the tests work](#1-how-the-tests-work)
2. [Weekly forecasts](#2-weekly-forecasts)
3. [Monthly forward balance](#3-monthly-forward-balance)
4. [Nowcast of the next weekly report](#4-nowcast-of-the-next-weekly-report)
5. [Fair value of the New York to Gulf Coast ULSD spread](#5-fair-value-of-the-new-york-to-gulf-coast-ulsd-spread)
6. [Market regimes](#6-market-regimes)
7. [Historical analogs](#7-historical-analogs)
8. [Unusual combinations](#8-unusual-combinations)
9. [Tightness score](#9-tightness-score)
10. [Versions, and how to repeat a training](#10-versions-and-how-to-repeat-a-training)
11. [Live record and monitoring](#11-live-record-and-monitoring)
12. [What has not been tested](#12-what-has-not-been-tested)
13. [Long tables](#13-long-tables)

---

## 1. How the tests work

### Only what was public counts

Every test walks through history (a walk-forward test). At each step a model learns from, and sees, only what was public at that moment. Then its result is compared with what was published later.

| Data | Counts as public |
|---|---|
| Weekly report | At its release, normally Wednesday at 10:30 a.m. Eastern, five days after the week ends. Holidays move it ([METHODOLOGY.md, section 1](METHODOLOGY.md#1-rules-that-hold-everywhere)). |
| Monthly balance | At EIA's monthly release, about two months after the month |
| Daily spot prices | On the third business day after the price, at 1 p.m. This is an assumption, because EIA does not say when it posts them. |
| Weather | Two days after the day. In the forecasts, days that are not public yet count as normal. |

Three details matter:

* **No lesson from the future.** A model learns from a past week only if its outcome was public when the model was fitted. So a model for 12 weeks ahead never learns from the 12 weeks before the fit. Such a gap is called an embargo. Fair value leaves 4 more weeks empty.
* **No outcome that was already known.** In June 2022 and in November 2023, EIA published two weekly reports together. The nowcast and the forecasts for 1 week ahead leave out the second week of each pair.
* **Ranges use old errors only.** The 80% range of a forecast comes from the method's own past errors at the same horizon. Only errors that were known when the forecast was made count. The weekly forecasts and the nowcast use the last 260 weeks, but at least 52. The monthly balance uses the last 60 from the same part of the month, but at least 24, and fair value the last 52 weeks.

Normal weather is the average of the years before, on the level that the source had at the time ([METHODOLOGY.md, section 21](METHODOLOGY.md#21-weather)). Until 30 December 2026, fair value used a normal that knew later years.

### Which years did what

| Model | Learns from data since | Settings chosen on | Tested on | Fitted again |
|---|---|---|---|---|
| Weekly forecasts | 1996 | 2015 to 2021 | Forecasts made since January 2022: 247 to 256 for each series | Every January |
| Monthly forward balance | The five years before each forecast | 2015 to 2021 | Forecasts made since January 2022, two a month: 96 to 118 for each line and month | Its patterns are fixed. Its weekly stock forecasts are fitted every January. |
| Nowcast | 1996 | 2015 to 2021 | Reports on weeks since January 2022: 257 for each series | Every January |
| Fair value | May 2011 | June 2014 to December 2019 | 354 weeks since January 2020 | Every 4 weeks, with 4 empty weeks before the first estimate |
| Market regimes | 2008 | The number of regimes, from the training weeks. The other settings are set by hand. | 8 to 14 yearly fits for each market | Every year-end |
| Historical analogs | 2008 | Nothing. The settings are set by hand. | Every second week: 252 to 352 dates for each test | Nothing is fitted in advance. The last 26 weeks cannot match. |
| Unusual combinations | 2008 | Nothing. The settings are set by hand. | 573 weeks since January 2016, each scored by a model that had not seen it | Every year-end |
| Tightness score | The five years before each week | Nothing. The weights are a judgement. | 833 to 881 weeks for each market | Nothing to fit |

The results describe a method that is fitted again and again, not one fit. After the test, the weekly forecasts, the nowcast and the unusual combinations were fitted once more on all data for daily use. That last fit has no test of its own, because no later data exists.

### How a method is chosen before the test

For the weekly forecasts:

1. Every model and every simple rule forecasts 2015 to 2021. Those years choose the penalty of the ridge regression, and then the three best methods for each measure and horizon. The forecast is the average of these three. All other settings were fixed in advance or are learned in each yearly fit.
2. A series uses this average only if it beat the best simple rule by at least 2% in those years, over all horizons together. Otherwise it uses the simple rule.
3. The years from 2022 are then forecast with these choices fixed. A forecast made in late 2021 for a week in 2022 belongs to neither period.
4. If the simple rule won in the test, the live forecast changes to the rule (1 of the weekly series). The tables here keep the result of the method chosen before the test.

The steps themselves were settled inside 2015 to 2021: trials chose on 2015 to 2018 and checked on 2019 to 2021. The average of three held up better than one winner for each series.

The nowcast works in the same way, with a weighted average of up to three models. The monthly balance picks one of 10 simple patterns for each line. Fair value picks the model with the lowest root mean squared error.

### "Best simple rule" means the one chosen before the test

For each series and horizon, it is the rule with the smallest average miss in 2015 to 2021. A trader could have picked it at the time. This document also shows the skill against the rule that turned out best since 2022. That is a harder comparison, because nobody could have known the winner. BARREL's sentences on the screen use it. For fair value the rule is always "no change".

### Forecasts overlap, so there is less evidence than it seems

A new forecast starts every week. Two forecasts for 12 weeks ahead that start one week apart share 11 of their 12 weeks. So they succeed or fail together.

| Horizon | Forecasts for each series | Periods that do not overlap | What a sound 80% range can hold |
|---|---:|---:|---:|
| 1 week | 256 | 256 | 75% to 85% |
| 4 weeks | 255 | 64 | 70% to 90% |
| 8 weeks | 251 | 31 | 66% to 94% |
| 12 weeks | 247 | 21 | 63% to 97% |

The last column is for one series, in 95 cases out of 100. So one series that held 70% at 12 weeks proves little. An average over many series says more.

The test for luck allows for this overlap. It is the Diebold-Mariano test on absolute errors, with Newey-West weights and the small-sample correction of Harvey, Leybourne and Newbold. Two further checks:

* **Longer memory.** The test normally looks back one week less than the horizon: 0, 3, 7 and 11 weeks. With 4, 7, 15 and 23 weeks, 234 weekly forecasts are clearly better than the rule, against 240 before.
* **Related series.** Neighbouring regions share their surprises. For this check, all series of one measure are averaged in each week, so that they count once. The gain is then clear in 27 of 28 cases. The exception is exports 1 week ahead.

### Many comparisons give false alarms

The weekly forecasts alone make 308 comparisons with a simple rule. If no model had any skill, about 8 of them would still look better with p < 0.05 in this two-sided test. So "clearly better" means p < 0.05 after the correction of Benjamini and Hochberg, for the weekly forecasts, the nowcast and the analogs. It holds the expected share of false alarms among the clear results to 5%.

| Models | Comparisons | Better with p < 0.05 | Still clear after the correction |
|---|---:|---:|---:|
| Weekly forecasts | 308 | 248 | 240 |
| Nowcast | 28 | 25 | 25 |

The forecast screen uses the harder comparison, with the rule that turned out best, and the same correction. There, 295 of 324 weekly forecasts beat every simple rule, and 180 of them clearly. Without the correction, it would be 201.

### EIA revises its data, and the tests use today's figures

EIA corrects figures after it first publishes them. Its archive of past weekly reports is closed to automated tools, so BARREL cannot rebuild what a trader saw on the day. Every test therefore uses today's figures with the original release dates. In real time, some inputs and outcomes looked different. How much that changes the results is not known.

BARREL now keeps its own copy of each weekly report that it downloads. It holds one copy, of the report for the week ending 18 December 2026. Revisions can be measured from the second copy on.

### The pandemic

No model leaves the pandemic out. It affects them in different ways:

* **Weekly forecasts, nowcast and monthly balance:** 2020 and 2021 lie in the years used for choosing, not in the test. When the weekly models and the nowcast learn, extreme values are capped to limit their pull. The weights of the nowcast leave out the largest 1% of moves.
* **Fair value:** 2020 and 2021 lie in the test.
* **Regimes and unusual combinations:** each week is judged by a model fitted at the end of an earlier year. From the end of 2020, the pandemic is part of what the models learn from.
* **Five-year averages** hold 2020 until 2025. That could make the simple rules look worse than usual, and the models better.

The last point can be checked. For closing stocks, the skill at 1, 4, 8 and 12 weeks was 5%, 9%, 12% and 15% in 2015 to 2019, and 6%, 11%, 14% and 17% since 2022. In 2026, when the five-year average no longer held 2020, it was 5%, 10%, 9% and 16%. So the gain does not depend on a distorted average.

### What was already known about the test years

A test is fully honest only the first time. These results had been seen before the final test:

* **Weekly stocks.** An earlier version chose a method for each horizon. Its stock results since 2022 had been seen once before that rule was replaced. Trials on 2015 to 2021 alone decided the change.
* **Monthly balance.** Its first test results had been seen before the release calendar and the code were changed. The test was then run again. The skill was 17.6% both times for closing stocks, and 11.4% and then 11.1% for flows. Rules that take over a line after the test were picked on the test years, so the results here are those of the pattern before.
* **Nowcast.** The weekly forecasts use the same kinds of model, and their results since 2022 were known.
* **Weather normal.** On 30 December 2026, the weekly forecasts, the nowcast and fair value got a normal that follows a change at the source. Their test results had been seen with the old one, and both were compared. They hardly differ ([METHODOLOGY.md, section 21](METHODOLOGY.md#21-weather)).
* **Fair value.** Three earlier kinds of 80% range held only 64% to 69% of the test weeks. The present one was then chosen from 45 kinds, on data up to 2019. It held 78%. But those weeks were no longer new, so this is not independent proof.
* **Regimes.** The rules for the number of regimes and for the rating were settled after trials on the same weeks that the ratings describe. So a good rating is no independent proof.

The trials that shaped the inputs, the tree settings and the averages of the weekly forecasts and the nowcast used only 2015 to 2021. Their scripts are not part of the project, so you cannot check that here.

Automated tests guard the rules in this section. The [list](#automated-tests-of-the-test-design) is at the end.

---

## 2. Weekly forecasts

**Use it** for closing stocks, product supplied, production, imports, crude runs and refinery utilization. **Context only** for exports: a simple rule does about as well. For US gasoline closing stocks, the gain could be luck. For US distillate closing stocks, BARREL shows a simple rule.

| Question | Where will weekly stocks, trade, implied demand and refinery runs stand in the coming weeks? |
|---|---|
| For whom | Traders and analysts who need a starting point for the next three months, and a measure of how sure it is |
| How far ahead | 1, 4, 8 and 12 weeks after the latest report week. That week ended five days before its report. So the forecast for 1 week is about the week that ends two days after the report. |
| What it covers | 324 forecasts: 81 weekly series at 4 horizons. EIA publishes no weekly demand, exports, field production or movements for a region, so there are no such forecasts. |
| What it must beat | The best of 4 simple rules: last value, same as last year, five-year average change and four-week average |
| How it works | [METHODOLOGY.md, section 17](METHODOLOGY.md#17-weekly-forecasts) |
| Train again | `./train.ps1 -Only forecasts` |

### How good it is

Skill since 2022. "All" is the average over the horizons. The next column compares with the simple rule that turned out best, which nobody knew in advance. The last one shows the years used for choosing.

| What is forecast | 1 week | 4 weeks | 8 weeks | 12 weeks | All | All, against the rule that turned out best | 2015 to 2021 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Closing stocks | 6% | 11% | 14% | 17% | **12%** | 9% | 10% |
| Product supplied | 12% | 12% | 16% | 21% | **15%** | 13% | 7% |
| Production | 10% | 18% | 24% | 25% | **20%** | 12% | 13% |
| Imports | 5% | 8% | 9% | 13% | **9%** | 8% | 7% |
| Exports | 0% | 4% | 4% | 6% | **4%** | 0% | 2% |
| Crude runs | 6% | 20% | 24% | 32% | **21%** | 14% | 12% |
| Refinery utilization | 5% | 18% | 25% | 29% | **20%** | 15% | 11% |

Is the gain more than luck? "Clearly" means after the correction for many comparisons ([section 1](#many-comparisons-give-false-alarms)).

| What is forecast | Forecasts | Simple rule chosen | Models chosen | Better than the rule | Clearly better | Clearly worse |
|---|---:|---:|---:|---:|---:|---:|
| Closing stocks | 96 | 4 | 92 | 90 | 62 | 0 |
| Product supplied | 12 | 0 | 12 | 12 | 12 | 0 |
| Production | 76 | 4 | 72 | 70 | 61 | 0 |
| Imports | 76 | 0 | 76 | 75 | 51 | 0 |
| Exports | 16 | 8 | 8 | 8 | 6 | 0 |
| Crude runs | 24 | 0 | 24 | 24 | 24 | 0 |
| Refinery utilization | 24 | 0 | 24 | 24 | 24 | 0 |

How large are the misses? Here is the United States. Each cell gives the average miss and, in brackets, the skill. For distillate closing stocks the skill is 0%, because BARREL uses the simple rule.

| Series | Unit | 1 week | 4 weeks | 8 weeks | 12 weeks | All | All, against the rule that turned out best |
|---|---|---:|---:|---:|---:|---:|---:|
| Gasoline closing stocks | MMbbl | 1.94 (7%) | 4.41 (4%) | 6.37 (−3%) | 6.55 (7%) | 4% | 4% |
| Distillate closing stocks | MMbbl | 1.81 (0%) | 4.08 (0%) | 5.35 (0%) | 5.71 (0%) | 0% | 0% |
| Jet fuel closing stocks | MMbbl | 0.74 (5%) | 1.29 (15%) | 1.69 (15%) | 1.60 (20%) | 14% | 13% |
| Commercial crude closing stocks | MMbbl | 3.97 (10%) | 8.24 (12%) | 12.92 (11%) | 14.79 (9%) | 10% | 8% |
| Gasoline product supplied | kb/d | 246 (14%) | 246 (15%) | 261 (18%) | 267 (27%) | 19% | 17% |
| Distillate product supplied | kb/d | 232 (11%) | 233 (8%) | 247 (9%) | 253 (11%) | 10% | 10% |
| Jet fuel product supplied | kb/d | 112 (11%) | 112 (13%) | 117 (19%) | 114 (25%) | 17% | 11% |
| Crude runs | kb/d | 214 (6%) | 350 (24%) | 403 (21%) | 372 (35%) | 22% | 15% |
| Refinery utilization | points | 1.10 (7%) | 2.02 (22%) | 2.29 (24%) | 2.26 (34%) | 22% | 17% |

For US commercial crude closing stocks 1 week ahead, "last value" turned out to be the best rule. It missed by 4.10 MMbbl. Against that, the gain is 3% and not 10%.

Closing stocks by product and by region:

| Skill | 1 week | 4 weeks | 8 weeks | 12 weeks | All | 80% range held |
|---|---:|---:|---:|---:|---:|---:|
| Gasoline | 6% | 8% | 8% | 15% | 10% | 83% |
| Distillate | 6% | 12% | 15% | 17% | 13% | 82% |
| Jet fuel | 6% | 14% | 18% | 20% | 15% | 81% |
| Crude | 5% | 11% | 14% | 15% | 11% | 84% |
| United States | 5% | 8% | 6% | 9% | 7% | 83% |
| East Coast (PADD 1) | 8% | 12% | 15% | 20% | 14% | 85% |
| Midwest (PADD 2) | 4% | 11% | 11% | 16% | 11% | 82% |
| Gulf Coast (PADD 3) | 6% | 13% | 17% | 19% | 14% | 84% |
| Rocky Mountain (PADD 4) | 6% | 12% | 14% | 17% | 12% | 81% |
| West Coast (PADD 5) | 7% | 12% | 21% | 19% | 15% | 80% |

The national total gains least: 7%, against 11% to 15% for the PADDs.

The gain on closing stocks did not come from one good year. It was there in every year from 2015 to 2026, at every horizon ([table](#closing-stocks-skill-by-year)).

Do other measures agree? Yes. This table covers the forecasts that use a model. The root mean squared error (RMSE) punishes large misses more. The bias is the size of the average error, as a share of the average miss. The direction is a rise or a fall from the latest value. The last two columns leave out forecasts whose rule never calls a direction.

| What is forecast | Skill by average miss | Skill by RMSE | Bias | Direction right | Direction right, simple rule |
|---|---:|---:|---:|---:|---:|
| Closing stocks | 13% | 13% | 10% | 72% | 66% |
| Product supplied | 15% | 15% | 11% | 76% | 72% |
| Production | 20% | 21% | 17% | 74% | 65% |
| Imports | 9% | 9% | 12% | 73% | 70% |
| Exports | 7% | 6% | 7% | 71% | 68% |
| Crude runs | 21% | 21% | 13% | 78% | 68% |
| Refinery utilization | 20% | 21% | 12% | 78% | 68% |

Is the average of three models better than one model? It was the best choice for closing stocks, product supplied and exports. Elsewhere one model alone was up to 1.9 points better, but nobody could have known which one ([table](#each-weekly-model-on-its-own)).

### Are the 80% ranges right?

Since 2022 they are about right. In 2020 they were not. Share of outcomes inside the range since 2022 (coverage):

| What is forecast | 1 week | 4 weeks | 8 weeks | 12 weeks | Lowest and highest series | 95% range held | Width against the rule's own range |
|---|---:|---:|---:|---:|---:|---:|---:|
| Closing stocks | 80% | 83% | 83% | 84% | 73% to 93% | 96% | −12% |
| Product supplied | 85% | 86% | 87% | 88% | 81% to 94% | 98% | −12% |
| Production | 81% | 83% | 85% | 86% | 71% to 92% | 97% | −18% |
| Imports | 83% | 83% | 84% | 84% | 72% to 94% | 97% | −10% |
| Exports | 83% | 84% | 86% | 85% | 75% to 91% | 97% | −3% |
| Crude runs | 83% | 85% | 86% | 89% | 79% to 94% | 97% | −18% |
| Refinery utilization | 82% | 84% | 86% | 90% | 77% to 96% | 98% | −16% |

The last column compares with a range built in the same way around the simple rule. A negative figure means that the range of the forecast is narrower.

What this means for closing stocks in the United States. Each cell gives half of the average range in MMbbl and, in brackets, the share it held:

| Series | 1 week | 4 weeks | 8 weeks | 12 weeks |
|---|---:|---:|---:|---:|
| Gasoline closing stocks | ± 3.32 (84%) | ± 7.68 (82%) | ± 10.39 (82%) | ± 9.78 (79%) |
| Distillate closing stocks | ± 3.03 (79%) | ± 7.05 (81%) | ± 10.18 (85%) | ± 11.75 (85%) |
| Jet fuel closing stocks | ± 1.19 (81%) | ± 2.26 (82%) | ± 2.86 (80%) | ± 3.07 (86%) |
| Commercial crude closing stocks | ± 6.20 (81%) | ± 15.10 (82%) | ± 23.61 (84%) | ± 28.81 (87%) |

The average since 2022 hides the pandemic. Here is the share held 12 weeks ahead, by the year in which the forecast was made. 2015 to 2021 are the years used for choosing.

| What is forecast | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Closing stocks | 91% | 84% | 71% | 75% | 80% | 85% | 87% | 85% | 81% |
| Product supplied | 81% | 85% | 63% | 82% | 90% | 89% | 92% | 84% | 85% |
| Production | 81% | 80% | 58% | 75% | 86% | 87% | 89% | 86% | 79% |
| Imports | 78% | 81% | 79% | 83% | 85% | 91% | 84% | 82% | 78% |
| Exports | 93% | 100% | 99% | 98% | 93% | 91% | 88% | 77% | 71% |
| Crude runs | 78% | 70% | 55% | 80% | 88% | 89% | 94% | 87% | 86% |
| Refinery utilization | 77% | 71% | 58% | 67% | 86% | 90% | 96% | 88% | 91% |

A range knows only the errors of the last five years, and before 2020 those were calm years. In 2020 the average miss 12 weeks ahead was 2.9 times that of 2019 for product supplied and 1.4 times for closing stocks. One week ahead, misses grew less (at most 1.5 times) and the ranges held 77% to 99%.

The errors of 2020 then stay in the ranges for five years. In 2022 the 12-week ranges for crude runs were 34% wider than in 2019. Those for closing stocks were 4% narrower. So a range that held 90% or more after 2021 was wider than it needed to be.

Watch the newest year. In 2026 the 12-week ranges held only 71% for exports. One year of overlapping forecasts is too short to tell a lasting change from bad luck.

### Where it fails

5 of 81 series show a simple rule. Either the models did not beat it by 2% in 2015 to 2021, or they lost to it in the test. The table shows what the average of three models did there. Its last column is not corrected for the number of comparisons.

| Series | Rule on show | Skill of the models, 2015 to 2021 | Skill of the models since 2022 | Gain since 2022 with p < 0.05 |
|---|---|---:|---:|---:|
| US distillate closing stocks | Five-year average change | −0.5% | 11.4% | at 4 of 4 horizons |
| Gulf Coast finished gasoline production | Four-week average, since the test | 10.1% | −0.4% | at 0 of 4 horizons |
| US crude field production | Last value or five-year average change | −5.4% | 9.7% | at 2 of 4 horizons |
| US jet fuel exports | Four-week average | −1.4% | 1.5% | at 0 of 4 horizons |
| US crude exports | Four-week average | −0.3% | 3.8% | at 1 of 4 horizons |

A good result since 2022 does not bring the models back. BARREL chooses on 2015 to 2021, and after the test it only changes from the models to a rule. For US distillate closing stocks, the rule on show has therefore been the weaker forecast at every horizon since 2022.

Other weak points:

* **3 forecasts did worse than the simple rule at one horizon:** US gasoline closing stocks, 8 weeks (3.3% worse); Midwest gasoline closing stocks, 8 weeks (1.4% worse); US jet fuel imports, 12 weeks (0.2% worse). They stay in use, because a series keeps one method for all horizons. None of these losses is clearly more than bad luck.
* **For 63 more forecasts the gain could be luck.** They include US gasoline closing stocks at 1, 4 and 12 weeks. The [long table](#weekly-forecasts-every-series) marks the clear gains with a star.
* **The five regions do not add up to the United States.** Each series has its own forecast. For stocks 4 weeks ahead, the two differed on average by 0.2 MMbbl for jet fuel, 0.6 for gasoline, 1.0 for crude and 1.9 for distillate since 2022. For distillate, the sum of the regions was the better national forecast: at 1, 4, 8 and 12 weeks it missed by 1.64, 3.59, 4.40 and 5.03 MMbbl, the forecast on show by 1.81, 4.08, 5.35 and 5.71. In 2015 to 2021, the two were about equally good.
* **There is no forecast for Rocky Mountain gasoline imports, Gulf Coast distillate imports, Midwest jet fuel imports, Gulf Coast jet fuel imports and Rocky Mountain jet fuel imports.** They were zero in more than half of the weeks from June 2010 to 2021.

### When to ignore it

* **Something has happened that the data does not show yet:** a storm, an outage, a strike, a sanction or a sale from the reserve. The inputs hold no news. Correct the forecast by hand or leave it.
* **The market moves outside everything seen in the last five years.** Then the range is too narrow, as in 2020.
* **Your question is only about the next report.** Use the nowcast ([section 4](#4-nowcast-of-the-next-weekly-report)). On closing stocks, its average miss was 8% smaller than that of the best simple rule. Here it is 6%.
* **The screen names a simple rule as the method.** Then the figure is that rule and nothing more.

---

## 3. Monthly forward balance

**Use it** for monthly closing stocks. **Use with care** for monthly flows: another simple rule did about as well. **Context only** for monthly stock change: it does not beat the best simple rule.

| Question | What will the monthly balance look like, with every line adding up? |
|---|---|
| For whom | Analysts who need a whole balance months before EIA publishes it |
| How far ahead | Six months after the month of the latest weekly report. It also estimates the months that are over but that EIA has not published yet, usually two. |
| What it covers | Every line of the balance for gasoline, distillate, jet fuel and crude, in the United States and the five PADDs |
| What it must beat | The best of 3 simple rules: latest value, same as last year and five-year average. For stocks, all three start from the latest weekly level. |
| How it works | [METHODOLOGY.md, section 18](METHODOLOGY.md#18-forward-balance) |
| Train again | `./train.ps1 -Only forecasts` |

### How good it is

Skill since 2022. Month 0 is the month of the latest weekly report. The months before it are over, but EIA has not published their monthly figures yet. Lines that usually change by less than 2 kb/d are left out, because a percentage of so little says nothing.

| Line | Months −2 and −1 | Month 0 | Months 1 to 3 | Months 4 to 6 | Months 1 to 6 | Months 1 to 6, against the rule that turned out best | 80% range held |
|---|---:|---:|---:|---:|---:|---:|---:|
| Closing stocks | 0% | 7% | 17% | 18% | **18%** | 13% | 84% |
| Closing stocks of crude without the reserve | 0% | 6% | 15% | 17% | **16%** | 10% | 93% |
| Stock change within one month | 0% | 5% | 1% | −2% | **−1%** | −3% | 83% |
| Refinery net production | 63% | 47% | 15% | 12% | **13%** | −1% | 86% |
| Product supplied (implied demand) | 32% | 25% | 14% | 12% | **13%** | −4% | 85% |
| Imports | 51% | 40% | 8% | 4% | **6%** | 0% | 80% |
| Exports | 27% | 21% | 8% | 3% | **5%** | −2% | 84% |
| Net domestic receipts | 16% | 17% | 7% | 7% | **7%** | 1% | 82% |
| Crude runs | 79% | 55% | 19% | 5% | **12.2%** | 2.0% | 91% |
| Crude field production | −4% | 7% | 7% | 9% | **8%** | 6% | 90% |
| Supply adjustment | 11% | 11% | 10% | 9% | **10%** | 3% | 78% |
| Transfers to crude oil supply | 8% | 15% | 8% | 12% | **10%** | 4% | 76% |
| Ethanol blended | 65% | 31% | −65% | −66% | **−65%** | −65% | 93% |

These points explain the table:

* **In months that are over, the gain is large where BARREL has a weekly figure of the line.** The simple rules for flows know only the monthly report. The skill there was 60%. For the other lines it was 16%.
* **Not every line has a weekly figure.** For every region, there is one for refinery net production, imports, crude runs and ethanol blended. For product supplied, exports and crude field production, there is one for the United States only.
* The rules for closing stocks start from the weekly report too. So their skill in those months is close to zero.
* For crude field production in the PADDs, BARREL did worse than the rule in those months (−11%).
* Closing stocks lead later on, because they start from the weekly stock forecasts.
* BARREL then moves the flows until every line adds up. That lowered their average miss by 2.3%.

Closing stocks by product and by region:

| Skill | Months 1 to 3 | Months 4 to 6 | Months 1 to 6 | 80% range held |
|---|---:|---:|---:|---:|
| Gasoline | 15% | 22% | 18% | 82% |
| Distillate | 18% | 15% | 17% | 86% |
| Jet fuel | 22% | 20% | 21% | 82% |
| Crude with the reserve | 13% | 15% | 14% | 87% |
| United States | 9% | 9% | 9% | 84% |
| East Coast (PADD 1) | 17% | 24% | 21% | 90% |
| Midwest (PADD 2) | 15% | 21% | 18% | 85% |
| Gulf Coast (PADD 3) | 20% | 18% | 19% | 85% |
| Rocky Mountain (PADD 4) | 20% | 23% | 21% | 82% |
| West Coast (PADD 5) | 20% | 12% | 16% | 80% |

The national total gains less than the regions: 9%, against 19% for the PADDs together. The [long table](#monthly-balance-united-states) gives the average miss of every line of the US balance.

**This test cannot say whether a gain is luck.** So the verdicts here rest on two of the three checks. The stored results hold only the average miss of each simple rule, not every single miss. Forecasts for six months that start twice a month also overlap heavily.

### Are the 80% ranges right?

For most lines, yes: they held 76% to 93%.

Within the other lines, these held less than 65%: Rocky Mountain distillate imports (56%), US crude transfers to crude oil supply (58%) and West Coast distillate product supplied (63%).

How wide are they? Here are closing stocks in the United States. Each cell gives half of the average range in MMbbl and, in brackets, the share it held:

| Closing stocks | Month 1 | Month 3 | Month 6 |
|---|---:|---:|---:|
| Gasoline | ± 9.23 (86%) | ± 10.22 (76%) | ± 12.18 (84%) |
| Distillate | ± 9.13 (88%) | ± 13.92 (95%) | ± 22.44 (94%) |
| Jet fuel | ± 2.80 (88%) | ± 3.34 (88%) | ± 3.49 (79%) |
| Crude with the reserve | ± 26.54 (78%) | ± 53.63 (80%) | ± 83.80 (80%) |
| Crude without the reserve | ± 21.93 (86%) | ± 34.11 (94%) | ± 47.33 (98%) |

Where the share is far above 80%, the range was wider than it needed to be.

### Where it fails

* **No skill:** stock change within one month (−1%) and ethanol blended (−65%, so BARREL now shows the simple rule).
* **From month 4, closing stocks lost to the simple rule** for West Coast jet fuel (−10%), East Coast distillate (−3%) and US distillate (−2%). The average over all series hides this.
* **A simple rule now takes over closing stocks from month 4, step by step,** for US distillate (latest value: 7.36 instead of 7.94 MMbbl), East Coast distillate (latest value: 4.39 instead of 4.95 MMbbl) and West Coast jet fuel (five-year average change: 0.76 instead of 0.90 MMbbl). The figures are the average misses in months 4 to 6 since 2022, with the rule and without. That is hindsight, because the same years decided the change. The change in stocks takes the difference, and the flows that are hardest to forecast move with it, so that the balance still closes.
* **Another simple rule did about as well** for refinery net production, product supplied, imports, exports, net domestic receipts and crude runs. The forecast beat the rule chosen in advance, but not clearly the one that turned out best.
* **A simple rule has taken over 33 of 180 lines,** because it did better since 2022. The table shows the results before that change. With the rule, the average miss since 2022 would have been smaller on 28 of these lines. That is hindsight, because the same years decided the change.
* **10 more lines did worse than the rule and keep their pattern.** The largest losses are Midwest crude field production (−11%), Rocky Mountain crude field production (−5%), Gulf Coast distillate net domestic receipts (−4%), East Coast distillate net domestic receipts (−3%) and West Coast jet fuel product supplied (−3%). BARREL compares pattern and rule before it makes the lines add up, and with one rule for all six months.
* **US crude stocks with the reserve were forecast 20 MMbbl too high on average.** Without the reserve, they were 1.5 MMbbl too high. BARREL does not forecast sales from the reserve.
* **Some US lines were mostly wrong in the same direction:** jet fuel refinery net production (131 kb/d too low), jet fuel exports (33 kb/d too low) and jet fuel product supplied (77 kb/d too low). Their patterns start from the five-year average, which held the weak year 2020 until 2025.

### When to ignore it

* **You ask whether stocks will build or draw in one given month.** Read the level at the end of the period instead.
* **A sale or purchase for the Strategic Petroleum Reserve is planned.** BARREL holds the reserve at its latest level.
* **You know about refinery work, a new pipeline or a change in trade policy.** The forecast does not.

---

## 4. Nowcast of the next weekly report

**Use it** for closing stocks. **Use with care** for refinery utilization: the gain is small.

| Question | What will the next weekly report show? |
|---|---|
| For whom | Anyone with a position over the report, or who wants to know how surprising a reported figure is |
| How far ahead | One report. The test takes the estimate as it stood one hour before the report. |
| What it covers | 30 series: 24 of closing stocks and 6 of refinery utilization |
| What it must beat | The best of 3 simple rules: no change, five-year average change and last year's change |
| How it works | [METHODOLOGY.md, section 19](METHODOLOGY.md#19-nowcast-and-its-ledger) |
| Train again | `./train.ps1 -Only nowcast` |

### How good it is

The headline figures for the United States since 2022:

| Series | Average miss | The best simple rule misses by | Skill | Skill against the rule that turned out best | Direction right (simple rule) | 80% range (held) |
|---|---:|---:|---:|---:|---:|---:|
| Commercial crude closing stocks | 3.91 MMbbl | 4.40 | 11%* | 5% | 60% (56%) | ± 6.14 (81%) |
| Gasoline closing stocks | 1.87 MMbbl | 2.09 | 10%* | 10% | 73% (71%) | ± 3.27 (83%) |
| Distillate closing stocks | 1.62 MMbbl | 1.82 | 11%* | 11% | 70% (62%) | ± 2.66 (78%) |
| Jet fuel closing stocks | 0.72 MMbbl | 0.77 | 6%* | 6% | 64% (53%) | ± 1.17 (82%) |
| Refinery utilization | 1.07 points | 1.19 | 9%* | 9% | 64% (60%) | ± 1.66 (79%) |

A star marks a gain that is clearly more than luck. The direction is a rise or a fall from the last report. Beside it, in brackets, is the five-year average change, because it called the direction best in 2015 to 2021.

For US commercial crude closing stocks, the harder comparison matters: "no change" turned out to be the best rule and missed by 4.11 MMbbl. Against that, the gain is 5% and not 11%.

All series together:

| Series | Skill | Skill against the rule that turned out best | Clearly better | Direction right (simple rule) | 80% range held |
|---|---:|---:|---:|---:|---:|
| **All closing stocks** | 8% | 7% | 21 of 24 | 65% (57%) | 80% |
| Gasoline | 8% | 8% | 5 of 6 | 66% (62%) | 82% |
| Distillate | 9% | 8% | 5 of 6 | 66% (60%) | 79% |
| Jet fuel | 8% | 8% | 5 of 6 | 65% (52%) | 80% |
| Crude | 7% | 6% | 6 of 6 | 63% (56%) | 81% |
| United States | 10% | 8% | 4 of 4 | 67% (61%) | 81% |
| East Coast (PADD 1) | 11% | 11% | 4 of 4 | 66% (58%) | 82% |
| Midwest (PADD 2) | 6% | 6% | 2 of 4 | 67% (63%) | 80% |
| Gulf Coast (PADD 3) | 7% | 7% | 4 of 4 | 64% (53%) | 79% |
| Rocky Mountain (PADD 4) | 6% | 6% | 3 of 4 | 63% (57%) | 81% |
| West Coast (PADD 5) | 8% | 6% | 4 of 4 | 63% (53%) | 79% |
| **All refinery utilization** | 4% | 4% | 4 of 6 | 59% (54%) | 82% |

The nowcast of closing stocks beat the simple rule in 12 of 12 years since 2015. Its skill was 5% to 9% a year, and the 80% range held 78% to 84%. The nowcast of refinery utilization beat the simple rule in 12 of 12 years since 2015. Its skill was 2% to 7% a year, and the 80% range held 73% to 88%. 2015 to 2021 are the years used for choosing.

The root mean squared error (RMSE) punishes large misses more. By that measure the skill since 2022 is 8% for closing stocks and 4% for refinery utilization.

Waiting for the weather and prices of the week adds almost nothing. On closing stocks, the same models already had a skill of 7.8% right after the previous report, against 7.9% one hour before the new one.

### Are the chances and the 80% ranges right?

The ranges are about right, and so are the chances.

BARREL gives the chance of a rise. The table asks how often the more likely direction was right since 2022, over all series of closing stocks:

| BARREL was this sure | It was right in | Estimates |
|---:|---:|---:|
| 55% | 57% | 3,060 |
| 64% | 68% | 1,978 |
| 74% | 76% | 833 |
| 83% | 86% | 249 |
| 93% | 98% | 44 |

The 80% ranges held 75% to 88% of outcomes, depending on the series.

### Where it fails

3 of 30 series show a simple rule. Either the models did not beat it by 2% in 2015 to 2021, or they lost to it in the test. The table shows what the average of models did there, before the regions are made to add up.

| Series | Rule on show | Skill of the models, 2015 to 2021 | Skill of the models since 2022 | Gain since 2022 with p < 0.05 |
|---|---|---:|---:|---:|
| Rocky Mountain jet fuel closing stocks | No change, since the test | 6.3% | −1.1% | No |
| East Coast refinery utilization | No change | 0.5% | 4.0% | Yes |
| West Coast refinery utilization | No change | 1.0% | 5.5% | Yes |

As with the weekly forecasts, a good result since 2022 does not bring the models back.

Other weak points:

* **The gain could be luck for Midwest gasoline closing stocks and Midwest distillate closing stocks.**
* **For 2 series, the nowcast told a build from a draw hardly better than the five-year average change did.** There it helps with the size of the change, not with its direction. The shares of weeks in which each was right: East Coast distillate closing stocks 64% against 62% and Midwest distillate closing stocks 70% against 69%.
* **The weekly report is itself an estimate from a sample of companies.** Part of every miss is noise in the report. No model can remove it.

### When to ignore it

* **The chance of a rise is between 40% and 60%.** Then the direction was right in only 57% of cases. Look at the range, not at the direction.
* **You know something the data does not show yet,** such as a delayed cargo, a closed port or a refinery fire.
* **You want to know what the market expects.** BARREL has no survey of analysts, because those are not public.

---

## 5. Fair value of the New York to Gulf Coast ULSD spread

**Context only:** it does not beat "no change". It shows what was usual in similar conditions.

| Question | What has ULSD in New York usually cost over the Gulf Coast in conditions like these? |
|---|---|
| For whom | Traders of the arbitrage from the Gulf Coast to New York who ask whether the spread looks normal |
| How far ahead | It estimates the average spread from the day of a weekly report to the day before the next one |
| What it must beat | "No change", the last daily spread before the report. Three plain averages stand beside it: past year, long run and season. |
| How it works | [METHODOLOGY.md, section 16](METHODOLOGY.md#16-fair-value-of-the-new-york-to-gulf-coast-ulsd-spread) |
| Train again | `./train.ps1 -Only fairvalue`. A data refresh also does it, if it brings new EIA figures or weather. |

### How good it is

**No model beat the last known spread.** The table gives misses in cents a gallon. The root mean squared error (RMSE) punishes large misses more.

| Estimate | Kind | Average miss up to 2019 | Average miss since 2020, the test | RMSE in the test | Skill in the test, against no change |
|---|---|---:|---:|---:|---:|
| No change | Simple rule | 1.1 | 2.8 | 7.9 | – |
| Past-year average | Simple rule | 2.9 | 6.3 | 13.2 | −129% |
| Long-run average | Simple rule | 2.8 | 5.1 | 13.5 | −85% |
| Seasonal average | Simple rule | 3.1 | 5.9 | 14.1 | −115% |
| Linear regression | Model | 3.1 | 5.3 | 13.0 | −93% |
| **Ridge regression** (on show) | Model | 2.5 | 5.0 | 12.9 | −82% |
| Additive curves (GAM) | Model | 2.5 | 4.9 | 12.7 | −77% |
| Gradient boosting | Model | 2.4 | 5.5 | 12.5 | −101% |

Ridge regression is on show because it had the lowest RMSE in the trials up to 2019: 3.9 cents, against 4.1 for additive curves (GAM), 4.3 for linear regression and 4.5 for gradient boosting. Additive curves (GAM) and gradient boosting had a smaller average miss then, but larger misses at the extremes.

"No change" has an advantage: a trader sees the last price at once, but EIA posts it days later, so the models do not have it. The plain averages also hold a few days that EIA had not posted, but that changes an average over a year or more very little. So they are the fairer comparison:

* The model on show beat the seasonal average (5.9 c/gal) and the past-year average (6.3 c/gal). It did not clearly beat the long-run average (5.1 c/gal). So the inputs add little to a plain average.
* Errors depend on the year. They averaged 1.2 c/gal in 2021 and 16.5 c/gal in 2022.

### Does the spread move back to fair value?

There is only weak evidence that gaps to fair value close. Moving part of the way from the last spread towards fair value gave a better guess of the spread 8 reports later: wrong by 5.3 c/gal, against 7.7 c/gal for no change. That lead could be chance. About 87% of it came from 2022. Without that year, the errors were 3.2 c/gal and 3.6 c/gal. In 2020, 2024 and 2025, no change was the better guess. Moving towards the long-run average did at least as well (5.2 c/gal), so the inputs add no proven signal about timing.

### Are the 80% ranges right?

Yes, about right. But the 95% range is too narrow. A range comes from the model's own errors in the last 52 weeks. It widens when the spread has been moving more. It also learns from its misses: it widens a little after a week outside, and narrows slightly after a week inside.

In the test, the 80% range held 78% and the 95% range 90%. On the years used for choosing, it was 79% and 96%. The 80% range was 20.8 cents wide on average in the test, from its low end to its high end, and 7.4 cents before. By year:

| Year | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 80% range held | 90% | 83% | 73% | 83% | 71% | 71% | 88% | 73% | 86% | 90% | 63% | 77% |
| Average miss of the model | 3.9 | 2.1 | 1.9 | 1.7 | 1.5 | 2.5 | 1.2 | 16.5 | 4.1 | 2.6 | 2.5 | 5.6 |
| Average miss of no change | 2.4 | 1.0 | 0.7 | 0.5 | 0.5 | 0.7 | 0.4 | 9.2 | 2.4 | 0.9 | 1.0 | 4.8 |

### Where it fails

* **Is there a normal level?** The spread returns to an average, but that average has shifted over the years. What was normal ten years ago may not be normal now.
* **Do errors last?** The error in one week has a correlation of 0.69 with the error in the next. So 776 weeks tell us about as much as 144 unrelated ones would.
* **Do inputs overlap?** The closest pair is East Coast distillate stocks against normal and East Coast days of cover, with a correlation of 0.78. The model cannot fully separate their effects, so read them together.
* **Did the relationship change?** The strongest sign of a change is around April 2022, but a change that size could be chance (p = 0.14). Since then, the effects of East Coast days of cover, East Coast distillate production against normal and Gulf Coast ULSD price have pointed the other way.
* **Is the last year different?** Average errors in the last 52 weeks were 2.2 times those up to 2019 (5.5 c/gal against 2.5 c/gal). These inputs were often beyond the range that held 98% of earlier values: East Coast days of cover (29% of weeks) and Gulf Coast ULSD price (40% of weeks).

Two more checks:

* **Could the model see the future?** BARREL rebuilt the inputs for 24 past reports from only what was public at that minute. All of them matched exactly. Another test does the same for the weather normal, which comes ready-made from the refresh.
* **Which inputs matter?** For a typical move in each input, these effects stand out from chance: Gulf Coast distillate stocks against normal (+2.4 c/gal) and East Coast heating degree days above normal over two weeks (+0.8 c/gal). These do not: East Coast distillate stocks against normal, East Coast days of cover, East Coast distillate production against normal, East Coast distillate imports against normal, East Coast refinery utilization, US distillate exports against the past year and Gulf Coast ULSD price.

### When to ignore it

* **You want a forecast or a trading signal.** A gap to fair value is neither. It has not been tested as a trading rule.
* **Prices move fast.** The average miss was 1.2 cents in the calmest test year and 16.5 cents in the wildest.
* **Freight, pipeline space or a change of grade drives the spread.** The model has no input for them.

---

## 6. Market regimes

**Context only.** A regime is a name for the present, not a forecast. The true regime of a market is published nowhere, so nothing here can be right or wrong. The tests ask two smaller questions. Does the model tell the same story when it learns from one more year? Does the data point to one set of regimes, or does another set fit as well?

| Question | Which kind of market is this, and how long do such spells last? |
|---|---|
| For whom | Readers who want one label for the state of a market, and how long such spells have lasted |
| How far ahead | Not at all. It describes the latest week. |
| What it covers | 24 markets: gasoline, distillate, jet fuel and crude, in the United States and the five PADDs |
| What it was compared with | Itself: each yearly fit against the one before, and 60 fits from random starting points against each other |
| How it works | [METHODOLOGY.md, section 11](METHODOLOGY.md#11-market-regimes). It also reports a test against plain clustering. |
| Train again | `./train.ps1 -Only signals` |

### How far to trust it

BARREL rates 14 of 24 markets as stable and 8 as fairly stable: West Coast gasoline, Midwest distillate, West Coast distillate, East Coast jet fuel, West Coast jet fuel, US crude, Midwest crude and West Coast crude. It rates 2 as unstable: US gasoline and US jet fuel. Do not rely on the regime there. The [long table](#regimes-every-market) has every market.

The rating rests on two tests:

| Test | Stable | Fairly stable |
|---|---|---|
| Through time: how many earlier weeks keep their regime in a yearly fit? | At least 85% in a typical fit and 60% in the worst one | At least 70% in a typical fit |
| Against other sets: how many of 60 random starts find the same regimes, and how much better do these fit than any other set of the same size? | At least 20% of the starts, and a lead of 6 points | A lead of 2 points |

The points are those of the Bayesian information criterion (BIC), a measure of fit. A lead of 6 is strong evidence for one set. A lead of less than 2 says almost nothing.

**Through time.** In a typical fit, 88% to 100% of the earlier weeks kept their regime, depending on the market. In the worst single fit it was 47% (East Coast jet fuel).

**Against other sets.** 20 of 24 markets pass this test in full. For US gasoline and US jet fuel, another set of regimes fits the same weeks about as well. For West Coast gasoline and Midwest distillate, the next best set fits only a little worse.

### Where it fails

* **Each new year can redraw the past.** In 16 of 24 markets, the number of regimes changed at least once.
* **The regimes are broad.** 13 of 24 markets have only two, because the data does not support more.
* **Some markets change regime very rarely.** For US distillate, East Coast distillate, US jet fuel and Midwest crude, the model expects every regime to last more than a year. There the label says little about recent weeks.
* **The probabilities look surer than they should.** The model assumes that the weeks within a regime are independent, and they are not.

### When to ignore it

* **You want to know what comes next.** The usual length of a regime comes from a few past spells. It is not a forecast.
* **The market is rated unstable,** or BARREL says that the name does not fit today's stocks.
* **The regime changed at the turn of a year.** The new fit may have moved the border between regimes, not the market.

---

## 7. Historical analogs

**Context only.** Similar weeks give examples, not odds. The range of what followed them was a better guide than that of all earlier weeks in 40 of 288 tests. The middle outcome (median) was a worse guess than a simple rule in 115.

| Question | When did this market last look like this, and what followed? |
|---|---|
| For whom | Readers who want examples from the past beside the present |
| How far ahead | What followed 1, 2, 4 and 8 weeks after each match |
| What it covers | 24 markets, and for each one stocks, a spot price and a price spread |
| What it must beat | For the range of outcomes: all earlier weeks. For a single guess: stocks drift back to normal and prices stay where they are. |
| How it works | [METHODOLOGY.md, section 12](METHODOLOGY.md#12-historical-analogs). It also reports tests of other ways to find similar weeks. |
| Test again | `./train.ps1 -Only signals` |

### How good it is

Each test covers one market, one result and one time span, with the 10 closest weeks. "Better" and "worse" mean clearly so, after the correction for 288 comparisons.

| What followed | After | Tests | Range better | Range worse | Range, median skill | Guess better | Guess worse | Guess, median skill |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Stocks against normal | 1 week | 24 | 2 | 0 | 1% | 0 | 16 | −7% |
| Stocks against normal | 2 weeks | 24 | 2 | 0 | 3% | 0 | 14 | −6% |
| Stocks against normal | 4 weeks | 24 | 4 | 0 | 5% | 0 | 10 | −7% |
| Stocks against normal | 8 weeks | 24 | 10 | 0 | 7% | 0 | 9 | −7% |
| Spot price | 1 week | 24 | 0 | 0 | 0% | 0 | 9 | −3% |
| Spot price | 2 weeks | 24 | 1 | 0 | 1% | 0 | 9 | −4% |
| Spot price | 4 weeks | 24 | 1 | 0 | 1% | 0 | 6 | −3% |
| Spot price | 8 weeks | 24 | 1 | 0 | 2% | 0 | 3 | −2% |
| Price spread | 1 week | 24 | 4 | 0 | 2% | 0 | 15 | −5% |
| Price spread | 2 weeks | 24 | 4 | 0 | 3% | 0 | 13 | −4% |
| Price spread | 4 weeks | 24 | 5 | 0 | 3% | 0 | 7 | −3% |
| Price spread | 8 weeks | 24 | 6 | 0 | 4% | 1 | 4 | −2% |

### Are the ranges right?

This was not measured. BARREL shows the 10th and 90th percentile of what followed. The test rates the whole range with one score, the continuous ranked probability score. It does not count how often the outcome fell between the two percentiles.

### Where it fails

* **As a forecast.** The table shows it.
* **When the present is new.** The method always returns its closest weeks, even if none is close. BARREL shows how close they are.
* **On news and on the forward curve.** The method sees neither. EIA's futures prices end in April 2024.

### When to ignore it

* **You need a number for a decision.** For stocks, use the weekly forecasts. BARREL has no price forecast.
* **The match quality is weak,** or most matches come from one unusual period.

---

## 8. Unusual combinations

**Context only.** An alert of this kind is a prompt to look closer. No list of truly odd weeks exists, so right and wrong alerts cannot be counted. What can be tested is whether the method agrees with itself.

| Question | In which weeks is the mix of all figures of a region odd? |
|---|---|
| For whom | Analysts who want to know where to look first after a report |
| How far ahead | Not at all. It judges the latest week. |
| What it covers | 6 regions, with 20 to 25 measures each |
| What it was compared with | Itself: the same weeks scored by the next yearly fit, and by a fit with another random start |
| How it works | [METHODOLOGY.md, section 10](METHODOLOGY.md#10-alerts-on-unusual-figures). The other two kinds of alert there are fixed rules, not trained models. |
| Train again | `./train.ps1 -Only signals` |

### How steady it is

Agreement is a rank correlation: 1 means the same order of weeks, from the most ordinary to the oddest.

| Region | Weeks scored | Weeks at the alert level | Agreement between yearly fits | Agreement between random starts |
|---|---:|---:|---:|---:|
| United States | 573 | 1.6% | 0.92 | 0.93 |
| East Coast (PADD 1) | 573 | 1.2% | 0.94 | 0.94 |
| Midwest (PADD 2) | 573 | 1.6% | 0.91 | 0.90 |
| Gulf Coast (PADD 3) | 573 | 2.3% | 0.91 | 0.92 |
| Rocky Mountain (PADD 4) | 573 | 1.2% | 0.93 | 0.90 |
| West Coast (PADD 5) | 573 | 1.0% | 0.94 | 0.90 |

An alert opens at the 99th percentile of earlier scores. If markets never changed, about 1% of weeks would reach it. In fact 1.0% to 2.3% did.

### Where it fails, and when to ignore it

* **It does not say why.** It names the measures that make the week odd, not the cause.
* **One odd week can be noise in a sample survey.** Wait for the next report before you act on it.
* **It learns from the past.** Something odd that lasts for years becomes ordinary after the next yearly fits.

---

## 9. Tightness score

**Context only.** The score is a weighted average of seasonal percentiles. Nothing in it is trained, so there is no model to validate. One question still deserves a test: does a tight market mean higher prices later?

| Question | How tight is this market against the last five years? |
|---|---|
| For whom | Readers who want one number for how tight a market is, and why |
| How far ahead | Not at all. It describes the latest week. |
| What it was compared with | Spot prices and price spreads, at the same time and over the next 4 weeks |
| How it works | [METHODOLOGY.md, section 9](METHODOLOGY.md#9-tightness-score) |
| Test again | `./train.ps1 -Only signals` |

### What the test says

No. Clearly higher prices followed a high score in 0 of 24 markets, and clearly lower prices in 10. Rank correlation with the score:

| Compared with | Markets | Clearly positive | Clearly negative | Median correlation |
|---|---:|---:|---:|---:|
| Change of the spot price over the next 4 weeks | 24 | 0 | 10 | −0.10 |
| Change of the price spread over the next 4 weeks | 24 | 0 | 8 | −0.07 |
| Price spread at the same time, against its season | 24 | 11 | 3 | 0.13 |

The score does go with the spread of the day in 11 of 24 markets, so it says something about conditions now. "Clearly" means that a 95% range leaves out zero. The range comes from resampling blocks of 26 weeks, because neighbouring weeks are alike. It is not corrected for the number of markets.

The link runs the other way for East Coast crude, Gulf Coast crude and Rocky Mountain crude. There the spread is WTI less Brent, so a tight score went with a weaker WTI.

### Would more inputs help?

BARREL shows 4 more readings beside the score. The test gave each one 10% of the weight and looked at what changes. "Up" and "down" count the markets in which a correlation clearly rises or falls.

| Reading | Typical change of the score | Weeks in another band | Correlation with prices over the next 4 weeks | Correlation with the spread of the day |
|---|---:|---:|---:|---:|
| Refinery utilization | 3.0 points | 16% | 0 up, 1 down, of 24 | 0 up, 0 down, of 24 |
| Recent disruptions | 2.1 points | 11% | 0 up, 0 down, of 24 | 1 up, 0 down, of 24 |
| Regional price spread | 2.8 points | 16% | 0 up, 2 down, of 24 | Not tested: it is the spread itself |
| Dependence on other regions | 3.6 points | 19% | 1 up, 0 down, of 20 | 3 up, 3 down, of 20 |

A clearly higher correlation with later prices appeared in 1 of 92 cases. Luck alone would give about 2. The largest change in any market was 0.03. So none of them turns the score into a price signal. [METHODOLOGY.md, section 9](METHODOLOGY.md#9-tightness-score) gives the reason for leaving out each one.

### When to ignore it

* **You want a price view.** The test finds none.
* **A trend has lasted for years.** The score compares with the last five years. Steadily rising crude output, for example, holds one part of the score near its end.
* **The score changes with the weights.** They are a judgement. BARREL shows the range under other weights.

---

## 10. Versions, and how to repeat a training

The live dataset is `v20261230T102917Z`. Its newest week ends on 18 December 2026. Times are UTC.

| Model | Version | Trained on dataset | Data up to | Trained at | State |
|---|---|---|---|---|---|
| Weekly closing stocks | `stocks-20261230T115414Z` | `v20261230T102917Z` | 2026-12-18 | 2026-12-30 11:54 | Up to date |
| Weekly product supplied | `product_supplied-20261230T115727Z` | `v20261230T102917Z` | 2026-12-18 | 2026-12-30 11:57 | Up to date |
| Weekly production | `production-20261230T120331Z` | `v20261230T102917Z` | 2026-12-18 | 2026-12-30 12:03 | Up to date |
| Weekly imports | `imports-20261230T120856Z` | `v20261230T102917Z` | 2026-12-18 | 2026-12-30 12:08 | Up to date |
| Weekly exports | `exports-20261230T121134Z` | `v20261230T102917Z` | 2026-12-18 | 2026-12-30 12:11 | Up to date |
| Weekly crude runs | `refinery_inputs-20261230T121524Z` | `v20261230T102917Z` | 2026-12-18 | 2026-12-30 12:15 | Up to date |
| Weekly refinery utilization | `utilization-20261230T121737Z` | `v20261230T102917Z` | 2026-12-18 | 2026-12-30 12:17 | Up to date |
| Monthly forward balance | `balance-20261230T135408Z` | `v20261230T102917Z` | 2026-12-18 | 2026-12-30 13:54 | Up to date |
| Nowcast of closing stocks | `stocks-20261230T123148Z` | `v20261230T102917Z` | 2026-12-18 | 2026-12-30 12:31 | Up to date |
| Nowcast of refinery utilization | `utilization-20261230T123307Z` | `v20261230T102917Z` | 2026-12-18 | 2026-12-30 12:33 | Up to date |
| Fair value of the New York to Gulf Coast ULSD spread | Ridge regression, one file | `v20261230T102917Z` | 2026-12-18 | 2026-12-30 13:21 | Up to date |
| Market regimes | 24 models | `v20261230T001625Z` | 2026-12-18 | 2026-12-30 08:42 | Fitted once a year, last on weeks up to 26 December 2025 |
| Test of the analogs | One file | `v20261230T001625Z` | 2026-12-18 | 2026-12-30 03:34 | Up to date |
| Unusual combinations | One file | `v20261230T001625Z` | 2026-12-18 | 2026-12-30 03:33 | Up to date |
| Test of the tightness score | One file | `v20261230T001625Z` | 2026-12-18 | 2026-12-30 08:40 | Up to date |

**Up to date** means that the training used data up to the newest week, and that those figures have not changed since. The second point is checked only for the weekly forecasts, nowcast and fair value. A figure can change at the source, or because the code now prepares an input differently.

The dataset of a training can be older than the live one. A refresh writes a new version of every table, even if only one source has changed.

### How to repeat a training

Run one of these from the project folder. A training writes this document again at its end. The last line does only that:

```text
./train.ps1                   all models
./train.ps1 -Only forecasts   weekly forecasts and monthly balance, about 33 minutes last time
./train.ps1 -Only nowcast     about 3 minutes last time
./train.ps1 -Only fairvalue   about 2 minutes last time
./train.ps1 -Only signals     regimes, unusual combinations, tests of analogs and tightness
./train.ps1 -Check            trains nothing: records the next estimate and checks the models
./.venv/Scripts/python.exe -X utf8 tools/build_validation_doc.py
```

The times come from the last run here. A training takes longer while other programs use the computer.

What helps to repeat a result, and what is missing:

* **Data.** A training always uses the live dataset, so a repeat gives other figures if the data has changed. BARREL keeps the 5 newest datasets and deletes older ones. Those in the table are still on this computer.
* **Packages.** `requirements.lock.txt` fixes the version of every package. The cards of the weekly forecasts, monthly balance, nowcast and fair value also list the main ones. The files of the signals do not.
* **Code.** The cards of the weekly forecasts, monthly balance, nowcast and fair value hold a fingerprint of every file of code that shapes their figures. The model check says when one has changed. No other stored result has this.
* **Chance.** Random seeds are fixed. On 30 December 2026, `tools/repeat_training.py` compared two trainings on the same figures for the weekly forecasts, monthly balance, nowcast, fair value and signals. They hold 12,144,145 figures: predictions, errors and fitted numbers. None of them differs.
* **Old versions.** New models go live only when their training has finished. If it fails, the old ones stay in use. BARREL keeps the two newest versions of each forecast, but only the newest fair value and signals.

### Where the full results are

| Place | What it holds |
|---|---|
| `data/models/weekly/` and `data/models/nowcast/` | For each measure and version: `card.json` with settings and choices, `metrics.parquet` with every error measure of every model and simple rule, and `backtest.parquet` with every single test forecast |
| `data/models/forward/balance/` | For each version: `card.json` with the pattern of every line, and `metrics.parquet` with the average miss of every line, region and month, before and after the lines were made to add up. `models.npz` holds the error of every single test forecast, but not those of the simple rules. |
| `data/models/fairvalue/` | Every weekly estimate with its range, and the checks |
| `data/models/signals/` | Regimes, unusual combinations, and the tests of analogs and tightness |
| API, while BARREL runs | `/api/forecast/validation`, `/api/nowcast/history`, `/api/prices/fair-value`, `/api/monitoring` and `/api/ledger` |

The code and the tests of each method are listed in [METHODOLOGY.md, section 34](METHODOLOGY.md#34-where-to-find-the-code-and-its-tests).

---

## 11. Live record and monitoring

### Estimates written down before a report

The ledger holds 30 estimates made before a report, for the week ending 25 December 2026. EIA has not published the outcome yet.

The ledger is the only place that can prove a forecast live. An estimate goes in before the report. Later changes show, if you keep a copy of the ledger's fingerprint ([METHODOLOGY.md, section 19](METHODOLOGY.md#19-nowcast-and-its-ledger)). Everything else in this document is a backtest.

### Do the models still work as they did in the test?

**Yes, as far as it can be measured.** At the last check, recent misses were not unusually large for any of the 10 sets of models that have enough outcomes. No model needed training again. The check used data up to the week ending 18 December 2026. It compares the average miss over the last 26 reports with the rest of the test.

| Model | Training due? | Finding |
|---|---|---|
| Nowcast of closing stocks | No | Recent misses are 7% smaller than before. They start with the report for the week ending 1 January 2027: the estimates for the one before it are already in the ledger, so the earlier models serve until then. |
| Nowcast of refinery utilization | No | Recent misses are 21% smaller than before. They start with the report for the week ending 1 January 2027: the estimates for the one before it are already in the ledger, so the earlier models serve until then. |
| Weekly closing stocks | No | Recent misses are 8% smaller than before. |
| Weekly product supplied | No | Recent misses are 10% smaller than before. |
| Weekly production | No | Recent misses are 8% smaller than before. |
| Weekly imports | No | Recent misses are 4% smaller than before. |
| Weekly exports | No | Recent misses are 3% larger than before. |
| Weekly crude runs | No | Recent misses are 22% smaller than before. |
| Weekly refinery utilization | No | Recent misses are 20% smaller than before. |
| Monthly forward balance | No | The balance starts from the newest reports by itself. Its ranges rest on outcomes up to September 2026. Monthly outcomes are too few to check recent misses. |
| Fair value of the New York to Gulf Coast ULSD spread | No | Recent misses are 26% larger than before. The last known spread is still a better guess, so use fair value to see what is normal and not as a forecast. |

Nobody publishes a true answer for regimes, unusual combinations and the tightness score, and the test of the analogs keeps no separate figure for recent weeks. So the check has no recent misses to compare there. It asks only whether a new year has begun since the training or the test. None is due.

### When must a model be trained again?

A data refresh fits fair value again by itself, if it brings new EIA figures or weather. Every other model is applied to each new report as it is, until somebody runs its command. The check asks for a training in these cases:

* **Its recent misses are unusual.** They are at least 15% larger than before, and larger than in 95% of the earlier stretches of 26 reports. All series of a measure count together, because a single one often looks unusual by chance.
* **It is too old.** For the forecasts and the nowcast, that is more than a year. For fair value, it is more than 4 weeks. The tests never used an older one.
* **A new year has begun.** Regimes and unusual combinations learn from whole years. They are due with the first report of a year, and overdue from February. The same goes for the tests of the analogs and of the tightness score.
* **What it rests on has changed:** its inputs in the code, the release times of past reports, or more than 5% of EIA's past figures. For the monthly balance, that is new weekly models. It starts from a new month by itself.

If only the code or a package has changed since a training, the check names it. That alone is no reason to train: the stored models still work. But a new training can then give other figures.

Drifting inputs alone are no reason. The check compares the last year of each input with the years before ([METHODOLOGY.md, section 20](METHODOLOGY.md#20-model-monitoring)). None was at an unusual level.

---

## 12. What has not been tested

| Not tested | Why |
|---|---|
| Results in real time | No estimate that was written down in advance has an outcome yet |
| The effect of EIA's revisions | The first releases are not open to automated tools |
| The nowcast against analysts' surveys | The surveys are not public |
| The monthly balance against EIA's own outlook | BARREL stores only the latest outlook, so its past accuracy cannot be measured |
| Weather outlooks as an input | BARREL has no archive of past outlooks to test them with |
| How often the range after similar weeks held | The test rates the whole range with one score instead |
| Profit | No model has been tested as a trading rule. A smaller miss is not a profit. |

**Two tests stand elsewhere,** because they judge a calculation and not a fitted model. [METHODOLOGY.md](METHODOLOGY.md#22-refinery-process-model) compares the refinery process model with EIA's yields. It also shows how the scenario engine did [on five past losses of refining](METHODOLOGY.md#how-the-engine-did-on-past-losses).

---

## 13. Long tables

### Weekly forecasts, every series

Average miss since 2022, with the skill in brackets. A star marks a gain that is clearly more than luck. "Held" is the share of outcomes inside the 80% range, averaged over the horizons. "Since the test" means that BARREL changed to this rule afterwards. The figures in that row belong to the method that was tested.

**Closing stocks**, in MMbbl

| Product | Region | Method in use | 1 week | 4 weeks | 8 weeks | 12 weeks | Held |
|---|---|---|---:|---:|---:|---:|---:|
| Gasoline | United States | Average of three | 1.94 (7%) | 4.41 (4%) | 6.37 (−3%) | 6.55 (7%) | 82% |
| Gasoline | East Coast (PADD 1) | Average of three | 1.15 (9%)* | 2.07 (12%)* | 2.73 (15%)* | 2.96 (22%)* | 87% |
| Gasoline | Midwest (PADD 2) | Average of three | 0.76 (1%) | 1.73 (0%) | 2.58 (−1%) | 2.70 (7%) | 80% |
| Gasoline | Gulf Coast (PADD 3) | Average of three | 1.42 (4%)* | 2.58 (15%)* | 3.09 (16%)* | 3.25 (22%)* | 81% |
| Gasoline | Rocky Mountain (PADD 4) | Average of three | 0.18 (8%)* | 0.37 (7%) | 0.47 (4%) | 0.45 (13%) | 86% |
| Gasoline | West Coast (PADD 5) | Average of three | 0.54 (8%)* | 1.09 (12%)* | 1.42 (17%)* | 1.52 (20%)* | 82% |
| Distillate | United States | Five-year average change | 1.81 (0%) | 4.08 (0%) | 5.35 (0%) | 5.71 (0%) | 83% |
| Distillate | East Coast (PADD 1) | Average of three | 1.00 (8%)* | 1.92 (12%)* | 2.46 (13%)* | 2.94 (15%)* | 87% |
| Distillate | Midwest (PADD 2) | Average of three | 0.60 (3%) | 1.36 (5%) | 1.90 (9%) | 2.07 (13%) | 82% |
| Distillate | Gulf Coast (PADD 3) | Average of three | 1.19 (6%)* | 1.92 (20%)* | 2.23 (24%)* | 2.69 (22%)* | 87% |
| Distillate | Rocky Mountain (PADD 4) | Average of three | 0.14 (9%)* | 0.22 (15%)* | 0.28 (16%)* | 0.27 (22%)* | 76% |
| Distillate | West Coast (PADD 5) | Average of three | 0.33 (11%)* | 0.56 (17%)* | 0.68 (28%)* | 0.72 (26%)* | 76% |
| Jet fuel | United States | Average of three | 0.74 (5%)* | 1.29 (15%)* | 1.69 (15%)* | 1.60 (20%)* | 82% |
| Jet fuel | East Coast (PADD 1) | Average of three | 0.58 (7%) | 0.71 (16%)* | 0.79 (25%)* | 0.87 (32%)* | 77% |
| Jet fuel | Midwest (PADD 2) | Average of three | 0.22 (8%)* | 0.33 (22%)* | 0.36 (22%)* | 0.35 (30%)* | 83% |
| Jet fuel | Gulf Coast (PADD 3) | Average of three | 0.66 (10%)* | 0.81 (5%) | 0.87 (10%) | 0.87 (17%) | 81% |
| Jet fuel | Rocky Mountain (PADD 4) | Average of three | 0.05 (1%) | 0.07 (13%)* | 0.08 (24%)* | 0.08 (11%) | 81% |
| Jet fuel | West Coast (PADD 5) | Average of three | 0.36 (5%)* | 0.54 (11%)* | 0.65 (13%) | 0.69 (4%) | 81% |
| Crude | United States | Average of three | 3.97 (10%)* | 8.24 (12%)* | 12.92 (11%) | 14.79 (9%) | 84% |
| Crude | East Coast (PADD 1) | Average of three | 0.47 (7%)* | 0.53 (7%) | 0.59 (7%) | 0.57 (8%) | 88% |
| Crude | Midwest (PADD 2) | Average of three | 1.29 (3%)* | 3.48 (14%)* | 5.38 (13%)* | 6.49 (11%)* | 84% |
| Crude | Gulf Coast (PADD 3) | Average of three | 3.50 (4%)* | 6.49 (13%)* | 8.92 (15%)* | 9.54 (14%)* | 88% |
| Crude | Rocky Mountain (PADD 4) | Average of three | 0.31 (3%)* | 0.63 (13%)* | 0.78 (10%) | 0.83 (21%)* | 81% |
| Crude | West Coast (PADD 5) | Average of three | 1.04 (5%)* | 1.41 (7%) | 1.75 (24%)* | 1.97 (24%)* | 80% |

**Product supplied**, in kb/d

| Product | Region | Method in use | 1 week | 4 weeks | 8 weeks | 12 weeks | Held |
|---|---|---|---:|---:|---:|---:|---:|
| Gasoline | United States | Average of three | 246 (14%)* | 246 (15%)* | 261 (18%)* | 267 (27%)* | 91% |
| Distillate | United States | Average of three | 232 (11%)* | 233 (8%)* | 247 (9%)* | 253 (11%)* | 82% |
| Jet fuel | United States | Average of three | 112 (11%)* | 112 (13%)* | 117 (19%)* | 114 (25%)* | 86% |

**Production**, in kb/d

| Product | Region | Method in use | 1 week | 4 weeks | 8 weeks | 12 weeks | Held |
|---|---|---|---:|---:|---:|---:|---:|
| Gasoline | United States | Average of three | 164 (18%)* | 181 (28%)* | 184 (40%)* | 185 (42%)* | 87% |
| Gasoline | East Coast (PADD 1) | Average of three | 58 (10%) | 64 (24%)* | 67 (34%)* | 69 (40%)* | 85% |
| Gasoline | Midwest (PADD 2) | Average of three | 50 (11%)* | 53 (25%)* | 54 (37%)* | 60 (33%)* | 87% |
| Gasoline | Gulf Coast (PADD 3) | Four-week average, since the test | 93 (−5%) | 98 (1%) | 102 (−1%) | 102 (3%) | 84% |
| Gasoline | Rocky Mountain (PADD 4) | Average of three | 11 (10%)* | 13 (15%)* | 15 (26%)* | 15 (26%)* | 84% |
| Gasoline | West Coast (PADD 5) | Average of three | 29 (16%)* | 34 (22%)* | 37 (28%)* | 38 (29%)* | 85% |
| Distillate | United States | Average of three | 116 (12%)* | 156 (26%)* | 167 (26%)* | 169 (26%)* | 87% |
| Distillate | East Coast (PADD 1) | Average of three | 15 (8%)* | 20 (13%)* | 21 (23%)* | 22 (13%) | 79% |
| Distillate | Midwest (PADD 2) | Average of three | 48 (10%)* | 64 (24%)* | 68 (33%)* | 66 (12%) | 84% |
| Distillate | Gulf Coast (PADD 3) | Average of three | 91 (10%)* | 117 (30%)* | 122 (29%)* | 129 (29%)* | 85% |
| Distillate | Rocky Mountain (PADD 4) | Average of three | 12 (9%)* | 14 (8%) | 16 (15%)* | 17 (22%)* | 76% |
| Distillate | West Coast (PADD 5) | Average of three | 25 (10%)* | 33 (10%)* | 37 (11%) | 38 (12%) | 81% |
| Jet fuel | United States | Average of three | 53 (11%)* | 73 (22%)* | 81 (29%)* | 86 (34%)* | 88% |
| Jet fuel | East Coast (PADD 1) | Average of three | 7.5 (6%)* | 11 (12%)* | 14 (13%)* | 14 (15%)* | 79% |
| Jet fuel | Midwest (PADD 2) | Average of three | 17 (11%)* | 20 (20%)* | 22 (25%)* | 23 (25%)* | 84% |
| Jet fuel | Gulf Coast (PADD 3) | Average of three | 39 (11%)* | 51 (24%)* | 57 (28%)* | 61 (31%)* | 88% |
| Jet fuel | Rocky Mountain (PADD 4) | Average of three | 3.6 (4%) | 3.8 (14%)* | 4.1 (21%)* | 4.1 (30%)* | 85% |
| Jet fuel | West Coast (PADD 5) | Average of three | 23 (16%)* | 26 (22%)* | 29 (29%)* | 28 (32%)* | 87% |
| Crude | United States | Last value and five-year average change | 61 (0%) | 117 (0%) | 205 (0%) | 222 (0%) | 76% |

**Imports**, in kb/d

| Product | Region | Method in use | 1 week | 4 weeks | 8 weeks | 12 weeks | Held |
|---|---|---|---:|---:|---:|---:|---:|
| Gasoline | United States | Average of three | 113 (4%)* | 121 (13%)* | 124 (8%) | 132 (12%)* | 85% |
| Gasoline | East Coast (PADD 1) | Average of three | 103 (6%)* | 111 (12%)* | 112 (10%) | 114 (13%)* | 84% |
| Gasoline | Midwest (PADD 2) | Average of three | 4.9 (2%) | 5.6 (8%) | 6.2 (9%) | 6.6 (11%)* | 77% |
| Gasoline | Gulf Coast (PADD 3) | Average of three | 27 (5%)* | 29 (7%)* | 28 (10%)* | 29 (28%)* | 84% |
| Gasoline | West Coast (PADD 5) | Average of three | 46 (3%) | 52 (8%)* | 56 (13%)* | 55 (21%)* | 85% |
| Distillate | United States | Average of three | 47 (4%) | 52 (15%)* | 51 (13%) | 52 (14%) | 89% |
| Distillate | East Coast (PADD 1) | Average of three | 43 (5%)* | 49 (15%)* | 48 (17%)* | 49 (18%)* | 90% |
| Distillate | Midwest (PADD 2) | Average of three | 5.6 (6%)* | 5.6 (7%)* | 6.1 (13%)* | 6.1 (13%) | 93% |
| Distillate | Rocky Mountain (PADD 4) | Average of three | 2.1 (8%) | 2.6 (3%) | 2.9 (6%) | 3.1 (7%) | 80% |
| Distillate | West Coast (PADD 5) | Average of three | 11 (6%)* | 11 (13%)* | 11 (15%)* | 11 (19%)* | 75% |
| Jet fuel | United States | Average of three | 49 (6%)* | 48 (1%) | 50 (4%)* | 50 (0%) | 87% |
| Jet fuel | East Coast (PADD 1) | Average of three | 21 (5%)* | 22 (5%) | 23 (4%) | 23 (6%) | 90% |
| Jet fuel | West Coast (PADD 5) | Average of three | 43 (4%)* | 41 (2%) | 42 (4%)* | 42 (3%) | 86% |
| Crude | United States | Average of three | 379 (7%)* | 394 (5%) | 418 (9%)* | 428 (16%)* | 82% |
| Crude | East Coast (PADD 1) | Average of three | 112 (6%)* | 115 (7%)* | 123 (10%)* | 120 (10%)* | 73% |
| Crude | Midwest (PADD 2) | Average of three | 160 (6%)* | 153 (6%)* | 166 (5%) | 167 (11%)* | 86% |
| Crude | Gulf Coast (PADD 3) | Average of three | 225 (5%)* | 234 (7%)* | 239 (8%)* | 245 (21%)* | 82% |
| Crude | Rocky Mountain (PADD 4) | Average of three | 65 (7%)* | 66 (4%)* | 65 (4%) | 66 (5%) | 84% |
| Crude | West Coast (PADD 5) | Average of three | 185 (7%)* | 188 (4%)* | 192 (9%)* | 197 (11%)* | 80% |

**Exports**, in kb/d

| Product | Region | Method in use | 1 week | 4 weeks | 8 weeks | 12 weeks | Held |
|---|---|---|---:|---:|---:|---:|---:|
| Gasoline | United States | Average of three | 95 (0%) | 100 (5%)* | 114 (1%) | 115 (10%)* | 89% |
| Distillate | United States | Average of three | 154 (2%)* | 169 (8%)* | 185 (14%)* | 186 (14%)* | 83% |
| Jet fuel | United States | Four-week average | 48 (0%) | 50 (0%) | 53 (0%) | 56 (0%) | 78% |
| Crude | United States | Four-week average | 581 (0%) | 606 (0%) | 653 (0%) | 665 (0%) | 88% |

**Crude runs**, in kb/d

| Product | Region | Method in use | 1 week | 4 weeks | 8 weeks | 12 weeks | Held |
|---|---|---|---:|---:|---:|---:|---:|
| Crude | United States | Average of three | 214 (6%)* | 350 (24%)* | 403 (21%)* | 372 (35%)* | 89% |
| Crude | East Coast (PADD 1) | Average of three | 29 (6%)* | 51 (11%)* | 61 (20%)* | 56 (22%)* | 81% |
| Crude | Midwest (PADD 2) | Average of three | 95 (7%)* | 143 (18%)* | 150 (21%)* | 150 (27%)* | 87% |
| Crude | Gulf Coast (PADD 3) | Average of three | 152 (5%)* | 235 (31%)* | 277 (25%)* | 258 (36%)* | 89% |
| Crude | Rocky Mountain (PADD 4) | Average of three | 20 (6%)* | 30 (18%)* | 33 (27%)* | 32 (38%)* | 82% |
| Crude | West Coast (PADD 5) | Average of three | 58 (7%)* | 79 (16%)* | 90 (27%)* | 89 (33%)* | 87% |

**Refinery utilization**, in percentage points

| Product | Region | Method in use | 1 week | 4 weeks | 8 weeks | 12 weeks | Held |
|---|---|---|---:|---:|---:|---:|---:|
| Crude | United States | Average of three | 1.10 (7%)* | 2.02 (22%)* | 2.29 (24%)* | 2.26 (34%)* | 87% |
| Crude | East Coast (PADD 1) | Average of three | 2.98 (4%)* | 5.79 (9%)* | 6.87 (20%)* | 6.53 (15%)* | 82% |
| Crude | Midwest (PADD 2) | Average of three | 2.22 (7%)* | 3.38 (19%)* | 3.54 (21%)* | 3.63 (25%)* | 87% |
| Crude | Gulf Coast (PADD 3) | Average of three | 1.43 (5%)* | 2.52 (29%)* | 2.79 (30%)* | 2.79 (36%)* | 91% |
| Crude | Rocky Mountain (PADD 4) | Average of three | 3.06 (5%)* | 4.95 (16%)* | 5.28 (27%)* | 5.44 (33%)* | 80% |
| Crude | West Coast (PADD 5) | Average of three | 2.34 (5%)* | 3.29 (15%)* | 3.83 (26%)* | 3.93 (31%)* | 87% |

### Models inside each average

Chosen on 2015 to 2021, one set for each measure and horizon. A simple rule can be part of an average.

| What is forecast | 1 week | 4 weeks | 8 weeks | 12 weeks |
|---|---|---|---|---|
| Closing stocks | Ridge regression, gradient boosting and random forest | Ridge regression, gradient boosting and random forest | Ridge regression, gradient boosting and random forest | Ridge regression, gradient boosting and exponential smoothing |
| Product supplied | Ridge regression, gradient boosting and random forest | Ridge regression, random forest and gradient boosting | Ridge regression, random forest and seasonal regression | Ridge regression, gradient boosting and random forest |
| Production | Gradient boosting, ridge regression and random forest | Gradient boosting, ridge regression and random forest | Gradient boosting, ridge regression and random forest | Gradient boosting, ridge regression and random forest |
| Imports | Gradient boosting, ridge regression and random forest | Gradient boosting, ridge regression and random forest | Gradient boosting, ridge regression and random forest | Ridge regression, gradient boosting and random forest |
| Exports | Four-week average, ridge regression and random forest | Four-week average, five-year average change and random forest | Four-week average, exponential smoothing and five-year average change | Exponential smoothing, four-week average and five-year average change |
| Crude runs | Gradient boosting, ridge regression and random forest | Ridge regression, random forest and gradient boosting | Ridge regression, random forest and exponential smoothing | Ridge regression, gradient boosting and random forest |
| Refinery utilization | Random forest, gradient boosting and ridge regression | Random forest, ridge regression and gradient boosting | Random forest, gradient boosting and ridge regression | Random forest, gradient boosting and ridge regression |

### Closing stocks, skill by year

The year is the one in which the forecast was made. 2015 to 2021 are the years used for choosing.

| Year | 1 week | 4 weeks | 8 weeks | 12 weeks |
|---|---:|---:|---:|---:|
| 2015 | 5% | 8% | 10% | 11% |
| 2016 | 4% | 7% | 10% | 12% |
| 2017 | 5% | 8% | 11% | 13% |
| 2018 | 7% | 11% | 14% | 22% |
| 2019 | 5% | 11% | 13% | 19% |
| 2020 | 5% | 10% | 15% | 16% |
| 2021 | 7% | 8% | 7% | 8% |
| 2022 | 7% | 13% | 19% | 19% |
| 2023 | 7% | 12% | 14% | 17% |
| 2024 | 4% | 5% | 8% | 11% |
| 2025 | 6% | 14% | 15% | 19% |
| 2026 | 5% | 10% | 9% | 16% |

### Each weekly model on its own

Skill since 2022, over all series and horizons. The table includes the series that show a simple rule, so its last column differs a little from the first table in [section 2](#2-weekly-forecasts).

| What is forecast | Seasonal regression | Ridge regression | Exponential smoothing | Random forest | Gradient boosting | Average of three |
|---|---:|---:|---:|---:|---:|---:|
| Closing stocks | 2% | 12% | 2% | 8% | 12% | 13% |
| Product supplied | 10% | 14% | 4% | 14% | 15% | 15% |
| Production | 6% | 18% | 6% | 15% | 20% | 20% |
| Imports | 4% | 9% | 0% | 5% | 9% | 9% |
| Exports | −22% | −11% | −3% | 4% | 3% | 5% |
| Crude runs | 9% | 20% | 10% | 18% | 23% | 21% |
| Refinery utilization | 7% | 17% | 8% | 17% | 22% | 20% |

SARIMAX was fitted for 6 headline series only and is never part of an average. It beat the average in 4 of 24 forecasts.

### Monthly balance, United States

Average miss since 2022, with the skill in brackets. "Held" is the share of outcomes inside the 80% range in months 1 to 6. "Now a rule" means that BARREL changed to a simple rule after the test. The figures in that row belong to the pattern that was tested. Its skill can be above zero, because BARREL compares pattern and rule before it makes the lines add up.

| Product | Line | Unit | Month 1 | Month 3 | Month 6 | Held |
|---|---|---|---:|---:|---:|---:|
| Gasoline | Refinery net production, now a rule | kb/d | 165 (13%) | 171 (−6%) | 175 (−6%) | 97% |
| Gasoline | Ethanol blended, now a rule | kb/d | 17 (−75%) | 18 (−126%) | 17 (−107%) | 93% |
| Gasoline | Imports | kb/d | 85 (6%) | 85 (5%) | 90 (2%) | 86% |
| Gasoline | Supply adjustment | kb/d | 21 (0%) | 21 (0%) | 21 (−1%) | 81% |
| Gasoline | Exports | kb/d | 74 (12%) | 80 (4%) | 77 (5%) | 93% |
| Gasoline | Product supplied (implied demand) | kb/d | 168 (14%) | 178 (10%) | 184 (6%) | 92% |
| Gasoline | Stock change within one month | kb/d | 137 (−10%) | 131 (−3%) | 123 (−2%) | 85% |
| Gasoline | Closing stocks | MMbbl | 5.27 (1%) | 6.28 (7%) | 5.79 (20%) | 81% |
| Distillate | Refinery net production, now a rule | kb/d | 136 (27%) | 146 (12%) | 157 (4%) | 90% |
| Distillate | Imports | kb/d | 37 (19%) | 43 (5%) | 45 (3%) | 88% |
| Distillate | Exports | kb/d | 121 (22%) | 133 (13%) | 146 (6%) | 77% |
| Distillate | Product supplied (implied demand), now a rule | kb/d | 120 (2%) | 118 (2%) | 116 (5%) | 85% |
| Distillate | Stock change within one month | kb/d | 132 (10%) | 155 (−5%) | 157 (−4%) | 83% |
| Distillate | Closing stocks | MMbbl | 4.53 (11%) | 6.24 (9%) | 8.68 (−8%) | 92% |
| Jet fuel | Refinery net production, now a rule | kb/d | 126 (−2%) | 151 (1%) | 153 (−20%) | 85% |
| Jet fuel | Imports | kb/d | 31 (8%) | 34 (1%) | 35 (−11%) | 75% |
| Jet fuel | Exports | kb/d | 37 (12%) | 44 (2%) | 48 (8%) | 78% |
| Jet fuel | Product supplied (implied demand) | kb/d | 84 (14%) | 104 (7%) | 103 (−2%) | 86% |
| Jet fuel | Stock change within one month | kb/d | 47 (−1%) | 53 (−16%) | 51 (−18%) | 79% |
| Jet fuel | Closing stocks | MMbbl | 1.46 (14%) | 1.68 (25%) | 2.33 (14%) | 84% |
| Crude | Crude field production | kb/d | 185 (27%) | 212 (32%) | 258 (35%) | 97% |
| Crude | Imports | kb/d | 250 (26%) | 274 (0%) | 278 (17%) | 85% |
| Crude | Supply adjustment | kb/d | 241 (14%) | 231 (17%) | 261 (10%) | 70% |
| Crude | Transfers to crude oil supply | kb/d | 132 (8%) | 135 (11%) | 134 (14%) | 58% |
| Crude | Crude runs | kb/d | 392 (43%) | 420 (39%) | 394 (−13%) | 95% |
| Crude | Exports | kb/d | 320 (19%) | 356 (5%) | 404 (5%) | 79% |
| Crude | Stock change within one month | kb/d | 375 (4%) | 389 (−3%) | 361 (−2%) | 81% |
| Crude | Closing stocks | MMbbl | 16.25 (1%) | 27.21 (5%) | 37.05 (1%) | 79% |
| Crude | Closing stocks of crude without the reserve | MMbbl | 11.20 (10%) | 15.23 (8%) | 16.13 (11%) | 94% |

### Monthly closing stocks by region

Average miss in MMbbl, with the skill in brackets.

| Product | Region | Month 1 | Month 3 | Month 6 | Held |
|---|---|---:|---:|---:|---:|
| Gasoline | East Coast (PADD 1) | 2.42 (13%) | 2.87 (27%) | 2.67 (25%) | 89% |
| Gasoline | Midwest (PADD 2) | 2.18 (1%) | 2.60 (10%) | 2.69 (27%) | 80% |
| Gasoline | Gulf Coast (PADD 3) | 2.69 (18%) | 2.85 (30%) | 2.70 (25%) | 82% |
| Gasoline | Rocky Mountain (PADD 4) | 0.38 (8%) | 0.39 (19%) | 0.38 (29%) | 83% |
| Gasoline | West Coast (PADD 5) | 1.39 (15%) | 1.63 (20%) | 1.64 (18%) | 76% |
| Distillate | East Coast (PADD 1) | 2.41 (10%) | 3.63 (9%) | 5.68 (−11%) | 94% |
| Distillate | Midwest (PADD 2) | 1.73 (8%) | 2.16 (18%) | 2.08 (34%) | 82% |
| Distillate | Gulf Coast (PADD 3) | 1.88 (24%) | 2.51 (26%) | 2.72 (16%) | 90% |
| Distillate | Rocky Mountain (PADD 4) | 0.26 (18%) | 0.25 (19%) | 0.26 (35%) | 78% |
| Distillate | West Coast (PADD 5) | 0.66 (24%) | 0.70 (27%) | 0.88 (17%) | 80% |
| Jet fuel | East Coast (PADD 1) | 0.79 (17%) | 0.89 (32%) | 0.89 (49%) | 81% |
| Jet fuel | Midwest (PADD 2) | 0.37 (22%) | 0.32 (30%) | 0.37 (17%) | 85% |
| Jet fuel | Gulf Coast (PADD 3) | 0.76 (26%) | 0.87 (24%) | 0.96 (21%) | 91% |
| Jet fuel | Rocky Mountain (PADD 4) | 0.08 (19%) | 0.09 (26%) | 0.09 (19%) | 82% |
| Jet fuel | West Coast (PADD 5) | 0.58 (25%) | 0.67 (0%) | 1.00 (−14%) | 71% |
| Crude | East Coast (PADD 1) | 0.69 (7%) | 0.68 (22%) | 0.79 (20%) | 96% |
| Crude | Midwest (PADD 2) | 4.63 (13%) | 6.58 (8%) | 6.68 (15%) | 91% |
| Crude | Gulf Coast (PADD 3) | 14.59 (5%) | 25.86 (5%) | 38.70 (10%) | 77% |
| Crude | Rocky Mountain (PADD 4) | 0.75 (26%) | 0.80 (20%) | 0.87 (25%) | 87% |
| Crude | West Coast (PADD 5) | 1.72 (15%) | 1.95 (24%) | 2.07 (15%) | 93% |

### Nowcast, every series

Results since 2022. A star marks a gain that is clearly more than luck. The brackets hold the five-year average change for the direction, and the share of outcomes inside for the range. Even "No change" moves a little, because BARREL adjusts the regions until they add up to the national figure. "Since the test" means that BARREL changed to this rule afterwards. The figures in that row belong to the method that was tested.

| Series | Method in use | Average miss | The best simple rule misses by | Skill | Skill against the rule that turned out best | Direction right (simple rule) | 80% range (held) |
|---|---|---:|---:|---:|---:|---:|---:|
| US gasoline closing stocks | Average of models | 1.87 MMbbl | 2.09 | 10%* | 10% | 73% (71%) | ± 3.27 (83%) |
| East Coast gasoline closing stocks | Average of models | 1.12 MMbbl | 1.26 | 11%* | 11% | 66% (63%) | ± 1.94 (84%) |
| Midwest gasoline closing stocks | Average of models | 0.74 MMbbl | 0.77 | 4% | 4% | 72% (70%) | ± 1.18 (80%) |
| Gulf Coast gasoline closing stocks | Average of models | 1.41 MMbbl | 1.48 | 4%* | 4% | 58% (49%) | ± 2.23 (81%) |
| Rocky Mountain gasoline closing stocks | Average of models | 0.17 MMbbl | 0.19 | 11%* | 9% | 68% (61%) | ± 0.28 (82%) |
| West Coast gasoline closing stocks | Average of models | 0.54 MMbbl | 0.60 | 9%* | 9% | 61% (56%) | ± 0.97 (82%) |
| US distillate closing stocks | Average of models | 1.62 MMbbl | 1.82 | 11%* | 11% | 70% (62%) | ± 2.66 (78%) |
| East Coast distillate closing stocks | Average of models | 0.98 MMbbl | 1.08 | 10%* | 10% | 64% (62%) | ± 1.66 (80%) |
| Midwest distillate closing stocks | Average of models | 0.59 MMbbl | 0.62 | 5% | 5% | 70% (69%) | ± 1.01 (81%) |
| Gulf Coast distillate closing stocks | Average of models | 1.19 MMbbl | 1.26 | 6%* | 6% | 67% (53%) | ± 2.03 (80%) |
| Rocky Mountain distillate closing stocks | Average of models | 0.13 MMbbl | 0.15 | 9%* | 9% | 63% (59%) | ± 0.22 (77%) |
| West Coast distillate closing stocks | Average of models | 0.33 MMbbl | 0.37 | 12%* | 4% | 60% (56%) | ± 0.50 (77%) |
| US jet fuel closing stocks | Average of models | 0.72 MMbbl | 0.77 | 6%* | 6% | 64% (53%) | ± 1.17 (82%) |
| East Coast jet fuel closing stocks | Average of models | 0.55 MMbbl | 0.64 | 14%* | 14% | 70% (53%) | ± 0.84 (79%) |
| Midwest jet fuel closing stocks | Average of models | 0.22 MMbbl | 0.24 | 9%* | 9% | 64% (55%) | ± 0.35 (80%) |
| Gulf Coast jet fuel closing stocks | Average of models | 0.65 MMbbl | 0.74 | 12%* | 12% | 69% (53%) | ± 0.97 (75%) |
| Rocky Mountain jet fuel closing stocks | No change, since the test | 0.05 MMbbl | 0.05 | −1% | −1% | 56% (49%) | ± 0.07 (84%) |
| West Coast jet fuel closing stocks | Average of models | 0.36 MMbbl | 0.38 | 5%* | 5% | 65% (47%) | ± 0.65 (81%) |
| US commercial crude closing stocks | Average of models | 3.91 MMbbl | 4.40 | 11%* | 5% | 60% (56%) | ± 6.14 (81%) |
| East Coast commercial crude closing stocks | Average of models | 0.46 MMbbl | 0.51 | 9%* | 9% | 65% (54%) | ± 0.79 (86%) |
| Midwest commercial crude closing stocks | Average of models | 1.27 MMbbl | 1.34 | 6%* | 6% | 62% (59%) | ± 2.15 (81%) |
| Gulf Coast commercial crude closing stocks | Average of models | 3.46 MMbbl | 3.63 | 4%* | 4% | 62% (57%) | ± 5.79 (81%) |
| Rocky Mountain commercial crude closing stocks | Average of models | 0.31 MMbbl | 0.32 | 5%* | 5% | 64% (59%) | ± 0.47 (79%) |
| West Coast commercial crude closing stocks | Average of models | 1.04 MMbbl | 1.10 | 5%* | 5% | 65% (53%) | ± 1.60 (78%) |
| US refinery utilization | Average of models | 1.07 points | 1.19 | 9%* | 9% | 64% (60%) | ± 1.66 (79%) |
| East Coast refinery utilization | No change | 3.12 points | 3.12 | 0% | 0% | 52% (53%) | ± 4.94 (81%) |
| Midwest refinery utilization | Average of models | 2.22 points | 2.37 | 6%* | 6% | 62% (53%) | ± 3.83 (84%) |
| Gulf Coast refinery utilization | Average of models | 1.43 points | 1.51 | 5%* | 5% | 60% (56%) | ± 2.43 (88%) |
| Rocky Mountain refinery utilization | Average of models | 3.05 points | 3.20 | 5%* | 5% | 62% (55%) | ± 4.47 (78%) |
| West Coast refinery utilization | No change | 2.47 points | 2.48 | 0% | 0% | 54% (50%) | ± 4.33 (80%) |

### Regimes, every market

"Kept" is the share of earlier weeks that kept their regime in a yearly fit. "Starts" is the share of the 60 random starts that found these regimes. "Lead" is the distance to the next best set of the same size, in points of the BIC.

| Product | Region | Rating | Regimes now | Yearly fits | Kept, typical fit | Kept, worst fit | Starts | Lead |
|---|---|---|---:|---:|---:|---:|---:|---:|
| Gasoline | United States | Unstable | 2 | 14 | 96% | 67% | 45% | 1.6 |
| Gasoline | East Coast (PADD 1) | Stable | 2 | 8 | 99% | 95% | 100% | No other set |
| Gasoline | Midwest (PADD 2) | Stable | 3 | 8 | 98% | 62% | 37% | 6.3 |
| Gasoline | Gulf Coast (PADD 3) | Stable | 2 | 8 | 98% | 82% | 70% | 11.0 |
| Gasoline | Rocky Mountain (PADD 4) | Stable | 2 | 8 | 98% | 91% | 75% | 15.7 |
| Gasoline | West Coast (PADD 5) | Fairly stable | 3 | 8 | 95% | 72% | 37% | 4.3 |
| Distillate | United States | Stable | 2 | 14 | 100% | 91% | 78% | 12.2 |
| Distillate | East Coast (PADD 1) | Stable | 2 | 14 | 99% | 92% | 98% | 10.9 |
| Distillate | Midwest (PADD 2) | Fairly stable | 3 | 14 | 88% | 54% | 48% | 4.5 |
| Distillate | Gulf Coast (PADD 3) | Stable | 2 | 14 | 99% | 66% | 77% | 54.7 |
| Distillate | Rocky Mountain (PADD 4) | Stable | 3 | 14 | 98% | 79% | 67% | 16.5 |
| Distillate | West Coast (PADD 5) | Fairly stable | 3 | 14 | 97% | 55% | 63% | 18.8 |
| Jet fuel | United States | Unstable | 2 | 14 | 100% | 74% | 35% | 1.7 |
| Jet fuel | East Coast (PADD 1) | Fairly stable | 2 | 14 | 91% | 47% | 100% | No other set |
| Jet fuel | Midwest (PADD 2) | Stable | 3 | 14 | 98% | 79% | 62% | 26.1 |
| Jet fuel | Gulf Coast (PADD 3) | Stable | 3 | 14 | 95% | 67% | 73% | 9.0 |
| Jet fuel | Rocky Mountain (PADD 4) | Stable | 3 | 14 | 98% | 69% | 52% | 11.4 |
| Jet fuel | West Coast (PADD 5) | Fairly stable | 4 | 14 | 99% | 59% | 32% | 11.9 |
| Crude | United States | Fairly stable | 4 | 14 | 96% | 49% | 40% | 14.0 |
| Crude | East Coast (PADD 1) | Stable | 3 | 14 | 91% | 62% | 65% | 9.6 |
| Crude | Midwest (PADD 2) | Fairly stable | 2 | 14 | 99% | 51% | 75% | 20.5 |
| Crude | Gulf Coast (PADD 3) | Stable | 2 | 14 | 99% | 62% | 60% | 15.7 |
| Crude | Rocky Mountain (PADD 4) | Stable | 2 | 14 | 99% | 94% | 73% | 18.0 |
| Crude | West Coast (PADD 5) | Fairly stable | 2 | 14 | 98% | 49% | 53% | 7.7 |

### Analogs, every market

Number of clear results out of 4, in the order stocks / price / spread.

| Product | Region | Range better | Guess better | Guess worse |
|---|---|---:|---:|---:|
| Distillate | United States | 0 / 1 / 0 | 0 / 0 / 0 | 3 / 1 / 3 |
| Distillate | East Coast (PADD 1) | 0 / 0 / 1 | 0 / 0 / 0 | 3 / 0 / 1 |
| Distillate | Midwest (PADD 2) | 0 / 0 / 1 | 0 / 0 / 0 | 1 / 2 / 1 |
| Distillate | Gulf Coast (PADD 3) | 0 / 0 / 1 | 0 / 0 / 0 | 2 / 0 / 0 |
| Distillate | Rocky Mountain (PADD 4) | 1 / 0 / 1 | 0 / 0 / 0 | 3 / 0 / 0 |
| Distillate | West Coast (PADD 5) | 1 / 0 / 3 | 0 / 0 / 1 | 3 / 0 / 0 |
| Gasoline | United States | 2 / 0 / 2 | 0 / 0 / 0 | 1 / 0 / 1 |
| Gasoline | East Coast (PADD 1) | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 1 |
| Gasoline | Midwest (PADD 2) | 1 / 0 / 0 | 0 / 0 / 0 | 1 / 1 / 3 |
| Gasoline | Gulf Coast (PADD 3) | 1 / 0 / 0 | 0 / 0 / 0 | 1 / 1 / 0 |
| Gasoline | Rocky Mountain (PADD 4) | 0 / 0 / 0 | 0 / 0 / 0 | 3 / 0 / 0 |
| Gasoline | West Coast (PADD 5) | 3 / 2 / 4 | 0 / 0 / 0 | 1 / 0 / 0 |
| Jet fuel | United States | 0 / 0 / 0 | 0 / 0 / 0 | 4 / 2 / 2 |
| Jet fuel | East Coast (PADD 1) | 3 / 0 / 0 | 0 / 0 / 0 | 3 / 1 / 2 |
| Jet fuel | Midwest (PADD 2) | 2 / 0 / 0 | 0 / 0 / 0 | 3 / 4 / 2 |
| Jet fuel | Gulf Coast (PADD 3) | 0 / 0 / 0 | 0 / 0 / 0 | 4 / 2 / 1 |
| Jet fuel | Rocky Mountain (PADD 4) | 2 / 0 / 0 | 0 / 0 / 0 | 4 / 2 / 4 |
| Jet fuel | West Coast (PADD 5) | 1 / 0 / 0 | 0 / 0 / 0 | 2 / 0 / 3 |
| Crude | United States | 0 / 0 / 1 | 0 / 0 / 0 | 2 / 2 / 3 |
| Crude | East Coast (PADD 1) | 0 / 0 / 1 | 0 / 0 / 0 | 0 / 1 / 2 |
| Crude | Midwest (PADD 2) | 0 / 0 / 0 | 0 / 0 / 0 | 1 / 4 / 2 |
| Crude | Gulf Coast (PADD 3) | 0 / 0 / 2 | 0 / 0 / 0 | 1 / 0 / 2 |
| Crude | Rocky Mountain (PADD 4) | 0 / 0 / 2 | 0 / 0 / 0 | 0 / 2 / 2 |
| Crude | West Coast (PADD 5) | 1 / 0 / 0 | 0 / 0 / 0 | 3 / 2 / 4 |

### Tightness score, every market

Rank correlation with a 95% range.

| Product | Region | Price, next 4 weeks | Spread, next 4 weeks | Spread at the same time |
|---|---|---:|---:|---:|
| Gasoline | United States | −0.23 (−0.35 to −0.13) | −0.14 (−0.22 to −0.05) | 0.43 (0.26 to 0.60) |
| Gasoline | East Coast (PADD 1) | −0.17 (−0.28 to −0.04) | −0.09 (−0.16 to 0.00) | 0.25 (0.10 to 0.43) |
| Gasoline | Midwest (PADD 2) | −0.20 (−0.30 to −0.10) | −0.12 (−0.20 to −0.04) | 0.33 (0.18 to 0.48) |
| Gasoline | Gulf Coast (PADD 3) | −0.16 (−0.26 to −0.07) | −0.09 (−0.17 to 0.00) | 0.16 (−0.01 to 0.33) |
| Gasoline | Rocky Mountain (PADD 4) | −0.12 (−0.23 to −0.03) | −0.13 (−0.22 to −0.04) | 0.17 (0.03 to 0.34) |
| Gasoline | West Coast (PADD 5) | −0.22 (−0.33 to −0.13) | −0.18 (−0.28 to −0.09) | 0.36 (0.23 to 0.47) |
| Distillate | United States | −0.16 (−0.28 to 0.00) | −0.12 (−0.22 to 0.01) | 0.52 (0.34 to 0.71) |
| Distillate | East Coast (PADD 1) | −0.09 (−0.22 to 0.05) | 0.01 (−0.09 to 0.08) | 0.32 (0.12 to 0.50) |
| Distillate | Midwest (PADD 2) | −0.11 (−0.23 to 0.04) | −0.17 (−0.26 to −0.06) | 0.28 (0.08 to 0.48) |
| Distillate | Gulf Coast (PADD 3) | −0.14 (−0.28 to −0.01) | −0.05 (−0.16 to 0.06) | 0.29 (0.12 to 0.48) |
| Distillate | Rocky Mountain (PADD 4) | 0.00 (−0.08 to 0.12) | −0.02 (−0.11 to 0.08) | 0.07 (−0.13 to 0.22) |
| Distillate | West Coast (PADD 5) | −0.16 (−0.28 to −0.05) | −0.18 (−0.26 to −0.10) | 0.26 (0.17 to 0.38) |
| Jet fuel | United States | −0.10 (−0.22 to 0.01) | −0.09 (−0.18 to 0.01) | 0.09 (−0.09 to 0.29) |
| Jet fuel | East Coast (PADD 1) | 0.02 (−0.08 to 0.12) | 0.02 (−0.07 to 0.11) | 0.06 (−0.06 to 0.22) |
| Jet fuel | Midwest (PADD 2) | −0.13 (−0.23 to −0.01) | −0.13 (−0.22 to −0.01) | −0.09 (−0.25 to 0.07) |
| Jet fuel | Gulf Coast (PADD 3) | −0.08 (−0.19 to 0.01) | −0.06 (−0.14 to 0.01) | 0.21 (0.04 to 0.41) |
| Jet fuel | Rocky Mountain (PADD 4) | −0.06 (−0.15 to 0.08) | −0.01 (−0.10 to 0.11) | −0.04 (−0.18 to 0.07) |
| Jet fuel | West Coast (PADD 5) | −0.11 (−0.21 to 0.01) | −0.07 (−0.15 to 0.03) | −0.12 (−0.24 to 0.04) |
| Crude | United States | −0.10 (−0.22 to 0.04) | 0.01 (−0.09 to 0.10) | −0.16 (−0.40 to 0.10) |
| Crude | East Coast (PADD 1) | 0.00 (−0.11 to 0.11) | 0.01 (−0.09 to 0.09) | −0.36 (−0.53 to −0.17) |
| Crude | Midwest (PADD 2) | −0.08 (−0.20 to 0.02) | −0.04 (−0.12 to 0.05) | −0.01 (−0.30 to 0.25) |
| Crude | Gulf Coast (PADD 3) | −0.07 (−0.18 to 0.08) | −0.01 (−0.10 to 0.07) | −0.45 (−0.59 to −0.25) |
| Crude | Rocky Mountain (PADD 4) | −0.10 (−0.24 to 0.03) | −0.04 (−0.13 to 0.05) | −0.25 (−0.40 to −0.06) |
| Crude | West Coast (PADD 5) | −0.02 (−0.11 to 0.10) | 0.00 (−0.09 to 0.09) | −0.05 (−0.20 to 0.16) |

### Automated tests of the test design

Run them with `./test.ps1 -Only backend`. Some use made-up data. The others check samples of the real data or of the trained models, and are skipped without them.

| What it checks | Test in `backend/tests/` |
|---|---|
| The inputs of a past forecast equal those built from public data alone | `test_forecasting_features.py::test_features_match_those_built_from_public_data_alone` |
| A week whose outcome was already public is not tested | `test_forecasting_features.py::test_outcome_is_blank_when_it_was_already_public` |
| The weather normal uses earlier years only | `test_forecasting_features.py::test_weather_normals_use_earlier_years_only` |
| The weather normal follows a change at the source only as far as it could be known | `test_weather.py::test_the_normal_of_the_time_uses_nothing_that_came_out_later` |
| Each yearly fit learns only from published outcomes | `test_forecasting_validation.py::test_each_refit_trains_only_on_published_outcomes` |
| A range uses only errors that were already known | `test_forecasting_validation.py::test_bands_use_only_errors_that_were_already_known` |
| The significance test separates skill from luck in made-up data | `test_forecasting_validation.py::test_diebold_mariano_separates_skill_from_luck` |
| The correction for many comparisons gives the results of its authors' own example | `test_forecasting_validation.py::test_a_long_table_of_tests_is_corrected_for_luck` |
| The monthly balance uses only what was public | `test_forecasting_forward.py::test_forecast_uses_only_what_was_public` |
| Monthly balance: a rule takes over closing stocks only in the later months, and only where it won there | `test_forecasting_forward.py::test_a_rule_takes_over_closing_stocks_only_where_it_won_the_later_months` |
| Nowcast: its inputs equal those built from public data alone | `test_nowcast.py::test_inputs_match_those_built_from_public_data_alone` |
| Nowcast: a range uses only misses that were already known | `test_nowcast.py::test_a_band_uses_only_misses_that_were_known` |
| Nowcast: the choice between models and simple rule follows from 2015 to 2021 alone | `test_nowcast.py::test_the_method_was_chosen_on_2015_to_2021_alone` |
| Nowcast: new models leave an estimate that is already in the ledger alone | `test_nowcast.py::test_new_models_start_with_the_report_after_the_one_in_the_ledger` |
| Fair value: inputs hold only what was public at the report | `test_fairvalue.py::test_inputs_are_only_what_was_public_when_the_report_came_out` |
| Fair value: an estimate cannot see the four empty weeks or the future | `test_fairvalue.py::test_an_estimate_cannot_see_the_gap_or_the_future` |
| Fair value: a range uses only errors that were already known | `test_fairvalue.py::test_a_range_uses_published_errors_only` |
| Fair value: a range learns only from misses that were already known | `test_fairvalue.py::test_a_range_learns_only_from_published_results` |
| Fair value: every kind of range is rated on the same weeks | `test_fairvalue.py::test_every_kind_of_range_is_rated_on_the_same_weeks` |
| Regimes: a week is judged by a model that had not seen it | `test_regimes.py::test_weeks_are_judged_by_a_model_that_had_not_seen_them` |
| Regimes: a probability never uses a later week | `test_regimes.py::test_a_probability_never_uses_a_later_week` |
| Regimes: a market with an equally good second answer is not called stable | `test_regimes.py::test_regimes_that_have_a_rival_are_not_called_stable` |
| Tightness: the readings beside the score use only what was public | `test_tightness_context.py::test_a_reading_uses_only_what_was_public_that_week` |
| Analogs: a match never depends on later weeks | `test_analogs.py::test_a_match_never_depends_on_later_weeks` |
| Analogs: the weather of a week knows no later year | `test_analogs.py::test_the_weather_of_a_week_knows_no_later_year` |
| Unusual combinations: past scores stay the same when training adds a year | `test_anomalies.py::test_past_scores_and_reasons_stay_the_same_when_training_adds_a_year` |
| Ledger: estimates made before and after a report never share an accuracy figure | `test_ledger.py::test_accuracy_never_mixes_the_two_kinds` |
