"""The Land of Action bulletin and master list page, as Markdown for a Ghost Markdown card.

Facts come from the tracker. Recommendations, reasons and talking points come only from the master list.
"""
import datetime as dt
import re

from .news import OUTLETS
from .position import FLOOR
from .status import imminent
from .times import session, show


def E(s):
    """Text from the Legislature or the master list, made safe for Markdown: it can never become a link, a heading,
    a list or emphasis, and stays on one line."""
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    s = re.sub(r"([\\`*_\[\]<>|#~])", r"\\\1", s)
    return re.sub(r"^(\d+)\.(?=\s)|^([-+])(?=\s)", lambda m: f"{m[1]}\\." if m[1] else f"\\{m[2]}", s)


def U(url):
    """A link address that cannot break out of Markdown's parentheses."""
    return str(url or "").strip().replace(" ", "%20").replace("(", "%28").replace(")", "%29")


CHAMBER = {"H": "House", "S": "Senate"}
PARTY = {"D": "D", "R": "R", "Democratic": "D", "Republican": "R"}
NOTHING = "Nothing since the last bulletin."
SIDE = {"support": "Support", "oppose": "Oppose"}


def a(url, text):
    return f"[{E(text)}]({U(url)})"


BR = "\\\n"     # a line break inside a paragraph (a backslash at the end of the line), so rows sit close together


def field(label, rows, bullets=True):
    """One field as one paragraph: the label in bold, then the rows, each on its own line. Separate paragraphs and list
    items each get the theme's spacing, which made the bulletin long. Several rows get a bullet each, unless bullets is
    False."""
    if len(rows) == 1 or not bullets:
        return f"**{label}:** " + BR.join(rows)
    return f"**{label}:**" + "".join(f"{BR}• {r}" for r in rows)


def number(b):
    """HB99 -> HB 99"""
    return re.sub(r"(?<=\D)(?=\d)", " ", b)


def legiscan(b, year):
    return f"https://legiscan.com/NM/bill/{b}/{year}"


def title(bill, entry):
    return entry["short_title"] or bill["title"]


def contact(seat, ref):
    l, site = ref["legislators"].get(seat), ref["site"]
    if not l:
        return f"{CHAMBER[seat[0]]} District {seat[1:]}: seat changed hands; call {site['switchboard'][seat[0]]}"
    phone = l["phone"] or f"{site['switchboard'][seat[0]]} (switchboard)"
    return f"{'Rep.' if seat[0] == 'H' else 'Sen.'} {E(l['name'])} ({PARTY.get(l['party'], '?')}), {phone}, {a('mailto:' + l['email'], l['email']) if l['email'] else 'no email on file'}"


def committee_name(code, ref):
    return ref["committees"].get(code, {}).get("name", code)


def journey(item):
    """The bill's whole route as (label, state) steps. state: done, now, next, stopped."""
    b, p = item["bill"], item["position"]
    home = CHAMBER[b["id"][0]]
    away = "House" if home == "Senate" else "Senate"
    kind, stage = b["type"], p["stage"]
    steps = ["Filed", f"{home} committees", f"{home} vote"]
    if kind not in ("M", "R"):
        steps += [f"{away} committees", f"{away} vote"]
    steps += {"B": ["Governor"], "JR": ["Statewide vote"]}.get(kind, [])
    second = p["chamber"] is not None and CHAMBER[p["chamber"]] != home
    here = {"filed": 3 if second else 0, "screening": 1, "committee": 3 if second else 1, "tabled": 4 if second else 2,
            "floor": 4 if second else 2, "concurrence": 4, "conference": 4, "governor": 5, "voters": 5}.get(stage)
    if stage != "done":
        return [(s, "done" if i < (here or 0) else "now" if i == here else "next") for i, s in enumerate(steps)]
    if p["note"] in ("became law", "signed", "passed", "sent to voters"):
        steps[-1] = "Signed into law" if p["note"] == "became law" else steps[-1]
        return [(s, "done") for s in steps]
    if p["note"] in ("vetoed", "pocket vetoed"):
        return [(s, "done") for s in steps[:-1]] + [("Vetoed", "stopped")]
    # Where it stopped: the last committee or chamber named before the session ended.
    last = re.findall(r"\b([HS])([A-Z]{2,4})\b", b.get("ended_at") or b.get("action_text", "").replace("API", ""))
    end = 1
    if last:
        end = (3 if CHAMBER[last[-1][0]] != home else 1) + (1 if last[-1][1] in FLOOR | {"TBL"} else 0)
    return [(s, "done" if i < end else "stopped" if i == end else "next") for i, s in enumerate(steps)]


