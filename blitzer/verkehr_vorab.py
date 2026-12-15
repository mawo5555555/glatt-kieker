#!/usr/bin/env python3
"""Glatt-Kieker: Vorab-Anzeige "Unfaelle und Sperrungen auf deiner Strecke" (nur Planung, keine Warnung).
Quellen (alle ohne Schluessel/Registrierung):
 (1) Autobahn-API der Autobahn GmbH (verkehr.autobahn.de/o/autobahn): Warnungen, Sperrungen, Baustellen,
     gefiltert auf Korridor (500 m) um die Pendelstrecke; "Umfeld" (bis 5 km) getrennt.
 (2) Polizei-Brandenburg-RSS (Oberhavel, Ostprignitz-Ruppin): nur Titel/Datum/Link, Filter auf
     Verkehrsunfall/Sperrung/Vollsperrung/Stau, Ort muss zur Strecke passen (Orte/Strassen aus OSM).
Nur Standardbibliothek. Schreibt data/verkehr-vorab.json. Nutzt blitzer_vorab.py (gleiche Hilfsfunktionen)."""
import json, os, re, sys, time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blitzer_vorab as bv  # noqa: E402

HERE = bv.HERE
OUT = os.path.join(HERE, "..", "data", "verkehr-vorab.json")
UA = "glatt-kieker-verkehr-vorab/1.0 (+https://github.com/mawo5555555/glatt-kieker)"
bv.UA = UA
API = "https://verkehr.autobahn.de/o/autobahn/"
PUFFER_M = 500
UMFELD_M = 5000
POL_TAGE = 3
POL_STOFF = re.compile(r"verkehrsunfall|unfall|vollsperrung|sperrung|gesperrt|stau\b|verunfallt|kollidier|zusammenstoß|zusammenstoss|überschlag|kontrolle verloren|abgekommen|umgestürzt|umgekippt|kracht", re.I)
ART = {"warning": "Meldung", "closure": "Sperrung", "roadworks": "Baustelle"}


def cum_of(s):
    c = [0.0]
    for i in range(1, len(s)):
        c.append(c[-1] + bv.hav(s[i - 1], s[i]))
    return c


def norm(t):
    t = t.lower()
    t = t.replace("ß", "ss").replace("ä", "ae").replace("ö", "oe").replace("ü", "ue")
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def normref(r):
    r = re.sub(r"\bBAB\s*", "A", r, flags=re.I)
    return re.sub(r"[^A-Za-z0-9]", "", r).upper()


# ---------------- Autobahn ----------------
def holen(url):
    for v in range(3):
        try:
            return json.loads(bv.get(url, timeout=30))
        except Exception as e:
            err = e
            time.sleep(2 * (v + 1))
    raise err


