"""Shared test data: a bill, a hearing, the saved 2026 schedules, reference data, and one update against an empty store.

fixtures/ holds three committee pages (HJC, SJC, HRC), so reference() has those committees and no others."""
import pathlib

from nmleg import engine, fetch, schedule, store

FIX = pathlib.Path(__file__).parent / "fixtures"
OK = [{"name": "x", "status": "updated"}]


def bill(b="HB1", **k):
    """A House bill in House Judiciary, its second and last House committee, then Senate Finance."""
    return {"id": b, "type": "B", "title": "A TITLE", "location": "HJC", "referrals_h": "HHHC/HJC", "referrals_s": "SFC",
            "action_text": "", "votes": "", "scheduled": "", "hearing_time": "", "people": [], "version": "", **k}


def hearing(bills, date="2027-02-11", **k):
    """A House Judiciary hearing at 1:30 PM in Room 309."""
    return {"committee": "HJC", "date": date, "starts": f"{date}T13:30:00-07:00", "floating": False, "time_text": "1:30 PM",
            "room": "309", "zoom": None, "email": None, "bills": list(bills), "titles": {}, "source": "x", **k}


def schedules(day="020926"):
    """Hearings from the saved House and Senate schedules of one day (020926: 19 hearings, 74 bills)."""
    out = []
    for f in sorted(FIX.glob(f"*Sched{day}.txt")):
        out += schedule.parse(f.read_text("utf8"), f.name[0].upper(), fetch.schedule_url(f.stem + ".pdf"))[0]
    return out


def reference(today):
    return engine.reference(today, FIX)


def update(bills, hearings, ref, now, db=None, sources=OK):
    """One update. -> (items, events, hearings)"""
    return engine.update(db or store.connect(":memory:"), bills, hearings, ref, now, sources)
