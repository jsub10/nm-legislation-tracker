"""The master list, the bulletin and the master list page, at every stage of a bill's life."""
import datetime as dt
import re

import pytest

from common import OK, bill, hearing, reference, update
from nmleg import bulletin as B, engine, ghost, masterlist, status, store
from nmleg.position import position
from nmleg.times import MT

NOW = dt.datetime(2027, 2, 10, 19, tzinfo=MT)
REF = reference(NOW.date())
PEOPLE = [{"code": "HCHAN", "name": "Chandler, Christine", "party": "D", "seat": "H43"},
          {"code": "SNAVA", "name": "Nava, Cindy", "party": "D", "seat": "S9"}]
SCHEDULED = {"scheduled": "2027-02-12", "hearing_time": "1:30 PM"}


def entry(side="support", b="HB1", **k):
    """The editors' row for one bill."""
    return {"bill": b, "recommendation": side, "short_title": "", "bill_manager": "", "what_it_does": "d", "why": ["w"],
            "talking_points": ["t"], "links": [], **k}


def full(side="support", e=None, **k):
    """HB1's bulletin entry at any stage, whether or not the bulletin would list it today."""
    item = update({"HB1": bill(**k)}, [], REF, NOW)[0][0]
    return B.entry_md(item, entry(side, **(e or {})), (), REF, NOW)


def make(side="support", events=(), sources=OK, e=None, **k):
    """The bulletin for a list of one bill, HB1. -> (heading, html)"""
    items = update({"HB1": bill(**k)}, [], REF, NOW)[0]
    return B.bulletin({"HB1": entry(side, **(e or {}))}, items, events, REF, NOW, sources)


def several(**places):
    """A list of bills, HB1 and HB2 with a hearing tomorrow. -> (heading, bulletin, master list page)"""
    bills = {b: bill(b, location=loc) for b, loc in places.items()}
    e = {b: entry(b=b) for b in bills}
    items = update(bills, [hearing(["HB1", "HB2"])], REF, NOW)[0]
    return *B.bulletin(e, items, (), REF, NOW), B.master_page(e, items, REF, NOW)


def waiting(days, side="support", now=NOW, heard=None, **k):
    """HB1 reaches a committee, then nothing happens for some days. -> (heading, bulletin, master list page)"""
    db, start = store.connect(":memory:"), now - dt.timedelta(days)
    update({"HB1": bill(location="HHHC")}, [], REF, start - dt.timedelta(days=9), db)
    for d in range(days + 1):
        day = start + dt.timedelta(d)
        items = update({"HB1": bill(**k)}, [hearing(["HB1"], heard)] if heard == day.date().isoformat() else [], REF, day, db)[0]
    e = {"HB1": entry(side)}
    return *B.bulletin(e, items, (), REF, now), B.master_page(e, items, REF, now)


# ---- the master list

def test_reading_the_list(tmp_path):
    f = tmp_path / "m.csv"
    f.write_text("\ufeff" + ",".join(masterlist.COLUMNS) + "\n"
                 + 'hb 99,Support,,,d,"a\nb",t1 | t2,"Story (2027-01-29) https://x.org/a"\nHB5,maybe,,,,,,\nfoo,support,,,,,,\nHB99,oppose,,,,,,\n,,,,,,,\n', encoding="utf8")
    e, bad = masterlist.read(f)
    assert list(e) == ["HB99"] and e["HB99"]["why"] == ["a", "b"] and e["HB99"]["talking_points"] == ["t1", "t2"]
    assert e["HB99"]["links"] == [{"title": "Story", "url": "https://x.org/a", "date": "2027-01-29"}] and len(bad) == 3


# ---- one bill's entry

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
    assert says in text and f"**▶ {step}**" in text and text.count("▶") == 1 and "Step" not in text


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
    for change in ({}, {"location": "HCAL"}, {"location": "SFC"}, {"location": "PASS"}, {"location": "HPREF"}, {"location": "HTBL"},
                   {"location": "PCH"}, {"location": "API"}, SCHEDULED):
        for extra in ({}, bare):
            found = re.findall(r"^\*\*([^*\n]+):\*\*(?: |\\\n• )\S", full(e=extra, **change), re.M)
            fields = fields or found
            assert found == fields and len(found) == 9


@pytest.mark.parametrize("side,change,says", [
    ("support", SCHEDULED, "vote **yes** on HB 1"), ("oppose", SCHEDULED, "vote **no** on HB 1"),
    ("support", {}, "ask for a hearing on HB 1"), ("oppose", {}, "do not want it to advance"),
    ("support", {"location": "SCAL"}, "Majority floor leader: Sen. Linda Trujillo"),
    ("oppose", {"location": "HCAL"}, "ask them to not bring it to a vote"),
    ("support", {"location": "PASS"}, "to be **signed**"), ("oppose", {"location": "PASS"}, "to be **vetoed**"),
    ("support", {"location": "HTBL"}, "taken up again")])
