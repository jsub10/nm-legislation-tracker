# New Mexico legislation tracker for Land of Action

Follows the bills on the Land of Action master list through the New Mexico Legislature. Up to three times a day it writes:

- **the bulletin**: only the bills that need action, each with where it is, whom to call, how to attend, and talking points
- **the master list page**: a table of every bill on the list, then each bill's entry, with whether it needs action,
  sponsors, description, recommendation, reasons and news coverage
- **editors-to-do.md**: text still to be written, wrong bill numbers, bills whose text changed, and possible news stories

Each morning, and at midday when something changed, the bulletin goes into Ghost as an email-only newsletter to Land of Action's
subscribers (see "Ghost newsletter"). After each update the tracker replaces the content of the master list page on
landofaction.org, and emails all three files to the editor.

Approval (decided December 25, 2026) depends on `mode` in `ghost.json`:

- `draft`: the tracker only makes a draft. The editor publishing it in Ghost, as Email only, is the approval.
- `send`: the tracker sends it with no approval first. If the editor finds a mistake, she corrects the post in Ghost, which fixes
  the copy readers open with "View in browser" (checked on Ghost 6.85), though not emails already delivered. For anything that
  matters, such as a wrong room or time, she sends a short correction from Ghost, as Email only, to the same newsletter.

Facts come from the Legislature. Recommendations, reasons and talking points come only from the master list. Nothing is posted or
published automatically, and the email goes only to the editor.

## Quick start

Needs Python 3.10 or later and two command-line tools: `mdbtools` reads the bill database and `poppler` reads the schedule PDFs.
No Python packages are needed to run it.

    brew install mdbtools poppler       # Mac
    python3 -m nmleg doctor             # check every live source
    python3 -m nmleg update             # one update
    open var/out/                       # the bulletin, master list page and editors' to-do list

## Inputs

### What the editors provide: `master-list.csv`

One row per bill. Edit it in any spreadsheet program and save it as CSV (UTF-8). The tracker reads it and never changes it.
It is not in git. On a new computer, start it from the header row of `sample/example-master-list.csv`.

| Column | What goes in it |
|---|---|
| bill | HB99 |
| recommendation | support or oppose |
| short_title | optional; the official title is used if blank |
| what_it_does | plain English |
| why | reasons, one per line (or separated by a vertical bar) |
| talking_points | one per line (or separated by a vertical bar) |
| links | one per line: `Headline (2027-01-29) https://...`. To keep a story out: `skip https://...` |
| news_words | words that mark a headline as possibly about this bill, one set per line: `road bond`, then `road funding` |

A row with a bad bill number or recommendation is reported in `editors-to-do.md` and left out, never guessed at.
`sample/example-master-list.csv` is a filled-in example.

### What is kept in files: `data/`

Two JSON files. Each starts with `_about`, which says what the file holds and how to update it, and `_example`, a sample entry
in the right form. The tracker skips both.

| File | What it holds | Source | How it is updated |
|---|---|---|---|
| `legislators.json` | every legislator with party, phone, email and dates of service | Open States (github.com/openstates/people, public domain) | Built by script: `tools/build_reference.py`, after an election or vacancy |
| `site.json` | master list page address, governor and switchboard phones, stalled-bill limits, sign-up cutoffs, chamber leaders by year | Land of Action and the project's decisions; leaders from caucus announcements linked in the file | Edited by hand |

"Edited by hand" means a person types the facts into the file; nothing checks them, so a wrong entry stays wrong until someone fixes
it. "Built by script" means a tool writes the file; rerun the tool rather than editing the file.

### What is read live instead

| Fact | Where it comes from |
|---|---|
| Committee names, usual room and start time, Zoom link, chair, vice chair and members | Each committee's page on nmlegis.gov (`/Committee/Standing_Committee?CommitteeCode=HJC`), read at most once a day and saved in `var/cache/`. If a page fails, the last good copy is used and the update says so. With no copy at all, the bulletin gives the switchboard number instead of names. |
| Each committee's rules for speaking and written comments | The hearing's own schedule PDF. Each bill's entry links to it. Only the sign-up cutoffs (Senate Rules, Judiciary and Tax: 1 hour before) are kept, in `site.json`, because they set the "act by" time. |
| Session dates and the governor's deadline | Computed: third Tuesday of January, 60 days in odd years and 30 in even, then 20 days for the governor. |