MARK = {"done": "✓ {}", "now": "**▶ {}**", "next": "{}", "stopped": "**✗ {}**"}


def journey_md(item):
    """The named path, the current step in bold with ▶, finished steps ticked, a stop crossed."""
    return " → ".join(MARK[s].format(label) for label, s in journey(item))


def standing(item, ref):
    """One plain sentence or two: who has the bill, and what happens next."""
    b, p = item["bill"], item["position"]
    stage, here = p["stage"], p["chamber"]
    body = CHAMBER.get(here, "")
    if stage == "done":
        return {"became law": "The governor signed it. It is now law.", "vetoed": "The governor vetoed it.",
                "pocket vetoed": "The governor did not sign it, so it did not become law.", "sent to voters": "It passed and goes to a statewide vote.",
                "signed": "It passed. No further steps.", "passed": "It passed. No further steps.",
                "replaced by a substitute": "It was replaced by another version."}.get(p["note"], "The session ended before it passed, so it is dead for this year.")
    if stage == "governor":
        return "Both the House and Senate passed it. The governor now decides whether to sign or veto it."
    if stage == "voters":
        return "Both the House and Senate passed it. It goes to a statewide vote."
    if stage == "concurrence":
        return f"Both chambers passed it, but in different versions. The {body} must now accept or reject the other chamber's changes."
    if stage == "conference":
        return "Both chambers passed it, but in different versions. House and Senate negotiators are working out one version."
    if stage == "floor":
        return f"It has cleared its {body} committees and is waiting for a vote of the full {body}."
    if stage == "tabled":
        return f"The {body} set it aside (\"tabled\" it). It moves only if members vote to take it up again."
    if stage == "filed":
        return f"It is waiting to be assigned to {body} committees."
    if stage == "screening":
        first = p["ahead"][:1]
        return "It is being checked and routed to committees. No vote on its merits yet." + (f" {committee_name(first[0], ref)} should hear it first." if first else "")
    if stage != "committee":
        return "It is between steps; the official record has not caught up."
    path = [c for c in (b["referrals_h"] if here == "H" else b["referrals_s"]).split("/") if c.strip() and c != "SCC"]
    text = f"The {committee_name(p['body'], ref)} Committee decides next."
    if p["body"] in path:
        n, i = len(path), path.index(p["body"]) + 1
        text += (f" It is the only {body} committee for this bill." if n == 1 else f" It is the {['first', 'second', 'third', 'fourth'][i - 1]} of {n} {body} committees.")
        text += f" If it passes, it goes to {committee_name(path[i], ref)}." if i < n else f" If it passes, the full {body} votes."
    return text


def tallies(bill, ref):
    """Recorded votes so far, committee and floor."""
    out = [f"{committee_name(c, ref)} {v}" for c, v in re.findall(r"(\w+) \((\d+-\d+)\)", bill.get("votes", "")) if c != "SCC"]
    return out + [f"full {CHAMBER[c]} {v}" for c, v in re.findall(r"PASSED/([HS])(?:/\w+)? \((\d+-\d+)\)", bill.get("action_text", ""))]


def whats_new(b, events, item):
    say = {"new": "It was filed.", "amended": "Its text changed (amended or substituted).", "hearing_added": "A hearing was scheduled.",
           "hearing_changed": "The hearing time or place changed.", "hearing_dropped": "Its hearing was taken off the schedule.", "moved": "It moved to a new step.",
           "listed": "Land of Action added it to the master list."}
    out = [say.get(k) or n for x, k, o, n in events if x == b and (k in say or k == "note")]
    if item.get("heard"):
        out.append("It was on today's hearing schedule. The result is not in the official record yet.")
    return list(dict.fromkeys(out)) or [NOTHING]


