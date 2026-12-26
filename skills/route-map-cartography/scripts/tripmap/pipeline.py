"""The steps behind the CLI. Each step reads trip.yaml and writes into build/; steps can be rerun independently."""
import json, math
from pathlib import Path
import numpy as np
from .geo import CX
from . import fetch


def map_dir(trip, name):
    d = trip.build / name; d.mkdir(parents=True, exist_ok=True); return d


def map_points(trip, name):
    from .ingest import read_track
    M = trip.maps[name]
    legs = [l for l in trip.legs if M['legs'] == 'all' or l['id'] in M['legs']]
    pts = []
    for l in legs:
        for e in ('from', 'to'):
            p = trip.places[l[e]]; pts.append((p['lon'], p['lat']))
        if l.get('track'): pts += [(q[1], q[2]) for q in read_track(trip.file(l['track']))[::10]]
    for p in trip.places.values():
        if p.get('kind') == 'home' and p.get('lat') is not None: pts.append((p['lon'], p['lat']))
    return pts


def resolve_extent(trip, name):
    M = trip.maps[name]
    if M['extent'] != 'auto': return [float(v) for v in M['extent']]
    pts = map_points(trip, name); m = M['margin_deg']
    lo = [p[0] for p in pts]; la = [p[1] for p in pts]
    ext = [math.floor((min(lo) - m) * 2) / 2, math.ceil((max(lo) + m) * 2) / 2, math.floor((min(la) - m) * 2) / 2, math.ceil((max(la) + m) * 2) / 2]
    # keep the page's aspect: a map narrower than ~1.9:1 (after tilt) gets wider
    return ext


def resolve_N(M, ext):
    if M['N'] != 'auto': return float(M['N'])
    return round(4.06 * M['page']['map_width'] / ((ext[1] - ext[0]) * CX), 1)      # painting ~4x the page, so 4x zooms stay sharp


def relief(trip, name, gpu=False, log=print):
    from . import relief as R
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    M = trip.maps[name]; ext = resolve_extent(trip, name); N = resolve_N(M, ext); d = map_dir(trip, name)
    root = fetch.data_dir(trip.cfg['data_dir'])
    log(f'relief {name}: extent {ext}, N {N} px/deg, tilt {M["tilt"]}, vx {M["vx"]}')
    def one(out, e, zf=None):
        data = fetch.relief_data(e, root, M['worldview'], log)
        R.render(out, N, e, M['smooth_km'], M['lift_km'], M['vx'], M['tilt'], zf if zf is not None else M['zf'], rivers=M['rivers'],
                 arid_regions=M['arid_regions'], arid_countries=M['arid_countries'], extra_water=[trip.file(f) for f in M['extra_water']],
                 estuary=[trip.file(f) for f in M['estuary']], sea_water=[trip.file(f) for f in M.get('sea_water', [])], data=data, gpu=gpu, log=log)
    one(d / 'relief', ext)
    Image.fromarray(np.load(d / 'relief.npy')).save(d / 'relief.jpg', quality=92)
    if M.get('extend'):
        zf = json.load(open(d / 'relief.json'))['ZF']
        e2 = [float(v) for v in M['extend']['ext']]
        assert e2[2:] == ext[2:], 'the extension must span the same latitudes as the map'
        one(d / 'extension', e2, zf=zf)
        composite(d, M['extend'].get('blend'), log)
    return d


def composite(d, blend, log=print):
    """Join the extension to the main painting (same renderer and settings), registered by each render's TOP, blended over `blend` (lon)."""
    from PIL import Image
    m = json.load(open(d / 'relief.json')); e = json.load(open(d / 'extension.json'))
    Mi = np.load(d / 'relief.npy', mmap_mode='r'); Ei = np.load(d / 'extension.npy')
    N = m['N']; px = lambda lon, L0: (lon - L0) * CX * N
    west = e['ext'][0] < m['ext'][0]
    DX = int(round(px(m['ext'][0], e['ext'][0]))) if west else -int(round(px(e['ext'][0], m['ext'][0])))
    DY = m['TOP'] - e['TOP']; H = max(Mi.shape[0], Ei.shape[0] + max(DY, 0))
    Wt = (Mi.shape[1] + DX) if west else (Ei.shape[1] - DX)
    C = np.empty((H, Wt, 3), np.uint8); C[:] = (248, 244, 236)
    ex0, mx0 = (0, DX) if west else (-DX, 0)
    C[DY:DY + Ei.shape[0], ex0:ex0 + Ei.shape[1]] = Ei
    a, b = blend or ((m['ext'][0] + 1.5, m['ext'][0] + 3.0) if west else (m['ext'][1] - 3.0, m['ext'][1] - 1.5))
    xa, xb = px(a, m['ext'][0]), px(b, m['ext'][0])
    w = np.clip((np.arange(Mi.shape[1]) - xa) / (xb - xa), 0, 1); w = w * w * (3 - 2 * w)
    if not west: w = 1 - w
    for r0 in range(0, Mi.shape[0], 400):
        mm = Mi[r0:r0 + 400].astype(np.float32); ee = C[r0:r0 + 400, mx0:mx0 + Mi.shape[1]].astype(np.float32)
        C[r0:r0 + 400, mx0:mx0 + Mi.shape[1]] = np.clip(ee * (1 - w[None, :, None]) + mm * w[None, :, None], 0, 255).astype(np.uint8)
    Image.fromarray(C).save(d / 'relief_video.jpg', quality=92)
    json.dump({'DX': mx0, 'DY': DY, 'W': Wt, 'H': H, 'blend': [a, b]}, open(d / 'relief_video.json', 'w'))
    log(f'  extension joined: {Wt} x {H} px, blended over {a:.1f}-{b:.1f} E')


