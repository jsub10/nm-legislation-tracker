"""Where each bill stands today: its next hearing, the deadlines for taking part, whether it is stalled, and what
changed since the last update. Pure functions: no files, no network."""
import datetime as dt

from .position import committees_after, position
from .times import RUNS, next_run, session


def by_bill(hearings):
    """Each bill's next hearing."""
    out = {}
    for h in sorted(hearings, key=lambda h: (h["date"], h["starts"] or "")):
        for b in h["bills"]:
            out.setdefault(b, h)
    return out


def upcoming(hearings, now):
    """Hearings still ahead. One with a floating start stays all day, since it may not have begun."""
    keep = lambda h: (dt.datetime.fromisoformat(h["starts"]) > now if h["starts"] else h["date"] >= now.date().isoformat())
    return [h for h in hearings if keep(h) or (h["floating"] and h["date"] == now.date().isoformat())]


def changes(old_bills, new_bills, old_hearings, new_hearings, now):
    """-> [(bill, kind, before, after)]. now: ISO timestamp. A hearing that already started, or whose bill moved on,
    was not cancelled."""
    ev, moved = [], set()
    for b, n in new_bills.items():
        o = old_bills.get(b)
        if o is None:
            ev.append((b, "new", None, n["location"]))
        elif o["location"] != n["location"]:
            moved.add(b)
            ev.append((b, "moved", o["location"], n["location"]))
        if o and o.get("version") is not None and n.get("version", "") != o["version"] and n.get("version"):
            ev.append((b, "amended", o["version"], n["version"]))
    tag = lambda h: f"{h['committee']} {h['date']} {h['time_text']} Room {h['room'] or '?'}".strip()
    core = lambda h: (h["committee"], h["date"], h["starts"], h["room"])
    old, new = by_bill(old_hearings), by_bill(new_hearings)
    for b in sorted(set(old) | set(new)):
        o, n = old.get(b), new.get(b)
        if n and not o:
            ev.append((b, "hearing_added", None, tag(n)))
        elif o and not n and b not in moved and (o["starts"] or o["date"] + "T23:59") > now:
            ev.append((b, "hearing_dropped", tag(o), None))
        elif o and n and core(o) != core(n):
            ev.append((b, "hearing_changed", tag(o), tag(n)))
    return ev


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
    """Fill gaps with the committee's usual details, and say so in h["assumed"]. What the schedules showed this year
    comes first, then the committee's own page."""
    out = []
    for h in hearings:
        page = committees.get(h["committee"], {})
        known = {"room": page.get("room"), "zoom": page.get("zoom"), **usual.get(h["committee"], {})}
        gaps = {k: known[k] for k in ("room", "zoom") if not h[k] and known.get(k)}
        out.append({**h, **gaps, "assumed": sorted(gaps)})
    return out


def remember_waits(old, new, hearings, today):
    """Stamp each bill with the day its present wait began: when it reached this body, or its last hearing there."""
    day, last = today.isoformat(), {}
    for h in hearings:
        if h["date"] <= day:
            last.update({(b, h["committee"]): max(h["date"], last.get((b, h["committee"]), "")) for b in h["bills"]})
    since = lambda b: old[b["id"]].get("waiting_since", day) if b["id"] in old and old[b["id"]]["location"] == b["location"] else day
    return {k: {**b, "waiting_since": max(since(b), last.get((k, b["location"]), ""))} for k, b in new.items()}


def deadlines(hearing, signup_hours, now):
    """When to sign up to speak and when written comments are due, each as (time, state), and where comments go.
    state: open, closing (due before the next update) or closed. signup_hours: {committee: hours before the start}
    for committees that make speakers sign up ahead. The email address is the one printed on the schedule."""
    start = dt.datetime.fromisoformat(hearing["starts"]) if hearing["starts"] else None
    lead = signup_hours.get(hearing["committee"])
    soon = next_run(now)
    state = lambda t: (t, "closed" if t <= now else "closing" if t <= soon else "open")
    return {"signup": state(start - dt.timedelta(hours=lead)) if start and lead else None,
            "comment": state(start) if start else None, "email": hearing["email"]}


