# Decisions

Each entry records what was decided, why, and what it costs. Newest last.

### 1. EIA bulk files are the primary source
EIA publishes every petroleum series in one file (`PET.zip`, 55 MB) that needs no API key. It parses in seconds and covers weekly data from 1982 and monthly balances from 1981. An EIA API key is optional and only speeds up updates between bulk releases.

### 2. An explicit, reviewable series map
`tools/build_series_map.py` generates `data/reference/eia_series_map.csv` from EIA's official series names. The refresh reads the CSV and never guesses names at run time. If EIA drops a series or changes its unit, the refresh names it. If a balance, a forecast or the map needs that series, the new dataset does not go live.

### 3. FRED is not used
FRED's terms of use prohibit storing or caching its content, and prohibit using it to develop software or machine-learning models. They also restrict commercial use. BARREL does all three. Nothing is lost: the oil prices on FRED come from EIA, which is in the public domain.

### 4. The weekly report archive is not crawled
EIA's `robots.txt` disallows archive paths. That archive is the only free source of past weekly vintages. BARREL therefore uses revised history with release-date rules, labels it as such, and stores its own vintages from the first refresh onward.

### 5. Parquet files and an atomic pointer instead of a database file
DuckDB locks its database file on Windows, which would make a refresh fail while the application is open. BARREL writes a complete new set of Parquet tables, validates it, then switches one pointer file. A failed refresh cannot damage live data. The largest table has 1.6 million rows, which pandas holds in memory. So Polars would only be a second way to do the same work. BARREL installs neither.

### 6. Public package indexes are named explicitly
Many organisations point pip at a package index of their own. The startup script names the public Python Package Index instead, so an installation gives the same result on every computer and never depends on a private system.

### 7. "Total gasoline" is a consolidated balance
EIA reports finished gasoline and blending components separately. Adding their production would count the same barrel twice. BARREL nets blending-component inputs against finished production. The ethanol blended in is shown as its own line.

### 8. Response models generate the browser's types

The server declares every response as a Pydantic model. `npm run types` turns them into TypeScript. A change on one side that breaks the other fails the type check. The generator needs TypeScript 5, so it lives in `tools/typegen/`, and the application itself uses TypeScript 7.

### 9. An implied line is not a reconciliation

EIA does not publish every weekly line. Where one is missing we solve for it, label it as implied, and remove the residual row, because a balance that closes by construction proves nothing. Only fully published balances show a residual.

### 10. Each data source is all or nothing
A source writes several tables that belong together. If it fails half-way, or fails one of its own checks, BARREL keeps all of its previous tables and says so. New and old tables from one source are never mixed. Only a failure of the main EIA petroleum source stops a refresh.

### 11. EIA's API adds only the newest week
The bulk file is rebuilt the morning after a weekly release. With a free API key, BARREL adds the new week at release time. It does so only if at least 97% of the week's figures are out and the API agrees with the bulk file on the week they share. The bulk file remains the source of all history.

### 12. One three.js engine draws all four map modes
MapLibre and deck.gl were the first choice for the map. But BARREL needs a hexagonal 3D world and four modes that share one camera. MapLibre offers web Mercator and a globe, not an equal-area plane: Mercator draws land at Montana's latitude 1.6 times too large against Texas, so equal hexagons would not cover equal areas. Its lines also lie flat, while our terrain does not, so every border, river and pipeline would be drawn twice by two renderers sharing one graphics context. A small engine of our own on three.js gives an equal-area map, one camera, real depth, and static files only. On the integrated graphics of a laptop it draws one million triangles in 9.4 milliseconds at 1920x1080. The price is that we maintain our own camera, gestures, lines and labels, so these have tests. The code for the old flat map had not been written yet, so nothing was discarded: its design became Terminal mode.

### 13. Drawings never carry invented numbers
A hexagon shows terrain. It never gets a market figure of its own: where the map colours hexagons by a figure, all those of a region share the region's colour. Every economic figure stays at the geography where its source reports it, and a click on a hexagon opens that reporting region. Observed, estimated and illustrative movements have different line styles, and ships and tank arrangements are labelled as illustrations.