### What is read live

| Source | Address | Read with |
|---|---|---|
| Bill database | `nmlegis.gov/Sessions/{YY} Regular/other/LegInfo{YY}.zip` | `mdbtools` |
| Hearing schedules, today and the next 3 days | `nmlegis.gov/Agendas/Standing/{h,s}Sched{MMDDYY}.pdf` | `poppler` (`pdftotext`) |
| Source New Mexico | its public feed, plus one search for each bill added to the list | standard library |
| Santa Fe New Mexican | its news sitemap, and story pages about the Legislature, each opened once | standard library |
| Albuquerque Journal | its news and article sitemaps only (it bars searches and text mining) | standard library |

`docs/DATA-SOURCES.md` has the file formats, codes and traps for each source.

## What is generated

Everything generated goes in `var/` (or the folder given with `--home`). `var/` is not in git.

| Path | What it is | Kept? |
|---|---|---|
| `var/out/bulletin-YYYY-MM-DD-HHMM.md` | the bulletin for that update, in Markdown. The first line is the post's title; the rest goes into a Ghost Markdown card | one per update |
| `var/out/master-list.md` | the master list page, in Markdown, used the same way | replaced each update |
| `var/out/editors-to-do.md` | what the editors still need to write or check | replaced each update |
| `var/nmleg.sqlite` | the tracker's memory between runs: last bills and hearings, a log of changes, news stories seen, which sources failed | yes: back it up, and copy it if the tracker moves to another computer |
| `var/cache/` | downloaded database, schedule PDFs and committee pages; each `.modified` file lets the next download skip unchanged files | can be deleted; it is downloaded again |
| `var/update.log` | output of scheduled runs (see `ops/nmleg.plist`) | grows; trim when you like |

The bulletin and master list page are written only when the master list has at least one bill.

## Email to the editor

`python3 -m nmleg update --mail`, which the schedule runs (with `--ghost`), emails the new bulletin, `master-list.md` and `editors-to-do.md` to the
editor, and to no one else. Its subject and first lines follow what happened in Ghost: `Sent to subscribers:` (how to correct it in
Ghost), `To approve in Ghost:` (publishing the draft is the approval), `No newsletter:` (with the reason, when the update was not
due to make one), `Newsletter problem:` (when Ghost failed), or `Draft for review:` when the update ran without `--ghost`. It names
any source or news outlet that could not be read, says what Ghost did with the newsletter and the master list page, and repeats the
editors' to-do list.

Set it up once on the tracker's Mac:

1. Use a Gmail account for sending, with 2-Step Verification on. Create an app password for it (Google Account, Security, App
   passwords).
2. Put the app password in the Keychain, never in a file:

       security add-generic-password -s new-mexico-legislative-tracker-mail -a SENDING-ACCOUNT@gmail.com -w

   It asks for the password. To change it later, add `-U`.
3. Copy `ops/mail.example.json` to `mail.json` in the project folder, and fill in the editor's address (`to`) and the sending
   account (`from`). `mail.json` stays out of git. Another provider works too: set `host` and `port` (465, or 587 for STARTTLS).
4. Run `python3 -m nmleg update`, then `python3 -m nmleg mail` to send that bulletin. Check that it arrives.

`python3 -m nmleg mail` sends the newest bulletin in `var/out/` at any time, for example after `bulletin` rewrites it.

If the email cannot be sent, the update still writes its files, and the log says why on a line starting `mail`. A missing email at
an update time means something went wrong: the Mac's owner gets an alert (`docs/MAC-OWNER.md`).

## Ghost newsletter

Tested with real sends to one person on December 27, 2026; not yet used for subscribers. `python3 -m nmleg ghost` puts a bulletin into Ghost as an email-only newsletter: it goes
to the newsletter's subscribers and never appears on the site. The heading becomes the subject; the rest goes in Markdown
cards, with a yellow line after each bill in a small HTML block of its own (`LINE` in `ghost.py`: colour and thickness are set there). `WEB_STYLE` there makes the bill titles green in the "View in browser"
copy, where the site's theme would show them dark. The photo at the top is the master list page's feature image, with its alt text and caption,
as they are in Ghost when the newsletter is made (decided December 27, 2026): change it on the page and the next newsletter follows. If
the page cannot be read, the newsletter goes without a photo and the status line says so. Two modes, set by `mode` in `ghost.json`:

