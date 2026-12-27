"""python -m nmleg update | bulletin | news | mail | ghost | alert | doctor"""
import argparse
import contextlib
import datetime as dt
import pathlib
import sys
import traceback

from . import alert, committees, engine, ghost, leginfo, mail, masterlist, news, store
from .times import MT, next_run, session, show


def parser():
    p = argparse.ArgumentParser(prog="nmleg", description=__doc__)
    p.add_argument("--home", type=pathlib.Path, default=pathlib.Path("var"), help="where state and output live")
    p.add_argument("--at", help="pretend it is this Mountain time, e.g. 2026-02-08T19:00")
    s = p.add_subparsers(dest="cmd", required=True)
    u = s.add_parser("update", help="run one update")
    u.add_argument("--accdb", help="read a saved bill database instead of downloading")
    u.add_argument("--schedules", nargs="*", help="read saved schedule files (.pdf or .txt, named hSched... or sSched...)")
    u.add_argument("--mail", action="store_true", help="email the new bulletin to the editor (settings in mail.json)")
    u.add_argument("--ghost", action="store_true", help="put the new bulletin into Ghost as a newsletter (settings in ghost.json)")
    u.add_argument("--alert", action="store_true", help="tell the Mac's owner if this update fails, and check in (settings in alerts.json)")
    s.add_parser("alert", help="send a test alert and a check-in now")
    b = s.add_parser("bulletin", help="write the bulletin and master list page from the last update")
    w = s.add_parser("news", help="check the three news outlets now and list what mentions your bills")
    w.add_argument("--since", type=dt.date.fromisoformat, help="also read the outlets' archives from this date, e.g. 2027-01-19")
    s.add_parser("mail", help="email the newest bulletin to the editor now")
    g = s.add_parser("ghost", help="put the newest bulletin into Ghost as an email-only newsletter, as ghost.json's mode says")
    g.add_argument("--bulletin", type=pathlib.Path, help="this bulletin file instead of the newest one")
    how = g.add_mutually_exclusive_group()
    how.add_argument("--draft", action="store_true", help="this time, only make a draft to finish and send in Ghost")
    how.add_argument("--send", action="store_true", help="this time, send it")
    g.add_argument("--schedule", metavar="HH:MM", help="send at this Mountain time instead of now, e.g. 06:00 (the next one to come)")
    g.add_argument("--resend", action="store_true", help="send even though this bulletin's earlier newsletter was deleted from Ghost after a send")
    how.add_argument("--check", action="store_true", help="only ask Ghost what became of newsletters still scheduled or not confirmed")
    for x in (b, w):
        x.add_argument("--list", type=pathlib.Path, help="the master list CSV (default: master-list.csv in the project folder)")
    s.add_parser("doctor", help="check every live source")
    return p


def main():
    args = parser().parse_args()
    now = dt.datetime.fromisoformat(args.at).replace(tzinfo=MT) if args.at else dt.datetime.now(MT)
    cache = args.home / "cache"
    if args.cmd == "doctor":
        return doctor(now, cache)
    if args.cmd == "alert":
        return report(True, "", now, test=True)
    if getattr(args, "alert", False):
        return watched(lambda: run(args, now, cache), now)
    return run(args, now, cache)


def watched(job, now):
    """Run an update; whatever happens, crash included, check in, and email the Mac's owner if it failed. -> exit status"""
    out = alert.Tee(sys.stdout)
    with contextlib.redirect_stdout(out):
        try:
            failed = job() or 0
        except SystemExit as e:                 # how the commands stop with a plain reason
            failed = 1 if e.code else 0
            if isinstance(e.code, str):
                print(e.code)
        except Exception:
            failed = 1
            print(f"failed: the update crashed\n{traceback.format_exc()}")
    return max(int(failed), report(not failed, out.text(), now))


def report(ok, output, now, test=False):
    """Send the alert and the check-in, and say how that went. -> exit status"""
    good, said = engine.report_update(ok, output, now, engine.alert_settings(), engine.mail_settings(), test)
    print(*(f"{'alert':<12} {s}" for s in said), sep="\n")
    return int(not good)