def coverage(entry, now, unread=()):
    """One line per outlet, every time, so a gap is visible. Only stories published by the bulletin's date."""
    day, out = now.date().isoformat(), []
    links = [l for l in entry["links"] if (l["date"] or "") <= day]
    for name, domain in OUTLETS:
        mine = sorted((l for l in links if domain in l["url"]), key=lambda l: l["date"] or "", reverse=True)[:2]
        out.append(f"**{name}:** " + ("; ".join(a(l["url"], l["title"]) + (f" ({_date(l['date'])})" if l["date"] else "") for l in mine) or ("could not be fully checked today" if name in unread else "nothing found on this bill")))
    rest = [l for l in links if not any(d in l["url"] for _, d in OUTLETS)]
    return out + [a(l["url"], l["title"]) for l in rest]


def _date(iso):
    d = dt.date.fromisoformat(iso)
    return d.strftime("%b %-d, %Y")


def switchboard(code, ref):
    """Who to call when the committee's own page could not be read."""
    return f"Call the {CHAMBER[code[0]]} switchboard, {ref['site']['switchboard'][code[0]]}, and ask for the committee."


def members(code, ref):
    """A committee's members with phone and email, chair first."""
    c = ref["committees"].get(code)
    if not c:
        return [f"The member list could not be read today. {switchboard(code, ref)}"]
    role = {c["chair"]: "Chair: ", c["vice"]: "Vice chair: "}
    return [role.get(d, "") + contact(d, ref) for d in c["seats"]]


def governor_note(now):
    """How long the governor has. Bills reaching the governor in the session's last three days, or after it, have until
    20 days after it ends; earlier ones have 3 days, Sundays excepted."""
    _, ends, last = session(now.year)
    if now.date() >= ends - dt.timedelta(3):
        return f"The governor has until {long_date(last)} to act."
    return "The governor has 3 days (Sundays excepted) to act."


def stuck(item, entry):
    """Days without a hearing, if that is a problem for us. A stalled bill we oppose is good news, not a call to make."""
    return item.get("stalled") if entry["recommendation"] == "support" else None


def needs_action(item, entry):
    return imminent(item) or bool(stuck(item, entry))


def snapshot(entries, items):
    """What a bulletin asks readers to act on, as plain data, to tell later whether anything changed:
    {bill: {"stage", "body", "hearing": {"committee", "starts", "room"} or None, "imminent"}}. Stalled days are left out."""
    live = {i["bill"]["id"]: i for i in items}
    out = {}
    for b, e in entries.items():
        i = live.get(b)
        if i and i["position"]["stage"] != "done" and needs_action(i, e):
            h = i["hearing"]
            out[b] = {"stage": i["position"]["stage"], "body": i["position"]["body"], "imminent": imminent(i),
                      "hearing": {k: h.get(k) for k in ("committee", "starts", "room")} if h else None}
    return out


def calls(item, entry, ref, now):
    """The phone calls to make, given the bill's step and the recommendation."""
    p, yes, site = item["position"], entry["recommendation"] == "support", ref["site"]
    stage, seat = p["stage"], p["chamber"]
    vote, b = ("yes" if yes else "no"), number(item["bill"]["id"])
    own = f"{a(site['find_legislator_url'], 'your own ' + {'H': 'representative', 'S': 'senator'}.get(seat, 'legislators'))}"
    leaders = [f"{role}: {contact(d, ref)}" for role, d in ref["leaders"].get(seat, [])]
    com = committee_name(p["body"], ref)
    if stage == "committee" and item["hearing"]:
        return [f"**{E(com)} members**, before the hearing: ask them to vote **{vote}** on {b}. If {own} is on this list, start there." + "".join(f"{BR}– {m}" for m in members(p['body'], ref))]
    if stage == "committee" and item.get("heard"):
        return [f"No calls needed until the result is posted. The committee took up {b} today."]
    if stage == "committee":
        chair = ref["committees"].get(p["body"], {}).get("chair")
        ask = f"ask for a hearing on {b}" if yes else f"say you oppose {b} and do not want it to advance"
        out = [f"**Committee chair**, who decides what is heard: {ask}. {contact(chair, ref) if chair else switchboard(p['body'], ref)}"]
        return out + ([f"**{own.replace('[your own', '[Your own')}**: if they sit on this committee, ask them to press for a hearing too."] if stuck(item, entry) else [])
    if stage in ("floor", "concurrence"):
        ask = "bring it to a vote" if yes else "not bring it to a vote"
        out = [f"**{own}**: ask for a **{vote}** vote on {b}."]
        return out + ([f"**Chamber leaders**: ask them to {ask}. " + "; ".join(leaders)] if leaders and stage == "floor" else [])
    if stage == "governor":
        return [f"**The governor**: ask for {b} to be **{'signed' if yes else 'vetoed'}**. {site['governor_phone']} or {a(site['governor_url'], 'online')}. {governor_note(now)}"]
    if stage == "tabled" and yes:
        return [f"**{own}**: ask for {b} to be taken up again."]
    if stage == "done":
        return ["No calls needed."]
    if stage in ("filed", "screening"):
        return ["No calls needed yet. We will list numbers once a committee has the bill."]
    return ["No calls needed today."]


