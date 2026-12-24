"""Reading the Legislature: times, bill numbers, location codes, schedule PDFs, the database and the hand-kept data.

Set NMLEG_ACCDB to a LegInfo database (doctor saves one in var/cache) to run the database check."""
import datetime as dt
import os

import pytest

from common import FIX, bill, schedules
from nmleg import engine, fetch, leginfo, schedule
from nmleg.position import bill_id, position
from nmleg.times import MT, clock, next_run, session

NOW = dt.datetime(2026, 2, 8, 19, tzinfo=MT)
REF = engine.reference(NOW.date())


@pytest.mark.parametrize("text,want", [("1:30 PM or Half Hour After Floor Session", (13, 30)), ("8 am", (8, 0)), ("9:00", (9, 0)),
    ("8:30 a.m.", (8, 30)), ("1:30", (13, 30)), ("8:30AM", (8, 30)), ("12:00 PM", (12, 0)), ("At the Call of the Chair", None), ("", None)])
def test_clock(text, want):
    assert clock(text) == (want and dt.time(*want))


def test_next_run():
    assert next_run(dt.datetime(2027, 1, 20, 19, 0, tzinfo=MT)) == dt.datetime(2027, 1, 21, 6, 0, tzinfo=MT)


def test_the_session_calendar():
    assert session(2026) == (dt.date(2026, 1, 20), dt.date(2026, 2, 19), dt.date(2026, 3, 11))
    assert session(2027) == (dt.date(2027, 1, 19), dt.date(2027, 3, 20), dt.date(2027, 4, 9))


@pytest.mark.parametrize("text,want", [("CS/ HB 252  ADJUST", "HB252"), ("H B   26", "HB26"), ("SJR 1", "SJR1"), ("HM 0042", "HM42"), ("none", None)])
def test_bill_id(text, want):
    assert bill_id(text) == want


@pytest.mark.parametrize("change,stage,body", [
    ({}, "committee", "HJC"), ({"location": "HCAL"}, "floor", "H"), ({"location": "SCNR"}, "concurrence", "S"),
    ({"location": "HTBL"}, "tabled", "H"), ({"location": "PASS"}, "governor", "GOV"), ({"location": "PASS", "type": "JR"}, "voters", "VOTERS"),
    ({"location": "PASS", "type": "M"}, "done", None), ({"location": "PCH"}, "done", None), ({"location": "API"}, "done", None), ({"location": "HPREF"}, "filed", "HPREF"),
    ({"location": "HRC", "action_text": "[1] not prntd-HRC"}, "screening", "HRC"), ({"location": "??"}, "unknown", None)])
def test_position(change, stage, body):
    p = position(bill(**change))
    assert (p["stage"], p["body"]) == (stage, body)


def test_committees_still_ahead():
    assert position(bill(location="HHHC"))["ahead"] == ["HJC"] and position(bill())["ahead"] == []


def test_schedule_reads_every_bill():
    h = schedules()
    assert sum(len(x["bills"]) for x in h) == 74 and len(h) == 19
    by = {(x["committee"], x["date"]): x for x in h}
    assert by["HTPWC", "2026-02-12"]["bills"] == ["HB299", "HB325"]          # header and sponsor both wrap in the PDF
    assert by["HTPWC", "2026-02-10"]["zoom"].endswith("89253156631")          # one link covers both days
    assert by["SJC", "2026-02-09"]["floating"] and by["SJC", "2026-02-09"]["room"] == "321"
    by_committee = {x["committee"]: x["bills"] for x in h if x["date"] == "2026-02-10"}
    assert by_committee["HRDLC"] == ["HB310", "HB323", "HM51"] and by_committee["HLVMC"] == ["HB280", "HM46", "HB270"]   # two-column header


def test_schedule_warnings():
    warn = [w for f in sorted(FIX.glob("*Sched020926.txt")) for w in schedule.parse(f.read_text("utf8"), f.name[0].upper(), f.name)[1]]
    assert warn and all("HB9" in w for w in warn)                              # Finance discusses HB9 without listing it
    assert schedule.parse(" HB 9  SOMETHING (X)", "H", "u")[1]                 # a bill outside any hearing


