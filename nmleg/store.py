"""SQLite memory between runs, plus the pure function that finds what changed."""
import json
import sqlite3


def connect(path):
    db = sqlite3.connect(path)
    db.executescript("""
      create table if not exists runs(id integer primary key, at text, sources text);
      create table if not exists state(key text primary key, value text);
      create table if not exists events(run integer, bill text, kind text, before text, after text);
      create table if not exists stories(key text primary key, value text);
      create index if not exists events_bill on events(bill);""")
    return db


def load(db, key, default):
    row = db.execute("select value from state where key=?", (key,)).fetchone()
    return json.loads(row[0]) if row else default


def put(db, key, value):
    with db:
        db.execute("insert or replace into state values(?,?)", (key, json.dumps(value)))


def stories(db):
    return [json.loads(v) for v, in db.execute("select value from stories")]


def save_stories(db, new):
    """new: {story key: story}"""
    with db:
        db.executemany("insert or replace into stories values(?,?)", [(k, json.dumps(s)) for k, s in new.items()])


def recent(db, since):
    """Events recorded after a moment, oldest first: [(bill, kind, before, after)]."""
    return db.execute("select e.bill, e.kind, e.before, e.after from events e join runs r on r.id = e.run "
                      "where r.at > ? order by e.run", (since.isoformat(),)).fetchall()


def by_bill(hearings):
    """Each bill's next hearing."""
    out = {}
    for h in sorted(hearings, key=lambda h: (h["date"], h["starts"] or "")):
        for b in h["bills"]:
            out.setdefault(b, h)
    return out


def changes(old_bills, new_bills, old_hearings, new_hearings, now):
    """now: ISO timestamp. A hearing that already started, or whose bill moved on, was not cancelled."""
    ev, moved = [], set()
    for b, n in new_bills.items():
        o = old_bills.get(b)
        if o is None:
            ev.append((b, "new", None, n["location"]))
        elif o["location"] != n["location"]:
            moved.add(b)
            ev.append((b, "moved", o["location"], n["location"]))
        if o and o.get("version") is not None and n.get("version", "") != o["version"] and n.get("version"):
            ev.append((b, "amended", o["version"], n["version"]))
    tag = lambda h: f"{h['committee']} {h['date']} {h['time_text']} Room {h['room'] or '?'}".strip()
    core = lambda h: (h["committee"], h["date"], h["starts"], h["room"])
    old, new = by_bill(old_hearings), by_bill(new_hearings)
    for b in sorted(set(old) | set(new)):
        o, n = old.get(b), new.get(b)
        if n and not o:
            ev.append((b, "hearing_added", None, tag(n)))
        elif o and not n and b not in moved and (o["starts"] or o["date"] + "T23:59") > now:
            ev.append((b, "hearing_dropped", tag(o), None))
        elif o and n and core(o) != core(n):
            ev.append((b, "hearing_changed", tag(o), tag(n)))
    return ev


def save(db, at, sources, bills, hearings, events, year, usual):
    with db:
        run = db.execute("insert into runs(at, sources) values(?,?)", (at, json.dumps(sources))).lastrowid
        db.executemany("insert into events values(?,?,?,?,?)", [(run, *e) for e in events])
        for k, v in (("bills", bills), ("hearings", hearings), ("year", year), ("usual", usual)):
            db.execute("insert or replace into state values(?,?)", (k, json.dumps(v)))
    return run
