# Architecture review

Started December 24, 2026. Read `docs/INPUTS-OUTPUTS.md` first: it lists each role's inputs and outputs and the open handoffs.
Record decisions here as they are made, and move settled ones to "Decisions and why" in `docs/HANDOFF.md`.

## How it fits together

    Legislature (database, schedules, committee pages)  ─┐                            ┌─► Ghost newsletter (email only) ──► subscribers
    News outlets (3)                                     ├─► tracker on the Mac ───────┤     draft mode: editor publishes = approval
    Editors' list (master-list.csv)  ────────────────────┘   launchd, 3×/day           │     send mode: sent, editor corrects in Ghost
                                                              state: var/nmleg.sqlite   ├─► master list page in Ghost (content replaced)
                                                                                        └─► email ──► editor

    As first drawn on December 24, before the newsletter: email ──► editor (approves) ──► forward ──► website operator (pastes) ──► Ghost

Inside the tracker, an update goes from download to stored state, then the decisions about each bill, then the files, then the email.

## Points to examine

Where each stands on December 25: **1 and 5 settled** (bulletins go out as Ghost newsletters the tracker makes itself, and the
master list page updates itself; see "Decided and found"). **2 set aside** (assumed: the Mac always has the current list). **3, 4
and 6 open.** Suggested next: 4, then 3, as a missed or crashed update now means a missing newsletter for every subscriber.

1. **Time from update to published post.** The 6:00 AM update exists for the 8:00 AM sign-up cutoff. In those two hours the editor
   reads and forwards the email, and the website operator pastes and publishes: two people, three times a day, for 60 days. A
   bulletin posted late tells people to sign up after the deadline. Linked to open handoff 2 (who approves, by when).
2. **The master list's round trip.** The editors would keep it in a Google Sheet; someone exports a CSV onto the Mac. Nothing warns
   when that copy is out of date. Open handoff 3.
3. **One Mac does everything.** If it sleeps, loses its network or is off, updates run late or not at all. Its `var/nmleg.sqlite` is
   the tracker's only memory.
4. **Silent failures.** Settled December 27, 2026: failure alerts, `docs/MAC-OWNER.md`. Before that: a crashed update sends nothing. The only signal is an email that does not arrive.
5. **The website side.** Every bulletin is a new post, and the master list page is replaced by hand each time. Unknown whether Land
   of Action also sends bulletins as Ghost newsletters, which limits the format (links within a page already failed in Ghost and in
   email). Open handoff 4 (the master list page's address).
6. **Inside the code.** Modules have clear jobs (`status.py` decisions, `bulletin.py` wording, `fetch.py` network). No known problem;
   worth a proper review.

## Decided and found, December 25

- **Bulletins go out as Ghost newsletters, email only.** They are not published on the site. They go to Land of Action's subscribers.
- **When the Legislature posts schedules.** From the creation times of the 51 schedule PDFs of 2026 (`pdftest/`): 24 by 6 PM the day
  before, 11 between 6 and 7 PM, 13 between 7 and 11 PM (latest 10:59 PM), and 3 revised on the morning of the hearing (8:37 to 9:32
  AM). Late posting grew in the last week. One copy per day was kept, so other revisions may have been missed; 2026 was a 30-day session.
- **Decided: one newsletter a day, early morning, with a second at 11:30 AM only if something a reader must act on changed.** Built the same day. The
  morning is the first time the whole day is known, and it is before the 8:00 AM sign-up cutoffs.
- **Ghost's Admin API can do it.** Email-only posts (`email_only` with `?newsletter=`), scheduled sends that Ghost carries out on its
  own server, a recipient filter (`email_segment`). Content only as Lexical or HTML, so the bulletin goes in one Markdown card.
- **Built and tested offline:** `nmleg ghost`, with a `draft` mode (finish and send in Ghost) and a `send` mode, switchable for one
  run, and a guard against sending a bulletin twice. See "Ghost newsletter" in `README.md`.
- **Land of Action's Ghost, from its public pages:** Ghost 6.84 on Ghost(Pro) (`land-of-action.ghost.io`; `www.landofaction.org`
  redirects API calls there), theme Thred. Two newsletters: "Land of Action" (`default-newsletter`) and "Action items - NM Legislative
  Session 2027" (`action-items-nm-legislative-session-2027`, made December 23, 2026, new members subscribed on sign-up). Tiers: free,
  and paid at $5 a month. Newsletters use Ghost's own email layout and that newsletter's design settings, not the theme.
