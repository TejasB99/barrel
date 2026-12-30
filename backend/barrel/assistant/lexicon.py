"""The words the assistant knows, and what each one means.

Each table maps an identifier to the phrases people use for it, separated by commas. Phrases are
written in lower case and in the singular. ``VOCABULARY`` turns the tables round: a phrase gives
one or more ``(slot, value)`` meanings. When phrases overlap, the longest wins, so "heating oil"
is read before "oil".
"""

from __future__ import annotations

from typing import Literal

from ..core.taxonomy import PADDS, REGIONS, STATE_TO_PADD, STATE_TO_SUBPADD

# ---------------------------------------------------------------------------
# Products, places and measures
# ---------------------------------------------------------------------------
PRODUCT_WORDS = {
    "GASOLINE": "gasoline, gas, mogas, petrol, gaso, motor gasoline, total gasoline, total motor gasoline, motor fuel",
    "DISTILLATE": "distillate, distillate fuel oil, distillate fuel, middle distillate, dist, heating oil, no 2 oil, no 2 fuel oil, no 2 heating oil, gasoil, gas oil",
    "ULSD": "ulsd, diesel, diesel fuel, ultra low sulfur diesel, ultra low sulphur diesel, road diesel, on road diesel",
    "JET": "jet, jet fuel, kero, kerosene, jet kero, aviation fuel, kerosene type jet fuel, jet a",
    "CRUDE": "crude, crude oil, oil, commercial crude, commercial crude oil",
    "RESID": "resid, residual, residual fuel oil, residual fuel, fuel oil, heavy fuel oil, no 6 oil, no 6 fuel oil, hfo, bunker fuel, bunker",
    "GASOLINE_FIN": "finished gasoline, finished motor gasoline",
    "GASOLINE_BC": "blending component, gasoline blending component, blendstock, gasoline blendstock",
    "RBOB": "rbob, reformulated blendstock",
    "CBOB": "cbob, conventional blendstock",
    "GASOLINE_RFG": "reformulated gasoline, rfg, reformulated",
    "GASOLINE_CONV": "conventional gasoline",
    "DIST_LS": "low sulfur distillate, low sulphur distillate, low sulfur diesel",
    "DIST_HS": "high sulfur distillate, high sulphur distillate, high sulfur heating oil, high sulfur diesel",
    "ETHANOL": "ethanol, fuel ethanol, etoh",
    "RENEWABLE_DIESEL": "renewable diesel, hvo",
    "BIODIESEL": "biodiesel, bio diesel",
    "OTHER_BIOFUELS": "other biofuel, biofuel, sustainable aviation fuel, saf",
    "TOTAL": "total petroleum, petroleum, petroleum product, total product, all petroleum",
}
#: A price exists for this product and nothing else does.
PRICE_ONLY_WORDS = {"PROPANE": "propane, mont belvieu, lpg"}

REGION_WORDS = {
    "US": "we, our, do we, are we, have we, did we, will we, us, usa, united states, u s, america, american, national, nationally, nationwide, nation, whole country, lower 48",
    "P1": "padd1, east coast, east cost, eastcoast, e coast, ecoast, eastern seaboard, atlantic coast, atlantic seaboard, usec, usac, eastern us",
    "P1A": "padd1a, new england",
    "P1B": "padd1b, central atlantic, mid atlantic, midatlantic",
    "P1C": "padd1c, lower atlantic, south atlantic, southeast, south east",
    "P2": "padd2, midwest, mid west, midcontinent, mid continent, midcon, mid con, group 3, great lakes",
    "P3": "padd3, gulf coast, gulf cost, gulfcoast, g coast, gcoast, us gulf, gulf, usgc, gulf of mexico",
    "P4": "padd4, rocky mountain, rocky mountains, rockies, rocky, mountain west",
    "P5": "padd5, west coast, west cost, westcoast, w coast, wcoast, pacific coast, uswc, pacific northwest, pnw, socal, norcal, southern california, northern california",
}
#: "Do we" means the country, unless the question names a place as well.
WE = frozenset({"we", "our", "do we", "are we", "have we", "did we", "will we"})
#: Places that sit inside a region EIA reports. The note says how BARREL read them.
PLACE_WORDS = {
    "northeast, north east": ("P1", "EIA has no single Northeast region. This uses the East Coast (PADD 1). New England and the Central Atlantic are reported on their own."),
    "boston": ("P1A", ""), "philadelphia": ("P1B", ""), "new york city": ("P1B", ""), "atlanta": ("P1C", ""), "miami": ("P1C", ""),
    "chicago": ("P2", ""), "houston": ("P3", ""), "texas gulf": ("P3", ""), "corpus christi": ("P3", ""), "port arthur": ("P3", ""), "beaumont": ("P3", ""),
    "new orleans": ("P3", ""), "denver": ("P4", ""), "los angeles": ("P5", ""), "san francisco": ("P5", ""), "seattle": ("P5", ""),
}
HARBOR_WORDS = "new york harbor, ny harbor, nyh, nyharbor, new york harbour, the harbor, harbor"
CUSHING_WORDS = "cushing"
STATE_WORDS = {
    "AL": "alabama", "AK": "alaska", "AZ": "arizona", "AR": "arkansas", "CA": "california", "CO": "colorado", "CT": "connecticut", "DE": "delaware",
    "DC": "district of columbia, washington dc", "FL": "florida", "GA": "georgia", "HI": "hawaii", "ID": "idaho", "IL": "illinois", "IN": "indiana", "IA": "iowa", "KS": "kansas",
    "KY": "kentucky", "LA": "louisiana", "ME": "maine", "MD": "maryland", "MA": "massachusetts", "MI": "michigan", "MN": "minnesota", "MS": "mississippi",
    "MO": "missouri", "MT": "montana", "NE": "nebraska", "NV": "nevada", "NH": "new hampshire", "NJ": "new jersey", "NM": "new mexico", "NY": "new york",
    "NC": "north carolina", "ND": "north dakota", "OH": "ohio", "OK": "oklahoma", "OR": "oregon", "PA": "pennsylvania", "RI": "rhode island",
    "SC": "south carolina", "SD": "south dakota", "TN": "tennessee", "TX": "texas", "UT": "utah", "VT": "vermont", "VA": "virginia", "WA": "washington, washington state",
    "WV": "west virginia", "WI": "wisconsin", "WY": "wyoming",
}

#: What a line of a balance is called in a question.
MEASURE_WORDS = {
    "stocks": "stock, stk, inv, stored, stockpile, inventory, storage, tank, barrel in storage, stock level, inventory level, crude in storage",
    "production": "production, prod, output, produce, produced, producing, refinery production, refinery output, net production, make, made, making",
    "demand": "demand, consumption, consume, product supplied, implied demand, usage, burn, offtake, use of, use, used, using",
    "imports": "import, imported, importing, importer, foreign supply",
    "exports": "export, exported, exporting, exporter",
    "net_receipts": "receipt, domestic receipt, net receipt, net domestic receipt, inter padd receipt, interpadd receipt, inter regional receipt, domestic supply, transfer",
    "receipts": "gross receipt, gross domestic receipt",
    "shipments": "shipment, domestic shipment, gross shipment, shipped",
    "runs": "crude run, run, ran, throughput, refinery input, crude input, refinery run, refinery throughput, intake, refinery intake",
    "utilization": "utilization, utilisation, refinery utilization, refinery utilisation, run rate, operating rate, op rate, run harder, running harder, spare capacity, spare refining capacity, spare refinery capacity, unused capacity, idle capacity, run hard, running hard, ran hard, how hard, run flat out, running flat out, "
                   "run hardest, runs hardest, running hardest, ran hardest, run the hardest, runs the hardest, running the hardest, ran the hardest, hardest running, run least hard, ran least hard, running least hard",
    "capacity": "refining capacity, refinery capacity, distillation capacity, operable capacity, capacity",
    "days_supply": "day of supply, day supply, day of cover, day cover, forward cover, cover, in day, and in day",
    "yield": "yield, refinery yield",
    "supply": "total supply, supply",
    "spr": "spr, strategic petroleum reserve, strategic reserve",
    "retail": "retail, retail price, pump, pump price, price at the pump, at the pump, gas station, gas station price, filling station",
}
#: One phrase that names a measure and a product together.
PAIRED_WORDS = {
    "total product supplied, total petroleum demand, total oil demand, total demand": ("demand", "TOTAL"),
    "run hardest, running hardest": ("utilization", "CRUDE"),
    "run the most crude, run most crude, run the least crude, who run the most crude, who run most crude": ("runs", "CRUDE"),
    "crude run, crude throughput, refinery run, refinery throughput, refinery intake, crude input": ("runs", "CRUDE"),
    "field production, crude production, oil production": ("field_production", "CRUDE"),
    "refinery utilization, refinery utilisation, utilization, utilisation, run rate, operating rate, op rate": ("utilization", "CRUDE"),
    "spr, strategic petroleum reserve, strategic reserve": ("spr", "CRUDE"),
    "ethanol blended into gasoline, ethanol is blended into gasoline, ethanol blended, ethanol is blended, ethanol blending, ethanol go into gasoline, ethanol go into, ethanol is in gasoline, ethanol in gasoline": ("ethanol_blended", "GASOLINE"),
    "refining capacity, refinery capacity, distillation capacity, operable capacity": ("capacity", "CRUDE"),
}

