"""Plain-text digest and JSON feeds. Rendering only: no decisions are made here."""
import datetime as dt
import json
import re

from .times import show

MARK = {"closing": " [DUE BEFORE NEXT UPDATE]", "closed": " [CLOSED]", "open": ""}


def due(a):
    return f"by {show(dt.datetime.fromisoformat(a['deadline']) if isinstance(a['deadline'], str) else a['deadline'])}" if a["deadline"] else "no fixed deadline"


def person(d, ref):
    l = ref["legislators"].get(d)
    if not l:
        return f"{d}: seat changed hands; new member not in the roster source yet"
    return f"{'Rep.' if d[0] == 'H' else 'Sen.'} {l['name']} ({d}) {l['email'] or ''} {l['phone'] or ''}".strip()


def where(i, ref):
    p, h = i["position"], i["hearing"]
    name = ref["committees"].get(p["body"], {}).get("name", {"H": "House floor", "S": "Senate floor", "GOV": "Governor"}.get(p["body"], p["body"]))
    if not h:
        return {"floor": f"{name}, up for a full vote, time not posted", "concurrence": f"{name}, vote on the other chamber's changes, time not posted",
                "governor": "On the governor's desk"}.get(p["stage"], f"{name} ({p['stage']}; no hearing posted)")
    t = dt.datetime.fromisoformat(h["starts"]) if h["starts"] else None
    slip = "" if not h["floating"] else " or later, after the floor session" if re.search("floor|session", h["time_text"], re.I) else " or when the chair calls it"
    if t:
        when = show(t) + slip
    else:
        start = ref["committees"].get(h["committee"], {}).get("start")
        day = dt.date.fromisoformat(h["date"]).strftime("%a %b %-d")
        usual = f" (this committee usually starts at {dt.time.fromisoformat(start).strftime('%-I:%M %p')})" if start else ""
        when = f"{day}, {h['time_text'] or 'time not posted yet'}{usual}"
    room = h["room"] and (h["room"] if not h["room"].isdigit() else f"Room {h['room']}")
    if "room" in h.get("assumed", ()):
        room += " (usual room, not yet confirmed)"
    return f"{name}, {when}, {room or 'room not posted yet'}"


def action_lines(acts, ref, mine, rules=True):
    out = []
    for a in acts:
        who = ""
        if a["scope"] == "district":
            yours = [d for d in a["districts"] if d in mine]
            if mine and not yours:
                continue
            who = ": " + "; ".join(person(d, ref) for d in yours) if yours else f" (districts {', '.join(a['districts']) or 'not assigned yet'})"
        if a["how"].get("chair_district"):
            who = ": " + person(a["how"]["chair_district"], ref)
        out.append(f"- **{a['text']}**{who}. {due(a)[0].upper() + due(a)[1:]}{MARK[a['status']]}")
        extra = [f"{k.capitalize()}: {v}" for k, v in a["how"].items() if v and k in ("zoom", "email")]
        out += [f"  - {x}" for x in ("; ".join(extra), a["note"]) if x]
        if rules and a["rules"] and a["kind"] in ("speak", "ask_chair"):
            r = a["rules"]
            out.append(f"  - Committee rules on file ({r['as_of'] or 'none'}; confirm for this session):")
            out += [f"    - {l}" for l in r["lines"]]
    return out


def link(i):
    b = i["bill"]
    return f"[{b['id']}]({b['url']}) {b['title']}"


def block(i, ref, mine=()):
    """One bill on its own."""
    names = {t["id"]: t["name"] for t in ref["topics"]}
    out = [f"### {i['bill']['id']} {i['bill']['title']}", where(i, ref), "",
           f"Topics: {', '.join(names[t] for t in i['topics']) or 'not tagged yet'}"]
    if i["bill"]["sponsors"]:
        out.append(f"Sponsors: {'; '.join(i['bill']['sponsors'])}")
    return "\n".join(out + [f"Official page: {i['bill']['url']}", ""] + action_lines(i["actions"], ref, mine)) + "\n"


def by_topic(items, ref, picks):
    """[(topic name, items)]. Each bill appears once, under the first of its topics the reader picked."""
    names = {t["id"]: t["name"] for t in ref["topics"]}
    order = [t for t in names if picks is None or t in picks]
    home = lambda i: next((t for t in i["topics"] if t in order), None)
    out = [(names[t], [i for i in items if home(i) == t]) for t in order]
    loose = [i for i in items if home(i) is None]
    return [g for g in out + [("Not tagged yet", loose)] if g[1]]


