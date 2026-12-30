# How to contribute

Thank you for helping. The most useful contribution is a figure that BARREL gets wrong, with a link to what the source says.

## Report something

Use the [forms](https://github.com/TejasB99/barrel/issues/new/choose):

* **A wrong or unclear figure.** Name the screen, the figure and the date. Say what the source publishes and link to it.
* **A fault.** Say what you did, what happened and what you expected.
* **An idea.** Say which question you want to answer, and which public source could answer it.

Report a security problem in private: see [SECURITY.md](SECURITY.md).

Do not paste data that you pay for, and no key.

## Change something

1. For anything larger than a repair, open an issue first. It saves you work if the idea does not fit.
2. Make a copy (a fork) of the repository and a branch for your change.
3. Read the [developer guide](docs/DEVELOPMENT.md). It says how to run BARREL from the source and which rules the code follows.
4. Add or change a test that fails without your change.
5. Run `./test.ps1` and `python tools/audit_public.py`.
6. Open a pull request. The form asks what changed and how you checked it.

Keep one subject to one pull request. A small one is read sooner.

## Rules for data

BARREL is only worth something if every figure can be trusted. A change that breaks one of these rules cannot be accepted.

1. **Nothing is invented.** No made-up price, throughput, outage, date or model result. If no source has it, say that it is unavailable.
2. **Every figure has a data class:** reported, derived, estimated, forecast, scenario or unavailable.
3. **Missing is not zero.** Keep a gap as a gap and say "not reported".
4. **Every fact collected by hand has a source** with publisher, title, address and the day on which you read it. If it is a judgement, mark it as an assumption and give the reason.
5. **No later knowledge.** A view of the past and a test of a model use only what was public at the time.
6. **A regional average is not a refinery.** Say when a figure stands in for another one.
7. **Free public sources only.** Respect the terms and the `robots.txt` of a site. Do not use FRED: its terms forbid storing its content and using it to build software.
8. **Rights come first.** Do not add data that others may not pass on, such as spot prices, futures or a price reporter's assessments. `data/reference/redistribution.json` has the rule for each source.

## Rules for words

Write for a busy reader whose first language may not be English: short sentences, common words, active voice. This holds for screens, messages, documents and comments. Name things as a trader would: "net receipts", "implied demand", "days of supply". Claim no more than the data shows.

## Licence of your contribution

BARREL is under the [MIT licence](LICENSE). By opening a pull request you agree that your contribution is too, and you confirm that you may give it. If you bring a library, a font or a dataset, run `tools/build_notices.py`, so that [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) names it.

Be friendly and stay with the subject. The maintainer may remove what does not.
