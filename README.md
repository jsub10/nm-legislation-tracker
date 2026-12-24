# New Mexico legislation tracker for Land of Action

Follows the bills on the Land of Action master list through every stage of the session and writes, three times a day:

- **the bulletin**: only the bills that need action, each with where it is, whom to call, how to attend, and talking points
- **the master list page**: every bill, with whether it needs action, sponsors, description, recommendation, reasons and coverage
- **editors-to-do.txt**: text still to be written, wrong bill numbers, and bills whose text changed

Facts come from the Legislature. Recommendations, reasons and talking points come only from your master list.
Nothing is sent or posted: the output is files for an editor to review.

## The master list

`master-list.csv` in this folder, one row per bill. Edit it in any spreadsheet program and save as CSV (UTF-8).

| Column | What goes in it |
|---|---|
| bill | HB99 |
| recommendation | support or oppose |
| short_title | optional; the official title is used if blank |
| bill_manager | optional; use when the lead is not the first official sponsor |
| what_it_does | plain English |
| why | reasons, one per line (or separated by a vertical bar) |
| talking_points | one per line (or separated by a vertical bar) |
| links | one per line: Headline (2027-01-29) https://...  To keep a story out: skip https://... |
| news_words | words that mark a headline as possibly about this bill, one set per line: `road bond`, then `road funding` |

    python3 -m nmleg update       # refresh the data; also writes the bulletin if the list has bills
    python3 -m nmleg bulletin     # rewrite the bulletin after editing the list
    open var/out/                 # bulletin-DATE-TIME.html, master-list.html, editors-to-do.txt

`sample/` has an example. `data/site.json` holds the master list address that bulletins link to, and `data/leadership.json`
the chamber leaders. The database names up to five sponsors per bill; LegiScan shows the rest.

A bill needs action when it has a hearing posted, a floor vote coming, or is on the governor's desk.
A bill you support also needs action when it is stalled: 7 days in a committee with no hearing, or 4 days in the last two weeks of the
session. The count restarts when the bill moves or is heard. Change the numbers in `data/site.json`. All other bills appear only on the master
list page, as "No Action Needed as of" the date. Every bill in the bulletin gets the same nine fields in the same order. Empty ones say so, and text an editor still owes shows as
`[Editors: ... needed]`. "In the news" always has a line for the Santa Fe
New Mexican, Source New Mexico and the Albuquerque Journal; add stories to the links column with a date so older bulletins stay true.

### The news search

Every update also reads the three outlets. A story that names the bill's number is added to the draft bulletin. A headline that only
matches the bill's news_words goes to `editors-to-do.txt` as a possible story, ready to paste into the links column. An outlet that
could not be read shows as "could not be fully checked today", never as "nothing found".

| Outlet | What is read | What can be missed |
|---|---|---|
| Source New Mexico | full text, from its public feed, plus one search for each bill you add | little |
| Santa Fe New Mexican | headlines, and the text of stories about the Legislature | bills named only in stories filed elsewhere |
| Albuquerque Journal | headlines only; it bars automated searches and text mining | bills named only inside a story |

Possible stories count only from January 1 until the governor's last day to act. Up to 40 Santa Fe New Mexican stories are opened per run;
if more are waiting, the news line says how many. The tracker keeps links, headlines and bill numbers, not story text. To check the news on its own, or to look further back:

    python3 -m nmleg news
    python3 -m nmleg news --since 2027-01-19

`sample/2026-replay/` has five bulletins from real days in the 2026 session. To rebuild them:

    python3 tools/replay_2026.py var/cache/LegInfo26.accdb pdftest sample/2026-replay

## Start

Needs Python 3.10+, `mdbtools` and `poppler` (Mac: `brew install mdbtools poppler`). No Python packages are required.

    python3 -m nmleg doctor                                  # check every live source first
    python3 -m nmleg update                                  # one update

Replay a past evening without the network, keeping the real state in `var/` untouched:

    python3 -m nmleg --home /tmp/replay --at 2026-02-08T19:00 update --schedules tests/fixtures/*Sched020926.txt
    python3 -m nmleg --home /tmp/replay --at 2026-02-08T19:00 bulletin --list sample/example-master-list.csv

Add titles and sponsors to a replay by naming that year's database too (`doctor` saves it in `var/cache`):

    python3 -m nmleg --home /tmp/replay --at 2026-02-08T19:00 update --accdb var/cache/LegInfo26.accdb --schedules pdftest/*Sched020926.pdf

Tests: `pip install pytest`, then `python3 -m pytest -q`.

## Three updates a day (Mountain time)

| Run | Why |
|---|---|
| 6:00 AM | Before the 8:00 AM sign-up cutoff for 9:00 AM Senate Rules hearings |
| 11:30 AM | Before the 12:30 PM cutoff for 1:30 PM hearings with a 1-hour rule; catches morning changes |
| 7:00 PM | Tomorrow's hearings, in time to write that evening |

Each hearing's sign-up and written-comment deadlines are marked `open`, `closing` (due before the next update) or `closed`.
`ops/nmleg.plist` schedules this on a Mac. A failed download is reported and never treated as a cancelled hearing.

Room and Zoom details come from the posted schedules, usually a day ahead. For a hearing known earlier only from the database,
the tracker shows the committee's usual room and latest Zoom link of the year, marked as unconfirmed.

## Layout

Each module depends only on those above it:

    nmleg/times.py      Mountain time, the update schedule, the session calendar
    nmleg/fetch.py      all network access
    nmleg/position.py   where a bill is: the only reader of the Legislature's location codes
    nmleg/leginfo.py    the official bill database
    nmleg/schedule.py   the hearing schedule PDFs
    nmleg/masterlist.py the editors' master list
    nmleg/news.py       the three news outlets
    nmleg/status.py     each bill's hearing, deadlines, stalled days and changes (pure functions)
    nmleg/bulletin.py   the bulletin and master list page (HTML only)
    nmleg/store.py      SQLite memory between runs
    nmleg/engine.py     one update, start to finish: connects the above to the network and the store
    nmleg/__main__.py   the command line

`tools/replay_2026.py` rebuilds the examples, `tools/measure_waits.py` measures how long bills wait for hearings, and
`tools/build_reference.py` rebuilds the rosters. `docs/` has the project's status, decisions and data formats.

## Update before the session

1. `data/committees.json`: 2026 rosters. Replace the lists in `tools/build_reference.py` once 2027 assignments are published.
2. `data/legislators.json`: rerun the tool on a fresh copy of github.com/openstates/people. As of Dec 22, 2026 it had not
   named the new members for H4, H7, H27, H38, H39, H50, H57, H59, H63, H64 and H66.
3. `data/rules.json`: each entry has its year and source. Senate Judiciary and Conservation are from 2025; Senate Education,
   Health and Indian/Rural from 2024 schedules; Senate Tax is undated. House committees publish no speaking limits.

## Known limits

- The PDF reader placed all 1,203 bill listings in the 51 official schedules of the 2026 session. Watch the `!` warnings for new layouts.
- The database's own committee member lists are years out of date, so they are deliberately ignored.
- Floor votes have no posted time, so those actions carry no deadline.
- The Legislature's site changes. `doctor` flags any bill it cannot place in a hearing.

## Credits

Legislator data: Open States (public domain). Bills, schedules, rosters and rules: New Mexico Legislature.
The GPL-licensed akkana/billtracker and openstates-scrapers projects were consulted to learn the official file formats;
no code from either is included.