def test_missed_header_is_caught_by_the_committee_email():
    text = """HOUSE JUDICIARY COMMITTEE - A B, CHAIR
 Monday, February 9, 2026 - 1:30 PM - Room 309
 HB 1  X (A)
submitted to HJC@nmlegis.gov at least 24 hours
SOME GARBLED HEADER
 Monday, February 9, 2026 - 8:30 AM - Room 317
 HB 2  Y (B)
submitted to HTRC@nmlegis.gov at least 24 hours"""
    h, warn = schedule.parse(text, "H", "u")
    assert [(x["committee"], x["bills"]) for x in h] == [("HJC", ["HB1"]), ("HTRC", ["HB2"])] and "HTRC" in warn[0]


@pytest.mark.parametrize("name,committee,date,bills,room", [
    ("hSched012426", "HRDLC", "2026-01-27", {"HB21", "HB88"}, "305"),          # header split across two lines
    ("hSched012826", "HCEDC", "2026-01-28", {"HB27", "HB96", "HB103"}, "317"),  # follows an ad hoc subcommittee
    ("hSched012826", "HJC", "2026-01-28", {"HB9"}, "House Floor Chambers"),
    ("hSched020226", "HAFC", "2026-02-02", {"HB2", "HB3"}, "307"),             # "CS FOR HB 2" and "& HB 3"
    ("hSched021426", "HJC", "2026-02-14", {"SB35", "HB294"}, "309"),           # "*CS/ SB 35"
    ("sSched012326", "SHPAC", "2026-01-23", {"SB5", "SB6"}, "311"),            # room number on the next line
    ("sSched020126", "SCONC", "2026-02-03", {"SB18"}, "Senate Chambers"),
    ("sSched021726", "SCONC", "2026-02-17", {"HB153"}, None),                  # "CS/CS/ HB 153"
    ("sSched021726", "SFC", "2026-02-17", {"HB248"}, None)])                   # "**CS/ HB 248"
def test_awkward_official_layouts(name, committee, date, bills, room):
    h, _ = schedule.parse((FIX / f"{name}.txt").read_text("utf8"), name[0].upper(), name)
    x = next(x for x in h if (x["committee"], x["date"]) == (committee, date))
    assert bills <= set(x["bills"]) and (room is None or x["room"] == room)


def test_bad_pdf_is_reported_not_fatal(tmp_path, monkeypatch):
    bad = tmp_path / "hSched010127.pdf"
    bad.write_text("<html>error</html>")
    monkeypatch.setattr(fetch, "leginfo", lambda y, c: (None, "not posted", "u"))
    monkeypatch.setattr(fetch, "schedules", lambda d, c: [{"chamber": "H", "url": "u/x.pdf", "path": bad, "status": "updated"}])
    _, hear, sources = engine.collect(NOW, tmp_path)
    assert hear == [] and "not a PDF" in sources[1]["status"] and not bad.exists()


def test_reference_data():
    assert set(REF["legislators"]) == {f"H{n}" for n in range(1, 71)} | {f"S{n}" for n in range(1, 43)}
    for code, c in REF["committees"].items():
        assert len(set(c["seats"])) == len(c["seats"]) and all(s[0] == code[0] for s in c["seats"])
        assert code == "HRC" or code in REF["rules"]


def test_leaders_are_dated():
    assert dict(engine.reference(dt.date(2026, 2, 1))["leaders"]["S"])["Majority floor leader"] == "S25"


@pytest.mark.skipif("NMLEG_ACCDB" not in os.environ, reason="needs a LegInfo database")
def test_real_database():
    """Every bill in a real database gets a place, and every bill in committee is where its last action left it."""
    b = leginfo.bills(os.environ["NMLEG_ACCDB"])
    assert len(b) > 300 and not [x["id"] for x in b.values() if position(x)["stage"] == "unknown"]
    last = lambda x: x["action_text"].replace("germane", "").rstrip(" -")
    com = [x for x in b.values() if position(x)["stage"] in ("committee", "screening")]
    assert [x["id"] for x in com if not last(x).endswith(x["location"])] == []
