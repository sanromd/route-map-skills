"""trip.yaml: the single source of truth for one trip. Paths in it are relative to the file. See README for the full schema."""
from pathlib import Path
import copy, csv, yaml

DEFAULTS = {
    'trip': {'title': 'Trip', 'slug': 'trip', 'subtitle': ''},
    'data_dir': None,                        # default: TRIPMAP_DATA or ~/.tripmap/data
    'build_dir': 'build',
    'places': [],                            # list, or a CSV path
    'legs': [],                              # list, or a CSV path
    'maps': {},                              # name -> map definition (extent, painting, page)
    'clips': [],                             # video clips
    'style': {
        'serif': ['Michelangelus', 'Cormorant Garamond'],      # first installed wins; never ship licensed font files
        'sans': ['Source Sans 3'],
        'paper': '#f8f4ec', 'ink': '#2f2a26',
        'mode_colours': {'air': '#3c5a86', 'rail': '#9a3a26', 'car': '#8a6418', 'ship': '#2f6f7e'},
    },
    'video': {'width': 3840, 'height': 2160, 'fps': 30, 'bar': 230, 'hold': 2.2, 'encoder': 'auto', 'crf': 16, 'workers': 'auto'},
}

MAP_DEFAULTS = {
    'extent': 'auto',                        # [lon0, lon1, lat0, lat1] or 'auto' (places and tracks plus margin)
    'margin_deg': 2.0,
    'N': 'auto',                             # painting px per degree (auto: about 4x the page scale, so zooms to 4x stay sharp)
    'tilt': 0.82, 'vx': 12.0, 'smooth_km': 1.0, 'lift_km': 10.0, 'zf': None,
    'worldview': 'default',                  # Natural Earth worldview for borders and countries (chn, ind, pak, ...)
    'rivers': 'auto', 'arid_regions': None, 'arid_countries': None, 'extra_water': [], 'estuary': [], 'sea_water': [],
    'page': {'width': 3840, 'height': 2160, 'map_left': 100, 'map_top': 64, 'map_width': 3640, 'panel': 'bottom'},
    'labels': [],                            # geographic labels: {text, lon, lat, cls: country|range|sea|river|town, size}
    'towns': [],                             # reference towns: {name, lon, lat, side}
    'legs': 'all', 'places': 'all',          # which legs and places this map shows
    'extend': None,                          # video-only painting extension: {ext: [...], blend: [lon_a, lon_b]}
}


def deep_merge(a, b):
    out = copy.deepcopy(a)
    for k, v in (b or {}).items():
        out[k] = deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def _rows(v, base):
    if isinstance(v, str):
        with open(base / v, newline='', encoding='utf-8-sig') as f:
            rows = [dict((k.strip(), (x or '').strip()) for k, x in r.items()) for r in csv.DictReader(f)]
        for r in rows:
            for k in list(r):
                if r[k] == '': r[k] = None
                elif k in ('lat', 'lon', 'km', 'seq'):
                    r[k] = float(r[k]) if k != 'seq' else int(float(r[k]))
            for k in ('approx', 'highspeed'):
                if isinstance(r.get(k), str): r[k] = r[k].lower() in ('true', 'yes', 'y', '1')
            for k in ('via', 'hosts'):
                if isinstance(r.get(k), str): r[k] = [s.strip() for s in r[k].split(';') if s.strip()]
        return rows
    return list(v or [])


class Trip:
    def __init__(self, path):
        self.path = Path(path).resolve(); self.base = self.path.parent
        raw = yaml.safe_load(open(self.path, encoding='utf-8')) or {}
        self.cfg = deep_merge(DEFAULTS, raw)
        self.places = {p['id']: p for p in _rows(self.cfg['places'], self.base)}
        self.legs = sorted(_rows(self.cfg['legs'], self.base), key=lambda l: (l.get('seq') or 0))
        self.maps = {k: deep_merge(MAP_DEFAULTS, v) for k, v in (self.cfg['maps'] or {}).items()}
        self.build = (self.base / self.cfg['build_dir'])            # created by the steps that write into it

    def file(self, p):
        return None if p is None else (Path(p) if Path(p).is_absolute() else self.base / p)

    def leg(self, lid):
        return next(l for l in self.legs if l['id'] == lid)

    @property
    def style(self): return self.cfg['style']

    @property
    def video(self): return self.cfg['video']
