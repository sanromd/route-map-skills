"""Local server for the timeline editor (React app in tripmap/editor_dist). Serves the trip's build folder and a small JSON API:
  GET  /api/clips                 clip ids and their resolved CFG (with saved edits applied)
  GET  /api/frame-page?clip=ID    the clip's map page with anim.js and its CFG injected (loaded in the editor's iframe)
  POST /api/edits?clip=ID         save camera/timing edits (JSON) to <trip>.edits.json, applied on the next `tripmap video`
Binds to 127.0.0.1 only."""
import json, threading, webbrowser
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from .pipeline import clip_setup, overrides

DIST = Path(__file__).parent / 'editor_dist'
ASSET = Path(__file__).parent / 'assets' / 'anim.js'


def serve(trip, port=8765, open_browser=True, log=print):
    clips = {c['id']: c for c in trip.cfg['clips']}
    broot = trip.build.resolve().as_uri()
    def web(cfg):                          # file:// images are blocked in an http page: serve them from /build/
        x = cfg.get('homeExt')
        if x and x.get('img', {}).get('src', '').startswith(broot): x['img']['src'] = '/build' + x['img']['src'][len(broot):]
        return cfg
    edits_f = trip.base / (trip.path.stem + '.edits.json')

    class H(SimpleHTTPRequestHandler):
        def log_message(self, *a): pass
        def _json(self, obj, code=200):
            b = json.dumps(obj).encode(); self.send_response(code); self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
        def do_GET(self):
            u = urlparse(self.path); q = parse_qs(u.query)
            if u.path == '/api/clips':
                ov = overrides(trip); out = []
                for cid, c in clips.items():
                    page, cfg = clip_setup(trip, c); cfg = web(cfg); cfg.update(ov.get(cid, {}))
                    out.append({'id': cid, 'cfg': cfg, 'edits': ov.get(cid, {}), 'map': c.get('map')})
                return self._json({'title': trip.cfg['trip']['title'], 'video': trip.video, 'clips': out})
            if u.path == '/api/frame-page':
                c = clips[q['clip'][0]]; page, cfg = clip_setup(trip, c); cfg = web(cfg); cfg.update(overrides(trip).get(c['id'], {}))
                if 'cfg' in q: cfg.update(json.loads(q['cfg'][0]))
                html = Path(page).read_text(encoding='utf-8')
                inj = (f'<script>window.CFG={json.dumps(cfg)};</script><script>{ASSET.read_text(encoding="utf-8")}</script>'
                       '<script>window.addEventListener("message",e=>{if(e.data&&e.data.t!==undefined&&window.setFrame)window.setFrame(e.data.t)});'
                       'const _r=setInterval(()=>{if(window.ANIM_READY){clearInterval(_r);parent.postMessage({ready:true},"*")}},100);</script>')
                html = html.replace('</body>', inj + '</body>')
                rel = Path(page).parent.relative_to(trip.build) if Path(page).resolve().is_relative_to(trip.build.resolve()) else None
                html = html.replace('<head>', f'<head><base href="/build/{rel.as_posix()}/">' if rel else '<head>', 1)
                b = html.encode('utf-8'); self.send_response(200); self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b); return
            if u.path.startswith('/build/'):
                f = (trip.build / u.path[len('/build/'):]).resolve()
                if not f.is_relative_to(trip.build.resolve()) or not f.exists(): return self.send_error(404)
                return self._file(f)
            f = (DIST / (u.path.lstrip('/') or 'index.html')).resolve()
            if not f.is_relative_to(DIST.resolve()) or not f.exists(): f = DIST / 'index.html'
            return self._file(f)
        def _file(self, f):
            ct = {'.html': 'text/html', '.js': 'application/javascript', '.css': 'text/css', '.jpg': 'image/jpeg', '.png': 'image/png', '.json': 'application/json', '.svg': 'image/svg+xml'}.get(f.suffix, 'application/octet-stream')
            b = f.read_bytes(); self.send_response(200); self.send_header('Content-Type', ct); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
        def do_POST(self):
            u = urlparse(self.path); q = parse_qs(u.query)
            if u.path == '/api/edits':
                n = int(self.headers.get('Content-Length', 0)); body = json.loads(self.rfile.read(n) or b'{}')
                ov = overrides(trip); ov[q['clip'][0]] = body; edits_f.write_text(json.dumps(ov, indent=1))
                return self._json({'saved': str(edits_f)})
            self.send_error(404)

    srv = ThreadingHTTPServer(('127.0.0.1', port), H)
    url = f'http://127.0.0.1:{port}/'
    log(f'timeline editor at {url}  (Ctrl+C to stop)')
    if open_browser: threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try: srv.serve_forever()
    except KeyboardInterrupt: pass
