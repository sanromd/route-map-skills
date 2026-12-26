"""Place lookup with OpenStreetMap Nominatim, within its usage policy: an identifying User-Agent, at most one request per second,
and a local cache. Results go to places_geocoded.csv for you to confirm (set confirmed = yes) before any map uses them.
Places that already have lat/lon in trip.yaml are never looked up."""
import csv, json, time
from pathlib import Path
import requests
from .fetch import UA, data_dir

URL = 'https://nominatim.openstreetmap.org/search'
FIELDS = ['id', 'name', 'query', 'lat', 'lon', 'display_name', 'class', 'type', 'alternatives', 'confirmed']


def lookup(q, cache, n=3):
    if q in cache: return cache[q]
    time.sleep(1.1)
    r = requests.get(URL, params={'q': q, 'format': 'jsonv2', 'limit': n, 'addressdetails': 0, 'accept-language': 'en'}, headers={'User-Agent': UA}, timeout=30)
    r.raise_for_status(); cache[q] = r.json(); return cache[q]


def run(trip, log=print):
    cache_f = data_dir(trip.cfg['data_dir']) / 'geocode_cache.json'
    cache = json.loads(cache_f.read_text(encoding='utf-8')) if cache_f.exists() else {}
    out_f = trip.base / 'places_geocoded.csv'
    old = {r['id']: r for r in csv.DictReader(open(out_f, encoding='utf-8'))} if out_f.exists() else {}
    rows = []
    for p in trip.places.values():
        if p.get('lat') is not None and p.get('lon') is not None: continue
        if p['id'] in old and (old[p['id']].get('confirmed') or '').lower() in ('yes', 'y', 'true', '1'):
            rows.append(old[p['id']]); continue
        q = p.get('query') or p['name']
        try:
            res = lookup(q, cache)
        except Exception as e:
            log(f'  {p["id"]}: lookup failed ({e})'); res = []
        best = res[0] if res else {}
        alts = ' | '.join(f"{x['display_name']} ({float(x['lat']):.4f}, {float(x['lon']):.4f})" for x in res[1:])
        rows.append({'id': p['id'], 'name': p['name'], 'query': q, 'lat': best.get('lat', ''), 'lon': best.get('lon', ''), 'display_name': best.get('display_name', ''),
                     'class': best.get('category', best.get('class', '')), 'type': best.get('type', ''), 'alternatives': alts, 'confirmed': ''})
        log(f"  {p['id']}: {best.get('display_name', 'NOT FOUND')}")
    cache_f.write_text(json.dumps(cache, ensure_ascii=False), encoding='utf-8')
    with open(out_f, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, FIELDS); w.writeheader(); w.writerows(rows)
    log(f'wrote {out_f}: check each row, fix lat/lon if needed, and set confirmed = yes')
    return out_f


def apply_confirmed(trip):
    """Fill lat/lon of places from confirmed rows of places_geocoded.csv. Returns ids still missing coordinates."""
    f = trip.base / 'places_geocoded.csv'
    if f.exists():
        for r in csv.DictReader(open(f, encoding='utf-8')):
            p = trip.places.get(r['id'])
            if p and p.get('lat') is None and (r.get('confirmed') or '').lower() in ('yes', 'y', 'true', '1') and r['lat']:
                p['lat'], p['lon'] = float(r['lat']), float(r['lon'])
    return [pid for pid, p in trip.places.items() if p.get('lat') is None or p.get('lon') is None]