def stalled(item, ref, now):
    """Days a bill has sat in a committee with no hearing, once that reaches the limit in site.json; else None.
    The limit is shorter near the end of the session, when there is less time to recover."""
    since, site = item["bill"].get("waiting_since"), ref["site"]
    if item["position"]["stage"] != "committee" or item["hearing"] or not since:
        return None
    left = (session(now.year)[1] - now.date()).days
    days = (now.date() - dt.date.fromisoformat(since)).days
    return days if days >= site["stalled_days_late" if left <= site["late_session_days"] else "stalled_days"] else None


def imminent(item):
    """A decision is due: a posted hearing, a floor vote or the governor's desk."""
    return bool(item["hearing"]) or item["position"]["stage"] in ("floor", "concurrence", "governor")


def evaluate(bills, hearings, ref, now):
    """Every bill with where it is, its next hearing, the deadlines for taking part and whether it is stalled."""
    nxt, today, out = by_bill(upcoming(hearings, now)), now.date().isoformat(), []
    for b in bills.values():
        pos, h = position(b), nxt.get(b["id"])
        if h and pos["stage"] not in ("done", "governor", "voters") and h["committee"] != pos["body"]:
            # A posted hearing is newer evidence than a database that has not caught up.
            path = b["referrals_h"] if h["committee"][0] == "H" else b["referrals_s"]
            pos = {**pos, "stage": "committee", "body": h["committee"], "chamber": h["committee"][0],
                   "ahead": committees_after(path, h["committee"]), "note": "location taken from the posted schedule"}
        item = {"bill": b, "position": pos, "hearing": h,
                "heard": next((x["committee"] for x in hearings if not h and b["id"] in x["bills"] and x["date"] == today), None),
                "deadlines": deadlines(h, ref["site"]["signup_hours"], now) if h and pos["stage"] == "committee" else {}}
        item["stalled"] = stalled(item, ref, now)
        out.append(item)
    return out


def new_actions(before, after, now):
    """What a reader must act on that is new since an earlier bulletin, in plain words; [] when nothing is. Counts: a bill newly
    facing a hearing, floor vote or the governor; a hearing with a new committee, time or room; a bill at a new stage; a hearing
    still to come that was dropped. Does not count: news, a bill turning stalled, hearings that have already happened."""
    out, iso = [], now.isoformat()
    for b, a in after.items():
        was = before.get(b)
        if not was:
            if a["imminent"]:
                out.append(f"{b} now needs action")
        elif (a["stage"], a["body"]) != (was["stage"], was["body"]):
            out.append(f"{b} has moved on")
        elif a["hearing"] != was["hearing"] and a["hearing"]:
            out.append(f"{b}: its hearing changed")
    for b, was in before.items():
        h, now_at = was["hearing"], after.get(b)
        if now_at and (now_at["stage"], now_at["body"]) != (was["stage"], was["body"]):
            continue                                            # already said: it has moved on
        if h and (h.get("starts") or "") > iso and not (now_at and now_at["hearing"]):
            out.append(f"{b}: its hearing is no longer on the schedule")
    return out


def newsletter_due(now, made_today, changed):
    """Whether this update sends a newsletter (decided December 25, 2026): the day's first update sends one; the midday update
    sends a second only if something a reader must act on changed; the evening update sends none, as tomorrow's hearings go in
    the next morning's. made_today: newsletters already made today. -> (bool, reason in plain words)"""
    if now.time() >= RUNS[2]:
        return False, "the evening update sends no newsletter; tomorrow's hearings go in the morning's"
    if not made_today:
        return True, "the day's newsletter"
    if made_today > 1:
        return False, "two newsletters have already gone out today"
    if now.time() < RUNS[1]:
        return False, "today's newsletter has already been made"
    if not changed:
        return False, "nothing readers must act on has changed since today's newsletter"
    return True, "a second newsletter, because " + "; ".join(changed)
