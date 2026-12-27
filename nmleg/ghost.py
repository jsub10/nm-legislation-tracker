"""The bulletin as a Ghost newsletter, sent by email only and never shown on the site. Building it is pure; the requests
are made in fetch.py.

Two modes, set in ghost.json and overridden for one run on the command line:
- send: the tracker creates the newsletter and sends it, now or at a set time.
- draft: the tracker only creates a draft in Ghost. Someone finishes it in Ghost's editor and sends it from there.
Either way a bulletin is sent at most once: what was done with each is kept in the store, and Ghost is asked before any send."""
import base64
import datetime as dt
import hashlib
import hmac
import json
import re
import subprocess
import urllib.parse

SERVICE = "new-mexico-legislative-tracker-ghost"     # the Keychain entry that holds the Admin API key; account: the site address
MODES = ("send", "draft")
DONE = ("published", "sent", "scheduled")             # Ghost post states after which the newsletter has gone or will go


def settings(path):
    """ghost.json, kept on this computer only: {"site": "https://example.ghost.io", "newsletter": "action-items",
    "segment": "all", "mode": "draft", "version": "v6.0", "master_page": true}. All but site and newsletter are optional.
    newsletter_name is the name Ghost shows, for telling the editor which to choose; without it the slug is used.
    author is the slug of the Ghost staff account shown as the author; without it Ghost names the site's owner.
    master_page false stops the master list page being updated in Ghost. Raises ValueError."""
    if not path.exists():
        raise ValueError(f"no Ghost settings at {path}; see README.md, 'Ghost newsletter'")
    try:
        s = {k: v for k, v in json.loads(path.read_text("utf8")).items() if not k.startswith("_")}
    except json.JSONDecodeError as e:
        raise ValueError(f"{path.name} is not valid JSON: {e}")
    site = str(s.get("site") or "").strip().rstrip("/")
    local = re.fullmatch(r"http://(localhost|127\.0\.0\.1)(:\d+)?", site)      # a Ghost on this Mac, for testing
    if not (site.startswith("https://") or local) or not s.get("newsletter"):
        raise ValueError(f"{path.name} needs \"site\" (the Ghost address, starting https://, or http://localhost:2368 for a "
                         "Ghost on this Mac) and \"newsletter\" (its slug)")
    mode = s.get("mode", "draft")
    if mode not in MODES:
        raise ValueError(f"{path.name}: \"mode\" must be \"send\" or \"draft\", not {mode!r}")
    return {"site": site, "newsletter": s["newsletter"], "newsletter_name": s.get("newsletter_name") or s["newsletter"],
            "author": s.get("author"),
            "segment": s.get("segment", "all"), "mode": mode,
            "version": s.get("version", "v6.0"), "master_page": s.get("master_page", True) is not False}


def key(site, run=subprocess.run):
    """The Admin API key ("id:secret") from the macOS Keychain. -> (key or None, status)"""
    try:
        r = run(["security", "find-generic-password", "-s", SERVICE, "-a", site, "-w"], capture_output=True, text=True)
    except OSError as e:
        return None, f"failed: cannot read the Keychain ({e})"
    word = r.stdout.strip() if not r.returncode else ""
    if not re.fullmatch(r"[0-9a-f]+:[0-9a-f]+", word):
        return None, f"failed: no Admin API key in Keychain entry '{SERVICE}' for {site}; see README.md, 'Ghost newsletter'"
    return word, "read"


def token(admin_key, now):
    """The short-lived signed token Ghost asks for with each request (HS256, five minutes)."""
    kid, secret = admin_key.split(":")
    b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()
    part = lambda d: b64(json.dumps(d, separators=(",", ":")).encode())
    iat = int(now.timestamp())
    signing = f"{part({'alg': 'HS256', 'kid': kid, 'typ': 'JWT'})}.{part({'iat': iat, 'exp': iat + 300, 'aud': '/admin/'})}"
    return f"{signing}.{b64(hmac.new(bytes.fromhex(secret), signing.encode(), hashlib.sha256).digest())}"