### 14. No Docker
Docker was an option. BARREL serves one person on a Windows computer: `start.ps1` puts everything into the project folder and opens the browser, without administrator rights. Docker would add a large program to install and keep running before the same command could work. It would also stand between you and your files. Datasets, models, logs and your own prices are ordinary files under `data/`, which you can open, copy or delete. A container promises the same versions everywhere. BARREL gets most of that from two lists of exact package versions, `requirements.lock.txt` and `frontend/package-lock.json`. The cost is that the computer needs its own Python, 3.12 or 3.13, and `start.ps1` says so if there is none. A shared server would be another matter: it would need a container, and also a login, which BARREL does not have.

### 15. The map brings its own files and asks no map server
The usual way is to draw a base map from tiles that a server delivers. Then a map needs a key or a service, and it goes blank without the internet. BARREL makes its land, terrain, shores and symbols once, with the tools in `tools/`, and keeps them as files. So the same map works offline and on a website without a server. The price is that a new edition of a source does not appear by itself: somebody runs the tool and looks at the result.

### 16. The map is a model, and it is not to scale
A refinery at true size would be smaller than a pixel on a map of the country. BARREL draws plants and tanks far larger than life, heights eight times too tall, and Alaska and Hawaii in frames of their own. Positions stay true, and the area of a plant follows its reported crude capacity. The alternative was plain dots, and the Terminal mode still has them. The cost is that the size of a plant on the map cannot be set against a distance. The legend and [LIMITATIONS.md](LIMITATIONS.md#11-the-map-dates-positions-and-drawings) say what is drawn and what is data.

### 17. A yield model of refineries, not a simulator
A simulator needs the crude, the temperatures and the catalysts of a plant. No public source has them. The other extreme is EIA's average yield of a region, but it cannot tell the loss of a catalytic cracker from the loss of a hydrocracker. BARREL takes the middle: published yields for each kind of unit, linked by a volume balance. EIA's regional yields then test the whole chain. No setting is moved to make that test look better, because a model fitted to its own test proves nothing. The cost is a large error for a single plant, so results there are always labelled as estimates.

### 18. Scenarios move barrels, not prices
In a real shortage, prices bring barrels in and push demand down. A model of that needs the response of demand and of trade to prices, and no public series measures either for one region. BARREL would have to invent the numbers that decide the result. So it keeps to a balance in which every barrel has a line, and lets history set how far and how fast other supply has come. You see each assumption and can change it. The cost is that the model cannot say what a shortage does to a price, or how a price would end it.

### 19. The lowest level on record stands for empty tanks
The oil that tanks and pipelines need in order to work is not public. Zero would let a scenario draw barrels that nobody can use. BARREL stops at the lowest weekly level since 2010 and counts what is missing below it as unmet demand. The true limit may be lower, so the model can call a shortage too early. You can set your own level.

### 20. Reverse stress tests solve one equation, and the engine checks it
A search over many scenarios would answer every question in one way. But nobody can check a search by hand. A steady change moves stocks by the same amount each day, so one division gives the answer. BARREL shows it with its numbers. Then it runs the answer through the scenario engine, and stocks must touch the target. Only where a limit of the engine breaks the equation does a search take over, and the screen says so.

### 21. A linear programme with five regions
The network question needs limits on single routes, limits on groups of routes, and the value of one more barrel. A linear programme handles all three, and its dual values are that value. An algorithm for minimum-cost flow would be faster, but each rule about a group of routes needs an extra node in its graph. A linear programme takes a new rule as one more line, and speed is no problem: the model has 70 to 80 decisions. Five regions are few, but EIA reports movements for no finer ones, apart from ships to the parts of the East Coast. More places would need invented volumes. The cost is that the model cannot see which city a barrel reaches. The solver is HiGHS, through SciPy. It runs on one thread, because calls from several threads at once stopped the whole server.

### 22. The highest month stands in for a capacity
Published pipeline capacities cover all products together, many of them come from studies of 2016 and 2017, and there are none for ships and barges. So a flow in the network, a response in a scenario and the volume of the marginal barrel all look at the highest month of the last five years. A published capacity replaces it in the network where it leaves less room. The figure is a fact, and it needs no guess. But a flow can stop rising because it does not pay, so it can be too low. It is always called "highest month", never "capacity".

### 23. No price, no rank
Public prices exist for three places. A trip from anywhere else needs a price at its origin. Filling in a price would let that guess choose the winner. In an early version, the Gulf Coast price at San Francisco made that port look like the best source for Los Angeles. So an origin without a price is listed with the cost of its trip and an example price, and it joins the ranking only when the user accepts the example or types a price. The cost is one more step for the user.

### 24. "Unknown" is an answer about gasoline rules
It would be easy to fill the gaps: take a pipeline's grade from the law, or assume that a state followed a federal waiver. A trader could then load a barrel that a terminal refuses. BARREL answers yes, no or unknown, and names the rule that decides. The rules of the law and the grades of pipelines stay apart. The cost is that some answers stay open, and that somebody must read the rules again every year.

### 25. The blind replay hides more than later figures
Hiding later data is not enough. A chart that is scaled to the coming peak, or an event called "refinery explosion and closure", gives the result away. So scales use only what was known so far, events carry plain titles, and their ends and summaries stay hidden. An entry in the log of your own calls can never be changed. The cost is that every new part of the replay needs its own rule and its own test.

### 26. An autopsy compares with a plain seasonal path
A richer model of "what would have happened" could use other regions, prices or weather. Each of these can carry the effect of the event itself, and the reader could not check the result by hand. BARREL takes the level before the event and adds the usual change of the season, from earlier years only. It measures how often this simple method misses in calm times. The cost is that other news of the same weeks also shows up as a gap. That is why the page keeps "what the data show" apart from "what supports a cause".

### 27. The assistant is a grammar with fixed tools, not a language model
A language model reads more kinds of questions. It also needs a key, sends the question to somebody else, and can write a number that no source has. BARREL's own rules pick one of a fixed list of tools, and every figure comes from the same functions as the screens. It works offline and gives the same answer each time. A user can connect a model, but only to choose a tool. The cost is that new words and new kinds of question must be added by hand.

### 28. The public website runs the same Python in the visitor's browser
A website that calculates usually needs a server, which costs money and care. A second version of the calculations in JavaScript would need no server, but two versions drift apart. BARREL saves the answers to the usual questions beforehand. For all others, the browser loads Python (Pyodide) with the same code. A test compares both on every kind of request. The cost: before the first calculation, the browser loads about 21 MB. On a busy laptop that took 14 to 17 seconds on 30 December 2026. And the code must run on two versions of pandas.

### 29. The website leaves closed prices out, instead of the screens that need them
EIA shows daily spot and futures prices with the permission of their owners. That permission does not pass on. One way was to drop every screen with a price. BARREL keeps the screens and takes EIA's own averages, or asks the visitor for a price. Each series and file has a rule, and one without a rule stops the build. The cost is that the website cannot show a regional spread, and that its refinery margin rests on US averages.

### 30. Which statistical methods stayed out, and why
A forecasting method is used only if it beats a simpler one on weeks that it had not seen. Fair value fails that test against "no change". It stays on show as a description of what was usual, with the verdict beside it. These methods were tried or considered:

| Method | Verdict | Reason |
|---|---|---|
| Ridge regression, random forest, gradient boosting (LightGBM) for forecasts | Used, as an average of the best three | One winner for each series held up less well in later years |
| SARIMAX | Fitted for six headline series, for comparison | It never enters the average, because it covers too few series |
| XGBoost | Not used | It is a second program for the same kind of model as LightGBM |
| Quantile regression | Only for the median, inside gradient boosting | The ranges come from past misses instead, because that rule fits every model and every simple rule in the same way |
| Linear regression, additive curves (GAM) and gradient boosting for fair value | Tested, not on show | Ridge regression had the smallest root mean squared error up to 2019, the years that decided. Since 2020 all four missed by about the same, 4.9 to 5.5 cents a gallon, and none beats "no change" |
| Bayesian change points | Tested, not used | As many alerts, one week sooner, but no more reliable |
| Clustering of market states | Tested, not used | The hidden Markov model described unseen weeks better in all 24 markets |
| Dimension reduction and dynamic time warping for similar weeks | Tested, not used | In none of 288 tests clearly better than the Mahalanobis distance |

[METHODOLOGY.md](METHODOLOGY.md) gives the results in sections 10 to 12, 16 and 17. `python tools/compare_methods.py` repeats those for change points, clustering and similar weeks. The cost of this rule is that some methods with famous names are missing, although a reader may expect them.
