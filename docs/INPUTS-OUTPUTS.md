# Inputs and outputs, by role

Written December 24, 2026, as the starting point for reviewing the architecture. `checklist.md` says when each step happens.

## Claude operator (runs the tracker on its Mac)

### Inputs

| Input | From | Form | How often |
|---|---|---|---|
| `master-list.csv` | Editors | CSV, one row per bill: bill, recommendation, short title, bill manager, what it does, why, talking points, links, news words | Whenever the editors change it |
| Bill database `LegInfo27.zip` | Legislature, downloaded by the tracker | Zipped Access database | Each update; skipped if unchanged |
| Hearing schedules `hSched…pdf`, `sSched…pdf` | Legislature, downloaded by the tracker | PDF, one per chamber per day, checked 4 days ahead | Each update |
| Committee pages (22) | Legislature, downloaded by the tracker | Web pages | At most once a day |
| News | Source New Mexico, Santa Fe New Mexican, Albuquerque Journal, read by the tracker | Feeds and sitemaps; some story pages, never the Journal's | Each update |
| `data/legislators.json` | Open States, via `tools/build_reference.py` | JSON | After elections and vacancies |
| `data/site.json` | Edited by hand, from Land of Action's decisions | JSON: page address, phone numbers, stalled limits, sign-up cutoffs, leaders | A few times a year |
| The clock | `ops/nmleg.plist`, or a person running a command | Updates at 6:00 AM, 11:30 AM and 7:00 PM Mountain, each followed by the Ghost newsletter and the email | Three times a day |
| `mail.json` and the Keychain entry `new-mexico-legislative-tracker-mail` | Claude operator, once | JSON: the editor's address and the sending account; the app password in the Keychain | When the editor changes |

### Outputs

| Output | Goes to | Form |
|---|---|---|
| `var/out/bulletin-YYYY-MM-DD-HHMM.md` | Subscribers, as an email-only Ghost newsletter (each morning; at midday if something changed); the editor, by email | Markdown. Only bills needing action. The first line is the newsletter's title and subject; the rest goes into a Ghost Markdown card |
| `var/out/master-list.md` | The master list page in Ghost, replaced after each update; the editor, by email | Markdown, every bill on the list |
| `var/out/editors-to-do.md` | Editors, by email | Markdown list: missing descriptions, reasons and talking points; wrong bill numbers; changed bill text; possible news stories |
| Email `Draft for review: <heading>` | Editor only, after each scheduled update | The three files above attached; the text names any source that could not be read |
| Update summary in `var/update.log` | Claude operator | Text: bills, hearings, changes, failed sources, `!` schedule warnings |
| `doctor` report | Claude operator | Text: the state of each source and committee, and empty districts |
| `var/nmleg.sqlite` | Stays on the Mac; back it up | The tracker's memory between runs |
| `var/cache/` | Stays on the Mac | Downloads; can be deleted |

## Editors (between the two operators)

| Inputs | Outputs |
|---|---|
| The draft email: `editors-to-do.md`, the bulletin, the master list page | An updated `master-list.csv` |
| | Approval, in draft mode, by publishing the newsletter draft in Ghost as Email only; in send mode, corrections in Ghost |
| | The master list page, forwarded to the website operator only if the tracker could not update it |

## Website operator (Ghost, landofaction.org)

### Inputs

| Input | From | Form |
|---|---|---|
| `master-list.md` | Editor, forwarded only if the tracker could not update the page | Markdown file attached to the email; everything below the first line into a Markdown card |

Since December 25, 2026, bulletins go out as Ghost newsletters and the tracker replaces the master list page's content itself.

### Outputs

| Output | Where |
|---|---|
| The master list page, created once and published; the tracker replaces its own block and leaves the rest | landofaction.org, at `master_list_url` |

## Handoffs not settled yet

These are also the open questions in `docs/HANDOFF.md`:

1. Settled December 24, 2026: each scheduled update emails the files to the editor only. Settled December 25: bulletins go out as
   Ghost newsletters, and the tracker replaces the master list page's content in Ghost after each update.
2. Settled December 25, 2026: approval depends on `mode` in `ghost.json`. In `draft` mode the editor publishing the draft in Ghost
   is the approval; in `send` mode nothing is approved first and the editor corrects in Ghost. Settled
   December 27: `draft` for the first few days, then `send`. The owner of Land of Action is both editor and website operator.
3. Settled December 27, 2026: the master list is `master-list.csv` in the project folder on the tracker's Mac. While it has no bills,
   nothing is written, and nothing goes to Ghost or by email.
4. Settled December 27, 2026: the master list page's address is `https://www.landofaction.org/state-legislation/`, in `site.json`.
