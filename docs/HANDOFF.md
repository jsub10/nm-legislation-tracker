# Handoff, December 25, 2026

Built in one day in a Claude chat, then moved to Claude Code. The user is building this for Land of Action; Heidi is the contact
there and wrote the guidance.

## Status

Working and tested:
- Reads the bill database and hearing schedule PDFs, detects changes, and writes the bulletin, master list page and editors' to-do list
- News search, confirmed on the live sites by the user on December 22: all three outlets read in full
- Stalled bills in the bulletin
- Five example bulletins with matching master lists, in `sample/2026-replay/`
- Emailing each new bulletin to the editor (`update --mail`), tested offline only
- The Ghost newsletter (`nmleg ghost`, `update --ghost`), built December 25 and tested on a Ghost 6.85 running on this Mac: the
  Markdown card, draft and send modes, email-only sends, scheduled sends and `ghost --check`, the guards against sending twice,
  the label filter, one newsletter each morning plus a second at midday only if something changed
- The master list page replaced in Ghost after each update, tested on the same local Ghost
- Real sends on Land of Action's Ghost, December 27, both to one person on a separate `Tracker test` newsletter: one sent by the tracker
  (delivered and opened, `segment` `label:tracker-test`), one a draft published by hand as Email only. Neither is listed on the site,
  and the tracker refused to send either again. No bulletin has gone to subscribers yet

Not done yet:
- `master-list.csv` has only its header row. Land of Action has not supplied bills.
- The tracker has never run during a live session. 2026 was replayed from saved files.
- The three-times-a-day schedule (`ops/nmleg.plist`, now `update --ghost --mail --alert`) is not switched on.
- Since December 27, `ghost.json` on this Mac points at Land of Action's Ghost (`draft` mode, key in the Keychain). A draft of the
  February 6 sample was made there and its test email arrived. The master list page is `state-legislation`; on December 27 it was an
  empty draft, not yet published.
- The email to the editor has not been sent for real. It needs `mail.json`, a sending account and its Keychain entry (README,
  "Email to the editor"), and the editor's address from Land of Action.

## Next steps

