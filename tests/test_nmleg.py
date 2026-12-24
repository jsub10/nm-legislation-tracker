"""Run: python -m pytest -q   (set NMLEG_ACCDB to a LegInfo database to run the database checks)"""
import datetime as dt
import os
import pathlib

import pytest

from nmleg import actions as A, engine, fetch, leginfo, report, schedule, store
from nmleg.position import bill_id, position
from nmleg.times import MT, at, clock

FIX = pathlib.Path(__file__).parent / "fixtures"
NOW = dt.datetime(2026, 2, 8, 19, tzinfo=MT)
REF = engine.reference(NOW.date())
OK = [{"name": "x", "status": "updated"}]


def bill(**k):
    return {"id": "HB1", "type": "B", "title": "T", "location": "HJC", "referrals_h": "HHHC/HJC/HAFC", "referrals_s": "",
            "action_text": "", "scheduled": "", "hearing_time": "", "sponsors": [], "url": "", **k}


def load():
    hear = []
    for f in FIX.glob("*Sched020926.txt"):
        found, warn = schedule.parse(f.read_text("utf8"), f.name[0].upper(), f.name)
        assert all("HB9" in w for w in warn)      # Finance discusses HB9 without listing it
        hear += found
    return hear


def replay(now=NOW):
    db = store.connect(":memory:")
    return engine.update(db, {}, load(), REF, now, OK)[0], db


@pytest.mark.parametrize("text,want", [("1:30 PM or Half Hour After Floor Session", (13, 30)), ("8 am", (8, 0)), ("9:00", (9, 0)),
    ("8:30 a.m.", (8, 30)), ("1:30", (13, 30)), ("8:30AM", (8, 30)), ("12:00 PM", (12, 0)), ("At the Call of the Chair", None), ("", None)])
def test_clock(text, want):
    assert clock(text) == (want and dt.time(*want))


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


def test_path_ahead():
    assert position(bill())["ahead"] == ["HAFC"]


def test_schedule_reads_every_bill():
    h = load()
    assert sum(len(x["bills"]) for x in h) == 74 and len(h) == 19
    by = {(x["committee"], x["date"]): x for x in h}
    assert by["HTPWC", "2026-02-12"]["bills"] == ["HB299", "HB325"]          # header and sponsor both wrap in the PDF
    assert by["HTPWC", "2026-02-10"]["zoom"].endswith("89253156631")          # one link covers both days
    assert by["SJC", "2026-02-09"]["floating"] and by["SJC", "2026-02-09"]["room"] == "321"


def test_two_column_header_keeps_its_own_bills():
    by = {x["committee"]: x["bills"] for x in load() if x["date"] == "2026-02-10"}
    assert by["HRDLC"] == ["HB310", "HB323", "HM51"] and by["HLVMC"] == ["HB280", "HM46", "HB270"]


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


def test_unplaced_bill_is_reported():
    assert schedule.parse(" HB 9  SOMETHING (X)", "H", "u")[1]


def test_deadlines_follow_committee_rules():
    items = {i["bill"]["id"]: i for i in replay()[0]}
    act = lambda b, k: next(a for a in items[b]["actions"] if a["kind"] == k)
    assert act("SB40", "speak")["deadline"] == at(dt.date(2026, 2, 9), "12:30 pm")     # Judiciary: 1 hour before 1:30
    assert act("SB40", "write")["deadline"] == at(dt.date(2026, 2, 9), "1:30 pm")
    assert act("SB238", "speak")["deadline"] == at(dt.date(2026, 2, 9), "8:00 am")     # Rules: 1 hour before 9:00
    assert "after the hearing" in act("SB78", "write")["note"]                          # Conservation


def test_signup_closes_before_the_hearing():
    items = {i["bill"]["id"]: i for i in replay(dt.datetime(2026, 2, 9, 13, 0, tzinfo=MT))[0]}
    s = {a["kind"]: a["status"] for a in items["SB40"]["actions"]}
    assert s == {"contact_member": "closing", "speak": "closed", "write": "closing"}


def test_district_feeds_differ_within_a_county():
    items, _ = replay()
    ids = lambda d: {i["bill"]["id"] for i in engine.feed(items, (d,))["decides"]}
    assert "HB99" in ids("H47") and "HB99" not in ids("H45") and REF["districts"]["H45"] == ["Santa Fe"]


def test_every_item_is_in_exactly_one_section():
    items, _ = replay()
    for d in REF["districts"]:
        f = engine.feed(items, (d,))
        a, b = ({i["bill"]["id"] for i in f[k]} for k in ("decides", "open"))
        assert not a & b and len(a | b) == 74


def test_topics_cover_every_official_tag_once():
    tags = [x for t in REF["topics"] for x in t["tags"]]
    assert len(tags) == len(set(tags)) == 78 and len(REF["topics"]) == 9


