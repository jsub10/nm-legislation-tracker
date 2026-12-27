"""One update, start to finish: read the sources, compare with the last run, save, check the news, write the output.
The decisions live in status.py and the wording in bulletin.py; this module only connects them to the network and
the store."""
import datetime as dt
import json
import pathlib
import time

from . import alert, bulletin, committees, fetch, ghost, leginfo, mail, masterlist, news, schedule, status, store
from .times import MT

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def read_data(name):
    """One file from data/, without its notes: top-level keys that start with _ (_about, _example) are for people."""
    return {k: v for k, v in json.loads((DATA / name).read_text("utf8")).items() if not k.startswith("_")}


def reference(today, cache):
    """What the tracker knows besides the bills: committees (from the pages refresh_committees saved in cache),
    legislators serving today, this year's leaders, and the site settings."""
    site = read_data("site.json")
    live = [l for l in read_data("legislators.json")["legislators"] if l["start"] <= today.isoformat() <= l["end"]]
    pages = {c: cache / f"committee-{c}.html" for c in committees.CODES}
    return {"committees": {c: committees.parse(f.read_text("utf8", "replace"), c) for c, f in pages.items() if f.exists()},
            "legislators": {l["district"]: l for l in live}, "leaders": site["leaders"].get(str(today.year), {}), "site": site}


def master_list():
    return ROOT / "master-list.csv"


def mail_settings():
    return ROOT / "mail.json"


def ghost_settings():
    return ROOT / "ghost.json"


def alert_settings():
    return ROOT / "alerts.json"


def report_update(ok, output, now, alerts_path, mail_path, test=False, send=fetch.send_mail, secret=mail.password, check_in=fetch.check_in):
    """After an update: check in with the outside service and, if it failed, email the Mac's owner. A failed alert email turns the
    check-in into a failure, so the service sends the alert instead. -> (all went well, status lines)"""
    try:
        conf = alert.settings(alerts_path)
    except ValueError as e:
        return False, [f"failed: {e}"]
    mailed, said = True, []
    if test or not ok:
        try:
            m = mail.settings(mail_path)
            word, state = secret(m["from"])
            mailed = False
            if word is not None:
                mailed, state = send(alert.message(conf, m["from"], output, now, test), m["host"], m["port"], m["from"], word)
        except ValueError as e:
            mailed, state = False, f"failed: {e}"
        said.append(f"email sent to {', '.join(conf['to'])}" if mailed else f"email {state}")
    if not conf["check_in"]:
        return bool(mailed), said + ["no check-in: check_in is empty in alerts.json, so nobody is told if an update never runs"]
    arrived, state = check_in(conf["check_in"], bool(ok and mailed))
    return bool(mailed and arrived), said + [state if arrived else f"check-in {state}"]


def refresh_committees(now, cache, get=fetch.text, pause=0.5):
    """Download each committee's page, at most once a day. A page that fails, or lists no members, leaves the last good
    copy in place. -> source entry"""
    cache.mkdir(parents=True, exist_ok=True)
    read, kept, missing = 0, [], []
    for code in committees.CODES:
        path = cache / f"committee-{code}.html"
        if path.exists() and dt.datetime.fromtimestamp(path.stat().st_mtime, MT).date() == now.date():
            continue
        time.sleep(pause)
        markup, state = get(fetch.committee_url(code))
        try:
            committees.parse(markup or "", code)
        except ValueError:
            (kept if path.exists() else missing).append(f"{code} ({state if markup is None else 'no member list'})")
            continue
        part = path.with_suffix(".part")
        part.write_text(markup, encoding="utf8")
        part.replace(path)
        read += 1
    problems = [f"{what} {', '.join(codes)}" for what, codes in (("no page for", missing), ("last saved copy used for", kept)) if codes]
    state = ("failed: " if missing else "updated; ") + "; ".join(problems) if problems else "updated" if read else "unchanged"
    return {"name": "committee pages", "status": state, "url": fetch.committee_url("HJC").rsplit("=", 1)[0]}