def instructions(items, ref, mine):
    """How to take part, once per hearing or vote, with that committee's rules."""
    groups = {}
    for i in items:
        groups.setdefault(where(i, ref), []).append(i)
    out = []
    for place, g in groups.items():
        out += [f"### {place}", "", f"Bills: {', '.join(i['bill']['id'] for i in g)}", "",
                *action_lines(g[0]["actions"], ref, mine), ""]
    return out


def digest(f, districts, ref, now, sources=(), picks=None):
    names = {t["id"]: t["name"] for t in ref["topics"]}
    line = lambda i: f"- {link(i)}. {where(i, ref)}"
    bad = [s["name"] for s in sources if s["status"].startswith("failed")]
    out = [f"# {' and '.join(districts)}: {show(now)}", ""]
    if bad:
        out += [f"**Some sources could not be read: {', '.join(bad)}. Hearings below may be out of date.**", ""]
    out += ["Your legislators:"] + [f"- {person(d, ref)}" for d in districts]
    out += ["", "Your topics: " + (", ".join(names[p] for p in names if p in picks) if picks else "all"), ""]

    out += [f"## In your topics ({len(f['decides']) + len(f['open'])})", ""]
    mine = {i["bill"]["id"] for i in f["decides"]}
    groups = by_topic(f["decides"] + f["open"], ref, picks)
    if not groups:
        out += ["Nothing is scheduled in your topics right now.", ""]
    for name, items in groups:
        out += [f"### {name}", ""]
        for title, part in (("Your legislator votes next:", [i for i in items if i["bill"]["id"] in mine]),
                            ("Open to anyone; your legislators do not vote at this step:", [i for i in items if i["bill"]["id"] not in mine])):
            if part:
                out += [title, *map(line, part), ""]
    if picks:
        out += [f"## Outside your topics: your legislator votes next ({len(f['outside'])})", ""]
        for name, items in by_topic(f["outside"], ref, None):
            out += [f"### {name}", "", *map(line, items), ""]
        if not f["outside"]:
            out += ["None right now.", ""]
    now_items = f["decides"] + f["open"] + f["outside"]
    if now_items:
        out += ["## How to take part", ""] + instructions(now_items, ref, districts)
    for key, title in (("waiting", "In your topics, before your legislator's committee with no hearing posted"),
                       ("later", "In your topics, headed to your legislator later")):
        if f[key]:
            out += [f"## {title} ({len(f[key])})", "", *(f"- {link(i)}" for i in f[key]), ""]
    return "\n".join(out) + "\n"


def _when(iso):
    return dt.datetime.fromisoformat(iso) if isinstance(iso, str) else iso


def _still(a):
    return "" if a["status"] == "open" else MARK[a["status"]]


def _short(i, ref):
    """'House Judiciary, Mon 1:30 PM': the full details sit once under How to weigh in."""
    h = i["hearing"]
    if not h:
        return where(i, ref)
    day = _when(h["starts"]).strftime("%a %-I:%M %p") if h["starts"] else dt.date.fromisoformat(h["date"]).strftime("%a") + ", time not posted"
    return f"{ref['committees'].get(h['committee'], {}).get('name', h['committee'])}, {day}"


def _signup(i):
    """The sign-up cutoff, when a committee sets one ahead of the hearing."""
    a = next((a for a in i["actions"] if a["kind"] == "speak"), None)
    start = i["hearing"] and _when(i["hearing"]["starts"])
    return f"sign up to speak {due(a)}{_still(a)}" if a and a["deadline"] and start and _when(a["deadline"]) < start else ""


def compact_rules(code, rules):
    """A committee's rules without repeating the contact details printed beside them."""
    r = rules.get(code)
    if not r:
        return "Committee rules: none on file. Ask the session switchboard, 505-986-4300."
    s, w, m = r["speak"], r["written"], r.get("materials")
    parts = [s["how"]] if s.get("signup_hours") or code in ("SFC", "SCONC") else []
    if w.get("word_limit"):
        parts.append(f"Written comments: up to {w['word_limit']} words.")
    if w.get("note"):
        parts.append(w["note"])
    parts += [l + "." for l in r["time_limits"]]
    if m:
        parts.append(f"{m['applies_to'].capitalize()} are due {m['hours']} hours before.")
    if r["unpublished"]:
        parts.append(f"Not published: {', '.join(r['unpublished'])}.")
    year = "undated" if r["as_of"] == "undated" else f"from {r['as_of']}"
    return f"[Committee rules]({r['source']}) ({year}; confirm for this session): {' '.join(parts)}"