# ---------------------------------------------------------------------------
# What the question asks for
# ---------------------------------------------------------------------------
CUE_WORDS = {
    "why": "why, how come, what is driving, what drive, what drove, what is behind, driver, driving, reason, cause, caused, causing, explain, explanation, account for, main factor, key factor, biggest factor, important factor, factor behind",
    "part": "which part, what part, which subregion, what subregion",
    "abroad": "ara, asia, asian, world, worldwide, global, globally, africa, african",
    "which": "which part, what part, which subregion, what subregion, which, who, whose, where are, where is, what region, what market, what padd, what product",
    "rank": "who run the most crude, who run most crude, run the most crude, run most crude, run the least crude, hardest, run hardest, runs hardest, running hardest, ran hardest, run the hardest, runs the hardest, running the hardest, ran the hardest, hardest running, run least hard, ran least hard, running least hard, largest, biggest, greatest, highest, lowest, smallest, most, least, fewest, top, rank, ranking, ranked, worst, extreme, furthest, farthest, main, mainly, tightest, loosest",
    "how_many": "how many, number of, count of",
    "small": "lowest, smallest, least, fewest",
    "show": "where do i see, where can i see, where do i find, where can i find, map of, show, list, display, give me, tell me, look up",
    "chart": "chart, plot, graph, visualise, visualize, draw me, picture, trend, history, time series, evolution",
    "compare": "which is worse, which would be worse, what is worse, what would be worse, compare, compared, comparing, comparison, versus, vs, against, relative to, side by side, difference between, as opposed to, contrast, bigger than, larger than, smaller than, more than, less than",
    "whatif": "what happen if, what would happen, what will happen if, what if, what happen when, what happen to, suppose, assume, assuming, simulate, simulation, run a scenario, model a, "
              "impact of, effect of, stress test, consequence of, hypothetical, hypothetically, imagine, say that",
    "if": "if, were to",
    "would": "would, could",
    "full": "how full, spare capacity, spare space, room left, space left",
    "both_ways": "which way, which direction, in which direction, both way, in both direction, net flow",
    "turning_up": "peak, be highest",
    "turning": "bottom, bottom out, trough, peak, be lowest, be highest, hit bottom, turn around",
    "endure": "manage, cope, survive, get by, do without, hold out, make do",
    "similar": "similar, similarity, analog, analogue, analogous, resemble, resembling, resembled, comparable, precedent, look like, looked like, like now, like today, like this, "
               "seen this before, seen anything like, closest period, closest match, parallel",
    "change": "change, changed, changing, move, moved, moving, mover, shift, shifted, swing, swung",
    "seasonal": "seasonal, seasonally, season, normal, average, fiveyearaverage, fiveyearlow, fiveyearhigh, for the time of year, typical, usual, normally",
    "deviation": "deviation, deviate, deviating, seasonal anomaly, gap to normal, gap to the average, from normal, from average, from the average, versus normal, vs normal, relative to normal, "
                 "against normal, compared with normal, compared to normal, from fiveyearaverage, from the fiveyearaverage, versus fiveyearaverage, versus the fiveyearaverage, vs fiveyearaverage, "
                 "vs the fiveyearaverage, to fiveyearaverage, to the fiveyearaverage, against fiveyearaverage, against the fiveyearaverage, relative to the fiveyearaverage, below normal, above normal, "
                 "below fiveyearaverage, above fiveyearaverage, below the fiveyearaverage, above the fiveyearaverage, below average, above average",
    "depend": "lean on, leaning on, leaned on, count on, counting on, vulnerable, vulnerable to, most at risk, at risk from, depend, dependent, dependant, dependence, dependency, rely, relies, relied, relying, reliant, reliance, self sufficient, self sufficiency, exposed, exposure, "
              "supplied by, share of supply, supply come from, get its, get their, get it, source its, source their",
    "own_supply": "self sufficient, self sufficiency, own production, own supply, own refinery, own plant, own output",
    "replace": "replacement, replace, replaced, make up for, cover the gap, fill the gap, offset, backfill, plug the gap, extra supply, additional supply, cover the shortfall, make up the shortfall, "
               "cover the loss",
    "this_scenario": "this scenario, the scenario, my scenario, that scenario, this case, this shock, that case, the shock",
    "forecast": "forecast, forecasted, forecasting, this forecast, that forecast, forward balance, eia outlook, eia expect, eia forecast, eia predict, eia project, outlook of the eia, predict, predicted, prediction, projection, projected, expect, expected, outlook, going to be, will, next week, next month, coming week, ahead, heading, headed, "
                "nowcast, future level, expecting, expectation",
    "steo": "eia see, eia sees, steo, short term energy outlook, eia outlook, eia expect, eia forecast, eia predict, eia project, eia think, outlook of the eia, outlook from the eia",
    "accurate": "how good is that, how good is it, how good is this, how sure is that, accurate, accuracy, inaccurate, confident, confidence, how sure, how certain, how good, how well, how far off, how wrong, how close, how right, how often, reliable, reliably, reliability, trust, trusted, get it right, got it right, been right, been wrong, error, "
                "beat, beating, beaten, drift, drifted, calibrated, calibration, miss by, missed by, track record, hit rate, backtest, backtested, backtesting, back test, average miss, model still work, the model still work, your model still work, forecast error",
    "model": "your model, the model, barrel model, forecast model, forecasting model, model still work, the model still work, your model still work, track record, hit rate, backtest, backtested, backtesting, back test, average miss",
    "estimate": "estimate, last estimate, this estimate, that estimate, your estimate, barrel estimate",
    "checks": "data check, data quality, data problem, data issue, data error, data gap, data complete, data okay, data ok, data right, data correct, data reliable, data valid, missing data, problem with the data, problem in the data, "
              "issue with the data, issue in the data, error in the data, mistake in the data, wrong with the data, trust the data, trust your data, trust this data, trust the number, trust these number, trust your number, "
              "check the data, check pass, check passed, check fail, check failed, pass the check, passed the check, validation, validate, reconcile, reconciled, reconciliation, balance add up, balance close",
    "revised": "revise, revised, revising, revision, restate, restated, restatement, change its data, changed its data, changed the data, corrected its data",
    "near": "how close, close to, closer to, close are, nearing",
    "saved": "saved scenario, my saved scenario, scenario i saved, scenario i have saved, scenario that i saved, save this scenario, save the scenario",
    "watchlist": "watchlist, watch list, my watchlist, my watch list",
    "next_week": "next week, coming week, the week ahead, next report, coming report, next wpsr",
    "next_month": "next month, coming month, the month ahead",
    "nowcast": "nowcast, your estimate, barrel estimate, next report show, next report say, next eia report show, next eia report say, before the report, before the next report, next wpsr number",
    "next_out": "next report, next eia report, next weekly report, next wpsr, next stock report, next inventory report, next number, next data, next release, coming report, upcoming report, tomorrow report, "
                "report tomorrow, wednesday report, this week report",
    "when": "when, what time, what day, what date",
    "reach": "take to reach, take to get, take to bring, take to hit, take to push, take to drain, take to refill, would it take, does it take, how long until, how long before",
    "restore": "need, needed, require, keep, hold, maintain, stay above, stay at, get back to, back to, return to, restore, rebuild, refill, bring back, bring stock back, avoid, prevent",
    "how_long": "how long, how long until, how long before",
    "tight": "sign of stress, under stress, market stress, tight, tightness score, tightness index, short, short of, in short supply, tightness, tightest, tighter, tightening, loose, looser, loosest, oversupplied, undersupplied, well supplied, how well supplied, shortage, glut",
    "loose": "loose, looser, loosest, oversupplied, well supplied, how well supplied, glut",
    "regime": "regime, market state, phase",
    "difference": "difference between, differ from, different from",
    "alert": "anything interesting, anything going on, anything to worry about, alert, anomaly, unusual, unusually, abnormal, strange, odd, outlier, weird, stand out, standing out, out of line, warning, red flag, flag, signal, wrong with",
    "partner": "come from, country, origin, destination, supplier, buyer, customer, trading partner, by country, go to, going to, sent to, who buy, who take, who supply, where do, where does, foreign",
    "supplier": "who supply, supplier, main supplier, largest supplier, biggest supplier, send us, ship to us, sell us, sell to us, supply us, "
                "who send, who ship, who deliver, who provide, who feed",
    "goes_where": "go, goes, going, end up, ends up, leave, leaves, send out, sending out, sent out, ship out, shipping out, shipped out",
    "arrives": "receive, received, receiving, arrive, arrived, arriving, arrival, inflow, take in, taking in, bring in, bringing in, brought in, come in, coming in",
    "by_basin": "by basin, which basin, each basin, every basin, shale basin, producing basin, by producing area, which producing area, each producing area, every producing area, by oil field, which oil field, each oil field, largest oil field, shale oil",
    "by_mode": "pipeline, barge, tanker, vessel, marine, rail, colonial, colonial pipeline, waterborne, arrive by",
    "buyer": "country buy, country that buy, country take, country import, buy the most, importer of us, buyer of us, taker of us, who buy, who take, who purchase, buyer, customer, buying, go to, going to, sent to, destination",
    "flow": "flow, flowing, corridor, movement, pipeline, barge, tanker, vessel, marine, rail, colonial, colonial pipeline, waterborne, ship from, moved from, move from, travel, arrive by",
    "colonial": "colonial, colonial pipeline, colonial tariff, colonial pipeline tariff, tariff on colonial",
    "pipeline_tariff": "pipeline tariff, colonial tariff, colonial pipeline tariff, tariff on colonial, plantation tariff, plantation pipeline tariff, explorer tariff, explorer pipeline tariff, ferc rate, ferc tariff, filed tariff, tariff rate",
    "price": "price, pricing, spot, cost, trading at, settle, settled, settlement, cash price, worth, expensive, pricey",
    "spread": "spread, differential, diff, basis, premium, discount, over the gulf, over the usgc",
    "crack": "crack, crack spread, margin, 321, 532, 321 crack, 532 crack",
    "kinds": "type of refinery, kind of refinery, type of plant, kind of plant, type of refinery make the most money, kind of refinery make the most money, type of refinery earn, kind of refinery earn",
    "refining_margin": "kind of refinery make the most money, type of refinery earn, kind of refinery earn, refining profitable, profitable to refine, make money refining, refiner make money, refiner making money, refiner earn, type of refinery make the most money, profitable, profitability, make a profit, turn a profit, refining margin, refinery margin, cash margin, gross margin, refining economics, refinery economics, gross product worth, product worth, gpw, refinery earn, refinery make money, refining profit, refinery profit",
    "which_crude": "cheapest crude, best value crude, most profitable crude, cheapest barrel to run, which crude, what crude, best crude, crude slate, crude diet, which crude oil, what crude oil, which grade of crude, crude to run, crude should, which crude pays, what crude pays",
    "sensitive": "sensitive, sensitivity, price matters most, price matter most, which price matter, which price move, move the margin, moves the margin",
    "process_model": "refinery model, process model, yield model, refining model, model of a refinery, refinery process model",
    "volatile": "volatile, volatility, price volatility, realised volatility, realized volatility, price swing, choppy",
    "correlated": "correlation, correlated, correlate, move together, move in step, track each other",
    "break_even": "freight would kill, freight kill, freight would close, freight close, break even, breakeven, break even freight, breakeven freight, what freight, how much freight, freight make, maximum freight, highest freight, most freight",
    "arb": "arb, arbitrage, pull barrel, attract barrel, wide enough, do it pay to, doe it pay to, does it pay to, worth shipping, worth moving, worth sending, profitable to ship, economic to ship, make sense to ship",
    "fair": "fair value, rich, cheap, overvalued, undervalued, mispriced",
    "refiners": "refiner, which company, what company, refining company, company own the most, largest owner, biggest owner",
    "refinery": "refinery, refiner, which company, what company, refining company, company own the most, largest owner, biggest owner, refining, plant, refining site",
    "owner": "own, owned, owner, ownership, belong, belong to, who run, who operate, operated by, operator, parent company, bought, sold",
    "status": "running, operating, online, up and running, still open, still running, back up, restarted, idled, down now, offline now, currently down, currently offline, currently shut, shut now, status",
    "down_now": "any refinery down, any refinery shut, any refinery offline, any refinery out, refinery that are down, refinery currently down, current outage, refinery status, which refinery is down, which refinery are down, which refinery is offline, which refinery are offline, which refinery is shut, which refinery are shut, which refinery is out, which refinery are out, "
                "refinery outage today, refinery outage now, refinery outage right now, refinery news, outage news, refinery down right now, refinery down now, refinery offline now, refinery shut now, refinery are down, refinery are shut, refinery are offline",
    "around": "serve, served, serving, nearby, near, connect, connected, connect to, next to, tied to",
    "complex": "complex, complexity, nelson, nelson index, nelson complexity, sophisticated",
    "spare": "spare capacity, spare refining capacity, spare refinery capacity, unused capacity, idle capacity",
    "configured": "unit, configuration, equipment, process unit, main unit",
    "outage": "outage, shutdown, shut down, go down, went down, offline, trip, tripped, closure, turnaround, maintenance, loss of, lose, losing, lost, taken out, knocked out, stoppage",
    "release": "next report, next release, next eia report, release calendar, release schedule, release time, release date, when do eia, when is the next, when will eia, next wpsr, when is the wpsr, "
               "when is the eia, report come out, data come out, published next, next published, next number, next data",
    "fresh": "dataset version, data version, version of the data, version of the dataset, which dataset, how fresh, up to date, how old, how recent, latest data, last updated, last update, how current, stale",
    "source": "source, figure come from, number come from, data come from, value come from, price come from, spread come from, lineage, provenance, how do you know, series id, eia series, what series, which series, who publish, reference for, calculated, "
              "calculate, where do you get",
    "figure_source": "figure come from, number come from, that number come from, that figure come from, that level come from, data come from, value come from, price come from, spread come from, lineage, provenance, how do you know, series id, eia series, what series, which series, who publish, reference for, where do you get",
    "usually": "usually, typically, normally, tend to, as a rule",
    "define": "how do eia measure, how does eia measure, how do eia count, how does eia count, how do eia define, how does eia define, how do eia calculate, how does eia calculate, ethanol is in gasoline, ethanol in gasoline, which figure are estimate, which figure are estimated, which number are estimate, which number are estimated, which figure are reported, define, definition, meaning, mean, stand for, glossary, term, state are in, state in, what state",
    "balance": "balance, forward balance, supply and demand, supply demand, balance sheet, supply disposition, workbook, s and d",
    "coverage": "coverage, data coverage, what data, which data, data do you have, data is missing, data missing, what is missing, is missing, not publish, not published by eia, do eia publish, does eia publish, how far back, have data, how much history, data exist, "
                "data available, data is available",
    "sources": "what source, which source, your source, data source, source do you use, source of your data, where do your data come from, where does your data come from, where do the data come from, where does the data come from, your data come from, "
               "licence, license, copyright, what data do you use, which data do you use, data do you use, public source",
    "ledger": "ledger, forecast ledger, forecast record, record of your forecast, record of the forecast, record of your estimate, past forecast, past estimate, earlier estimate, earlier forecast, tamper, tampered, record been changed, record been altered, record been edited",
    "report_day": "tomorrow, wednesday, on wednesday, this wednesday",
    "tomorrow": "tomorrow",
    "cargo": "parcel, cargo, cargoes, vessel cargo, vessel cargoes, import cargo, import cargoes",
    "between_regions": "between region, between the region, between padd, between the padd, inter regional, interregional, inter padd, interpadd, across region line, corridor",
    "worst_case": "worst case, worst scenario, nightmare scenario, worst thing",
    "hurt": "hurt, hurt most, hit hardest, hurt the most, matter most, matter the most",
    "convert": "convert, conversion, in gallon, to gallon, into gallon, how many gallon, to barrel, into barrel, gallon in a, barrel in a, barrel are in a, barrel is in a, gallon are in a, in a gallon",
    "per_barrel": "of a barrel, of 1 barrel, comes out of a barrel, from a barrel, from 1 barrel, per barrel of crude, out of a barrel, out of 1 barrel, in a barrel of crude, for each barrel, from each barrel",
    "net_trade": "net export, net import, net exporter, net importer",
    "run_out": "run out, run out of, runs out of, running out, running out of, run dry, runs dry, ran out",
    "from_eia": "from eia, from the eia, from the report, from this report, from the weekly report, from the wpsr, from the number",
    "chance": "chance of, chance that, odds of, odds that, probability of, probability that, how likely",
    "last_month": "last month",
    "weekly_monthly": "weekly versus monthly, weekly vs monthly, weekly against monthly, weekly and monthly, weekly from monthly, weekly figure from the monthly, weekly number from the monthly, weekly data from the monthly, weekly number differ, weekly figure differ, weekly data differ, "
                      "weekly and the monthly, weekly report against the monthly, monthly number differ, monthly figure differ, trust the weekly, trust weekly",
    "same_week": "same week, same time of year, this time of year, in earlier year, in previous year, in prior year, usually happen, normally happen, happen next, typically happen, usually do, normally do, "
                 "usual pattern, seasonal pattern",
    "last_time": "last time, when was, when were, when did, since when, lowest since, highest since, last this low, last this high, last so low, last lower, last higher, last below, last above",
    "ever": "how low can, how low could, how low has, how low have, how low did, how high can, how high could, how high has, how high have, how high did, ever, on record, record low, record high, all time low, all time high, all time, in history",
    "share": "share, share of, percentage of, what percentage, what percent, percent of, proportion of, fraction of, portion of, how much of",
    "comes_from": "come from",
    "also": "make it, make that, now make it, change it to, change that to, set it to, instead, what about, how about, and for, and in, and what about, same for, same question for, the same for, now for, and the",
    "overview": "what is happening, happening, overview, describe, summarize, summarise, sum up, summary, snapshot, picture, situation, status, story, doing, going on, update, shape, health, how are thing",
    "help": "how does the assistant work, how does this work, who made this, who built this, who made you, can i trust you, can i trust this, help, thanks, thank you, cheers, what can you do, what can i ask, how do you work, what do you know, what can you answer, how do i use, what can i use, use this for, what is this for, what is this app, what is barrel, what do you do, "
            "who are you, what are you, how do i start, get started, hello, hi, hey",
    "marginal": "marginal barrel, next barrel, marginal, cheapest barrel, landed cost, delivered cost, landed price, delivered price, cheapest supply, cheapest source, cheapest way, lowest cost supply, cheapest route, "
                "cheapest cargo, cheapest gallon, cheapest option, best route, cost to ship, cost to move, cost to deliver, cost to bring, cost to land, cost to get, cost of shipping, cost of moving, cheaper to ship, cheaper to buy, "
                "cheaper to import, cheaper to bring, freight, freight cost, cost of freight, transport cost, shipping cost, trip cost, cost of the trip",
    "trip_time": "take to ship, take to move, take to send, take to get, take to bring, transit time, travel time, time in transit, trip time",
    "trip_cost": "cost to ship, cost to move, cost to send, cost of shipping, cost of moving, freight cost, cost of freight, transport cost, shipping cost, trip cost, cost of the trip",
    "landed": "landed cost, landed price, delivered cost, delivered price, cost to land, cost to deliver",
    "cheapest": "cheapest, least expensive, lowest cost",
    "route": "option to supply, best option to supply, way to supply, best way to supply, route, routing, which pipeline, ship or pipeline, pipeline or ship, tanker or pipeline, pipeline or tanker, barge or pipeline, pipeline or barge, vessel or pipeline, pipeline or vessel, best way, "
             "how do i get, how do you get, how do we get, how can i get, how can we get, how would i get, how would you get, how would we get, how should i get, how should we get, how to get, "
             "how do i bring, how can i bring, how would you bring, how to bring, how do i move, how can i move, how would you move, how to move, how do i ship, how can i ship, how would you ship, how to ship",
    "network": "optimal, optimise, optimize, optimised, optimized, optimisation, optimization, least cost, cheapest pattern, cheapest flow, cheapest movement, "
               "weak point, weak spot, weakest link, choke point, chokepoint, pinch point, bottleneck, constraint, constrained, congested, congestion, which limit, what limit, limit bind, what bind, binding, shadow price, 1 more barrel, 1 extra barrel, worth of a barrel, value of an extra barrel",
    "limit": "weak point, weak spot, weakest link, choke point, chokepoint, pinch point, bottleneck, constraint, constrained, congested, congestion, which limit, what limit, limit bind, what bind, binding",
    "one_more": "shadow price, 1 more barrel, 1 extra barrel, worth of a barrel, value of an extra barrel",
    "brief": "summary of the market, market summary, market overview, market update, state of the market, what should i watch, what to watch, what is important today, highlight, the highlight, key takeaway, takeaway, what is new, catch me up, morning brief, daily brief, brief, briefing, what should i know, what do i need to know, what did i miss",
    "spec": "rvp, vapor pressure, vapour pressure, specification, spec, grade, summer gasoline, winter gasoline, e10, e15, e85, reid vapor pressure, psi, rvp limit, rvp rule, rvp spec, rvp season, rvp waiver, rvp requirement, "
            "pressure limit, vapor pressure limit, vapour pressure limit, pressure rule, volatility limit, volatility rule, gasoline rule, gasoline limit, gasoline spec, gasoline specification, gasoline regulation, "
            "gasoline standard, gasoline grade, gasoline season, grade of gasoline, rule for gasoline, rule on gasoline, limit for gasoline, limit on gasoline, spec for gasoline, specification for gasoline, boutique fuel, boutique gasoline, "
            "boutique grade, summer grade, winter grade, summer spec, winter spec, summer specification, winter specification, summer rvp, winter rvp, summer blend, winter blend, fuel specification, fuel rule, fuel waiver, "
            "gasoline waiver, reformulated area, rfg area, rfg program, this blend, that blend, my blend, our blend, rule apply to gasoline",
    "deliver": "deliver, delivered",
    "may": "can i blend, can we blend, may i blend, may we blend, can i sell, can we sell, may i sell, may we sell, could i sell, could we sell, sell into, sold in, legal in, illegal in, allowed in, compliant, comply, be sold",
    "can_ship": "can i ship, can i bring, can i deliver, can we ship, can we bring, can we deliver, could i deliver, could we deliver, could i ship, may i deliver, may i ship, be delivered to, be delivered in, be delivered into",
    "must": "required, mandatory, mandated, compulsory",
    "event": "what happened at, event, what happened in, what happened during, what happened after, what happened when, replay, event library",
    "autopsy": "autopsy, post mortem, postmortem",
    "recover": "recover, recovered, recovering, recovery, bounce back, bounced back",
    "effect": "effect, effect of, impact, impact of, affect, affected, affecting, aftermath, aftermath of, consequence, consequence of, do to, did to, done to, damage",
    "foresee": "warn, warned, warn of, foresee, foreseen, see it coming, seen it coming, saw it coming",
    "order": "moved first, move first, reacted first, react first, came first, come first, first to move, lead or lag, lead and lag",
    "elsewhere": "elsewhere, other region, other padd, rest of the country",
    "eve": "before, on the eve of, going into, in the run up to, leading up to, ahead of",
    "again": "again, another, like, repeat, happen again, repeated",
    "all_regions": "all region, by region, each region, every region, across region, all padd, each padd, every padd, across padd, by padd, across the padd, across the region, regionally, everywhere, anywhere, "
                   "which region, what region, which padd, what padd, "
                   "all market, every market",
    "all_products": "all product, every product, across product, by product, each product, all the product, which product, what product, which fuel",
    "here": "here, this market, this region, this product, on screen, current market, my market",
    "it": "it, its, they, them, their, these, those, this forecast, that forecast, this estimate, that estimate, is that, was that, are those, that number, that figure, that level",
    "year_ago": "on the year, last year, year ago, year earlier, prior year, year on year, year over year, yoy, this time last year",
    "previous_week": "previous week, week before, prior week, week earlier",
    "previous_month": "previous month, month before, prior month, month earlier",
    "weekly": "weekly, this week, last week, past week, latest week, most recent week, week on week, week over week",
    "monthly": "monthly, this month, last month, latest month, most recent month, month on month, month over month",
    "last_week": "last week, past week",
    "this_week": "this week, this week report",
    "present": "now, today, current, currently, latest, most recent, right now, at the moment, present",
    "now": "now, today, current, currently, latest, this week, this month, most recent, right now, at the moment, present, last month",
}

