"""How long do bills wait for a hearing? The evidence behind stalled_days in data/site.json.

Usage: python3 tools/measure_waits.py LegInfo25.accdb 2025 [FOLDER_OF_SCHEDULES]
Without schedules, a wait ends when the committee acts. With them, it ends at the first hearing, if that is sooner.
Compare years only when both were run the same way. Needs a finished session's database, which has the dated
UATactions table; the 2024 mid-session copy did not have it.
"""
import collections
import datetime as dt
import pathlib
import re
import statistics
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from nmleg import leginfo, schedule
from nmleg.engine import DATA
from nmleg.news import season
import json

SCREENING = {"SCC", "HRC", "SRC"}        # these route bills; they do not hear them on the merits
RECORD_ONLY = {"7650"}                   # action code: postponed indefinitely at adjournment


def session_days(year):
    """First and last day: 60 days in odd years, 30 in even ones."""
    opens = dt.date.fromisoformat(season(year)[1]) - dt.timedelta((60 if year % 2 else 30) + 20)
    return opens, opens + dt.timedelta(60 if year % 2 else 30)


def histories(accdb):
    """{bill: [(date, action code, acting committee, new location)]}, House and Senate bills only."""
    out = collections.defaultdict(list)
    for r in leginfo.table(accdb, "UATactions"):
        m = re.fullmatch(r"([HS])\s*(\d+)", r["BillID"])
        if m:
            out[f"{m[1]}B{m[2]}"].append((r["CalendarDay"], r["ActionCode"], r["ActionCommittee"], r["LocationCode"]))
    return {b: sorted(a) for b, a in out.items()}


def hearing_days(folder):
    """{(bill, committee): days heard} from saved schedules (.pdf or .txt)."""
    out = collections.defaultdict(set)
    for f in sorted(pathlib.Path(folder).glob("[hs]Sched*")):
        if f.suffix in (".pdf", ".txt"):
            text = schedule.pdf_text(f) if f.suffix == ".pdf" else f.read_text("utf8")
            for h in schedule.parse(text, f.name[0].upper(), f.name)[0]:
                for b in h["bills"]:
                    out[b, h["committee"]].add(dt.date.fromisoformat(h["date"]))
    return out


def waits(actions, heard, committees, opens, ends):
    """One row per stay of a bill in a committee: (arrived, first hearing or action or None)."""
    day, out = lambda s: dt.date.fromisoformat(s[:10]), []
    for b, acts in actions.items():
        for i, (when, _, actor, place) in enumerate(acts):
            if place not in committees or actor == place or day(when) > ends:
                continue
            start = max(day(when), opens)
            left = next((day(w) for w, code, a, _ in acts[i + 1:] if a == place and code not in RECORD_ONLY), None)
            dates = [d for d in heard.get((b, place), ()) if d >= start and (not left or d <= left)] + ([left] if left else [])
            out.append((start, min(dates) if dates else None))
    return out


def report(rows, ends):
    took = [(e - s).days for s, e in rows if e]
    print(f"{len(rows)} waits; {len(took)} ended in a hearing or action; median {statistics.median(took)} days")
    print("days waited | hearings that had come | still waiting | of those, heard later")
    for n in (2, 3, 4, 5, 6, 7, 8, 10, 12, 14, 18, 21):
        still = [(s, e) for s, e in rows if s + dt.timedelta(n) < ends and (e is None or (e - s).days > n)]
        if still:
            print(f"{n:>11} | {sum(t <= n for t in took) / len(took):>22.0%} | {len(still):>13} | {sum(e is not None for _, e in still) / len(still):.0%}")


def main(accdb, year, folder=None):
    opens, ends = session_days(int(year))
    committees = set(json.loads((DATA / "committees.json").read_text("utf8"))) - SCREENING
    rows = waits(histories(accdb), hearing_days(folder) if folder else {}, committees, opens, ends)
    print(f"{year} session, {opens} to {ends}, {'schedules and database' if folder else 'database only'}")
    report(rows, ends)
    late = [r for r in rows if (ends - r[0]).days <= 14]
    print("\nBills that reached the committee in the last two weeks:")
    report(late, ends)


if __name__ == "__main__":
    main(*sys.argv[1:4])
