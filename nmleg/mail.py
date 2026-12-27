"""The email that takes each new bulletin to the editor, and only the editor. Building it is pure; sending is in fetch.py.

Approval (decided December 25, 2026): in Ghost's draft mode the editor approves by publishing the draft in Ghost; in send mode the
tracker sends on its own and the editor corrects in Ghost if needed. The master list page goes to the website operator by hand."""
import datetime as dt
import email.message
import email.utils
import json
import re
import subprocess

SERVICE = "new-mexico-legislative-tracker-mail"      # the Keychain entry that holds the sending account's app password


def settings(path):
    """mail.json, kept on this computer only: {"to": ["editor@..."], "from": "tracker@gmail.com", "host": "smtp.gmail.com",
    "port": 465}. host and port are optional. Raises ValueError with a plain reason."""
    if not path.exists():
        raise ValueError(f"no mail settings at {path}; see README.md, 'Email to the editor'")
    try:
        s = {k: v for k, v in json.loads(path.read_text("utf8")).items() if not k.startswith("_")}
    except json.JSONDecodeError as e:
        raise ValueError(f"{path.name} is not valid JSON: {e}")
    to = [s["to"]] if isinstance(s.get("to"), str) else s.get("to") or []
    if not to or not s.get("from"):
        raise ValueError(f"{path.name} needs \"to\" (the editor's address) and \"from\" (the sending account)")
    return {"to": to, "from": s["from"], "host": s.get("host", "smtp.gmail.com"), "port": int(s.get("port", 465))}


def password(account, run=subprocess.run):
    """The sending account's app password, from the macOS Keychain. -> (password or None, status)"""
    try:
        r = run(["security", "find-generic-password", "-s", SERVICE, "-a", account, "-w"], capture_output=True, text=True)
    except OSError as e:
        return None, f"failed: cannot read the Keychain ({e})"
    if r.returncode or not r.stdout.strip():
        return None, f"failed: no Keychain entry '{SERVICE}' for {account}; see README.md, 'Email to the editor'"
    return r.stdout.strip(), "read"


def latest(folder):
    """The newest bulletin in the output folder, or None. Names carry the time, so they sort in order."""
    found = sorted(folder.glob("bulletin-*.md"))
    return found[-1] if found else None


def heading(bulletin):
    """The bulletin's heading, read back from its first line."""
    m = re.match(r"# (.+)", bulletin.read_text("utf8"))
    return m.group(1).strip() if m else bulletin.stem


def written(bulletin):
    """When a bulletin was written, from its file name: bulletin-2027-02-10-1900.md -> February 10, 2027 at 7:00 PM"""
    try:
        return f"{dt.datetime.strptime(bulletin.stem, 'bulletin-%Y-%m-%d-%H%M'):%B %-d, %Y at %-I:%M %p}"
    except ValueError:
        return bulletin.name


def opening(newsletter):
    """The email's first two paragraphs and its subject, from what happened to this bulletin in Ghost.
    newsletter: the update's Ghost lines; the one for this bulletin starts "this bulletin: ". -> (lead, ask, subject)"""
    lines = (newsletter or "").splitlines()
    mine = next((l.removeprefix("this bulletin: ") for l in lines if l.startswith("this bulletin: ")),
                lines[0] if len(lines) == 1 and not lines[0].startswith("bulletin-") else "")
    page = next((l.removeprefix("master list page: ") for l in lines if l.startswith("master list page: ")), "")
    master = ("The master list page on the website has been updated." if page.startswith("updated") else
              "The master list page on the website already matched." if page.startswith("unchanged") else
              "The master list page could not be updated in Ghost (see below): forward it to the website operator." if page else
              "Forward the master list page to the website operator.")
    if mine.startswith(("sent", "scheduled")):
        return ("This bulletin has gone to subscribers as a Ghost newsletter, or is scheduled to. The tracker is set to send on its "
                "own, so it was not approved first.",
                "If anything in it is wrong, correct the post in Ghost: that fixes the copy readers open with View in browser, but "
                "not emails already delivered. For anything that matters, such as a wrong room or time, send a short correction "
                f"from Ghost, as Email only, to the same newsletter. {master}", "Sent to subscribers")
    if mine.startswith("draft"):
        return ("This bulletin is waiting in Ghost as a draft newsletter. Nothing has gone to subscribers.",
                "Publishing it is the approval: open the draft (the link is below), check it, then choose Publish, then the "
                "newsletter named with the link, since Ghost may start on another one, then Email only. "
                f"{master}", "To approve in Ghost")
    if mine.startswith("no newsletter this time"):
        return (f"No newsletter this time: {mine.removeprefix('no newsletter this time: ')}. The bulletin is attached for reference only.",
                master, "No newsletter")
    if mine:
        return (f"The newsletter did not go as planned: {mine}. Nothing has gone to subscribers unless Ghost says otherwise below.",
                f"Check it in Ghost from the link below; the bulletin is attached. {master}", "Newsletter problem")
    return ("This draft is for you to review. Nothing has been posted or sent.",
            f"If it is right, {master[0].lower()}{master[1:]} If not, reply with corrections.", "Draft for review")


def message(conf, bulletin, sources, outlets, now, newsletter=None):
    """The draft for the editor: the bulletin, the master list page and the to-do list attached, and in the text
    anything that went wrong, so a failed download never passes for a quiet day."""
    folder = bulletin.parent
    files = [bulletin, folder / "master-list.md", folder / "editors-to-do.md"]
    failed = [f"- {s['name']}: {s['status']}" for s in sources if s["status"].startswith("failed")]
    unread = [f"- {o}: {s}" for o, s in outlets.items() if s != "read"]
    warnings = [f"- {s['name']}: {w}" for s in sources for w in s.get("warnings", [])]
    todo = re.sub(r"\A# .*\n+", "", files[2].read_text("utf8")).strip() if files[2].exists() else ""
    lead, ask, subject = opening(newsletter)
    parts = [lead, ask,
             f"Written {written(bulletin)}; sent {now:%B %-d, %Y at %-I:%M %p}. Times are Mountain."]
    parts += ["Could not be read this time. Hearings and news from these may be missing or out of date:\n" + "\n".join(failed + unread)
              if failed or unread else "Every source was read."]
    if newsletter:
        parts.append(f"Ghost newsletter:\n{newsletter}" if "\n" in newsletter else f"Ghost newsletter: {newsletter}")
    if warnings:
        parts.append("Schedules the tracker was unsure how to read; the operator will check them:\n" + "\n".join(warnings))
    parts.append("For the editors:\n" + (todo or "Nothing outstanding."))
    m = email.message.EmailMessage()
    m["Subject"] = f"{subject}: {heading(bulletin)}"
    m["From"], m["To"] = conf["from"], ", ".join(conf["to"])
    m["Date"] = email.utils.format_datetime(now)
    m.set_content("\n\n".join(parts) + "\n")
    for f in files:
        if f.exists():
            m.add_attachment(f.read_text("utf8"), subtype="markdown", filename=f.name)
    return m