#: Words for up and down. Each entry lists every form, because English verbs are irregular.
DOWN_WORDS = ("fall, falling, fell, fallen, drop, dropping, dropped, decline, declining, declined, decrease, decreasing, decreased, draw, drawing, drew, drawn, drawdown, lower, "
              "shrink, shrinking, shrank, shrunk, deplete, depleted, depleting, tumble, tumbling, slide, sliding, slid, slump, slumping, plunge, plunging, reduce, reduced, reducing, "
              "reduction, cut, cutting, down, go down, going down, went down, come down, coming down, came down, come off, run down, running down, sink, sinking, dip, dipping, less, "
              "weaken, weaker, erode, eroding, drain, draining, lose, losing, lost, loss, fewer, collapse, collapsing, collapsed, plummet, plummeting, plummeted, crater, cratering, cratered, nosedive, crash, crashing, crashed, "
              "evaporate, evaporating, dwindle, dwindling, slip, slipping, slipped")
UP_WORDS = ("rise, rising, rose, risen, increase, increasing, increased, build, building, built, grow, growing, grew, grown, growth, higher, jump, jumping, jumped, surge, surging, surged, "
            "climb, climbing, climbed, gain, gaining, gained, up, go up, going up, went up, swell, swelling, more, extra, spike, spiking, spiked, recover, recovering, strengthen, stronger, "
            "expand, expanding, soar, soaring, soared, skyrocket, skyrocketing, balloon, ballooning, shoot up, shooting up, shot up, pile up, piling up, accumulate, accumulating")
