"""The master list and bulletin, at every stage of a bill's life."""
import datetime as dt
import re

import pytest

from nmleg import bulletin as B, engine, masterlist, status, store
from nmleg.position import position
from nmleg.times import MT

NOW = dt.datetime(2027, 2, 10, 19, tzinfo=MT)
REF = engine.reference(NOW.date())
OK = [{"name": "x", "status": "updated"}]
HEAD = ",".join(masterlist.COLUMNS) + "\n"


def bill(b="HB1", **k):
    return {"id": b, "type": "B", "title": "A TITLE", "location": "HJC", "referrals_h": "HHHC/HJC", "referrals_s": "SFC", "action_text": "",
            "votes": "", "scheduled": "", "hearing_time": "", "people": [], "version": "", **k}


def entry(side="support", b="HB1", **k):
    return {b: {"bill": b, "recommendation": side, "short_title": "", "bill_manager": "", "what_it_does": "d", "why": ["w"],
                "talking_points": ["t"], "links": [], **k}}


def make(side="support", events=(), sources=OK, e=None, **k):
    items = engine.update(store.connect(":memory:"), {"HB1": bill(**k)}, [], REF, NOW, OK)[0]
    return B.bulletin(entry(side, **(e or {})), items, events, REF, NOW, sources)


def full(side="support", **k):
    """One bill's entry at any stage, whether or not the bulletin would list it today."""
    item = engine.update(store.connect(":memory:"), {"HB1": bill(**k)}, [], REF, NOW, OK)[0][0]
    return B.entry_html(item, entry(side)["HB1"], (), REF, NOW)


@pytest.mark.parametrize("change,step,says", [
    ({}, "House committees", "The House Judiciary Committee decides next. It is the second of 2 House committees. If it passes, the full House votes."),
    ({"location": "HCAL"}, "House vote", "waiting for a vote of the full House"),
    ({"location": "SFC"}, "Senate committees", "It is the only Senate committee for this bill. If it passes, the full Senate votes."),
    ({"location": "SCAL"}, "Senate vote", "waiting for a vote of the full Senate"),
    ({"location": "HCNR"}, "Senate vote", "The House must now accept or reject"),
    ({"location": "PASS"}, "Governor", "The governor now decides"), ({"location": "HTBL"}, "House vote", "set it aside"),
    ({"location": "HPREF"}, "Filed", "waiting to be assigned to House committees")])
def test_where_it_is(change, step, says):
    text = full(**change)
    assert says in text and f"&#9654; {step}</span>" in text and "Step" not in text


@pytest.mark.parametrize("change,stopped", [
    ({"location": "API", "action_text": "[1] HHHC/HJC-HHHC [4] DP-HJC API."}, "House committees"),
    ({"location": "API", "action_text": "[1] HJC-HJC PASSED/H (40-20) SFC-SFC API."}, "Senate committees"), ({"location": "PVET"}, "Vetoed")])
def test_where_a_dead_bill_stopped(change, stopped):
    item = {"bill": bill(**change), "position": position(bill(**change))}
    assert [s for s, state in B.journey(item) if state == "stopped"] == [stopped]


def test_every_bill_has_the_same_fields_in_the_same_order():
    """The rule from the editors: no bill may show less than another."""
    fields = None
    bare = dict(what_it_does="", why=[], talking_points=[], links=[])
    for change in ({}, {"location": "HCAL"}, {"location": "SFC"}, {"location": "PASS"}, {"location": "HPREF"}, {"location": "HTBL"}, {"location": "PCH"},
                   {"location": "API"}, {"scheduled": "2027-02-12", "hearing_time": "1:30 PM"}):
        for extra in ({}, bare):
            b = bill(**change)
            db = store.connect(":memory:")
            engine.update(db, {"HB1": b}, [], REF, NOW, OK)
            item = status.evaluate(store.load(db, "bills", {}), store.load(db, "hearings", []), REF, NOW)[0]
            text = B.entry_html(item, entry(**extra)["HB1"], [], REF, NOW)
            found = re.findall(r"<p><strong>([^<]+)</strong>(?:<br>|</p><ul><li>)[^<]*(?:<|\w)", text)
            found = [f.replace("oppose", "support") for f in found]
            fields = fields or found
            assert found == fields and len(found) == 9


def test_all_three_outlets_are_always_listed():
    text = make(location="HCAL", e={"links": [{"title": "T", "url": "https://sourcenm.com/x", "date": "2027-02-01"},
                                             {"title": "LATER", "url": "https://sourcenm.com/y", "date": "2027-03-01"}]})[1]
    assert all(n in text for n in ("Santa Fe New Mexican:", "Source New Mexico:", "Albuquerque Journal:"))
    assert text.count("nothing found on this bill") == 2 and "LATER" not in text


