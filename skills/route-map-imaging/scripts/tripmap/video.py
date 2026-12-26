"""Opening-slide clips: build each clip's timeline (CFG for assets/anim.js), render frames in headless Chromium, encode H.264.
Frames are a pure function of time, so the frame range is split across worker processes (each with its own browser) and the
JPEG frames are encoded in one pass. Encoder: NVENC when ffmpeg has it and a test encode works, else libx264, else libopenh264."""
import json, math, os, shutil, subprocess, tempfile, time
from multiprocessing import get_context
from pathlib import Path
import numpy as np

ASSET = Path(__file__).parent / 'assets' / 'anim.js'
MODE_NAME = {'air': 'Flight', 'rail': 'High-speed rail', 'car': 'Car', 'ship': 'Ship'}
HIDE_ALWAYS = ['title', 'legend', 'credits', 'trip-info']


# ---------------- encoders ----------------
def ffmpeg_bin():
    return shutil.which('ffmpeg') or 'ffmpeg'


def encoders():
    try:
        out = subprocess.run([ffmpeg_bin(), '-hide_banner', '-encoders'], capture_output=True, text=True, timeout=30).stdout
    except Exception:
        return []
    return [e for e in ('h264_nvenc', 'libx264', 'libopenh264', 'h264_qsv', 'h264_amf', 'mpeg4') if f' {e} ' in out]


def _works(enc):
    cmd = [ffmpeg_bin(), '-hide_banner', '-loglevel', 'error', '-f', 'lavfi', '-i', 'color=c=gray:s=256x256:d=0.2', '-c:v', enc, '-f', 'null', '-']
    try: return subprocess.run(cmd, capture_output=True, timeout=60).returncode == 0
    except Exception: return False


def pick_encoder(pref='auto'):
    have = encoders()
    order = [pref] if pref != 'auto' else ['h264_nvenc', 'libx264', 'libopenh264', 'mpeg4']
    for e in order:
        if e in have and _works(e): return e
    raise RuntimeError(f'no working H.264 encoder (have: {have}); install conda-forge ffmpeg (gpl build) for libx264')


def enc_args(enc, crf=16):
    if enc == 'h264_nvenc':
        return ['-c:v', 'h264_nvenc', '-preset', 'p7', '-tune', 'hq', '-rc', 'vbr', '-cq', str(crf + 3), '-b:v', '0', '-profile:v', 'high']
    if enc == 'libx264':
        return ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', str(crf), '-profile:v', 'high', '-level', '5.1']
    if enc == 'libopenh264':
        return ['-c:v', 'libopenh264', '-b:v', '40M', '-profile:v', 'high']
    return ['-c:v', enc, '-q:v', '2']


# ---------------- usable map area (fade-free), for frame-filling cameras ----------------
def measure_edges(img_path, img_left, img_top, u, thresh=55, margin=14, bottom_limit=None):
    """Per-column top and bottom of fully painted content, and left/right limits, in map-container CSS px.
    img_left/img_top: where the painting sits in the container; u: painting px per CSS px."""
    from PIL import Image
    from scipy.ndimage import uniform_filter1d, maximum_filter1d, minimum_filter1d
    Image.MAX_IMAGE_PIXELS = None
    im = Image.open(img_path); f = max(1, int(round(u)))
    img = np.asarray(im.reduce(f)).astype(np.int16)
    far = np.abs(img[..., :3] - np.array([248, 244, 236])).max(-1) > thresh
    H, W = far.shape; sx = im.width / W / u; sy = im.height / H / u
    run = uniform_filter1d(far.astype(np.float32), 15, axis=0, origin=-7) > 0.999
    runb = uniform_filter1d(far.astype(np.float32), 15, axis=0, origin=7) > 0.999
    top = np.full(W, np.nan); bot = np.full(W, np.nan)
    for c in range(W):
        rt = np.flatnonzero(run[:, c]); rb = np.flatnonzero(runb[:, c])
        if len(rt): top[c] = img_top + rt[0] * sy + margin; bot[c] = img_top + rb[-1] * sy - margin
    if bottom_limit is not None: bot = np.minimum(bot, bottom_limit)          # keep the block's south face (skirt) out of frame
    ok = ~np.isnan(top)
    t2 = np.where(ok, top, 1e4); t2 = maximum_filter1d(t2, 25); b2 = np.where(ok, bot, -1e4); b2 = minimum_filter1d(b2, 25)
    runr = uniform_filter1d(far.astype(np.float32), 15, axis=1, origin=-7) > 0.999
    runl = uniform_filter1d(far.astype(np.float32), 15, axis=1, origin=7) > 0.999
    rows = [r for r in range(int(H * 0.1), int(H * 0.9)) if runr[r].any()]
    xa = max(np.flatnonzero(runr[r])[0] for r in rows); xb = min(np.flatnonzero(runl[r])[-1] for r in rows)
    return {'x0': img_left + xa * sx + margin, 'x1': img_left + xb * sx - margin, 'colw': sx, 'cleft': img_left,
            'top': [round(float(v), 1) if o else None for v, o in zip(t2, ok)], 'bot': [round(float(v), 1) if o else None for v, o in zip(b2, ok)]}