def test_calls_match_the_stage_and_the_recommendation(side, change, says):
    assert says in full(side, **change)


def test_the_governors_deadline_follows_the_calendar():
    assert "The governor has 3 days (Sundays excepted) to act." in full(location="PASS")
    assert B.governor_note(dt.datetime(2027, 3, 18, 19, tzinfo=MT)) == "The governor has until April 9, 2027 to act."


def test_a_committee_whose_page_could_not_be_read():
    """HTRC has no saved page in the fixtures: callers get the switchboard, and no field is left empty."""
    text = full(location="HTRC", referrals_h="HTRC")
    assert "Call the House switchboard, 505-986-4751, and ask for the committee." in text
    text = B.entry_md(update({"HB1": bill(location="HTRC")}, [hearing(["HB1"], committee="HTRC")], REF, NOW)[0][0], entry(), (), REF, NOW)
    assert "The member list could not be read today." in text


def test_no_call_for_a_hearing_the_day_it_was_heard():
    item = update({"HB1": bill()}, [hearing(["HB1"], "2027-02-10")], REF, NOW)[0][0]
    text = B.entry_md(item, entry(), (), REF, NOW)
    assert "until the result is posted" in text and "ask for a hearing" not in text


def test_the_bulletin_names_the_sponsors_itself():
    part = full(location="HCAL", people=PEOPLE).split("**Sponsors:**")[1].split("In the news")[0]
    assert part.index("Lead:") < part.index("Chandler, Christine") < part.index("Nava, Cindy") and "mailto:" in part


def test_all_three_outlets_are_always_listed():
    text = make(location="HCAL", e={"links": [{"title": "T", "url": "https://sourcenm.com/x", "date": "2027-02-01"},
                                             {"title": "LATER", "url": "https://sourcenm.com/y", "date": "2027-03-01"}]})[1]
    assert all(n in text for n in ("Santa Fe New Mexican:", "Source New Mexico:", "Albuquerque Journal:"))
    assert text.count("nothing found on this bill") == 2 and "LATER" not in text


def test_links_and_changes():
    t = make(events=[("HB1", "hearing_added", None, "x"), ("HB2", "new", None, "x")], location="HCAL")[1]
    assert "https://legiscan.com/NM/bill/HB1/2027" in t and "full details" not in t and "A hearing was scheduled." in t and "It was filed" not in t


def test_editors_text_is_escaped():
    """Text from the list or the Legislature cannot become a link, a heading, a list, emphasis or HTML."""
    text = make(e={"talking_points": ["<script>x</script>", "[click](https://evil.example)", "*loud* _x_ | y"],
                   "what_it_does": "# Not a heading"}, location="HCAL")[1]
    assert "<script>" not in text and "- [click](" not in text and "\\[click\\](" in text and "\\*loud\\*" in text and "\\| y" in text
    assert "\n# Not" not in text and "\\# Not a heading" in text
    assert B.E("1. first") == "1\\. first" and B.E("- dash") == "\\- dash" and B.U("https://x.org/a (b)") == "https://x.org/a%20%28b%29"


# ---- the whole bulletin and master list page

@pytest.mark.parametrize("n,says", [(0, "No Bills Need"), (1, "One Bill Needs"), (2, "Two Bills Need"), (21, "Twenty-One Bills Need"), (30, "Thirty Bills Need")])
def test_heading(n, says):
    assert B.heading(dt.datetime(2026, 2, 6), n) == f"February 6, 2026. {says} Action"


def test_bulletin_lists_only_bills_that_need_action():
    head, text, page = several(HB1="HJC", HB2="HJC", HB3="SFC", HB4="PCH")
    assert head == "February 10, 2027. Two Bills Need Action"
    assert "HB 1" in text and "HB 2" in text and "HB 3" not in text and "HB 4" not in text and "Watching" not in text
    said = [page.split(f"## [HB {n}]")[1].split("\n\n")[1].split("**")[1] for n in (1, 2, 3, 4)]
    assert said[0].startswith("Action Needed by") and said[2:] == ["No Action Needed as of February 10, 2027", "Finished. No Action Needed."]


def test_each_field_is_one_paragraph():
    """Compact: a field's rows are lines of one paragraph, never separate paragraphs or list items."""
    text = full(location="HCAL", people=PEOPLE, **SCHEDULED)
    assert "\n- " not in text and "\n\n- " not in text
    assert text.count("\n\n") == 9          # the heading, then nine fields, one paragraph each
    assert "**Sponsors:**\\\n• **Lead:** [Chandler, Christine]" in text


