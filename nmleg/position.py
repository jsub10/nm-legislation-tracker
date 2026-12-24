"""Where a bill stands and who decides next.

A "decision point" is the next body that must act: a committee, a full chamber,
the governor or the voters. Everything a resident can do hangs off it.
"""
import re

TYPES = {"B": "bill", "M": "memorial", "JM": "joint memorial", "R": "resolution",
         "JR": "joint resolution", "CR": "concurrent resolution"}
FINAL = {"PCH": "became law", "PCA": "sent to voters", "PVET": "vetoed", "PKVT": "pocket vetoed",
         "DEAD": "died", "API": "died: action postponed indefinitely", "QSUB": "replaced by a substitute", "OCER": "certificate"}
FLOOR = {"CAL", "CAT", "FL", "CW"}


def committees_after(referrals, here):
    """Committees still ahead in this chamber, given its referral path."""
    path = [c.strip() for c in (referrals or "").split("/") if c.strip()]
    return path[len(path) - path[::-1].index(here):] if here in path else []


def position(bill):
    """Pure function: bill record -> {stage, body, chamber, ahead, note}."""
    loc, kind = bill["location"], bill["type"]
    chamber = loc[:1] if loc[:1] in "HS" else None
    refs = bill.get("referrals_h" if chamber == "H" else "referrals_s")
    out = lambda stage, body=None, ahead=(), note=None: {
        "stage": stage, "body": body, "chamber": chamber, "ahead": list(ahead), "note": note}
    if loc in FINAL:
        return out("done", note=FINAL[loc])
    if loc == "PSGN":
        return out("done", note="signed")
    if loc == "PASS":
        # Only bills go to the governor. Joint resolutions go to voters; memorials are complete.
        return (out("governor", "GOV") if kind == "B" else
                out("voters", "VOTERS") if kind == "JR" else out("done", note="passed"))
    if loc == "CC":
        return out("conference", "CC", note="House and Senate negotiators are settling differences")
    if not chamber:
        return out("unknown", note=f"unrecognized location {loc!r}")
    rest = loc[1:]
    if rest in ("PREF", "INT"):
        return out("filed", loc, note="waiting for committee assignments")
    if loc == "SCC":
        return out("screening", loc, committees_after(refs, loc), "Senate Committees' Committee")
    if loc == "HRC" and "not prntd" in (bill.get("action_text") or "").split("[")[-1]:
        return out("screening", loc, note="30-day session: House Rules must find it germane first")
    if rest == "CNR":
        return out("concurrence", chamber, note="this chamber must accept or reject the other's changes")
    if rest == "TBL":
        return out("tabled", chamber, note="set aside; it moves only if the chamber takes it up again")
    if rest in FLOOR:
        return out("floor", chamber)
    if rest == "ZLM":
        return out("unknown", chamber, note="between steps")
    return out("committee", loc, committees_after(refs, loc))


def seats_at(body, committees, districts):
    """Districts whose legislator votes at a decision point."""
    if body in ("H", "S"):
        return [d for d in districts if d[0] == body]
    return committees.get(body, {}).get("seats", [])


BILL_ID = re.compile(r"\b(H|S)\s?(JR|JM|CR|B|M|R)\s*0*(\d{1,4})\b")

def bill_id(text):
    m = BILL_ID.search(text or "")
    return "".join((m[1], m[2], m[3])) if m else None
