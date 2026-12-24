"""python -m nmleg update | show H47 S25 | address "street, city, NM" | bill SB78 | topics | doctor"""
import argparse
import datetime as dt
import json
import pathlib

from . import bulletin, engine, fetch, leginfo, masterlist, news, report, schedule, store
from .times import MT, show


def parser():
    p = argparse.ArgumentParser(prog="nmleg", description=__doc__)
    p.add_argument("--home", type=pathlib.Path, default=pathlib.Path("var"), help="where state and output live")
    p.add_argument("--at", help="pretend it is this Mountain time, e.g. 2026-02-08T19:00")
    s = p.add_subparsers(dest="cmd", required=True)
    u = s.add_parser("update", help="run one update")
    u.add_argument("--accdb", help="read a saved bill database instead of downloading")
    u.add_argument("--schedules", nargs="*", help="read saved schedule files (.pdf or .txt, named hSched... or sSched...)")
    d = s.add_parser("show", help="digest for districts")
    d.add_argument("districts", nargs="+")
    a = s.add_parser("address", help="digest for a street address")
    a.add_argument("address")
    for x in (d, a):
        x.add_argument("--brief", action="store_true", help="the short version, as an email would show it")
        x.add_argument("--topics", nargs="+", metavar="TOPIC", help="topic ids; run 'topics' to list them")
    b = s.add_parser("bulletin", help="write the bulletin and master list page from the last update")
    b.add_argument("--list", type=pathlib.Path, help="the master list CSV (default: master-list.csv in the project folder)")
    w = s.add_parser("news", help="check the three news outlets now and list what mentions your bills")
    w.add_argument("--list", type=pathlib.Path, help="the master list CSV (default: master-list.csv in the project folder)")
    w.add_argument("--since", type=dt.date.fromisoformat, help="also read the outlets' archives from this date, e.g. 2027-01-19")
    s.add_parser("topics", help="list the topics")
    s.add_parser("bill", help="one bill").add_argument("bill")
    s.add_parser("doctor", help="check every live source")
    return p


def saved(args, now):
    """Replay inputs, for tests and for looking back at a past day."""
    bills = leginfo.bills(args.accdb, now.year) if args.accdb else {}
    hear, sources = [], [{"name": "replay", "status": "updated", "url": args.accdb}]
    for f in map(pathlib.Path, args.schedules or []):
        try:
            text = schedule.pdf_text(f) if f.suffix == ".pdf" else f.read_text("utf8")
        except (ValueError, OSError) as e:
            raise SystemExit(f"Cannot read a schedule: {e}")
        found, warn = schedule.parse(text, f.name[0].upper(), str(f))
        hear += found
        sources.append({"name": f.name, "status": "updated", "url": str(f), "warnings": warn})
    if bills and hear:
        # A finished session's database shows final outcomes. Take topics and sponsors from it, and place
        # each bill where the schedule had it that day. Bills with no hearing posted are left out.
        bills = {b: {**bills[b], "location": h["committee"], "action_text": "", "scheduled": "", "votes": "", "version": ""}
                 for h in hear for b in h["bills"] if b in bills}
    return bills, engine.dedupe(hear), sources


def main():
    args = parser().parse_args()
    now = dt.datetime.fromisoformat(args.at).replace(tzinfo=MT) if args.at else dt.datetime.now(MT)
    ref = engine.reference(now.date())
    ids = [t["id"] for t in ref["topics"]]
    if args.cmd == "topics":
        return print("\n".join(f"{t['id']:<12} {t['name']}: {t['covers']}" for t in ref["topics"]))
    picks = getattr(args, "topics", None)
    if picks and set(picks) - set(ids):
        raise SystemExit(f"Unknown topic: {', '.join(sorted(set(picks) - set(ids)))}. Choose from: {', '.join(ids)}")
    if args.cmd == "doctor":
        return doctor(now, ref, args.home)
    args.home.mkdir(parents=True, exist_ok=True)
    db = store.connect(args.home / "nmleg.sqlite")
    if args.cmd == "update":
        replay = args.accdb or args.schedules
        bills, pdf_h, sources = saved(args, now) if replay else engine.collect(now, now.year, args.home / "cache")
        items, events, hearings = engine.update(db, bills, pdf_h, ref, now, sources)
        feeds = {d: engine.feed(items, (d,)) for d in ref["districts"]}
        report.write_feeds(items, feeds, events, ref["topics"], args.home / "out", now)
        for s in sources:
            print(f"{s['status']:<12} {s['name']}" + "".join(f"\n    ! {w}" for w in s.get("warnings", [])))
        if (engine.DATA.parent / ref["site"]["master_list_file"]).exists():
            if not replay:
                check_news(db, now, engine.DATA.parent / ref["site"]["master_list_file"])
            publish(db, ref, now, args.home)
        print(f"{len(items)} live bills, {len(hearings)} hearings, {len(events)} changes. Next update {show(engine.next_run(now))}.")
        return
    if args.cmd == "news":
        path = args.list or engine.DATA.parent / ref["site"]["master_list_file"]
        check_news(db, now, path, args.since)
        return show_news(db, now, path)
    if args.cmd == "bulletin":
        return publish(db, ref, now, args.home, args.list)
    items = engine.evaluate(store.load(db, "bills", {}), store.load(db, "hearings", []), ref, now)
    if args.cmd == "bill":
        want = args.bill.upper().replace(" ", "")
        hit = next((i for i in items if i["bill"]["id"] == want), None)
        return print(report.block(hit, ref) if hit else f"{want} is not a live bill in the last update.")
    who = fetch.districts_for(args.address) if args.cmd == "address" else tuple(d.upper() for d in args.districts)
    if not who:
        return print("The Census geocoder did not recognize that address.")
    last = db.execute("select at, sources from runs order by id desc limit 1").fetchone()
    view = (engine.feed(items, who, picks), who, ref, now, json.loads(last[1]) if last else (), picks)
    print(report.brief(*view)[1] if args.brief else report.digest(*view))