def attend(item, ref):
    h, stage = item["hearing"], item["position"]["stage"]
    if not h and item.get("heard"):
        return ["It was heard today. No other hearing is scheduled yet."]
    if not h:
        return [{"committee": "No hearing is scheduled yet. Schedules often come out only a day ahead.", "governor": "No more hearings. The Legislature has finished with it.",
                 "floor": "The public can watch a floor vote from the gallery or online, but cannot speak.", "done": "No more hearings."}.get(stage, "No hearing is scheduled yet.")]
    d = item["deadlines"]
    start = h["starts"] and dt.datetime.fromisoformat(h["starts"])
    after_floor = re.search("floor|session", h["time_text"], re.I)
    if start:
        when, timing = show(start), []
        if h["floating"]:
            when += " or later, after the floor session" if after_floor else " or when the chair calls it"
    else:
        when = dt.date.fromisoformat(h["date"]).strftime("%a %b %-d")
        usual = ref["committees"].get(h["committee"], {}).get("start")
        timing = [("It starts after the floor session." if after_floor else "It starts when the chair calls it.") if h["floating"]
                  else "The time for this hearing is not posted yet."]
        if usual:
            timing[0] += f" This committee usually starts at {dt.time.fromisoformat(usual).strftime('%-I:%M %p')}."
    place = (f"Room {h['room']}" if str(h["room"]).isdigit() else h["room"]) if h["room"] else "room not posted"
    if "room" in h.get("assumed", ()):
        place += " (usual room, not confirmed)"
    zoom = a(h["zoom"], "join by Zoom") + (" (usual link, not confirmed)" if "zoom" in h.get("assumed", ()) else "") if h["zoom"] else "no Zoom link posted yet"
    out = [f"{E(when)}, {E(place)} at the Capitol, or {zoom}.", *timing]
    shut = {"closed": " (closed)", "closing": " (before our next update)"}
    if d.get("signup"):
        out.append(f"To speak, sign up by {show(d['signup'][0])}{shut.get(d['signup'][1], '')}.")
    if d.get("email"):
        state = d["comment"][1] if d["comment"] else "open"
        out.append(f"To comment in writing, email {a('mailto:' + d['email'], d['email'])} before the hearing{shut.get(state, '')}.")
    return out + [instructions(h)]


def instructions(h):
    """Where the committee's own rules for speaking and written comments are: on its posted schedule."""
    if h["source"].startswith("http"):
        return f"The committee’s rules for speaking and written comments are on {a(h['source'], 'its posted schedule')}."
    return "The committee’s rules for speaking and written comments will be on its schedule, usually posted the day before."


def script(entry, item):
    """The opening line every caller can use; the editors' points follow it."""
    b, p = number(item["bill"]["id"]), item["position"]
    if p["stage"] == "done":
        return "No calls needed."
    if stuck(item, entry):
        return f"“Hello, my name is \\_\\_\\_ and I live in \\_\\_\\_. I’m calling to ask you to give {b}, {E(title(item['bill'], entry))}, a hearing before the session ends.”"
    ask = {"governor": f"{'sign' if entry['recommendation'] == 'support' else 'veto'} {b}"}.get(p["stage"], f"vote {'yes' if entry['recommendation'] == 'support' else 'no'} on {b}")
    return f"“Hello, my name is \\_\\_\\_ and I live in \\_\\_\\_. I’m calling to ask you to {ask}, {E(title(item['bill'], entry))}.”"


