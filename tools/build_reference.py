"""Rebuild data/districts.json, legislators.json, committees.json.

Usage: python tools/build_reference.py PATH_TO_openstates_people_checkout
Legislators come from Open States (public domain) and carry start/end dates, so
the same file is right before and after a turnover. Committee rosters are the
official 2026 handbook lists; replace them when 2027 assignments are published.
"""
import glob, json, re, sys, unicodedata, pathlib
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

HOUSE = """1 San Juan;2 San Juan;3 San Juan;4 San Juan;5 McKinley,San Juan;6 Cibola,McKinley;7 Valencia;8 Valencia;9 McKinley
22 Bernalillo,Torrance;23 Sandoval;32 Doña Ana,Hidalgo,Luna;38 Doña Ana,Sierra,Socorro;39 Catron,Grant,Hidalgo
40 Colfax,Mora,Rio Arriba,San Miguel,Taos;41 Rio Arriba,Sandoval,Santa Fe,Taos;42 Taos;43 Los Alamos,Sandoval,Santa Fe
44 Bernalillo,Sandoval;49 Catron,Sierra,Socorro,Valencia;50 Sandoval,Santa Fe;51 Otero;52 Doña Ana;53 Doña Ana,Otero
54 Eddy,Chaves,Otero;55 Eddy,Lea;56 Lincoln,Otero;57 Sandoval;60 Sandoval;58 Chaves;59 Chaves;61 Lea;62 Lea
63 Curry,De Baca,Guadalupe,Roosevelt,San Miguel;64 Chaves,Curry,Roosevelt;65 Rio Arriba,Sandoval,San Juan;66 Chaves,Eddy,Lea
67 Colfax,Curry,Harding,Quay,San Miguel,Union;68 Bernalillo;69 Bernalillo,Cibola,McKinley,San Juan,Socorro,Valencia;70 San Miguel,Torrance"""
SENATE = """1 San Juan;2 San Juan;3 McKinley,San Juan;4 Cibola,McKinley,San Juan;5 Los Alamos,Rio Arriba,Sandoval,Santa Fe
6 Los Alamos,Rio Arriba,Santa Fe,Taos;7 Curry,Harding,Quay,Union;8 Colfax,Guadalupe,Harding,Mora,Quay,San Miguel,Taos
9 Bernalillo,Sandoval;12 Bernalillo,Sandoval;19 Bernalillo,Sandoval,Santa Fe,Torrance;22 Bernalillo,McKinley,Rio Arriba,Sandoval,San Juan
24 Santa Fe;25 Santa Fe;27 Chaves,Curry,De Baca,Lea,Roosevelt;28 Grant,Hidalgo,Luna;29 Socorro,Valencia
30 Bernalillo,Cibola,McKinley,Socorro,Valencia;31 Doña Ana,Otero;32 Chaves,Eddy;33 Chaves,Lincoln,Otero;34 Eddy,Otero
35 Catron,Doña Ana,Grant,Hidalgo,Luna,Sierra,Socorro;36 Doña Ana;37 Doña Ana;38 Doña Ana;39 San Miguel,Santa Fe,Torrance,Valencia
40 Sandoval;41 Eddy,Lea;42 Chaves,Eddy,Lea"""