def test_the_summary_table_comes_first_in_the_entries_order_and_links_only_to_the_bills():
    """No links to the entries: Ghost dropped them, and email programs do not follow them. The rows follow the entries."""
    text = several(HB1="HJC", HB2="HJC")[1]
    assert "<a " not in text and "](#" not in text
    assert "| **[HB 1 A TITLE](https://legiscan.com/NM/bill/HB1/2027)** | " in text          # a link, so the email shows it in green
    assert text.index("| **[HB 1 ") < text.index("| **[HB 2 ") < text.index("Scroll down for actions you should take on each bill.")
    assert text.index("Scroll down") < text.index("### [HB 1]") < text.index("### [HB 2]")


def test_a_divider_follows_each_bill_in_the_bulletin_and_on_the_page():
    """With a blank line before it: without one, Markdown makes the line above it a heading."""
    _, text, page = several(HB1="HJC", HB2="HJC")
    for out, start in ((text, "\n### "), (page, "\n## ")):
        top, *bills = out.split(start)
        assert "\n---" not in top and len(bills) == 2
        assert all(b.rstrip().endswith("\n\n---") and b.count("\n---") == 1 for b in bills)


def test_each_bill_carries_its_own_phone_list():
    text = several(HB1="HJC", HB2="HJC")[1]
    assert "Who to call" not in text and "below" not in text
    assert text.count("\n### ") == 2 and text.count("| **[HB ") == 2      # one entry and one summary row per bill
    for part in text.split("\n### ")[1:]:
        calls = part.split("Calls to make")[1].split("Attend or comment")[0]
        assert calls.count("Chair: ") == 1 and calls.count("mailto:") >= len(REF["committees"]["HJC"]["seats"]) - 2


def test_failed_source_is_announced():
    assert "could not be read" in make(sources=[{"name": "s", "status": "failed: x"}])[1]


def test_master_page_keeps_finished_bills_and_names_the_lead():
    b = {"HB1": bill(location="PCH", people=PEOPLE, votes="HJC (10-0) SJC (8-1)", action_text="[9] PASSED/H (66-3) PASSED/S (40-2) SGND")}
    items = status.evaluate(b, [], REF, NOW)
    page = B.master_page({"HB1": entry()}, items, REF, NOW)
    assert "It is now law." in page and "full House 66-3; full Senate 40-2" in page and "## [HB 1](https://legiscan.com/NM/bill/HB1/2027)" in page
    assert page.index("Lead:") < page.index("Chandler") < page.index("Nava")
    page = B.master_page({"HB1": entry(bill_manager="Nava, Cindy")}, items, REF, NOW)
    assert page.index("Lead:") < page.index("Nava") < page.index("Chandler")


def test_master_page_opens_with_a_table_of_every_bill_in_page_order():
    page = several(HB10="HHHC", HB2="HJC", HB1="HJC")[2]
    assert ghost.OURS.search(page) and ghost.OURS.search(B.master_page({}, [], REF, NOW))       # how the tracker finds its block in Ghost
    table = [l for l in page.split("\n## ")[0].splitlines() if l.startswith("|")]
    assert table[0] == "| Bill | Position | Now at | Act by |"
    assert [l.split("**")[1] for l in table[2:]] == ["HB 1", "HB 2", "HB 10"]
    assert table[2].startswith("| **HB 1** **A TITLE** | ") and ": **A TITLE**\n" in page
    assert page.index(table[4]) < page.index("\n\n*See below for details on each bill.*\n\n") < page.index("## [HB 1]")
    assert "No action needed" not in table[2] + table[3] and table[4].endswith("| No action needed |")
    assert "| House committees (stalled) | As soon as you can |" in waiting(10, location="HJC")[2]
    assert "| House committees | No action needed |" in waiting(10, "oppose", location="HJC")[2]


def test_master_page_table_says_how_a_finished_bill_ended():
    for code, says in (("PCH", "Signed into law"), ("PVET", "Vetoed"), ("PCA", "Passed, goes to voters")):
        items = status.evaluate({"HB1": bill(location=code)}, [], REF, NOW)
        assert f"| {says} | No action needed |" in B.master_page({"HB1": entry()}, items, REF, NOW)


def test_publish_writes_the_three_files_and_nothing_else(tmp_path):
    db = store.connect(":memory:")
    update({"HB1": bill(location="HCAL")}, [], REF, NOW, db)
    heading, paths, todo = engine.publish(db, REF, NOW, tmp_path, {"HB1": entry()})
    assert heading.endswith("One Bill Needs Action") and "HB 1" in paths[0].read_text()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["bulletin-2027-02-10-1900.md", "editors-to-do.md", "master-list.md"]
    assert todo == ["HB1: add news_words, or most Albuquerque Journal stories will be missed"]


# ---- stalled bills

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
