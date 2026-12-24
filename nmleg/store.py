"""SQLite memory between runs: the last bills and hearings, every change found, and news stories."""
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


def last_sources(db):
    """What the last update read, and how each source went."""
    row = db.execute("select sources from runs order by id desc limit 1").fetchone()
    return json.loads(row[0]) if row else []


def save(db, at, sources, bills, hearings, events, year, usual):
    with db:
        run = db.execute("insert into runs(at, sources) values(?,?)", (at, json.dumps(sources))).lastrowid
        db.executemany("insert into events values(?,?,?,?,?)", [(run, *e) for e in events])
        for k, v in (("bills", bills), ("hearings", hearings), ("year", year), ("usual", usual)):
            db.execute("insert or replace into state values(?,?)", (k, json.dumps(v)))
    return run
