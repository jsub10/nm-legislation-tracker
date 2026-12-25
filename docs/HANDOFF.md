# Handoff, December 22, 2026

Built in one day in a Claude chat, then moved to Claude Code. The user is building this for Land of Action; Heidi is the contact
there and wrote the guidance.

## Status

Working and tested:
- Reads the bill database and hearing schedule PDFs, detects changes, and writes the bulletin, master list page and editors' to-do list
- News search, confirmed on the live sites by the user on December 22: all three outlets read in full
- Stalled bills in the bulletin
- Five example bulletins with matching master lists, in `sample/2026-replay/`
- Emailing each new bulletin to the editor (`update --mail`), tested offline only

Not done yet:
- `master-list.csv` has only its header row. Land of Action has not supplied bills.
- The tracker has never run during a live session. 2026 was replayed from saved files.
- The three-times-a-day schedule (`ops/nmleg.plist`) is not switched on.
- The email to the editor has not been sent for real. It needs `mail.json`, a sending account and its Keychain entry (README,
  "Email to the editor"), and the editor's address from Land of Action.

## Next steps

1. **Confirm the stalled threshold with 2025 data.** 7 days is based on 2026, a 30-day session. 2027 runs 60 days, like 2025. If the
   zip is not in `var/cache` yet:

       curl -o var/cache/LegInfo25.zip "https://www.nmlegis.gov/Sessions/25%20Regular/other/LegInfo25.zip"
       unzip -o var/cache/LegInfo25.zip -d var/cache/2025
       python3 tools/measure_waits.py var/cache/2025/*.accdb 2025

   Compare with the 2026 "database only" table below, not the one with schedules. Pick the number of days by which most hearings that
   will come have come, while a waiting bill still has a fair chance. Settle it with the user, then edit `data/site.json`.
2. **Ghost newsletter: finish the live tests.** `nmleg ghost` is built (December 25) and tested on a Ghost running on the Mac: the
   Markdown card matches what Ghost's editor saves, and draft mode works. Still to test: an email-only send, a scheduled send,
   failures, a second send refused, then the real look on Land of Action's site with a draft and Ghost's "Send test email". See
   `docs/ARCHITECTURE-REVIEW.md`.
3. **Heading of a second newsletter on the same day (decided December 25).** The day's first newsletter keeps today's heading,
   `February 6, 2026. Two Bills Need Action`. Any later newsletter that day reads `February 6, 2026 - UPDATE. Two Bills Need Action`,
   in the post's title and so the email's subject. (This replaces an earlier idea of Morning, Afternoon and Evening Editions.) To
   settle when building: whether a third one that day also says just UPDATE; that "already sent today" means a newsletter Ghost sent
   or scheduled that day, from the tracker's record; and whether the bulletin file shows UPDATE too. Update the heading rule in
   `CLAUDE.md` when it is built.
4. **Before January 19, 2027** (prefiling January 4-15, session January 19 to March 20):
   - committee members come from the Legislature's pages: run `doctor` once 2027 assignments are posted
   - new House members and phone numbers, `data/legislators.json` (README lists the districts missing on December 22)
   - which committees make speakers sign up ahead, `signup_hours` in `data/site.json`
   - confirm the Speaker and President pro tempore after the opening-day votes, `leaders` in `data/site.json`
   - set up the email to the editor and send one by hand (`python3 -m nmleg mail`)
   - run `doctor` when prefiled bills appear, then switch on the schedule
   - the full list for both operators is in `checklist.md`

## Questions for Heidi

- Who approves bulletins, and by what time? Their email address is needed for `mail.json`.
- Where will the master list live? A shared Google Sheet was suggested. The tracker reads a CSV today.
- What is the master list page's real address? `master_list_url` in `data/site.json` is a placeholder.
- Are 7 days, and 4 late in the session, the right limits for a stalled bill?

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
