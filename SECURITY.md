# Security

## Report a problem

Please do not open a public issue. Use the private form instead: [Report a vulnerability](https://github.com/TejasB99/barrel/security/advisories/new). Only the maintainer can read it.

Say what you found, how to repeat it and what somebody could do with it. Do not put a real key into the report.

BARREL has one maintainer, so an answer can take some days. Repairs go into the newest version on the branch `main`. There are no older versions with support.

## What counts

Tell us about anything that lets somebody

* read or change files on the computer of a person who runs BARREL,
* read a key, or the prices and scenarios that a person has saved,
* run code through a downloaded file, an imported price file, a link or a question to the assistant,
* change what the website shows, or run a workflow of this repository with more rights than it should have.

A wrong figure is not a security problem, but it matters just as much. Report it with the [form for figures](https://github.com/TejasB99/barrel/issues/new/choose).

## What protects you today

**On your own computer**

* The server listens only to your own computer (`127.0.0.1`). It has no login, so do not open it to a network.
* It refuses requests that name another host, and changes that another website sends.
* It never runs text that it receives. Stored models are plain data and cannot hold code.
* The optional EIA key stands in `.env`, which Git ignores. BARREL keeps it out of logs, messages and answers.
* Every download has a size limit and is checked before it is used.
* Your prices, scenarios and watchlists stay in `data/user` on your computer.

**On the website**

* The website is a set of finished files. It has no database, no login and no cookies, and it does not count or follow visitors.
* What you enter stays in your browser.
* The page loads code from its own address only.

**In this repository**

* `tools/audit_public.py` looks for keys, private names and data that may not be passed on, after each change and before each publication.
* The workflows use other people's actions only at a fixed version, and they ask for no more rights than each job needs. Code from a fork never sees a key.