def test_picks_split_the_feed_without_losing_votes():
    db = store.connect(":memory:")
    hear = load()
    tag = {"HB99": ["HE"], "HB72": ["CR"], "HB165": ["TP", "ST"]}       # all in House Judiciary
    bills = {b: {**engine.placeholder(b, h), "tags": tag.get(b, [])} for h in hear for b in h["bills"]}
    items = engine.update(db, bills, hear, REF, NOW, OK)[0]
    ids = lambda f, k: {i["bill"]["id"] for i in f[k]}
    whole, f = engine.feed(items, ("H47", "S25")), engine.feed(items, ("H47", "S25"), ["health"])
    assert ids(whole, "decides") == ids(f, "decides") | ids(f, "outside") and not whole["outside"]
    assert "HB99" in ids(f, "decides") and ids(f, "outside") == {"HB72", "HB165"}
    assert "HB127" in ids(f, "decides")                                  # untagged, so never hidden
    text = report.digest(f, ("H47", "S25"), REF, NOW, (), ["health"])
    assert text.index("HB99") < text.index("Outside your topics") < text.index("[HB72]") < text.index("How to take part")


def test_bill_listed_once_under_first_picked_topic():
    i = {"topics": ["money", "government"], "bill": {"id": "HB1"}}
    assert [n for n, _ in report.by_topic([i], REF, None)] == ["Taxes and state spending"]
    assert [n for n, _ in report.by_topic([i], REF, ["government"])] == ["Government and elections"]


def test_gaps_use_the_committees_usual_details_and_say_so():
    db = store.connect(":memory:")
    engine.update(db, {}, load(), REF, NOW, OK)                         # learns the Judiciary room and link
    day = NOW + dt.timedelta(days=5)
    b = bill(scheduled="2026-02-16")
    items, _, hear = engine.update(db, {"HB1": b}, [], REF, day, OK)
    h = next(x for x in hear if x["date"] == "2026-02-16")
    assert h["room"] == "309" and h["zoom"].endswith("85261255418") and h["assumed"] == ["room", "zoom"]
    text = report.block(items[0], REF)
    assert "usual room, not yet confirmed" in text and "usually starts at 1:30 PM" in text and "?" not in text.split("Official")[0]


def test_published_details_are_never_replaced():
    h = {**load()[0], "room": "House Floor Chambers"}
    assert engine.fill_usual([h], {h["committee"]: {"room": "999", "zoom": "x"}}, REF["committees"])[0]["room"] == "House Floor Chambers"


def test_placeholder_bills_stay_hidden_until_scheduled():
    shell = bill(title="PUBLIC PEACE, HEALTH, SAFETY & WELFARE", tags=[])
    f = lambda b: engine.feed(engine.update(store.connect(":memory:"), {"HB1": b}, [], REF, NOW, OK)[0], ("H47",))
    assert not any(f(shell).values())
    assert f({**shell, "scheduled": "2026-02-10"})["decides"]


def tagged_replay(now=NOW):
    tag = {"HB99": ["HE"], "HB72": ["CR"], "HB165": ["TP"], "HB279": ["HE"], "SB40": ["CR"]}
    hear = load()
    bills = {b: {**engine.placeholder(b, h), "tags": tag.get(b, ["LE"])} for h in hear for b in h["bills"]}
    return engine.update(store.connect(":memory:"), bills, hear, REF, now, OK)[0]


def test_brief_and_digest_agree_on_every_bill():
    items = tagged_replay()
    for pair in (("H47", "S25"), ("H6", "S4"), ("H67", "S7")):
        for picks in (None, ["health"], ["native"]):
            f = engine.feed(items, pair, picks)
            short, full = report.brief(f, pair, REF, NOW, (), picks)[1], report.digest(f, pair, REF, NOW, (), picks)
            for k in ("decides", "outside", "open"):
                for i in f[k]:
                    assert f"[{i['bill']['id']}]" in short and f"[{i['bill']['id']}]" in full
            assert len(short) < len(full)


def test_brief_subject_names_the_first_open_deadline():
    pair = ("H47", "S25")
    subject = lambda now: report.brief(engine.feed(tagged_replay(now), pair, ["health"]), pair, REF, now, (), ["health"])[0]
    assert subject(NOW).endswith("first deadline Mon Feb 9, 8:30 AM")
    # 12:45: Senate Judiciary sign-up (12:30) has closed, so the next deadline is the 1:30 hearing itself
    assert subject(dt.datetime(2026, 2, 9, 12, 45, tzinfo=MT)).endswith("first deadline Mon Feb 9, 1:30 PM")


