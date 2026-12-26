"""Build a layer-tagged route-map page (HTML, 3 840 x 2 160 by default) over a rendered painting.
Every element carries data-layer, so the same page drives the 8K PNG, the layered PDF/SVG, the zoomable viewer and the videos.
Layers: paper, base-map, borders, towns, geo-labels, furniture, city-<place id>, leg-<leg id>, title, legend, trip-info, credits."""
import html, json, math
from pathlib import Path
import numpy as np
from shapely.geometry import LineString, box
from .geo import Projection, path_km, gc_points, geodesic_km, CX
from . import style as ST

nb = ' '; th = ' '
f1 = lambda v: f'{v:.1f}'
esc = lambda s: html.escape(str(s), quote=True)


def long_date(d):
    import datetime as dt
    try:
        x = dt.date.fromisoformat(str(d)[:10]); return f'{x.day} {x.strftime("%B")}'
    except (ValueError, TypeError):
        return str(d or '')


def fmt_km(v, approx=False, unc=None):
    n = int(round(v / 10) * 10) if approx else int(round(v))
    s = f'{n:,}'.replace(',', th) + nb + 'km'
    if unc: s = s.replace(nb + 'km', f'{nb}±{nb}{int(round(unc))}{nb}km')
    return ('≈' + nb if approx else '') + s


def nice_km(target):
    for v in (10, 20, 50, 100, 200, 250, 500, 1000, 2000, 5000):
        if v >= target: return v
    return 5000


def leg_geometry(trip, leg, places):
    """(lon, lat) points along the leg, and its route distance in km with an approximate flag.
    air: track file (airborne part) or great-circle arc; rail: build/rail/<id>.json from `tripmap route`, else straight;
    car/ship: straight between the ends (stylised, distance marked approximate unless km is given)."""
    from .ingest import read_track, airborne
    a, b = places[leg['from']], places[leg['to']]
    km = leg.get('km'); approx = bool(leg.get('approx', leg['mode'] in ('car', 'ship') and km is None))
    if leg.get('track'):
        pts = airborne(read_track(trip.file(leg['track'])))
        coords = [(p[1], p[2]) for p in pts]
        if km is None: km = path_km(coords)
    elif leg['mode'] == 'rail' and (trip.build / 'rail' / f"{leg['id']}.json").exists():
        r = json.load(open(trip.build / 'rail' / f"{leg['id']}.json")); coords = [tuple(c) for c in r['coords']]
        if km is None: km = r['km']
    elif leg['mode'] == 'air':
        coords = gc_points(a['lon'], a['lat'], b['lon'], b['lat'], 96)
    else:
        coords = [(a['lon'], a['lat'])] + [tuple(v) for v in (leg.get('via_coords') or [])] + [(b['lon'], b['lat'])]
    gc = geodesic_km(a['lon'], a['lat'], b['lon'], b['lat'])
    if km is None: km = gc * (1.15 if leg['mode'] in ('car', 'ship') else 1.0)
    return coords, float(km), approx, gc