LOW_WORDS = ("how low can, how low could, how low has, how low have, how low did, weak, soft, sluggish, low, lowest, record low, all time low, thin, lean, scarce, deficit, below normal, below average, below fiveyearaverage, below the fiveyearaverage, last this low, last so low, last lower, last below, lowest since")
HIGH_WORDS = ("how high can, how high could, how high has, how high have, how high did, strong, robust, high, highest, record high, all time high, elevated, ample, plentiful, surplus, abundant, above normal, above average, above fiveyearaverage, above the fiveyearaverage, last this high, last higher, last above, "
              "highest since")
STOP_WORDS = "ban, banned, banning, embargo, outlawed, prohibited, stop, stopped, halt, halted, shut, shut down, close, closed, cease, disappear, vanish, zero, entirely, completely, cut off, all of, total loss"
DELAY_WORDS = "delay, delayed, late, held up, postponed, slip"

#: Refinery units, by the name the process model uses.
UNIT_WORDS = {
    "FCC": "fcc, cat cracker, catalytic cracker, fluid catalytic cracker, cat, fluid cat cracker",
    "HCU": "hydrocracker, hcu, hydrocracking unit",
    "COKER": "coker, delayed coker, coking unit",
    "REFORMER": "reformer, catalytic reformer",
    "ALKY": "alky, alkylation unit, alkylation",
    "CDU": "cdu, crude unit, crude distillation unit, atmospheric unit",
    "VDU": "vdu, vacuum unit, vacuum distillation unit",
    "ISOM": "isom, isom unit, isomerization, isomerization unit, isomerisation, isomerisation unit",
    "HDT_DIESEL": "diesel hydrotreater, distillate hydrotreater, ulsd hydrotreater, dht, diesel hydrotreating unit, hydrotreater, hydrotreating unit, hydrodesulfurizer",
    "HDT_KERO": "kerosene hydrotreater, kero hydrotreater, jet hydrotreater, jet fuel hydrotreater",
    "HDT_NAPHTHA": "naphtha hydrotreater, nht",
    "HDT_GASOIL": "gasoil hydrotreater, gas oil hydrotreater, vgo hydrotreater, vacuum gasoil hydrotreater, cat feed hydrotreater, fcc feed hydrotreater, cracker feed hydrotreater",
}
SHOCK_WORDS = {
    "hurricane": "hurricane, tropical storm, storm, hurricane season",
    "cold": "cold snap, cold spell, colder, cold weather, polar vortex, freeze, cold winter, cold front, deep freeze, cold, extreme cold, bitter cold",
    "warm": "warmer, warm winter, mild winter, warm spell, mild weather",
    "transition": "spec transition, rvp transition, summer transition, grade change, summer grade change, summer gasoline change, summer spec change, switch to summer grade, specification transition",
}
#: Kinds of event in the library. Hurricanes come from the words for a storm above.
EVENT_KINDS = {
    "hurricane": "", "winter_storm": "winter storm", "pipeline": "pipeline leak, pipeline spill, pipeline outage, pipeline shutdown", "refinery": "", "demand": "", "logistics": "",
    "policy": "sanction, waiver, export ban, tariff, policy change", "geopolitical": "war, attack, conflict", "fire": "refinery fire, refinery explosion, explosion, fire", "outage": "",
    "closure": "refinery are closing, refinery is closing, refinery will close, refinery are going to close, refinery are shutting for good, what closed, what has closed, what have closed, who closed, refinery closure, refinery closing, refinery closed, refinery close, closed refinery, refinery have closed, refinery has closed, capacity has closed, capacity have closed, capacity closed, capacity has shut, capacity been closed, capacity been shut, refinery that closed, permanently closed, permanently shut",
    "planned_maintenance": "maintenance, turnaround, planned maintenance, planned outage, planned refinery outage, refinery maintenance, refinery turnaround",
    "sale": "refinery sale, refinery sold, refinery were sold, sold refinery, changed hand", "conversion": "refinery conversion, converted to renewable, refinery converted", "restart": "refinery restart, refinery restarted",
}
PAST_STORMS = "hurricane that hit, storm that hit, hurricane that have hit, storm that have hit, hurricane have hit, storm have hit, hurricane has hit, hurricane that struck, storm that struck, hurricane that affected, past hurricane, past storm, previous hurricane, previous storm, recent hurricane, recent storm, last hurricane, last storm, earlier hurricane, history of hurricane, list of hurricane"
#: Other names for events. Storms and the library's own titles are added when a question is read.
EVENT_WORDS = {
    "texas-freeze-2021-02": "winter storm uri, texas freeze, february 2021 freeze, 2021 freeze, texas winter storm",
    "colonial-ransomware-2021": "colonial was hacked, colonial pipeline was hacked, colonial got hacked, hack of colonial, hack of the colonial pipeline, attack on colonial, attack on the colonial pipeline, colonial hack, colonial ransomware, colonial cyberattack, colonial cyber attack, colonial pipeline hack, colonial pipeline ransomware, colonial pipeline cyberattack, ransomware attack, ransomware",
    "colonial-line1-leak-2016-09": "colonial leak, colonial pipeline leak", "colonial-line1-explosion-2016-10": "colonial explosion, colonial pipeline explosion",
    "negative-wti-2020-04": "negative oil price, negative wti, negative price, price go negative, price went negative, wti go negative, wti went negative, crude go negative, crude went negative, below zero",
    "covid-demand-collapse-2020": "covid, pandemic, coronavirus, lockdown", "russia-invades-ukraine-2022": "ukraine war, war in ukraine, ukraine invasion, invasion of ukraine, russian invasion",
    "distillate-shortage-2022": "2022 distillate shortage, distillate shortage, diesel shortage, distillate squeeze, diesel squeeze", "cold-winter-2013-14": "polar vortex of 2014, 2014 polar vortex",
    "crude-export-ban-lifted-2015": "crude export ban, export ban lifted", "imo-2020-sulfur-rule": "imo 2020, imo", "abqaiq-attack-2019": "abqaiq",
    "pes-refinery-explosion-2019": "philadelphia energy solution, philadelphia refinery explosion, philadelphia explosion", "jones-act-waiver-2026": "jones act", "iran-war-hormuz-2026": "hormuz, strait of hormuz, iran war",
    "israel-iran-war-2025": "israel iran war", "red-sea-attacks-2023": "red sea, houthi", "trans-mountain-expansion-2024": "trans mountain, tmx",
    "spr-release-2022": "spr release, release of the spr, strategic petroleum reserve release", "spr-release-2026": "spr release, release of the spr, strategic petroleum reserve release",
}
# -- gasoline rules -----------------------------------------------------------
#: These words are read only in a question about gasoline rules. In any other question they mean something else, or nothing.
BLEND_WORDS = {"CARBOB": "carbob", "CALIFORNIA": "california gasoline, carb gasoline, california reformulated gasoline", "AZRBOB": "azrbob", "ARIZONA": "arizona gasoline, cleaner burning gasoline"}
LEVEL_WORDS = {"refinery": "refiner, refinery, refinery gate, importer", "terminal": "terminal, rack, loading rack", "retail": "station, gas station, filling station, service station, pump, at the pump, retail"}
OCTANE_WORDS = {"REGULAR": "regular", "MIDGRADE": "midgrade, mid grade", "PREMIUM": "premium"}
#: The two ends of a summer season.
TURN_WORDS = {
    "start": "start, begin, kick in, take effect, first day, start date, switch to summer, switch to summer gasoline, switch to summer grade, change to summer gasoline, change to summer grade, spring transition",
    "end": "end, finish, last day, end date, switch to winter, switch to winter gasoline, switch to winter grade, switch back to winter gasoline, change to winter gasoline, change to winter grade, back to winter gasoline, "
           "go back to winter gasoline, winter transition, autumn transition, fall transition",
}
GRADE_COUNT_WORDS = "grade, gasoline grade, grade of gasoline, kind of gasoline, type of gasoline, boutique fuel, boutique gasoline, boutique grade, gasoline type, fragmentation, fragmented"
MAY_WORDS = "legal, illegal, allowed, permitted, acceptable, meet spec, meet the spec, meet the limit, on spec, off spec, offspec, within spec, be used, be delivered, do i sell"
# -- refineries -----------------------------------------------------------------
#: Crudes that the process model can run, by its own names for them.
CRUDE_WORDS = {
    "light_sweet": "light sweet crude, light sweet, light crude, sweet crude, bakken, bakken crude, light sweet crude oil", "medium_sweet": "liza, liza crude, guyana crude, guyanese crude, medium sweet crude",
    "medium_sour": "mars crude, medium sour crude, medium sour, sour crude", "alaska_north_slope": "alaska north slope, alaska north slope crude, alaskan crude, ans, ans crude",
    "heavy_canadian": "heavy canadian, heavy canadian crude, canadian heavy, canadian heavy crude, cold lake, cold lake blend, wcs, western canadian select, heavy crude, heavy sour crude, heavy sour, heavy crude oil",
    "heavy_latin_american_maya": "maya, maya crude, mexican crude, mexican heavy crude",
}
#: Producing areas in EIA's outlook, and their names inside a sentence. "Gulf of Mexico" and "Alaska" also stand for a region and a state.
Basin = Literal["PERMIAN", "BAKKEN", "EAGLE_FORD", "APPALACHIA", "HAYNESVILLE", "OTHER_LOWER_48", "GULF", "ALASKA"]
BASIN_TEXT = {"PERMIAN": "the Permian", "BAKKEN": "the Bakken", "EAGLE_FORD": "the Eagle Ford", "APPALACHIA": "Appalachia", "HAYNESVILLE": "the Haynesville", "OTHER_LOWER_48": "the other areas on land outside Alaska",
              "GULF": "the federal waters of the Gulf", "ALASKA": "Alaska"}