def test_brief_carries_committee_rules_and_early_cutoffs():
    pair = ("H47", "S25")
    text = report.brief(engine.feed(tagged_replay(), pair), pair, REF, NOW)[1]
    assert "sign up by Mon Feb 9, 12:30 PM" in text and "up to 300 words" in text and "1 minute per speaker" in text
    rules = next(l for l in text.splitlines() if l.startswith("- Senate Rules"))
    assert "sign up to speak by Mon Feb 9, 8:00 AM" in rules
    assert all(report.compact_rules(c, REF["rules"]).startswith("[Committee rules]") for c in REF["rules"])


def test_brief_with_nothing_scheduled():
    s, text = report.brief(engine.feed([], ("H47", "S25"), ["land"]), ("H47", "S25"), REF, NOW, (), ["land"])
    assert s == "No votes scheduled for your legislators" and "Nothing scheduled." in text


def test_changes():
    db = store.connect(":memory:")
    h = load()
    engine.update(db, {}, h, REF, NOW, OK)
    later = [{**x, "room": "Senate Chamber"} if x["committee"] == "SRC" else x for x in h if x["committee"] != "HJC"]
    kinds = {(b, k) for b, k, *_ in engine.update(db, {}, later, REF, NOW + dt.timedelta(hours=11), OK)[1]}
    assert ("HB99", "hearing_dropped") in kinds and ("SB238", "hearing_changed") in kinds


def test_failed_download_is_not_a_cancellation():
    db = store.connect(":memory:")
    engine.update(db, {}, load(), REF, NOW, OK)
    items, ev, hear = engine.update(db, None, [], REF, NOW, [{"name": "x", "status": "failed: timeout"}])
    assert not ev and len(items) == 74 and all(h["stale"] for h in hear)


def test_old_hearing_date_does_not_follow_a_bill():
    db, day = store.connect(":memory:"), "2026-02-09"
    a = bill(location="HJC", scheduled=day, hearing_time="9:00 AM")
    engine.update(db, {"HB1": a}, [], REF, NOW, OK)
    for hours in (18, 24):   # still true on the runs after the move
        _, ev, hear = engine.update(db, {"HB1": {**a, "location": "HAFC"}}, [], REF, NOW + dt.timedelta(hours=hours), OK)
        assert hear == [] and not any(k.startswith("hearing") for _, k, *_ in ev)


def test_new_year_starts_clean():
    db = store.connect(":memory:")
    engine.update(db, {"HB1": bill()}, [], REF, NOW, OK)
    items, ev, _ = engine.update(db, None, [], REF, NOW.replace(year=2027), OK)
    assert items == [] and ev == []


def test_bad_pdf_is_reported_not_fatal(tmp_path, monkeypatch):
    bad = tmp_path / "hSched010127.pdf"
    bad.write_text("<html>error</html>")
    monkeypatch.setattr(fetch, "leginfo", lambda y, c: (None, "not posted", "u"))
    monkeypatch.setattr(fetch, "schedules", lambda d, c: [{"chamber": "H", "url": "u/x.pdf", "path": bad, "status": "updated"}])
    _, hear, sources = engine.collect(NOW, 2026, tmp_path)
    assert hear == [] and "not a PDF" in sources[1]["status"] and not bad.exists()


def test_geocoder_reply():
    g = {"2026 State Legislative Districts - Upper": [{"BASENAME": "025"}], "2026 State Legislative Districts - Lower": [{"BASENAME": "047"}]}
    assert fetch.read_geocoder({"result": {"addressMatches": [{"geographies": g}]}}) == ("H47", "S25")
    assert fetch.read_geocoder({"result": {"addressMatches": []}}) is None


def test_next_run():
    assert engine.next_run(dt.datetime(2027, 1, 20, 19, 0, tzinfo=MT)) == dt.datetime(2027, 1, 21, 6, 0, tzinfo=MT)


def test_reference_data():
    assert len(REF["districts"]) == 112 and len({c for v in REF["districts"].values() for c in v}) == 33
    assert set(REF["legislators"]) == set(REF["districts"])
    for code, c in REF["committees"].items():
        assert len(set(c["seats"])) == len(c["seats"]) and all(s[0] == code[0] for s in c["seats"])
        assert code == "HRC" or code in REF["rules"]


@pytest.mark.skipif("NMLEG_ACCDB" not in os.environ, reason="needs a LegInfo database")
def test_real_database():
    b = leginfo.bills(os.environ["NMLEG_ACCDB"], 2024)
    assert len(b) == 445 and not [x["id"] for x in b.values() if position(x)["stage"] == "unknown"]
    assert sum(not engine.topics_of(x, REF["topics"]) for x in b.values()) == 3
    last = lambda x: x["action_text"].replace("germane", "").rstrip(" -")
    com = [x for x in b.values() if position(x)["stage"] in ("committee", "screening")]
    assert [x["id"] for x in com if not last(x).endswith(x["location"])] == []
