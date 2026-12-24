"""Parse the House/Senate committee schedule PDFs (as text) into hearings."""
import datetime as dt
import pathlib
import re
import subprocess

from .position import bill_id
from .times import at, floats

NAMES = [  # first match wins; chamber is prefixed afterwards
    (r"AGRICULTURE", "AAWC"), (r"APPROPRIATIONS", "AFC"), (r"COMMERCE", "CEDC"), (r"CONSUMER", "CPAC"),
    (r"ENERGY", "ENRC"), (r"GOVERNMENT, ELECTIONS", "GEIC"), (r"HEALTH (&|AND) HUMAN", "HHC"),
    (r"LABOR", "LVMC"), (r"RURAL DEVELOPMENT", "RDLC"), (r"TAXATION", "TRC"), (r"TRANSPORTATION, PUBLIC", "TPWC"),
    (r"CONSERVATION", "CONC"), (r"HEALTH (&|AND) PUBLIC", "HPAC"), (r"INDIAN, RURAL", "IRC"),
    (r"TAX, BUSINESS", "TBTC"), (r"FINANCE", "FC"), (r"EDUCATION", "EC"), (r"JUDICIARY", "JC"), (r"RULES", "RC")]
HEAD = re.compile(r"^(?P<name>[A-Z][^\n]*?)\s+(?:SUB)?COMMITTEE\s*[-–—]\s*(?P<chair>.+?),\s*(?:VICE.)?CHAIR", re.I)
DAY = re.compile(r"(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day,\s+(\w+ \d{1,2}, \d{4})\s*(?:[-–—]\s*(.*))?$", re.I)
ROOM = re.compile(r"Room:?\s+(\d\w*|(?:House|Senate) (?:Floor|Chamber)[\w ]*)|[-–—]\s*((?:House|Senate) (?:Floor|Chamber)[\w ]*)$", re.I)
ITEM = re.compile(r"^\W*(?:CS\s*(?:/|FOR\b)?\s*)*[HS]\s?(?:JR|JM|CR|B|M|R)\s*\d+\b", re.I)
ZOOM = re.compile(r"https?://us\d+web\.zoom\.us/[ji]/\d+", re.I)
MAIL = re.compile(r"[\w.]+@nmlegis\.gov", re.I)


def pdf_text(path):
    """Text of a PDF, or ValueError saying in plain words why it cannot be read."""
    path = pathlib.Path(path)
    if not path.exists():
        raise ValueError(f"{path} does not exist")
    if b"%PDF" not in path.read_bytes()[:1024]:
        raise ValueError(f"{path} is not a PDF (the site may have sent an error page)")
    r = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True)
    if r.returncode:
        raise ValueError(f"pdftotext could not read {path}: {r.stderr.strip()}")
    return r.stdout


def code_for(name, chamber):
    return next((chamber + c for pat, c in NAMES if re.search(pat, name, re.I)), None)


def logical_lines(text):
    """Drop blanks and page furniture; rejoin headers and sponsor lists that wrap."""
    raw = [re.sub(r"\s+", " ", l).strip() for l in text.replace("\f", "\n").split("\n")]
    out = []
    for l in (l for l in raw if l and not re.match(r"Page \d+ of \d+$", l)):
        prev = out[-1] if out else ""
        # Header split in two columns: "HOUSE X, Y AND Z - LINDA" over "W COMMITTEE SERRATO, CHAIR".
        split = re.match(r"(?!.*COMMITTEE)(HOUSE [A-Z ,&'’]+?) [-–—] (.+)$", prev)
        rest = re.match(r"([A-Z ,&'’]*?)\s*COMMITTEE\b\s*(.*)$", l)
        if split and rest:
            out[-1] = f"{split[1]} {rest[1]} COMMITTEE - {split[2]} {rest[2]}".strip()
            continue
        # "... after floor session - Room" with the room on the next line.
        if DAY.search(prev) and re.search(r"Room:?$", prev) and re.match(r"(\d{3}|(House|Senate) (Floor|Chamber).*)$", l, re.I):
            out[-1] = f"{prev} {l}"
            continue
        open_head = re.search(r"COMMITTEE\s*[-–—]", prev, re.I) and not re.search(r"CHAIR", prev, re.I) and (re.search(r"CHAIR", l, re.I) or re.match(r"[A-ZÀ-Ý .,'’-]+,$", l))
        open_item = ITEM.match(prev) and prev.count("(") > prev.count(")") and not ITEM.match(l) and not DAY.search(l)
        if open_head or open_item:
            out[-1] = f"{prev} {l}"
        else:
            out.append(l)
    return out


def parse(text, chamber, url):
    """-> (hearings, warnings). Unplaced bills are reported, never dropped silently."""
    hearings, warnings, code, block, cur = [], [], None, [], None
    known = {ch + c for _, c in NAMES for ch in "HS"}
    for l in logical_lines(text):
        head, day = HEAD.match(l), DAY.search(l)
        if head:
            code, cur, block = code_for(head["name"], chamber), None, []
            if not code:
                warnings.append(f"unknown committee: {l}")
        elif day and code:
            date = dt.datetime.strptime(day[1].title(), "%B %d, %Y").date()
            when = re.split(r"[-–—]\s*(?:Room|House|Senate)\b", day[2] or "", flags=re.I)[0].strip(" -–—")
            room = ROOM.search(l)
            cur = {"committee": code, "date": date.isoformat(), "time_text": when,
                   "starts": (s := at(date, when)) and s.isoformat(), "floating": floats(when),
                   "room": room and (room[1] or room[2]), "bills": [], "titles": {}, "zoom": None, "email": None, "source": url}
            hearings.append(cur); block.append(cur)
        elif ITEM.match(l):
            b = bill_id(l.upper())
            if cur is None:
                warnings.append(f"bill outside any hearing: {l}")
                continue
            cur["bills"].append(b)
            title = re.sub(r"^.*?\d+\s*(?:/a)?\s*\*?\s*", "", l, count=1)
            cur["titles"][b] = re.sub(r"\s*\([^()]*\)\s*$", "", title)
        elif cur is not None:
            if not cur["room"] and (r := ROOM.search(l)):
                cur["room"] = r[1] or r[2]
            if bill_id(l) and "@" not in l:
                warnings.append(f"{cur['committee']} mentions a bill without listing it: {l}")
        # A committee prints its Zoom link and email once, after its last hearing.
        if (z := ZOOM.search(l)):
            for h in block: h["zoom"] = h["zoom"] or z[0]
        if (m := MAIL.search(l)):
            owner = m[0].split("@")[0].split(".")[0].upper()
            if owner in known and code and owner != code:
                # The committee's own address contradicts the header we read: believe the address.
                wrong = [h for h in block if not h["email"]]
                warnings.append(f"missed a committee header: {len(wrong)} hearing(s) read as {code} belong to {owner}")
                for h in wrong: h["committee"] = owner
                block = wrong
                code = owner
            for h in block: h["email"] = h["email"] or m[0]
    return hearings, warnings


def merge(primary, secondary):
    """Published schedules win; the database adds hearings the schedules do not show yet."""
    have = {(h["committee"], h["date"], b) for h in primary for b in h["bills"]}
    extra = []
    for h in secondary:
        left = [b for b in h["bills"] if (h["committee"], h["date"], b) not in have]
        if left:
            extra.append({**h, "bills": left})
    return sorted(primary + extra, key=lambda h: (h["date"], h["starts"] or "", h["committee"]))


def dedupe(hearings):
    """The same hearing appears in consecutive daily schedules; the later file wins."""
    return list({(h["committee"], h["date"], h["starts"]): h for h in hearings}.values())