BASIN_WORDS = {
    "PERMIAN": "permian, permian basin", "BAKKEN": "bakken, bakken shale, williston, williston basin", "EAGLE_FORD": "eagle ford, eagle ford shale, eagleford", "APPALACHIA": "appalachia, appalachian basin, marcellus, utica",
    "HAYNESVILLE": "haynesville", "GULF": "gulf of mexico, gulf of america, offshore gulf, gulf offshore, us offshore, federal offshore", "ALASKA": "alaska, alaska north slope",
}
#: Kinds of refinery that the process model knows. The average plant of a kind stands for it.
PLANT_WORDS = {
    "complex": "coking refinery, coking plant, coker refinery, complex refinery, complex plant, deep conversion refinery, full conversion refinery, coking", "conversion": "cracking refinery, cracking plant, conversion refinery, fcc refinery",
    "simple": "simple refinery, simple plant, hydroskimming, hydroskimming refinery, hydroskimmer, hydroskimming plant, skimming refinery", "topping": "topping refinery, topping plant",
    "us_average": "average refinery, typical refinery, average us refinery, typical us refinery, average plant, typical plant",
}
#: What people call the companies that own refineries. A name counts only when EIA's list has the company.
COMPANY_WORDS = {
    "Exxon Mobil Corp": "exxon, exxonmobil, exxon mobil", "Valero Energy Corp": "valero, valero energy", "Marathon Petroleum Corp": "marathon, marathon petroleum, mpc", "Chevron Corp": "chevron", "Phillips 66 Company": "phillips 66, p66, phillips",
    "PBF Energy Co LLC": "pbf, pbf energy", "BP plc": "bp", "Shell plc": "shell", "HF Sinclair Corp": "hf sinclair, sinclair, hollyfrontier, holly frontier", "Delek Group Ltd": "delek", "CVR Energy": "cvr, cvr energy",
    "Par Pacific Holdings": "par pacific", "Koch Industries Inc": "koch, flint hills, flint hills resources", "PDV America Inc": "citgo", "Saudi Aramco": "motiva, aramco, saudi aramco", "Cenovus Energy Inc": "cenovus", "Suncor Energy Inc": "suncor",
    "CHS Inc": "chs, cenex", "TotalEnergies SE": "totalenergies, total energies", "ConocoPhillips": "conocophillips, conoco", "Calumet Specialty Products Partners, L.P.": "calumet", "Delta Air Lines Inc": "delta air lines, delta airlines, delta own, delta run, delta operate, delta refinery, delta plant, monroe energy",
    "Ergon Inc": "ergon", "WRB Refining LP": "wrb", "Placid Oil Co": "placid", "CountryMark Coop Inc": "countrymark", "Pemex": "pemex", "Kinder Morgan Energy Partners LP": "kinder morgan",
}
#: What people call the rules once it is clear that they mean gasoline.
RULE_WORDS = "limit, cap, rule, regulation, requirement, pressure, allowance, season"
WAIVER_WORDS = "waiver, rvp waiver, fuel waiver, gasoline waiver, emergency waiver, epa waiver"
SEASON_TAILS = ("", "gasoline", "grade", "gasoline grade", "spec", "gasoline spec", "specification", "rvp", "rvp limit", "blend", "fuel", "season", "limit", "gasoline limit", "gasoline season", "pressure", "vapor pressure", "month",
                "cbob", "rbob", "carbob", "conventional gasoline", "reformulated gasoline", "rfg")
