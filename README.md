# BARREL

BARREL shows the physical oil market of the United States as one connected system: refineries, pipelines, storage, regional balances and the flows between regions. It is made for people who trade physical oil or study the market, and it uses public data only, most of it from the US Energy Information Administration (EIA).

![A dark map of the United States made of hexagons. Tanks show distillate stocks by region, refineries glow along the Gulf Coast, and a broad band of product runs from there to the East Coast.](docs/screenshots/map.webp)

**Website:** <https://tejasb99.github.io/barrel/> needs no account and no key. It opens with the first publication, which is still to come. Until then, [run BARREL on your own computer](#install).

## Five things to try

1. **Follow the barrels.** Open *Supply and demand* for East Coast distillate, which is diesel and heating oil. It shows every line from opening to closing stocks, and what is left over. Click a figure to see EIA's series, the published value, the conversion and the day it came out.
2. **Fly over the market.** The *Physical map* has four modes: a world of hexagons, a plain map, shaded regions and flows. Each refinery stands at its real place and is built from the units that it reports.
3. **Stop a refinery.** *Scenarios* opens with a refinery of 300 thousand barrels a day on the Gulf Coast that stops for two weeks. Choose *Gasoline* in the top bar. See how far East Coast stocks fall below the path without the outage, on which day the gap is largest, and which barrels could replace the lost ones. Then change the size or the length.
4. **Look back without hindsight.** *Historical replay* opens on 30 August 2017, a few days after Hurricane Harvey reached Texas. It shows only what was public on that day, so its newest weekly figures are those of 25 August. *Play* moves on week by week.
5. **Check the forecaster.** *Forecasts* has an estimate of the next EIA report with its range. Beside it stand the past misses, and those of simple rules.

| | |
|---|---|
| ![The monthly balance of East Coast distillate as a table, with charts of stocks below](docs/screenshots/balance.webp) **Supply and demand** | ![A Gulf Coast refinery outage and its effect on East Coast gasoline stocks](docs/screenshots/scenarios.webp) **Scenarios** |
| ![Estimates of the next EIA report with their ranges and past misses](docs/screenshots/forecasts.webp) **Forecasts** | ![A diagram of the streams between the units of a refinery](docs/screenshots/refineries.webp) **Refinery process model** |
| ![A flow diagram: where East Coast distillate comes from and where it goes](docs/screenshots/flows.webp) **Physical flows** | ![Summer limits on gasoline vapor pressure by area](docs/screenshots/specifications.webp) **Gasoline specifications** |

## The screens

| Screen | The question it answers |
|---|---|
| **Overview** | What did the last report change, and which region is furthest from normal? It also holds your watchlist and a brief to print |
| **Physical map** | Where are the refineries, the pipelines, the stocks and the movements between them? |
| **Supply and demand** | How did a region get from its opening to its closing stocks? |
| **Physical flows** | Who supplies whom, and by pipeline, ship or rail? |
| **Inventories** | How unusual are stocks for the time of year? |
| **Refineries** | What can a plant make, what does a stopped unit cost, and what is left as margin? |
| **Prices and arbitrage** | Does it pay to move a barrel, after the costs that you enter? |
| **Forecasts** | What will the next report say, and how good were past estimates? |
| **Scenarios** | What does an outage, a delay or a cold week do to stocks, and what would make up for it? |
| **Marginal barrel** | Where does the next barrel come from, what does it cost on arrival, and when is it there? |
| **Market signals** | Which market is tight, which figures are unusual, and which past weeks were similar? |
| **Gasoline specifications** | Which gasoline may be sold where, and on which day does that change? |
| **Historical replay** | What did people know in a past week, and what came next? |
| **Research assistant** | Your own question in plain words. Fixed tools answer it, with a link to each source |
| **Data and methods** | Where does a figure come from, how old is it, and which checks did it pass? |

## What is real, and what is assumed

A letter on each panel says how its figures came about:

