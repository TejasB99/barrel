# Events that moved US physical oil markets, 2005 to 2026

Researched on 29 December 2026. This note explains `data/reference/events.json` and `data/reference/refinery_events.json`.

| File | Events | Facts | Sources |
|---|---|---|---|
| `events.json` | 42 market events | 313 | 166 |
| `refinery_events.json` | 107 refinery events | 440 | 185 |

The two files share 15 sources, so there are 336 different sources in all. Every fact has a date and a source that we opened on 29 December 2026. Neither file holds an assumption. A second person checked all 149 events against their sources on the same day and corrected 58 of them.

**Sign of a loss.** A lost volume is a positive number, for example "Crude capacity lost: 435 kb/d". Only a fact that starts with "Change in", or that compares with an average, carries a plus or minus sign.

We kept 42 market events. The list is that long because 2025 and 2026 were unusually busy.

## The best case studies

These events show best in weekly data. The weekly figures are from our own curated EIA series, release v20261229T191651Z. Stocks are in million barrels. Runs and trade are in thousand barrels a day (kb/d).

| Event | What the weekly data show | Why it works |
|---|---|---|
| **Hurricane Harvey, 2017** | Gulf utilization 96.0% (25 Aug), 63.4%, 60.7% (8 Sep), 90.2% (20 Oct). US commercial crude 457.8 to 472.8 in three weeks. East Coast gasoline 62.7 to 53.4. Crude exports 902 to 153 kb/d in one week, then 1,984 by 29 Sep. | The largest one-week fall in US runs since the series began in 1990. Every link moves in the order you expect. Texas Gulf utilization averaged 58% in September while the Louisiana Gulf ran at 99%, so the data hold their own comparison. |
| **February 2021 freeze** | Gulf utilization 86.5% (12 Feb), 62.8%, 40.9% (26 Feb), 86.3% (9 Apr). US runs 15,286 to 10,300 kb/d in two weeks. Commercial crude 461.8 to 502.7 by 19 Mar. Gulf gasoline 90.1 to 76.2 and distillate 56.3 to 47.7 by 5 Mar. | The largest two-week fall in US runs since 1990, and the largest one-week fall in Gulf gasoline stocks (11.0). Crude stocks rise while product stocks fall. The hit is again in Texas, not Louisiana (50% against 86% in February). |
| **2022 distillate shortage** | East Coast stocks 41.9 (7 Jan), 21.0 (27 May), 34.3 (6 Jan 2023). US days of supply 33.7 to 25.4 (14 Oct). Exports up to 1,758 kb/d (16 Sep). Retail diesel $3.61 to $5.81 a gallon (20 Jun). | A slow squeeze, not a one-week jump, so it tests a different skill. EIA names several causes in detail. |
| **Colonial Line 1 leak, 2016** | In one week Lower Atlantic gasoline fell from 27.8 to 21.8 and Gulf Coast gasoline rose from 78.9 to 83.7. The Lower Atlantic was back at 27.2 by 14 Oct. | The cleanest cause and effect we have: one pipe, two ends, opposite moves in the same week. EIA itself ties both moves to the outage. |
| **Hurricane Ida, 2021** | US crude output 11,500 to 10,000 kb/d in one week, back at 11,400 by 8 Oct. Gulf utilization 92.4% to 72.9% (10 Sep). | The mirror image of Harvey. The Louisiana Gulf fell to 69% in September while the Texas Gulf held 92%. It hit offshore output much harder than Harvey did. |
| **Iran war and Hormuz, 2026** | Commercial crude rose from 439.3 (27 Feb) to 465.7 (17 Apr), then fell to 404.5 (24 Jul). Crude exports reached 6,438 kb/d (24 Apr). East Coast distillate fell to 19.3 (28 Aug), the lowest since 1990. Retail diesel reached $6.53 (21 Sep). | The case that matters most today, with the most official sources. The conflict has not ended and several causes overlap, so present it as a live file and not as a finished story. |

We suggest Harvey, the 2021 freeze and the 2022 shortage as the three polished studies. Add the Colonial leak if there is room for a fourth. It is the easiest one to explain.