def run(args, now, cache):
    args.home.mkdir(parents=True, exist_ok=True)
    db = store.connect(args.home / "nmleg.sqlite")
    path = getattr(args, "list", None) or engine.master_list()
    if args.cmd == "update":
        return update(db, now, args, path)
    elif args.cmd == "mail":
        return send(db, now, mail.latest(args.home / "out"))
    elif args.cmd == "ghost" and args.check:
        return check(db)[0]
    elif args.cmd == "ghost":
        return newsletter(db, now, args.bulletin or mail.latest(args.home / "out"),
                          "draft" if args.draft else "send" if args.send or args.schedule else None, args.schedule,
                          resend=args.resend, page_url=engine.reference(now.date(), cache)["site"]["master_list_url"])
    elif args.cmd == "news":
        check_news(db, now, path, args.since)
        show_news(db, now, path)
    else:
        publish(db, engine.reference(now.date(), cache), now, args.home, path)


def update(db, now, args, path):
    replay = args.accdb or args.schedules
    try:
        bills, hearings, sources = engine.replay(args.accdb, args.schedules) if replay else engine.collect(now, args.home / "cache")
    except (ValueError, OSError) as e:
        raise SystemExit(f"Cannot read a schedule: {e}")
    ref = engine.reference(now.date(), args.home / "cache")     # after collect, which refreshes the committee pages
    items, events, hearings = engine.update(db, bills, hearings, ref, now, sources)
    print_sources(sources)
    written = None
    if path.exists():
        if not replay:
            check_news(db, now, path)
        written = publish(db, ref, now, args.home, path)
    live = sum(i["position"]["stage"] != "done" for i in items)
    print(f"{live} live bills, {len(hearings)} hearings, {len(events)} changes. Next update {show(next_run(now))}.")
    failed, notes = check(db)                   # earlier newsletters first: a missed scheduled send must not go unnoticed
    failed |= int(bool(alert.unread(sources)))
    if path.exists() and masterlist.read(path) == ({}, []):     # still waiting for the first bill: not a failure
        if args.ghost or args.mail:
            print("Nothing goes to Ghost or by email until the master list has a bill.")
        return failed
    if args.ghost:
        bad, state = daily(db, now, written, ref["site"]["master_list_url"])
        failed |= bad
        notes.append(f"this bulletin: {state}")
        if written:
            page = engine.update_master_page(engine.ghost_settings(), written.parent / "master-list.md", ref["site"]["master_list_url"])
            print(f"{'ghost page':<12} {page}")
            failed |= int(page.startswith("failed"))
            notes.append(f"master list page: {page}")
    if args.mail:
        failed |= send(db, now, written, "\n".join(notes) or None)
    return failed


def check(db):
    """Ask Ghost about newsletters still scheduled or not confirmed. -> (exit status, one line each for the editor's email)"""
    found = engine.check_newsletters(db, engine.ghost_settings())
    for name, state in found:
        print(f"{'ghost check':<12} {name}: {state}")
    return int(any(not s.startswith(("sent", "scheduled")) for _, s in found)), [f"{n}: {s}" for n, s in found]


def daily(db, now, bulletin, page_url=None):
    """The scheduled update's newsletter: one each morning, a second at midday only if something changed, none at night.
    -> (exit status, status line)"""
    if not bulletin:
        state = "not sent: there is no bulletin to send"
    else:
        why, sent = engine.daily_newsletter(db, now, bulletin, engine.ghost_settings(), page_url=page_url)
        state = f"{sent} ({why})" if sent else f"no newsletter this time: {why}"
    print(f"{'ghost':<12} {state}")
    return int(not state.startswith(("sent", "scheduled", "draft", "no newsletter"))), state


