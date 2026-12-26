"""Checks: paper showing at the frame edges of a clip, camera smoothness, label collisions on a page, and a distance table."""
import json, subprocess, tempfile
from pathlib import Path
import numpy as np


def edge_scan(mp4, bar_frac=230 / 2160, fps=6, tol=14, min_px=9):
    """Sample frames; flag frames where paper colour touches the top, left or right edge of the map area (labels' cream washes also
    trip this, so look at flagged frames before acting). Returns [(time_s, {edge: pixel_count})]."""
    from PIL import Image
    from .video import ffmpeg_bin
    tmp = Path(tempfile.mkdtemp())
    subprocess.run([ffmpeg_bin(), '-loglevel', 'error', '-i', str(mp4), '-vf', f'fps={fps},scale=960:-1', str(tmp / 'f%04d.png')], check=True)
    out = []
    for f in sorted(tmp.glob('f*.png')):
        a = np.asarray(Image.open(f).convert('RGB')).astype(int); a = a[:int(a.shape[0] * (1 - bar_frac)) - 6]
        m = np.abs(a - np.array([248, 244, 236])).max(-1) < tol
        e = {k: int(v.any(0).sum()) for k, v in (('top', m[:3]), ('left', m[:, :3].T), ('right', m[:, -3:].T))}
        if any(v >= min_px for v in e.values()): out.append((round((int(f.stem[1:]) - 1) / fps, 2), e))
    for f in tmp.glob('*'): f.unlink()
    tmp.rmdir(); return out


def camera_smoothness(page_html, cfg, W=3840, H=2160):
    """Frame-to-frame change of zoom and pan from the page transform: big second differences mean visible jerks."""
    from .video import _open
    p, b, pg = _open(Path(page_html).resolve().as_uri(), cfg, W, H)
    tr = pg.evaluate('''(n)=>{const o=[];for(let i=0;i<n;i++){setFrame(i/(window.CFG.fps||30));o.push(document.querySelector('[data-layer="paper"]').style.transform)};return o}''', int(cfg['dur'] * cfg.get('fps', 30)))
    b.close(); p.stop()
    import re
    v = np.array([[float(x) for x in re.findall(r'-?[\d.]+', t)] for t in tr])
    ls = np.log(v[:, 2]); fps = cfg.get('fps', 30)
    return {'max_zoom_step_pct': float(np.abs(np.diff(ls)).max() * 100), 'max_zoom_accel_pct': float(np.abs(np.diff(ls, 2)).max() * 100),
            'max_pan_accel_px': float(max(np.abs(np.diff(v[:, 0], 2)).max(), np.abs(np.diff(v[:, 1], 2)).max())),
            'at_s': float(np.abs(np.diff(ls, 2)).argmax() / fps)}


def label_collisions(page_html, W=3840, H=2160):
    """Pairs of visible labels whose boxes overlap, and labels covering a place marker."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(args=['--allow-file-access-from-files']); pg = b.new_page(viewport={'width': W, 'height': H})
        pg.goto(Path(page_html).resolve().as_uri(), wait_until='load'); pg.evaluate('document.fonts.ready'); pg.wait_for_timeout(500)
        res = pg.evaluate('''()=>{
          const R=e=>{const r=e.getBoundingClientRect();return [r.x+6,r.y+4,r.right-6,r.bottom-4]};
          const labs=[...document.querySelectorAll('.map div[class^="lb-"]')].map(e=>({t:e.textContent,l:e.dataset.layer,r:R(e)}));
          const marks=[...document.querySelectorAll('svg [data-layer^="city-"]')].map(e=>({l:e.dataset.layer,r:R(e)}));
          const hit=(a,b)=>a[0]<b[2]&&b[0]<a[2]&&a[1]<b[3]&&b[1]<a[3]; const out=[];
          for(let i=0;i<labs.length;i++)for(let j=i+1;j<labs.length;j++) if(hit(labs[i].r,labs[j].r)) out.push(['label/label',labs[i].t,labs[j].t]);
          for(const a of labs)for(const m of marks) if(a.l!==m.l&&hit(a.r,m.r)) out.push(['label/marker',a.t,m.l]);
          return out}''')
        b.close()
    return res


def distance_table(trip, meta):
    rows = []
    for l in trip.legs:
        m = meta['legs'].get(l['id'])
        if m: rows.append((l['id'], l['mode'], l['from'], l['to'], round(m['gc_km']), round(m['km']), '≈' if m['approx'] else ''))
    return rows
