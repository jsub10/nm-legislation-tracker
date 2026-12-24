# Data sources, formats and traps

## Bill database (nmlegis.gov)

`https://www.nmlegis.gov/Sessions/{YY}%20Regular/other/` lists `LegInfo{YY}.zip`, a Microsoft Access file, read with `mdb-export`.
During a session the file name can carry a timestamp; `fetch.leginfo` picks the newest by date.

- `Legislation`: one row per bill. `LocationCode` says where it is now; `ActionText` is the running history; numbers in brackets are
  legislative days, not dates, and are counted separately in each chamber.
- `UATactions`: every action with a real date. Present in the finished 2026 file, absent from the mid-session 2024 copy checked. Use it
  for analysis; do not rely on it for daily updates.
- `ScheduledDate` stays on a bill after it leaves the committee that set it. `leginfo.remember_schedule` handles this.
- The committee member lists in the file are years out of date. Ignore them.
- After adjournment, unfinished bills change to `API`, so the final file does not show where a bill stopped. Its last committee is in
  `ActionText`.

| Location code | Meaning |
|---|---|
| `HPREF`, `SPREF`, `HINT`, `SINT` | filed or received, not yet assigned |
| `SCC` | Senate Committees' Committee: routes bills, does not judge them |
| `HRC` | House Rules; `not prntd-HRC` marks bills held back in 30-day sessions |
| other `H...` and `S...` codes | in that committee; names and members from the committee pages (below) |
| `xCAL`, `xCAT`, `xFL` | waiting for a floor vote |
| `xTBL` | tabled |
| `xCNR` | waiting for one chamber to accept the other's changes |
| `PASS` | passed both chambers, with the governor |
| `PCH`, `PVET`, `PKVT`, `API` | law, vetoed, pocket vetoed, died |

`x` is H or S. `position.py` is the only place that interprets these codes.

## Hearing schedules (nmlegis.gov)

`https://www.nmlegis.gov/Agendas/Standing/{h|s}Sched{MMDDYY}.pdf`, read with `pdftotext -layout`. Usually posted a day ahead, and a new
file replaces the old one for the same day. Two-column headers and layout variants are common. The parser placed all 1,203 bill
listings from the 51 schedules of 2026, which are in `pdftest/`; some are also in `tests/fixtures/` as text.

## News outlets

| Outlet | Used | Not used, and why |
|---|---|---|
| Source New Mexico | `sourcenm.com/feed/` (full text) and `/feed/?s="Senate Bill 29"`, once per bill. `/repub/` stories are national and skipped | `/?s=...` pages show a bot check |
| Santa Fe New Mexican | `/tncms/sitemap/news.xml` (about two days), `/tncms/sitemap/editorial.xml?date=YYYY-MM-DD` (archive), and story pages about the Legislature, each opened once | `/search/` answers "too many requests"; `/tncms/search/` is disallowed |
| Albuquerque Journal | `/news?lab_viewport=newssitemap` (about two days) and the newest article sitemap in `/sitemapindex.xml` | Search is disallowed in robots.txt, which also prohibits text mining, caching and derivative databases. Headlines and links only |

Other sources considered: Bing News feeds are limited to personal, non-commercial use, so they cannot be used here. GDELT's free index
allows this use and might find Journal stories by their text, but it timed out when tried on December 22, 2026.

Archive lists have no headlines. Titles are rebuilt from the address, and Journal archive dates are last-changed dates, so those stories
go to editors rather than straight into the bulletin.

Keep requests light: one second between pages, at most 40 story pages per run, and no saved story text.

## Links the output uses

- Bill: `https://legiscan.com/NM/bill/SB40/2026`
- Legislator: `https://www.nmlegis.gov/Members/Legislator?SponCode={code}`
- Fiscal report for a bill: `https://www.nmlegis.gov/Sessions/26%20Regular/firs/SB0040.PDF`

## Session calendar

Sessions open on the third Tuesday of January and run 60 days in odd years, 30 in even ones. The governor then has 20 days to act.
`times.session(year)` computes them; there is no file to update.

## Committee pages

`https://www.nmlegis.gov/Committee/Standing_Committee?CommitteeCode={code}`, one per standing committee, read at most once a day.
House Rules is `HXRC` here but `HRC` in the bill database. `SXCC` (Senate Committees' Committee) is skipped. The tracker reads
elements by id: `lblCommitteeName`, `lblMeetingDate` (for example `Monday, Wednesday & Friday- 1:30 p.m. (Room 309)`, or
`At Call of Chair`), the Zoom link, and the table `gridViewCommitteeMembers`, whose rows are title, name, district, party and role
(Chair, Vice Chair, Ranking Member, Member). A seat can be empty: in December 2026 House Consumer & Public Affairs listed no chair.
The pages carry no rules for the public; those are printed on each schedule.