def split(markdown):
    """A bulletin -> (title, body). The heading becomes the email's subject, so it leaves the body."""
    m = re.match(r"# (.+)\n+", markdown)
    return (m.group(1).strip(), markdown[m.end():]) if m else ("", markdown)


def lexical(body):
    """The body as Ghost's editor stores it: one Markdown card, the same card the bulletin was checked in."""
    card = {"type": "markdown", "version": 1, "markdown": body.strip() + "\n"}
    return json.dumps({"root": {"children": [card], "direction": None, "format": "", "indent": 0, "type": "root", "version": 1}})


# The line after each bill in the email: 2 pixels, the site's yellow. Fixed HTML in a block of its
# own with no outside text in it. Ghost's Divider block is always 1 pixel, too faint in yellow, and a "---" in Markdown comes out grey.
# A table, since Outlook does not draw other lines reliably.
# The 6 pixels above make the space even: Ghost gives the next heading more space above than it gives a paragraph below. Measured
# with Ghost 6.85's email styles: 36 above and 38 below on a computer, 35 and 33 on a phone.
# On "View in browser" the site's theme shrinks tables to their contents, here nothing, so both are told to be full width. The outer
# one keeps the theme's margin, which evens the space there too; emails have no such margin.
FULL = "display: table; width: 100%;"
LINE = (f'<table role="presentation" width="100%" border="0" cellpadding="0" cellspacing="0" style="{FULL}"><tr><td style="padding: 6px 0 0;">'
        f'<table role="presentation" width="100%" border="0" cellpadding="0" cellspacing="0" style="{FULL} margin: 0;"><tr>'
        '<td style="border-top: 2px solid #f9c430; font-size: 0; line-height: 0;">&nbsp;</td></tr></table></td></tr></table>')


# For "View in browser" only: the site's theme shows links dark, so the bill titles in the table get the green they have in the email.
# It goes in the post's Code injection, which Ghost leaves out of emails.
WEB_STYLE = "<style>.ghost-content td:first-child a { color: #098E5B !important; font-weight: 700 !important; }</style>"


def newsletter_lexical(body):
    """The bulletin for an email: Markdown cards, with the yellow LINE for each "---" between them."""
    blocks = []
    for part in re.split(r"^---\n?", body.strip() + "\n", flags=re.M):
        blocks += [{"type": "markdown", "version": 1, "markdown": part.strip() + "\n"}] if part.strip() else []
        blocks.append({"type": "html", "version": 1, "html": LINE})
    doc = json.loads(lexical(""))
    doc["root"]["children"] = blocks[:-1]          # one line for each "---", none after the last part
    return json.dumps(doc)


def photo(page):
    """The feature image of a Ghost page with its description and caption, as fields for a newsletter's post. {} when it has none."""
    fields = ("feature_image", "feature_image_alt", "feature_image_caption")
    return {k: page[k] for k in fields if page.get(k)} if page.get("feature_image") else {}


def draft(markdown, image=None, author=None):
    """The request body that creates the newsletter as a draft, already marked email-only, so someone finishing it by hand in
    Ghost is not offered to put it on the site. image: what photo() gave; Ghost shows it at the top of the email."""
    title, body = split(markdown)
    return {"posts": [{"title": title or "Bills that need action", "lexical": newsletter_lexical(body), "status": "draft", "email_only": True,
                       "codeinjection_head": WEB_STYLE,
                       **({"authors": [{"slug": author}]} if author else {}), **(image or {})}]}


def release(conf, post, when=None):
    """The request that sends a draft by email only: now, or at `when`. -> (path with query, body)"""
    query = urllib.parse.urlencode({"newsletter": conf["newsletter"], "email_segment": conf["segment"]})
    change = {"updated_at": post["updated_at"], "email_only": True, "status": "scheduled" if when else "published"}
    if when:
        change["published_at"] = when.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    return f"posts/{post['id']}/?{query}", {"posts": [change]}


def page_slug(url):
    """The master list page's slug, from its address in site.json: https://www.landofaction.org/legislation/ -> legislation"""
    return urllib.parse.urlparse(url).path.strip("/").split("/")[-1]


