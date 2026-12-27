# New Mexico legislation tracker for Land of Action

Follows the bills on Land of Action's master list through the New Mexico Legislature. Writes a bulletin of bills that need action
and a master list page, up to three times a day, as Markdown for landofaction.org (a Ghost site). Editors review everything.

Read before changing behavior:
- `docs/HANDOFF.md`: current status, decisions already made and why, what is next, known gaps
- `docs/DATA-SOURCES.md`: official file formats, codes and traps
- `docs/INPUTS-OUTPUTS.md`: inputs and outputs for each operator and the editors, and the handoffs not yet settled
- `Heidi's guidance.md`: the client's specification (local only, not in git). Later decisions in HANDOFF.md override it where they differ
- `README.md`: how to run and use the tracker
- `docs/MAC-OWNER.md` and `docs/LAND-OF-ACTION-OWNER.md`: what each person does before and from January 4, 2027, with every command and
  setting; keep them in step with changes. `checklist.md` has the key dates

## Commands

    python3 -m pytest -q                          # no network; NMLEG_ACCDB=var/cache/LegInfo26.accdb adds the database check
    python3 -m nmleg doctor                       # check every official source (live)
    python3 -m nmleg update                       # one update; writes var/out/ (live)
    python3 -m nmleg news                         # check the three news outlets only (live)
    python3 -m nmleg bulletin                     # rewrite the output from the last update
    python3 -m nmleg alert                        # test alert to the Mac's owner and a check-in (live; needs alerts.json)
    python3 -m nmleg mail                         # email the newest bulletin to the editor (live; needs mail.json)
    python3 tools/replay_2026.py var/cache/LegInfo26.accdb pdftest sample/2026-replay    # rebuild the examples

Use `--home /tmp/something` for experiments, so the real state in `var/` is untouched; copy `var/cache/committee-*.html` into its `cache/`
folder first, or bulletins list no committee members. The replay tool reads committee pages from `var/cache/`: run `doctor` first. `--at 2026-02-08T19:00` sets the clock.
Needs `mdbtools` and `poppler` (Homebrew) and, for tests, `pytest`.

## Rules the client has set

- The bulletin lists only bills that need action, stalled ones included. All others appear only on the master list page, as
  "No Action Needed as of <Date>". Signed and dead bills appear only there too.
- Heading format: `February 6, 2026. Two Bills Need Action`. Year included, count spelled out.
- Every bill in the bulletin has the same fields in the same order. An empty field says so; it is never dropped.
- Whom to call goes inside each bill's entry. Sponsors are listed in the entry too, not behind a link.
- Show a bill's progress as a named path with the current stage marked. Never "Step 1 of 5".
- "In the news" always has a line for the Santa Fe New Mexican, Source New Mexico and the Albuquerque Journal.
- No tracking by where people live. An earlier district digest was removed on December 24, 2026; git history has it.

## Rules that protect trust

- Facts come from the Legislature. Positions, reasons and talking points come only from `master-list.csv`. Never write or infer them,
  except in `sample/`, where they are labelled as assumptions.
- `master-list.csv` belongs to the editors. Do not overwrite it. It is kept out of git on purpose; do not add it back.
- The only thing changed on the website automatically is the tracker's own block on the existing master list page, replaced after each
  update; blocks the editors add around it are never touched (`update --ghost`, decided December 25 and 27, 2026; switch off with `"master_page": false`). Nothing is ever created there, and no post
  is published on the site. The email goes to the editor after each scheduled update (`update --mail`, decided December 24, 2026),
  to the editor only. `mail.json` holds the addresses and stays out of git; the password stays in the Keychain.
- Ghost newsletter (`nmleg ghost`, started December 25, 2026, being tested): email-only, never on the site. `mode` in `ghost.json`
  is `draft` (someone finishes and sends it in Ghost) or `send`. A bulletin must never be sent twice: ask Ghost before any send. One
  each morning, a second at midday only if something readers must act on changed, none in the evening (decided December 25, 2026;
  the rule is `status.newsletter_due`). Approval follows `mode`: in `draft` the editor publishing in Ghost is the approval; in
  `send` nothing is approved first and she corrects in Ghost. The Admin API key stays in the Keychain; `ghost.json` stays out of
  git.
- A failed download is reported. It must never look like "no hearing", "cancelled" or "no news".
- Respect the outlets' rules in `docs/DATA-SOURCES.md`. For the Albuquerque Journal, read only its sitemaps: no search, no story pages.
- Do not copy code from akkana/billtracker or openstates-scrapers. Both are GPL and were consulted only for file formats.

## Code style

- Modular and functional: plain functions and dicts, no classes (the one exception is the HTML parser in `news.py`).
- Standard library only at run time. Ask before adding a dependency.
- Keep network access in `fetch.py`, email and Ghost included, and pass fetchers and senders in as arguments so tests stay offline.
- Decisions go in `status.py` (pure), wording in `bulletin.py`, wiring in `engine.py`. `__main__.py` only parses and prints.
- Reader-facing text: plain English, short sentences, no jargon.
- Output is Markdown (decided December 24, 2026). Text from the Legislature or the master list goes through `bulletin.E`, and link
  addresses through `bulletin.U`, so it can never become a link, heading, list or emphasis. No HTML (two exceptions, both fixed and added when the newsletter is built: the divider `ghost.LINE` and `ghost.WEB_STYLE`), and no links within a page: Ghost drops anchors and email programs ignore them.
- Add a test with each behavior change. After changing output, rebuild `sample/2026-replay` and read the February 6 bulletin, raw and
  rendered (in a Ghost Markdown card, or GitHub's preview), including at phone width.
