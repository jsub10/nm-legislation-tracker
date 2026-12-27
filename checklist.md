# Checklist for the 2027 session

Two people share the work:

- **Claude operator**: runs the tracker on its Mac, with Claude Code, and keeps it healthy.
- **Website operator**: creates the master list page once and looks after the site. The tracker replaces the page's content after
  each update, and bulletins go out as Ghost newsletters, not posts.

One person, Land of Action's owner, is in charge of all its content (December 27, 2026). She is the editor and the website operator
below.

Key dates for 2027:

| Date | What happens |
|---|---|
| January 4-15 | Bills can be prefiled; the three daily updates start January 4 |
| January 19 | Session opens (noon); opening-day votes for Speaker and President pro tempore |
| March 17 | From here, bills reaching the governor have until April 9 |
| March 20 | Session ends (noon) |
| April 9 | Governor's last day to sign or veto |

Nothing is posted on the website automatically. Each morning, and at midday when something changed, the bulletin goes into Ghost as
an email-only newsletter. With `mode` `draft` in `ghost.json` the editor approves it by publishing the draft in Ghost; with `send`
the tracker sends it and the editor corrects in Ghost if needed (README, "Ghost newsletter"). After each scheduled update the tracker
replaces the content of the master list page on the site, and emails the bulletin, the master list page and the editors' to-do list
to the editor, and to no one else.

## Before the session

### Decisions to get from Land of Action (both)

- [x] Draft or send mode: draft for the first few days, then `send`. The owner is the editor.
- [ ] Confirm the address in `mail.json` is the owner's.
- [x] Where the master list lives: `master-list.csv` in the project folder on the tracker's Mac. Until it has a bill, nothing goes to
      Ghost or by email.
- [x] The master list page's real address on landofaction.org: `/state-legislation/`.
- [x] A supported bill counts as stalled after 7 days without a hearing (4 in the last two weeks), for now.

### Claude operator

By early January:

- [ ] Silent failures: agree how someone finds out when an update did not run, crashed or could not send its email, and build it
      before the schedule is switched on (`docs/HANDOFF.md`, step 2).
- [ ] `git pull` on the tracker's Mac. Check that `brew list mdbtools poppler` shows both, and that `python3 -m pytest -q` passes.
- [x] Put the master list page's address in `master_list_url` in `data/site.json`.
- [ ] Later, if wanted: check the stalled limit. 2027 is a 60-day session, like 2025; the current 7 days came from 2026's 30 days. Follow step 1 of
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
- [ ] For January 4, switch on the three daily updates (6:00 AM, 11:30 AM, 7:00 PM): follow the instructions at the top of `ops/nmleg.plist`. Set the
      Mac never to sleep while plugged in, or updates and emails run late, when it wakes. Each update emails the editor.
- [ ] After the owner has checked and published bulletins for a few days and is content, set `mode` to `send` in `ghost.json`.
- [ ] Back up `var/nmleg.sqlite` (the tracker's memory between runs).

After opening day (January 19-20):

- [ ] Confirm the Speaker, President pro tempore and floor leaders, and update `leaders` → `"2027"` in `data/site.json`.
- [ ] Run `doctor` again: committee members change when assignments are announced. It should still read 22 of 22.
- [ ] Look at the first schedules (`var/cache/*Sched*.pdf`). Check which committees make speakers sign up ahead and how many hours
      before. Senate Rules, Judiciary and Tax used 1 hour in 2026. Update `signup_hours` in `data/site.json` to match.

### Website operator

- [ ] Create the master list page on landofaction.org at the agreed address, with any title. Publish it once the first real list
      on it has been checked; from then on every update changes it live. Its address goes in
      `master_list_url` in `data/site.json`. The tracker replaces its own block after each update: edits inside it do
      not last. A feature image, and text, images or buttons above or below the block, stay. Do not change the page's address.
- [ ] Practise once with `sample/2026-replay/bulletin-2026-02-06.md`: paste everything below its first line into a Ghost Markdown
      card and preview at desktop and phone width. Check that the table near the top shows as a table. Do not publish the sample:
      its positions are invented.
- [ ] Agree with the editor how the master list page reaches you: she forwards the tracker's email.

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

### Editor, each newsletter

- [ ] Read the tracker's email. Its subject says what happened: `To approve in Ghost`, `Sent to subscribers`, `No newsletter`
      (nothing to do but forward the master list page) or `Newsletter problem` (check Ghost).
- [ ] Draft mode: open the draft from the link, check the heading's date and count and one hearing against the Legislature's
      schedule, then choose Publish, then the newsletter **Action items - NM Legislative Session 2027**
      (Ghost may start on the main one), then **Email only**. On the last screen, check the newsletter's name and that
      the recipients are all its subscribers, paid as well as free, before sending. "Publish and email" would also put it on the website. Morning and midday
      newsletters catch sign-up cutoffs (8:00 AM and 12:30 PM for 1-hour committees): approve them promptly.
- [ ] Send mode: if something is wrong, correct the post in Ghost (that fixes the "View in browser" copy), and for anything that
      matters send a short correction from Ghost, as Email only, to the same newsletter.
- [ ] The master list page updates itself. Only if the email says it could not be updated, forward it to the website operator,
      who pastes everything below its first line into the page's Markdown card.

## Late session and after (March 17 to April 9)

- [ ] Claude operator: keep the updates running until April 9. Bills on the governor's desk still need calls.
- [ ] After April 9 (both): switch off the schedule, which also stops the emails (`launchctl unload ~/Library/LaunchAgents/nmleg.plist`), check the final master list
      page, back up `var/nmleg.sqlite`, and note in `docs/HANDOFF.md` what to change before 2028.
