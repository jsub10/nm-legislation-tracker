"""Telling the Mac's owner when an update fails (decided December 27, 2026). Two ways, because neither covers everything:

- an email with the reason and the end of the update's output, when an update ran and something went wrong
- a check-in with an outside service after every update, good or bad. That service emails when a check-in says "failed" or never
  comes, which covers a Mac that was asleep, off or offline, a tracker that could not start, and an email that could not be sent.

Building the message is pure; sending is in fetch.py. The check-in carries nothing but success or failure."""
import email.message
import email.utils
import io
import json
import re

TAIL = 60       # lines of the update's output put in the email


def settings(path):
    """alerts.json, kept on this computer only: {"to": "you@...", "check_in": "https://hc-ping.com/..."}. check_in may be empty.
    Raises ValueError with a plain reason."""
    if not path.exists():
        raise ValueError(f"no alert settings at {path}; see docs/MAC-OWNER.md, 'Failure alerts'")
    try:
        s = json.loads(path.read_text("utf8"))
    except json.JSONDecodeError as e:
        raise ValueError(f"{path.name} is not valid JSON: {e}")
    to = [s["to"]] if isinstance(s.get("to"), str) and s["to"] else s.get("to") or []
    url = (s.get("check_in") or "").rstrip("/")
    if not to:
        raise ValueError(f"{path.name} needs \"to\" (who is told when an update fails)")
    if url and not re.fullmatch(r"https://\S+", url):
        raise ValueError(f"{path.name}: check_in must be an https:// address")
    return {"to": to, "check_in": url}


class Tee(io.TextIOBase):
    """Prints as usual and keeps a copy, so the email can show what the update said."""
    def __init__(self, stream):
        self.stream, self.kept = stream, []

    def write(self, text):
        self.kept.append(text)
        return self.stream.write(text)

    def flush(self):
        self.stream.flush()

    def text(self):
        return "".join(self.kept)


def unread(sources):
    """The Legislature's sources that could not be read. Committee pages are left out: their last good copy is used."""
    return [f"{s['name']}: {s['status']}" for s in sources if s["status"].startswith("failed") and s["name"] != "committee pages"]


def message(conf, sender, output, now, test=False):
    """The email to the Mac's owner."""
    m = email.message.EmailMessage()
    m["Subject"] = "Legislation tracker: test alert" if test else f"Legislation tracker: the {now:%-I:%M %p} update had a problem"
    m["From"], m["To"] = sender, ", ".join(conf["to"])
    m["Date"] = email.utils.format_datetime(now)
    lead = ("This is a test. Alerts about failed updates will arrive like this one." if test else
            f"The update of {now:%B %-d, %Y at %-I:%M %p} Mountain did not finish cleanly. The reason is in its output below. Lines "
            "with \"failed\" or \"not sent\" say what went wrong.\n\n"
            "What to do: docs/MAC-OWNER.md, \"When something fails\". The next scheduled update tries again by itself.")
    tail = "\n".join(output.strip().splitlines()[-TAIL:])
    m.set_content(lead + (f"\n\nThe end of the update's output:\n\n{tail}" if tail else "") + "\n")
    return m