def build(trip, name, relief_base, out_html, local_fonts=True, log=print):
    M = trip.maps[name]; pg = M['page']
    PW, PH, MX, MY, MW = pg['width'], pg['height'], pg['map_left'], pg['map_top'], pg['map_width']
    pr = Projection(f'{relief_base}.json', f'{relief_base}_Hc.npy', MX, MY, MW)
    W, H, u, N = pr.W, pr.H, pr.u, pr.N; MH = pr.MH
    L0, L1, B0, T1 = pr.L0, pr.L1, pr.B0, pr.T1
    k = lambda v: f1(v * u)
    S = trip.style; col = S['mode_colours']
    places = trip.places
    legs = [l for l in trip.legs if M['legs'] == 'all' or l['id'] in M['legs']]
    shown = set(M['places']) if M['places'] != 'all' else {l[e] for l in legs for e in ('from', 'to')} | {p for p in places if places[p].get('kind') == 'home'}
    dash = {'air': f'{k(10)} {k(9)}', 'rail': None, 'car': f'{k(0.5)} {k(6)}', 'ship': f'{k(6)} {k(5)}'}

    def path(pts):
        xy = [pr.P(*p) for p in pts]
        if len(xy) > 2: xy = list(LineString(xy).simplify(0.6 * u).coords)
        return 'M' + ' L'.join(f'{f1(x)},{f1(y)}' for x, y in xy)

    svg = [f'<svg viewBox="0 0 {W} {H}" width="100%" height="100%" style="position: absolute; inset: 0; overflow: visible" role="img" aria-label="{esc(trip.cfg["trip"]["title"])} route map">',
           f'<defs><filter id="halo" filterUnits="userSpaceOnUse" x="{-W}" y="{-H}" width="{3 * W}" height="{3 * H}"><feGaussianBlur stdDeviation="{k(2.2)}"></feGaussianBlur></filter></defs>']
    # borders
    try:
        import geopandas as gpd
        from .fetch import land_borders, data_dir
        bl = gpd.read_file(land_borders(data_dir(trip.cfg['data_dir']), M['worldview'], log))
        ex = M.get('extend') or {}; e2 = ex.get('ext') or [L0, L1, B0, T1]      # include a video-only extension, so its borders exist too
        bb = box(min(L0, e2[0]), B0, max(L1, e2[1]), T1); bp = []
        for g in bl[bl.intersects(bb)].geometry.intersection(bb):
            for ls in ([g] if g.geom_type == 'LineString' else list(getattr(g, 'geoms', []))):
                if ls.geom_type == 'LineString' and len(ls.coords) > 1:
                    bp.append('M' + ' L'.join(f'{f1(x)},{f1(y)}' for x, y in (pr.P(*c[:2]) for c in ls.simplify(0.01).coords)))
        svg.append(f'<path data-layer="borders" d="{" ".join(bp)}" fill="none" stroke="#6f5f52" stroke-width="{k(1.5)}" stroke-dasharray="{k(7)} {k(4)} {k(1.5)} {k(4)}" stroke-linejoin="round" opacity="0.62"></path>')
    except Exception as e:
        log(f'borders skipped: {e}')
    # routes: all glows first (so no glow veils another leg's line), then lines
    geo = {}
    for l in legs:
        geo[l['id']] = leg_geometry(trip, l, places)
    for l in legs:
        svg.append(f'<g data-layer="leg-{esc(l["id"])}" data-part="halo"><path d="{path(geo[l["id"]][0])}" fill="none" stroke="#fbf6ec" stroke-width="{k(9)}" stroke-linecap="round" stroke-linejoin="round" opacity="0.55" filter="url(#halo)"></path></g>')
    for l in legs:
        da = dash.get(l['mode']); da = f' stroke-dasharray="{da}"' if da else ''
        svg.append(f'<g data-layer="leg-{esc(l["id"])}"><path d="{path(geo[l["id"]][0])}" fill="none" stroke="{col[l["mode"]]}" stroke-width="{k(3.6)}" stroke-linecap="round" stroke-linejoin="round"{da}></path></g>')
    # markers
    visits = [p for p in places.values() if p.get('kind', 'visit') == 'visit' and p['id'] in shown]
    vnum = {p['id']: i + 1 for i, p in enumerate(sorted(visits, key=lambda p: (p.get('date_from') or '', p.get('seq') or 0)))}
    for pid in shown:
        p = places[pid]; x, y = pr.P(p['lon'], p['lat']); kind = p.get('kind', 'visit')
        if kind == 'home':
            svg.append(f'<g data-layer="city-{esc(pid)}"><path d="M{f1(x - 30)},{f1(y + 27)} L{f1(x - 30)},{f1(y - 6)} L{f1(x)},{f1(y - 36)} L{f1(x + 30)},{f1(y - 6)} L{f1(x + 30)},{f1(y + 27)} Z" transform="translate({f1(x)} {f1(y)}) scale({u / 4.06:.3f}) translate({f1(-x)} {f1(-y)})" fill="{S["ink"]}" stroke="#fffaf0" stroke-width="8.9" stroke-linejoin="round"></path></g>')
        elif kind == 'airport':
            svg.append(f'<circle data-layer="city-{esc(pid)}" cx="{f1(x)}" cy="{f1(y)}" r="{k(4.5)}" fill="#fffaf0" stroke="{S["ink"]}" stroke-width="{k(2)}"></circle>')
        elif kind == 'town':
            svg.append(f'<circle data-layer="city-{esc(pid)}" cx="{f1(x)}" cy="{f1(y)}" r="{k(3.2)}" fill="{S["ink"]}"></circle>')
        else:
            svg.append(f'<g data-layer="city-{esc(pid)}"><circle cx="{f1(x)}" cy="{f1(y)}" r="{k(10)}" fill="{S["ink"]}" stroke="#fffaf0" stroke-width="{k(2.2)}"></circle>'
                       f'<text x="{f1(x)}" y="{f1(y + 4.6 * u)}" text-anchor="middle" style="font: 600 {k(13)}px \'Source Sans 3\', sans-serif; fill: #fffaf0">{vnum[pid]}</text></g>')
    for t in M['towns']:
        x, y = pr.P(t['lon'], t['lat'])
        svg.append(f'<circle data-layer="towns" cx="{f1(x)}" cy="{f1(y)}" r="{k(3.4)}" fill="#fffaf0" stroke="#5e4c3e" stroke-width="{k(1.6)}"></circle>')
    # graticule (ground level), labels outside the frame
    step = 5 if (T1 - B0) <= 30 else 10
    gr = [f'<g data-layer="furniture" aria-hidden="true" style="font: italic 600 {k(22)}px {ST.SER}; fill: #4a3c32">']
    for lat in range(int(math.ceil(B0 / step) * step), int(T1) + 1, step):
        yy = (T1 - lat) * N * pr.TILT + pr.TOP
        gr.append(f'<line x1="{k(-10)}" y1="{f1(yy)}" x2="{k(10)}" y2="{f1(yy)}" stroke="#7e7369" stroke-width="{k(1.4)}"></line><text x="{k(-14)}" y="{f1(yy + 7 * u)}" text-anchor="end">{abs(lat)}°{"N" if lat >= 0 else "S"}</text>')
    lstep = 5 if (L1 - L0) <= 30 else 10
    for lon in range(int(math.ceil(L0 / lstep) * lstep), int(L1) + 1, lstep):
        xx = (lon - L0) * CX * N
        gr.append(f'<line x1="{f1(xx)}" y1="{k(-6)}" x2="{f1(xx)}" y2="{k(12)}" stroke="#7e7369" stroke-width="{k(1.4)}"></line><text x="{f1(xx)}" y="{k(-14)}" text-anchor="middle">{abs(lon)}°{"E" if lon >= 0 else "W"}</text>')
    gr.append('</g>'); svg += gr
    # scale bar: two segments of a round distance, about 7 % of the map width each
    segkm = nice_km(0.07 * MW * pr.km_per_px_ew(30)); seg = segkm / 111.32 * N
    sx, sy = W * 0.62, H - 70 * u
    ft = f"400 {k(20)}px 'Source Sans 3', sans-serif"
    grp = lambda v: f'{v:,}'.replace(',', th)
    svg.append(f'<g data-layer="furniture" transform="translate({f1(sx)},{f1(sy)})"><rect x="0" y="0" width="{f1(seg)}" height="{k(8)}" fill="{S["ink"]}"></rect>'
               f'<rect x="{f1(seg)}" y="0" width="{f1(seg)}" height="{k(8)}" fill="#fffaf0" stroke="{S["ink"]}" stroke-width="{k(1.4)}"></rect>'
               f'<text x="0" y="{k(-8)}" style="font: {ft}; fill: #3f362f">0</text><text x="{f1(seg)}" y="{k(-8)}" text-anchor="middle" style="font: {ft}; fill: #3f362f">{grp(segkm)}</text>'
               f'<text x="{f1(2 * seg)}" y="{k(-8)}" text-anchor="middle" style="font: {ft}; fill: #3f362f">{grp(2 * segkm)}{nb}km</text>'
               f'<text x="0" y="{k(32)}" style="font: italic 500 {k(20)}px {ST.SER}; fill: #3f3730">E–W scale at 30°N (oblique view)</text></g>')
    svg.append(f'<g data-layer="furniture" transform="translate({f1(W - 60 * u)},{f1(150 * u)}) scale({u * 1.15:.3f})"><path d="M0,-34 L10,8 L0,0 L-10,8 Z" fill="{S["ink"]}"></path><text y="28" text-anchor="middle" style="font: 400 16px \'Source Sans 3\', sans-serif; fill: #3f362f">N</text></g>')
    svg.append('</svg>')

    # HTML labels (positions relative to the map container)
    TR = {'center': 'translate(-50%, -50%)', 'left': 'translate(0, -50%)', 'right': 'translate(-100%, -50%)',
          'above': 'translate(-50%, -100%)', 'below': 'translate(-50%, 0)'}
    def lab(layer, cls, text, lon, lat, dx=0, dy=0, anchor='center'):
        x, y = pr.css(lon, lat)
        return f'<div data-layer="{layer}" class="{cls}" style="left: {x - MX + dx:.1f}px; top: {y - MY + dy:.1f}px; transform: {TR[anchor]}">{esc(text)}</div>'
    labels = []
    clsmap = {'country': 'lb-cty', 'sea': 'lb-sea', 'range': 'lb-range', 'desert': 'lb-dsrt', 'river': 'lb-river', 'town': 'lb-town'}
    for g in M['labels']:
        labels.append(lab('geo-labels', clsmap.get(g.get('cls', 'country'), 'lb-cty'), g['text'], g['lon'], g['lat'], g.get('dx', 0), g.get('dy', 0)))
    side_off = {'right': (16, 0, 'left'), 'left': (-16, 0, 'right'), 'above': (0, -16, 'above'), 'below': (0, 16, 'below')}
    for t in M['towns']:
        dx, dy, an = side_off[t.get('side', 'right')]
        labels.append(lab('towns', 'lb-town', t['name'], t['lon'], t['lat'], dx * 0.7, dy * 0.7, an))
    for pid in shown:
        p = places[pid]; dx, dy, an = side_off[p.get('side') or 'right']
        cls = {'airport': 'lb-ap', 'home': 'lb-city', 'town': 'lb-town'}.get(p.get('kind', 'visit'), 'lb-city')
        labels.append(lab(f'city-{pid}', cls, p.get('label') or p['name'], p['lon'], p['lat'], dx + p.get('dx', 0), dy + p.get('dy', 0), an))
    for l in legs:
        if l.get('label') and l['mode'] == 'air' and l.get('label_at'):
            lon, lat = l['label_at']; labels.append(lab(f'leg-{l["id"]}', 'lb-flt', l['label'], lon, lat))

    # panel: title, legend, trip information, credits
    def legrow(l):
        c, km, ap, gc = geo[l['id']]
        a, b = places[l['from']], places[l['to']]
        mode = {'air': 'Flight', 'rail': 'Rail', 'car': 'Car', 'ship': 'Ship'}[l['mode']]
        title = f"{mode}{' ' + l['label'] if l.get('label') and l['mode'] == 'air' else ''}{', ' + long_date(l['date']) if l.get('date') else ''}"
        return (f'<div style="display: flex; flex-direction: column; gap: 2px; padding: 6px 0"><span style="font: italic 500 31px/1.15 {ST.SER}">{esc(title)}</span>'
                f'<span style="font: 400 24px/1.25 \'Source Sans 3\', sans-serif; color: #4f453d">{esc(a.get("label") or a["name"])} → {esc(b.get("label") or b["name"])} · {fmt_km(gc)} / {fmt_km(km, ap)}</span></div>')
    tot_gc = sum(geo[l['id']][3] for l in legs); tot = sum(geo[l['id']][1] for l in legs)
    approx_any = any(geo[l['id']][2] for l in legs)
    bym = {}
    for l in legs: bym[l['mode']] = bym.get(l['mode'], 0) + geo[l['id']][1]
    t = trip.cfg['trip']
    legend = ''.join(f'<span style="display: flex; align-items: center; gap: 10px"><svg width="56" height="10" viewBox="0 0 56 10"><line x1="3" y1="5" x2="53" y2="5" stroke="{col[m]}" stroke-width="4" stroke-linecap="round"{(" stroke-dasharray=" + chr(34) + {"air": "10 9", "car": "0.5 9", "ship": "6 5"}[m] + chr(34)) if m != "rail" else ""}></line></svg>{nm}</span>'
                     for m, nm in (('air', 'Air'), ('rail', 'Rail'), ('car', 'Car'), ('ship', 'Ship')) if m in bym)
    cols = [legs[i:i + 4] for i in range(0, len(legs), 4)]
    panel = (f'<div style="position: absolute; top: {MY + MH + 80:.0f}px; left: {MX}px; width: {MW}px; display: flex; gap: 46px; align-items: flex-start">'
             f'<div style="flex: none; width: 760px; display: flex; flex-direction: column; gap: 14px">'
             f'<div data-layer="title"><span style="font: 600 24px/1.2 \'Source Sans 3\', sans-serif; letter-spacing: 0.2em; text-transform: uppercase; color: #6a5646">{esc(t.get("kicker", ""))}</span>'
             f'<h1 style="margin: 6px 0 0; font: 600 68px/1.0 {ST.SER}; color: #2a221c">{esc(t["title"])}</h1>'
             f'<div style="font: italic 500 40px/1.2 {ST.SER}; color: #4a3c32; margin-top: 8px">{esc(t.get("subtitle", ""))}</div></div>'
             f'<div data-layer="legend" style="display: flex; gap: 30px; flex-wrap: wrap; font: 400 26px \'Source Sans 3\', sans-serif; color: #4f453d">{legend}</div>'
             f'<div data-layer="trip-info" style="display: flex; flex-direction: column; gap: 8px; border-top: 2px solid #c9b9a4; padding-top: 10px">'
             f'<div style="display: flex; justify-content: space-between"><span style="font: 600 34px {ST.SER}">Great-circle total</span><span style="font: 600 32px \'Source Sans 3\', sans-serif">{fmt_km(tot_gc)}</span></div>'
             f'<div style="display: flex; justify-content: space-between"><span style="font: 600 34px {ST.SER}">Distance travelled</span><span style="font: 600 32px \'Source Sans 3\', sans-serif; color: #4a3626">{fmt_km(tot, approx_any)}</span></div>'
             f'<p style="margin: 0; font: 400 24px/1.38 \'Source Sans 3\', sans-serif; color: #4f453d">By mode: ' + ', '.join(f'{nm} {fmt_km(bym[m], m in ("car", "ship"))}' for m, nm in (('air', 'air'), ('rail', 'rail'), ('car', 'car'), ('ship', 'ship')) if m in bym)
             + '. Leg figures: great-circle / route.</p></div></div>'
             f'<div data-layer="trip-info" style="flex: 1; display: flex; gap: 40px">' + ''.join(f'<div style="flex: 1; min-width: 0">{"".join(legrow(l) for l in c)}</div>' for c in cols) + '</div></div>')
    credits = (f'<div data-layer="credits" style="position: absolute; left: {MX}px; bottom: 26px; font: 400 20px/1.3 \'Source Sans 3\', sans-serif; color: #6a5e54">'
               f'Relief: ETOPO 2022 (NOAA NCEI) · Coast: © OpenStreetMap contributors (ODbL) · Rivers, lakes, borders ({esc(M["worldview"])} view): Natural Earth'
               + (' · Rail: © OpenStreetMap contributors' if any(l['mode'] == 'rail' for l in legs) else '')
               + (' · Flights: ' + esc(trip.cfg['trip'].get('track_credit', 'Flightradar24')) if any(l.get('track') for l in legs) else '') + '</div>')
    if pg.get('panel') == 'none': panel = credits = ''

    body = (f'<div data-layer="paper" style="position: relative; width: {PW}px; height: {PH}px; box-sizing: border-box; background: {S["paper"]}; font-family: \'Source Sans 3\', sans-serif; color: {S["ink"]}; overflow: hidden">'
            f'<div class="map" style="position: absolute; left: {MX}px; top: {MY}px; width: {MW:.1f}px; height: {MH:.1f}px">'
            f'<img data-layer="base-map" src="relief.jpg" alt="Watercolour relief, oblique view from the south" style="position: absolute; inset: 0; width: {MW:.1f}px; height: {MH:.1f}px">'
            + ''.join(svg) + ''.join(labels) + '</div>' + panel + credits + '</div>')
    doc = (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{esc(t["title"])} – {esc(name)}</title>' + ST.font_links()
           + f'<style>{ST.font_faces(S)}{ST.CSS}</style></head><body>{body}</body></html>')
    Path(out_html).write_text(doc, encoding='utf-8')
    meta = {'map_left': MX, 'map_top': MY, 'map_width': MW, 'map_height': MH, 'u': u, 'N': N, 'ext': [L0, L1, B0, T1], 'legs': {lid: {'km': g[1], 'approx': g[2], 'gc_km': g[3]} for lid, g in geo.items()},
            'visit_numbers': vnum}
    Path(out_html).with_suffix('.json').write_text(json.dumps(meta, indent=1))
    log(f'page {out_html}: {len(legs)} legs, {len(shown)} places, scale bar {segkm} km segments')
    return meta