def strecke_items(s, cum):
    roads = holen(API).get("roads", [])
    jobs = [(r, svc) for r in roads for svc in ART]

    def one(j):
        r, svc = j
        try:
            return r, svc, holen(API + "%s/services/%s" % (r, svc)).get(svc, [])
        except Exception as e:
            return r, svc, e

    treffer, umfeld, fehler = [], [], 0
    with ThreadPoolExecutor(max_workers=6) as ex:
        for r, svc, items in ex.map(one, jobs):
            if isinstance(items, Exception):
                fehler += 1
                continue
            for it in items:
                c = it.get("coordinate") or {}
                pts = (it.get("geometry") or {}).get("coordinates") or []
                if not pts and c:
                    pts = [[float(c["long"]), float(c["lat"])]]
                if not pts:
                    continue
                # Geometrie verdichten: alle Stuetzpunkte (Teilstuecke sind kurz)
                best = (1e18, 0.0)
                for p in pts[:: max(1, len(pts) // 400)]:
                    d = bv.nah_an_strecke((p[0], p[1]), s, cum)
                    if d[0] < best[0]:
                        best = d
                if best[0] > UMFELD_M:
                    continue
                m = bau(it, svc, r, best)
                (treffer if best[0] <= PUFFER_M else umfeld).append(m)
    return treffer, umfeld, fehler, len(roads)


def bau(it, svc, road, best):
    desc = [x for x in (it.get("description") or []) if x and x.strip()]
    text = " ".join(desc)
    ende = re.search(r"Ende:\s*(\d\d)\.(\d\d)\.(\d\d)(?:\s+um\s+(\d\d:\d\d))?", text)
    ende_iso = None
    if ende:
        ende_iso = "20%s-%s-%sT%s" % (ende.group(3), ende.group(2), ende.group(1), ende.group(4) or "23:59")
    gesperrt = str(it.get("isBlocked")).lower() == "true"
    titel = (it.get("title") or "").strip()
    typ = ART[svc]
    if svc == "warning":
        if re.search(r"unfall", titel + " " + text, re.I):
            typ = "Unfall"
        elif re.search(r"stau|stockend|zähfließend", titel + " " + text, re.I):
            typ = "Stau"
    if svc == "roadworks" and gesperrt:
        typ = "Baustelle (gesperrt)"
    # Beschreibung kuerzen: Zeitraum-Zeilen weglassen
    kern = [x for x in desc if not re.match(r"(Zeitraum|Beginn|Ende|\(Ende)", x)]
    return {"id": it.get("identifier"), "typ": typ, "strasse": road, "titel": titel,
            "ort": (it.get("subtitle") or "").strip(),
            "start": it.get("startTimestamp"), "ende": ende_iso, "zukunft": bool(it.get("future")),
            "gesperrt": gesperrt, "text": " ".join(kern)[:240],
            "abstand_m": int(best[0]), "km": round(best[1] / 1000.0, 1),
            "quelle": "Autobahn GmbH", "link": "https://www.autobahn.de/"}


# ---------------- OSM: Orte und Strassen am Korridor ----------------
def osm_namen(s, cum):
    lons = [p[0] for p in s]; lats = [p[1] for p in s]
    pad = 0.01
    bb = "%.4f,%.4f,%.4f,%.4f" % (min(lats) - pad, min(lons) - pad, max(lats) + pad, max(lons) + pad)
    q = ('[out:json][timeout:90];('
         'node["place"~"^(city|town|village|hamlet|suburb|locality)$"](%s);'
         'way["highway"~"^(motorway|trunk|primary|secondary|tertiary)$"]["ref"](%s);'
         ');out tags center;') % (bb, bb)
    j = bv.overpass(q)
    orte, refs = set(), set()
    for e in j["elements"]:
        t = e.get("tags", {})
        if e["type"] == "node" and t.get("name"):
            if bv.nah_an_strecke((e["lon"], e["lat"]), s, cum)[0] <= 2500:
                orte.add(t["name"])
        elif e["type"] == "way" and t.get("ref"):
            c = e.get("center") or {}
            if c and bv.nah_an_strecke((c["lon"], c["lat"]), s, cum)[0] <= 1500:
                for r in re.split(r"[;,]", t["ref"]):
                    refs.add(normref(r))
    return sorted(orte), sorted(refs)


# ---------------- Polizei ----------------
def polizei_teil(orte, refs):
    jetzt = datetime.now(timezone.utc)
    on = [(o, re.compile(r"(?<![a-z0-9])" + re.escape(norm(o)) + r"(?![a-z0-9])")) for o in orte]
    rs = set(refs)
    treffer, andere, ok = [], 0, False
    for kreis, url in bv.FEEDS:
        try:
            root = ET.fromstring(bv.get(url, timeout=30))
            ok = True
        except Exception as e:
            print("RSS-Fehler", kreis, e, file=sys.stderr)
            continue
        for it in root.iter("item"):
            titel = re.sub(r"\s+", " ", (it.findtext("title") or "")).strip()
            link = (it.findtext("link") or "").strip()
            beschr = re.sub(r"\s+", " ", it.findtext("description") or "").strip()
            if not POL_STOFF.search(titel + " " + beschr):
                continue
            try:
                dt = parsedate_to_datetime(it.findtext("pubDate"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
            except Exception:
                continue
            if jetzt - dt > timedelta(days=POL_TAGE) or not link.startswith("https://polizei.brandenburg.de/"):
                continue
            m = re.search(r"\(([^()]*)\)\s*$", titel)
            ortsteil = m.group(1).strip() if m else ""
            hay = norm(ortsteil)  # Ort im Titel ist massgeblich; Beschreibung nur fuer Strassen
            hit_ort = [o for o, rx in on if rx.search(hay)]
            kand = set(normref(x) for x in re.findall(r"\b(?:BAB\s*\d+|A\s?\d+|B\s?\d+|L\s?\d+|K\s?\d+)\b", titel + " " + ortsteil))
            hit_ref = sorted(kand & rs)
            if any(k.startswith("A") for k in kand - rs) and not hit_ref:
                andere += 1  # Autobahn/Strasse im Titel liegt nicht an der Strecke
                continue
            if not (hit_ort or hit_ref):
                andere += 1
                continue
            treffer.append({"titel": titel, "link": link, "datum": dt.astimezone().date().isoformat(),
                            "zeit": dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "kreis": kreis,
                            "ort": ortsteil, "nahe": (hit_ort + hit_ref)[:3]})
    treffer.sort(key=lambda x: x["zeit"], reverse=True)
    return treffer[:10], andere, ok


def main():
    s = json.load(open(os.path.join(HERE, "strecke.json")))["punkte"]
    cum = cum_of(s)
    try:
        alt = json.load(open(OUT))
    except Exception:
        alt = {}
    res = {"stand": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "strecke_km": round(cum[-1] / 1000.0, 1), "puffer_m": PUFFER_M, "umfeld_m": UMFELD_M,
           "polizei_tage": POL_TAGE}
    # Autobahn
    try:
        t, u, fehler, n = strecke_items(s, cum)
        ok = fehler <= max(3, n // 10)
        if ok:
            t.sort(key=lambda x: (x["km"], x["typ"])); u.sort(key=lambda x: x["abstand_m"])
            res["autobahn"] = {"ok": True, "strecken": n, "fehler": fehler, "treffer": t, "umfeld": u[:25], "umfeld_gesamt": len(u)}
        else:
            raise RuntimeError("zu viele Abruffehler: %d" % fehler)
    except Exception as e:
        print("Autobahn-API fehlgeschlagen:", e, file=sys.stderr)
        a = alt.get("autobahn") or {"treffer": [], "umfeld": []}
        a["ok"] = False
        res["autobahn"] = a
    # OSM-Namen
    try:
        orte, refs = osm_namen(s, cum)
        res["osm_ok"] = True
    except Exception as e:
        print("Overpass fehlgeschlagen:", e, file=sys.stderr)
        orte, refs = alt.get("orte") or [], alt.get("strassen") or []
        res["osm_ok"] = False
    res["orte"], res["strassen"] = orte, refs
    # Polizei
    p, andere, ok = polizei_teil(orte, refs)
    if ok:
        res["polizei"] = p
        res["polizei_andere"] = andere
    else:
        res["polizei"] = alt.get("polizei", [])
        res["polizei_andere"] = alt.get("polizei_andere", 0)
    res["polizei_ok"] = ok
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w").write(json.dumps(res, ensure_ascii=False, indent=1) + "\n")
    a = res["autobahn"]
    print("Autobahn Korridor:", len(a.get("treffer", [])), "Umfeld:", a.get("umfeld_gesamt", len(a.get("umfeld", []))),
          "ok" if a["ok"] else "FEHLER", "| Polizei:", len(res["polizei"]), "(andere Orte: %d)" % res["polizei_andere"],
          "| Orte/Strassen:", len(orte), len(refs))


if __name__ == "__main__":
    main()
