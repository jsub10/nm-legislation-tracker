"""Rebuild five evening bulletins, each with that day's master list page, from the 2026 session.

Usage: python3 tools/replay_2026.py LegInfo26.accdb FOLDER_OF_SCHEDULES OUTPUT_FOLDER
Bills, weeks and days were drawn at random (seeds 2026 and 2027). Dates of each step come from LegiScan and the official
schedules. Recommendations and talking points in sample/example-master-list.csv are assumptions for this example.
"""
import datetime as dt
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from nmleg import bulletin, engine, leginfo, masterlist, schedule, store
from nmleg.times import MT

DAYS = ["2026-01-21", "2026-01-30", "2026-02-06", "2026-02-19", "2026-02-24"]
ADDED = {"SB2": 0, "SB8": 0, "SB12": 0, "SB29": 0, "SB62": 1, "SB66": 1, "SB129": 2, "SB230": 3}
END = "2026-02-19"
# bill: [(from date, location, votes so far, what happened in words)]
STEPS = {
    "SB2": [("2026-01-20", "SFC", "", ""), ("2026-01-23", "HPREF", "SFC (8-2)", "The Senate passed it 31-9."), ("2026-01-26", "HTPWC", "SFC (8-2)", ""),
            ("2026-01-30", "PASS", "SFC (8-2) HTPWC (7-3)", "The House passed it 44-23, sending it to the governor."),
            ("2026-02-05", "PCH", "SFC (8-2) HTPWC (7-3)", "The governor signed it on February 5.")],
    "SB8": [("2026-01-20", "SCC", "", ""), ("2026-01-22", "SHPAC", "", ""), ("2026-01-27", "SFC", "SHPAC (7-1)", "Senate Health & Public Affairs passed it 7-1."),
            (END, "API", "SHPAC (7-1)", "The session ended without a hearing in Senate Finance.")],
    "SB12": [("2026-01-20", "SCC", "", ""), ("2026-01-22", "STBTC", "", ""),
             (END, "API", "", "The bill itself died, but a larger $10,000 physician credit passed as part of the tax package, SB 151.")],
    "SB29": [("2026-01-21", "SCC", "", ""), ("2026-01-22", "SEC", "", ""), ("2026-01-27", "SFC", "SEC (9-0)", ""),
             ("2026-01-29", "HPREF", "SEC (9-0) SFC (8-0)", "The Senate passed it 34-0."), ("2026-02-03", "HGEIC", "SEC (9-0) SFC (8-0)", "It was assigned to two House committees."),
             ("2026-02-09", "HEC", "SEC (9-0) SFC (8-0) HGEIC (6-0)", ""), ("2026-02-11", "HCAL", "SEC (9-0) SFC (8-0) HGEIC (6-0) HEC (10-1)", ""),
             ("2026-02-18", "PASS", "SEC (9-0) SFC (8-0) HGEIC (6-0) HEC (10-1)", "The House passed it 61-0, and the Senate accepted the House changes.")],
    "SB62": [("2026-01-20", "SIRC", "", ""), ("2026-01-30", "SFC", "SIRC (4-1)", "Senate Indian, Rural & Cultural Affairs passed it 4-1."),
             (END, "API", "SIRC (4-1)", "The session ended without a hearing in Senate Finance. The budget lawmakers passed includes $2 million for the fund.")],
    "SB66": [("2026-01-20", "SCONC", "", ""), ("2026-01-29", "SFC", "SCONC (8-0)", "Senate Conservation passed it 8-0."),
             (END, "API", "SCONC (8-0)", "The session ended without a hearing in Senate Finance. The budget lawmakers passed includes $20 million for uranium cleanup.")],
    "SB129": [("2026-01-23", "SCC", "", ""), ("2026-01-26", "SHPAC", "", ""), ("2026-02-05", "SJC", "SHPAC (5-4)", "Senate Health & Public Affairs passed a rewritten version 5-4."),
              (END, "API", "SHPAC (5-4)", "The session ended without a hearing in Senate Judiciary.")],
    "SB230": [("2026-02-04", "SIRC", "", ""), (END, "API", "", "It had a hearing on February 17, but the committee never reported a vote.")],
}
FLOOR = {"SB2": [("2026-01-23", "PASSED/S (31-9)"), ("2026-01-30", "PASSED/H (44-23)")], "SB29": [("2026-01-29", "PASSED/S (34-0)"), ("2026-02-17", "PASSED/H (61-0)")]}