def collect(now, cache):
    """Live sources. Missing pieces are reported, and yesterday's data is not mistaken for today's."""
    cache.mkdir(parents=True, exist_ok=True)
    sources, bills = [refresh_committees(now, cache)], None
    path, state, url = fetch.leginfo(now.year, cache)
    if path:
        bills = leginfo.bills(leginfo.unzip(path, cache))
    sources.append({"name": "bill database", "status": state, "url": url})
    hearings = []
    for s in fetch.schedules(now.date(), cache):
        warn = []
        if s["path"]:
            try:
                found, warn = schedule.parse(schedule.pdf_text(s["path"]), s["chamber"], s["url"])
                hearings += found
            except ValueError as e:
                s["status"] = f"failed: {e}"
                s["path"].unlink(missing_ok=True)   # download it afresh next time
        sources.append({"name": s["url"].rsplit("/", 1)[-1], "status": s["status"], "url": s["url"], "warnings": warn})
    return bills, schedule.dedupe(hearings), sources


def replay(accdb, schedules):
    """Saved files instead of downloads, for tests and for looking back at a past day.
    Raises ValueError or OSError when a schedule cannot be read."""
    bills = leginfo.bills(accdb) if accdb else {}
    hearings, sources = [], [{"name": "replay", "status": "updated", "url": accdb}]
    for f in map(pathlib.Path, schedules or []):
        text = schedule.pdf_text(f) if f.suffix == ".pdf" else f.read_text("utf8")
        url = fetch.schedule_url(f.stem + ".pdf")             # link readers to the official copy
        found, warn = schedule.parse(text, f.name[0].upper(), url)
        hearings += found
        sources.append({"name": f.name, "status": "updated", "url": str(f), "warnings": warn})
    if bills and hearings:
        # A finished session's database shows final outcomes. Take titles and sponsors from it, and place
        # each bill where the schedule had it that day. Bills with no hearing posted are left out.
        bills = {b: {**bills[b], "location": h["committee"], "action_text": "", "scheduled": "", "votes": "", "version": ""}
                 for h in hearings for b in h["bills"] if b in bills}
    return bills, schedule.dedupe(hearings), sources


def update(db, bills, pdf_hearings, ref, now, sources):
    """Merge sources, compare with the last run, save, evaluate. bills is None when the database could not be read.
    -> (items, events, hearings)"""
    # Bill numbers restart every session, so last year's HB1 must not be compared with this year's.
    same_year = store.load(db, "year", now.year) == now.year
    old_b, old_h = (store.load(db, "bills", {}), store.load(db, "hearings", [])) if same_year else ({}, [])
    bills = leginfo.remember_schedule(old_b, bills) if bills is not None else old_b
    usual = status.learn_usual(store.load(db, "usual", {}) if same_year else {}, pdf_hearings)
    hearings = schedule.merge(pdf_hearings, leginfo.hearings(bills, now.date(), "bill database"))
    hearings = status.fill_usual(hearings, usual, ref["committees"])
    if any(s["status"].startswith("failed") for s in sources):
        # A failed download must not look like a cancelled hearing.
        have = {(h["committee"], h["date"]) for h in hearings}
        hearings += [{**h, "stale": True} for h in old_h if (h["committee"], h["date"]) not in have]
    for h in hearings:
        bills = {**{b: leginfo.placeholder(b, h) for b in h["bills"]}, **bills}
    bills = status.remember_waits(old_b, bills, hearings, now.date())
    events = status.changes(old_b, bills, old_h, hearings, now.isoformat()) if old_b else []
    store.save(db, now.isoformat(), sources, bills, hearings, events, now.year, usual)
    return status.evaluate(bills, hearings, ref, now), events, hearings


def check_news(db, now, entries, since=None, get=fetch.text, pause=news.PAUSE, limit=news.MAX_PAGES):
    """Read the outlets and remember the stories that matter. A failure is recorded, and never stops an update.
    since: also read the archives from this date, opening every story. -> ({outlet: status}, {outlet: stories listed})"""
    old = {news.key(s["url"]): s for s in store.stories(db)}
    last_ok, searched = store.load(db, "news_last_ok", {}), set(store.load(db, "news_searched", []))
    found, outlets, done = news.collect(now, last_ok, [b for b in entries if b not in searched], since, get=get, pause=pause)
    # Keep what we already know about a story, unless we now have its real headline.
    fresh = {news.key(s["url"]): s for s in found}
    both = {k: old[k] if k in old and (s["archive"] or not old[k]["archive"]) else s for k, s in {**old, **fresh}.items()}
    opened, problem = news.open_pages(list(both.values()), get=get, pause=pause, limit=None if since else limit)
    both.update({news.key(s["url"]): s for s in opened})
    if problem:
        outlets[news.SFNM] = f"headlines read, some stories not opened: {problem}"
    store.save_stories(db, {news.key(s["url"]): s for s in news.keep(entries, both.values())})
    store.put(db, "news_status", outlets)
    store.put(db, "news_last_ok", {**last_ok, **{o: now.isoformat() for o, s in outlets.items() if s == "read" or s.startswith("headlines")}})
    store.put(db, "news_searched", sorted(searched | set(done)))
    return outlets, {o: sum(s["outlet"] == o for s in found) for o, _ in news.OUTLETS}


