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
| `var/out/bulletin-YYYY-MM-DD-HHMM.md` | Editor, by email; the editor forwards it to the website operator | Markdown. Only bills needing action. The first line is the post title; the rest goes into a Ghost Markdown card |
| `var/out/master-list.md` | Editor, by email; the editor forwards it to the website operator | Markdown, every bill on the list |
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
| | Approval, by forwarding the bulletin and master list page to the website operator; or corrections, by replying |

## Website operator (Ghost, landofaction.org)

### Inputs

| Input | From | Form |
|---|---|---|
| Bulletin | Editor, forwarded once approved | Markdown file attached to the email; title from the first line, the rest into a Markdown card |
| `master-list.md` | Editor, forwarded with the bulletin | Markdown file attached to the email |
| The editor's approval | Editor | The forward is the approval |

### Outputs

| Output | Where |
|---|---|
| A published bulletin post, headed like `February 6, 2027. Two Bills Need Action` | landofaction.org |
| The master list page, replaced with each bulletin | landofaction.org, at `master_list_url` |

## Handoffs not settled yet

These are also the open questions in `docs/HANDOFF.md`:

1. Settled December 24, 2026: each scheduled update emails the files to the editor only, and the editor forwards approved ones to
   the website operator. Ghost drafts may replace the forward later, and wait for the project owner's go-ahead.
2. Who approves each bulletin, and by what time of day. Their address goes in `mail.json`.
3. Where the master list lives. A Google Sheet was suggested; the tracker reads a CSV, so someone exports it.
4. The master list page's real address. It is a placeholder in `site.json`.
