"""The master list: bills the coalition has taken a position on. People write it; the tracker only reads it.

One row per bill in a CSV (a spreadsheet saved or exported as CSV):
  bill            HB99
  recommendation  support | oppose
  short_title     optional; the official title is used if blank
  bill_manager    optional; use when the lead is not the first official sponsor
  what_it_does    plain English
  why             reasons for the recommendation, one per line (or separated by |)
  talking_points  what a caller can say, one per line (or separated by |)
  links           news and analysis, one per line: Headline (2027-01-29) https://...
                  a line that starts with "skip" keeps that story out: skip https://...
  news_words      optional; words that mark a headline as possibly about this bill, one set per line: road bonds
"""
import csv
import re

from .position import bill_id

COLUMNS = ("bill", "recommendation", "short_title", "bill_manager", "what_it_does", "why", "talking_points", "links", "news_words")
WRITTEN = {"what_it_does": "description", "why": "reasons", "talking_points": "talking points"}


def many(text):
    return [p.strip(" -•\t") for p in re.split(r"[\n|]", text or "") if p.strip(" -•\t")]


def web_links(text):
    out = []
    for line in many(text):
        m = re.search(r"https?://\S+", line)
        if m:
            day = re.search(r"\((\d{4}-\d\d-\d\d)\)", line)
            text = line.replace(m[0], "").replace(day[0] if day else "\0", "").strip(" :-–")
            out.append({"title": text or m[0], "url": m[0], "date": day and day[1]})
    return out


def read(path):
    """-> (entries by bill id, problems). A bad row is reported and left out, never guessed at."""
    entries, problems = {}, []
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = csv.DictReader(f)
        missing = [c for c in COLUMNS[:2] if c not in (rows.fieldnames or [])]
        if missing:
            return {}, [f"The master list has no column named: {', '.join(missing)}"]
        for n, r in enumerate(rows, 2):
            r = {k: (r.get(k) or "").strip() for k in COLUMNS}
            if not any(r.values()):
                continue
            links = web_links(r["links"])
            b, side = bill_id(r["bill"].upper()), r["recommendation"].lower()
            if not b:
                problems.append(f"Row {n}: '{r['bill']}' is not a bill number")
            elif side not in ("support", "oppose"):
                problems.append(f"{b}: recommendation must be support or oppose, not '{r['recommendation']}'")
            elif b in entries:
                problems.append(f"{b}: listed twice; the first entry is used")
            else:
                entries[b] = {**r, "bill": b, "recommendation": side, "why": many(r["why"]),
                              "talking_points": many(r["talking_points"]), "links": [l for l in links if l["title"].lower() != "skip"],
                              "skip": [l["url"] for l in links if l["title"].lower() == "skip"]}
    return entries, problems


def to_do(entries, items, events):
    """What the editors still need to write or recheck."""
    known = {i["bill"]["id"] for i in items}
    out = []
    for b, e in entries.items():
        gaps = [name for key, name in WRITTEN.items() if not e[key]]
        if gaps:
            out.append(f"{b}: needs {', '.join(gaps)}")
        if not e.get("news_words"):
            out.append(f"{b}: add news_words, or most Albuquerque Journal stories will be missed")
        if b not in known:
            out.append(f"{b}: not found among current bills; check the number")
    out += [f"{b}: the bill's text changed; recheck the recommendation and talking points"
            for b, kind, *_ in events if kind == "amended" and b in entries]
    return out
