# Refining process: how the model fits together, and where it is weak

Researched on 29 December 2026. This note explains `data/reference/refining_process.json`. A second researcher then checked the file: see `checks-refining.md`.

The file holds the numbers for a simple volume balance of a refinery. Its main job is to show what happens to gasoline, jet fuel and diesel when a unit stops. It is not a simulator, and a regional average is not a refinery.

It covers 25 crudes, 12 units with 30 sets of yields, 5 plant types and 16 regions. It holds 998 published values and 519 assumptions, from 68 sources that we opened that day. Each value has a low, mid and high figure, a unit, and a source or a reason.

## How the pieces fit

1. **Crude.** Eight cuts come from public assays (Equinor, the Strategic Petroleum Reserve and NOAA's library). For each region we blend assays until they match the gravity and sulfur that EIA reports.
2. **Units.** Yields come from the refinery model behind EIA's Annual Energy Outlook 2026. Capacity comes from EIA's capacity report, and feed rates from EIA data for 2025.
3. **Blending.** Gasoline takes butane and naphtha until it reaches its vapor pressure or octane limit. Jet fuel and diesel share one pool.
4. **Outages.** The plant loses a unit. The feed goes to spare capacity first. Crude runs fall by a stated amount. The plant sells what is left.

Liquids are in volume percent. Gas counts as barrels of fuel oil equivalent. Coke counts at 5 barrels per short ton.

## What the checks show

| Unit (default mode) | Products, % of feed | Stated gain | Weight out over weight in |
|---|---|---|---|
| Crude and vacuum units | 100.0 | 0.0 | cuts only |
| FCC | 117.1 | 17.1 | 99.9% |
| Hydrocracker, distillate mode | 114.6 | 14.6 | 100.0% |
| Hydrocracker, naphtha mode | 132.0 | 32.0 | 100.0% |
| Coker | 110.8 | 10.8 | 100.7% |
| Reformer | 101.5 | 1.5 | 101.6% |
| Alkylation | 81.7 | -18.3 | 100.0% |
| Isomerisation | 102.5 | 2.5 | 99.6% |
| Naphtha, kerosene, diesel and FCC feed hydrotreaters | 100.3, 101.5, 102.3, 104.7 | 0.3, 1.5, 2.3, 4.7 | 100.0 to 100.5% |

The sums match by definition, because we state the gain as the sum minus 100. Weight is the real test. All sets close within 2.0%, except coker naphtha treating (about 103%).

* **US average, 2025.** Per 100 barrels of crude the model makes 48.2 of gasoline (EIA 49.3), 11.1 of jet fuel (11.2) and 30.1 of distillate (30.3). Processing gain is 6.1 (6.0).
* **PADDs.** The mean gap is 0.5 points for gasoline and 0.8 for distillate in 2025, and 1.1 and 1.5 in 2016. We chose five settings on 2025 data, so trust the older years more.
* **EIA's eight simulated outages of 2018.** In total our model loses 8% more gasoline and 18% more distillate. It loses 16% less jet fuel in the six cases where EIA gives a jet figure.

Central case, in barrels per barrel of unit feed lost:

| Unit lost | Gasoline | Jet fuel and distillate | Largest other change |
|---|---|---|---|
| FCC | -0.95 | -0.48 | +0.60 gasoil for sale |
| Hydrocracker | -0.09 | -0.47 | -0.42 naphtha for sale |
| Coker | -0.20 | -0.35 | +0.77 fuel oil |
| Reformer | -1.34 | -0.23 | +1.14 naphtha for sale |

Compare the FCC and the hydrocracker at the same crude cut. With no cut, jet fuel and distillate fall by 0.14 barrels per barrel for the FCC and 0.30 for the hydrocracker. The default cuts (1.0 and 0.5) hide this. See `outages.fcc_against_hydrocracker`.

## The weakest numbers

1. **Crude cuts in an outage.** They drive the loss of jet fuel and diesel. The FCC value rests on two outages: Martinez in 2025 and Coffeyville in 2013. Most of the others are judgement.
2. **Hydrocracker outages.** We found no public measure of the jet fuel and diesel lost. The share of naphtha mode is a guess.
3. **Regional crude.** Blends with the same gravity and sulfur can differ by up to 4.5 points of vacuum residue.
4. **Fuel gas.** The model makes 3.5 barrels of refinery fuel per 100 of crude. EIA reports 5.1. So naphtha and LPG for sale are too high.
5. **Small districts.** New Mexico fails: its gasoline is 22 points too low. Appalachia, the northern Midwest and inland Texas are weak.
6. **Turnaround length and operating cost.** Both rest on a few company statements.

## Before you use it

* Follow `blending.routing_order` and `outages.steps`. They give the order of calculation.
* Test your code against `outages.reference_runs` (4 base runs and 42 outages).
* Take Benicia out of PADD 5 for runs after April 2026. EIA's list of 1 January still counts it.
* EIA seems to have dropped an idle East Coast crude unit in August 2026. This is our inference, so it has its own list: `blending.unconfirmed_capacity_changes`.
* The mark `verified` means that the second researcher opened the source and the record agrees with it. Records with `added_on` are new, and nobody else has checked them.
* Let the user edit every assumption. Read `simplifications` for what the model leaves out.
