"""Download and cache the open datasets the maps use. Everything lands under the data folder (TRIPMAP_DATA, or ~/.tripmap/data).
Nothing here is bundled with the package: the datasets are large and carry their own licences (credit them on every map).
  ETOPO 2022 15 arc-second tiles (NOAA NCEI)       relief and seabed
  OSM simplified land polygons (osmdata.openstreetmap.de, ODbL)   coastline
  Natural Earth 10 m (public domain)               rivers, lakes, regions, countries (with worldview variants)
  Geofabrik OSM extracts (ODbL)                    rail track and stations, by country"""
import math, os, zipfile, json
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import requests

UA = 'tripmap/0.4 (route maps and videos; contact via the user running it)'
ETOPO_URL = 'https://www.ngdc.noaa.gov/thredds/fileServer/global/ETOPO2022/15s/15s_surface_elev_netcdf/ETOPO_2022_v1_15s_{t}_surface.nc'
NE_URL = 'https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/{n}.geojson'
LAND_URL = 'https://osmdata.openstreetmap.de/download/simplified-land-polygons-complete-3857.zip'
GEOFABRIK_URL = 'https://download.geofabrik.de/{region}-latest.osm.pbf'
WORLDVIEWS = ['default', 'arg', 'bdg', 'bra', 'chn', 'deu', 'egy', 'esp', 'fra', 'gbr', 'grc', 'idn', 'ind', 'isr', 'ita', 'jpn', 'kor', 'mar',
              'nep', 'nld', 'pak', 'pol', 'prt', 'pse', 'rus', 'sau', 'swe', 'tur', 'twn', 'ukr', 'usa', 'vnm']


def data_dir(cfg_dir=None):
    d = Path(cfg_dir or os.environ.get('TRIPMAP_DATA') or Path.home() / '.tripmap' / 'data')
    d.mkdir(parents=True, exist_ok=True); return d


def download(url, dest, log=print, chunk=1 << 20):
    dest = Path(dest)
    if dest.exists() and dest.stat().st_size > 0: return dest
    dest.parent.mkdir(parents=True, exist_ok=True); tmp = dest.with_suffix(dest.suffix + '.part')
    log(f'downloading {url}')
    with requests.get(url, stream=True, timeout=120, headers={'User-Agent': UA}) as r:
        r.raise_for_status(); n = 0
        with open(tmp, 'wb') as f:
            for b in r.iter_content(chunk):
                f.write(b); n += len(b)
    tmp.replace(dest); log(f'  saved {dest.name} ({n / 1e6:.1f} MB)'); return dest


# ---------------- elevation ----------------
def _tile_name(top, left):
    return f"{'N' if top >= 0 else 'S'}{abs(top):02d}{'E' if left >= 0 else 'W'}{abs(left):03d}"


def etopo_tiles(ext):
    """ETOPO 15 s tiles are 15 x 15 degrees, named by their top-left corner (N45E030 covers 30-45 N, 30-45 E)."""
    lon0, lon1, lat0, lat1 = ext
    tops = range(int(math.ceil(lat1 / 15) * 15), int(math.floor(lat0 / 15) * 15), -15)
    lefts = range(int(math.floor(lon0 / 15) * 15), int(math.ceil(lon1 / 15) * 15), 15)
    return [(t, l, _tile_name(t, l)) for t in tops for l in lefts]


def dem_mosaic(ext, root, log=print, pad=1.0):
    """Float32 mosaic at 240 px/deg (15 s) covering ext plus pad, as a memmap cached by extent. Rows run north to south."""
    import h5py
    lon0, lon1, lat0, lat1 = ext[0] - pad, ext[1] + pad, ext[2] - pad, ext[3] + pad
    tiles = etopo_tiles((lon0, lon1, lat0, lat1))
    T = max(t for t, _, _ in tiles); L = min(l for _, l, _ in tiles)
    B = min(t for t, _, _ in tiles) - 15; R = max(l for _, l, _ in tiles) + 15
    out = Path(root) / 'dem' / f'etopo15_{_tile_name(T, L)}_{_tile_name(B, R)}.npy'
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        arr = np.lib.format.open_memmap(out.with_suffix('.tmp.npy'), mode='w+', dtype=np.float32, shape=((T - B) * 240, (R - L) * 240))
        for t, l, nm in tiles:
            f = download(ETOPO_URL.format(t=nm), Path(root) / 'etopo15' / f'ETOPO_2022_v1_15s_{nm}_surface.nc', log)
            z = h5py.File(f, 'r')['z'][:].astype(np.float32)[::-1]          # files run south to north
            r, c = (T - t) * 240, (l - L) * 240
            arr[r:r + z.shape[0], c:c + z.shape[1]] = z
        arr.flush(); del arr
        out.with_suffix('.tmp.npy').replace(out)
    return SimpleNamespace(dem=np.load(out, mmap_mode='r'), dem_lon0=float(L), dem_lat1=float(T), dem_res=240)


# ---------------- vectors ----------------
def natural_earth(name, root, log=print):
    return download(NE_URL.format(n=name), Path(root) / 'ne' / f'{name}.geojson', log)


def countries(root, worldview='default', log=print):
    nm = 'ne_10m_admin_0_countries' + ('' if worldview in (None, 'default') else f'_{worldview}')
    return natural_earth(nm, root, log)


def land_polygons(root, log=print):
    z = download(LAND_URL, Path(root) / 'osm_land' / 'simplified-land-polygons-complete-3857.zip', log)
    shp = Path(root) / 'osm_land' / 'simplified-land-polygons-complete-3857' / 'simplified_land_polygons.shp'
    if not shp.exists():
        with zipfile.ZipFile(z) as zf: zf.extractall(Path(root) / 'osm_land')
    return shp


def land_borders(root, worldview='default', log=print):
    """Land borders as lines: every country edge minus the coastline (Natural Earth has no worldview border-line files)."""
    out = Path(root) / 'ne' / f'borders_land_{worldview}.geojson'
    if out.exists(): return out
    import geopandas as gpd
    from shapely.ops import unary_union
    c = gpd.read_file(countries(root, worldview, log)); land = gpd.read_file(natural_earth('ne_10m_coastline', root, log))
    edges = unary_union([g.boundary for g in c.geometry if g is not None])
    coast = unary_union(list(land.geometry)).buffer(0.02)
    b = edges.difference(coast)
    gpd.GeoDataFrame(geometry=[b], crs=4326).explode(index_parts=False).to_file(out, driver='GeoJSON')
    return out


def relief_data(ext, root, worldview='default', log=print):
    d = dem_mosaic(ext, root, log)
    d.land = land_polygons(root, log)
    d.lakes = natural_earth('ne_10m_lakes', root, log)
    d.rivers = natural_earth('ne_10m_rivers_lake_centerlines_scale_rank', root, log)
    d.regions = natural_earth('ne_10m_geography_regions_polys', root, log)
    d.countries = countries(root, worldview, log)
    return d


def osm_extract(region, root, log=print):
    """region as Geofabrik names it, e.g. 'asia/china', 'europe/germany', 'asia/gcc-states'."""
    return download(GEOFABRIK_URL.format(region=region), Path(root) / 'osm' / (region.replace('/', '_') + '-latest.osm.pbf'), log)