def page(trip, name, log=print):
    from . import page as P
    d = map_dir(trip, name)
    return P.build(trip, name, d / 'relief', d / 'page.html', log=log)


def video_ext(trip, name, meta):
    """Base override and usable edges for frame-filling cameras."""
    from .video import measure_edges
    d = map_dir(trip, name); u = meta['u']; r = json.load(open(d / 'relief.json'))
    base = ((r['ext'][3] - r['ext'][2]) * r['N'] * r['tilt'] + r['TOP']) / u - 4      # sea-level south edge, in container px
    if (d / 'relief_video.json').exists():
        j = json.load(open(d / 'relief_video.json'))
        img = {'src': (d / 'relief_video.jpg').resolve().as_uri(), 'left': -j['DX'] / u, 'top': -j['DY'] / u, 'width': j['W'] / u, 'height': j['H'] / u}
        return {'img': img, 'u': u, 'edges': measure_edges(d / 'relief_video.jpg', img['left'], img['top'], u, bottom_limit=base), 'removeCard': False}
    return {'edges': measure_edges(d / 'relief.jpg', 0.0, 0.0, u, bottom_limit=base)}


def clip_setup(trip, clip):
    from .video import clip_cfg
    if clip.get('raw'):
        return trip.file(clip['page']), dict(clip['raw'])
    name = clip['map']; d = map_dir(trip, name)
    meta = json.load(open(d / 'page.json'))
    cfg = clip_cfg(trip, clip, meta)
    cam = clip.get('camera', {})
    if cam.get('mode') == 'track' or cam.get('fill') or (d / 'relief_video.json').exists():
        x = video_ext(trip, name, meta)
        if 'img' in x: cfg['homeExt'] = x
        else: cfg['edges'] = x['edges']
        if cam.get('fill') and 'fill_inset' not in cam:          # inset measured from the painting: no deckled fade, no south face in frame
            E = x['edges']; tv = [v for v in E['top'] if v is not None]; bv = [v for v in E['bot'] if v is not None]
            cfg['fillInset'] = [max(0.0, E['x0']), max(tv), max(0.0, meta['map_width'] - E['x1']), max(0.0, meta['map_height'] - min(bv))]
    return d / 'page.html', cfg


def overrides(trip):
    f = trip.base / (trip.path.stem + '.edits.json')            # written by the timeline editor
    return json.loads(f.read_text()) if f.exists() else {}


def video(trip, ids=None, preview=False, workers='auto', encoder=None, log=print):
    from . import video as V
    out = trip.build / 'video'; out.mkdir(parents=True, exist_ok=True); ov = overrides(trip); done = []
    for clip in trip.cfg['clips']:
        if ids and clip['id'] not in ids: continue
        page_html, cfg = clip_setup(trip, clip)
        cfg.update(ov.get(clip['id'], {}))
        json.dump(cfg, open(out / f"{clip['id']}.cfg.json", 'w'), indent=1)
        if preview:
            ps = V.stills(page_html, cfg, V.default_times(cfg), out / 'preview' / clip['id'], trip.video['width'], trip.video['height'])
            log(f"clip {clip['id']}: {len(ps)} stills in {ps[0].parent}"); done.append(ps)
        else:
            f = out / f"{trip.cfg['trip']['slug']}-{clip['id']}.mp4"
            log(f"clip {clip['id']}: rendering {cfg['dur']:.1f} s")
            V.render(page_html, cfg, f, trip.video['fps'], trip.video['width'], trip.video['height'], workers if workers != 'auto' else trip.video['workers'],
                     encoder or trip.video['encoder'], trip.video['crf'], log)
            done.append(f)
    return done


def export(trip, name, png=True, pdf=False, log=print):
    from playwright.sync_api import sync_playwright
    d = map_dir(trip, name); pgcfg = trip.maps[name]['page']; outs = []
    with sync_playwright() as p:
        b = p.chromium.launch(args=['--allow-file-access-from-files'])
        pg = b.new_page(viewport={'width': pgcfg['width'], 'height': pgcfg['height']}, device_scale_factor=2)
        pg.goto((d / 'page.html').resolve().as_uri(), wait_until='load'); pg.evaluate('document.fonts.ready'); pg.wait_for_timeout(800)
        if png:
            f = d / f"{trip.cfg['trip']['slug']}-{name}-8K.png"; pg.screenshot(path=str(f), full_page=False); outs.append(f)
        if pdf:
            f = d / f"{trip.cfg['trip']['slug']}-{name}.pdf"
            pg.pdf(path=str(f), width=f"{pgcfg['width']}px", height=f"{pgcfg['height']}px", print_background=True); outs.append(f)
        b.close()
    for f in outs: log(f'wrote {f}')
    return outs