# ---------------- timeline ----------------
def nice_down(v):
    best = 10
    for c in (10, 20, 50, 100, 200, 250, 500, 1000, 2000, 5000):      # halves stay whole numbers
        if c <= v: best = c
    return best


def long_date(d):
    if not d: return ''
    import datetime as dt
    try:
        x = dt.date.fromisoformat(str(d)[:10]); return f'{x.day} {x.strftime("%B")}'
    except ValueError:
        return str(d)


def date_range(a, b):
    """'6–7 March', '30 October – 2 November', or a single date."""
    import datetime as dt
    try:
        x = dt.date.fromisoformat(str(a)[:10])
    except (ValueError, TypeError):
        return long_date(a)
    try:
        y = dt.date.fromisoformat(str(b)[:10])
    except (ValueError, TypeError):
        return long_date(a)
    if x == y: return long_date(a)
    return f'{x.day}–{y.day} {y.strftime("%B")}' if (x.month, x.year) == (y.month, y.year) else f'{long_date(a)} – {long_date(b)}'


def clip_cfg(trip, clip, meta):
    """High-level clip definition (trip.yaml) -> anim.js CFG. A clip with `raw:` passes its CFG through unchanged."""
    if clip.get('raw'):
        return dict(clip['raw'])
    places = trip.places; V = trip.video
    order = [l['id'] for l in trip.legs]
    draws = clip['draw']; first = order.index(draws[0]['leg'])
    on_map = set(meta['legs'])
    done = clip.get('done', 'auto')
    if done == 'auto': done = [lid for lid in order[:first] if lid in on_map and lid not in {d['leg'] for d in draws}]
    t = clip.get('start', 0.3); gap = clip.get('gap', 0.2); segs = []
    cum_spec = clip.get('cum') or trip.cfg.get('cum') or {}
    counted = set(cum_spec.get('legs') or [l['id'] for l in trip.legs if l['mode'] != 'air'])
    for d in draws:
        l = trip.leg(d['leg']); a, b = places[l['from']], places[l['to']]; lm = meta['legs'][l['id']]
        l1 = MODE_NAME[l['mode']] + (f" {l['label']}" if l.get('label') and l['mode'] == 'air' else '') + (f" · {d.get('when') or long_date(l.get('date'))}" if (d.get('when') or l.get('date')) else '')
        seg = dict(legs=[f"leg-{l['id']}"], t0=round(t, 3), t1=round(t + d['T'], 3), mode=l['mode'], bar=[d.get('bar1', l1), d.get('bar2', f"{a.get('label') or a['name']} → {b.get('label') or b['name']}")],
                   km=lm['km'], approx=lm['approx'], china=l['id'] in counted)
        for key in ('reverse', 'only'):
            if key in d: seg[key] = d[key]
        segs.append(seg); t += d['T'] + gap
    end = segs[-1]['t1']
    shown = {places[trip.leg(x)['from']]['id'] for x in done + [d['leg'] for d in draws]} | {places[trip.leg(x)['to']]['id'] for x in done}
    shown |= {p for p in places if places[p].get('kind') == 'home'}
    pins = []
    for d, s in zip(draws, segs):
        to = trip.leg(d['leg'])['to']
        if to not in shown: pins.append([f'city-{to}', round(s['t1'] - 0.15, 3)]); shown.add(to)
    dest = clip.get('dest') or trip.leg(draws[-1]['leg'])['to']
    all_city = [f'city-{p}' for p in places]; all_leg = [f"leg-{l}" for l in on_map]
    hide = HIDE_ALWAYS + [c for c in all_city if c[5:] not in shown] + [lg for lg in all_leg if lg[4:] not in set(done) | {d['leg'] for d in draws}]
    cam = clip.get('camera', {'mode': 'glide'})
    # caption
    cap = clip.get('caption', 'auto')
    if cap == 'auto':
        p = places[dest]; vis = meta.get('visit_numbers', {}); n = len(vis)
        when = p.get('dates') or date_range(p.get('date_from'), p.get('date_to'))
        cap = [(f'Visit {vis[dest]} of {n} · ' if dest in vis else '') + when, p.get('label') or p['name'], ' · '.join(p.get('hosts') or [])]
    ppk = meta['u'] and (1.0 / meta['u']) * trip_N(trip, clip, meta) / 111.32          # page px per km (east-west, 30 N)
    cfg = dict(hide=hide + clip.get('hide', []), done=[f'leg-{x}' for x in done], dim=clip.get('dim', 0.62), draw=segs, pins=pins, dest=f'city-{dest}',
               caption=cap, cum0=sum(meta['legs'][x]['km'] for x in done if x in counted), cumLabel=cum_spec.get('label', 'Travelled'),
               mapOffset=[meta['map_left'], meta['map_top']], fps=V['fps'], iconPx=clip.get('icon_px', 86))
    if cam['mode'] == 'track':
        follow = cam.get('follow') or max(draws, key=lambda d: d['T'])['leg']
        fl = next(s for s in segs if s['legs'][0] == f'leg-{follow}')
        conv = lambda k: dict(at=f"city-{k['at']}", fx=k.get('fx', 0.5), fy=k.get('fy', 0.5), s=k.get('s', 4.0))
        cfg.update(wide='page', zoom=[fl['t0'], fl['t1']], scale=cam['end'].get('s', 3.4), focus=[0.5, 0.5],
                   track=dict(leg=f'leg-{follow}', start=conv(cam['start']), end=conv(cam['end']), sMid=cam.get('s_mid', 1.5),
                              out=cam.get('out', 0.22), lead=cam.get('lead', 0.035), sigma=cam.get('sigma', 0.45), **{'in': cam.get('in', 0.3)}))
        s_lo, s_hi = 2.0, max(cam['start'].get('s', 4.0), cam['end'].get('s', 3.4))
        cfg['dur'] = round(end + 1.0 + V['hold'], 3)
    else:
        T = end - segs[0]['t0']
        ends = sorted({trip.leg(d['leg'])[e] for d in draws for e in ('from', 'to')})
        cfg.update(wide=['leg-' + x for x in cam.get('wide_legs', [d['leg'] for d in draws])] + [f'city-{x}' for x in cam.get('wide_places', ends)] if cam.get('wide', 'auto') == 'auto' else cam['wide'],
                   zoom=[round(segs[0]['t0'] + cam.get('zoom_from', 0.6) * T, 3), round(end + cam.get('settle', 1.0), 3)], scale=cam.get('scale', 2.8), focus=cam.get('focus', [0.5, 0.5]))
        if cam.get('fill'): cfg.update(fill=True, fillInset=cam.get('fill_inset', [45, 120, 45, 30]))
        cfg['wideMax'] = cam.get('wide_max', 2.0)            # never start closer than this, so the leg has context
        s_lo, s_hi = cam.get('wide_scale_estimate', 1.9), cam.get('scale', 2.8)
        cfg['dur'] = round(cfg['zoom'][1] + V['hold'], 3)
    sk = clip.get('scale_km', 'auto')
    if sk == 'auto':
        k_lo, k_hi = nice_down(560 / (ppk * s_lo)), nice_down(700 / (ppk * s_hi))
        cfg['scaleKm'] = k_lo
        if k_hi < k_lo:
            m = math.sqrt(s_lo * s_hi); cfg.update(scaleKm2=k_hi, scaleSwitch=[m * 0.93, m * 1.07])
    else:
        sk = sk if isinstance(sk, list) else [sk]; cfg['scaleKm'] = sk[0]
        if len(sk) > 1: cfg.update(scaleKm2=sk[1], scaleSwitch=clip.get('scale_switch', [2.7, 3.1]))
    return cfg


