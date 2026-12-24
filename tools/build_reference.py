"""Rebuild data/legislators.json from Open States (public domain).

Usage: python tools/build_reference.py PATH_TO_openstates_people_checkout
Each legislator carries start and end dates, so the same file is right before and after a turnover.
Committee members need no file: the tracker reads them from the Legislature's committee pages.
"""
import glob, json, sys, pathlib
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def legislators(src):
    rows = []
    for f in sorted(glob.glob(f"{src}/data/nm/legislature/*") + glob.glob(f"{src}/data/nm/retired/*")):
        p = yaml.safe_load(open(f, encoding="utf8"))
        cap = next((o for o in p.get("offices") or [] if o.get("classification") == "capitol"), {})
        for r in p.get("roles", []):
            end = str(r.get("end_date") or "9999-12-31")
            if r["type"] not in ("lower", "upper") or end < "2026-01-01":
                continue
            rows.append({"district": ("H" if r["type"] == "lower" else "S") + str(r["district"]),
                         "name": p["name"], "family": p.get("family_name") or p["name"].split()[-1],
                         "names": sorted({p["name"], *(o["name"] for o in p.get("other_names") or [])}),
                         "party": (p.get("party") or [{}])[-1].get("name"),
                         "email": p.get("email"), "phone": cap.get("voice"),
                         "start": str(r.get("start_date") or "0000-00-00"), "end": end,
                         "url": next((l["url"] for l in p.get("links") or [] if "nmlegis" in l["url"]), None)})
    return sorted(rows, key=lambda r: (r["district"][0], int(r["district"][1:]), r["start"]))



def main(src):
    """Write data/legislators.json, keeping the notes for people (_about, _example) at the top of the file."""
    path = DATA / "legislators.json"
    notes = {k: v for k, v in json.loads(path.read_text("utf8")).items() if k.startswith("_")}
    path.write_text(json.dumps({**notes, "legislators": legislators(src)}, indent=1, ensure_ascii=False) + "\n", encoding="utf8")


if __name__ == "__main__":
    main(sys.argv[1])
