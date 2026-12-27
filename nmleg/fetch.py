"""All network access, email included. Every function returns (result or None, status), so one failure never hides."""
import datetime as dt
import json
import pathlib
import re
import smtplib
import ssl
import urllib.error
import urllib.request

SITE = "https://www.nmlegis.gov"
AGENT = {"User-Agent": "nm-legislation-tracker/0.1 (civic, 3 runs a day)"}


def get(url, path, timeout=60):
    """Conditional download: unchanged files are not transferred again."""
    path, stamp = pathlib.Path(path), pathlib.Path(f"{path}.modified")
    head = dict(AGENT)
    if path.exists() and stamp.exists():
        head["If-Modified-Since"] = stamp.read_text()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=head), timeout=timeout) as r:
            part = path.with_suffix(path.suffix + ".part")
            part.write_bytes(r.read()); part.replace(path)
            if r.headers.get("Last-Modified"):
                stamp.write_text(r.headers["Last-Modified"])
            return path, "updated"
    except urllib.error.HTTPError as e:
        return (path, "unchanged") if e.code == 304 else (None, "not posted" if e.code == 404 else f"failed: HTTP {e.code}")
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return None, f"failed: {getattr(e, 'reason', e)}"


def text(url, timeout=60):
    """A page as text, held in memory only. -> (text or None, status)."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=timeout) as r:
            return r.read().decode("utf8", "replace"), "read"
    except urllib.error.HTTPError as e:
        return None, "not posted" if e.code in (404, 410) else f"failed: HTTP {e.code}"
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return None, f"failed: {getattr(e, 'reason', e)}"


def leginfo(year, cache):
    """Newest LegInfoYY zip in the session's 'other' folder."""
    yy, base = year % 100, f"{SITE}/Sessions/{year % 100}%20Regular/other/"
    listing, status = get(base, cache / f"listing{yy}.html")
    if not listing:
        return None, status, base
    # Name and date sit side by side in the listing; the newest date wins.
    text = re.sub(r"<[^>]+>", " ", listing.read_text("utf8", "replace"))
    found = re.findall(rf"(\d+/\d+/\d{{4}}\s+\d+:\d\d\s*[AP]M)\s+\d+\s+(LegInfo{yy}[^\s]*?\.zip)", text, re.I)
    if not found:
        return None, "failed: no database in the folder listing", base
    stamp = lambda s: dt.datetime.strptime(re.sub(r"\s+", " ", s), "%m/%d/%Y %I:%M %p")
    name = max(found, key=lambda f: stamp(f[0]))[1]
    path, status = get(base + name, cache / name)
    return path, status, base + name


def schedule_url(name):
    """The official address of a schedule PDF, from its file name: hSched020926.pdf"""
    return f"{SITE}/Agendas/Standing/{name}"


def committee_url(code):
    """A standing committee's page. House Rules' page uses HXRC, not the bill database's HRC."""
    return f"{SITE}/Committee/Standing_Committee?CommitteeCode={ {'HRC': 'HXRC'}.get(code, code)}"


def schedules(today, cache, days=4):
    """House and Senate schedule PDFs for today and the next few days."""
    out = []
    for ch in "HS":
        for d in (today + dt.timedelta(n) for n in range(days)):
            name = f"{ch.lower()}Sched{d:%m%d%y}.pdf"
            url = schedule_url(name)
            path, status = get(url, cache / name)
            out.append({"chamber": ch, "url": url, "path": path, "status": status})
    return out



def send_mail(msg, host, port, user, password, timeout=60):
    """Send one email through the account's mail server: SSL on port 465, STARTTLS otherwise. -> (True or None, status)"""
    try:
        if port == 465:
            server = smtplib.SMTP_SSL(host, port, timeout=timeout, context=ssl.create_default_context())
        else:
            server = smtplib.SMTP(host, port, timeout=timeout)
            server.starttls(context=ssl.create_default_context())
        with server:
            server.login(user, password)
            server.send_message(msg)
        return True, "sent"
    except smtplib.SMTPAuthenticationError:
        return None, "failed: the mail server refused the account or app password"
    except (smtplib.SMTPException, OSError) as e:
        return None, f"failed: {e}"


def check_in(url, ok, timeout=20):
    """Tell the outside service an update finished, well or badly. Sends nothing else. -> (True or None, status)
    The service answers 200 "OK (not found)" to a wrong address, so only a plain OK counts."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url if ok else f"{url}/fail", headers=AGENT), timeout=timeout) as r:
            said = r.read(200).decode("utf8", "replace").strip()
    except urllib.error.HTTPError as e:
        return None, f"failed: HTTP {e.code}"
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return None, f"failed: {getattr(e, 'reason', e)}"
    return (True, "checked in") if said == "OK" else (None, f"failed: the service answered {said!r}; check the address in alerts.json")


class _Stay(urllib.request.HTTPRedirectHandler):
    """Never follow a redirect: urllib would turn a POST into a GET, and a list of old posts would pass for the new draft."""
    def redirect_request(self, *a):
        return None


def ghost(method, url, token, version, body=None, timeout=60):
    """One Ghost Admin API request. -> (the answer as a dict, or None, status). Ghost's own reason is kept on failure."""
    head = {**AGENT, "Authorization": f"Ghost {token}", "Accept-Version": version, "Content-Type": "application/json"}
    data = json.dumps(body).encode() if body is not None else None
    try:
        with urllib.request.build_opener(_Stay).open(urllib.request.Request(url, data, head, method=method), timeout=timeout) as r:
            return json.loads(r.read() or b"{}"), "ok"
    except urllib.error.HTTPError as e:
        if 300 <= e.code < 400:
            return None, f"failed: Ghost answers at another address, {e.headers.get('Location', 'not given')}; put that site in ghost.json"
        try:
            err = json.loads(e.read())["errors"][0]
            reason = " ".join(str(err.get(k)) for k in ("message", "context") if err.get(k))
        except (ValueError, KeyError, IndexError, TypeError):
            reason = e.reason
        return None, f"failed: HTTP {e.code}{': ' + reason if reason else ''}"
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return None, f"failed: {getattr(e, 'reason', e)}"
