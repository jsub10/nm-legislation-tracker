"""Read the Legislature's own bill database (LegInfoYY.zip, a Microsoft Access file)."""
import csv
import datetime as dt
import io
import subprocess
import zipfile

from .position import bill_id
from .times import at, floats


def table(accdb, name):
    out = subprocess.run(["mdb-export", "-T", "%Y-%m-%d %H:%M", "-D", "%Y-%m-%d", str(accdb), name],
                         check=True, capture_output=True).stdout.decode("utf8", "replace")
    return [{k: (v or "").strip() for k, v in r.items()} for r in csv.DictReader(io.StringIO(out))]


def unzip(path, folder):
    with zipfile.ZipFile(path) as z:
        name = next(n for n in z.namelist() if n.lower().endswith((".accdb", ".mdb")) and "/" not in n and "\\" not in n)
        return z.extract(name, folder)


def bills(accdb):
    """{bill id: bill record} from the database's Legislation table."""
    roll = {s["SponsorCode"]: s for s in table(accdb, "tblSponsors")}
    out = {}
    for r in table(accdb, "Legislation"):
        b = bill_id(r["Chamber"] + r["LegType"] + r["LegNo"])
        if not b:
            continue
        codes = [r[k] for k in ("SponsorCode", "SponsorCode2", "SponsorCode3", "SponsorCode4", "SponsorCode5")]
        out[b] = {
            "id": b, "type": r["LegType"], "title": r["Title"],
            "people": [{"code": c, "name": roll[c]["FullName"], "party": roll[c]["Party"], "seat": c[0] + roll[c]["DISTRICT"].strip()}
                       for c in codes if c in roll and roll[c]["DISTRICT"].strip()],
            "version": r.get("Prefix", "") + r.get("Suffix", ""),
            "location": r["LocationCode"], "referrals_h": r["ReferralsH"], "referrals_s": r["ReferralsS"],
            "action_text": r["ActionText"], "votes": r["CommitteeVotes"],
            "scheduled": r["ScheduledDate"][:10], "hearing_time": r["HearingTime"]}
    return out


def placeholder(b, hearing):
    """A bill on a posted schedule but not in the database yet. It still deserves an alert."""
    return {"id": b, "type": b[1:].rstrip("0123456789"), "title": hearing["titles"].get(b, ""), "people": [], "version": "",
            "location": hearing["committee"], "referrals_h": "", "referrals_s": "", "action_text": "", "votes": "",
            "scheduled": "", "hearing_time": ""}


def remember_schedule(old, new):
    """Tie each hearing date to the committee that set it.

    The database keeps a bill's hearing date after the bill moves on. Without this,
    a 9 am hearing would reappear that afternoon as a hearing in the next committee.
    """
    out = {}
    for k, b in new.items():
        o = old.get(k)
        same = o and b["scheduled"] and o["scheduled"] == b["scheduled"]
        out[k] = {**b, "sched_for": (o.get("sched_for") or o["location"]) if same else b["location"]}
    return out


def hearings(bills_, today, source):
    """Hearings recorded in the database, today onward, grouped by committee and date."""
    groups = {}
    for b in bills_.values():
        if not b["scheduled"] or b["scheduled"] < today.isoformat() or b.get("sched_for", b["location"]) != b["location"]:
            continue
        groups.setdefault((b["location"], b["scheduled"]), []).append(b)
    out = []
    for (com, day), items in groups.items():
        date = dt.date.fromisoformat(day)
        # Clerks sometimes leave the time off all but one bill; use the earliest given.
        timed = sorted((s, b["hearing_time"]) for b in items if (s := at(date, b["hearing_time"])))
        starts, text = timed[0] if timed else (None, "")
        out.append({"committee": com, "date": day, "time_text": text, "starts": starts and starts.isoformat(),
                    "floating": floats(text), "room": None, "bills": [b["id"] for b in items],
                    "titles": {}, "zoom": None, "email": None, "source": source})
    return out