def publish(db, ref, now, folder, entries, problems=()):
    """Write the bulletin, the master list page and the editors' to-do list from the last update. Nothing is sent
    or posted here; send_draft emails them to the editor. -> (heading, (bulletin path, master list path), to-do lines)"""
    sure, maybe = news.match(entries, store.stories(db), now)
    entries = news.with_news(entries, sure)
    outlets = store.load(db, "news_status", {})
    unread = [o for o, _ in news.OUTLETS if outlets.get(o, "read") != "read"]
    bills = store.load(db, "bills", {})
    items = status.evaluate(bills, store.load(db, "hearings", []), ref, now)
    events = store.recent(db, now - dt.timedelta(hours=24))
    heading, body = bulletin.bulletin(entries, items, events, ref, now, store.last_sources(db), unread)
    snaps = store.load(db, "snapshots", {})
    store.put(db, "snapshots", dict(sorted({**snaps, f"bulletin-{now:%Y-%m-%d-%H%M}.md": bulletin.snapshot(entries, items)}.items())[-12:]))
    page = bulletin.master_page(entries, items, ref, now, unread, events)
    todo = [*problems, *masterlist.to_do(entries, set(bills), events), *news.to_check(entries, maybe),
            *(f"{o}: could not be read fully ({s})" for o, s in outlets.items() if s != "read")]
    folder.mkdir(parents=True, exist_ok=True)
    paths = folder / f"bulletin-{now:%Y-%m-%d-%H%M}.md", folder / "master-list.md"
    paths[0].write_text(bulletin.page(heading, body), encoding="utf8")
    paths[1].write_text(bulletin.page("Land of Action master list", page), encoding="utf8")
    (folder / "editors-to-do.md").write_text(bulletin.page("For the editors", "\n".join(f"- {t}" for t in todo) or "Nothing outstanding."),
                                             encoding="utf8")
    return heading, paths, todo


def send_draft(db, now, bulletin, settings_path, send=fetch.send_mail, secret=mail.password, newsletter=None):
    """Email one bulletin, with the master list page and the to-do list, to the editor in mail.json, and to no one
    else. -> status, such as "sent to editor@example.org" or "failed: ..."."""
    try:
        conf = mail.settings(settings_path)
    except ValueError as e:
        return f"failed: {e}"
    word, state = secret(conf["from"])
    if word is None:
        return state
    msg = mail.message(conf, bulletin, store.last_sources(db), store.load(db, "news_status", {}), now, newsletter)
    ok, state = send(msg, conf["host"], conf["port"], conf["from"], word)
    return f"sent to {', '.join(conf['to'])}" if ok else state


def ghost_session(settings_path, request, secret, clock):
    """Settings and a function that makes one signed Ghost request. -> (settings, call) or (None, failure status)"""
    try:
        conf = ghost.settings(settings_path)
    except ValueError as e:
        return None, f"failed: {e}"
    admin, state = secret(conf["site"])
    if admin is None:
        return None, state
    api = f"{conf['site']}/ghost/api/admin/"
    return conf, lambda method, path, body=None: request(method, api + path, ghost.token(admin, clock()), conf["version"], body)


def remember(db, name, post_id, state, clock, made=None):
    """Keep what was done with one bulletin in Ghost: its post, the latest known outcome and when the newsletter was made."""
    done = store.load(db, "ghost", {})
    made = (done.get(name) or {}).get("made") or (made or clock()).isoformat()
    store.put(db, "ghost", {**done, name: {"id": post_id, "state": state, "at": clock().isoformat(), "made": made}})


