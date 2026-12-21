#!/usr/bin/env python3
"""Glatt-Kieker: Vorab-Übersicht Geschwindigkeitskontrollen (nur Planung, keine Warnung).
Holt (1) feste Anlagen aus OpenStreetMap (Overpass) im Korridor um die Pendelstrecke,
(2) Titel/Link/Datum passender Polizei-Brandenburg-Pressemeldungen (RSS).
Nur Standardbibliothek. Schreibt data/blitzer-vorab.json."""
import json, math, os, re, sys, time, urllib.request, urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "data", "blitzer-vorab.json")
UA = "glatt-kieker-vorab/1.0 (+https://github.com/mawo5555555/glatt-kieker)"
PUFFER_M = 300
MIRRORS = ["https://overpass-api.de/api/interpreter",
           "https://overpass.kumi.systems/api/interpreter",
           "https://overpass.private.coffee/api/interpreter"]
FEEDS = [("Oberhavel", "https://polizei.brandenburg.de/pressemeldungen/rss/region/35139"),
         ("Ostprignitz-Ruppin", "https://polizei.brandenburg.de/pressemeldungen/rss/region/35138")]
STARK = re.compile(r"geschwindigkeitskontroll|geschwindigkeitsmess|geschwindigkeitsüberwach|blitzer|blitz-?marathon|geblitzt|radar|raser|roadpol|speedmarathon|speed-?marathon|speedweek|speed-?woche|tempokontroll|kontrollwoche|lasermess|messstelle", re.I)
SCHWACH = re.compile(r"kontroll", re.I)
TEMPO = re.compile(r"geschwindigkeit|tempo", re.I)
UNFALL = re.compile(r"kontrolle verloren|kontrollverlust|verlor.{0,20}kontrolle|geschwindigkeit (un|nicht)|angepasst|unfall|verletzt|verunfallt", re.I)


def passt(titel, beschr):
    t = titel + " " + beschr
    if STARK.search(t):
        return True
    return bool(SCHWACH.search(t) and TEMPO.search(t) and not UNFALL.search(titel))
MAX_ALTER_TAGE = 60


def lade_strecke():
    """Strecke (+ Ersatzliste Orte/Straßen) liegt nicht im öffentlichen Repo:
    in der Action aus dem Secret STRECKE_JSON, lokal aus ../../data/strecke.json."""
    roh = os.environ.get("STRECKE_JSON")
    if not roh:
        with open(os.path.join(HERE, "..", "..", "data", "strecke.json")) as f:
            roh = f.read()
    return json.loads(roh)


def get(url, data=None, timeout=60):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def hav(a, b):  # Meter, Punkte (lon,lat)
    R = 6371000.0
    p1, p2 = math.radians(a[1]), math.radians(b[1])
    dl = math.radians(b[0] - a[0]); dp = p2 - p1
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def nah_an_strecke(pt, strecke, cum):
    """kleinster Abstand (m) und Strecken-km des Fußpunkts (lokal-ebene Näherung je Segment)"""
    k = math.cos(math.radians(pt[1]))
    best = (1e18, 0.0)
    for i in range(len(strecke) - 1):
        ax, ay = strecke[i]; bx, by = strecke[i + 1]
        dx, dy = (bx - ax) * k, by - ay
        px, py = (pt[0] - ax) * k, pt[1] - ay
        L2 = dx * dx + dy * dy
        t = 0 if L2 == 0 else max(0, min(1, (px * dx + py * dy) / L2))
        ex, ey = px - t * dx, py - t * dy
        d = math.hypot(ex, ey) * 111195.0
        if d < best[0]:
            seg = hav(strecke[i], strecke[i + 1])
            best = (d, cum[i] + t * seg)
    return best


def overpass(query):
    fehler = []
    for versuch in range(3):
        for m in MIRRORS:
            try:
                raw = get(m, urllib.parse.urlencode({"data": query}).encode(), timeout=90)
                j = json.loads(raw)
                if "elements" in j:
                    return j
                fehler.append(m + ": keine elements")
            except Exception as e:
                fehler.append("%s: %s" % (m, e))
        time.sleep(20 * (versuch + 1))
    raise RuntimeError("; ".join(fehler[-4:]))


