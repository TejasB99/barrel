# Developer guide

This page is for people who want to change BARREL. It says how to run it from the source, where things are and which rules the code follows. [ARCHITECTURE.md](../ARCHITECTURE.md) explains how the parts work together, and [CONTRIBUTING.md](../CONTRIBUTING.md) how to hand in a change.

**Contents:** [Run it from the source](#run-it-from-the-source) · [Where things are](#where-things-are) · [Data](#data) · [Time](#time) · [Calculations](#calculations) · [Server](#server) · [The same code in a browser](#the-same-code-in-a-browser) · [Interface](#interface) · [Tests](#tests) · [Tools](#tools)

## Run it from the source

First run `./start.ps1` once, as the [README](../README.md#install) says. It creates the Python environment `.venv`, installs the packages and downloads the data.

```powershell
python tools/dev.py             # the server on port 8787 and the interface on port 5173, which reloads after each change
python tools/dev.py restart     # after a change to the Python code
```

Open <http://127.0.0.1:5173>. After a change to the API, run `npm run types` in `frontend/`. It writes the TypeScript types again. The first time, it needs `npm install --prefix tools/typegen`.

### On Linux or macOS

The `.ps1` scripts are for Windows. These commands do the same. GitHub runs the tests on Linux after each change.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock.txt
(cd frontend && npm ci && npm run build)
cd backend
../.venv/bin/python -m barrel.ingest.build      # downloads and checks the data, about 76 MB
../.venv/bin/python -m barrel.api.main --open   # http://127.0.0.1:8787
```

## Where things are

```text
backend/barrel/
  core/                products, regions, units, data classes, release calendar
  connectors/          one module for each public source
  ingest/              the refresh: stages, conversion, checks
  store/               downloads, dataset versions, the dataset in memory, the two editions
  analytics/           balances, seasons, flows, signals, prices, events, lineage
  forecasting/         models, their tests, the nowcast, the ledger, monitoring
  refining/            refineries, the process model, margins
  scenario/            scenarios, reverse stress tests, the network model, the marginal barrel
  assistant/           questions in plain words, answered by fixed tools
  api/                 the server: one router for each subject
backend/tests/         tests of the calculations and the server
frontend/src/          the interface: app, workspaces, ui, charts, map, api
tools/                 developer tools, builders of the map and the reference files, browser tests
tools/site/            the public website and its daily update
data/reference/        facts collected by hand, each with its source
data/geo/              map files
data/models/           trained models with their test results
data/vintages/, data/ledger/   weekly copies of EIA's figures, and estimates written down before a report
```

`data/raw`, `data/curated`, `data/user` and `data/work` stay on your computer. Git ignores them.

## Data

**A download** goes through `RawStore`. It asks the server whether the file has changed, writes it in one step and falls back to the last good copy. Always give it a `check` that raises an error if the content is not what you expect.

```python
f = ctx.raw.fetch("noaa_cpc", "heating_2025.txt", url, check=my_check)
ctx.used(f)                                         # writes down which file the tables came from
```

**A new source** is a function `ingest(ctx)` that writes tables with `ctx.build.write(name, df)` and records its checks with `ctx.build.check(...)`. Add it to `STAGES` in `ingest/build.py`, and test it alone with `python -m barrel.ingest.build --only NAME`. Then describe the source in two files:

1. `data/reference/dataset_registry.json`: publisher, address, licence, a quotation from the licence page, credit.
2. `data/reference/redistribution.json`: may BARREL pass it on? Without a rule, the website leaves it out and its build stops. A map file needs a source in the public domain, in `data/geo/manifest.json`.

**A series** has a key of four or five parts: frequency, component, product, region and sometimes a partner.

| Key | Meaning |
|---|---|
| `W.stocks_end.DISTILLATE.P1` | Weekly distillate stocks on the East Coast |
| `M.net_receipts.GASOLINE_BC.P1` | Monthly net receipts of blending components from other regions |
| `M.move_pipeline.DISTILLATE.P1.P3` | Arrivals by pipeline **in P1 from P3** |
| `M.imports_from.GASOLINE_BC.P1.Netherlands` | Imports into P1 from the Netherlands |

The frequencies are `D`, `W`, `M` and `A`. A weekly period is the Friday on which the week ends. A monthly period is the last day of the month. [DATA_DICTIONARY.md](../DATA_DICTIONARY.md) lists every component, product and region.

## Time

`core/calendar.py` knows when each figure became public.

* `release_for(freq, period)` gives that time, and how well it is known, such as `confirmed` or `rule`. Show the reader the words for it. Never write "confirmed" for all of them.
* `repo.view(as_of)` hides every period that came out later. Read data only through the `Repo` that a function receives, and a view of the past works by itself.
* `season_week(index)` gives a day its place between 1 and 52 in the year. There is no week 53.

EIA closes its archive of past reports to automated tools. So a view of the past shows today's figures with the original release dates, and says so.

## Calculations

* A function in `analytics/` takes a `Repo` first and returns a dataclass, a table or a plain dict. It never imports FastAPI.
* Flows are in thousand barrels a day (kb/d), stocks in million barrels (MMbbl). Divide a monthly total by the real number of days in the month.
* A missing figure stays missing. Do not turn it into zero.
* Every result has a data class. Two rules are easy to forget: the sum of two published series is derived, not reported, and a regional average is never one refinery's own figure.
* `get_balance(repo, product, region, "M")` in `analytics/balances.py` returns a balance. Copy the style of this module and of `test_balances.py`.
* Say in plain words what a method does and where it fails. Put that text into the answer, so that the screen can show it.

## Server

* Each subject has one file in `api/routers/` with a `router`. `api/main.py` finds it by itself.
* Declare a response model for every endpoint. The interface gets its types from it.
* Take the dataset as `repo: RepoAt`. That adds the parameter `as_of` and names the dataset version in the answer.
* Give every number its unit and its data class, and a `ref` if it leads back to a source: `series_ref(key, period)` or `balance_ref(b, row, period)`.
* Raise `ValueError` for a wrong request and `LookupError` for something that does not exist. The message reaches the reader, so write it for them.
* The first answer should take less than 1.5 seconds and the next ones less than 0.1. `@memo()` from `api/deps.py` remembers results.

## Two editions

The public website may not show spot and futures prices. So the program knows two editions, *full* and *public*, and `/api/meta` says which one runs. To see the public one on your computer, make its data and start a second server from the folder `backend`:

```bash
./.venv/Scripts/python.exe -X utf8 tools/site/public_data.py --out output/public-data
cd backend
BARREL_DATA_DIR=../output/public-data BARREL_EDITION=public ../.venv/Scripts/python.exe -m barrel.api.main --port 8790
```

* **No price must never mean an error or an empty panel.** `repo.edition` tells a calculation that the prices are left out. It then takes one of EIA's averages from `analytics/outlook_prices.py`, waits for a price that the reader types, or raises `left_out()` from `store/edition.py`. That gives the sentence and the page of EIA, and the interface shows both.
* **Say which price it is.** An average for the country in one month is not a price at a hub.
* **A model that reads prices** is worked out beforehand: `forecasting/worked_out.py`.
* **Before a publication** `tools/site/check_public.py FOLDER` searches a finished site, or a public data folder, for closed series and figures. It needs the full dataset, because it looks for the real prices.

## The same code in a browser

On the public website, everything from `analytics/` to `api/` runs in the reader's browser. `barrel/web.py` answers there. A browser has one thread, no network for Python, no pyarrow, and pandas 3 where your computer has pandas 2. So:

* Read a table with `read_table` from `store/frames.py`, or through the `Repo`. `pd.read_parquet` does not work there.
* Ask `core/host.py` for a thread. In a browser it does the work at once, or not at all if the work is only a head start.
* Import `httpx`, `openpyxl`, `pyarrow` and other large packages inside the function that needs them. SciPy and Shapely then load when that function runs, and nobody else waits for them.
* Do not change an array that came out of a table. Write `known = known & other`, not `known &= other`: pandas 3 hands out arrays that cannot be changed.
* A tie must fall the same way everywhere. Sort with `kind="stable"` or add a second column, and round to nine decimals before you count values as equal.

`python tools/site/engine_test.py SITE --data PUBLIC_DATA` asks the server and the browser the same questions, for every endpoint, and compares every figure. It takes its questions from `tools/api_calls.py`, so a new endpoint takes part by itself.

## The website

```bash
python tools/site/build_site.py --out output/site      # everything. Half an hour or more, most of it for the saved answers
python tools/site/serve.py output/site                 # look at it, served by the rules of Cloudflare
python tools/site/visit.py output/site                 # open every screen as a visitor does. Needs Playwright
```

* **After a change of the interface**, `build_site.py --only interface` is enough and takes seconds.
* **A screen that asks for something new as it opens, or at the first click on a tab or switch,** needs a line in `tools/site/requests.json`. Without it, each visitor waits for the engine, about 21 MB. `visit.py` names such requests. Add a new tab or switch to `CLICKS` in that file.
* **In a sub-folder, as on GitHub Pages:** add `--base barrel` to all three commands, and `--host github` to the last two.

## Interface

Read [DESIGN.md](DESIGN.md) before you change a screen, [HEX_WORLD_SPEC.md](HEX_WORLD_SPEC.md) before you change the map, and [frontend/src/ui/README.md](../frontend/src/ui/README.md) for the list of components.

* The server calculates and the screen shows. No calculation belongs in a component.
* A screen is a folder in `src/workspaces/` with `meta.ts` and `index.tsx`. The navigation finds it by itself.
* Product, region, date and scenario are shared state. They live in the address, so every view can be saved as a link.

## Tests

| Command | What it tests |
|---|---|
| `./test.ps1` | Calculations, server, types and interface |
| `./test.ps1 -Browser` | The same, and the finished application in a real browser |
| `.venv/Scripts/python.exe -m pytest backend/tests/test_calendar.py` | One file |
| `npx vitest run` in `frontend/` | The interface |
| `python tools/browser_tests.py balance` | One screen in a browser. It needs Playwright |

* Test what a user of the figures would notice: accounts that close, units, the edge of a period, missing data, what was public when.
* Mark a test with `@pytest.mark.data` if it needs the downloaded dataset. Without data it is skipped.
* No test may use the internet. Made-up market data belongs in tests only.
* Do not write a real spot or futures price into a test. Let the test read it from the dataset.

## Tools

| Command | Use it |
|---|---|
| `python tools/audit_public.py` | Before you hand in a change. It looks for keys, private names, closed prices, missing licences and broken links |
| `python tools/build_notices.py` | After a change of a package or a dataset. It writes `THIRD_PARTY_NOTICES.md` |
| `python tools/site/public_data.py --copies` | After an edit of the events. It writes the copies without prices that the repository carries |
| `python tools/build_docs.py` | After a refresh that adds a table. It writes `DATA_COVERAGE.md` and `DATA_DICTIONARY.md` |
| `python tools/build_validation_doc.py` | After a change of its texts. It writes `MODEL_VALIDATION.md`. Every training runs it at its end |
| `python tools/repeat_training.py` | To prove that a second training gives the same models. It takes as long as a training, and `MODEL_VALIDATION.md` quotes the result |
| `python tools/readme_facts.py --test` | Before a publication. It runs every test and writes the state of the project into the README |
| `python tools/readme_shots.py` | After a change of a screen. It takes the pictures of the README |
| `python tools/shots.py --out FOLDER /balance` | To see a screen and find text that is cut off or covered |
| `python tools/measure_api.py` | After a change to the server. It makes 2,000 varied calls and says how much memory the server takes and which calls are slow |
| `python tools/heavy.py -- COMMAND` | On a computer with little memory. It lets only a few large commands run at once |

`build_notices.py`, `public_data.py`, `check_public.py`, `build_docs.py`, `build_validation_doc.py`, `repeat_training.py` and `readme_facts.py` need BARREL's own Python: `./.venv/Scripts/python.exe`, or `.venv/bin/python` on Linux and macOS.