def page_photo(call, url):
    """The feature image editors chose for the master list page, for the newsletter to use too. -> (post fields, a note when it could
    not be read). The newsletter matters more than its photo, so a failure never stops it."""
    slug = ghost.page_slug(url)
    got, state = call("GET", f"pages/slug/{slug}/")
    page = ((got or {}).get("pages") or [{}])[0]
    if page.get("slug") != slug:
        return {}, f". It has no photo: the master list page could not be read ({state if not got else 'unexpected answer'})"
    return ghost.photo(page), ""


def send_newsletter(db, bulletin, settings_path, mode=None, when=None, request=fetch.ghost, secret=ghost.key,
                    clock=lambda: dt.datetime.now(dt.timezone.utc), wait=time.sleep, tries=10, resend=False, now=None, page_url=None):
    """Put one bulletin into Ghost as an email-only newsletter. mode "draft" stops at a draft for someone to finish and send
    in Ghost; mode "send" sends it now, or schedules it for `when`. mode None uses ghost.json.
    A bulletin is sent at most once: the post made for it is remembered, and Ghost is asked about it before any send. If that
    post was deleted from Ghost, a new one is made only when the old one never went past a draft, or with resend.
    -> status, such as "sent to 212 subscribers", "draft ready in Ghost: <link> . To send it, ..." or "failed: ...". clock is the real time,
    for the signed token, even when --at pretends otherwise. After a send Ghost is asked again, every 3 seconds up to `tries`
    times, until the email has been handed to the email service or has failed. page_url: the master list page, whose feature image
    a new newsletter takes; without it there is none."""
    conf, call = ghost_session(settings_path, request, secret, clock)
    if conf is None:
        return call
    mode = mode or conf["mode"]
    done = store.load(db, "ghost", {})
    record = lambda post, state: remember(db, bulletin.name, post["id"], state, clock, now)
    post, fresh, note = None, False, ""
    if bulletin.name in done:
        got, state = call("GET", f"posts/{done[bulletin.name]['id']}/?include=email")
        if got:
            post = got["posts"][0]
        elif not state.startswith("failed: HTTP 404"):
            return f"failed: cannot check the newsletter already made for this bulletin ({state}); nothing was sent"
        elif done[bulletin.name]["state"] != "draft" and not resend:
            # Deleted in Ghost after a send was asked for: it may have reached everyone, so only a person may send it again.
            return (f"not sent: this bulletin's newsletter was deleted from Ghost after it was {done[bulletin.name]['state']!r}; it may "
                    "have gone out. To send it again anyway, add --resend")
        if post and post["status"] in ghost.DONE:
            link, was = ghost.editor_link(conf, post["id"]), ghost.outcome(post, clock())
            record(post, was)
            if was.startswith("failed"):
                return (f"not sent again: this bulletin's newsletter is marked {post['status']} in Ghost, but {was.removeprefix('failed: ')}. "
                        f"Fix the cause, then send it again from the post in Ghost, {link}")
            return f"not sent: this bulletin's newsletter is already {post['status']} in Ghost ({was}), {link}"
    if not post:
        image, note = page_photo(call, page_url) if page_url else ({}, "")
        made = ghost.draft(bulletin.read_text("utf8"), image, conf["author"])
        got, state = call("POST", "posts/", made)
        if not got:
            return state
        post, fresh = (got.get("posts") or [{}])[0], True
        if post.get("status") != "draft" or post.get("title") != made["posts"][0]["title"]:
            return "failed: Ghost did not answer with the new draft; nothing was sent"
        record(post, "draft")
        if conf["author"] and [x.get("slug") for x in post.get("authors") or []] != [conf["author"]]:
            note += f". Ghost did not set its author to {conf['author']!r}: check \"author\" in ghost.json against the staff list in Ghost"
    link = ghost.editor_link(conf, post["id"])
    if mode == "draft":
        return (f"draft {'ready' if fresh else 'already'} in Ghost: {link} . To send it, choose Publish, then the newsletter "
                f"“{conf['newsletter_name']}”, since Ghost may start on another one, then Email only, "
                "not Publish and email, or it also appears on the website" + note)
    path, body = ghost.release(conf, post, when)
    got, state = call("PUT", path, body)
    if not got:
        return f"{state}; the draft stays in Ghost: {link}"
    result = ghost.outcome(got["posts"][0])
    for _ in range(tries if not when else 0):                   # a scheduled email cannot be checked until its time
        if ghost.settled(result):
            break
        wait(3)
        got, state = call("GET", f"posts/{post['id']}/?include=email")
        if got:
            result = ghost.outcome(got["posts"][0], clock())
    record(post, result)
    return (result if result.startswith(("sent", "scheduled")) else f"{result}; see {link}") + note