Good second choices are Katrina and Rita, Ike, Laura, the Colonial ransomware shutdown and the 2020 demand collapse. For storms before June 2010 use refinery inputs, because weekly utilization by region starts then.

## Events that weekly data show poorly

Use these to teach caution, or as control cases.

* **Beryl, 2024.** Gulf utilization went from 97.0% to 92.7%. Stocks hardly changed. A hurricane on the Texas coast can matter little.
* **Milton, 2024.** Lower Atlantic gasoline stocks were 24.4, 24.1 and 24.5 in three weeks. Stations ran dry, but the regional total did not show it.
* **Sandy, 2012.** Central Atlantic gasoline stocks moved only from 23.2 to 22.2. Fuel was there, but terminals could not ship it.
* **Abqaiq, 2019, and the war of June 2025.** Only prices moved.
* **Negative WTI, 2020.** Weekly averages hide it. Use the daily futures series, which end in April 2024.
* **IMO 2020 and the end of the export ban.** These are lasting rule changes. Other events hide their effect.
* **Philadelphia, 2019.** EIA kept the closed plant in East Coast capacity until May 2020. For ten months utilization shows a low rate, not lost capacity. Use crude inputs.

## One-page timeline

| Start | Event | What happened |
|---|---|---|
| 2005-08-29 | Hurricane Katrina | Shut 11 refineries (2.5 million b/d), offshore output, and the Colonial and Plantation pipelines. |
| 2005-09-24 | Hurricane Rita | Shut 16 more refineries. More than 2 million b/d was still down two weeks later. |
| 2008-09-01 | Hurricane Gustav | Shut 14 refineries and all offshore output for about ten days. |
| 2008-09-13 | Hurricane Ike | Shut nearly 4 million b/d of Texas refining. Gasoline ran short in the Southeast. |
| 2011-06-23 | Strategic Petroleum Reserve release for the Libya disruption | Joint release of 60 million barrels for lost Libyan oil. The US sold 30.64 million. |
| 2012-08-29 | Hurricane Isaac | Short loss of 1.3 million b/d offshore and 0.9 million b/d of refining. |
| 2012-10-29 | Hurricane Sandy | Flooded New York Harbor terminals. Many filling stations ran dry. |
| 2014-01-03 | Polar vortex winter of 2013 to 2014 | Northeast distillate stocks fell 7 million barrels in four weeks. |
| 2015-12-18 | End of the US crude oil export ban | The US allowed crude oil exports again. |
| 2016-09-09 | Colonial Pipeline Line 1 leak | Main gasoline line down for 12 days. Stock moves at both ends were records at the time. |
| 2016-10-31 | Colonial Pipeline Line 1 explosion | Same line down for about six days. Retail prices hardly moved. |
| 2017-08-26 | Hurricane Harvey | Ten refineries (2.9 million b/d) shut. Gulf runs fell by a third in one week. |
| 2019-06-21 | Philadelphia Energy Solutions refinery explosion and closure | The largest East Coast refinery (335,000 b/d) burned and closed. |
| 2019-09-14 | Attack on Saudi Arabia's Abqaiq plant | 5.7 million b/d of Saudi output shut in. Brent's largest one-day rise in a decade. |
| 2020-01-01 | IMO 2020 sulfur limit for ship fuel | Sulfur limit for ship fuel cut from 3.5% to 0.5%. |
| 2020-03-13 | Pandemic collapse in fuel demand | US oil use fell to its lowest level in decades. |
| 2020-04-20 | WTI futures trade below zero | Front-month WTI traded far below zero for a day. |
| 2020-08-27 | Hurricane Laura | 84% of offshore output shut. Lake Charles refineries were down for weeks. |
| 2020-10-09 | Hurricane Delta | 91% of offshore output still shut two days after landfall. |
| 2021-02-15 | February 2021 freeze (Winter Storm Uri) | US refinery runs fell to their lowest since 1982. |
| 2021-05-07 | Colonial Pipeline ransomware shutdown | Whole Colonial system stopped for five days. Gulf Coast gasoline stocks had their largest one-week rise since 1990. |
| 2021-08-29 | Hurricane Ida | 96% of offshore output shut. The Alliance refinery never refined again. |
| 2022-01-01 | 2022 distillate shortage | East Coast stocks were 47% below their five-year average in May. |
| 2022-02-24 | Russia's full-scale invasion of Ukraine | Crude prices jumped. The US banned Russian oil on 8 March. |
| 2022-03-01 | Strategic Petroleum Reserve release of 180 million barrels | 180 million barrels released during the year. |
| 2022-12-21 | Winter Storm Elliott | Gulf utilization fell from 94% to 78% in one week. Colorado's only refinery shut for months. |
| 2023-11-19 | Attacks on ships in the Red Sea | Tankers went around Africa. The effect on US stocks was small. |
| 2024-05-01 | Trans Mountain pipeline expansion opens | 590,000 b/d of new pipeline capacity from Alberta to the Pacific. |
| 2024-07-08 | Hurricane Beryl | Short port closures and power cuts. Little lasting effect. |
| 2024-10-10 | Hurricane Milton | Florida stations ran dry. Stocks and prices hardly moved. |
| 2025-04-02 | Tariff shock and faster OPEC+ supply | Tariff news and faster OPEC+ supply. Crude prices fell. |
| 2025-06-13 | Israel-Iran war of June 2025 | Crude prices rose for some days, then fell back within two weeks. |
| 2025-10-16 | Two California refineries close (Los Angeles and Benicia) | California lost about 17% of its refining capacity. |
| 2025-10-22 | US sanctions on Rosneft and Lukoil | Sanctions on Rosneft and Lukoil. Diesel margins rose while crude fell. |
| 2026-01-03 | Venezuelan crude oil returns to the Gulf Coast | Imports of Venezuelan crude rose from 200,000 b/d in January to 701,000 b/d in July. |
| 2026-01-24 | Winter Storm Fern | East Coast distillate stocks fell by a quarter in four weeks. |
| 2026-02-28 | Iran war and closure of the Strait of Hormuz | The Strait of Hormuz closed. Crude prices jumped and US exports hit a record. The conflict has not ended. |
| 2026-03-11 | Strategic Petroleum Reserve release of 172 million barrels | 172 million barrels loaned. More than 216 million must come back from early 2027. |
| 2026-03-17 | Jones Act waiver for oil and fuel | Foreign ships may carry fuel between US ports, now until 14 February 2027. |
| 2026-09-09 | Attacks on Saudi Arabia's East-West pipeline | The Saudi pipeline that bypasses Hormuz was shut for days. Crude prices jumped. |
| 2026-10-09 | United States allows imports of Russian diesel | US imports of Russian diesel allowed until 7 April 2027. No effect in the data yet. |
| 2026-10-10 | Hurricane Isaias | 72% of offshore output shut at the peak, near 10% five days later. |

