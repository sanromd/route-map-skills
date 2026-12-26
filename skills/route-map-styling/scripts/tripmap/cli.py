"""tripmap command line. Typical order:
  tripmap doctor
  tripmap init mytrip            (creates mytrip/trip.yaml, places.csv, legs.csv)
  tripmap geocode trip.yaml      (then confirm places_geocoded.csv)
  tripmap ingest trip.yaml       (track distances and gaps)
  tripmap route trip.yaml        (rail legs on OSM track)
  tripmap relief trip.yaml [--map NAME] [--gpu]
  tripmap page trip.yaml [--map NAME]
  tripmap export trip.yaml --map NAME [--png] [--pdf]
  tripmap video trip.yaml [--clips A B] --preview      (stills for the style check)
  tripmap video trip.yaml [--clips A B]                (MP4)
  tripmap qa trip.yaml [--clips A B] [--labels]
  tripmap editor trip.yaml"""
import argparse, json, shutil, sys
from pathlib import Path


def _trip(p):
    from .config import Trip
    from .geocode import apply_confirmed
    t = Trip(p); missing = apply_confirmed(t)
    return t, missing


def need_coords(t, missing):
    if missing: sys.exit(f'places without coordinates: {", ".join(missing)}. Run `tripmap geocode` and confirm places_geocoded.csv, or add lat/lon.')


def main(argv=None):
    for st in (sys.stdout, sys.stderr):                  # ≈, ±, → print safely on Windows consoles and redirected output
        try: st.reconfigure(encoding='utf-8')
        except Exception: pass
    ap = argparse.ArgumentParser(prog='tripmap', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd', required=True)
    sp.add_parser('doctor', help='check this machine')
    a = sp.add_parser('init', help='create a new trip folder from the template'); a.add_argument('folder')
    for nm, h in (('geocode', 'look up places without coordinates'), ('ingest', 'read tracks and report distances'), ('route', 'trace rail legs on OSM')):
        sp.add_parser(nm, help=h).add_argument('trip')
    a = sp.add_parser('relief', help='render the watercolour painting(s)'); a.add_argument('trip'); a.add_argument('--map', action='append'); a.add_argument('--gpu', action='store_true')
    a = sp.add_parser('page', help='build the layer-tagged map page(s)'); a.add_argument('trip'); a.add_argument('--map', action='append')
    a = sp.add_parser('export', help='8K PNG and/or PDF of a map page'); a.add_argument('trip'); a.add_argument('--map', action='append'); a.add_argument('--png', action='store_true'); a.add_argument('--pdf', action='store_true')
    a = sp.add_parser('video', help='render clips (or --preview stills)'); a.add_argument('trip'); a.add_argument('--clips', nargs='*'); a.add_argument('--preview', action='store_true')
    a.add_argument('--workers', default='auto'); a.add_argument('--encoder', default=None, help='auto, h264_nvenc, libx264, libopenh264')
    a = sp.add_parser('qa', help='check clips and pages'); a.add_argument('trip'); a.add_argument('--clips', nargs='*'); a.add_argument('--labels', action='store_true'); a.add_argument('--smooth', action='store_true')
    a = sp.add_parser('editor', help='timeline editor in the browser'); a.add_argument('trip'); a.add_argument('--port', type=int, default=8765); a.add_argument('--no-browser', action='store_true')
    a = sp.add_parser('all', help='relief, page, then video previews'); a.add_argument('trip'); a.add_argument('--gpu', action='store_true')
    A = ap.parse_args(argv)

    if A.cmd == 'doctor':
        from .doctor import check; sys.exit(0 if check() else 1)
    if A.cmd == 'init':
        src = Path(__file__).parent / 'templates'; dst = Path(A.folder); dst.mkdir(parents=True, exist_ok=True)
        for f in src.iterdir():
            if (dst / f.name).exists(): continue
            (shutil.copytree if f.is_dir() else shutil.copy)(f, dst / f.name)
        print(f'created {dst}: edit trip.yaml, places.csv and legs.csv'); return
    t, missing = _trip(A.trip)
    from . import pipeline as P
    if A.cmd == 'geocode':
        from .geocode import run; run(t); return
    need_coords(t, missing)
    maps = getattr(A, 'map', None) or list(t.maps)
    if A.cmd == 'ingest':
        from .ingest import read_track, track_stats
        for l in t.legs:
            if l.get('track'):
                s = track_stats(read_track(t.file(l['track'])))
                print(f"{l['id']}: {s['points']} points; airborne {s.get('airborne_km', float('nan')):.1f} km; gate to gate {s['gate_to_gate_km']:.1f} km; "
                      f"great-circle {s['great_circle_km']:.1f} km" + (f"; gaps over 15 min: {s['airborne_gaps_min']}" if s['airborne_gaps_min'] else ''))
    elif A.cmd == 'route':
        from .rail import run; run(t)
    elif A.cmd == 'relief':
        for m in maps: P.relief(t, m, gpu=A.gpu)
    elif A.cmd == 'page':
        for m in maps: P.page(t, m)
    elif A.cmd == 'export':
        for m in maps: P.export(t, m, png=A.png or not A.pdf, pdf=A.pdf)
    elif A.cmd == 'video':
        P.video(t, A.clips, A.preview, A.workers, A.encoder)
    elif A.cmd == 'qa':
        from . import qa
        for m in maps:
            if (t.build / m / 'page.json').exists():
                meta = json.load(open(t.build / m / 'page.json'))
                print(f'distances on map {m} (id, mode, from, to, great-circle km, route km):')
                for r in qa.distance_table(t, meta): print('  ', *r)
                if A.labels:
                    c = qa.label_collisions(t.build / m / 'page.html'); print(f'  label collisions: {len(c)}'); [print('    ', *x) for x in c]
        for clip in t.cfg['clips']:
            if A.clips and clip['id'] not in A.clips: continue
            f = t.build / 'video' / f"{t.cfg['trip']['slug']}-{clip['id']}.mp4"
            if f.exists():
                e = qa.edge_scan(f); print(f"clip {clip['id']}: {len(e)} sampled frames with paper colour at an edge" + (f' (first at {e[0][0]} s: {e[0][1]})' if e else ''))
            if A.smooth:
                page, cfg = P.clip_setup(t, clip); print(f"clip {clip['id']} camera:", qa.camera_smoothness(page, cfg))
    elif A.cmd == 'editor':
        from .editor import serve; serve(t, A.port, not A.no_browser)
    elif A.cmd == 'all':
        for m in maps: P.relief(t, m, gpu=A.gpu); P.page(t, m)
        P.video(t, None, True)


if __name__ == '__main__':
    main()