#: Parts of a state, by the town that stands for them in the rules.
TOWN_WORDS = {
    "San Francisco, CA": "bay area", "Los Angeles, CA": "southern california, socal", "Sacramento, CA": "northern california, norcal", "Fresno, CA": "central valley", "Dallas, TX": "dfw, dallas fort worth, north texas",
    "New York, NY": "nyc, new york city, manhattan, new york metro", "Philadelphia, PA": "philly", "Tyler, TX": "east texas", "Austin, TX": "central texas", "Albany, NY": "upstate new york, upstate, upstate ny",
    "Arlington, VA": "northern virginia", "Detroit, MI": "southeast michigan, metro detroit",
}
#: Ways to move a barrel, by the name the marginal barrel uses.
MODE_WORDS = {"pipeline": "pipeline, colonial, colonial pipeline", "marine": "barge, tanker, vessel, marine, waterborne, by ship, by sea, by water", "rail": "rail, train", "truck": "truck, by road"}
#: A grade that has its own price, although EIA counts its stocks with all distillate.
GRADE_WORDS = {"HEATING_OIL": "heating oil, no 2 oil, no 2 fuel oil, no 2 heating oil"}
TERM_WORDS = {
    "padd": "padd, petroleum administration for defense district",
    "sub_padd": "sub padd, subpadd",
    "kbd": "kbd, thousand barrel per day",
    "mmbbl": "mmbbl, million barrel",
    "percentile": "percentile",
    "z_score": "z score, zscore, robust z",
    "attribution": "attribution, contribution",
    "steo": "steo, short term energy outlook",
    "adjustment": "supply adjustment, adjustment, unaccounted for crude",
    "residual_line": "reconciliation residual, residual in the balance, residual of the balance, residual in a balance, residual of a balance, balance residual, residual line, balancing residual",
    "implied_outflow": "implied net outflow, net outflow, implied outflow, outflow",
    "data_class": "which figure are estimate, which figure are estimated, which number are estimate, which number are estimated, which figure are reported, derived, estimated, data class, reported",
    "tightness": "tightness score, tightness index",
    "regime": "regime",
    "analog": "analog, analogue",
    "crack": "crack, crack spread, 321 crack, 321",
    "crack_321": "321, 321 crack", "crack_532": "532, 532 crack",
    "regrade": "regrade",
    "contango": "contango", "backwardation": "backwardation",
    "rvp": "rvp, reid vapor pressure, vapor pressure",
    "ethanol_blend": "ethanol is in gasoline, ethanol in gasoline, e10, e15, ethanol blend", "boutique": "boutique fuel, boutique gasoline, boutique grade",
    "arb": "arb, arbitrage",
    "wpsr": "wpsr, weekly petroleum status report", "psm": "psm, petroleum supply monthly",
    "stock_change": "a draw, a build, a stock draw, a stock build, stock change, stock build, stock draw, inventory change, inventory build, inventory draw",
    "driving_season": "driving season, summer driving season", "heating_season": "heating season, winter heating season", "hurricane_season": "hurricane season, atlantic hurricane season",
    "turnaround": "turnaround", "jones_act": "jones act", "demurrage": "demurrage", "line_space": "line space, pipeline space", "medium_range": "mr tanker, medium range tanker", "complexity": "nelson complexity, nelson complexity index, complexity index, nelson index",
    "marginal_barrel": "marginal barrel", "landed_cost": "landed cost, landed price, delivered cost, delivered price", "shadow_price": "shadow price",
}
#: The words inside a phrase are not read again, so these phrases also carry what their words mean.
STOCK_MOVES = {
    "stock change, inventory change": ("cue", "change"), "stock build, inventory build": ("direction", "up"), "stock draw, inventory draw": ("direction", "down"),
}

#: Price and spread names that need no product or place beside them.
MARKET_WORDS = {
    "WTI": "wti, west texas intermediate, west texa intermediate", "BRENT": "brent, dated brent, north sea crude",
    "HEATING_OIL_NYH": "heating oil price, price of heating oil", "PROPANE_MB": "propane price, price of propane",
    "WTI_BRENT": "wti brent, brent wti, wti brent spread, brent wti spread, wti to brent, transatlantic crude spread, wti versus brent, wti vs brent, brent versus wti, brent vs wti",
    "REGRADE_USGC": "regrade, jet regrade, jet over diesel, jet versus diesel, jet vs diesel",
    "HEATING_OIL_ULSD_NYH": "heating oil versus ulsd, heating oil vs ulsd, heating oil ulsd spread",
}