- **Fixed:** the tracker no longer follows redirects and checks that Ghost answered with the new draft. A redirected request could
  have come back as a list of old posts, and send mode would have emailed one of them to every subscriber.
- **Live tests on a Ghost running on the Mac (6.85):** the tracker's Markdown card is identical to what Ghost's editor saves; draft
  mode makes one draft, not two; Ghost's Publish screen ignores email-only on a draft, so the status line says to choose Email only.
  An email-only send to the local newsletter (no email service) first came back "sent to 2 subscribers": Ghost answers before
  sending, and the email failed a second later. Fixed: the tracker now waits for Ghost's outcome and reported the failure.
- **Scheduled send, live test (December 25, 2:52 PM for 2:55 PM).** Ghost stored it correctly (scheduled, email-only, the right
  newsletter). At 2:55:04 its scheduler fired and the publish crashed ("The server has encountered an error", most likely the
  missing email service). The post stayed "scheduled", with no error on it: a missed 6:00 AM newsletter would look like one still
  waiting. Fixed: a newsletter still scheduled 5 minutes after its time counts as failed, and `nmleg ghost --check`, which every
  update now runs first, asks Ghost about every newsletter still scheduled or not confirmed and reports each failure once, in the
  log and the editor's email. Checked live: it reported the post, which had by then been deleted in Ghost.
- **Deleted posts could be sent twice.** The same test showed that a bulletin whose post was deleted in Ghost was made and sent again.
  After a real send that would reach every subscriber twice. Fixed: a new post is made only if the old one never went past a draft;
  otherwise only `--resend` sends it again.
- **Label filter, live test.** With `"segment": "label:tracker-test"` and one of two subscribers labelled, Ghost counted 1 recipient,
  not 2. With a mistyped label it counted 0, called the email done, and the tracker said "sent". Fixed: a send that reaches nobody
  counts as failed. Plan for a real send on Land of Action's site: draft and Ghost's "Send test email" first; then a hidden test
  newsletter plus the label, so only the labelled member gets it; then delete the test newsletter.
- **Master list page, automatic (decided and built the same day).** After each update the tracker replaces the content of the
  existing page at `master_list_url`, never creating one. Live test: replaced, then "unchanged" on the same data, then replaced by
  the evening run; the public page showed the new text. The website operator only creates the page once.
- **Not testable on a local Ghost:** a send that succeeds, since it has no email service. That needs Land of Action's Ghost(Pro), or a
  Mailgun test account on the local Ghost.
- **Approval decided:** `mode` in `ghost.json` sets it. In `draft` mode the editor publishing the draft in Ghost is the approval; in
  `send` mode nothing is approved first, and the editor corrects in Ghost: editing a sent post updated its "View in browser" copy
  (live test), though emails already delivered cannot change. Assumed: the Mac always has the current `master-list.csv`.

Next: test on Land of Action's own Ghost (plan in `docs/HANDOFF.md`, step 2), and continue the review with point 4.

Test setup on this Mac: Ghost 6.85 in `~/ghost-test`, at http://localhost:2368 (run `source ~/.nvm/nvm.sh` first, then `ghost
start` or `ghost stop` there). It has the "Action items - NM Legislative Session 2027" newsletter, two members (one labelled
`tracker-test`), a published `legislation` page, and the Admin API key in the Keychain for `http://localhost:2368`. `ghost.json`
points at it. `master-list.csv` is empty, so replays need `sample/example-master-list.csv`; use a temporary `--home`.

## Still open from December 24

- Confirm the latest test email (compact bulletin, no table links) reads well, and have the website operator do the checklist's
  practice step: paste `sample/2026-replay/bulletin-2026-02-06.md` into a Ghost Markdown card and preview at desktop and phone width.
- `sample/mock-2026/master-list.csv`, a synthetic 15-bill list, is git-ignored by the `master-list.csv` rule. Undecided whether to
  rename and commit it.
