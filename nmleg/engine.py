"""One update: sources -> bills + hearings -> changes -> actions -> district feeds."""
import datetime as dt
import json
import pathlib

from . import actions as A
from . import fetch, leginfo, schedule, store
from .position import committees_after, position, seats_at
from .times import MT

DATA = pathlib.Path(__file__).resolve().parent.parent / "data"
RUNS = (dt.time(6, 0), dt.time(11, 30), dt.time(19, 0))   # Mountain time; see README


def reference(today):
    read = lambda n: json.loads((DATA / n).read_text("utf8"))
    live = [l for l in read("legislators.json") if l["start"] <= today.isoformat() <= l["end"]]
    return {"districts": read("districts.json"), "committees": read("committees.json"), "rules": read("rules.json"), "topics": read("topics.json"),
            "legislators": {l["district"]: l for l in live}, "session": read("session.json"),
            "leaders": read("leadership.json").get(str(today.year), {}), "site": read("site.json")}


def next_run(now):
    slots = [dt.datetime.combine(now.date() + dt.timedelta(d), t, MT) for d in (0, 1) for t in RUNS]
    return next(s for s in slots if s > now)


def collect(now, year, cache):
    """Live sources. Missing pieces are reported, and yesterday's data is not mistaken for today's."""
    cache.mkdir(parents=True, exist_ok=True)
    sources, bills = [], None
    path, status, url = fetch.leginfo(year, cache)
    if path:
        accdb = leginfo.unzip(path, cache)
        bills = leginfo.bills(accdb, year)
    sources.append({"name": "bill database", "status": status, "url": url})
    pdf_hear = []
    for s in fetch.schedules(now.date(), cache):
        warn = []
        if s["path"]:
            try:
                found, warn = schedule.parse(schedule.pdf_text(s["path"]), s["chamber"], s["url"])
                pdf_hear += found
            except ValueError as e:
                s["status"] = f"failed: {e}"
                s["path"].unlink(missing_ok=True)   # download it afresh next time
        sources.append({"name": s["url"].rsplit("/", 1)[-1], "status": s["status"], "url": s["url"], "warnings": warn})
    return bills, dedupe(pdf_hear), sources


def dedupe(hearings):
    """The same hearing appears in consecutive daily schedules; the later file wins."""
    return list({(h["committee"], h["date"], h["starts"]): h for h in hearings}.values())


def upcoming(hearings, now):
    keep = lambda h: (dt.datetime.fromisoformat(h["starts"]) > now if h["starts"] else h["date"] >= now.date().isoformat())
    return [h for h in hearings if keep(h) or (h["floating"] and h["date"] == now.date().isoformat())]


def evaluate(bills, hearings, ref, now, keep_finished=False):
    """Every live bill with its decision point and actions, each stamped open/closing/closed."""
    nxt, soon, out = store.by_bill(upcoming(hearings, now)), next_run(now), []
    for b in bills.values():
        pos, h = position(b), nxt.get(b["id"])
        if h and pos["stage"] not in ("done", "governor", "voters") and h["committee"] != pos["body"]:
            # A posted hearing is newer evidence than a database that has not caught up.
            path = b["referrals_h"] if h["committee"][0] == "H" else b["referrals_s"]
            pos = {**pos, "stage": "committee", "body": h["committee"], "chamber": h["committee"][0],
                   "ahead": committees_after(path, h["committee"]), "note": "location taken from the posted schedule"}
        acts = [{**a, "status": A.status(a, now, soon)} for a in A.actions(b, pos, h, ref, now)]
        heard = next((x["committee"] for x in hearings if not h and b["id"] in x["bills"] and x["date"] == now.date().isoformat()), None)
        if keep_finished or pos["stage"] != "done":
            out.append({"bill": b, "topics": topics_of(b, ref["topics"]), "position": pos, "hearing": h, "heard": heard, "actions": acts,
                        "vote_now": seats_at(pos["body"], ref["committees"], ref["districts"]),
                        "vote_later": sorted({d for c in pos["ahead"] for d in seats_at(c, ref["committees"], ref["districts"])})})
            out[-1]["stalled"] = stalled(out[-1], ref, now)
    return out


def topics_of(bill, topics):
    """Topic ids for a bill, in the order of the Legislature's own tags. Empty if not tagged yet."""
    home = {tag: t["id"] for t in topics for tag in t["tags"]}
    return list(dict.fromkeys(home[tag] for tag in bill.get("tags", []) if tag in home))


def is_shell(bill):
    """An empty placeholder bill, filed under a generic title to be filled in later."""
    return bill["title"].strip() == "PUBLIC PEACE, HEALTH, SAFETY & WELFARE" and not bill.get("tags")


def remember_waits(old, new, hearings, today):
    """Stamp each bill with the day its present wait began: when it reached this body, or its last hearing there."""
    day, last = today.isoformat(), {}
    for h in hearings:
        if h["date"] <= day:
            last.update({(b, h["committee"]): max(h["date"], last.get((b, h["committee"]), "")) for b in h["bills"]})
    since = lambda b: old[b["id"]].get("waiting_since", day) if b["id"] in old and old[b["id"]]["location"] == b["location"] else day
    return {k: {**b, "waiting_since": max(since(b), last.get((k, b["location"]), ""))} for k, b in new.items()}


