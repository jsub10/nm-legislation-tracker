"""The standing committees, read from each committee's page on nmlegis.gov: name, usual room and start time, Zoom link,
chair, vice chair and members. The Legislature keeps these pages current, so nothing here is kept by hand."""
import html
import re

from .times import clock

# Committees that hear bills. The Senate Committees' Committee only routes them, so it is left out.
CODES = ("HAAWC", "HAFC", "HCEDC", "HCPAC", "HEC", "HENRC", "HGEIC", "HHHC", "HJC", "HLVMC", "HRC", "HRDLC", "HTRC", "HTPWC",
         "SCONC", "SEC", "SFC", "SHPAC", "SIRC", "SJC", "SRC", "STBTC")
ROLES = ("Chair", "Vice Chair", "Ranking Member")    # listed first, in this order, then the members


def field(markup, name):
    """Text of the page element whose id ends with name, or ''."""
    m = re.search(rf'id="MainContent_formViewCommitteeInformation_{name}"[^>]*>(.*?)</', markup, re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", m[1]))).strip() if m else ""


def parse(markup, code):
    """One committee page -> {name, room, start, zoom, chair, vice, seats}. Seats are districts, chair first.
    Raises ValueError when the page lists no members: it is an error page, or the site has changed."""
    table = markup[markup.find("gridViewCommitteeMembers"):]
    table = table[:table.find("</table>")]
    rows = [[html.unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)]
            for r in re.findall(r"<tr[^>]*>(.*?)</tr>", table, re.S)]
    # Each row: title, name, district, party, role.
    members = sorted(((r[4], code[0] + r[2]) for r in rows if len(r) == 5 and r[2].isdigit()),
                     key=lambda m: ROLES.index(m[0]) if m[0] in ROLES else len(ROLES))
    if "gridViewCommitteeMembers" not in markup or not members:
        raise ValueError(f"{code}: no member list on the committee page")
    when = field(markup, "lblMeetingDate")                # "Monday, Wednesday & Friday- 1:30 p.m. (Room 309)"
    room, start = re.search(r"\(Room (\w+)\)", when), clock(when)
    zoom = re.search(r'href="(https://[\w.]*zoom\.us/[^"]+)"', markup[markup.find("formViewZoomLink"):markup.find("lblMeetingDate")])
    role = lambda r: next((seat for x, seat in members if x == r), None)
    return {"name": field(markup, "lblCommitteeName") or code, "room": room and room[1], "start": start and start.strftime("%H:%M"),
            "zoom": zoom and html.unescape(zoom[1]), "chair": role("Chair"), "vice": role("Vice Chair"), "seats": [s for _, s in members]}