def osm_teil(strecke, cum):
    lons = [p[0] for p in strecke]; lats = [p[1] for p in strecke]
    pad = 0.01
    bb = "%.4f,%.4f,%.4f,%.4f" % (min(lats) - pad, min(lons) - pad, max(lats) + pad, max(lons) + pad)
    q = ('[out:json][timeout:60];('
         'node["highway"="speed_camera"](%s);'
         'node["enforcement"="maxspeed"](%s);'
         ');out body;'
         'node["place"~"^(city|town|village|hamlet|suburb)$"](%s);out body;') % (bb, bb, bb)
    j = overpass(q)
    stand = (j.get("osm3s") or {}).get("timestamp_osm_base")
    cams, orte = {}, []
    for e in j["elements"]:
        t = e.get("tags", {})
        if e.get("type") != "node":
            continue
        if "place" in t and t.get("name"):
            orte.append((t["name"], (e["lon"], e["lat"])))
        elif t.get("highway") == "speed_camera" or t.get("enforcement") == "maxspeed":
            cams[e["id"]] = e
    treffer = []
    for i, e in cams.items():
        pt = (e["lon"], e["lat"])
        d, km = nah_an_strecke(pt, strecke, cum)
        if d > PUFFER_M:
            continue
        t = e.get("tags", {})
        ort = None
        if orte:
            ort = min(orte, key=lambda o: hav(pt, o[1]))[0]
        richt = t.get("direction") or t.get("camera:direction")
        treffer.append({"id": i, "lat": round(e["lat"], 5), "lon": round(e["lon"], 5),
                        "km": round(km / 1000.0, 1), "abstand_m": int(d), "ort": ort,
                        "limit": t.get("maxspeed"), "richtung": richt,
                        "name": t.get("name") or t.get("ref")})
    treffer.sort(key=lambda x: x["km"])
    return treffer, stand


def polizei_teil():
    heute = datetime.now(timezone.utc)
    out, ok = [], False
    for kreis, url in FEEDS:
        try:
            root = ET.fromstring(get(url, timeout=30))
            ok = True
        except Exception as e:
            print("RSS-Fehler", kreis, e, file=sys.stderr)
            continue
        for it in root.iter("item"):
            titel = (it.findtext("title") or "").strip()
            link = (it.findtext("link") or "").strip()
            beschr = it.findtext("description") or ""
            if not passt(titel, beschr):
                continue
            try:
                dt = parsedate_to_datetime(it.findtext("pubDate"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
            except Exception:
                continue
            if heute - dt > timedelta(days=MAX_ALTER_TAGE) or not link.startswith("https://polizei.brandenburg.de/"):
                continue
            out.append({"titel": titel, "link": link, "datum": dt.date().isoformat(), "kreis": kreis})
    out.sort(key=lambda x: x["datum"], reverse=True)
    return out[:8], ok


def main():
    s = lade_strecke()["punkte"]
    cum = [0.0]
    for i in range(1, len(s)):
        cum.append(cum[-1] + hav(s[i - 1], s[i]))
    alt = {}
    try:
        alt = json.load(open(OUT))
    except Exception:
        pass
    res = {"stand": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "strecke_km": round(cum[-1] / 1000.0, 1), "puffer_m": PUFFER_M}
    try:
        t, st = osm_teil(s, cum)
        res["osm"] = {"ok": True, "datenstand": st, "treffer": t}
    except Exception as e:
        print("Overpass fehlgeschlagen:", e, file=sys.stderr)
        o = alt.get("osm") or {"treffer": []}
        o["ok"] = False  # alte Treffer bleiben, Oberfläche zeigt „veraltet“
        res["osm"] = o
    p, ok = polizei_teil()
    if ok:
        res["polizei"] = p
    else:
        res["polizei"] = alt.get("polizei", [])
    res["polizei_ok"] = ok
    txt = json.dumps(res, ensure_ascii=False, indent=1) + "\n"
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w").write(txt)
    print("OSM-Treffer:", len(res["osm"].get("treffer", [])), "ok" if res["osm"]["ok"] else "FEHLER",
          "| Polizei-Treffer:", len(res["polizei"]))


if __name__ == "__main__":
    main()