@pytest.mark.parametrize("side,change,says", [
    ("support", {"scheduled": "2027-02-12", "hearing_time": "1:30 PM"}, "vote <strong>yes</strong> on HB 1"),
    ("oppose", {"scheduled": "2027-02-12", "hearing_time": "1:30 PM"}, "vote <strong>no</strong> on HB 1"),
    ("support", {}, "ask for a hearing on HB 1"), ("oppose", {}, "do not want it to advance"),
    ("support", {"location": "SCAL"}, "Majority floor leader: Sen. Linda Trujillo"),
    ("oppose", {"location": "HCAL"}, "ask them to not bring it to a vote"),
    ("support", {"location": "PASS"}, "to be <strong>signed</strong>"), ("oppose", {"location": "PASS"}, "to be <strong>vetoed</strong>"),
    ("support", {"location": "HTBL"}, "taken up again")])
def test_calls_match_the_stage_and_the_recommendation(side, change, says):
    assert says in full(side, **change)


HEARD = {"committee": "HJC", "date": "2027-02-11", "starts": "2027-02-11T13:30:00-07:00", "floating": False, "time_text": "1:30 PM", "room": "309",
         "zoom": None, "email": None, "titles": {}, "source": "x"}


def several(**places):
    """A list of bills, HB1 and HB2 with hearings tomorrow. -> (heading, bulletin, master list page)"""
    bills = {b: bill(b, location=loc) for b, loc in places.items()}
    db, e = store.connect(":memory:"), {b: entry(b=b)[b] for b in bills}
    engine.update(db, bills, [{**HEARD, "bills": ["HB1", "HB2"]}], REF, NOW, OK)
    items = status.evaluate(bills, store.load(db, "hearings", []), REF, NOW)
    return *B.bulletin(e, items, (), REF, NOW), B.master_page(e, items, REF, NOW)


@pytest.mark.parametrize("n,says", [(0, "No Bills Need"), (1, "One Bill Needs"), (2, "Two Bills Need"), (21, "Twenty-One Bills Need"), (30, "Thirty Bills Need")])
def test_heading(n, says):
    assert B.heading(dt.datetime(2026, 2, 6), n) == f"February 6, 2026. {says} Action"


def test_bulletin_lists_only_bills_that_need_action():
    head, text, page = several(HB1="HJC", HB2="HJC", HB3="SFC", HB4="PCH")
    assert head == "February 10, 2027. Two Bills Need Action"
    assert "HB 1" in text and "HB 2" in text and "HB 3" not in text and "HB 4" not in text and "Watching" not in text
    status = [page.split(f'id="hb{n}"')[1].split("<strong>")[1].split("</strong>")[0] for n in (1, 2, 3, 4)]
    assert status[0].startswith("Action Needed by") and status[2:] == ["No Action Needed as of February 10, 2027", "Finished. No Action Needed."]


def test_each_bill_carries_its_own_phone_list():
    text = several(HB1="HJC", HB2="HJC")[1]
    assert "Who to call" not in text and "below" not in text
    for part in text.split("<h3")[1:]:
        calls = part.split("Calls to make")[1].split("Attend or comment")[0]
        assert calls.count("Chair: ") == 1 and calls.count("mailto:") >= len(REF["committees"]["HJC"]["seats"]) - 2


def test_links_and_changes():
    t = make(events=[("HB1", "hearing_added", None, "x"), ("HB2", "new", None, "x")], location="HCAL")[1]
    assert "https://legiscan.com/NM/bill/HB1/2027" in t and "full details" not in t and "A hearing was scheduled." in t and "It was filed" not in t


def test_no_call_for_a_hearing_the_day_it_was_heard():
    db, h = store.connect(":memory:"), {"committee": "HJC", "date": "2027-02-10", "starts": "2027-02-10T13:30:00-07:00", "floating": False, "time_text": "1:30 PM",
                                       "room": "309", "zoom": None, "email": None, "bills": ["HB1"], "titles": {}, "source": "x"}
    items = engine.update(db, {"HB1": bill()}, [h], REF, NOW, OK)[0]
    text = B.entry_html(items[0], entry()["HB1"], (), REF, NOW)
    assert "until the result is posted" in text and "ask for a hearing" not in text


def test_failed_source_is_announced():
    assert "could not be read" in make(sources=[{"name": "s", "status": "failed: x"}])[1]


def test_editors_text_is_escaped():
    assert "<script>" not in make(e={"talking_points": ["<script>x</script>"]}, location="HCAL")[1]


def test_master_page_keeps_finished_bills_and_names_the_lead():
    people = [{"code": "HCHAN", "name": "Chandler, Christine", "party": "D", "seat": "H43"}, {"code": "SNAVA", "name": "Nava, Cindy", "party": "D", "seat": "S9"}]
    b = {"HB1": bill(location="PCH", people=people, votes="HJC (10-0) SJC (8-1)", action_text="[9] PASSED/H (66-3) PASSED/S (40-2) SGND")}
    page = B.master_page(entry(), status.evaluate(b, [], REF, NOW), REF, NOW)
    assert "It is now law." in page and "full House 66-3; full Senate 40-2" in page and 'id="hb1"' in page
    assert page.index("Lead:") < page.index("Chandler") < page.index("Nava")
    page = B.master_page(entry(bill_manager="Nava, Cindy"), status.evaluate(b, [], REF, NOW), REF, NOW)
    assert page.index("Lead:") < page.index("Nava") < page.index("Chandler")