def check_newsletters(db, settings_path, request=fetch.ghost, secret=ghost.key, clock=lambda: dt.datetime.now(dt.timezone.utc)):
    """Ask Ghost what became of every newsletter still scheduled or not confirmed, and remember the answer. A scheduled send
    that failed stays "scheduled" in Ghost, so without this a missed 6:00 AM newsletter would pass unnoticed.
    -> [(bulletin file name, status)], one for each newsletter checked; [] when there is nothing to check."""
    waiting = {name: r for name, r in store.load(db, "ghost", {}).items() if ghost.unsettled(r["state"])}
    if not waiting:
        return []
    conf, call = ghost_session(settings_path, request, secret, clock)
    if conf is None:
        return [(name, f"cannot check: {call}") for name in waiting]
    out = []
    for name, r in waiting.items():
        got, state = call("GET", f"posts/{r['id']}/?include=email")
        if got:
            state = ghost.outcome(got["posts"][0], clock())
            remember(db, name, r["id"], state, clock)
        elif state.startswith("failed: HTTP 404"):
            state = f"gone: the newsletter's post was deleted from Ghost while {r['state']!r}; whether it went out is not known"
            remember(db, name, r["id"], state, clock)
        else:
            state = f"cannot check: {state}"
        out.append((name, state if state.startswith(("sent", "scheduled")) else f"{state}; see {ghost.editor_link(conf, r['id'])}"))
    return out


COUNTS = ("sent", "scheduled", "not confirmed", "draft")        # a newsletter made today, or on its way; a failed one is not


def daily_newsletter(db, now, bulletin, settings_path, **ghost_args):
    """What a scheduled update does about the newsletter: one each morning, a second at midday only if something readers must act
    on changed, none in the evening. -> (reason, send_newsletter's status, or None when no newsletter is due)"""
    today = [(n, r) for n, r in store.load(db, "ghost", {}).items()
             if r.get("made", "")[:10] == now.date().isoformat() and r["state"].startswith(COUNTS)]
    snaps = store.load(db, "snapshots", {})
    first = min(today)[0] if today else None
    changed = status.new_actions(snaps.get(first, {}), snaps.get(bulletin.name, {}), now) if first in snaps and bulletin.name in snaps else []
    due, why = status.newsletter_due(now, len(today), changed)
    return why, (send_newsletter(db, bulletin, settings_path, now=now, **ghost_args) if due else None)


def update_master_page(settings_path, master, url, request=fetch.ghost, secret=ghost.key, clock=lambda: dt.datetime.now(dt.timezone.utc)):
    """Replace the tracker's own block of the master list page in Ghost with master-list.md (decided December 25, 2026; other blocks
    are left alone since December 27). Only an existing page
    is changed, found by the address in site.json; nothing is ever created. -> status: "updated <url>", "unchanged", "not
    updated: ..." when switched off in ghost.json, or "failed: ...". Hand edits inside the tracker's block are replaced at the next update."""
    conf, call = ghost_session(settings_path, request, secret, clock)
    if conf is None:
        return call
    if not conf["master_page"]:
        return "not updated: master_page is false in ghost.json"
    slug = ghost.page_slug(url)
    got, state = call("GET", f"pages/slug/{slug}/?formats=lexical")
    if not got:
        if state.startswith("failed: HTTP 404"):
            return f"failed: Ghost has no page at {url} (slug {slug!r}); make it there first. Nothing was created"
        return state
    page = (got.get("pages") or [{}])[0]
    if page.get("slug") != slug or not page.get("id"):
        return "failed: Ghost did not answer with the master list page; nothing was changed"
    try:
        change = ghost.page_change(page, master.read_text("utf8"))
    except ValueError as e:
        return f"failed: {e} Nothing was changed"
    if change is None:
        return "unchanged"
    got, state = call("PUT", f"pages/{page['id']}/", change)
    if not got:
        return state
    done = (got.get("pages") or [{}])[0]
    status, where = done.get("status"), done.get("url") or url          # the address Ghost gives, which is the one changed
    return f"updated {where}" + ("" if status == "published" else f" (the page is {status} in Ghost, so it is not on the site yet)")