def stalled(item, ref, now):
    """Days a bill has sat in a committee with no hearing, once that reaches the limit in site.json; else None.
    The limit is shorter near the end of the session, when there is less time to recover."""
    since, site = item["bill"].get("waiting_since"), ref["site"]
    if item["position"]["stage"] != "committee" or item["hearing"] or not since:
        return None
    left = (dt.date.fromisoformat(ref["session"]["ends"]) - now.date()).days
    days = (now.date() - dt.date.fromisoformat(since)).days
    return days if days >= site["stalled_days_late" if left <= site["late_session_days"] else "stalled_days"] else None


def imminent(i):
    """A decision is due: a posted hearing, a floor vote or the governor's desk."""
    return bool(i["hearing"]) or i["position"]["stage"] in ("floor", "concurrence", "governor")


def feed(items, districts, picks=None):
    """What one resident sees. districts = their House and Senate districts; picks = topic ids, or None for all.

    decides  their legislator votes next, in their topics
    outside  their legislator votes next, in other topics
    open     anyone may take part, in their topics
    waiting  their legislator sits where the bill is, but nothing is scheduled (their topics)
    later    headed to their legislator (their topics)
    Untagged bills count as in every topic, so a missing tag never hides a bill.
    """
    mine = set(districts)
    when = lambda i: (i["hearing"] or {}).get("starts") or (i["hearing"] or {}).get("date") or "9999"
    wanted = lambda i: picks is None or not i["topics"] or bool(set(picks) & set(i["topics"]))
    out = {"decides": [], "outside": [], "open": [], "waiting": [], "later": []}
    for i in sorted(items, key=when):
        votes = bool(mine & set(i["vote_now"]))
        if votes and imminent(i):
            out["decides" if wanted(i) else "outside"].append(i)
        elif not wanted(i):
            continue
        elif imminent(i):
            out["open"].append(i)
        elif is_shell(i["bill"]):
            continue                               # nothing in it to act on yet
        elif votes:
            out["waiting"].append(i)
        elif mine & set(i["vote_later"]):
            out["later"].append(i)
    return out


def placeholder(b, h):
    """A scheduled bill missing from the database still deserves an alert."""
    kind = b[1:].rstrip("0123456789")
    return {"id": b, "type": kind, "title": h["titles"].get(b, ""), "emergency": False, "sponsors": [], "subjects": [], "tags": [],
            "location": h["committee"], "referrals_h": "", "referrals_s": "", "action_text": "", "votes": "",
            "scheduled": "", "hearing_time": "", "url": f"https://www.nmlegis.gov/Legislation/Legislation?chamber={b[0]}"
            f"&legType={kind}&legNo={b[1 + len(kind):]}&year={h['date'][2:4]}"}


def learn_usual(usual, hearings):
    """Each committee's latest published room and Zoom link this year. Committees rarely change either."""
    out = {k: dict(v) for k, v in usual.items()}
    for h in sorted(hearings, key=lambda h: h["date"]):
        seen = {k: h[k] for k in ("room", "zoom") if h[k]}
        if "room" in seen and not seen["room"].isdigit():
            del seen["room"]                       # a one-off in the House or Senate chamber
        out.setdefault(h["committee"], {}).update(seen)
    return out


def fill_usual(hearings, usual, committees):
    """Fill gaps with the committee's usual details, and say so in h["assumed"]."""
    out = []
    for h in hearings:
        known = {"room": committees.get(h["committee"], {}).get("room"), **usual.get(h["committee"], {})}
        gaps = {k: known[k] for k in ("room", "zoom") if not h[k] and known.get(k)}
        out.append({**h, **gaps, "assumed": sorted(gaps)})
    return out


def update(db, bills, pdf_hearings, ref, now, sources):
    """Merge sources, compare with the last run, save, evaluate. -> (items, events, hearings)"""
    # Bill numbers restart every session, so last year's HB1 must not be compared with this year's.
    same_year = store.load(db, "year", now.year) == now.year
    old_b, old_h = (store.load(db, "bills", {}), store.load(db, "hearings", [])) if same_year else ({}, [])
    bills = leginfo.remember_schedule(old_b, bills) if bills is not None else old_b
    usual = learn_usual(store.load(db, "usual", {}) if same_year else {}, pdf_hearings)
    hearings = schedule.merge(pdf_hearings, leginfo.hearings(bills, now.date(), "bill database"))
    hearings = fill_usual(hearings, usual, ref["committees"])
    if any(s["status"].startswith("failed") for s in sources):
        # A failed download must not look like a cancelled hearing.
        have = {(h["committee"], h["date"]) for h in hearings}
        hearings += [{**h, "stale": True} for h in old_h if (h["committee"], h["date"]) not in have]
    for h in hearings:
        bills = {**{b: placeholder(b, h) for b in h["bills"]}, **bills}
    bills = remember_waits(old_b, bills, hearings, now.date())
    events = store.changes(old_b, bills, old_h, hearings, now.isoformat()) if old_b else []
    store.save(db, now.isoformat(), sources, bills, hearings, events, now.year, usual)
    return evaluate(bills, hearings, ref, now), events, hearings