1. **Confirm the stalled threshold with 2025 data** (not urgent: the user is content with the current limits for now). 7 days is based on 2026, a 30-day session. 2027 runs 60 days, like 2025. If the
   zip is not in `var/cache` yet:

       curl -o var/cache/LegInfo25.zip "https://www.nmlegis.gov/Sessions/25%20Regular/other/LegInfo25.zip"
       unzip -o var/cache/LegInfo25.zip -d var/cache/2025
       python3 tools/measure_waits.py var/cache/2025/*.accdb 2025

   Compare with the 2026 "database only" table below, not the one with schedules. Pick the number of days by which most hearings that
   will come have come, while a waiting bill still has a fair chance. Settle it with the user, then edit `data/site.json`.
2. **Failure alerts: finish the setup.** Built December 27, 2026 (see "Decisions and why"). The email to the Mac's owner was tested for
   real from a launchd job. The user set the healthchecks.io check aside the same day, so a missed update goes unnoticed unless the
   Mac's owner reads the log each day. Its three-line schedule has not been tried there yet. Running on PythonAnywhere was looked at
   and also set aside: the tracker stays on the Mac.
3. **Continue the architecture review** (`docs/ARCHITECTURE-REVIEW.md`). Points 1 and 5 are settled; 4 is built, see step 2; 2, 3 and 6 remain.
4. **Before January 19, 2027** (prefiling January 4-15, session January 19 to March 20):
   - committee members come from the Legislature's pages: run `doctor` once 2027 assignments are posted
   - new House members and phone numbers, `data/legislators.json` (README lists the districts missing on December 22)
   - which committees make speakers sign up ahead, `signup_hours` in `data/site.json`
   - confirm the Speaker and President pro tempore after the opening-day votes, `leaders` in `data/site.json`
   - set up the email to the editor and send one by hand (`python3 -m nmleg mail`)
   - switch on the schedule for January 4, and run `doctor` when prefiled bills appear
   - the full lists are in `docs/MAC-OWNER.md` and `docs/LAND-OF-ACTION-OWNER.md`

## Settled by the user, December 27, 2026

- One person at Land of Action, the owner, is in charge of all its content. "Editor", "editors" and "website operator" in these
  files all mean her.
- The three daily updates start January 4, 2027.
- The master list is `master-list.csv` in the project folder on this Mac. While it has no bills, no bulletin or page is written and
  nothing goes to Ghost or by email; the update counts as a success. From the first bill on, both are written and put in Ghost.
- For the first few days the owner checks the bulletin draft and publishes it as Email only, and checks the master list page and
  publishes it on the site (the user also calls this page "the newsletter"). After that both are automatic: `mode` becomes `send`
  in `ghost.json`. The page needs no switch: once published, each update changes it live, with no check first.
- The stalled limits stay at 7 days, and 4 late in the session, for now.

## Questions for Land of Action

- Is the address in `mail.json` the owner's?
- The bills themselves, with recommendations, reasons and talking points.

## Decisions and why

| Decision | Reason |
|---|---|
| Follow the master list, not districts or counties | The client's readers act on shared bills. An earlier version matched residents to districts; counties turned out to misdirect people |
| Updates at 6:00, 11:30 and 19:00 Mountain | Each falls before a sign-up cutoff, or gives an evening to prepare |
| A bill needs action if a hearing is posted, a floor vote is coming, it is on the governor's desk, or it is stalled | The user asked for only bills needing action, then for stalled ones too |
| Stalled counts only for bills we support | A stalled bill we oppose is good news; asking for a hearing would backfire |
| 7 days, or 4 in the last 14 days of the session | See the evidence below |
| A committee's phone list repeats under each bill it is hearing | The user wants each entry to stand alone |
| A story naming the bill number is added automatically; a headline match goes to editors | Topic words alone match many unrelated stories |
| Headline matches count only from January 1 to the governor's deadline | The live test suggested September uranium stories for a bill that died in February |
| Bill numbers match only within the same year | Numbers restart every session |
| Committee members come from the Legislature's committee pages, not a file (December 24, 2026) | A hand-typed roster went stale every session. The pages are read once a day; the last good copy covers a failure |
| Each entry links to the hearing's schedule for the committee's speaking rules; only sign-up cutoffs are kept, in `site.json` | Copied rules dated from 2024 and 2025 and could not be checked. The schedule is the committee's own current word. The cutoffs set the "act by" time |
| Each scheduled update emails the bulletin, master list page and to-do list to the editor only (December 24, 2026) | The editor approves before anything reaches the website operator. The tracker sends it itself, with Python's own mail library, so no Claude session or extra service is needed. The password stays in the Keychain and the addresses in an untracked `mail.json`. This replaced the rule that nothing is sent |
| The bulletin, master list page and editors' list are Markdown files, not HTML (December 24, 2026) | The user asked for it. Markdown reads plainly in a text editor and pastes into a Ghost Markdown card. Lost from the HTML: colours on the bill's path (now ✓, bold ▶ for the current step, ✗ for a stop). Also lost: the summary table's links to each entry. Anchors inside the headings were tried and failed in Ghost, even in a separate tab, and email programs do not follow links within a message; Ghost's own heading IDs change format between versions. The table is followed by "Scroll down for actions you should take on each bill." |
| Each field is one paragraph: label in bold, rows on separate lines joined by line breaks, several rows bulleted with • (December 24, 2026) | The user asked for a more compact bulletin. Ghost themes space every paragraph and list item; this halves the blocks per bill. The theme's own line spacing can only be changed in Ghost (Code injection) |
| The session calendar is computed, not kept in a file | The constitution fixes it: third Tuesday of January, 60 or 30 days, then 20 for the governor |
| The Ghost newsletter goes out even when no bill needs action (December 25, 2026) | Subscribers hear every day, so a quiet day is not mistaken for a missing newsletter. Skipping was built and dropped the same day |
| One newsletter each morning; a second at midday only if something readers must act on changed; none in the evening (December 25, 2026) | The morning is the first time the whole day's schedule is known, before the 8:00 AM sign-up cutoffs; the midday check catches morning changes before the 12:30 PM cutoffs; more would wear out subscribers |
| Approval follows `mode` in `ghost.json` (December 25, 2026): in `draft` mode the editor publishing the draft in Ghost is the approval; in `send` mode nothing is approved first, and the editor corrects in Ghost | The editor has to publish a draft anyway, so that step is the approval. A sent newsletter can be corrected in Ghost: editing the post updates its "View in browser" copy (checked on Ghost 6.85), though not emails already delivered; for anything that matters she sends a short correction as Email only. The editor's email says which applies |
| The tracker replaces the content of the master list page in Ghost after each update (December 25, 2026) | The user asked to take the website operator out of the routine. Only an existing page found by `master_list_url` is changed, never created; its title and settings stay. Hand edits in Ghost are replaced at the next update, so lasting changes go in `master-list.csv`. The page holds only facts from the Legislature and the editors' own text. Tested on a local Ghost |
| On that page the tracker replaces only its own block, found by its "Updated ..." line (December 27, 2026) | The user asked for a feature image and text blocks on the page. If the block is missing or there twice, the page is left alone and the failure reported, since guessing could erase someone's work. Tested on Land of Action's draft page |
| A divider follows each bill in the bulletin and on the page, `#f9c430` (December 27, 2026) | The user asked for it. On the page the colour is in `ops/master-page-style.html`. In the email it is a fixed 2-pixel HTML block, `LINE` in `ghost.py`: a `---` in Markdown came out grey, and Ghost's own Divider is always 1 pixel, which the user found too light |
| A failed update emails the Mac's owner, and every update checks in with healthchecks.io (December 27, 2026) | The user chose the Mac's owner, who can fix it, not the owner of Land of Action. A Mac that is off cannot report itself, so an outside service must notice. It is told only success or failure. If the alert email fails, the check-in says failed, so the service sends the alert. Unread committee pages and news outlets do not raise an alert: the last good copy, or the bulletin's own note, covers them |
| No `bill_manager` column (December 27, 2026) | The user asked to remove it. The first official sponsor is shown as the lead |
| The schedule names Python by its full path (December 27, 2026) | The path it had found Apple's Python 3.9, too old for the tracker |
| Bulletins name Land of Action as author (December 27, 2026) | The user asked for it. Ghost otherwise names the site's owner. `author` in `ghost.json` holds the staff account's slug, `land` |
| Newsletters use the master list page's feature image, alt text and caption (December 27, 2026) | The user asked for the same photo in the emails. Taking it from the page keeps it in the editors' hands, with no setting here. Permission to use the first photo was confirmed by the user on December 27, 2026 |
| The master list page opens with a table of every bill; numbers and titles are bold, titles green `#098E5B` (December 27, 2026) | The user asked for it. Markdown holds no colour, so the green is a style set once in the page's Code injection in Ghost, kept in `ops/master-page-style.html`. It does not reach emails. In the bulletin's table, number and title are instead one bold link to LegiScan, shown in the newsletter's link colour, which is the site's accent, the same green. If that colour is changed in Ghost (Settings, Newsletters), the table changes with it |

## Evidence for the stalled threshold

2026 House and Senate bills, 786 committee waits. "Came" is the share of hearings that had come by then. "Later" is the share of bills
still waiting that were heard afterwards.

| Days | Schedules and database: came | later | Database only: came | later |
|---|---|---|---|---|
| 3 | 32% | 70% | 24% | 56% |
| 5 | 64% | 56% | 49% | 47% |
| 7 | 84% | 39% | 76% | 32% |
| 10 | 93% | 25% | 89% | 19% |
| 14 | 98% | 11% | 96% | 9% |

Bills reaching a committee in the last two weeks: after 4 days, 81% of hearings had come and 31% of those still waiting were heard
later. After 7 days, 8%. (Schedules and database.)

## Known gaps

- **Santa Fe New Mexican stories outside its Legislature section are not opened.** Its end-of-session bill tracker, filed under local
  news, named SB 2 and SB 29 and was missed.
- **Albuquerque Journal stories that name a bill only in the text are missed.** Only headlines are read. Editors should search by hand.
- **Companion bills are not linked.** SB 230 showed no news although its House twin, HB 288, had some.
- **A bill's idea can pass in another bill.** SB 12 died, but a larger physician credit passed in SB 151. Editors must add this.
- **The stalled clock starts when the tracker first sees a bill in a committee.** Starting mid-session undercounts waits.
- **Stalled covers committees only.** Bills waiting for assignment, or in the Senate Committees' Committee, never count as stalled.
- Tabled bills we support are not flagged for action, though people could ask for them to be taken up again.
- "What's new" looks back 24 hours, so the same news can appear in more than one update a day.
- At most five sponsors per bill are in the official database.

## The example bulletins

Weeks, days and bills were drawn at random from the 2026 session. Votes, hearings and news links are real. **Support and oppose labels,
reasons and talking points were invented for the example**, and every page says so. `tools/replay_2026.py` holds the dated history of
each bill by hand, because the final database shows only how bills ended.