def check_news(db, now, path, since=None):
    """Read the outlets and remember stories that matter. A failure is recorded, and never stops an update."""
    entries, _ = masterlist.read(path)
    old = {news.key(s["url"]): s for s in store.stories(db)}
    last_ok, searched = store.load(db, "news_last_ok", {}), set(store.load(db, "news_searched", []))
    found, status, done = news.collect(now, last_ok, [b for b in entries if b not in searched], since)
    # Keep what we already know about a story, unless we now have its real headline.
    fresh = {news.key(s["url"]): s for s in found}
    both = {k: old[k] if k in old and (s["archive"] or not old[k]["archive"]) else s for k, s in {**old, **fresh}.items()}
    opened, problem = news.open_pages(list(both.values()), limit=None if since else news.MAX_PAGES)
    both.update({news.key(s["url"]): s for s in opened})
    if problem:
        status[news.SFNM] = f"headlines read, some stories not opened: {problem}"
    store.save_stories(db, {news.key(s["url"]): s for s in news.keep(entries, both.values())})
    store.put(db, "news_status", status)
    store.put(db, "news_last_ok", {**last_ok, **{o: now.isoformat() for o, s in status.items() if s == "read" or s.startswith("headlines")}})
    store.put(db, "news_searched", sorted(searched | set(done)))
    for outlet, _ in news.OUTLETS:
        print(f"{'news':<12} {outlet}: {status[outlet]}, {sum(s['outlet'] == outlet for s in found)} stories listed")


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


def publish(db, ref, now, home, path=None):
    """Write the bulletin, the master list page and the editors' to-do list. Nothing is sent or posted."""
    path = path or engine.DATA.parent / ref["site"]["master_list_file"]
    if not pathlib.Path(path).exists():
        raise SystemExit(f"No master list at {path}")
    entries, problems = masterlist.read(path)
    if not entries:
        return print("The master list has no bills yet, so no bulletin was written." + "".join(f"\n  - {p}" for p in problems))
    sure, maybe = news.match(entries, store.stories(db), now)
    entries = news.with_news(entries, sure)
    status = store.load(db, "news_status", {})
    unread = [o for o, _ in news.OUTLETS if status.get(o, "read") != "read"]
    bills = store.load(db, "bills", {})
    items = engine.evaluate(bills, store.load(db, "hearings", []), ref, now, keep_finished=True)
    events = store.recent(db, now - dt.timedelta(hours=24))
    last = db.execute("select sources from runs order by id desc limit 1").fetchone()
    subject, body = bulletin.bulletin(entries, items, events, ref, ref["site"], now, json.loads(last[0]) if last else (), unread)
    page = bulletin.master_page(entries, bills, items, ref, ref["site"], now, unread, events)
    out = home / "out"
    out.mkdir(parents=True, exist_ok=True)
    name = f"bulletin-{now:%Y-%m-%d-%H%M}"
    (out / f"{name}.html").write_text(bulletin.preview(subject, body), encoding="utf8")
    (out / "master-list.html").write_text(bulletin.preview("Land of Action master list", page), encoding="utf8")
    todo = problems + masterlist.to_do(entries, items + [{"bill": b} for b in bills.values()], events) + news.to_check(entries, maybe) + [f"{o}: could not be read fully ({s})" for o, s in status.items() if s != "read"]
    (out / "editors-to-do.txt").write_text("\n".join(todo) or "Nothing outstanding.", encoding="utf8")
    print(f"{subject}\n  {out / name}.html\n  {out / 'master-list.html'}\n" + ("Editors:\n" + "\n".join(f"  - {t}" for t in todo) if todo else "Editors: nothing outstanding."))


def doctor(now, ref, home):
    """Read every live source once and say plainly what works."""
    bills, pdf_h, sources = engine.collect(now, now.year, home / "cache")
    db_h = leginfo.hearings(bills or {}, now.date(), "database")
    for s in sources:
        print(f"{s['status']:<14} {s['name']}" + "".join(f"\n    ! {w}" for w in s.get("warnings", [])))
    print(f"bills read: {len(bills or {})}; hearings from schedules: {len(pdf_h)}; from the database: {len(db_h)}")
    known = {tag for t in ref["topics"] for tag in t["tags"]}
    new = sorted({tag for b in (bills or {}).values() for tag in b["tags"]} - known)
    known_bills = (bills or {}).values()
    print("tags with no topic:", ", ".join(new) or "none", "| untagged bills:",
          sum(not b["tags"] and not engine.is_shell(b) for b in known_bills), "| empty placeholder bills:", sum(map(engine.is_shell, known_bills)))
    vacant = [d for d in ref["districts"] if d not in ref["legislators"]]
    print("districts without a current legislator on file:", ", ".join(vacant) or "none")
    print("committee rosters:", {c["as_of"] for c in ref["committees"].values()}, "| rules:",
          {k: r["as_of"] for k, r in ref["rules"].items()})


if __name__ == "__main__":
    main()