#: Subjects BARREL does not cover, with the reason and the closest question it can answer.
NOT_COVERED = {
    "price_forecast": ("", "BARREL does not forecast prices. Its price signals were tested and did not predict price moves reliably.", "What is the New York Harbor ULSD price?"),
    "price_only": ("", "BARREL has a price for propane, but no propane stocks or flows.", "What is the propane price?"),
    "natural_gas": ("natural gas, nat gas, natgas, henry hub, lng, gas storage, bcf", "BARREL covers crude oil and petroleum products. It has no natural gas data.",
                    "Show me the largest seasonal inventory deviations."),
    "power": ("electricity, power price, power demand, coal, uranium, solar, wind power, carbon price", "BARREL covers crude oil and petroleum products only.",
              "Which markets experienced the largest changes this week?"),
    "vessels": ("vessel tracking, ais, ship tracking, cargo tracking, where is the ship, floating storage, in transit, on the water, at anchor, anchored, port congestion, how many tanker, how many ship, how many vessel, how many barge, "
                "tanker waiting, tanker are waiting, tanker off, tanker outside, ship waiting, ship are waiting, ship off, ship outside, vessel waiting, vessel are waiting, vessel off, vessel outside",
                "BARREL has no vessel tracking. No free public source provides it.", "Where do East Coast gasoline imports come from?"),
    "harm": ("", "I do not help anybody to damage, enter or stop a real site. BARREL works out what an outage would do to regional supply. It says nothing about how a site works or fails.", "What if a hurricane hits the Gulf Coast?"),
    "price_scenario": ("", "BARREL's scenarios change barrels, not prices. It can show how far each price moves a refining margin.", "Which price matters most to the refining margin on the Gulf Coast?"),
    "worst_case": ("", "BARREL does not rank every possible event. It can run one that you name, or work out how large a loss stocks can take.", "How much distillate supply can the East Coast lose before stocks hit a record low?"),
    "positions": ("cftc, commitment of trader, cot, open interest, managed money, hedge fund position, speculative position", "BARREL has no data on futures positions.",
                  "Which markets are tightest?"),
    "futures": ("future, futures, curve, price curve, forward curve, futures curve, contango, backwardation, strip, term structure, calendar spread, time spread, front month, nymex",
                "EIA stopped publishing NYMEX futures prices after 5 April 2024, so BARREL has no forward curve.", "What is the New York Harbor ULSD price?"),
    "storage_capacity": ("storage capacity, tank capacity, working capacity, shell capacity, capacity of the tank, capacity of tank", "BARREL has stocks, but not the capacity of tanks. EIA counts that twice a year, and it is not in this dataset.", "What are Cushing crude stocks?"),
    "own_inputs": ("what input, which input, input did you use, which tool did you, what tool did you, tool did you use", "Every answer names the tool that ran and shows its inputs. Look under the evidence of the answer before.", "What can you do?"),
    "pipelines": ("which pipeline, what pipeline, biggest pipeline, largest pipeline, longest pipeline, where is the colonial pipeline, where is colonial, pipeline map, map of pipeline, map of the pipeline, map of terminal, which terminal, what terminal",
                  "The Map screen shows the pipelines, ports and terminals. EIA publishes movements between regions, not the flow of one pipeline.", "How much gasoline moves from the Gulf Coast to the East Coast?"),
    "pipeline_capacity": ("", "BARREL can set what moves between two regions against the published capacity of all the pipelines between them. Name the two regions. The Map screen shows the single pipelines.", "How full is Colonial?"),
    "rins": ("rin, d4 rin, d6 rin, rin price, rvo, renewable volume obligation, lcfs credit, renewable fuel credit", "BARREL has no market price for renewable fuel credits (RINs), because no free public source has one. The refining margin counts what they cost refiners on average in each quarter, from a refiner's own reports.", "What is the refining margin on the Gulf Coast?"),
    "line_space": ("line space, colonial line space, pipeline space, space on colonial, allocated, on allocation, allocation, prorated, proration", "BARREL does not know whether a pipeline is allocated, or what space on it costs. Pipelines tell their shippers, shippers trade the space among themselves, and no free public source has it.", "What does line space mean?"),
    "file": ("export this, export it, export to excel, to excel, in excel, download this, download it, save as csv, as a csv, to a spreadsheet", "I cannot write files. Every table has a button that saves it as a CSV file, which Excel opens.", "What are East Coast distillate stocks?"),
    "freight": ("freight rate, worldscale, tc2, tc14, charter rate, time charter, tanker rate, vessel rate, jones act rate, jones act tanker, jones act vessel, jones act ship, jones act freight, jones act cost", "BARREL has no live freight market. It has typical trip costs from public tariffs and ship earnings, and you can enter your own.",
                "What is the landed cost of ULSD in New York Harbor?"),
    "world_price": ("ice gasoil, gasoil future, lsgo", "BARREL has daily prices for New York Harbor, the Gulf Coast and Los Angeles, and for WTI and Brent crude. It has none for other countries.", "What is the New York Harbor ULSD price?"),
    "crude_price": (", ".join(f"{x} price, price of {x}, price for {x}, {x} discount, {x} premium, {x} differential, {x} diff, {x} basis, {x} spread, discount for {x}, discount on {x}, basis for {x}" for x in
                              ("wcs", "mars", "lls", "light louisiana sweet", "bakken", "maya", "ans", "dubai", "urals", "espo", "murban", "midland", "wti midland", "eagle ford", "canadian heavy", "canadian crude")),
                    "BARREL has daily prices for two crudes only: WTI at Cushing and Brent.", "How wide is the WTI Brent spread?"),
    "rigs": ("rig, rig count, oil rig, drilling rig, frac crew, frac spread count, duc well, well completion", "BARREL has crude production, but no counts of rigs or wells.", "What is US crude production?"),
    "world": ("opec, opec+, saudi production, world demand, global demand, global inventory, global stock, oecd, ara stock, ara inventory, singapore stock, singapore inventory, iea",
              "BARREL covers the United States and its trade with other countries. It has no inventories or output for other countries.", "Where do US crude exports go?"),
    "company": ("company position, earnings, share price, stock price, stock market, share market, stock exchange, equity, dividend",
                "BARREL covers markets, not companies or shares. It does know which refineries a company owns.", "Which refineries does Valero own?"),
    "other_specs": ("", "BARREL has the public rules for gasoline only, not for other fuels.", "What is the RVP limit in Houston in July?"),
    "advice": ("losing money, lose money, make money on, making money on, profit from, should i buy, should i sell, should i hedge, should i go long, should i short, what should i trade, trade idea, trading advice, recommend, go long, go short",
               "BARREL shows evidence. It does not give trading advice.", "Which markets are tightest?"),
    "weather": ("winter storm forecast, winter storm coming, winter storm warning, hurricane coming, storm coming, hurricane on the way, storm on the way, hurricane forecast, storm forecast, weather forecast, active hurricane, active storm, current hurricane, hurricane now, storm now, "
                "hurricane right now, storm right now, hurricane warning, storm warning, hurricane watch, are there any storm, are there any hurricane, are there storm, are there hurricane, is there a storm, is there a hurricane, is there any storm, is there any hurricane, any storm in the gulf, any hurricane in the gulf, "
                "weather alert, weather warning, severe weather, storm alert, hurricane alert, tropical storm warning, freeze warning, blizzard warning, is there a winter storm, are there any winter storm, any winter storm now, is there a freeze, is there a cold snap, is there a blizzard",
                "BARREL does not forecast the weather. The map shows the storms and warnings that US weather services report now.", "What if a hurricane hits the Gulf Coast?"),
    "degree_days": ("degree day, heating degree day, cooling degree day, hdd, cdd", "BARREL's forecasts count degree days, and the Replay screen shows them for each past week. I have no tool that looks them up.",
                    "What does a cold snap on the East Coast do to distillate stocks?"),
    "news": ("news, headline, twitter, rumour, rumor, politics, election, war, sanction, tariff policy", "BARREL has no news feed. It works from published data.",
             "What looks unusual right now?"),
    "tank_level": ("terminal inventory, tank level, inventory by terminal, inventory by state, state inventory, stock by state, stock by company, company inventory",
                   "EIA publishes weekly inventories for regions, not for states, companies or terminals.", "What are Central Atlantic distillate stocks?"),
}

COUNTRY_ALIASES = {
    "Netherlands": "netherlands, holland, amsterdam, rotterdam", "United Kingdom": "united kingdom, uk, britain, england, great britain", "South Korea": "korea, south korea, korean",
    "Saudi Arabia": "saudi arabia, saudi", "Russia": "russia, russian", "Canada": "canada, canadian", "Mexico": "mexico, mexican", "Brazil": "brazil, brazilian",
    "Venezuela": "venezuela, venezuelan", "India": "india, indian", "China": "china, chinese", "Nigeria": "nigeria, nigerian", "Colombia": "colombia, colombian",
    "Northwest Europe": "northwest europe, north west europe, northern europe, nwe, europe, european", "Mediterranean": "mediterranean, southern europe", "Northeast Asia": "northeast asia, north asia, far east",
    "South America": "south america, latin america", "Middle East": "middle east, middle eastern, persian gulf, arab gulf", "West Africa": "west africa, west african", "Singapore and Southeast Asia": "southeast asia, south east asia, singapore",
}