def test_reading_the_list(tmp_path):
    f = tmp_path / "m.csv"
    f.write_text("\ufeff" + HEAD + 'hb 99,Support,,,d,"a\nb",t1 | t2,"Story (2027-01-29) https://x.org/a"\nHB5,maybe,,,,,,\nfoo,support,,,,,,\nHB99,oppose,,,,,,\n,,,,,,,\n', encoding="utf8")
    e, bad = masterlist.read(f)
    assert list(e) == ["HB99"] and e["HB99"]["why"] == ["a", "b"] and e["HB99"]["talking_points"] == ["t1", "t2"]
    assert e["HB99"]["links"] == [{"title": "Story", "url": "https://x.org/a", "date": "2027-01-29"}] and len(bad) == 3


def test_editors_are_told_when_the_text_changes():
    db, old = store.connect(":memory:"), bill()
    engine.update(db, {"HB1": old}, [], REF, NOW, OK)
    engine.update(db, {"HB1": {**old, "version": "HJC/CS"}}, [], REF, NOW + dt.timedelta(hours=11), OK)
    ev = store.recent(db, NOW)
    assert [k for _, k, *_ in ev] == ["amended"]
    assert any("recheck" in t for t in masterlist.to_do(entry(), {"HB1"}, ev))


def test_leaders_are_dated():
    assert dict(engine.reference(dt.date(2026, 2, 1))["leaders"]["S"])["Majority floor leader"] == "S25"


def waiting(days, side="support", now=NOW, heard=None, **k):
    """HB1 reaches a committee, then nothing happens for some days. -> (heading, bulletin, master list page)"""
    db, e = store.connect(":memory:"), entry(side)
    at = now - dt.timedelta(days)
    engine.update(db, {"HB1": bill(location="HHHC")}, [], REF, at - dt.timedelta(days=9), OK)
    for d in range(days + 1):
        hear = [{**HEARD, "bills": ["HB1"], "date": heard, "starts": f"{heard}T13:30:00-07:00"}] if heard == (at + dt.timedelta(d)).date().isoformat() else []
        engine.update(db, {"HB1": bill(**k)}, hear, REF, at + dt.timedelta(d), OK)
    bills = store.load(db, "bills", {})
    items = status.evaluate(bills, store.load(db, "hearings", []), REF, now)
    return *B.bulletin(e, items, (), REF, now), B.master_page(e, items, REF, now)


def test_a_stalled_bill_joins_the_bulletin():
    head, text, page = waiting(7)
    assert head.endswith("One Bill Needs Action") and "Stalled: 7 days without a hearing" in text and "(stalled)" in text
    assert "ask for a hearing on HB 1" in text and "a hearing before the session ends" in text and "vote yes" not in text
    assert "Action Needed: stalled 7 days" in page


@pytest.mark.parametrize("case", [dict(days=6), dict(days=9, side="oppose"), dict(days=9, heard="2027-02-05"), dict(days=9, location="HTBL")])
def test_not_stalled(case):
    head, _, page = waiting(**case)
    assert head.endswith("No Bills Need Action") and "No Action Needed as of" in page


@pytest.mark.parametrize("days,stalled", [(3, "No Bills Need"), (4, "One Bill Needs")])
def test_the_limit_is_shorter_late_in_the_session(days, stalled):
    assert stalled in waiting(days, now=dt.datetime(2027, 3, 10, 19, tzinfo=MT))[0]


def test_the_bulletin_names_the_sponsors_itself():
    people = [{"code": "HCHAN", "name": "Chandler, Christine", "party": "D", "seat": "H43"}, {"code": "SNAVA", "name": "Nava, Cindy", "party": "D", "seat": "S9"}]
    part = full(location="HCAL", people=people).split("<strong>Sponsors</strong>")[1].split("In the news")[0]
    assert part.index("Lead:") < part.index("Chandler, Christine") < part.index("Nava, Cindy") and "mailto:" in part


def test_publish_writes_the_three_files_and_nothing_else(tmp_path):
    db = store.connect(":memory:")
    engine.update(db, {"HB1": bill(location="HCAL")}, [], REF, NOW, OK)
    heading, paths, todo = engine.publish(db, REF, NOW, tmp_path, entry())
    assert heading.endswith("One Bill Needs Action") and "HB 1" in paths[0].read_text()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["bulletin-2027-02-10-1900.html", "editors-to-do.txt", "master-list.html"]
    assert todo == ["HB1: add news_words, or most Albuquerque Journal stories will be missed"]
