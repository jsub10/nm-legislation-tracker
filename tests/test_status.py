"""Where bills stand between runs: deadlines, usual rooms, changes, and failures that must not look like news."""
import datetime as dt

from common import bill, reference, schedules, update
from nmleg import bulletin, masterlist, status, store
from nmleg.times import MT, at

NOW = dt.datetime(2026, 2, 8, 19, tzinfo=MT)
REF = reference(NOW.date())
FAILED = [{"name": "x", "status": "failed: timeout"}]


def test_deadlines_follow_committee_rules():
    items = {i["bill"]["id"]: i for i in update({}, schedules(), REF, NOW)[0]}
    due = lambda b, k: items[b]["deadlines"][k][0]
    assert due("SB40", "signup") == at(dt.date(2026, 2, 9), "12:30 pm")     # Judiciary: 1 hour before 1:30
    assert due("SB40", "comment") == at(dt.date(2026, 2, 9), "1:30 pm")
    assert due("SB238", "signup") == at(dt.date(2026, 2, 9), "8:00 am")     # Rules: 1 hour before 9:00
    assert 'on <a href="https://www.nmlegis.gov/Agendas/Standing/sSched020926.pdf">its posted schedule</a>' in bulletin.attend(items["SB78"], REF)[-1]
    # At 1:00 PM the Judiciary sign-up has closed, and comments are due before the next update.
    d = {i["bill"]["id"]: i for i in update({}, schedules(), REF, dt.datetime(2026, 2, 9, 13, 0, tzinfo=MT))[0]}["SB40"]["deadlines"]
    assert (d["signup"][1], d["comment"][1]) == ("closed", "closing")


def test_gaps_use_the_committees_usual_details_and_say_so():
    db = store.connect(":memory:")
    update({}, schedules(), REF, NOW, db)                                   # learns the Judiciary room and link
    items, _, hear = update({"HB1": bill(scheduled="2026-02-16")}, [], REF, NOW + dt.timedelta(days=5), db)
    h = next(x for x in hear if x["date"] == "2026-02-16")
    assert h["room"] == "309" and h["zoom"].endswith("85261255418") and h["assumed"] == ["room", "zoom"]
    text = " ".join(bulletin.attend(items[0], REF))
    assert text.startswith("Mon Feb 16, Room 309 (usual room, not confirmed)") and "(usual link, not confirmed)" in text
    assert "The time for this hearing is not posted yet. This committee usually starts at 1:30 PM." in text


def test_published_details_are_never_replaced():
    h = {**schedules()[0], "room": "House Floor Chambers"}
    assert status.fill_usual([h], {h["committee"]: {"room": "999", "zoom": "x"}}, REF["committees"])[0]["room"] == "House Floor Chambers"


def test_hearing_changes():
    db, h = store.connect(":memory:"), schedules()
    update({}, h, REF, NOW, db)
    later = [{**x, "room": "Senate Chamber"} if x["committee"] == "SRC" else x for x in h if x["committee"] != "HJC"]
    kinds = {(b, k) for b, k, *_ in update({}, later, REF, NOW + dt.timedelta(hours=11), db)[1]}
    assert ("HB99", "hearing_dropped") in kinds and ("SB238", "hearing_changed") in kinds


def test_amendments_reach_the_editors():
    db, old = store.connect(":memory:"), bill()
    update({"HB1": old}, [], REF, NOW, db)
    update({"HB1": {**old, "version": "HJC/CS"}}, [], REF, NOW + dt.timedelta(hours=11), db)
    ev = store.recent(db, NOW)
    assert [k for _, k, *_ in ev] == ["amended"]
    assert any("recheck" in t for t in masterlist.to_do({"HB1": {"what_it_does": "d", "why": ["w"], "talking_points": ["t"]}}, {"HB1"}, ev))


def test_failed_download_is_not_a_cancellation():
    db = store.connect(":memory:")
    update({}, schedules(), REF, NOW, db)
    items, ev, hear = update(None, [], REF, NOW, db, FAILED)
    assert not ev and len(items) == 74 and all(h["stale"] for h in hear)


def test_old_hearing_date_does_not_follow_a_bill():
    db, a = store.connect(":memory:"), bill(scheduled="2026-02-09", hearing_time="9:00 AM")
    update({"HB1": a}, [], REF, NOW, db)
    for hours in (18, 24):   # still true on the runs after the move
        _, ev, hear = update({"HB1": {**a, "location": "HAFC"}}, [], REF, NOW + dt.timedelta(hours=hours), db)
        assert hear == [] and not any(k.startswith("hearing") for _, k, *_ in ev)


def test_new_year_starts_clean():
    db = store.connect(":memory:")
    update({"HB1": bill()}, [], REF, NOW, db)
    assert update(None, [], REF, NOW.replace(year=2027), db)[:2] == ([], [])
