# Check of the refining file

A second researcher checked `refining_process.json` on 29 December 2026. Each record counted as wrong until its source agreed.

## What I checked

- **Records.** All 1,200 that rest on a source. 1,099 agreed and 90 needed a correction. 11 lacked support and are now assumptions. I deleted none.
- **Sources.** I opened all 56 again and added 12.
- **Model.** I reran the researcher's model with the corrected numbers. The draft refinery module gives the same results in all 46 test runs.
- **Estimates.** The other 588 entries are assumptions or model output.

The mark `verified` means that a record agrees with its source. Six new records carry `added_on` instead: nobody else has checked them.

## What I changed

- **Crudes.** Residue carbon sets the coke yield. For five crudes it now comes from the assay. Sweet reserve crude has 17.5%, not 11.9%.
- **Maya.** The split between vacuum gasoil and residue is now an assumption.
- **Zeros.** Nine feeds that EIA does not report had shown zero. They are now assumptions.
- **Fuel limits.** I added the 2026 EPA waivers and the gasoline law of 23 December 2026. Jet fuel may hold 25% aromatics, not 30%.
- **Benicia.** EIA stopped counting it in March 2026.
- **Port Arthur.** The diesel hydrotreater was still under repair on 22 October 2026.
- **Units.** Alkylation energy is per barrel of product, not feed.
- **Costs.** Notes on three companies say what each figure covers.

## What still worries me

- **Crude cuts.** How far a plant cuts crude in an outage drives the loss of jet fuel and diesel. Most of these are judgement.
- **Model gaps.** It fails in New Mexico and is weak in other small districts. It makes 3.5 barrels of fuel gas per 100 of crude, where EIA reports 5.1.
- **East Coast.** EIA seems to have dropped an idle crude unit in August 2026. That is our inference, so it has its own list. Do not show the site as closed.
- **Dates to watch.** The Texas and Alaska diesel waivers end on 12 January 2027, unless EPA renews them. The federal rule text does not show the new gasoline law yet.
- **Old data.** Unit costs and energy use date from about 2007.
- **Tests.** Some model figures moved slightly. Retest any code that used the old file.
