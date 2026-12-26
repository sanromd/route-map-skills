"""Read tracks (Flightradar24 KML, generic KML LineString, CSV) into one format: a list of [ISO time or None, lon, lat, alt_m].
Also reports distances: airborne (wheels-off to touchdown), gate to gate, and great-circle end to end."""
import csv, json, math, re
import xml.etree.ElementTree as ET
from pathlib import Path
from .geo import hav_km

KML = '{http://www.opengis.net/kml/2.2}'


def read_kml(path):
    root = ET.parse(path).getroot(); pts = []
    for pm in root.iter(KML + 'Placemark'):                 # Flightradar24: one Point per position, with <when>
        w = pm.find(f'.//{KML}when'); c = pm.find(f'.//{KML}Point/{KML}coordinates')
        if c is not None:
            lon, lat, *alt = map(float, c.text.strip().split(','))
            pts.append([w.text if w is not None else None, lon, lat, alt[0] if alt else 0.0])
    if not pts:                                              # generic: LineString or gx:Track
        for ls in root.iter(KML + 'LineString'):
            for tok in ls.find(KML + 'coordinates').text.split():
                lon, lat, *alt = map(float, tok.split(',')); pts.append([None, lon, lat, alt[0] if alt else 0.0])
        for tr in root.iter('{http://www.google.com/kml/ext/2.2}Track'):
            whens = [w.text for w in tr.iter(KML + 'when')]
            coords = [c.text for c in tr.iter('{http://www.google.com/kml/ext/2.2}coord')]
            for w, c in zip(whens, coords):
                lon, lat, *alt = map(float, c.split()); pts.append([w, lon, lat, alt[0] if alt else 0.0])
    if pts and all(p[0] for p in pts): pts.sort(key=lambda p: p[0])
    return pts


def read_csv_track(path):
    """CSV with columns lon, lat and optionally time (or timestamp/utc) and alt (or altitude, alt_m). Header names are case-insensitive."""
    with open(path, newline='', encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
    def col(r, *names):
        for n in names:
            for k in r:
                if k and k.strip().lower() == n: return r[k]
        return None
    pts = []
    for r in rows:
        lon, lat = col(r, 'lon', 'longitude', 'lng'), col(r, 'lat', 'latitude')
        if lon is None or lat is None: continue
        alt = col(r, 'alt', 'altitude', 'alt_m', 'altitude_m')
        pts.append([col(r, 'time', 'timestamp', 'utc', 'datetime'), float(lon), float(lat), float(alt) if alt not in (None, '') else 0.0])
    if pts and all(p[0] for p in pts): pts.sort(key=lambda p: p[0])
    return pts


def read_track(path):
    p = Path(path)
    return read_kml(p) if p.suffix.lower() in ('.kml',) else read_csv_track(p) if p.suffix.lower() in ('.csv', '.txt') else json.load(open(p))


def track_stats(pts):
    seg = lambda i: hav_km(pts[i][1], pts[i][2], pts[i + 1][1], pts[i + 1][2])
    air = [i for i, p in enumerate(pts) if (p[3] or 0) > 0]
    gate = sum(seg(i) for i in range(len(pts) - 1))
    out = {'points': len(pts), 'gate_to_gate_km': gate, 'great_circle_km': hav_km(pts[0][1], pts[0][2], pts[-1][1], pts[-1][2])}
    if air and len(air) < len(pts):
        i0, i1 = max(0, air[0] - 1), min(len(pts) - 1, air[-1] + 1)
        out.update(airborne_km=sum(seg(i) for i in range(i0, i1)), wheels_off=pts[i0][0], touchdown=pts[i1][0], i0=i0, i1=i1)
    gaps = []
    if all(p[0] for p in pts):
        from datetime import datetime
        t = [datetime.fromisoformat(p[0].replace('Z', '+00:00')) for p in pts]
        gaps = [(pts[i][0], round((t[i + 1] - t[i]).total_seconds() / 60, 1)) for i in range(len(t) - 1) if (t[i + 1] - t[i]).total_seconds() > 900 and (pts[i][3] or 0) > 0]
    out['airborne_gaps_min'] = gaps                 # gaps over 15 min while airborne: drawn as straight lines; distance is an underestimate
    return out


def airborne(pts):
    """The part of a track from the last ground point before take-off to the first after landing (if altitudes are present)."""
    s = track_stats(pts)
    return pts[s['i0']:s['i1'] + 1] if 'i0' in s else pts