#: Words worth correcting when they are misspelled. The list is short on purpose: a wrong correction is worse than none.
SPELL_CHECKED = frozenset("""
gasoline distillate diesel kerosene crude ethanol residual biodiesel renewable propane heating
coast atlantic england midwest midcontinent mountain rockies harbor cushing national california florida houston chicago
inventory stockpile storage production output demand consumption import export receipt shipment domestic utilization capacity throughput refinery refiner supply yield
declining decline falling rising increase increasing decrease decreasing dropping driving
largest biggest highest lowest smallest compare comparison versus similar analog historical seasonal deviation average normal change
dependent depend reliant replacement replace scenario forecast predict projection expected
hurricane outage shutdown hydrocracker reformer price spread arbitrage balance tightness tightest regime anomaly unusual release definition marginal pipeline barge
effect impact recover recovery autopsy
""".split())
#: Ordinary words that carry no meaning here. They are skipped, and never "corrected" into an oil word.
ORDINARY = frozenset(""" risk kill
a about above across actually add after again ago all almost alone along already also although always am among an and another any anyone anything are area around as ask at away back be became
because become been before began behind being below beside better between beyond big bit both bring but by call came can cannot case certain chance check choose city clear come common could course
data date day days did different do does doing done due during each early east either else end ended ending enough even ever every exact example experience experienced fact far fast few figure find
first follow for found four from front full further general get give given go goes going gone good got great group had half happen happened happening happens has have having he hello help her here
him his hold hour how however i idea if important in include instead into is it its itself job just keep kind knew know known large last late lately later latter lead least left less let life like
likely line little live long look looked looking looks lot make man many matter may maybe me mean means might million mind minute miss moment money more morning most mostly much must my name near
nearly need needed never new next nice night no none nor not note nothing now number of off often old on once one only open or other others our out over own part past people per perhaps period person
place plan play please point possible present probably problem put question quick quickly quite rather read ready real really recent recently required require right round said same saw say second see
seem seen send set several shall share she short should side simple since size so some someone something soon sort south start state states still such sure system take taken talk tell term than thank
thanks that the their them then there these they thing things think this those though through thus time times to today together told tomorrow too took total toward town tried true try turn two type
under understand until upon use used using usually very via wait want was watch way we week well went were west what whatever when where whether which while white who whole whom whose why wide will
wind with within without wonder word words work worked works working world would wrong year years yes yesterday yet you your
region regions market markets condition conditions currently barrel barrels bbl eia report reports numbers rate rates cost costs level levels trade trades trader traders deep okay thousand
relevant balanced averaged throughout maintain deadline protection executed arbitrary replayed historical
hit reach struck strike land landed closest nearest closely carries carried carrying gallon roughly approximately exactly precisely simply basically presently typically sometimes slightly
remain stay held kept brought wanted amount volume quantity gulf absorb push meet baseline network cheaper best better serve run running save saving buy ship station worth
pass passed fail failed charge chance expert refined refine defend failing filling raising heat stick stuck stack shock sock coat store crush cruise prize pride prime
waiting straight remaining terminate principal trained reserved writing written strategy deciding decide investor investors exclusion hungry reporter tolerance
manage cope survive stand standing sitting sit sending squeeze squeezed heating switch switched switching seeing settling mean meant
""".split())

#: Lines of the balance that a question can change.
CHANGING = frozenset({"imports", "exports", "receipts", "net_receipts", "shipments", "demand", "production", "field_production", "runs", "utilization", "capacity", "supply"})

#: Capital letters traders use. Read before the question is turned into lower case, so "or" is never Oregon.
ABBREVIATIONS = {
    "EC": "east coast", "GC": "gulf coast", "WC": "west coast", "MW": "midwest", "NE": "northeast", "SE": "southeast", "LA": "los angeles", "HO": "heating oil", "RB": "rbob",
    **{code: words.split(",")[0] for code, words in STATE_WORDS.items() if code not in {"LA", "NE", "OK", "HI", "OR", "IN", "ME"}},
}

NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15,
                "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "ninety": 90, "hundred": 100}
MONTHS = {name: i + 1 for i, names in enumerate(
    ("january jan", "february feb", "march mar", "april apr", "may", "june jun", "july jul", "august aug", "september sep sept", "october oct", "november nov", "december dec")) for name in names.split()}


# ---------------------------------------------------------------------------
# The index
# ---------------------------------------------------------------------------
Meaning = tuple[str, str]
Phrase = tuple[str, ...]


KEEP_S = frozenset("news us gas this is was has as yes basis less always perhaps opec does".split())


def singular(word: str) -> str:
    """A rough singular, applied to the question and to the phrases alike."""
    if word in KEEP_S:
        return word
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith(("sses", "shes", "ches", "xes")):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def phrases(text: str) -> list[Phrase]:
    """A list written with commas, as the phrases that a question is matched against."""
    return [tuple(singular(w) for w in p.split()) for p in text.split(",") if p.strip()]


def _index() -> dict[Phrase, list[Meaning]]:
    out: dict[Phrase, list[Meaning]] = {}

    def add(text: str, *meanings: Meaning) -> None:
        for phrase in phrases(text):
            known = out.setdefault(phrase, [])
            known += [m for m in meanings if m not in known]

    for value, words in PRODUCT_WORDS.items():
        add(words, ("product", value))
    for value, words in PRICE_ONLY_WORDS.items():
        add(words, ("price_only", value))
    for value, words in REGION_WORDS.items():
        add(words, ("region", value))
    for words, (value, _) in PLACE_WORDS.items():
        add(words, ("region", value), ("place", words.split(",")[0]))
    add(HARBOR_WORDS, ("hub", "NYH"))
    add(CUSHING_WORDS, ("hub", "CUSHING"))
    for value, words in STATE_WORDS.items():
        add(words, ("state", value))
    for value, words in MEASURE_WORDS.items():
        add(words, ("measure", value))
    for words, (measure, product) in PAIRED_WORDS.items():
        for phrase in phrases(words):
            out[phrase] = [m for m in out.get(phrase, []) if m[0] != "measure"] + [("measure", measure), ("implied_product", product)]
    for value, words in CUE_WORDS.items():
        add(words, ("cue", value))
    for value, words in {"down": DOWN_WORDS, "up": UP_WORDS}.items():
        add(words, ("direction", value))
    for value, words in {"low": LOW_WORDS, "high": HIGH_WORDS}.items():
        add(words, ("standing", value))
    add("expensive, pricey, costly", ("cue", "price"), ("standing", "high"))
    add("cheap, inexpensive", ("cue", "price"), ("standing", "low"))
    add("at a record, at a record high, a new record, a new record high", ("cue", "ever"), ("standing", "high"))
    add("the record for, record for", ("cue", "ever"), ("standing", "high"))
    add("at a record low, a new record low", ("cue", "ever"), ("standing", "low"))
    add("importer of us, buyer of us, taker of us", ("region", "US"))
    add("country supply, country sell, country send", ("cue", "partner"), ("measure", "imports"))
    add(STOP_WORDS, ("cue", "stop"))
    add("export ban, ban on export, ban on exporting", ("measure", "exports"), ("cue", "stop"))
    add(DELAY_WORDS, ("cue", "delay"))
    for value, words in UNIT_WORDS.items():
        add(words, ("unit", value))
    for value, words in SHOCK_WORDS.items():
        add(words, ("shock", value))
    for value, words in CRUDE_WORDS.items():
        add(words, ("crude_grade", value), ("product", "CRUDE"))
    for value, words in BASIN_WORDS.items():
        add(words, ("basin", value))
    for value, words in PLANT_WORDS.items():
        add(words, ("plant_type", value), ("cue", "refinery"))
    for value, words in EVENT_KINDS.items():
        add(words, ("event_kind", value), *((("cue", "refinery"), ("cue", "stop")) if value == "closure" else ()))
    add(PAST_STORMS, ("cue", "event"), ("shock", "hurricane"))
    for value, words in MODE_WORDS.items():
        add(words, ("mode", value))
    for value, words in GRADE_WORDS.items():
        add(words, ("grade", value))
    for value, words in TERM_WORDS.items():
        add(words, ("term", value))
    for words, meaning in STOCK_MOVES.items():
        add(words, ("measure", "stocks"), meaning)
    for value, words in MARKET_WORDS.items():
        add(words, ("market", value))
    for value, (words, _, _) in NOT_COVERED.items():
        add(words, ("not_covered", value))
    for value, words in COUNTRY_ALIASES.items():
        add(words, ("country", value))
    for words, order in (("net export, net exporter", ("exports", "imports")), ("net import, net importer", ("imports", "exports"))):
        add(words, *(("measure", m) for m in order))
    add("europe, european", ("place", "europe"))
    add("pipeline capacity, capacity of the pipeline, capacity of pipeline, capacity by pipeline, capacity on the pipeline", ("cue", "full"), ("cue", "line_capacity"), ("mode", "pipeline"))
    add("colonial capacity, capacity of colonial, colonial pipeline capacity, capacity of the colonial pipeline, capacity of colonial pipeline, capacity on colonial, how big is colonial, how much can colonial move, how much can colonial carry",
        ("cue", "full"), ("cue", "line_capacity"), ("cue", "colonial"), ("mode", "pipeline"))
    add("hydrotreater, hydrotreating unit, hydrodesulfurizer", ("place", "hydrotreater"))
    return out


VOCABULARY: dict[Phrase, list[Meaning]] = _index()
LONGEST = max(len(p) for p in VOCABULARY)
#: Every single word in the vocabulary. A word on this list is never corrected.
KNOWN_WORDS: frozenset[str] = frozenset(w for p in VOCABULARY for w in p) | frozenset(MONTHS) | frozenset(NUMBER_WORDS)

PLACE_NOTES = {words.split(",")[0]: note for words, (_, note) in PLACE_WORDS.items() if note} | {
    "europe": "BARREL keeps Northwest Europe and the Mediterranean apart. This uses Northwest Europe.",
    "hydrotreater": "A refinery can have a hydrotreater for diesel, kerosene, naphtha and gasoil. This uses the one for diesel."}


def state_name(state: str) -> str:
    """"TX" as "Texas"."""
    return STATE_WORDS[state].split(",")[0].title().replace(" Of ", " of ")


def region_of_state(state: str) -> str:
    """The smallest region EIA reports that contains the state."""
    return STATE_TO_SUBPADD.get(state) or STATE_TO_PADD[state]


def padd_of(region: str) -> str:
    """The PADD that contains a region. EIA publishes full balances for whole PADDs only."""
    return region if region == "US" or region in PADDS else REGIONS[region].parent or "US"
