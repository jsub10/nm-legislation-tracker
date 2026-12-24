"""Turn a decision point into the actions open to residents, with that body's rules.

scope "district": only residents of `districts` have a legislator voting there.
scope "anyone":   open to every New Mexican (testimony, written comment, governor).
Wording never suggests a side.
"""
import datetime as dt

from .position import seats_at
from .times import show

INCLUDE = "Give the bill number, whether you support or oppose it, your reason, your name and your town."
ANY = "anyone"


def rule_card(code, rules):
    """The committee's own rules, their age and what it has not published."""
    r = rules.get(code)
    if not r:
        return {"lines": ["No published public-comment rules on file. Call the Senate or House switchboard: 505-986-4300."],
                "as_of": None, "source": None}
    lines = [r["speak"]["how"]]
    if r["speak"].get("signup_hours"):
        lines.append(f"Sign up to speak at least {r['speak']['signup_hours']} hour before the scheduled start.")
    if r["written"].get("word_limit"):
        lines.append(f"Written comments: up to {r['written']['word_limit']} words, to {r['written']['to']}.")
    else:
        lines.append(f"Written comments: {r['written']['to']}. No word limit published.")
    lines += r["time_limits"]
    if r.get("materials"):
        m = r["materials"]
        lines.append(f"{m['applies_to'].capitalize()}: {m['to']}, at least {m['hours']} hours before.")
    if r["unpublished"]:
        lines.append("Not published by the committee: " + ", ".join(r["unpublished"]) + ".")
    return {"lines": lines, "as_of": r["as_of"], "source": r["source"]}


def _act(kind, scope, text, deadline=None, districts=(), rules=None, how=None, note=None):
    return {"kind": kind, "scope": scope, "text": text, "deadline": deadline, "districts": list(districts),
            "rules": rules, "how": how or {}, "note": note}


def _hearing_actions(bill, h, seats, rules, now):
    start = dt.datetime.fromisoformat(h["starts"]) if h["starts"] else None
    r, card = rules.get(h["committee"], {}), rule_card(h["committee"], rules)
    mail = h["email"] or r.get("email")
    lead = (r.get("speak") or {}).get("signup_hours")
    early = (r.get("speak") or {}).get("priority_hours")
    due = start - dt.timedelta(hours=lead) if start and lead else start
    notes = []
    if not start:
        notes.append("Start time not posted yet; check the schedule.")
    if "zoom" in h.get("assumed", ()):
        notes.append("This is the committee's usual Zoom link; the schedule for this hearing is not posted yet.")
    elif not h["zoom"]:
        notes.append("No Zoom link posted yet; it appears on the committee schedule, usually the day before.")
    if h["floating"]:
        notes.append("The start may slip. Deadlines here use the earliest time.")
    if early and start:
        first = start - dt.timedelta(hours=early)
        notes.append(f"Sign up by {show(first)} for priority." if first > now else "The 24-hour priority sign-up has passed.")
    note = " ".join(notes) or None
    speak = _act("speak", ANY, "Speak at the hearing", due, rules=card, note=note,
                 how={"zoom": h["zoom"], "room": h["room"], "email": mail})
    write = _act("write", ANY, "Send the committee a written comment", start, rules=card,
                 how={"email": (r.get("written") or {}).get("to") or mail, "include": INCLUDE},
                 note=(r.get("written") or {}).get("note") or "Sending it the evening before gives members time to read it.")
    member = _act("contact_member", "district", "Contact your legislator, who votes on this at the hearing",
                  start, seats, how={"include": INCLUDE})
    return [member, speak, write]


def actions(bill, pos, hearing, ref, now):
    """All actions on one bill right now. `ref` holds committees, rules and districts."""
    stage, body = pos["stage"], pos["body"]
    seats = seats_at(body, ref["committees"], ref["districts"])
    if stage == "committee":
        if hearing:
            return _hearing_actions(bill, hearing, seats, ref["rules"], now)
        chair = ref["committees"].get(body, {}).get("chair")
        return [
            _act("contact_member", "district", "Tell your legislator, who sits on this committee, whether you want it heard",
                 None, seats, how={"include": INCLUDE}),
            _act("ask_chair", ANY, "Tell the committee chair whether you want a hearing; the chair sets the agenda",
                 None, how={"chair_district": chair, "include": INCLUDE}, rules=rule_card(body, ref["rules"]))]
    if stage in ("floor", "concurrence", "tabled"):
        text = {"floor": "Contact your legislator before the full-chamber vote",
                "concurrence": "Contact your legislator before the vote on the other chamber's changes",
                "tabled": "Tell your legislator whether you want this taken up again"}[stage]
        return [_act("contact_member", "district", text, None, seats, how={"include": INCLUDE},
                     note="The public cannot testify during a floor vote.")]
    if stage == "governor":
        return [_act("contact_governor", ANY, "Contact the governor before it is signed or vetoed", None,
                     how={"include": INCLUDE}, note=ref["session"].get("governor_note"))]
    if stage == "voters":
        return [_act("prepare", ANY, "This goes to a statewide vote; no legislative action is left")]
    if stage in ("filed", "screening"):
        first = pos["ahead"][:1]
        return [_act("contact_member", "district", "Your legislator is on the first committee likely to hear this", None,
                     seats_at(first[0], ref["committees"], ref["districts"]) if first else [], how={"include": INCLUDE})]
    return []


def status(act, now, next_run):
    """open / closing (due before the next update) / closed"""
    d = act["deadline"]
    return "open" if not d else "closed" if d <= now else "closing" if d <= next_run else "open"
