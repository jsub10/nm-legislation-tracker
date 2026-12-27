# Guide for the Mac's owner

You keep the tracker running on its Mac. Land of Action's owner has her own guide, `docs/LAND-OF-ACTION-OWNER.md`.

Type every command in Terminal, from the project folder:

    cd ~/Documents/Active-Repos/Claude-Projects/New-Mexico-Legislation-Tracker/nm-legislation-tracker

## Before January 4, 2027

Do these in order.

1. [ ] **Check the tools and tests.** The first two print a path; the tests end with "passed".

       command -v mdb-export pdftotext
       python3 --version                 # 3.10 or later
       python3 -m pytest -q

2. [ ] **Check the email addresses.** In `mail.json`, `to` must be Land of Action's owner. In `alerts.json`, `to` must be you. Check
       that the test alert of December 27 reached you; `python3 -m nmleg alert` sends another.
3. [ ] **Send Land of Action's owner her guide**, `docs/LAND-OF-ACTION-OWNER.md`.
4. [ ] **Keep the Mac awake.** It is a MacBook Air: keep it plugged in, lid open, online and logged in. A locked screen is fine;
       a closed lid is not. The clock must be on Mountain time.

       sudo pmset -c sleep 0             # never sleep while plugged in; the screen may still turn off
       pmset -g custom                   # check: "sleep 0" under AC Power

   This lasts through restarts, but log in again after one. `caffeinate -is` in a Terminal window also works, but only until that
   window closes or the Mac restarts. To undo the setting: `sudo pmset -c sleep 1`.

5. [ ] **Check every source.**

       python3 -m nmleg doctor

   No line should start with `failed`. `not posted` is normal before hearings are scheduled.
6. [ ] **Put the bill list in place** when Land of Action's owner sends it: save it as `master-list.csv` in the project folder,
       replacing the empty one, as CSV UTF-8. Do not change her words. No list yet is fine: updates run and write nothing.
7. [ ] **Switch on the schedule on January 3, after 7:00 PM.** The first update is then January 4 at 6:00 AM.

       sed -e "s|PROJECT|$PWD|g" -e "s|PYTHON|$(command -v python3)|g" ops/nmleg.plist > ~/Library/LaunchAgents/nmleg.plist
       launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/nmleg.plist

8. [ ] **Try it once, the way the schedule runs it.** This is a real update.

       launchctl kickstart gui/$(id -u)/nmleg
       tail -30 var/update.log           # after a minute or two; the last line should start: alert  no check-in

   Once healthchecks.io is set up, that line says `checked in`. If anything says `failed`, give Claude Code the end of the log.

## From January 4

**Each day**
- [ ] Look at the end of the log: `tail -30 var/update.log`. The time after "Next update" should still be to come. If it
      has passed, updates are not running: see "When something fails". This matters because nobody is told when an update never
      runs, until healthchecks.io is set up (set aside for now; see "Failure alerts").
- [ ] If an alert arrives, see "When something fails".

**When Land of Action's owner sends a new list**
- [ ] Save it over `master-list.csv`. The next update uses it. To use it at once: `python3 -m nmleg update --ghost --mail --alert`
- [ ] Look at `var/out/editors-to-do.md`. It names any row that was left out, such as one with a bad bill number.

**The first few days with bills**
- [ ] Leave `mode` at `draft` in `ghost.json`. She checks and publishes each bulletin.
- [ ] When she says she is content, change `mode` to `send`. From then on bulletins go to subscribers with no check first.

**During prefiling, January 4-15**
- [ ] Run once, to find news from before the first update: `python3 -m nmleg news --since 2027-01-01`
- [ ] Refresh the legislators. New House members were still missing on December 22. Download github.com/openstates/people, then
      run `python3 tools/build_reference.py PATH_TO_IT` and `doctor`. "Districts without a current legislator" should say none.

**After opening day, January 19**
- [ ] In `data/site.json`, confirm the Speaker, President pro tempore and floor leaders (`leaders`, `"2027"`).
- [ ] From the first schedules, check which committees make speakers sign up ahead, and how many hours (`signup_hours`).
- [ ] Run `doctor`. It should read 22 of 22 committees.