- `draft`: the tracker makes a draft and prints the link to it in Ghost's editor. Someone finishes it there and sends it from Ghost.
  Use this whenever a bulletin needs more work than the tracker can do. To send it, choose Publish, then the
  newsletter (`newsletter_name` in `ghost.json`; a draft cannot hold it, and Ghost starts on the site's default one), then **Email only**. Ghost's
  Publish screen does not start on Email only, even though the tracker marks the draft email-only (checked on Ghost 6.85): "Publish and
  email" would also put the bulletin on the website. The tracker's status line, and so the editor's email, says this each time.
- `send`: the tracker sends it, now or at a set time (`--schedule 06:00`). Ghost keeps a scheduled newsletter and sends it on time,
  whether or not the Mac is awake.

`--draft` or `--send` switches the mode for one run without editing `ghost.json`. A bulletin is sent at most once: the tracker
remembers the post it made for each bulletin, asks Ghost about it before any send, and refuses if it is already sent or scheduled,
including when someone sent the draft by hand. If the post was deleted from Ghost, a new one is made only if the old one never
went past a draft; otherwise it may have gone out, and only `--resend` sends it again. A send refused by Ghost leaves the draft in Ghost; running the command again retries
with it.

Ghost answers a send at once and sends the email a moment later, so after a send the tracker asks Ghost again for up to 30 seconds.
`sent` means Ghost handed the email to its email service. `failed` gives Ghost's reason; the post is then marked sent in Ghost
though nobody got it, so the tracker will not send it again by itself: fix the cause and use Retry on the post in Ghost. `not
confirmed` means Ghost had not finished; check the post in Ghost. A send that reached nobody, for example because of a mistyped
`segment`, counts as failed: Ghost itself calls it done. When a scheduled send fails, Ghost leaves the post marked
scheduled with no error (seen on December 25, 2026), so a newsletter still scheduled 5 minutes after its time counts as failed.
`python3 -m nmleg ghost --check` asks Ghost about every newsletter still scheduled or not confirmed, and every `update` does the same
first, so a missed 6:00 AM newsletter shows in the next update's log and in the editor's email. Each failure is reported once.

    python3 -m nmleg ghost                                # the newest bulletin, as ghost.json's mode says
    python3 -m nmleg ghost --draft                        # this time, only a draft
    python3 -m nmleg ghost --send --schedule 06:00        # this time, send at the next 6:00 AM
    python3 -m nmleg ghost --check                        # what became of newsletters still scheduled or not confirmed
    python3 -m nmleg ghost --bulletin sample/2026-replay/bulletin-2026-02-06.md --draft      # a chosen file, for testing
    python3 -m nmleg update --ghost --mail                # an update, then Ghost, then the editor's email, which says what Ghost did

For testing, Ghost can run on this Mac (`ghost install local`, then `"site": "http://localhost:2368"`); plain `http://` is
accepted for localhost only. A local Ghost has no email service, so it tests everything but delivery; use its Preview, Email tab
to see the email.

### The master list page

With `--ghost`, every update (evening included) also replaces the content of the master list page in Ghost with the new
`master-list.md` (decided December 25, 2026). The page is found by its address, `master_list_url` in `data/site.json`; it must
already exist, and the tracker never creates one. Only the tracker's own block changes, the Markdown block with
the "Updated Fri Feb 6, 7:00 PM." line. The page's title, feature image, address, status and settings stay, and so does any text,
image or button added above or below that block (since December 27, 2026). If the text is the same as before, nothing is changed.
Edits inside the tracker's block are replaced at the next update, so lasting changes go in `master-list.csv`. If the block is
missing from a page with other content, or is there twice, the page is left alone and the update reports it with what to do.
Do not change the page's address. `"master_page": false` in `ghost.json` switches this off. Tested on a Ghost
running on the Mac.

The bill titles' green, `#098E5B`, and the dividers' yellow, `#f9c430`, are not in the Markdown, which cannot hold colour. They are a style set once on the page in Ghost:
page settings, Code injection, Page header, with the contents of `ops/master-page-style.html`. The tracker does not touch it. If the
page is ever made again, paste it again.

Set it up once, on a test site first:

1. In Ghost, Settings, Integrations, add a Custom Integration. Copy its Admin API key.
2. Put the key in the Keychain, never in a file. The account is the site's address, exactly as in `ghost.json`:

       security add-generic-password -s new-mexico-legislative-tracker-ghost -a https://SITE.ghost.io -w

For a real send on Land of Action's site before the session, use a separate test newsletter that new members do not join and that
Portal does not show, and also a label: give your own member record the label `tracker-test` and set `"segment":
"label:tracker-test"`. Only labelled members of that newsletter get it (checked on Ghost 6.85: 1 recipient instead of 2).

3. Copy `ops/ghost.example.json` to `ghost.json` and fill in the site (the API URL shown with the key; for Land of Action
   `https://land-of-action.ghost.io`, since `www.landofaction.org` redirects API calls there), the newsletter's slug (Settings, Newsletters) and who receives
   it (`segment`). `ghost.json` stays out of git. Leave `mode` at `draft` until a test send has been checked.

## Commands

    python3 -m nmleg update                          # download, compare with the last run, check the news, write the output
    python3 -m nmleg update --mail                   # the same, then email the new bulletin to the editor
    python3 -m nmleg update --ghost --mail --alert   # the same, with the Ghost newsletter first, and an alert if it fails (what the schedule runs)
    python3 -m nmleg alert                           # send a test alert to the Mac's owner
    python3 -m nmleg bulletin                        # rewrite the output from the last update, e.g. after editing the list
    python3 -m nmleg mail                            # email the newest bulletin to the editor now
    python3 -m nmleg ghost                           # put the newest bulletin into Ghost as a newsletter (see "Ghost newsletter")
    python3 -m nmleg news                            # check the three news outlets and list what mentions each bill
    python3 -m nmleg news --since 2027-01-19         # also read the outlets' archives from a date
    python3 -m nmleg doctor                          # read every live source once and report what works

Options before the command:

- `--home FOLDER` keeps state and output somewhere other than `var/`. Use it for experiments, so the real state is untouched.
- `--at 2026-02-08T19:00` pretends it is that Mountain time.
- `bulletin` and `news` take `--list FILE` to read a master list other than `master-list.csv`.

Replay a past evening from saved files, without the network:

    mkdir -p /tmp/replay/cache && cp var/cache/committee-*.html /tmp/replay/cache/     # committee members, saved by doctor
    python3 -m nmleg --home /tmp/replay --at 2026-02-08T19:00 update --accdb var/cache/LegInfo26.accdb --schedules pdftest/*Sched020926.pdf
    python3 -m nmleg --home /tmp/replay --at 2026-02-08T19:00 bulletin --list sample/example-master-list.csv

`--schedules` also takes the text versions in `tests/fixtures/`. Without `--accdb`, bills have no titles or sponsors.

## How the bulletin decides

A bill **needs action** when it has a hearing posted, a floor vote coming, or is on the governor's desk. A bill the list
**supports** also needs action when it is **stalled**: 7 days in a committee with no hearing, or 4 days in the last two weeks of the
session. The count restarts when the bill moves or is heard. A stalled bill the list opposes is good news, so it is not flagged.
The limits are in `data/site.json`.

Only bills that need action are in the bulletin, soonest deadline first, then stalled ones. All others are on the master list page,
as "No Action Needed as of" the date. Signed and dead bills appear only there.

Every bill in the bulletin has the same nine fields in the same order: what it does, where it is, what's new, calls to make, attend or
comment, talking points, why we support or oppose it, sponsors, and in the news. An empty field says so, and text an editor still owes
shows as `[Editors: ... needed]`. "In the news" always has a line for each of the three outlets.

Each hearing's sign-up and written-comment deadlines are marked open, closing (due before the next update) or closed. Room and Zoom
details come from the posted schedules, usually a day ahead. Before then, the tracker shows the committee's usual room and Zoom link,
marked as not confirmed, and when it usually starts. Each entry links to the hearing's posted schedule, where the committee states its
own rules for speaking and written comments.

If a committee's page cannot be read and no saved copy exists, "Calls to make" gives the chamber switchboard instead of members.

A failed download is reported at the top of the bulletin. It is never treated as a cancelled hearing or as "no news".

## The news search

A story that names a bill's number is added to that bill's "In the news" automatically. A headline that only matches the bill's
`news_words` goes to `editors-to-do.md` as a possible story, ready to paste into the links column. An outlet that could not be read
shows as "could not be fully checked today", never as "nothing found".

| Outlet | What is read | What can be missed |
|---|---|---|
| Source New Mexico | full text, from its public feed | little |
| Santa Fe New Mexican | headlines, and the text of stories about the Legislature | bills named only in stories filed elsewhere |
| Albuquerque Journal | headlines only | bills named only inside a story |

Possible stories count only from January 1 until the governor's last day to act. Up to 40 Santa Fe New Mexican stories are opened per
run; if more are waiting, the news line says how many. The tracker keeps links, headlines and bill numbers, never story text. Add a
date to each story in the links column so older bulletins stay true.

## Three updates a day (Mountain time)

| Run | Why |
|---|---|
| 6:00 AM | Before the 8:00 AM sign-up cutoff for 9:00 AM Senate Rules hearings |
| 11:30 AM | Before the 12:30 PM cutoff for 1:30 PM hearings with a 1-hour rule; catches morning changes |
| 7:00 PM | Tomorrow's hearings, in time to write that evening |

Every update writes the bulletin and emails the editor. With `--ghost`, which the schedule uses, the newsletter follows one rule
(decided December 25, 2026):

- The day's first update sends the day's newsletter: normally 6:00 AM, or 11:30 AM if the morning run failed or the Mac slept.
- The 11:30 AM update sends a second only if something readers must act on changed since the morning's: a bill newly facing a
  hearing, a floor vote or the governor; a hearing with a new committee, time or room; a bill at a new stage; or a hearing still to
  come that left the schedule. News, a bill turning stalled and hearings already held do not count. Never more than two a day.
- The 7:00 PM update sends none: tomorrow's hearings go in the next morning's newsletter.

A draft made in `draft` mode counts as the day's newsletter; a failed send does not, so the next update tries again. The log and
the editor's email give the reason each time. `nmleg ghost` run by hand ignores the rule.

`ops/nmleg.plist` schedules these on a Mac, each followed by the Ghost newsletter and the email to the editor; the instructions are in `docs/MAC-OWNER.md`. It is not switched on yet.

## File structure

    master-list.csv          the editors' list of bills (input; not in git)
    mail.json                the editor's address and the sending account (not in git; see "Email to the editor")
    ghost.json               the Ghost site and newsletter (not in git; see "Ghost newsletter")
    data/                    legislators and site settings (input; see above)
    nmleg/                   the tracker
    tests/                   automated tests, with saved schedules and committee pages in tests/fixtures/
    tools/                   one-off scripts for maintainers
    pdftest/                 all 51 official schedule PDFs of the 2026 session, for replays and tests of the PDF reader
    sample/                  an example master list, and five example bulletins with master list pages from 2026
    ops/nmleg.plist          the Mac schedule for three updates a day, each put into Ghost and emailed to the editor
    ops/mail.example.json    a template for mail.json
    ops/ghost.example.json   a template for ghost.json
    ops/alerts.example.json  a template for alerts.json
    alerts.json              who is told when an update fails (not in git; see docs/MAC-OWNER.md)
    checklist.md             key dates of the 2027 session
    docs/MAC-OWNER.md        for the Mac's owner: what to do and when, every command, input and setting
    docs/LAND-OF-ACTION-OWNER.md   for Land of Action's owner: the bill list, checking and publishing
    docs/HANDOFF.md          status, decisions and why, next steps, known gaps
    docs/DATA-SOURCES.md     official file formats, codes and traps
    docs/INPUTS-OUTPUTS.md   what goes in and comes out for each operator and the editors
    Heidi's guidance.md      the client's specification (not in git)
    CLAUDE.md                rules for Claude Code when working on this project
    var/                     everything generated (not in git; see above)

### The `nmleg` package

Each module uses only those above it in this list:

| Module | What it does |
|---|---|
| `times.py` | Mountain time, hearing times as the Legislature writes them, the update schedule, the session calendar |
| `fetch.py` | all network access, including sending email and Ghost requests; every download reports its status, so a failure never hides |
| `position.py` | where a bill is and who decides next; the only reader of the Legislature's location codes |
| `leginfo.py` | the official bill database |
| `committees.py` | the committee pages: name, room, start time, Zoom link, chair and members |
| `schedule.py` | the hearing schedule PDFs |
| `masterlist.py` | reads `master-list.csv` and lists what the editors still owe |
| `news.py` | the three news outlets |
| `status.py` | each bill's next hearing, deadlines, stalled days and changes since the last run; pure functions |
| `bulletin.py` | the bulletin and master list page, as Markdown for a Ghost Markdown card |
| `store.py` | saves and loads `var/nmleg.sqlite` |
| `mail.py` | the draft email to the editor: settings, the Keychain password, the message and its attachments |
| `alert.py` | the alert to the Mac's owner when an update fails, and its settings |
| `ghost.py` | the bulletin as a Ghost newsletter: settings, the Keychain key, the signed token, the requests; pure |
| `engine.py` | one update, start to finish: connects the modules above to the network and the store |
| `__main__.py` | the command line |

### Tools

| Script | What it does |
|---|---|
| `tools/replay_2026.py` | rebuilds `sample/2026-replay/`: `python3 tools/replay_2026.py var/cache/LegInfo26.accdb pdftest sample/2026-replay`. Uses the committee pages saved in `var/cache/` (run `doctor` first) |
| `tools/measure_waits.py` | measures how long bills waited for hearings in a past session, the evidence behind the stalled limits |
| `tools/build_reference.py` | rebuilds `data/legislators.json` from Open States; needs the `pyyaml` package |

The example bulletins use real votes, hearings and news. Their support and oppose labels, reasons and talking points were invented
for the example, and every page says so.

## Tests

    pip install pytest
    python3 -m pytest -q

The tests need no network. They run against saved schedules and pages shaped like the outlets' real ones.

| File | What it covers |
|---|---|
| `tests/test_sources.py` | times, the session calendar, bill numbers, location codes, schedule PDFs (including awkward 2026 layouts), committee pages, failed downloads, the `data/` files |
| `tests/test_status.py` | sign-up and comment deadlines, usual rooms and Zoom links, change detection, failed downloads that must not look like cancellations, a new year |
| `tests/test_bulletin.py` | reading the master list, each bill's entry at every stage, the whole bulletin and master list page, writing the output, stalled bills |
| `tests/test_news.py` | finding bill numbers in text, reading each outlet, archives after a gap, refused pages, keeping editors in charge |
| `tests/test_mail.py` | the draft email to the editor: recipients, attachments, failed sources named, missing settings or password reported |
| `tests/test_ghost.py` | the Ghost newsletter: token, Markdown card, send, schedule, draft mode and the toggle, never sending twice, every failure reported |
| `tests/test_alert.py` | failure alerts: every way an update can end, the email, the check-in |
| `tests/test_update.py` | the scheduled update with an empty master list |
| `tests/common.py` | shared test data: a bill, a hearing, the saved schedules and one update |
| `tests/fixtures/` | nine 2026 schedules as text, and three committee pages (House Judiciary, House Rules, Senate Judiciary) |

One test reads a real bill database and is skipped unless you name one:

    NMLEG_ACCDB=var/cache/LegInfo26.accdb python3 -m pytest -q

After changing what the bulletin says, rebuild `sample/2026-replay/` and read the February 6 bulletin, raw and rendered, including at phone width.

## Update before the session

`docs/MAC-OWNER.md` has the full list, with dates. In short:

1. Committee members update themselves from the Legislature's pages. Run `doctor` once 2027 assignments are posted and check
   that it reads all 22 committees.
2. `data/legislators.json`: rerun the tool on a fresh copy of github.com/openstates/people. As of December 22, 2026 it had not
   named the new members for H4, H7, H27, H38, H39, H50, H57, H59, H63, H64 and H66.
3. `site.json`, `signup_hours`: check which committees make speakers sign up ahead, from the first schedules of the session.
4. `site.json`, `leaders`: confirm the Speaker and President pro tempore after the opening-day votes.
5. Run `doctor` when prefiled bills appear, then switch on the schedule.

## Known limits

- The PDF reader placed all 1,203 bill listings in the 51 official schedules of the 2026 session. Watch the `!` warnings for new layouts.
- The database's own committee member lists are years out of date, so they are deliberately ignored.
- The database names up to five sponsors per bill; LegiScan shows the rest.
- Floor votes have no posted time, so they carry no deadline.
- The Legislature's site changes. `doctor` flags any bill it cannot place in a hearing.
- More gaps, and the decisions behind the rules above, are in `docs/HANDOFF.md`.

## Credits

Legislator data: Open States (public domain). Bills, schedules and committee members: New Mexico Legislature.
The GPL-licensed akkana/billtracker and openstates-scrapers projects were consulted to learn the official file formats;
no code from either is included.