def weigh_in(items, ref, mine):
    """One compact entry per hearing or vote: who to contact, how to speak or write, that committee's rules."""
    groups, out = {}, []
    for i in items:
        groups.setdefault(where(i, ref), []).append(i)
    for place, g in groups.items():
        acts = {a["kind"]: a for a in g[0]["actions"]}
        out += [f"**{place}**  ", f"{', '.join(i['bill']['id'] for i in g)}", ""]
        for d in (d for d in mine if d in g[0]["vote_now"]):
            out.append(f"- Contact: {person(d, ref)}")
        if "speak" in acts:
            a = acts["speak"]
            cut = " sign up" if _signup(g[0]) else ""
            link_ = f"[Zoom]({a['how']['zoom']}) or in person" if a["how"].get("zoom") else "in person (no Zoom link posted yet)"
            out.append(f"- Speak: {link_};{cut} {due(a)}{_still(a)}")
        if "write" in acts:
            a = acts["write"]
            out.append(f"- Write: {a['how'].get('email') or 'no address on file'}, {due(a)}{_still(a)}")
            out.append(f"- {compact_rules(g[0]['hearing']['committee'], ref['rules'])}")
            if "usual Zoom" in (acts["speak"]["note"] or ""):
                out.append("- The Zoom link is the committee's usual one; this hearing's schedule is not posted yet.")
        out.append("")
    return out


def brief(f, districts, ref, now, sources=(), picks=None):
    """The short version, for email. -> (subject, text). Same feed as digest(), so the two always agree."""
    names = {t["id"]: t["name"] for t in ref["topics"]}
    votes = f["decides"] + f["outside"]
    ends = sorted(_when(a["deadline"]) for i in votes for a in i["actions"]
                  if a["deadline"] and a["status"] != "closed" and a["kind"] in ("contact_member", "speak"))
    plural = lambda n, w: f"{n} {w}{'' if n == 1 else 's'}"
    subject = f"{plural(len(votes), 'bill')} your legislators vote on next" if votes else "No votes scheduled for your legislators"
    if ends:
        subject += f"; first deadline {show(ends[0])}"
    out = [f"# {subject}", "", f"{' and '.join(districts)}, as of {show(now)}. Your topics: "
           + (", ".join(names[p] for p in names if p in picks) if picks else "all") + ".", ""]
    bad = [s["name"] for s in sources if s["status"].startswith("failed")]
    if bad:
        out += [f"**Some sources could not be read: {', '.join(bad)}. Hearings below may be out of date.**", ""]

    def listing(items, chosen):
        lines = []
        for name, part in by_topic(items, ref, chosen):
            lines += [f"**{name}**", "", *(f"- {link(i)}: {_short(i, ref)}" for i in part), ""]
        return lines
    out += [f"## Your legislator votes next, in your topics ({len(f['decides'])})", ""] + (listing(f["decides"], picks) or ["Nothing scheduled.", ""])
    if f["outside"]:
        out += [f"## Your legislator votes next, outside your topics ({len(f['outside'])})", ""] + listing(f["outside"], None)
    if votes:
        out += ["## How to weigh in", "", "Say which bill, whether you support or oppose it, why, and your name and town.", ""]
        out += weigh_in(sorted(votes, key=lambda i: str((i["hearing"] or {}).get("starts") or "9999")), ref, districts)

    groups = {}
    for i in f["open"]:
        groups.setdefault(where(i, ref), []).append(i)
    if groups:
        out += [f"## Also open to anyone, in your topics ({plural(len(f['open']), 'bill')})", "",
                "Your legislators do not vote at these steps, but you can still speak or write.", ""]
        out += [f"- {place}: {plural(len(g), 'bill')} ({', '.join('[' + i['bill']['id'] + '](' + i['bill']['url'] + ')' for i in g)})"
                + (f"; {_signup(g[0])}" if _signup(g[0]) else "")
                for place, g in groups.items()] + [""]
    return subject, "\n".join(out)


def write_feeds(items, feeds, events, topics, folder, now):
    """The seam for the future web app and email: one JSON per district plus everything.

    District files are not topic-filtered: each bill carries its topics, so the reader's picks are applied when sending."""
    (folder / "districts").mkdir(parents=True, exist_ok=True)
    plain = lambda o: o.isoformat() if isinstance(o, (dt.datetime, dt.date)) else str(o)
    save = lambda p, o: p.write_text(json.dumps(o, default=plain, ensure_ascii=False, indent=1), encoding="utf8")
    save(folder / "bills.json", {"as_of": now, "items": items})
    save(folder / "topics.json", topics)
    save(folder / "changes.json", {"as_of": now, "events": events})
    for d, f in feeds.items():
        save(folder / "districts" / f"{d}.json",
             {"as_of": now, "district": d, **{k: [{"bill": i["bill"]["id"], "topics": i["topics"]} for i in v] for k, v in f.items() if k != "outside"}})
