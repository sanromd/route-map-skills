"""Trace rail legs on OpenStreetMap track: shortest path through the stations a leg serves.
One pass over a Geofabrik extract collects rail ways inside each leg's corridor (the box around its stations plus a margin) and
station nodes; the graph weights high-speed track at 1.0 and other track at `penalty` (default 1.6) for high-speed legs.
Leg fields: mode: rail, osm_region (Geofabrik name, e.g. asia/china), via: [station names, in order] (OSM name, name:en or
any name:* tag; or 'lat,lon'), highspeed: true|false. Writes build/rail/<leg>.json: coords, km, stations, lines used."""
import json, math
from pathlib import Path
import numpy as np


def _parse_ll(s):
    try:
        a, b = [float(x) for x in str(s).split(',')]; return (b, a)            # 'lat,lon' -> (lon, lat)
    except ValueError:
        return None


def extract(pbf, boxes, names, log=print, index_dir=None):
    """Rail ways intersecting any box, and station nodes whose name matches one of names (any name tag)."""
    import osmium
    from shapely.geometry import LineString, box as sbox
    B = [sbox(*b) for b in boxes]; want = {n.lower() for n in names}
    ways, stations = [], []
    import tempfile, os
    idxf = Path(index_dir or tempfile.gettempdir()) / 'tripmap_nodes.idx'
    idx = osmium.index.create_map(f'sparse_file_array,{idxf}')            # on disk: country extracts have too many nodes for RAM
    fp = osmium.FileProcessor(str(pbf)).with_locations(idx).with_filter(osmium.filter.KeyFilter('railway', 'public_transport'))
    for o in fp:
        t = o.tags
        if o.is_node() and (t.get('railway') in ('station', 'halt') or (t.get('public_transport') == 'station' and t.get('train') == 'yes')):
            nm = [v for k, v in t if k == 'name' or k.startswith('name:')]
            if any(v.lower() in want or v.lower().rstrip('站') in want for v in nm):
                stations.append({'lon': o.location.lon, 'lat': o.location.lat, 'names': nm, 'name': t.get('name'), 'name_en': t.get('name:en')})
        elif o.is_way() and t.get('railway') in ('rail', 'subway', 'light_rail'):
            if t.get('service') in ('yard', 'siding', 'spur', 'crossover'): continue
            try: g = LineString([(n.lon, n.lat) for n in o.nodes])
            except Exception: continue
            if any(g.intersects(b) for b in B):
                ways.append({'id': o.id, 'coords': list(g.coords), 'highspeed': t.get('highspeed') == 'yes', 'railway': t.get('railway'), 'name': t.get('name:en') or t.get('name')})
    del idx
    try: os.remove(idxf)
    except OSError: pass
    log(f'  rail ways {len(ways)}, stations matched {len(stations)}')
    return ways, stations


def route(ways, stops, highspeed=True, penalty=1.6, allow_subway=False):
    """Shortest path through stops [(lon, lat), ...] on the way network. Returns coords, metres, snap distances, line use."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import dijkstra
    from pyproj import Geod
    G = Geod(ellps='WGS84'); key = {}; xy = []; ei, ej, ew, eway = [], [], [], []
    def nid(c):
        k = (round(c[0], 7), round(c[1], 7))
        if k not in key: key[k] = len(xy); xy.append(k)
        return key[k]
    for w, f in enumerate(ways):
        if f['railway'] != 'rail' and not allow_subway: continue
        for a, b in zip(f['coords'][:-1], f['coords'][1:]):
            i, j = nid(a), nid(b); d = G.inv(a[0], a[1], b[0], b[1])[2]
            ei.append(i); ej.append(j); ew.append(d * (1.0 if (f['highspeed'] or not highspeed) else penalty)); eway.append(w)
    xy = np.array(xy); n = len(xy)
    A = coo_matrix((np.r_[ew, ew], (np.r_[ei, ej], np.r_[ej, ei])), shape=(n, n)).tocsr()
    deg = np.diff(A.indptr) > 0
    def cands(lon, lat, k=15):
        d = np.hypot((xy[:, 0] - lon) * math.cos(math.radians(lat)), xy[:, 1] - lat) * 111.2; d[~deg] = np.inf
        o = np.argsort(d)[:k]; return [(int(i), float(d[i])) for i in o if d[i] < 3.0]
    nodes, snaps = [], []
    for s0, s1 in zip(stops[:-1], stops[1:]):
        found = None
        for a, da in cands(*s0):
            dist, pred = dijkstra(A, indices=a, return_predecessors=True)
            for b, db in cands(*s1, 40):
                if np.isfinite(dist[b]):
                    p = [b]
                    while p[-1] != a: p.append(pred[p[-1]])
                    found = (p[::-1], da, db); break
            if found: break
        if not found: raise RuntimeError(f'no rail path between {s0} and {s1}; widen the corridor or add a via station')
        p, da, db = found; snaps.append((round(da, 2), round(db, 2)))
        nodes += p if not nodes else p[1:]
    coords = xy[nodes].tolist()
    metres = sum(G.inv(a[0], a[1], b[0], b[1])[2] for a, b in zip(coords[:-1], coords[1:]))
    return coords, metres, snaps


def run(trip, log=print):
    from .fetch import osm_extract, data_dir
    root = data_dir(trip.cfg['data_dir']); out_dir = trip.build / 'rail'; out_dir.mkdir(parents=True, exist_ok=True)
    legs = [l for l in trip.legs if l['mode'] == 'rail' and l.get('via')]
    by_region = {}
    for l in legs: by_region.setdefault(l.get('osm_region') or trip.cfg.get('osm_region'), []).append(l)
    for region, ls in by_region.items():
        if not region: raise SystemExit('rail legs need osm_region (Geofabrik name, e.g. asia/china) on the leg or at the top of trip.yaml')
        pbf = osm_extract(region, root, log)
        boxes, names, fixed = [], set(), {}
        for l in ls:
            pts = []
            for v in l['via']:
                ll = _parse_ll(v) or (lambda p: (p['lon'], p['lat']) if p and p.get('lat') is not None else None)(trip.places.get(v))
                if ll: fixed[v] = ll; pts.append(ll)
                else: names.add(v)
            for e in ('from', 'to'):
                p = trip.places[l[e]]
                if p.get('lat') is not None: pts.append((p['lon'], p['lat']))
            if pts:
                lo = [p[0] for p in pts]; la = [p[1] for p in pts]; m = l.get('corridor_deg', 0.6)
                boxes.append((min(lo) - m, min(la) - m, max(lo) + m, max(la) + m))
        log(f'rail: reading {pbf.name} for {len(ls)} leg(s)')
        ways, stations = extract(pbf, boxes, names, log, index_dir=root)
        def where(v):
            if v in fixed: return fixed[v]
            c = [s for s in stations if v.lower() in [x.lower() for x in s['names']] or v.lower() in [x.lower().rstrip('站') for x in s['names']]]
            if not c: raise SystemExit(f'station not found in OSM: {v!r}; give "lat,lon" or a place id instead')
            return (c[0]['lon'], c[0]['lat'])
        for l in ls:
            stops = [where(v) for v in l['via']]
            coords, m, snaps = route(ways, stops, highspeed=l.get('highspeed', True), penalty=l.get('penalty', 1.6))
            json.dump({'km': m / 1000, 'coords': coords, 'via': l['via'], 'stations': stops, 'snaps_km': snaps}, open(out_dir / f"{l['id']}.json", 'w'))
            log(f"  {l['id']}: {m / 1000:.1f} km via {', '.join(l['via'])} (station snaps {snaps} km)")