| Letter | Meaning |
|---|---|
| **R**, reported | A public source published it |
| **D**, derived | Fixed arithmetic on reported figures |
| **E**, estimated | The result of a model or a stand-in, such as demand by state |
| **F**, forecast | A statement about the future, from a model with a tested record |
| **S**, scenario | An assumption that you control, or a result that rests on one |
| **U**, unavailable | No public source has it. BARREL says so and does not guess |

* A missing figure shows as `n/r`, not reported. It never shows as zero.
* The state of a refinery is "unknown", unless a public source of the last 45 days says otherwise.
* Two in three transport costs are assumptions, among them those of every ship and barge. Each one states its reason, and you can change it on the screen *Marginal barrel*.
* Refineries, ports and terminals stand at their real positions, and pipelines follow EIA's general routes of 2020. Ships, the paths between regions and the arrangement of a plant are drawings, and the legend with its notes says so.

## Limits

* **Regions by week.** EIA publishes weekly demand and exports for the whole country only. A weekly balance of a region therefore has one line that BARREL works out from the others.
* **Single assets.** No public source reports what one pipeline, terminal or ship carries. BARREL leaves such figures out.
* **Revised history.** A view of the past hides what was not yet public. But the figures in it are today's, because EIA's first versions are closed to automated tools.
* **Forecasts.** They were tested on past data. Most beat simple rules, by a modest margin. Nothing is proven live yet. The model for the price of diesel in New York against the Gulf Coast does not beat the last known price, and BARREL says so.
* **Prices.** Spot and futures prices belong to private companies. The website leaves them out. Your own copy downloads them from EIA for your own use.

[LIMITATIONS.md](LIMITATIONS.md) says how large each effect is. BARREL is no advice to trade.

## Install

