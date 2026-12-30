# Architecture: how BARREL is built, and how you can check it

BARREL turns public data on the US oil market into balances, prices, signals and forecasts, and answers "what if" questions about outages, routes and refineries. It runs on your own computer, as three programs that share one folder of files:

* A **refresh** downloads public files, checks them and publishes them as one complete *dataset*.
* **Training** fits the models to that dataset and tests them.
* A local **web server** reads both, calculates, and shows the results in your browser.

There is no database server, no cloud service and no login. The programs are in Python (pandas, FastAPI), the interface in TypeScript (React, three.js).

The same program also makes a [public website](#the-public-website), which needs no server at all. The other sections describe BARREL on your own computer.

Four rules let you check the figures:

1. **New data goes live whole or not at all.** If the main file from EIA, the US Energy Information Administration, fails a critical check, the previous dataset stays in use.
2. **Figures carry a *data class*:** reported, derived (calculated from reported figures), estimated, forecast, scenario or unavailable. A figure missing at the source shows as `n/r` (not reported), not as zero.
3. **Figures lead back to EIA.** Click a published figure in a table, or a line of a balance, to see its source, conversion, formula and release time.
4. **A view of the past hides what was not yet public.** But its figures are today's: EIA *revises* some of them after their first release.

Read on in [DECISIONS.md](DECISIONS.md) (reasons for the choices), [METHODOLOGY.md](METHODOLOGY.md) (methods), [MODEL_VALIDATION.md](MODEL_VALIDATION.md) (tests of the models), [DATA_SOURCES.md](DATA_SOURCES.md) (sources), [DATA_DICTIONARY.md](DATA_DICTIONARY.md) (tables), [SCENARIO_ASSUMPTIONS.md](SCENARIO_ASSUMPTIONS.md) (what stands behind a "what if" answer) and [LIMITATIONS.md](LIMITATIONS.md) (weak points).

## The system in one picture

```mermaid
flowchart TB
  subgraph sources ["Public sources"]
    EIA["EIA: bulk files, API,<br/>refinery capacity report"]
    OTHER["NOAA: weather<br/>US Treasury: interest rates"]
    WARN["Live weather warnings<br/>and storms"]
  end
  subgraph refresh ["Refresh"]
    GET["Download, keep the<br/>last good copy"]
    CONVERT["Select series,<br/>convert units"]
    CHECK{"Critical checks<br/>passed?"}
  end
  subgraph files ["Files under data/"]
    RAW[("raw/<br/>source files")]
    CURATED[("curated/<br/>dataset versions")]
    VINTAGES[("vintages/<br/>copies of weekly figures")]
    MODELS[("models/<br/>models and their tests")]
    LEDGER[("ledger/<br/>estimates recorded<br/>before a report")]
    USER[("user/<br/>your prices, scenarios,<br/>watchlist and calls")]
    REFERENCE[("reference/<br/>transport costs, unit yields,<br/>gasoline rules, events")]
    GEO[("geo/<br/>map files")]
  end
  TRAIN["Training"]
  subgraph server ["Web server"]
    MEMORY["Dataset in memory,<br/>now or as of a date"]
    CALC["Calculations: balances, signals,<br/>refining, scenarios, network,<br/>replay. Stored models"]
    ASK["Assistant and<br/>morning brief"]
    API["Typed API<br/>and static files"]
  end
  BROWSER["Browser: screens, charts, map"]

  EIA --> GET
  OTHER --> GET
  GET --> RAW --> CONVERT --> CHECK
  CHECK -->|"yes: switch in one step"| CURATED
  CHECK -->|no| OLD["The old version stays live"]
  CURATED -->|"recent weeks"| VINTAGES --> CALC
  CURATED --> MEMORY --> CALC --> API --> BROWSER
  CURATED --> TRAIN --> MODELS --> CALC
  MODELS -->|"after a refresh"| LEDGER --> CALC
  USER --> CALC
  REFERENCE --> CALC
  CALC --> ASK --> API
  WARN --> API
  GEO --> API
```

In words: the refresh publishes dataset versions. The server loads the newest one, calculates and answers the browser. Training turns the same versions into models, which the server applies. Scenarios, the refinery model and the network model store nothing: they calculate on request, from the dataset and the reference files. The assistant and the morning brief only call the same calculations. After a refresh, BARREL writes its estimate of the next weekly report to the ledger.

## From a source file to a figure on the screen

This example follows East Coast distillate stocks for the week ending 18 December 2026, published on 23 December at 10:30 Eastern. Paths such as `store/raw.py` start in `backend/barrel/`.

1. **Download.** BARREL stores each new edition of EIA's bulk file as received, with address, time and checksum (`store/raw.py`).
2. **Select.** A list links EIA's series `PET.WDISTP11.W` to BARREL's name `W.stocks_end.DISTILLATE.P1` ([decision 2]). P1 is PADD 1, the East Coast, one of EIA's five reporting regions.
3. **Convert.** The published 27,488 thousand barrels becomes 27.488 million. The table keeps both (`ingest/normalize.py`).
4. **Check and publish.** Tables that pass the critical checks replace the old ones in one step (`ingest/checks.py`, `store/curated.py`).
5. **Calculate.** The server adds the weekly change and the five-year average, with unit, data class and source (`analytics/`, `api/`).
6. **Show.** The screen shows 27.5 MMbbl (million barrels). A click opens "Where this number comes from".

## What is stored, and how new data replaces old

All data is in files under `data/`. Tables are Parquet files, a common format for analysis ([decision 5]).

| Folder | Holds | How it changes |
|---|---|---|
| `raw/` | Source files as downloaded | The newest good copy stays |
| `curated/` | *Dataset versions*: complete sets of tables, with the results of their checks | Each published refresh adds one; the five newest stay |
| `vintages/` | *Vintages*: the last 70 weeks of weekly figures, as they stood at a refresh | Copies are added, never overwritten |
| `models/` | Fitted models, their descriptions and test results | Training replaces them; the two newest versions of each forecast model stay |
| `ledger/` | Estimates recorded before a weekly report, and their outcomes | Lines are added, never changed |
| `user/` | Prices that you import, saved scenarios, your watchlist, and your calls in the blind replay | Only you change it |
| `reference/`, `geo/` | Reference inputs: the list of series, release dates, transport costs, yields of refinery units, gasoline rules, events; map files | By scripts in `tools/`, or by hand |

A new version goes live like this. Only one refresh runs at a time.

1. The refresh writes all tables into a temporary folder. If EIA's main file fails a critical check, it deletes the folder and keeps the report on the checks.
2. Otherwise it gives the folder its final name, such as `v20261229T191651Z`. Then it replaces one small file, `CURRENT`, that names the live version.
3. The server reads `CURRENT` at every request and loads a new version when there is one. Requests already running finish on the old one.
4. Every answer names the dataset version behind it. When an open browser meets a new one, it reloads all figures on screen at once. A screen that asks for nothing checks every five minutes.

## Refresh, and what happens when something fails

On your own computer, you start a refresh with `./refresh.ps1`. There is no schedule, but the top bar says when a new report is due. EIA's bulk file holds the new week on the morning after a report. With a free EIA key, a refresh can add it at release time ([decision 11]).

| What goes wrong | What BARREL does |
|---|---|
| A download fails, or the file is unusable | Keeps the last good copy and names the source. The next refresh asks for it again |
| A secondary source fails, such as weather, refineries or interest rates | Keeps all old tables of that source, publishes the rest and prints a warning ([decision 10]) |
| The main EIA file fails a critical check | Publishes nothing |
| A step after the data fails, such as the fit of the fair-value models | Keeps the new data and the earlier result. The next refresh repeats the step (`training.py`) |
| EIA's API holds only part of a new week | Leaves the week out |
| The computer stops during a refresh | The old version is still live |
| There is no internet | Works from the files on disk |

Tests simulate these cases (`test_ingest.py`, `test_eia_api.py`, `test_training.py`). The refresh prints each failure, the top bar names it under "Data freshness", and the exit code tells a scheduler: see [How to refresh](DATA_SOURCES.md#how-to-refresh).

**Critical checks** mainly ask two questions. Does EIA still publish every series that the balances, the forecasts and the map need? And does each balance close, so that supply less use equals the change in stocks? On 29 December 2026, 99.9% of 9,648 monthly balances since 2010 closed within 10 thousand barrels. Below 95%, nothing is published. [DATA_SOURCES.md](DATA_SOURCES.md#eia-petroleum-file-pet) lists the checks on this file. Other checks only warn, and the top bar names those that fail.

**Figures that moved too far.** After the checks, the refresh compares the newest change of each needed series with its changes at the same time of year in the ten years before (`ingest/unusual.py`). It lists a change that misses the usual range by more than the width of that range, with the figure, the range and a link to the series. The list never stops a refresh: a hurricane moves a series as far as a misplaced digit does. It is printed after the refresh and stands on the screen "Data and methods", under "Checks".

**What the checks miss.** A wrong figure that looks usual passes. For imports and exports by country, the refresh only asks whether the series are still there.

**Logs.** BARREL writes one line of JSON for each request to the server (`data/work/logs/requests.jsonl`) and for each step of a refresh (`refresh.jsonl`): the time, the name, the duration and the result. A line never holds a question, the contents of a file or a key. The files stay on this computer, and each kind takes at most 8 MB (`store/journal.py`).

## Point in time: what was known on a date

A *point-in-time* view holds only what was public at a chosen moment. On screen it is the control "As of", in the API the parameter `as_of`. A date means the end of that day, Eastern time.

Every period has a release time: the recorded one, or else the rule of EIA's normal schedule. Where both exist, they name the same day in over 97% of weeks (`test_calendar.py`). `repo.view(as_of)` hides every period released later, in every table (`test_api_core.py`). Balances, averages, signals, forecasts, scenarios, the network and the refinery model all read through it. The blind replay builds many weeks at once, so it has rules of its own. A test changes everything that came out later and checks that nothing on the screen moves (`test_replay.py`).

**The forecasts do not look ahead.** A model learns only from inputs and outcomes that were public at the time. A test checks sample weeks: inputs built from all data must equal inputs built from data cut off at the time of the forecast. [MODEL_VALIDATION.md](MODEL_VALIDATION.md#1-how-the-tests-work) lists this test and the others like it. A weekly forecast for a past date comes from the stored test, so its model had seen no later data.

The view has limits:

* **No first-published figures.** EIA closes its archive of old reports to automated tools ([decision 4]), so all model tests use revised figures. BARREL has kept its own vintages since 29 December 2026, but only to list revisions and to score recorded estimates.
* **One edition only.** A view of the past uses the newest refinery list and the newest EIA outlook, the source of crude output by basin. The answer from the API says so. Transport costs and the yields of refinery units also exist for one date only, and the network and the marginal barrel say so. Events and gasoline rules carry their own dates, so a view of the past hides those that came later. The results of the checks always describe the whole dataset.
* **One weak spot.** Some release times are assumed ([LIMITATIONS.md](LIMITATIONS.md#2-delays-and-revisions) says which).

## Lineage: where a figure comes from

*Lineage* is the path from a figure back to its source. A published EIA figure and each line of a balance carry a short reference:

```text
series:W.stocks_end.DISTILLATE.P1@2026-12-18               one published figure
balance:M.GASOLINE.P1.refinery_production@2026-09-30~avg   one line of a balance, five-year average
```

A click sends it to `/api/lineage`. The side panel then shows the published value, conversion, formula, release time and dataset version, with a link to EIA's series. Each input of a formula has its own reference, so you can follow it down to the source.

The balance on screen and its explanation come from the same code. A test compares them for every line of a gasoline balance (`test_api_core.py`). Other calculated figures, such as a price spread, show their formula and inputs. Model results state their method. A "what if" answer lists every assumption with its low, central and high value, its class and its source, and ranks those that move the result most.

## Models are trained apart from the application

No request trains a forecast. `./train.ps1` does it in four stages: forecasts, the *nowcast* (an estimate of the next weekly report), fair value of the New York to Gulf Coast diesel spread, and market signals. All models of one stage go live together, when the stage has finished. If it breaks off, none does, and the earlier ones stay in use. The other stages are not affected. New nowcast models start with the first report that has no estimate in the ledger yet. The last step writes [MODEL_VALIDATION.md](MODEL_VALIDATION.md) again.

A refresh does not retrain the forecasts: the server applies the stored models to the new data. After new EIA data or new weather, the refresh also fits fair value again and writes the nowcast to the ledger. Then it checks whether any model needs training, fair value and the signals included (`training.py`).

* **Tested on later years.** Forecast methods were chosen on 2015 to 2021 and tested from 2022. Where a weekly forecast did not beat the best simple rule by at least 2% in the earlier years, BARREL shows the rule. Some test results were known before the final choice, which makes them weaker evidence. [MODEL_VALIDATION.md](MODEL_VALIDATION.md) gives all results.
* **Stored with the evidence.** Each forecast model has a *model card*: dataset version, last week of data, settings, test years, errors, package versions and a fingerprint of the code. The model check says when the code or a package has changed since. Weekly forecasts and nowcasts also keep every test forecast.
* **Not fully repeatable.** Random seeds and package versions are fixed. But BARREL keeps only five dataset versions, so an older model cannot be rebuilt from identical data.
* **No track record yet.** The ledger keeps nowcasts that were written down before the report. On 29 December 2026 it held the first 30, none with an outcome. The lines are chained with hashes, so a later change to a line shows. If somebody rewrites the whole ledger, only a fingerprint kept elsewhere shows it (`test_ledger.py`).

## The interface

| Group | Screens |
|---|---|
| Market | Overview with the morning brief, Physical map, Supply and demand, Physical flows, Inventories, Refineries, Prices and arbitrage |
| Analysis | Forecasts, Scenarios with reverse stress tests, Marginal barrel with the network, Market signals, Gasoline specifications, Historical replay with the autopsy |
| Tools | Research assistant, Data and methods. On the public website also "About this site" |

Product, region, period, "As of" date and screen settings live in the web address, so a link restores the view. A screen loads when you first open it. If one breaks, the others keep working. One component kit supplies the panels, tables, controls and charts (ECharts), and one module formats their numbers.

**Map.** One three.js engine draws the United States in four modes: Hex World, Terminal, Fundamentals and Flows ([decision 12]). One table lists every layer, the modes that show it and, for data, whether the drawing is observed, estimated or illustrative (`frontend/src/map/engine/layers.ts`).

**Contract with the server.** The server declares its answers as Pydantic models, and `npm run types` turns them into TypeScript types. A screen that uses a dropped field then fails the type check ([decision 8]). The file with the types holds a fingerprint of the API. If the server has changed since, a test fails and names the command to run (`test_api_contract.py`).

## The public website

The website shows BARREL without a server. It is a folder of finished files on GitHub Pages or Cloudflare. GitHub's computers look for new figures every day, several times around a weekly report, and then make a new one. The code is in `tools/site/`, and [docs/OPERATIONS.md](docs/OPERATIONS.md) explains how to run it.

```mermaid
flowchart TB
  SOURCES["EIA, NOAA,<br/>US Treasury"]
  subgraph actions ["GitHub Actions"]
    LOOK{"Every day:<br/>new figures?"}
    REFRESH["Refresh, checks,<br/>forecasts"]
    PUBLIC["Public data,<br/>without prices that<br/>belong to others"]
    BUILD["Build the site and<br/>test it in a browser"]
  end
  RECORDS[("Repository:<br/>weekly copies, estimates")]
  RELEASES[("Releases: the five<br/>newest datasets")]
  subgraph site ["The website: files only"]
    SAVED["Saved answers to<br/>the usual questions"]
    ENGINE["Engine: Python,<br/>BARREL's calculations,<br/>public data"]
  end
  VISITOR["Visitor's browser"]

  SOURCES --> LOOK
  LOOK -->|yes| REFRESH --> PUBLIC --> BUILD
  REFRESH --> RECORDS
  BUILD -->|"every test passed"| RELEASES --> site
  LOOK -->|"no: only the date of<br/>the last look changes"| site
  SAVED -->|"at once"| VISITOR
  ENGINE -->|"for a question that<br/>nobody has saved"| VISITOR
```

* **One program, two editions.** The *full* edition runs on your computer and has everything. The *public* edition leaves out what BARREL may not pass on, above all spot and futures prices. `data/reference/redistribution.json` has a rule for each series and file, with the page that proves it. A new file without a rule stops the build.
* **Saved answers.** Before each publication, the application answers the questions that a reader is likely to ask: each screen, product and region at the latest date (`tools/site/requests.json`). So the first picture needs no calculation.
* **The engine.** A scenario with your own figures, or a date in the past, was not saved. For those the page loads Python ([Pyodide](https://pyodide.org)) with BARREL's own code, and the browser does the work (`backend/barrel/web.py`, `frontend/src/engine/`). No calculation is written a second time in another language. A test asks both the server and the engine, and every figure must agree (`tools/site/engine_test.py`).
* **Publication comes last.** If a download, a critical check or a test fails, the old site stays and the owner gets a message. The top bar says when BARREL last looked at EIA.
* **What you enter stays in your browser:** scenarios, your watchlist and imported prices. *Copy link* on the screen *Scenarios* puts a scenario of your own into a web address. It stands behind the `#`, and a browser sends that part to nobody. The page asks no other host for anything, sets no cookies and does not count its visitors.

## Speed and memory

The data is small: about 3 million rows in 12 tables, under 20 MB on disk (29 December 2026). So the server keeps the EIA series in memory instead of querying a database. It remembers recent results until a new version arrives, and then forgets them all.

`tools/measure_api.py` makes 2,000 varied calls, as a team does in a day. On 30 December 2026, on a busy laptop, the server took 148 MB at the start and 576 MB at most. To repeat a call took 0.02 seconds of work in most cases. Three rules keep it so (`test_caches.py`):

* **Every cache has a limit** that suits the weight of its entries. Finished answers are kept packed, just as the browser gets them, so there is room for many. Of the heavy results in between, the server keeps few.
* **What everybody reads is there once.** For example, all forecasts and scenarios share the 10 MB of daily weather.
* **Free memory goes back to Windows** after every 25 answers.

The first call of a calculation takes longer: 0.6 seconds of work on average, and 3.5 for the morning brief. A scenario with its 500 random runs took 0.4 to 2.7 seconds, a reverse stress test at most 0.4, and the network model 1.7. BARREL prepares the brief and the other screens that people usually open next, as soon as it starts and after each refresh (`NEXT` in `api/main.py`).

## Security

* **This computer only.** By default the server listens on `127.0.0.1`. It refuses other host names, and changes sent from other sites. It has no login, so do not open it to a network.
* **No outside code.** Requests carry typed values such as a product or a date. There is no SQL, and the server never runs text it receives. A question to the assistant is only compared with word lists. A tool gets names from those lists, numbers and dates. Stored models are plain data, which cannot run code.
* **Secrets.** The optional EIA key lives in `.env`, outside version control. BARREL keeps it out of its file lists and error messages (`test_ingest.py`).
* **Untrusted files.** Every download has a size limit and a content check. A price file is saved only if every line is valid.
* **Outgoing traffic.** As supplied, the server contacts only the US weather and hurricane services. If you connect a language model to the assistant, your question and the list of tools go to the address that you set. It is off otherwise. The refresh contacts the public sources. Your prices never leave the computer.
* **Before a publication,** `tools/audit_public.py` looks for keys, private names and closed prices in the files, in their history and in the finished site. [SECURITY.md](SECURITY.md) says how to report a problem.

## Tests

`./test.ps1` runs the backend tests, the type check and the interface tests. With `-Browser` it also tests in a real browser. GitHub runs the tests after each change, without those that need the real dataset. Some backend tests use the live dataset, for example to confirm that real balances close (`test_balances.py`), or to run five past refinery losses again (`test_scenario_history.py`). Every scenario rebuilds its closing stocks from the balance lines, and every solution of the network is checked without the solver. Made-up market data appears only in tests and on test pages for developers.

## What would change at a trading house

| Subject | Today | In production |
|---|---|---|
| Users | One user, no login | Company sign-on, roles, a record of who did what |
| Data | Public sources, prices you import | Licensed prices, cargo and terminal data; [open rights](DATA_SOURCES.md#settle-before-commercial-use) settled |
| Refresh | Started by a person. Only the public website has a schedule and an alert | Scheduled at release times, with an alert if it fails |
| History | Latest source file, five dataset versions, vintages from December 2026 | Every file and version; earlier vintages from a supplier |
| Models | Trained by hand; ledger on the same computer | Scheduled training with approval; a ledger that nobody can rewrite |
| "What if" work | Saved on one computer | Shared scenarios and calls, with a record of who changed which assumption |
| Assistant | Fixed rules | The company's own language model may choose the tools |
| Operations | One server on one Windows computer, console messages | Several servers on shared storage, central logs |

**Example: a licensed price feed.** Today you import such prices as a file, on the screen "Prices and arbitrage". An automatic feed needs a function that fetches the file and writes its tables, and one line in `STAGES` (`ingest/build.py`). The rules for downloads, failures and publishing then apply. If the table has a column `known_at`, views of the past respect it. The licence goes into `data/reference/dataset_registry.json`. No screen shows the feed until an answer of the API reads its table. BARREL cannot limit who sees which source.

## Where things are

```text
backend/barrel/
  core/          products, regions, units, data classes, release calendar
  connectors/    one module for each source
  ingest/        the refresh: stages, conversion, checks
  store/         raw files, dataset versions, the dataset in memory, the two editions
  analytics/     balances, seasonal comparison, flows, signals, prices, lineage
  forecasting/   inputs, models, tests, model registry, nowcast, ledger, monitoring
  refining/      refineries, the process model, margins
  scenario/      scenarios, reverse stress tests, the network model, the marginal barrel
  assistant/     questions in plain words, answered by fixed tools
  api/           the server, its answer models, one router for each subject
  web.py         the same server inside a web browser, for the public website
  config.py      settings, and where files live
backend/tests/   backend tests
frontend/src/
  app/           top bar, navigation, side panel, shared state
  workspaces/    one folder for each screen
  ui/, charts/   the component kit
  map/           the map engine and its layers
  api/           generated types, calls to the server, saved answers of the website
  engine/        Python in the browser, for the public website
data/            all data that BARREL reads or writes; work/ holds logs
tools/           scripts for reference data, map files, documents and packages; browser tests
tools/site/      the public website and its daily update
.github/         the workflows that test, update and publish
docs/            guides for developers and for the owner of the website, design rules, research notes
*.ps1            start, refresh, train, test, package
```

[decision 2]: DECISIONS.md#2-an-explicit-reviewable-series-map
[decision 4]: DECISIONS.md#4-the-weekly-report-archive-is-not-crawled
[decision 5]: DECISIONS.md#5-parquet-files-and-an-atomic-pointer-instead-of-a-database-file
[decision 8]: DECISIONS.md#8-response-models-generate-the-browsers-types
[decision 10]: DECISIONS.md#10-each-data-source-is-all-or-nothing
[decision 11]: DECISIONS.md#11-eias-api-adds-only-the-newest-week
[decision 12]: DECISIONS.md#12-one-threejs-engine-draws-all-four-map-modes
