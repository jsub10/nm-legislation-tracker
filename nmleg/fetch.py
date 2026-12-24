"""Downloads. Every function returns (path or None, status) so one failure never hides."""
import datetime as dt
import json
import pathlib
import re
import urllib.error
import urllib.parse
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


def schedules(today, cache, days=4):
    """House and Senate schedule PDFs for today and the next few days."""
    out = []
    for ch in "HS":
        for d in (today + dt.timedelta(n) for n in range(days)):
            name = f"{ch.lower()}Sched{d:%m%d%y}.pdf"
            url = f"{SITE}/Agendas/Standing/{name}"
            path, status = get(url, cache / name)
            out.append({"chamber": ch, "url": url, "path": path, "status": status})
    return out


def districts_for(address):
    """Street address -> ('H45', 'S25') through the free U.S. Census geocoder. Nothing is stored."""
    q = urllib.parse.urlencode({"address": address, "benchmark": "Public_AR_Current",
                                "vintage": "Current_Current", "layers": "all", "format": "json"})
    url = f"https://geocoding.geo.census.gov/geocoder/geographies/onelineaddress?{q}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=60) as r:
        return read_geocoder(json.load(r))


def read_geocoder(reply):
    match = (reply["result"]["addressMatches"] or [None])[0]
    if not match:
        return None
    pick = lambda word: next(int(v[0]["BASENAME"]) for k, v in match["geographies"].items()
                             if "Legislative Districts" in k and word in k)
    return f"H{pick('Lower')}", f"S{pick('Upper')}"