You need Windows 10 or 11, Python 3.13, [Node.js 22.12 or newer](https://nodejs.org/) and about 1.2 GB of disk space. You need no key and no account.

**Take Python 3.13 or 3.12, not a newer one.** One package that BARREL uses has no ready-made file for Python 3.14 or later (checked on 30 December 2026). [Python's page for Windows](https://www.python.org/downloads/windows/) has the older versions, or type `winget install Python.Python.3.13`. BARREL looks for 3.13 first, so a newer Python may stay on your computer.

```powershell
git clone https://github.com/TejasB99/barrel.git
cd barrel
.\start.cmd
```

Without Git, choose *Code* and *Download ZIP* on GitHub, unpack the file and double-click `start.cmd`.

**The first start** took 19 minutes on a busy laptop. It installs everything inside the project folder, builds the interface, downloads about 76 MB of public data and checks them. Then BARREL opens in your browser. It listens only to your own computer. Nothing that you enter leaves it, unless you connect a language model to the assistant yourself. To stop BARREL, press Ctrl+C in the window.

| You want to | Do this |
|---|---|
| Start it again | `.\start.cmd` |
| Get the newest figures | Click *Refresh data* on the screen *Data and methods*, or run `.\refresh.cmd`. BARREL can stay open |
| Get a new week on Wednesday, not Thursday | Copy `.env.example` to `.env` and add a [free EIA key](https://www.eia.gov/opendata/register.php) |
| Train the models on one more year, each January | `.\train.cmd`, up to an hour. Trained models come with the code, so you can start without this step |
| Take BARREL to a computer without Node.js | `./package.ps1` puts one zip file into `output/package`, about 76 MB. The other computer needs Python 3.13, and the internet for the first start. The file holds market prices of others, so read its `DATA_NOTICE.txt` before you pass it on |
| Run the tests | `./test.ps1` |

If Windows does not allow the scripts that end in `.ps1`, type `Set-ExecutionPolicy -Scope Process Bypass -Force` first. This holds for the open window only.

The scripts are for Windows. [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md#on-linux-or-macos) has the commands for Linux and macOS.

## How it works

```mermaid
flowchart LR
  SOURCES["Public files of<br/>EIA, NOAA and<br/>the US Treasury"] --> CHECK{"Refresh:<br/>critical checks<br/>passed?"}
  CHECK -->|yes| DATA[("One complete<br/>dataset")]
  CHECK -->|no| OLD["The last good<br/>dataset stays"]
  DATA --> TRAIN["Training, tested<br/>on later years"] --> MODELS[("Models and<br/>their tests")]
  DATA --> CALC["Calculations:<br/>balances, flows,<br/>refining, scenarios,<br/>signals"]
  MODELS --> CALC
  CALC --> LOCAL["Your computer:<br/>local server and browser"]
  CALC --> SITE["Website:<br/>saved answers, and<br/>the same code in the<br/>visitor's browser"]
```

New data goes live only when it passes every critical check. Otherwise the last good dataset stays in use. The server calculates and the screen shows, so a figure and its explanation come from the same code. [ARCHITECTURE.md](ARCHITECTURE.md) explains the parts.

## State of the project

<!-- facts: tools/readme_facts.py writes this table -->

On 30 December 2026:

| Part | State | How to check it |
|---|---|---|
| Local application | Every screen opens and works. The research assistant can still misread a question about a refinery that stops. Ask it on the screen *Scenarios* | `.\start.cmd` |
| Data | 49 of 50 checks pass. Only a warning is left: "refinery list still matches the latest monthly capacity". 99.90% of 9,648 monthly balances close within rounding. A first start runs fewer checks, because some compare with an earlier dataset | *Data and methods*, tab *Checks* |
| Forecasts | Trained, and tested on later years. The live record began on 29 December 2026: 30 estimates, none with an outcome yet | [MODEL_VALIDATION.md](MODEL_VALIDATION.md) |
| Tests | All 1,489 tests of the interface pass. Of those of the calculations and the server, 4,532 passed and 14 failed in the last full run, in parts that were being changed | `./test.ps1` |
| Website and daily update | Built and tested on one computer, not published yet | [docs/OPERATIONS.md](docs/OPERATIONS.md) |

<!-- end of facts -->

## Documents

| Question | Document |
|---|---|
| How is each figure calculated? | [METHODOLOGY.md](METHODOLOGY.md) |
| How good are the models? | [MODEL_VALIDATION.md](MODEL_VALIDATION.md) |
| Where does the data come from, and may I use it? | [DATA_SOURCES.md](DATA_SOURCES.md) |
| What exists for each product and region? | [DATA_COVERAGE.md](DATA_COVERAGE.md), [DATA_DICTIONARY.md](DATA_DICTIONARY.md) |
| What can go wrong? | [LIMITATIONS.md](LIMITATIONS.md) |
| What do scenarios, refineries and routes assume? | [SCENARIO_ASSUMPTIONS.md](SCENARIO_ASSUMPTIONS.md) |
| Why is it built this way? | [ARCHITECTURE.md](ARCHITECTURE.md), [DECISIONS.md](DECISIONS.md) |
| How does the website stay up to date? | [docs/OPERATIONS.md](docs/OPERATIONS.md) |
| What would a next version add? | [ROADMAP.md](ROADMAP.md) |
| How can I help? | [CONTRIBUTING.md](CONTRIBUTING.md), [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) |
| Where do I report a security problem? | [SECURITY.md](SECURITY.md) |

## Licence and thanks

Most figures come from the U.S. Energy Information Administration (EIA), the weather from NOAA and the interest rates from the US Treasury. [DATA_SOURCES.md](DATA_SOURCES.md) has the licence and the credit of each source.

BARREL's code and documents are under the [MIT licence](LICENSE). Data, fonts and libraries keep their own terms: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) lists them all. EIA, NOAA and the other publishers do not endorse BARREL.

The idea of a hexagon map came from [usaciv](https://karpathy.ai/usaciv/) by Andrej Karpathy. BARREL contains none of its code, data or artwork.