**Each week**
- [ ] Run `python3 -m nmleg doctor`.
- [ ] Back up the tracker's memory and the list: `cp var/nmleg.sqlite master-list.csv SOME-OTHER-DISK/`
- [ ] In `var/update.log`, open the schedule PDF for any line starting `!` and check that its bills were read.

**After April 9**, the governor's last day: switch the schedule off, and pause the check at healthchecks.io.

## Failure alerts

There are two. Only the first is on; the second was set aside on December 27, 2026. Settings are in `alerts.json`.

| Alert | Comes from | Tells you |
|---|---|---|
| Email with the reason | the tracker | an update crashed, a source could not be read, or Ghost or the email failed |
| Email with no detail | healthchecks.io | the same, and also that an update never ran: Mac asleep, off, offline, or the tracker could not start |

To set up the second one, when wanted, do this once. It is told only "worked" or "failed", never bills or addresses.

1. Make a free account at healthchecks.io, with the email address where you want alerts.
2. Add a check. For its schedule choose **OnCalendar**, and enter three lines:

       *-*-* 06:00 America/Denver
       *-*-* 11:30 America/Denver
       *-*-* 19:00 America/Denver

   Check that the times it previews are right. Set the grace time to 1 hour, so a slow update raises no alarm.
3. Copy its ping address (`https://hc-ping.com/...`) into `check_in` in `alerts.json`. Keep the address private.
4. Test it: `python3 -m nmleg alert`. An email arrives, and the last line says `checked in`.
5. If you do this before the schedule is on, pause the check. It starts again by itself at the next check-in.

## When something fails

Read the end of the log first: `tail -60 var/update.log`

| What you see | What to do |
|---|---|
| "Next update" in the log has passed, or healthchecks.io says a check-in never came | Wake the Mac, log in, check the internet, then run `launchctl kickstart gui/$(id -u)/nmleg`. If it finds no such service, do step 7 again |
| `failed` beside the bill database or a schedule | The Legislature's site did not answer. Wait for the next update. If it fails again, tell Land of Action's owner to check the site by hand |
| `mail  failed: the mail server refused...` | Make a new Gmail app password and save it (see "Passwords and keys"), then `python3 -m nmleg mail` |
| `ghost  failed` or `not confirmed` | Look at the post in Ghost before doing anything else. If it did not go: `python3 -m nmleg ghost` |
| `ghost page  failed` | The message says what is wrong with the page. Fix it in Ghost; the next update tries again |
| `the update crashed` | Give Claude Code the end of the log |

`failed` never means "no hearing" or "no news". It means the tracker could not find out.

## Commands

| Command | What it does | Sends anything? |
|---|---|---|
| `python3 -m nmleg doctor` | checks every official source | no |
| `python3 -m nmleg update` | one update; writes `var/out/` | no |
| `python3 -m nmleg update --ghost --mail --alert` | what the schedule runs | yes |
| `python3 -m nmleg bulletin` | rewrites the output after the list changes, with no download | no |
| `python3 -m nmleg news` | checks the three news outlets | no |
| `python3 -m nmleg news --since 2027-01-01` | the same, reading back to a date | no |
| `python3 -m nmleg mail` | emails the newest bulletin to Land of Action's owner | yes, to her |
| `python3 -m nmleg ghost` | puts the newest bulletin into Ghost, as `mode` says | in `send` mode, **to subscribers** |
| `python3 -m nmleg ghost --draft` | the same, only a draft this time | no |
| `python3 -m nmleg ghost --send` | the same, sent this time | **to subscribers** |
| `python3 -m nmleg ghost --schedule 06:00` | sends at the next 6:00 AM | **to subscribers** |
| `python3 -m nmleg ghost --bulletin FILE` | uses that bulletin instead of the newest; combines with the options above | as `mode` says |
| `python3 -m nmleg ghost --check` | asks Ghost what became of newsletters not yet confirmed | no |
| `python3 -m nmleg ghost --resend` | sends again after the first post was deleted in Ghost. Subscribers may get it twice | in `send` mode, **to subscribers** |
| `python3 -m nmleg alert` | a test alert and a check-in | yes, to you |