def entry_md(item, entry, events, ref, now, unread=()):
    """The same nine fields for every bill, in the same order. An empty one says so."""
    b = item["bill"]["id"]
    todo = lambda what: f"*\\[Editors: {what} needed\\]*"
    over = item["position"]["stage"] == "done"
    votes = tallies(item["bill"], ref)
    points = [script(entry, item)] + ([] if over else [E(x) for x in entry["talking_points"]] or [todo("talking points")])
    fields = [
        ("What it does", [E(entry["what_it_does"]) if entry["what_it_does"] else todo("plain-English description")]),
        ("Where it is", [journey_md(item), (f"**Stalled: {stuck(item, entry)} days without a hearing.** " if stuck(item, entry) else "") + E(standing(item, ref)) + (f" Votes so far: {E('; '.join(votes))}." if votes else "")]),
        ("What’s new", [E(" ".join(whats_new(b, events, item)))]),
        ("Calls to make", calls(item, entry, ref, now)),
        ("Attend or comment", attend(item, ref)),
        ("Talking points", points),
        ("Why we " + entry["recommendation"] + " it", [E(w) for w in entry["why"]] or [todo("reasons")]),
        ("Sponsors", sponsors(item["bill"], entry, ref) or ["Not listed yet."]),
        ("In the news", coverage(entry, now, unread))]
    out = [f"### {a(legiscan(b, now.year), number(b))}: {E(title(item['bill'], entry))} — {SIDE[entry['recommendation']]}"]
    out += [field(label, rows, label not in ("What it does", "Where it is", "What’s new")) for label, rows in fields]
    return "\n\n".join(out)


def act_by(item):
    d = item["deadlines"]
    ends = [x[0] for x in (d.get("signup"), d.get("comment")) if x and x[1] != "closed"]
    return show(min(ends)) if ends else "As soon as you can"


def now_at(item):
    """Where a bill is, in a word or two: the current step of its path, or how it ended."""
    p = item["position"]
    if p["stage"] == "done":
        return {"became law": "Signed into law", "vetoed": "Vetoed", "pocket vetoed": "Vetoed", "sent to voters": "Passed, goes to voters",
                "signed": "Passed", "passed": "Passed", "replaced by a substitute": "Replaced"}.get(p["note"], "Died")
    return next((label for label, s in journey(item) if s == "now"), "Between steps")


DIVIDER = "---"     # a line after each bill. Its yellow is set in Ghost: the newsletter's divider colour, and the page's own style


def glance(rows, year=None):
    """A small table for the top of the bulletin and the master list page: one line a bill, in the order of the entries below.
    No links to the entries: Ghost dropped the anchors, and email programs do not follow links within a message.
    With a year (the bulletin), number and title are one link to the bill's LegiScan page: an email shows links in the newsletter's
    link colour, the site's green, and nothing else in Markdown can colour text. Without (the master list page), number and title
    are bold separately, so the page's style in Ghost can colour the title alone."""
    name = lambda b, e: (f"**{a(legiscan(b['id'], year), number(b['id']) + ' ' + title(b, e))}**" if year else
                         f"**{number(b['id'])}** **{E(title(b, e))}**")
    act = lambda i, e: act_by(i) if i["position"]["stage"] != "done" and needs_action(i, e) else "No action needed"
    body = [f"| {name(i['bill'], e)} | {SIDE[e['recommendation']]} | {now_at(i)}{' (stalled)' if stuck(i, e) else ''} | {act(i, e)} |"
            for i, e in rows]
    return "\n".join(["| Bill | Position | Now at | Act by |", "|---|---|---|---|", *body])


ONES = "No One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen Fourteen Fifteen Sixteen Seventeen Eighteen Nineteen".split()
TENS = "Twenty Thirty Forty Fifty Sixty Seventy Eighty Ninety".split()


