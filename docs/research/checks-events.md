# Checks on the event files

Checked on 29 December 2026 by a second researcher.

## What I checked

* All 149 events: 42 in `events.json`, 107 in `refinery_events.json`. I skipped none.
* Every fact, date, estimate, cause and status against its source. I opened 310 of the 333 sources again.
* Structure, refinery ids, plant capacities and data series. All pass.

I could not open the other 23 sources. 13 sites close their pages to automated readers (22 pages), and one page returned an error. I used other pages in their place or removed the claim.

## What I changed

I confirmed 91 events as written and corrected 58. In 19 of those, only the sign of a loss changed. I removed 5 facts, added 10, and removed no event. Every event now has `verified` and `verified_on`.

* **Losses:** the two files used opposite signs. A loss is now a positive number. Only "Change in" facts and comparisons with an average carry a sign.
* **Estimates:** twenty facts now say "about", "at least" or similar, as their sources do.
* **Tuscaloosa 2025:** no source I could open says that the whole refinery shut. The lost capacity is now empty.
* **Commerce City, May 2026:** no source I could open says when normal rates returned. The end is now empty.
* **Motiva Port Arthur 2012:** I removed a second leak. The unit restarted early in 2013.
* **Citgo Corpus Christi:** the report is from 28 December 2026, not 29.
* **Kapolei:** "Operating" said more than EIA does.
* **First public dates:** corrected for Martinez, Tuscaloosa, Ardmore and Citgo.

## What still worries me

* The Citgo entry rests on one headline. Check it again before use.
* Coffeyville 2025 and Ardmore 2026 each have one fact from a Reuters headline. The article needs a login.
* I found no return date for Commerce City, the Tuscaloosa coker or most fires.
* PBF and Reuters disagree on when Martinez partly restarted in 2025. The file uses PBF's date.
* EIA lists no refinery sales in 2025. The file keeps the Wood River and Borger sales, with a note.
* EIA's list of 1 January 2026 still shows Benicia as operating.
* 19 refinery events have no first public date, so a blind replay hides them.
* `events.md` still gives the old counts.