By category: 13 hurricane, 9 policy, 6 geopolitical, 4 winter storm, 4 pipeline, 2 refinery, 2 demand, 2 logistics.

## Why crude prices swung in December 2026

This note gives no spot or futures price, because those belong to Refinitiv and CME Group. EIA shows the [daily spot prices](https://www.eia.gov/dnav/pet/pet_pri_spt_s1_d.htm).

* The Strait of Hormuz was still restricted. EIA put lost Middle East output at 3.2 million b/d in November 2026. Its December outlook says that attacks and limited flows pushed prices up again early in the month.
* WTI then fell for two weeks. On 15 December futures hit a four-month low, on worries about surplus supply, weaker demand and a strong dollar (Oil & Gas Journal).
* By 22 December it had made up most of the fall, after at least eight tankers were struck within 24 hours (Oil & Gas Journal, citing maritime security sources).

## Refinery events

By type: 51 fire, 14 outage, 13 planned maintenance, 10 closure, 10 sale, 7 conversion, 2 restart.

These plants closed or stopped refining crude oil since 2019. The list matches EIA's table of permanent closures. Capacity is EIA's figure in thousand barrels per calendar day.

| Last month of refining | Plant | Capacity | What it is now |
|---|---|---|---|
| 2018-02 | Somerset, Kentucky | 5.5 | Closed |
| 2019-08 | Philadelphia Energy Solutions, Pennsylvania | 335.0 | Closed |
| 2020-04 | Gallup, New Mexico | 27.0 | Closed |
| 2020-04 | Marathon Martinez, California | 161.0 | Renewable fuels plant |
| 2020-05 | Dickinson, North Dakota | 19.0 | Renewable fuels plant |
| 2020-08 | Cheyenne, Wyoming | 48.0 | Renewable fuels plant |
| 2020-12 | Shell Convent, Louisiana | 211.1 | Closed |
| 2021-04 | California Asphalt, Santa Maria | 9.5 | Closed |
| 2021-05 | Limetree Bay, US Virgin Islands | 176.4 | Closed |
| 2021-08 | Phillips 66 Alliance, Louisiana | 255.6 | Closed |
| 2024-03 | Phillips 66 Rodeo, California | 58.2 | Renewable fuels plant |
| 2025-03 | LyondellBasell Houston, Texas | 263.8 | Closed |
| 2025-10 | Phillips 66 Los Angeles, California | 138.7 | Closed |
| 2026-03 | Valero Benicia, California | 145.0 | Closed |

Without the Virgin Islands plant this adds up to 1,677 kb/d (our arithmetic). Somerset last ran in February 2018, but EIA dates its closure to December 2019. Bakersfield is a separate case: it became a renewable fuels plant but had not refined crude oil since 2008. Valero bought the Houston site on 4 December 2026 and plans to restart 165 kb/d there by the end of 2027.

**Fires and outages are not a complete list.** One is in the file if at least one of these is true:

* The company, an agency or a named monitoring firm said that units stopped or output fell.
* The company or an agency confirmed a fire, and nobody ruled out an effect on output. We left out small fires in side equipment, such as wastewater plants and generators.
* The US Chemical Safety Board reports a fire in which a worker died or was seriously hurt, or with damage of $1 million or more. We read its four volumes of short reports, which cover April 2020 to February 2025, and its full reports on the largest accidents since 2005.

We checked 2025 against a [list by Reuters](https://srnnews.com/factbox-us-refinery-fire-incidents-so-far-in-2025/) and searched 2026 month by month. Earlier years are less complete. Many entries state no lost output, because no public source gives it. They tell you that something happened, not that the market moved.

The costliest accidents in the safety board's reports are Martinez 2025 ($924 million), Galveston Bay 2023 ($829 million), Philadelphia 2019 ($750 million) and Toledo 2022 ($597 million).

## How to use the files

**Dates.** Hurricane dates are in UTC. `end` is null if the source gives no end or the event has not ended.

**First public date.** `first_public` is the first date that a cited source shows the event was public. For hurricanes it is the first watch for the affected US coast. The market may have known earlier, so treat it as the latest possible date. 19 refinery events have none. For most of them our only source is a safety board report that came out years later.

**Date precision.** `date_precision` says how exact a refinery date is: day, week, month, quarter, year or by. A month, quarter or year is stored as its last day. "By" means on or before.

**Blind replay.** Before the reveal, follow these rules:

1. Show an event only from its `first_public` date. If that date is null, hide the event.
2. Show a fact only if both its own date and the `published` date of its source have passed. If `published` is null, hide the fact.
3. Hide `end`, `summary`, `causal_evidence` and `caveats`. They use hindsight.
4. Hide `name` too, because some names give away the result. Show the category, the region and the storm name instead.

These rules are strict, because many sources came out weeks or months later. In `events.json`, 51 of 313 facts are visible seven days after `first_public` and 112 after 30 days. 11 of the 42 events still show no fact after 30 days. For those, a replay can show only the kind of event and the region.

**Status date.** `status_as_of` is the date of the newest source about the event. EIA's capacity table does not count, because it says nothing about the event.

**Current status.** `current_status` is filled only when a source dated in the last 45 days states the condition of the plant. 6 entries have it. Expire it 45 days after the `published` date of `current_status_source_id`, and then show "unknown".

**Products and regions.** These are our own tags. They help with filters. They are not claims by the source. The Virgin Islands plant has no region, because it lies outside PADDs 1 to 5.

**Capacity.** For a sale, `capacity_affected_kbd` is the size of the plant sold, not lost capacity. EIA gives capacity per calendar day and per stream day. Company and press figures are often the higher stream-day number. For example, Whiting is 435,000 or 440,000 b/d and Deer Park is 312,500 or 340,000 b/d.

**Benicia.** EIA's list of 1 January 2026 still shows Benicia as operating, so our refinery directory does too. Use `benicia-closure-2026` to mark it closed.

## Where sources disagree

| Topic | Figures | What we did |
|---|---|---|
| Benicia closure | EIA says March 2026. Valero says fuel units stopped in the first quarter and all units were idle in April. | Used March and explained both |
| Benicia size | 145,000 b/d of crude (EIA), 170,000 b/d of total throughput (Valero) | Used 145,000 |
| Los Angeles closure | 16 October 2025 (state record), October (EIA closure table), November (EIA West Coast report) | Used 16 October |
| Houston closure | February 2025 (EIA table), March 2025 (EIA article) | Used March and kept both facts |
| Rodeo size | 58,200 b/d when it stopped (EIA). 120,200 b/d with Santa Maria before the change (California Energy Commission). | Used 58,200 |
| Hormuz closure | 2 March 2026 (EIA article), in practice from 28 February (other EIA text) | Kept both |
| Harvey reserve loans | 5.3 million barrels authorized, 5.2 million delivered (Department of Energy) | Used 5.2 |
| 2025 refinery sales | EIA says none. Phillips 66 bought the other half of Wood River and Borger that year. | Kept the sale, with a note |

## Too new to record

Trade press reports of the last week of December 2026 are not in the files. Their sites do not allow automated readers, so we could not check them. Our weekly series for the Strategic Petroleum Reserve stops at 259.4 million barrels on 18 December. That is already the lowest value since the series began in August 1982.

## Checked and left out

* **Details that come only from unnamed people:** unit stops at Citgo Lemont (November 2026) and at Gulf Coast plants (October 2026), fires at TotalEnergies Port Arthur (March 2024), Galveston Bay (June 2025), Bayway (August 2025) and Whiting (October 2025), the Torrance coker fire (December 2025), and named units at Valero Port Arthur, Trainer and El Segundo.
* **No stated effect on output:** small fires at Pascagoula, Lake Charles, Los Angeles and Martinez in 2025, at Bayway in January 2024, and at the Galveston Bay power plant in June 2026.
* **Smaller effect on US oil supply, or mixed with a larger event:** hurricanes Helene, Francine, Nate and Irma, and the Panama Canal drought.
* **Outside the kinds of event in the files:** ExxonMobil's Beaumont expansion of 2023, which [added 240,000 b/d](https://www.eia.gov/todayinenergy/detail.php?id=62363). Also the [lockout of about 800 workers](https://www.fox32chicago.com/news/bp-whiting-refinery-lockout-reaches-day-221-workers-struggle-make-ends-meet) at BP Whiting, which began in March 2026 and had not ended on 26 October. We found no stated loss of output.
* **Plans and rumours:** a restart at Shell Convent, and the sale of Citgo's parent company.

## Gaps

* These sites block automated readers, so we did not use them: SEC, PHMSA, IEA, Business Wire, GlobeNewswire, BP, Chevron, and several investor pages. We read some company releases and Reuters reports through public reposts. Texas emission reports are closed by robots.txt.
* The hurricane center has not yet published its final report on Isaias.
* No source gives the exact day of the first attack on the East-West pipeline. We use 9 September 2026.
* We found no official total for refining capacity lost to Winter Storm Elliott.
* We found no restart date for El Segundo, Port Arthur's diesel hydrotreater, Whiting in 2022, and most other fires.
* Most plants have no source dated in the last 45 days that states their condition. Their status is unknown, not "operating".
* The Citgo Corpus Christi entry of 28 December 2026 rests on one trade press headline. Check it again before use.
* The return dates of most fires and of the Tuscaloosa coker have no open source. Their end dates are empty, or a note says what is missing.
* 19 refinery events have no first public date. A replay without hindsight hides them.