# code: (name, room, days, start, "chair; vice; ranking; members...") -- official 2026 handbook
COMMITTEES = {
"HAAWC": ("House Agriculture, Acequias & Water Resources", "315", "Tue Thu", "09:00", "Ortez;Cates;Zamora;Cadena;Herrera;Matthews;Mirabal Moya;Pettigrew;Rubio"),
"HAFC": ("House Appropriations & Finance", "307", "Mon Tue Wed Thu Fri", "13:30", "Small;Dixon;Chatfield;Baca;Brown;Dow;Duncan;Garratt;Hernandez Joseph;Herndon;Herrera;Little;Lujan;Pettigrew;Sanchez;Sariñana;Silva;Vincent"),
"HCEDC": ("House Commerce & Economic Development", "317", "Mon Wed Fri", "13:30", "Gallegos;Anyanonu;Hernandez Joshua;Armstrong;De La Cruz;Lente;Mason;Matthews;Murphy;Parajón;Serrato"),
"HCPAC": ("House Consumer & Public Affairs", "317", "Tue Thu", "13:30", "Ferrary;Rubio;Lord;Block;Romero Andrea;Thomson"),
"HEC": ("House Education", "309", "Mon Wed Fri", "08:30", "Romero Andrés;Garratt;Baca;Chatfield;Cullen;Garcia Martha;Gonzales;Gurrola;Lara;Mirabal Moya;Roybal Caballero;Torres-Velásquez;Vincent"),
"HENRC": ("House Energy, Environment & Natural Resources", "317", "Tue Thu", "08:30", "McQueen;Sariñana;Montoya;Abeyta;Dixon;García Miguel;Gurrola;Henry;Murphy;Sena Cortez;Small"),
"HGEIC": ("House Government, Elections & Indian Affairs", "305", "Mon Wed Fri", "08:30", "Johnson;Little;Block;Anyanonu;Borrego;Lujan;Mejia;Szczepanski;Zamora"),
"HHHC": ("House Health & Human Services", "307", "Mon Wed Fri", "08:30", "Thomson;Herndon;Jones;Anaya;Cates;Chávez Eleanor;Chavez Nicole;Ferrary;Martinez Alan;Sena Cortez"),
"HJC": ("House Judiciary", "309", "Mon Wed Fri", "13:30", "Chandler;Romero Andrea;Reeb;Abeyta;Chavez Nicole;Hall;Hochman-Vigil;Martinez Alan;Martínez Javier;McQueen;Szczepanski"),
"HLVMC": ("House Labor, Veterans' & Military Affairs", "315", "Tue Thu", "13:30", "Roybal Caballero;Chávez Eleanor;Terrazas;Anaya;García Miguel;Hall;Johnson;Mejia;Ortez;Reeb;Torres-Velásquez"),
"HRDLC": ("House Rural Development, Land Grants & Cultural Affairs", "305", "Tue Thu", "09:00", "Serrato;Sanchez;Mason;Cullen;Garcia Martha;Gonzales;Lord"),
"HTRC": ("House Taxation & Revenue", "317", "Mon Wed Fri", "08:30", "Lente;Cadena;Duncan;Chandler;Gallegos;Henry;Hernandez Joshua;Lundstrom;Martínez Javier;Montoya;Parajón;Silva;Terrazas"),
"HTPWC": ("House Transportation, Public Works & Capital Improvements", "309", "Tue Thu", "09:00", "De La Cruz;Lara;Brown;Armstrong;Borrego;Dow;Hernandez Joseph;Hochman-Vigil;Jones;Lundstrom;Romero Andrés"),
"HRC": ("House Rules & Order of Business", None, "", None, "Romero Andrea;Garratt;Armstrong;Chandler;Duncan;Gallegos;Hernandez Joshua;Hochman-Vigil;Johnson;Lara;Martinez Alan;Martínez Javier;Reeb;Romero Andrés;Szczepanski;Vincent"),
"SCONC": ("Senate Conservation", "311", "Tue Thu", "09:00", "Stefanics;Sedillo Lopez;Ezzell;Cervantes;Charley;Hamblen;O'Malley;Scott;Thornton"),
"SEC": ("Senate Education", "311", "Mon Wed Fri", "09:00", "Soules;Pope;Ramos;Boone;Ezzell;Figueroa;Hickey;Nava;Thornton"),
"SFC": ("Senate Finance", "322", "Mon Tue Wed Thu Fri", "13:30", "Muñoz;Shendo;Brandt;Campos;Gonzales;Lanier;Padilla;Steinborn;Tobiassen;Trujillo;Woods"),
"SHPAC": ("Senate Health & Public Affairs", "311", "Mon Wed Fri", "13:30", "López Linda;Hickey;Scott;Block;Charley;Gallegos;Nava;Pinto;Pope;Wilson"),
"SIRC": ("Senate Indian, Rural & Cultural Affairs", "303", "Tue Thu", "09:00", "Pinto;Soules;Sharer;Maestas;Sanchez"),
"SJC": ("Senate Judiciary", "321", "Mon Wed Fri", "13:00", "Cervantes;Maestas;Brantley;Boone;Duhigg;Sedillo Lopez;Stewart;Townsend;Wirth"),
"SRC": ("Senate Rules", "321", "Mon Wed Fri", "09:00", "Duhigg;Jaramillo;Townsend;Berghmans;Block;Brantley;Gallegos;López Linda;Stefanics;Stewart"),
"STBTC": ("Senate Tax, Business & Transportation", "321", "Tue Thu", "13:30", "Hamblen;Berghmans;Sanchez;Figueroa;Jaramillo;O'Malley;Ramos;Sharer;Wilson;Wirth"),
}
SNAPSHOT = "2026-01-21"

def plain(s):
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()

def districts():
    out = {}
    for ch, block, n in (("H", HOUSE, 70), ("S", SENATE, 42)):
        given = {}
        for part in re.split(r"[;\n]", block):
            num, names = part.strip().split(" ", 1)
            given[int(num)] = names.split(",")
        for d in range(1, n + 1):
            if d not in given:
                given[d] = (["Santa Fe"] if ch == "H" and 45 <= d <= 48 else
                            ["Doña Ana"] if ch == "H" and 33 <= d <= 37 else ["Bernalillo"])
            out[f"{ch}{d}"] = sorted(given[d])
    return out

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

def seat_of(member, chamber, legs):
    """Resolve a handbook surname (plus given name when ambiguous) to one district."""
    live = [l for l in legs if l["district"][0] == chamber and l["start"] <= SNAPSHOT <= l["end"]]
    def hits(words):
        return [l for l in live if all(any(re.search(rf"\b{re.escape(w)}\b", plain(n)) for n in l["names"]) for w in words)]
    full = hits(plain(member).split())
    if len(full) > 1:
        full = [l for l in full if plain(l["family"]).split()[-1] == plain(member).split()[0] or plain(l["family"]) == plain(member)] or full
    if len(full) != 1:
        raise SystemExit(f"cannot resolve {chamber} {member!r}: {[l['name'] for l in full]}")
    return full[0]["district"]

def committees(legs):
    out = {}
    for code, (name, room, days, start, members) in COMMITTEES.items():
        seats = [seat_of(m, code[0], legs) for m in members.split(";")]
        out[code] = {"name": name, "room": room, "days": days.split(), "start": start,
                     "chair": seats[0], "vice": seats[1], "ranking": seats[2], "seats": seats,
                     "as_of": "2026 session", "source": "https://www.nmlegis.gov/Publications/handbook/"
                     + ("House" if code[0] == "H" else "Senate") + "_Standing_Committees_26.pdf"}
    return out

def main(src):
    legs = legislators(src)
    dump = lambda n, o: (DATA / n).write_text(json.dumps(o, indent=1, ensure_ascii=False), encoding="utf8")
    dump("districts.json", districts()); dump("legislators.json", legs); dump("committees.json", committees(legs))

if __name__ == "__main__":
    main(sys.argv[1])