def trip_N(trip, clip, meta):
    return meta.get('N') or 220.0


# ---------------- rendering ----------------
def _open(page_url, cfg, W, H):
    from playwright.sync_api import sync_playwright
    p = sync_playwright().start()
    b = p.chromium.launch(args=['--allow-file-access-from-files'])
    pg = b.new_page(viewport={'width': W, 'height': H}, device_scale_factor=1)
    pg.goto(page_url, wait_until='load'); pg.evaluate('document.fonts.ready'); pg.wait_for_timeout(800)
    pg.evaluate(f'window.CFG = {json.dumps(cfg)}'); pg.add_script_tag(path=str(ASSET)); pg.wait_for_function('window.ANIM_READY === true', timeout=120000)
    return p, b, pg


def _worker(args):
    page_url, cfg, W, H, frames, fps, outdir = args
    p, b, pg = _open(page_url, cfg, W, H)
    for f in frames:
        pg.evaluate(f'setFrame({f / fps})')
        Path(outdir, f'f{f:06d}.jpg').write_bytes(pg.screenshot(type='jpeg', quality=95))
    b.close(); p.stop(); return len(frames)


def render(page_html, cfg, out_mp4, fps=30, W=3840, H=2160, workers='auto', encoder='auto', crf=16, log=print):
    page_url = Path(page_html).resolve().as_uri()
    n = int(round(cfg['dur'] * fps))
    nw = max(1, min(8, (os.cpu_count() or 2) // 2)) if workers == 'auto' else int(workers)
    enc = pick_encoder(encoder)
    tmp = Path(tempfile.mkdtemp(prefix='tripmap_frames_'))
    t0 = time.time()
    try:
        chunks = [list(range(i * n // nw, (i + 1) * n // nw)) for i in range(nw)]
        if nw == 1: _worker((page_url, cfg, W, H, chunks[0], fps, tmp))
        else:
            with get_context('spawn').Pool(nw) as pool:
                pool.map(_worker, [(page_url, cfg, W, H, c, fps, tmp) for c in chunks])
        log(f'  {n} frames in {time.time() - t0:.0f} s with {nw} worker(s); encoding with {enc}')
        cmd = [ffmpeg_bin(), '-y', '-hide_banner', '-loglevel', 'error', '-framerate', str(fps), '-i', str(tmp / 'f%06d.jpg'),
               *enc_args(enc, crf), '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-r', str(fps), str(out_mp4)]
        subprocess.run(cmd, check=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    log(f'  wrote {out_mp4} ({os.path.getsize(out_mp4) / 1e6:.1f} MB) in {time.time() - t0:.0f} s')
    return enc


def stills(page_html, cfg, times, out_dir, W=3840, H=2160):
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    p, b, pg = _open(Path(page_html).resolve().as_uri(), cfg, W, H); paths = []
    for t in times:
        pg.evaluate(f'setFrame({t})'); f = out_dir / f't{t:05.1f}.jpg'; pg.screenshot(path=str(f), type='jpeg', quality=85); paths.append(f)
    b.close(); p.stop(); return paths


def default_times(cfg):
    if cfg.get('track'): return [0.0, cfg['draw'][0]['t1']] + [round(cfg['zoom'][0] + (cfg['zoom'][1] - cfg['zoom'][0]) * q, 2) for q in (0.2, 0.5, 0.8)] + [cfg['draw'][-1]['t1'], cfg['dur'] - 0.1]
    return [0.0, cfg['zoom'][0], (cfg['zoom'][0] + cfg['zoom'][1]) / 2, cfg['draw'][-1]['t1'], cfg['dur'] - 0.1]
