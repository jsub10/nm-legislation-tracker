# Checklist for the 2027 session

Two people share the work:

- **Claude operator**: runs the tracker on its Mac, with Claude Code, and keeps it healthy.
- **Website operator**: puts the bulletin and master list page on landofaction.org (Ghost), after an editor approves them.

Key dates for 2027:

| Date | What happens |
|---|---|
| January 4-15 | Bills can be prefiled |
| January 19 | Session opens (noon); opening-day votes for Speaker and President pro tempore |
| March 17 | From here, bills reaching the governor have until April 9 |
| March 20 | Session ends (noon) |
| April 9 | Governor's last day to sign or veto |

Nothing is posted automatically. After each scheduled update the tracker emails the bulletin, the master list page and the editors'
to-do list to the editor, and to no one else. The editor approves and forwards them to the website operator, who posts them. Saving
bulletins as Ghost drafts is planned but not started, and waits for the project owner's go-ahead.

## Before the session

### Decisions to get from Land of Action (both)

- [ ] Who approves each bulletin, and by what time of day, and the editor's email address.
- [ ] Where the master list lives (a shared Google Sheet was suggested), and who exports it to `master-list.csv`.
- [ ] The master list page's real address on landofaction.org.
- [ ] Whether a supported bill counts as stalled after 7 days without a hearing (4 in the last two weeks).

### Claude operator

By early January:

- [ ] `git pull` on the tracker's Mac. Check that `brew list mdbtools poppler` shows both, and that `python3 -m pytest -q` passes.
- [ ] Put the master list page's address in `master_list_url` in `data/site.json`.
- [ ] Settle the stalled limit. 2027 is a 60-day session, like 2025; the current 7 days came from 2026's 30 days. Follow step 1 of
      "Next steps" in `docs/HANDOFF.md` (`tools/measure_waits.py` on the 2025 database), agree a number with Land of Action, and
      edit `stalled_days` and `stalled_days_late` in `data/site.json`.
- [ ] Ask Claude to keep `docs/HANDOFF.md` current as decisions are made.

During prefiling (January 4-15):

- [ ] Run `python3 -m nmleg doctor`. Expect `bill database: updated` once the 2027 database is posted, and "committees with a member
      list: 22 of 22". A `failed` line means a source could not be read; ask Claude to look into it.
- [ ] Refresh legislators: download a fresh copy of github.com/openstates/people and run
      `python3 tools/build_reference.py PATH_TO_IT`. New House members take office in January; on December 22 Open States had not
      yet named those for H4, H7, H27, H38, H39, H50, H57, H59, H63, H64 and H66. Rerun `doctor` and check that "districts without a
      current legislator" says none (or only real vacancies).
- [ ] Once the editors have a list, save it as `master-list.csv` in the project folder (UTF-8 CSV, header row as in
      `sample/example-master-list.csv`). Never edit it on the editors' behalf.
- [ ] Run `python3 -m nmleg news --since 2027-01-01` once, so stories from before the session are found.
- [ ] Set up the email to the editor: a sending Gmail account with an app password in the Keychain, and `mail.json`. Follow "Email
      to the editor" in `README.md`.
- [ ] Run `python3 -m nmleg update`, then `python3 -m nmleg mail`. Check with the editor that the email arrived, with three files
      attached. `editors-to-do.md` lists missing text and wrong bill numbers.
- [ ] Test the Ghost newsletter on a test Ghost site first, then Land of Action's: Admin API key in the Keychain and `ghost.json`,
      `mode` at `draft`. Follow "Ghost newsletter" in `README.md`. Check a draft in Ghost's editor, then a test send to yourself.
- [ ] Before switching on the schedule, check `ghost.json`: it must point at Land of Action's site, and `mode` decides whether each
      update only makes a draft or sends to every subscriber. At most two a day: each morning, and at midday only if something changed.
- [ ] Switch on the three daily updates (6:00 AM, 11:30 AM, 7:00 PM): follow the instructions at the top of `ops/nmleg.plist`. Set the
      Mac never to sleep while plugged in, or updates and emails run late, when it wakes. Each update emails the editor.
- [ ] Back up `var/nmleg.sqlite` (the tracker's memory between runs).

After opening day (January 19-20):

- [ ] Confirm the Speaker, President pro tempore and floor leaders, and update `leaders` → `"2027"` in `data/site.json`.
- [ ] Run `doctor` again: committee members change when assignments are announced. It should still read 22 of 22.
- [ ] Look at the first schedules (`var/cache/*Sched*.pdf`). Check which committees make speakers sign up ahead and how many hours
      before. Senate Rules, Judiciary and Tax used 1 hour in 2026. Update `signup_hours` in `data/site.json` to match.

### Website operator

- [ ] Create the master list page on landofaction.org at the agreed address.
- [ ] Decide how a bulletin goes up: a new post per bulletin, or one post kept updated.
- [ ] Practise once with `sample/2026-replay/bulletin-2026-02-06.md`. Open it in a text editor. Use the first line, without the `#`,
      as the post's title. Copy everything below it into a Ghost Markdown card, and preview at desktop and phone width. Check that the
      table near the top shows as a table. Do not publish the sample: its positions
      are invented.
- [ ] Agree with the editor how approved bulletins reach you: the editor forwards the tracker's email.

## During the session

### Claude operator, each update

- [ ] Read the update's summary (the end of `var/update.log`): bills, hearings, changes, any `failed` source, and the `mail` line.
- [ ] `mail  sent to ...` means the editor has the draft. Anything else means the editor got nothing: fix the cause (it is named), then
      run `python3 -m nmleg mail`.
- [ ] A `failed` source means the tracker could not read it, not that there is no hearing or no news. Run
      `python3 -m nmleg update` again a little later. If it keeps failing, check the Legislature's site by hand and tell the editors.
- [ ] Lines starting `!` mean a schedule had a layout the reader was unsure of. Open that schedule PDF and check the bills it lists.
      If one was missed, ask Claude to fix the schedule reader and add a test.
- [ ] After the editors change the master list, export it again and run `python3 -m nmleg bulletin` to rewrite the output without
      downloading anything, then `python3 -m nmleg mail` to send it to the editor.

### Claude operator, each week

- [ ] Run `python3 -m nmleg doctor`.
- [ ] Back up `var/nmleg.sqlite`.
- [ ] Trim `var/update.log` if it is large.
- [ ] Note anything odd in `docs/HANDOFF.md` under "Known gaps".

### Website operator, each bulletin

- [ ] Wait for the editor to forward the bulletin and master list page. The forward is the approval. Never post from a draft the
      editor has not forwarded.
- [ ] Check the heading's date and count, for example `February 6, 2027. Two Bills Need Action`.
- [ ] Spot-check one hearing against the Legislature's schedule: date, time and room.
- [ ] Use the bulletin's first line, without the `#`, as the title. Paste everything below it into a Ghost Markdown card, preview at
      desktop and phone width, then publish.
- [ ] Replace the master list page with the new `master-list.md` the same way.
- [ ] Morning and midday bulletins catch sign-up cutoffs (8:00 AM and 12:30 PM for 1-hour committees). Post them promptly, or they
      are out of date.

## Late session and after (March 17 to April 9)

- [ ] Claude operator: keep the updates running until April 9. Bills on the governor's desk still need calls.
- [ ] Website operator: keep posting bulletins while bills await the governor.
- [ ] After April 9 (both): switch off the schedule, which also stops the emails (`launchctl unload ~/Library/LaunchAgents/nmleg.plist`), post a final master list
      page, back up `var/nmleg.sqlite`, and note in `docs/HANDOFF.md` what to change before 2028.
