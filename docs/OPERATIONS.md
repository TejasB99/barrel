# Running the public site

This guide is for the owner of the repository. It tells you what happens without you, what you have to set up once, and what to do when a message arrives. You need no knowledge of programming for the first five sections.

| You want to | Go to |
|---|---|
| know what runs by itself | [What happens without you](#what-happens-without-you) |
| bring the site online | [Set it up once](#set-it-up-once) |
| understand a message | [When something fails](#when-something-fails) |
| start, stop or undo something | [By hand](#by-hand) |
| know what it costs | [What it costs](#what-it-costs) |
| use BARREL on your own computer as well | [BARREL on your own computer](#barrel-on-your-own-computer) |
| change the updates | [How it works inside](#how-it-works-inside) |

---

## What happens without you

Programs at GitHub do the work. They are called workflows. Your computer can be off.

| Workflow | When it runs | What it does |
|---|---|---|
| **Update data** | Every day at 17:41 Eastern time. On Wednesday, Thursday and Friday also at 10:47, 11:23, 12:17, 13:23 and 15:23 | Asks the U.S. Energy Information Administration (EIA) for new figures. If there are some, it refreshes, checks, calculates, builds the site, tests it and publishes it |
| **Publish program** | After a change of the program on the branch `main` | Builds the site again with the same figures and publishes it |
| **Check the program** | After each change on `main`, and for each pull request | Tests the calculations and the interface, and looks for keys and private notes |
| **Train the models** | On 11 January | Trains the models with one more year of reports, compares them with the ones in use, and opens a pull request for you |

The fifth workflow, **Publish the site**, is a part that the first two share.

**What readers see.** The top bar of the site says which week and month the figures cover, when they came in, and when BARREL looked at EIA last. If a refresh failed, it says that too. If nobody has looked for three days, the page notices by itself.

**When new figures arrive.** EIA publishes its weekly report on Wednesday at 10:30 Eastern, and in some holiday weeks on Thursday or Friday. BARREL knows EIA's calendar.

* With a free key from EIA, the new week is on the site about an hour and a half after the report, so around noon. BARREL waits until EIA has published all of it.
* Without a key, it is there on the next morning, because EIA renews its open file overnight.

**The rule behind everything:** publication comes last. If a download, a check or a test fails, the site stays as it is.

---

## Set it up once

Do the steps in this order. Steps 1 to 3 also work while the repository is private. Together they take about half an hour, plus waiting time.

### 1. Let GitHub write to you

1. Open <https://github.com/settings/notifications>.
2. Under "Participating", select **Email**. GitHub then writes to you when it assigns you to something.
3. Under "System", find "Actions". Select **Email**, then **Only notify for failed workflows**, and click **Save**.

You now get two kinds of mail about a failure: one from GitHub about the failed run, and one from the issue that BARREL opens. The issue says in plain words what happened.

### 2. Add the key of EIA (optional)

The key is free. It brings the new week on the day of the report.

1. If you have no key, order one at <https://www.eia.gov/opendata/register.php>. It comes by mail.
2. Open your repository on GitHub and click **Settings**.
3. In the sidebar, in the section "Security and quality", select **Secrets and variables**, then click **Actions**.
4. On the tab **Secrets**, click **New repository secret**.
5. Name: `EIA_API_KEY`. Secret: the key. Click **Add secret**.

GitHub never shows the key again, also not to you. Keep a copy.

### 3. Make the first release

1. Open the tab **Actions** of the repository.
2. In the left sidebar, click **Update data**.
3. If the list shows a run already, the first push has started it. Then wait for that one. Otherwise click **Run workflow**, leave both boxes empty, and click the green **Run workflow** button.
4. Wait. The first run makes everything and tries every test, so it can take an hour and a half. A green mark means that everything worked.

The start page of the repository then shows a release under "Releases", for example `site-20261230T155001Z`. It holds the public data and the finished site. The run also says that the site has no address yet. That is right: the next step gives it one.

If the run fails, read [When something fails](#when-something-fails).

### 4. Give the site an address

Choose one of two homes. You can change later.

| | A. GitHub Pages | B. Cloudflare |
|---|---|---|
| Address | `https://tejasb99.github.io/barrel/` | `https://barrel.<your name>.workers.dev`, or a domain of your own |
| New account | no | yes, free |
| Repository | must be public | may stay private |
| Traffic | up to about 100 GB a month | no limit for a site like this one |
| Security headers | only what a page can say about itself | all of them |

#### A. GitHub Pages

> **Before you make the repository public**, read the report of `python tools/audit_public.py`. With the code, all earlier runs and their logs become visible to everybody. This cannot be undone: others may have made a copy.

1. Open **Settings** of the repository. In the section "Danger Zone", next to "Change repository visibility", click **Change visibility**. Select public, confirm the repository, click **I have read and understand these effects**, then **Make this repository public**.
2. Still in **Settings**, in the section "Code, planning, and automation", click **Pages**.
3. Under "Build and deployment", under "Source", select **GitHub Actions**. You do not need the templates that GitHub offers.
4. Open the tab **Actions**, click **Update data**, then **Run workflow** twice, as in step 3 above. This time it takes only a few minutes, because the site is ready.
5. Open `https://tejasb99.github.io/barrel/`.

#### B. Cloudflare

1. **Account.** Create one at <https://dash.cloudflare.com/sign-up>. The free plan is enough, and BARREL needs no payment method.
2. **Your part of the address.** In the dashboard, open **Workers & Pages**. Under "Your subdomain" you see the name that Cloudflare gave you, such as `something.workers.dev`. Select **Change** if you want another one.
3. **Account ID.** On the same page, under "Account Details", select the copy button next to **Account ID**. Keep it for step 5.
4. **Token.** The token lets GitHub upload the site, and nothing else.
   1. Select your profile icon in the top right corner, then **Settings**. Under **Account settings**, **Access management**, select **Account API tokens**. The direct way is <https://dash.cloudflare.com/?to=/:account/settings/api-tokens>.
   2. Select **Create token**. Name: `barrel-site-from-github`.
   3. Under **Policies**, select **Start from scratch**, then **Start with an Account policy**, and choose your account.
   4. Give one single permission: **Workers Scripts**, level **Edit** (Cloudflare also calls it "Write"). Leave out everything else. The ready-made template "Edit Cloudflare Workers" works too, but it allows more than BARREL needs.
   5. Under **Token expiration**, choose **1 year**, and put a reminder in your calendar.
   6. Select **Continue to summary**, then **Create token**. Copy the token now. Cloudflare shows it only once.
5. **Secrets.** Add two repository secrets, as in step 2 above: `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN`. As soon as both are there, Cloudflare is the home of the site.
6. **Publication.** Start **Update data** by hand. It builds the site again, because the address has another form, so it takes about an hour.
7. **Address.** Open the run, click **Publish / Cloudflare**, and read the last step. It names the address. In **Settings**, **Secrets and variables**, **Actions**, on the tab **Variables**, click **New repository variable**. Name: `SITE_ADDRESS`. Value: the address, with `https://`. BARREL then checks this address after each publication.
8. If the site was on GitHub Pages before, switch that off, because its figures would grow old: **Settings**, **Pages**, open the menu next to "Your site is live at", and select **Unpublish site**.

### 5. Four settings that protect you

1. **History.** Nobody should be able to rewrite the record of BARREL's estimates. In **Settings**, under "Code, planning, and automation", click **Rulesets**, **New ruleset**, **New branch ruleset**. Name: `main`. Status: **Active**. Under "Target branches", add the default branch. Keep **Restrict deletions** and **Block force pushes**, and leave the other rules off. Do not require a pull request for `main`: the daily update writes its records there directly. On the free plan, rulesets need a public repository.
2. **Pull requests from strangers.** In **Settings**, **Actions**, **General**, under "Approval for running fork pull request workflows from contributors", select **Require approval for all external contributors**, and click **Save**.
3. **New models in January.** On the same page, under "Workflow permissions", leave the reading permission as it is, tick **Allow GitHub Actions to create and approve pull requests**, and click **Save**. Without it, **Train the models** cannot show you its result.
4. **Reports of security problems.** [SECURITY.md](../SECURITY.md) asks people to report a problem in private, and GitHub must accept such reports. In **Settings**, in the section "Security and quality", click **Advanced Security**. To the right of "Private vulnerability reporting", click **Enable**. GitHub offers this only for a public repository.

---

## When something fails

You get an issue with the name of the workflow, for example "Update data: the last run failed". It is assigned to you, and it says what failed, why, and what that means.

**Most of the time you do nothing.** The next run tries again. When it succeeds, it closes the issue. While the issue is open, the same failure adds at most one comment a day.

Act if the issue is still open after a day, or if it asks you to. The table explains the usual messages.

| What failed | Usual reason | What you do |
|---|---|---|
| Look for new data at EIA | EIA's server did not answer, or its file arrived damaged | Nothing. If it lasts longer than a day, open <https://www.eia.gov/opendata/> in a browser and look for the bulk files. If EIA has moved them, the program has to change |
| Download from EIA | The same, in the middle of a refresh | Nothing |
| Check the new data | EIA published figures that do not add up, or renamed a series. The message names the check | Wait for a day: EIA often corrects its file. If a series has a new name, correct `data/reference/eia_series_map.csv` |
| Compare with the last good data | The new figures lost something that the site shows, or **old figures moved a lot** | Read the message. EIA revises whole years about once a year, mostly in late summer. If its page says so, start **Update data** by hand and tick **Accept a large change of old figures** |
| Update the forecasts | The ledger is not the one that BARREL wrote | Somebody changed a file in `data/ledger`. Bring the earlier version back from the history of that file |
| Build the site, or a test | A change of the program broke something | Look at the last change on `main`. To gain time, [go back to an earlier release](#go-back-to-an-earlier-release) |
| Build the site, and the message speaks of a *closed series* or a *market price* | A figure that belongs to somebody else was about to reach the site. The check stopped it, and nothing was published | The message names the file. Correct the program, or the rule in `data/reference/redistribution.json`. Never switch this check off |
| Publish | GitHub or Cloudflare refused | Open the run and read the end of the log. If the token of Cloudflare has expired, make a new one and replace the secret |
| Look at the published site | The address does not show the new site after six minutes | Open it yourself. If it is fine, do nothing |

**"Something needs a look".** The run succeeded, but it left a warning:

* *A small source did not answer* (weather, Treasury rates, refineries, demand by state). The site uses the earlier table of that source.
* *The weekly report was due and BARREL does not find it.* Look at <https://www.eia.gov/petroleum/supply/weekly/>. If EIA is late, wait. If the report is out, EIA may have moved the file.
* *A step after the refresh failed.* The new figures are published, and one model still rests on the earlier ones.
* *A release was passed over.* A stored file was damaged. BARREL used the one before.

**No mail at all, and the page says that nobody has looked for three days.** GitHub may have switched the timetable off. It does that in a public repository after 60 days without any change. BARREL's own weekly commits normally prevent it. Open **Actions**, click **Update data**, and select **Enable workflow**.

---

## By hand

You find all of this on the tab **Actions**: click the workflow on the left, then **Run workflow**.

### Look for new figures now

Start **Update data** with both boxes empty. To make everything again although EIA has nothing new, tick **Refresh even if EIA has nothing new**.

### Go back to an earlier release

1. Look at the list of releases on the start page of the repository, and copy the tag of a good one, such as `site-20261230T155001Z`. The five newest datasets are there.
2. Start **Publish program** and put the tag into the field.
3. If the *figures* were wrong, also stop the updates (next point). Otherwise the next refresh brings the same figures back.

The older release becomes the newest one, so the daily look does not undo your decision. For Cloudflare there is a second way that works at once: **Workers & Pages**, the Worker `barrel`, **Deployments**, the menu next to a version, **Rollback**. The next publication replaces it.

### Stop the updates

Open **Update data**, click the menu with three dots at the top right, and select **Disable workflow**. The site stays online with its last figures. **Enable workflow** starts the updates again.

### Decide about new models

In January you get a pull request, "Models trained again". It shows for each model whether it would have missed by more or by less than the one in use, on the same past reports.

1. Click **Approve workflows to run**, so that the tests start. GitHub asks for this click because a program opened the pull request.
2. If the comparison looks right and the tests are green, click **Merge pull request**. The daily update then makes every forecast again.
3. If not, click **Close pull request**. The models in use stay.

---

## What it costs

**Nothing, within the free plans.** The numbers below were read on 29 December 2026; [the pages are listed at the end](#limits-and-where-they-stand).

*A public repository* pays nothing for GitHub's normal computers, whatever the time.

*A private repository* has 12 US dollars of computing time a month in the free plan. A normal Linux computer costs $0.006 a minute, which makes 2,000 minutes. The small one costs $0.002, which makes 6,000. BARREL uses the small one wherever it can. GitHub rounds each job up to a full minute.

| | Runs a month | Minutes for each run | Cost a month |
|---|---|---|---|
| Looks at EIA | 95 | 4 small | $0.76 |
| Refreshes with publication | 15 | 65 normal and 8 small | $6.09 |
| Changes of the program: tests | 30 | 20 normal and 5 small | $3.90 |
| Changes of the program: publication | 0 without an address | 90 normal and 8 small | $0.56 for each |
| **Sum** | | | **about $11 of $12** |

So a private repository just fits, as long as the site has no address. With a site at Cloudflare, publish changes of the program only now and then, or make the repository public.

These minutes are estimates from a laptop, for a computer with two processors. Look at the real ones after the first week, at <https://github.com/settings/billing>. If the allowance is used up and you have stored no payment method, GitHub stops the runs until the next month, and you pay nothing. If you have stored one, set a budget of $0 for Actions on the same page, under **Budgets and alerts**. To save minutes, collect your changes and push them together.

*Storage.* Releases have no limit in total; one file may have up to 2 GiB. The files that pass between two jobs count against 500 MB, and they are gone after a day. Downloads that BARREL keeps for the next run count against 10 GB.

*Cloudflare.* Files of a site are free and without a limit on requests. One version may have 20,000 files of up to 25 MiB.

*GitHub Pages.* The site may have 1 GB, and it may send about 100 GB a month.

---

## BARREL on your own computer

The full application and the public site use the same code, and they do not disturb each other. One thing needs a decision, if you refresh the data at home.

BARREL keeps two records that nobody can make again: its estimates (`data/ledger`) and a copy of each weekly report (`data/vintages`). GitHub adds to these files. If the application on your computer adds to the same files, Git reports a conflict at the next `git pull`. So let your computer keep its own:

1. In the folder of BARREL, copy the folders `data/ledger` and `data/vintages` to a new folder `data/user/records`.
2. Open the file `.env` and add this line: `BARREL_RECORDS_DIR=data/user/records`
3. Restart BARREL.

GitHub also adds commits to `main` while you work, so run `git pull` before each `git push`.

The records in the repository are then those of the public site, written by GitHub only. If Git still says that you changed them, `git checkout -- data/ledger data/vintages` brings them back.

### Rehearse an update

You can run the whole update on your computer. It works on a copy, uses a folder instead of GitHub, and publishes nothing. In PowerShell:

```powershell
.\.venv\Scripts\python.exe -X utf8 tools\site\update.py rehearse --offline          # with the files that are here already, about 6 minutes
.\.venv\Scripts\python.exe -X utf8 tools\site\update.py rehearse                    # again, with new files from EIA: a real update of the first rehearsal
.\.venv\Scripts\python.exe -X utf8 tools\site\update.py rehearse --offline --site   # also builds the site and tests it in a browser, about an hour
```

The result is in `output/rehearsal`: the releases, the records and the site. Each step can also run alone; `python tools/site/update.py --help` lists them. For example, this changes only the dates on a finished site:

```powershell
python tools\site\update.py status --site output\site --checked now
```

---

## How it works inside

This part is for people who change the updates.

```mermaid
flowchart TD
    clock([Timetable or your click]) --> look
    look["<b>look</b><br/>What does the calendar say?<br/>Has EIA other files than last time?"]
    look -->|nothing new| again["Newest release,<br/>with a new date"]
    look -->|something new| refresh["<b>refresh</b><br/>last good data → download → checks<br/>→ forecasts → public data → compare<br/>→ build the site → test it"]
    refresh -->|a step failed| again2["Newest release,<br/>with a note about the failure"]
    refresh -->|all passed| record["<b>record</b><br/>commit ledger and weekly copy,<br/>then make the release"]
    record --> publish
    again --> publish
    again2 --> publish
    publish["<b>pages</b> or <b>cloudflare</b><br/>bring the site to its address, look at it there"]
    publish --> report["<b>report</b><br/>open, extend or close the issue"]
    look -->|EIA does not answer| report
```

The logic is Python, in `tools/site`. The workflows only call it.

| File | What it holds |
|---|---|
| `tools/site/update.py` | Every step, one command each |
| `tools/site/look.py` | Is there anything new at EIA? |
| `tools/site/notes.py` | What one step leaves for the next, and what it tells GitHub |
| `tools/site/releases.py` | Releases and commits, at GitHub or in a folder |
| `tools/site/notify.py` | The issue for the owner |
| `tools/site/compare_models.py` | Old and new models on the same past reports |
| `.github/actions/prepare`, `.github/actions/build-site` | Steps that two workflows share |
| `backend/tests/test_update.py` | Plays the whole workflow with BARREL's own pipeline and a small EIA that lies, breaks off and falls silent (`fake_eia.py`) |
| `backend/tests/test_update_github.py`, `test_compare_models.py` | What is said to GitHub, and the comparison |

**What counts as new.** `look` asks EIA for its petroleum file and its outlook with the date of the last copy. EIA answers "not modified" in most cases, and the look is over. If the file is another one, BARREL takes a fingerprint of the text of every figure that the public site shows. So a revision of one old month counts as news, and a new spot price does not, because the site shows none. When a weekly report is due and there is a key, `look` also asks EIA's API. The week counts as published when the API has at least 97% of the series that it had for the week before, and every main stock among them. On the afternoon before a weekly report the estimate is made once more, because by then the weather of the whole week is known.

**What a release is.** Each publication makes one release, with three files. `release.json` says what the release holds, with every check and fingerprint. `data.tar.gz` holds the public data. `site.tar.gz` holds the finished site. The newest release is what the site shows. A refresh starts from its data. If its data are damaged, the release before takes its place. The five newest datasets stay, and a release never changes.

**The order of the last steps.** First the new records are committed, then the release is made, then the site goes out. If a run breaks off in between, the next one finds what is there and does the rest. A commit that would come after the report that it estimates is not made at all: it would prove nothing. GitHub signs these commits itself and gives them its own time, so the date of an estimate does not come from us.

**Two runs at once.** The two workflows that publish wait for each other in one line (`concurrency` with `queue: max`). If two runs meet nevertheless, the slower one sees that the newest release is not the one it started from, and stops.

**Who may do what.** Each job has only the rights that it needs.

* The jobs that install packages and calculate can only read. They never see a key of Cloudflare.
* The job that writes to the repository installs no package.
* The job that holds the token of Cloudflare cannot write to the repository. It installs Cloudflare's program from a lock file with fingerprints, and no package may run a program during the installation.
* Foreign actions stand in the files with their full commit hash. Dependabot proposes new ones once a month.
* **Check the program** uses no secret, so it also runs for a pull request from a fork.

**What anybody can read.** In a public repository everybody can read the logs, the releases and the files between two jobs, and whoever opens a pull request can read the caches. So EIA's petroleum file, its outlook and the full dataset never leave the computer of a run: they hold market prices that belong to Refinitiv. The steps of the price models write their output to a file and not to the log.

**Tests in a browser.** Before each publication, `engine_test.py` compares the calculations in the browser with those of the server, and `visit.py` goes through the site as a reader does. A program that was never published makes every trip. For the program of the last release, only those trips follow that new figures can break (`trips()` in `update.py`). So a program that failed a test cannot slip out later with new figures.

**Old figures.** Before publication, the new public data are held against those of the last release. The run stops if a table cannot be read, if something is gone, if a series ends earlier than before, if the newest week is not whole, or if more than 2% of the figures older than three years moved by more than 10%.

**Check a workflow before you push it.** Download [actionlint](https://github.com/rhysd/actionlint/releases) and run it in the folder of the project. **Check the program** does the same.

---

## Limits, and where they stand

Read on 29 December 2026. If a number has changed, correct it here and in the file that uses it.

| What BARREL relies on | Page |
|---|---|
| A timetable can follow a time zone and the change of the clocks. Runs can start late, most of all at a full hour. In a public repository, GitHub switches a timetable off after 60 days without a change | [Events that trigger workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) |
| In one group, one run works and up to 100 wait, if the group says `queue: max`. Without it only one can wait, and a newer one takes its place | [Workflow syntax, concurrency](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#concurrency) |
| The free plan has $12 of computing time a month for private repositories. Public ones pay nothing. 500 MB for files between jobs, 10 GB for caches | [GitHub Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions) |
| Prices of the computers, and that each job is rounded up to a minute | [Actions runner pricing](https://docs.github.com/en/billing/reference/actions-runner-pricing) |
| `ubuntu-slim` has one processor, 5 GB of memory and 15 minutes for a job. A normal computer has two processors and 8 GB in a private repository, four and 16 GB in a public one | [GitHub-hosted runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners) |
| A job may take 6 hours | [Actions limits](https://docs.github.com/en/actions/reference/limits) |
| Whoever opens a pull request can read the caches of the main branch. A cache goes after 7 days without use | [Dependency caching](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching) |
| Up to 1,000 files in a release, each under 2 GiB, no limit in total | [About releases](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases) |
| What `GITHUB_TOKEN` can do. A commit made with it starts no other workflow. A pull request made with it waits for a click before its tests run | [GITHUB_TOKEN](https://docs.github.com/en/actions/concepts/security/github_token) |
| Pinned actions, few rights, no text of others inside a command | [Secure use reference](https://docs.github.com/en/actions/reference/security/secure-use) |
| GitHub signs commits that are made through `createCommitOnBranch`, and refuses them if the branch has moved | [GraphQL, commits](https://docs.github.com/en/graphql/reference/commits#createcommitonbranch) |
| Mails about failed runs | [Notifications for workflow runs](https://docs.github.com/en/actions/concepts/workflows-and-actions/notifications-for-workflow-runs) |
| GitHub Pages: a public repository on the free plan, 1 GB for a site, about 100 GB of traffic a month, 10 minutes for a publication, no business use | [GitHub Pages limits](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits) |
| How a workflow publishes on GitHub Pages | [Using custom workflows](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages) |
| What becomes visible with a public repository, also logs | [Setting repository visibility](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/managing-repository-settings/setting-repository-visibility) |
| Rules that protect a branch, on the free plan only in a public repository | [About rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets) |
| Options for Dependabot | [Dependabot options reference](https://docs.github.com/en/code-security/reference/supply-chain-security/dependabot-options-reference) |
| Cloudflare: 20,000 files of up to 25 MiB for one version. The 100 newest versions can come back | [Workers limits](https://developers.cloudflare.com/workers/platform/limits/) |
| Requests for files are free and without a limit | [Static assets, billing](https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/) |
| How to make a token, and what it may do | [Create API token](https://developers.cloudflare.com/fundamentals/api/get-started/create-token/), [permissions](https://developers.cloudflare.com/fundamentals/api/reference/permissions/), [GitHub Actions](https://developers.cloudflare.com/workers/ci-cd/external-cicd/github-actions/) |
| Programs that do not say who they are get no answer at `workers.dev`. So BARREL's check names itself | [workers.dev](https://developers.cloudflare.com/workers/configuration/routing/workers-dev/) |
| Settings of Cloudflare's program | [Wrangler environment variables](https://developers.cloudflare.com/workers/wrangler/system-environment-variables/) |
| EIA renews its open files at 5 a.m. and 3 p.m. Eastern | [EIA open data](https://www.eia.gov/opendata/) |
| Dates of the weekly report | [EIA's release schedule](https://www.eia.gov/petroleum/supply/weekly/schedule.php) |