def spelled(n):
    """2 -> Two, 21 -> Twenty-One. Numbers from 100 stay as digits."""
    return ONES[n] if n < 20 else str(n) if n > 99 else TENS[n // 10 - 2] + (f"-{ONES[n % 10]}" if n % 10 else "")


def long_date(now):
    return now.strftime("%B %-d, %Y")


def heading(now, n):
    return f"{long_date(now)}. {spelled(n)} {'Bill Needs' if n == 1 else 'Bills Need'} Action"


def bulletin(entries, items, events, ref, now, sources=(), unread=()):
    """-> (heading, markdown). Only bills that need action: soonest first, then stalled ones. The rest are on the master list page."""
    live = {i["bill"]["id"]: i for i in items}
    active = [(live[b], e) for b, e in entries.items() if b in live and live[b]["position"]["stage"] != "done"]
    hot = sorted((x for x in active if needs_action(*x)), key=lambda x: (bool(stuck(*x)), (x[0]["hearing"] or {}).get("starts") or "9999"))
    rest = len(active) - len(hot)
    others = f" {spelled(rest)} other active bill{' needs' if rest == 1 else 's need'} no action today; see the {a(ref['site']['master_list_url'], 'master list')}." if rest else ""
    out = [f"As of {show(now)}.{others}"]
    bad = [s["name"] for s in sources if s["status"].startswith("failed")]
    if bad:
        out.append(f"**Some official sources could not be read ({E(', '.join(bad))}). Check times before you go.**")
    if hot:
        out += [glance(hot, now.year), "Scroll down for actions you should take on each bill."]
    for i, e in hot:
        out += [entry_md(i, e, events, ref, now, unread), DIVIDER]
    return heading(now, len(hot)), "\n\n".join(out)


def action_status(item, entry, now):
    """The master list's one-line answer to: do I need to do anything about this bill?"""
    if item["position"]["stage"] == "done":
        return "Finished. No Action Needed."
    if stuck(item, entry):
        return f"Action Needed: stalled {stuck(item, entry)} days without a hearing"
    if not imminent(item):
        return f"No Action Needed as of {long_date(now)}"
    by = act_by(item)
    return "Action Needed " + (f"by {by}" if by[0:2] != "As" else "as soon as you can")


def sponsors(bill, entry, ref):
    """Lead sponsor first, with party, email and official page."""
    people = bill.get("people", [])
    lead = entry["bill_manager"] or (people[0]["name"] if people else "")
    rows = [f"**Lead: {E(lead)}**"] if entry["bill_manager"] and not any(lead == p["name"] for p in people) else []
    for p in sorted(people, key=lambda p: p["name"] != lead):
        l = ref["legislators"].get(p["seat"])
        mail = f", {a('mailto:' + l['email'], l['email'])}" if l and l["email"] else ""
        phone = f", {l['phone']}" if l and l["phone"] else ""
        text = f"{a('https://www.nmlegis.gov/Members/Legislator?SponCode=' + p['code'], p['name'])} ({p['party']}){phone}{mail}"
        rows.append(f"**Lead:** {text}" if p["name"] == lead else text)
    return rows


def master_page(entries, items, ref, now, unread=(), events=()):
    """The full reference page: a table of every bill, then one section per bill, both in bill order."""
    live, year = {i["bill"]["id"]: i for i in items}, now.year
    out = [f"Updated {show(now)}."]
    order = lambda b: (b[0], re.sub(r"\d", "", b), int(re.sub(r"\D", "", b)))
    listed = [b for b in sorted(entries, key=order) if b in live]
    if listed:
        out += [glance([(live[b], entries[b]) for b in listed]), "*See below for details on each bill.*"]
    for b in listed:
        e, item = entries[b], live[b]
        bill = item["bill"]
        fresh = whats_new(b, events, item)
        status = standing(item, ref)
        votes = tallies(bill, ref)
        out += [f"## {a(legiscan(b, year), number(b))}: **{E(title(bill, e))}**",
                f"**{action_status(item, e, now)}**{BR}Recommendation: **{SIDE[e['recommendation']]}**",
                field("Where it is", [journey_md(item), E(status) + (f" Votes so far: {E('; '.join(votes))}." if votes else "")], False)]
        if fresh != [NOTHING]:
            out.append(field("What’s new", [E(" ".join(fresh))]))
        if e["what_it_does"]:
            out.append(field("What it does", [E(e["what_it_does"])]))
        if e["why"]:
            out.append(field(f"Why we {e['recommendation']} it", [E(w) for w in e["why"]]))
        out.append(field("Sponsors", sponsors(bill, e, ref) or ["Not listed yet."]))
        out += [field("News and analysis", coverage(e, now, unread)), DIVIDER]
    return "\n\n".join(out)


def page(title_, body):
    """The whole file. The first line, the title, becomes the Ghost post's title; the rest goes into a Markdown card."""
    return f"# {title_}\n\n{body}\n"