def newsletter(db, now, bulletin, mode, clock, report=False, resend=False, page_url=None):
    """Put a bulletin into Ghost and say how it went. -> exit status (1 when it did not go as asked), and the status with report"""
    try:
        when = ghost.at(clock, now) if clock else None
    except ValueError:
        raise SystemExit(f"--schedule takes a time such as 06:00, not {clock!r}")
    state = (engine.send_newsletter(db, bulletin, engine.ghost_settings(), mode, when, resend=resend, page_url=page_url) if bulletin
             else "not sent: there is no bulletin to send")
    print(f"{'ghost':<12} {state}")
    failed = 0 if state.startswith(("sent", "scheduled", "draft")) else 1
    return (failed, state) if report else failed


def send(db, now, bulletin, newsletter=None):
    """Email a bulletin to the editor and say how it went. -> exit status: 1 when nothing was sent"""
    state = (engine.send_draft(db, now, bulletin, engine.mail_settings(), newsletter=newsletter) if bulletin
             else "not sent: there is no bulletin to send")
    print(f"{'mail':<12} {state}")
    return 0 if state.startswith("sent") else 1


def print_sources(sources):
    for s in sources:
        print(f"{s['status']:<12} {s['name']}" + "".join(f"\n    ! {w}" for w in s.get("warnings", [])))


def check_news(db, now, path, since=None):
    entries, _ = masterlist.read(path)
    outlets, listed = engine.check_news(db, now, entries, since)
    for outlet, _ in news.OUTLETS:
        print(f"{'news':<12} {outlet}: {outlets[outlet]}, {listed[outlet]} stories listed")


def show_news(db, now, path):
    entries, _ = masterlist.read(path)
    stories = store.stories(db)
    sure, maybe = news.match(entries, stories, now)
    gaps = any(s != "read" for s in store.load(db, "news_status", {}).values())
    for b in entries:
        print(f"\n{b} {entries[b]['short_title']}")
        for label, group in (("names the bill", sure[b]), ("possible", maybe[b])):
            for s in group[:8]:
                print(f"  {label:<15} {s['date']}  {s['outlet']}: {s['title']}\n{'':<18}{s['url']}")
        if not sure[b] and not maybe[b]:
            print("  nothing found" + (" yet; some outlets could not be fully read" if gaps else ""))
    if not entries:
        print("The master list has no bills yet. Stories that name any bill:")
        for s in sorted((s for s in stories if s["bills"]), key=lambda s: s["date"], reverse=True)[:20]:
            print(f"  {s['date']}  {s['outlet']}: {s['title']} ({', '.join(s['bills'][:6])})")


def publish(db, ref, now, home, path):
    if not path.exists():
        raise SystemExit(f"No master list at {path}")
    entries, problems = masterlist.read(path)
    if not entries:
        return print("The master list has no bills yet, so no bulletin was written." + "".join(f"\n  - {p}" for p in problems))
    heading, paths, todo = engine.publish(db, ref, now, home / "out", entries, problems)
    print(heading, *(f"  {p}" for p in paths), sep="\n")
    print("Editors:\n" + "\n".join(f"  - {t}" for t in todo) if todo else "Editors: nothing outstanding.")
    return paths[0]


def doctor(now, cache):
    """Read every live source once and say plainly what works."""
    bills, pdf_h, sources = engine.collect(now, cache)
    ref = engine.reference(now.date(), cache)
    db_h = leginfo.hearings(bills or {}, now.date(), "database")
    print_sources(sources)
    print(f"bills read: {len(bills or {})}; hearings from schedules: {len(pdf_h)}; from the database: {len(db_h)}")
    missing = [c for c in committees.CODES if c not in ref["committees"]]
    print(f"committees with a member list: {len(ref['committees'])} of {len(committees.CODES)}" + (f" (missing: {', '.join(missing)})" if missing else ""))
    seats = [f"H{n}" for n in range(1, 71)] + [f"S{n}" for n in range(1, 43)]
    print("districts without a current legislator on file:", ", ".join(d for d in seats if d not in ref["legislators"]) or "none")
    opens, ends, last = session(now.year)
    print(f"{now.year} session: {opens:%B %-d} to {ends:%B %-d}; governor's last day {last:%B %-d}. Leaders on file for {now.year}:",
          "yes" if ref["leaders"] else "no")


if __name__ == "__main__":
    raise SystemExit(main())