`--ghost`, `--mail` and `--alert` can be used with `update` singly. `update --ghost` also changes the master list page. Two options go
before the command: `--home FOLDER` keeps experiments away from the real state, and `--at 2027-02-08T19:00` pretends it is that time.
`bulletin` and `news` take `--list FILE` for another bill list. For replaying old sessions, see `README.md`.

**The schedule**

    launchctl print gui/$(id -u)/nmleg | grep -E "state|last exit"     # is it on, and did the last update work (0 = yes)
    launchctl kickstart gui/$(id -u)/nmleg                              # run it now
    launchctl bootout gui/$(id -u)/nmleg                                # stop it until the next login
    rm ~/Library/LaunchAgents/nmleg.plist                               # and this, to stop it for good

After changing `ops/nmleg.plist`, or moving the project or Python: `bootout`, then step 7 again.

## Inputs the tracker needs

| Input | From | Needed for |
|---|---|---|
| `master-list.csv` | Land of Action's owner; columns are in her guide | any bulletin or page. Only `bill` and `recommendation` are required in a row |
| `mail.json` and its password | you | the email to her, and alerts to you |
| `ghost.json` and its key | you | the bulletin and the page in Ghost |
| `alerts.json` | you | failure alerts |
| `data/site.json`, `data/legislators.json` | in the project | whom to call, deadlines |

Bills, hearings, committee members and news are read live. You do not supply them.

## Where each setting is

Changes take effect at the next update, with no restart, except the update times.

| Setting | File | Now |
|---|---|---|
| Who gets the bulletin email | `mail.json`, `to` | |
| Sending account and server | `mail.json`, `from`, `host`, `port` | Gmail |
| Who gets failure alerts | `alerts.json`, `to` | you |
| Missed-update check | `alerts.json`, `check_in` | empty until you set it up |
| Draft for checking, or send by itself | `ghost.json`, `mode`: `draft` or `send` | `draft` |
| Which newsletter | `ghost.json`, `newsletter` and `newsletter_name` | Action items - NM Legislative Session 2027 |
| Which subscribers | `ghost.json`, `segment`: `all`, `status:free`, `status:-free` or a label | `all` |
| Name shown as author | `ghost.json`, `author` | `land` |
| Update the master list page | `ghost.json`, `master_page`: `true` or `false` | `true` |
| Ghost site and API version | `ghost.json`, `site`, `version` | |
| The master list page's address | `data/site.json`, `master_list_url` | `/state-legislation/` |
| When a bill counts as stalled | `data/site.json`, `stalled_days`, `stalled_days_late`, `late_session_days` | 7 days; 4 in the last 14 |
| Committee sign-up cutoffs, in hours | `data/site.json`, `signup_hours` | 1 hour: SRC, SJC, STBTC |
| Chamber leaders, by year | `data/site.json`, `leaders` | 2027 to be confirmed January 19 |
| Governor and switchboard phones | `data/site.json`, `governor_phone`, `governor_url`, `switchboard` | |
| Find-your-legislator link | `data/site.json`, `find_legislator_url` | |
| Update times | `ops/nmleg.plist` **and** `RUNS` in `nmleg/times.py`, and the healthchecks.io check | 6:00, 11:30, 19:00 |
| Yellow divider in the email | `LINE` in `nmleg/ghost.py` | `#f9c430` |
| Colours on the master list page | in Ghost, the page's Code injection; a copy is in `ops/master-page-style.html` | |

Session dates are computed. Templates for the three private files are in `ops/`. They stay on this Mac and out of git.

### Passwords and keys

These are in the Mac's Keychain, never in a file. Each command asks for the secret. `-U` replaces an old one.

    security add-generic-password -U -s new-mexico-legislative-tracker-mail  -a SENDING-ACCOUNT@gmail.com -w
    security add-generic-password -U -s new-mexico-legislative-tracker-ghost -a https://land-of-action.ghost.io -w

The first is a Gmail app password (Google Account, Security, App passwords). The second is the Admin API key (Ghost, Settings,
Integrations).

## What the tracker writes

| File | What it is |
|---|---|
| `var/out/bulletin-DATE-TIME.md` | each bulletin |
| `var/out/master-list.md` | the master list page |
| `var/out/editors-to-do.md` | what is missing or wrong in the list |
| `var/update.log` | what each scheduled update said |
| `var/nmleg.sqlite` | the tracker's memory. Back it up |