OURS = re.compile(r"^Updated \w{3} \w{3} \d{1,2}, \d", re.M)       # the line every master list page opens with (bulletin.master_page)


def page_change(page, markdown):
    """The request body that puts the master list into its own block of an existing page, or None when it already says the same.
    The tracker's block is the Markdown card with the "Updated Fri Feb 6, 7:00 PM." line. Every other block, above or below, stays
    as it is, and so do the page's title, address, image, status and settings. An empty page gets the block. Raises ValueError
    when the page has other content but not exactly one such block: guessing could erase someone's work."""
    body = split(markdown)[1].strip() + "\n"
    doc = json.loads(page.get("lexical") or "null") or json.loads(lexical(""))
    blocks = doc["root"]["children"]
    ours = [b for b in blocks if b.get("type") == "markdown" and OURS.search(b.get("markdown") or "")]
    blank = lambda b: b.get("type") == "paragraph" and not b.get("children") or b.get("type") == "markdown" and not (b.get("markdown") or "").strip()
    if len(ours) > 1:
        raise ValueError(f"the page has {len(ours)} copies of the tracker's block; delete all but one in Ghost.")
    if ours:
        if ours[0]["markdown"] == body:
            return None
        ours[0]["markdown"] = body
    elif all(blank(b) for b in blocks):
        doc = json.loads(lexical(body))
    else:
        raise ValueError("the tracker's block is not on the page. In Ghost, add a Markdown block where the list should go, containing "
                         "only this line: Updated Fri Jan 1, 6:00 AM.")
    return {"pages": [{"lexical": json.dumps(doc), "updated_at": page["updated_at"]}]}


def editor_link(conf, post_id):
    return f"{conf['site']}/ghost/#/editor/post/{post_id}"


LATE = dt.timedelta(minutes=5)       # a newsletter still "scheduled" this long after its time was not sent


def outcome(post, now=None):
    """What Ghost says happened to a newsletter it was asked to send. Ghost answers the request at once and sends the email a
    moment later, so only an email it has handed to its email service ("submitted") counts as sent. When a scheduled send fails,
    Ghost leaves the post "scheduled" with no error (seen December 25), so one still scheduled after its time has failed.
    -> status starting "sent", "scheduled", "failed" or "not confirmed"."""
    email = post.get("email") or {}
    if email.get("status") == "failed":
        return f"failed: Ghost could not send the email ({email.get('error') or 'no reason given'})"
    if post.get("status") == "scheduled":
        due = dt.datetime.fromisoformat(post["published_at"].replace("Z", "+00:00")) if post.get("published_at") else None
        if now and due and now > due + LATE:
            return f"failed: Ghost did not send the newsletter at its scheduled time, {post['published_at']}"
        return f"scheduled for {post.get('published_at')}"
    if post.get("status") not in ("sent", "published"):
        return f"failed: Ghost left the newsletter as {post.get('status') or 'unknown'}"
    if email.get("email_count") == 0:           # seen December 25: a mistyped segment "sent" to nobody, and Ghost called it done
        return (f"failed: nobody received it: no subscriber of the newsletter matches the segment "
                f"{email.get('recipient_filter') or 'all'!r}")
    if email.get("status") == "submitted":
        return "sent" + (f" to {email['email_count']} subscribers" if email.get("email_count") else "")
    return f"not confirmed: Ghost accepted the newsletter, but its email is still {email.get('status') or 'not reported'}"


def settled(state):
    """True once a send has an outcome that waiting will not change."""
    return not state.startswith("not confirmed")


def unsettled(state):
    """True for a recorded send whose outcome is still to come: scheduled, or not yet confirmed."""
    return state.startswith(("scheduled", "not confirmed"))


def at(clock, now):
    """'06:00' -> the next 6:00 AM Mountain after now: today if it is still ahead, else tomorrow. Raises ValueError."""
    when = dt.datetime.combine(now.date(), dt.time.fromisoformat(clock), now.tzinfo)
    return when if when > now else when + dt.timedelta(days=1)
