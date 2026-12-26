"""Geometry: distances, the oblique projection of a rendered painting, and page coordinates."""
import json, math
import numpy as np

R_KM = 6371.0088
CX = math.cos(math.radians(30))           # longitude scale of the equirectangular base (fixed at 30 N for every map)


def hav_km(lon1, lat1, lon2, lat2):
    la1, lo1, la2, lo2 = map(math.radians, (lat1, lon1, lat2, lon2))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R_KM * math.asin(math.sqrt(h))


def geodesic_km(lon1, lat1, lon2, lat2):
    from pyproj import Geod
    return Geod(ellps='WGS84').inv(lon1, lat1, lon2, lat2)[2] / 1000


def path_km(pts):
    """Sum of WGS84 geodesic segments; pts as (lon, lat)."""
    from pyproj import Geod
    g = Geod(ellps='WGS84'); lo = [p[0] for p in pts]; la = [p[1] for p in pts]
    return g.line_length(lo, la) / 1000 if len(pts) > 1 else 0.0


def gc_points(lon1, lat1, lon2, lat2, n=64):
    from pyproj import Geod
    return [(lon1, lat1)] + [tuple(p) for p in Geod(ellps='WGS84').npts(lon1, lat1, lon2, lat2, n)] + [(lon2, lat2)]


class Projection:
    """Maps lon/lat to painting px (P) and to page CSS px (css) for a painting rendered by relief.render.
    The ground point is lifted by the coarse lift surface, exactly as the painting was, so markers sit on the terrain."""
    def __init__(self, json_path, hc_path, map_left, map_top, map_width):
        m = json.load(open(json_path)); self.m = m
        self.Hc = np.load(hc_path, mmap_mode='r')
        self.N, self.VERT, self.TOP, self.W, self.H = m['N'], m['VERT'], m['TOP'], m['W'], m['H']
        self.L0, self.L1, self.B0, self.T1 = m['ext']; self.RC = self.N / m['Nc']; self.TILT = m.get('tilt', 0.58)
        self.MX, self.MY, self.MW = map_left, map_top, map_width
        self.u = self.W / map_width; self.MH = map_width * self.H / self.W

    def P(self, lon, lat):
        x, yg = (lon - self.L0) * CX * self.N, (self.T1 - lat) * self.N
        h = self.Hc[int(np.clip(yg / self.RC, 0, self.Hc.shape[0] - 1)), int(np.clip(x / self.RC, 0, self.Hc.shape[1] - 1))]
        return float(x), float(yg * self.TILT - h * self.VERT + self.TOP)

    def css(self, lon, lat):
        x, y = self.P(lon, lat); return self.MX + x / self.u, self.MY + y / self.u

    def k(self, px):                       # CSS px -> painting units (for stroke widths and radii in the map SVG)
        return px * self.u

    def km_per_px_ew(self, lat=30.0):      # page px -> km, east-west at a latitude
        return 111.32 * math.cos(math.radians(lat)) / (CX * self.N / self.u)