def as_of(official, b, day):
    """The official record for a bill, wound back to one day."""
    step = [s for s in STEPS[b] if s[0] <= day][-1]
    before = [s for s in STEPS[b] if s[0] <= day and s[1] != "API"][-1]
    return {**official[b], "location": step[1], "votes": step[2], "waiting_since": step[0], "scheduled": "", "version": "", "ended_at": before[1],
            "action_text": " ".join(v for d, v in FLOOR.get(b, []) if d <= day)}


def hearings(folder, day):
    """Schedules posted by that evening: up to and including the next schedule day."""
    files = sorted(pathlib.Path(folder).glob("[hs]Sched*26.*"), key=lambda f: f.name[6:10])
    stamp = lambda f: f"2026-{f.name[6:8]}-{f.name[8:10]}"
    later = sorted({stamp(f) for f in files if stamp(f) > day})
    out = []
    for f in files:
        if stamp(f) <= (later[0] if later else day):
            text = schedule.pdf_text(f) if f.suffix == ".pdf" else f.read_text("utf8")
            out += schedule.parse(text, f.name[0].upper(), f.name)[0]
    return engine.dedupe(out)


def main(accdb, folder, out):
    official = leginfo.bills(accdb, 2026)
    entries, _ = masterlist.read(pathlib.Path(__file__).resolve().parent.parent / "sample" / "example-master-list.csv")
    out = pathlib.Path(out); out.mkdir(parents=True, exist_ok=True)
    for n, day in enumerate(DAYS):
        now = dt.datetime.fromisoformat(day + "T19:00").replace(tzinfo=MT)
        ref = engine.reference(now.date())
        mine = {b: e for b, e in entries.items() if ADDED[b] <= n}
        bills = {b: as_of(official, b, day) for b in mine}
        ref["session"] = {**ref["session"], "ends": END, "governor_note": "The governor has until March 11, 2026 to act." if day >= END else "The governor has 3 days (Sundays excepted) to act."}
        hear = [h for h in hearings(folder, day) if set(h["bills"]) & set(mine)]
        items = [i for i in engine.evaluate(bills, hear, ref, now, keep_finished=True) if i["bill"]["id"] in mine]
        last = DAYS[n - 1] if n else "2026-01-19"
        events = [(b, "listed", None, None) for b in mine if ADDED[b] == n] + [
            (b, "note", None, s[3]) for b in mine for s in STEPS[b] if last < s[0] <= day and s[3]]
        events += [(i["bill"]["id"], "hearing_added", None, None) for i in items if i["hearing"]]
        site = {**ref["site"], "master_list_url": f"master-list-{day}.html"}
        subject, body = bulletin.bulletin(mine, items, events, ref, site, now)
        note = ('<p style="background:#fff3cd;padding:.7rem 1rem;border-radius:6px"><strong>EXAMPLE.</strong> A replay of a real day in the 2026 session. '
                "Bills were picked at random. The support and oppose labels, reasons and talking points are assumptions, not positions of Land of Action.</p>")
        (out / f"bulletin-{day}.html").write_text(bulletin.preview(subject, note + body), encoding="utf8")
        print(subject)
        page = bulletin.master_page(mine, bills, items, ref, site, now, events=events)
        (out / f"master-list-{day}.html").write_text(bulletin.preview("Land of Action master list", note + page), encoding="utf8")


if __name__ == "__main__":
    main(*sys.argv[1:4])
