"""The email that takes each new draft to the editor, and only the editor. Building it is pure; sending is in fetch.py.

The editor approves the draft and forwards it to the website operator. Nothing goes to the website."""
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


def message(conf, bulletin, sources, outlets, now, newsletter=None):
    """The draft for the editor: the bulletin, the master list page and the to-do list attached, and in the text
    anything that went wrong, so a failed download never passes for a quiet day."""
    folder = bulletin.parent
    files = [bulletin, folder / "master-list.md", folder / "editors-to-do.md"]
    failed = [f"- {s['name']}: {s['status']}" for s in sources if s["status"].startswith("failed")]
    unread = [f"- {o}: {s}" for o, s in outlets.items() if s != "read"]
    warnings = [f"- {s['name']}: {w}" for s in sources for w in s.get("warnings", [])]
    todo = re.sub(r"\A# .*\n+", "", files[2].read_text("utf8")).strip() if files[2].exists() else ""
    gone = any(line.removeprefix("this bulletin: ").startswith(("sent", "scheduled")) and not line.startswith("bulletin-")
               for line in (newsletter or "").splitlines())
    parts = ["This bulletin has gone to subscribers as a Ghost newsletter, or is scheduled to." if gone else
             "This draft is for you to review. Nothing has been posted.",
             "If anything in it is wrong, reply with corrections." if gone else
             "If it is right, forward the bulletin and the master list page to the website operator. If not, reply with corrections.",
             f"Written {written(bulletin)}; sent {now:%B %-d, %Y at %-I:%M %p}. Times are Mountain."]
    parts += ["Could not be read this time. Hearings and news from these may be missing or out of date:\n" + "\n".join(failed + unread)
              if failed or unread else "Every source was read."]
    if newsletter:
        parts.append(f"Ghost newsletter:\n{newsletter}" if "\n" in newsletter else f"Ghost newsletter: {newsletter}")
    if warnings:
        parts.append("Schedules the tracker was unsure how to read; the operator will check them:\n" + "\n".join(warnings))
    parts.append("For the editors:\n" + (todo or "Nothing outstanding."))
    m = email.message.EmailMessage()
    m["Subject"] = f"Draft for review: {heading(bulletin)}"
    m["From"], m["To"] = conf["from"], ", ".join(conf["to"])
    m["Date"] = email.utils.format_datetime(now)
    m.set_content("\n\n".join(parts) + "\n")
    for f in files:
        if f.exists():
            m.add_attachment(f.read_text("utf8"), subtype="markdown", filename=f.name)
    return m
