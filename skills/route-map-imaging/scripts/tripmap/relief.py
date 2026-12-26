"""Watercolour oblique relief, rendered in vertical strips (port of the approved render_wide.py).
Columns are independent in the oblique view, so the painting is built strip by strip; low-frequency fields live on a coarse grid
(seamless), fine noise is block-seeded (identical across strip seams), and every blur, noise and edge width scales with S = N/70.
Outputs OUT.npy (uint8 RGB), OUT.json (geometry: W, H, N, TOP, VERT, ext, tilt, ZF...), OUT_Hc.npy (coarse lift surface for labels).
GPU: with gpu=True and CuPy available, the large Gaussian filters run on the GPU (cupyx.scipy.ndimage); everything else is NumPy."""
import json, math, time, warnings
import numpy as np
from types import SimpleNamespace
warnings.filterwarnings('ignore')
from PIL import Image, ImageDraw
import scipy.ndimage as _ndi
from scipy.ndimage import sobel, map_coordinates, zoom, distance_transform_edt
import geopandas as gpd
from shapely.geometry import box, Polygon
from shapely.ops import unary_union
from shapely.strtree import STRtree
from rasterio.features import rasterize
from affine import Affine

DEFAULT_ARID_REGIONS = ['ARABIAN PENINSULA', 'An Nafud Desert', 'RUB’ AL KHALI', 'Wahiba Sands', 'Kavir Desert', 'LUT DESERT', 'Margo Desert', 'Rigestan',
                        'BALUCHISTAN', 'THAR DESERT', 'TARIM BASIN', 'TAKLIMAKAN DESERT', 'Qaidam Basin', 'Junggar Basin', 'Hexi Corridor', 'GOBI DESERT',
                        'Mu Us Desert', 'GARAGUM DESERT', 'QIZILQUM DESERT', 'TURAN LOWLAND', 'Mesopotamia', 'Hasa Plain', 'SAHARA', 'SYRIAN DESERT',
                        'NEGEV', 'KALAHARI DESERT', 'NAMIB DESERT', 'ATACAMA DESERT', 'GREAT SANDY DESERT', 'GIBSON DESERT', 'GREAT VICTORIA DESERT',
                        'SONORAN DESERT', 'MOJAVE DESERT', 'CHIHUAHUAN DESERT', 'GREAT BASIN']
DEFAULT_ARID_COUNTRIES = ['Iran', 'Afghanistan', 'Saudi Arabia', 'Qatar', 'Bahrain', 'United Arab Emirates', 'Kuwait', 'Oman']


def _gpu_gauss():
    try:
        import cupy as cp, cupyx.scipy.ndimage as cnd
        cp.zeros(1).sum()
        def gf(a, sigma, **kw):
            if np.asarray(a).size < 2_000_000: return _ndi.gaussian_filter(a, sigma, **kw)
            return cp.asnumpy(cnd.gaussian_filter(cp.asarray(a), sigma, **kw))
        return gf
    except Exception:
        return None


def render(out, N, ext, smooth_km=1.0, lift_km=10.0, vx=12.0, tilt=0.82, zf=None, S=None, xr=None, strip=1536, Nc=154.0, seed=7,
           rivers='auto', arid_regions=None, arid_countries=None, extra_water=(), estuary=(), sea_water=(), data=None, gpu=False, log=print):
    """Render one painting. data: object with dem (2-D array, rows from dem_lat1 down at dem_res px/deg), dem_lon0, dem_lat1, dem_res,
    land (OSM land polygons), lakes, rivers, regions, countries (Natural Earth files)."""
    A = SimpleNamespace(out=out, N=float(N), ext=list(ext), smooth_km=smooth_km, lift_km=lift_km, vx=vx, tilt=tilt, zf=zf, S=S, xr=xr,
                        strip=strip, Nc=Nc, seed=seed, rivers=rivers, arid_regions=arid_regions or DEFAULT_ARID_REGIONS,
                        arid_countries=DEFAULT_ARID_COUNTRIES if arid_countries is None else arid_countries,
                        extra_water=list(extra_water), estuary=list(estuary), sea_water=list(sea_water))
    D = data
    gaussian_filter = (_gpu_gauss() if gpu else None) or _ndi.gaussian_filter
    t0 = time.time()
    _log = log
    def log(*a): _log(f'[{time.time() - t0:7.1f}s]', *a)

    LON0, LON1, LAT0, LAT1 = A.ext
    N = A.N; S = A.S if A.S else N / 70.0; CX = math.cos(math.radians(30)); TILT = A.tilt
    W0 = int((LON1 - LON0) * CX * N); H0 = int((LAT1 - LAT0) * N)
    VERT = N / 1000.0 * 0.32 * A.vx / 35.5
    km_px = 111.2 / N
    Nc = min(A.Nc, N); Wc = int((LON1 - LON0) * CX * Nc); Hc = int((LAT1 - LAT0) * Nc); rc = N / Nc   # full px per coarse px
    log('grid', W0, H0, 'S=%.2f' % S, 'coarse', Wc, Hc)

    # ---------------- shared inputs ----------------
    dem, M0, MA1, MR = D.dem, D.dem_lon0, D.dem_lat1, D.dem_res; bat = dem
    bb = box(LON0 - 0.5, LAT0 - 0.5, LON1 + 0.5, LAT1 + 0.5)
    landg = gpd.read_file(D.land,
                          bbox=tuple(gpd.GeoSeries([bb], crs=4326).to_crs(3857).total_bounds.tolist())).to_crs(4326)
    landg = [g for g in landg.geometry]
    lk = gpd.read_file(D.lakes); lk = lk[lk.intersects(bb)]
    lk = [g for g in lk[(lk.scalerank <= 5) | (lk.name.notna() & (lk.scalerank <= 7))].geometry]
    rv = gpd.read_file(D.rivers); rv = rv[rv.intersects(bb)]
    if A.rivers == 'auto':                     # by Natural Earth scale rank: the largest rivers in the extent
        MAJOR = set(rv[rv.scalerank <= 1]['name'].dropna()); MINOR = set(rv[(rv.scalerank > 1) & (rv.scalerank <= 3)]['name'].dropna())
    else:
        MAJOR, MINOR = set(A.rivers.get('major', [])), set(A.rivers.get('minor', []))
    rivlines = []
    for _, r in rv[rv.name.isin(MAJOR | MINOR)].iterrows():
        for g in ([r.geometry] if r.geometry.geom_type == 'LineString' else list(r.geometry.geoms)):
            rivlines.append((5 if r['name'] in MAJOR else 3, [c[:2] for c in g.coords]))
    yw = [g for f in A.extra_water for g in gpd.read_file(f).geometry if g is not None and g.intersects(bb)]      # extra river water polygons (e.g. a wide lower river)
    est = [g for f in A.estuary for g in gpd.read_file(f).geometry if g is not None and g.intersects(bb)]          # estuary polygons painted as deep water
    sw = [g for f in A.sea_water for g in gpd.read_file(f).geometry if g is not None and g.intersects(bb)]        # water polygons that replace land

    _rg = gpd.read_file(D.regions)
    _cn = gpd.read_file(D.countries)
    aridg = [g for g in _rg[_rg.NAME.isin(set(A.arid_regions))].geometry] + [g for g in _cn[_cn.NAME.isin(set(A.arid_countries))].geometry]
    def sample(arr, lat, lon):      # bilinear sample of a 1/360 deg mosaic; lat (rows,), lon (cols,)
        my = ((MA1 - lat) * MR - 0.5)[:, None]; mx = ((lon - M0) * MR - 0.5)[None, :]
        return map_coordinates(arr, [np.broadcast_to(my, (len(lat), len(lon))), np.broadcast_to(mx, (len(lat), len(lon)))], order=1).astype(np.float32)

    # ---------------- noise ----------------
    BLK = 1024
    def white(r0, r1, c0, c1, seed):
        out = np.empty((r1 - r0, c1 - c0), np.float32)
        for bi in range(r0 // BLK, (r1 - 1) // BLK + 1):
            for bj in range(c0 // BLK, (c1 - 1) // BLK + 1):
                z = np.random.default_rng([seed, bi + 100000, bj + 100000]).standard_normal((BLK, BLK), dtype=np.float32)
                ya, yb = max(r0, bi * BLK), min(r1, (bi + 1) * BLK); xa, xb = max(c0, bj * BLK), min(c1, (bj + 1) * BLK)
                out[ya - r0:yb - r0, xa - c0:xb - c0] = z[ya - bi * BLK:yb - bi * BLK, xa - bj * BLK:xb - bj * BLK]
        return out
    _sd = {}
    def filt_std(sig):
        if sig not in _sd:
            z = np.random.default_rng(99).standard_normal((1024, 1024)).astype(np.float32)
            _sd[sig] = (gaussian_filter(z, sig) if sig > 0 else z)[64:-64, 64:-64].std()
        return _sd[sig]
    def target(sig_a4, amp_a4): return filt_std(sig_a4) * amp_a4        # the A4 field's contrast
    def fine_noise(r0, r1, c0, c1, sig_a4, amp_a4, seed):
        sig = max(sig_a4, 0.45) * S; h = int(math.ceil(3 * sig)) + 1
        z = white(max(0, r0 - h), r1 + h, max(0, c0 - h), c1 + h, seed)
        z = gaussian_filter(z, sig)[(r0 - max(0, r0 - h)):(r0 - max(0, r0 - h)) + (r1 - r0), (c0 - max(0, c0 - h)):(c0 - max(0, c0 - h)) + (c1 - c0)]
        return z / filt_std(sig) * target(sig_a4, amp_a4)
    def up(arr_c, rows, cols, rscale):   # interpolate a coarse field at full-res rows/cols (pixel-centre aligned)
        ry = ((rows + 0.5) / rscale - 0.5)[:, None]; cx_ = ((cols + 0.5) / rscale - 0.5)[None, :]
        return map_coordinates(arr_c, [np.broadcast_to(ry, (len(rows), len(cols))), np.broadcast_to(cx_, (len(rows), len(cols)))], order=1, mode='nearest').astype(np.float32)

    # ---------------- coarse fields ----------------
    Tc = Affine(1 / (CX * Nc), 0, LON0, 0, -1 / Nc, LAT1)
    latc = LAT1 - (np.arange(Hc) + 0.5) / Nc; lonc = LON0 + (np.arange(Wc) + 0.5) / (CX * Nc)
    Hraw_c = sample(dem, latc, lonc)
    land_c = rasterize(((g, 1) for g in landg), out_shape=(Hc, Wc), transform=Tc, dtype='uint8').astype(bool)
    yz_c = rasterize(((g, 1) for g in yw), out_shape=(Hc, Wc), transform=Tc, dtype='uint8').astype(bool) if yw else np.zeros((Hc, Wc), bool)
    Hl_c = gaussian_filter(Hraw_c, A.lift_km / (111.2 / Nc))
    Hl_c = np.where(land_c, np.clip(Hl_c, 5, None), 0.0).astype(np.float32)
    bl_c = gaussian_filter(np.random.default_rng([A.seed, 1]).standard_normal((Hc, Wc)).astype(np.float32), 18 * S / rc); bl_c /= bl_c.std()
    coast_c = gaussian_filter(land_c.astype(np.float32), 22 * S / rc)
    depth_c = np.clip(-sample(bat, latc, lonc), 0, None)
    arid_c = gaussian_filter(rasterize(((g, 1) for g in aridg), out_shape=(Hc, Wc), transform=Tc, dtype='uint8').astype(np.float32), 30 / (111.2 / Nc))
    f_c = gaussian_filter(np.clip(np.log1p(depth_c / 30) / np.log1p(5000 / 30), 0, 1) ** 1.5, 3 * S / rc).astype(np.float32)
    HMAX = max(3600.0, float(Hl_c.max()))
    TOP = int(HMAX * VERT) + int(10 * S); SKIRT = int(round(14 * S))
    OUTH = int(H0 * TILT) + int(HMAX * VERT) + SKIRT + int(20 * S)
    OHc = int(OUTH / rc) + 2
    wob_c = gaussian_filter(np.random.default_rng([A.seed, 2]).standard_normal((OHc, Wc + 2)).astype(np.float32), 28 * S / rc); wob_c /= wob_c.std()
    grain6_c = gaussian_filter(np.random.default_rng([A.seed, 3]).standard_normal((OHc, Wc + 2)).astype(np.float32), 6 * S / rc)
    grain6_c = grain6_c / grain6_c.std() * target(6, 6)
    log('coarse fields done; OUTH', OUTH, 'TOP', TOP)

    # ---------------- shading calibration on a 1/360 deg grid (0.31 km), as the A4: std 0.225 on 300-1000 m ----------------
    Nm = 240.0; Wm = int((LON1 - LON0) * CX * Nm); Hmm_ = int((LAT1 - LAT0) * Nm)
    latm = LAT1 - (np.arange(Hmm_) + 0.5) / Nm; lonm = LON0 + (np.arange(Wm) + 0.5) / (CX * Nm)
    Hm_m = gaussian_filter(sample(dem, latm, lonm), A.smooth_km / (111.2 / Nm))
    land_m = rasterize(((g, 1) for g in landg), out_shape=(Hmm_, Wm), transform=Affine(1 / (CX * Nm), 0, LON0, 0, -1 / Nm, LAT1), dtype='uint8').astype(bool)
    Lv = np.array([-0.6, -0.55, 0.58]); Lv /= np.linalg.norm(Lv)
    def shade_of(zf, gx, gy, Nn):
        nx, ny = -gx / (110000 / Nn) * zf, -gy / (110000 / Nn) * zf
        return np.clip(((nx * Lv[0] + ny * Lv[1] + Lv[2]) / np.sqrt(nx ** 2 + ny ** 2 + 1) - 0.35) / 0.65, 0, 1)
    gxm = (sobel(Hm_m, 1) / 8).astype(np.float32); gym = (sobel(Hm_m, 0) / 8).astype(np.float32)
    mm_ = land_m & (Hm_m >= 300) & (Hm_m < 1000)
    lo, hi = 0.2, 40.0
    for _ in range(25):
        zf = (lo * hi) ** 0.5; sd = shade_of(zf, gxm[::2, ::2], gym[::2, ::2], Nm)[mm_[::2, ::2]].std()
        lo, hi = (zf, hi) if sd < 0.225 else (lo, zf)
    ZF = A.zf if A.zf else zf; del Hm_m, land_m, gxm, gym, mm_
    log('ZF %.3f' % ZF)

    stops = [(0,(196,212,170)),(150,(206,214,168)),(400,(222,214,165)),(800,(214,190,140)),(1300,(190,160,120)),(2000,(160,130,104)),(3000,(176,152,130)),(4200,(194,178,162)),(5200,(218,210,202)),(6500,(242,240,238))]
    sstops = [(0,(228,212,172)),(600,(220,198,156)),(1500,(204,176,136)),(2500,(184,154,120))]
    def sandc(h):
        out = np.empty(h.shape + (3,), np.float32); hs = [s_[0] for s_ in sstops]
        for c in range(3): out[..., c] = np.interp(h, hs, [s_[1][c] for s_ in sstops])
        return out
    def hyps(h):
        out = np.empty(h.shape + (3,), np.float32); hs = [s_[0] for s_ in stops]
        for c in range(3): out[..., c] = np.interp(h, hs, [s_[1][c] for s_ in stops])
        return out

    # ---------------- output ----------------
    X0, X1 = (A.xr if A.xr else (0, W0))
    OW = X1 - X0
    out_mm = np.lib.format.open_memmap(str(A.out) + '.npy', mode='w+', dtype=np.uint8, shape=(OUTH, OW, 3))
    HALO = 96 + 64
    def to_grid(lon, lat): return ((lon - LON0) * CX * N, (LAT1 - lat) * N)
    for sx0 in range(X0, X1, A.strip):
        sx1 = min(X1, sx0 + A.strip)
        a0, a1 = max(0, sx0 - HALO), min(W0, sx1 + HALO); w = a1 - a0
        cols = np.arange(a0, a1); rows = np.arange(H0)
        lon = LON0 + (cols + 0.5) / (CX * N); lat = LAT1 - (rows + 0.5) / N
        T = Affine(1 / (CX * N), 0, LON0 + a0 / (CX * N), 0, -1 / N, LAT1)
        def tg(lo_, la_): return ((lo_ - LON0) * CX * N - a0, (LAT1 - la_) * N)
        Hm = gaussian_filter(sample(dem, lat, lon), A.smooth_km / km_px)
        Hl = up(Hl_c, rows, cols, rc)
        land = rasterize(((g, 1) for g in landg), out_shape=(H0, w), transform=T, dtype='uint8').astype(bool)
        lakes = rasterize(((g, 1) for g in lk), out_shape=(H0, w), transform=T, dtype='uint8').astype(np.float32) if lk else np.zeros((H0, w), np.float32)
        im = Image.new('L', (w, H0), 0); d = ImageDraw.Draw(im)
        for wd, pts in rivlines:
            d.line([tg(*p) for p in pts], fill=255, width=max(1, int(round(wd * S))), joint='curve')
        riv = np.maximum(np.asarray(im).astype(np.float32) / 255.0, lakes); del im, lakes
        riv = gaussian_filter(riv, 1.5 * S)
        estmask = rasterize(((g, 1) for g in est), out_shape=(H0, w), transform=T, dtype='uint8').astype(bool) if est else np.zeros((H0, w), bool)
        yzw = rasterize(((g, 1) for g in yw), out_shape=(H0, w), transform=T, dtype='uint8').astype(bool) if yw else np.zeros((H0, w), bool)
        if yzw.any(): riv = np.maximum(riv, gaussian_filter(yzw.astype(np.float32), 1.0 * S) * 1.6)
        if sw:                                                     # water that cuts the coast (e.g. OSM river water in a wide estuary)
            swm = rasterize(((g, 1) for g in sw), out_shape=(H0, w), transform=T, dtype='uint8').astype(bool); land &= ~swm; estmask |= swm
        estmask &= ~land; del yzw                                  # estuary polygons colour open water only: islands inside stay land
        riv *= land
        Hm = np.where(land, np.clip(Hm, 5, None), 0.0).astype(np.float32); Hm *= (1 - 0.6 * riv)
        Hl = np.where(land, np.clip(Hl, 5, None), 0.0).astype(np.float32) * (1 - 0.6 * riv)
        gx = (sobel(Hm, 1) / 8).astype(np.float32); gy = (sobel(Hm, 0) / 8).astype(np.float32)
        shade = shade_of(ZF, gx, gy, N).astype(np.float32); del gx, gy
        band = np.floor(np.clip(Hm, 0, None) / 320)
        bands = gaussian_filter(band, 0.8 * S)
        col = hyps(Hm); col *= 0.55; col += 0.45 * hyps(band * 320 + 160); del band
        bedge = np.clip(np.hypot(sobel(bands, 0), sobel(bands, 1)) * 1.2 * S, 0, 1); del bands
        col *= (1 - 0.10 * bedge)[..., None]; del bedge
        ar = up(arid_c, rows, cols, rc) * 0.8 * np.clip((3200 - Hm) / 1200, 0, 1)
        col *= (1 - ar[..., None]); col += sandc(Hm) * ar[..., None]; del ar
        bl = up(bl_c, rows, cols, rc)
        col *= (1 + 0.05 * bl)[..., None]
        col *= (0.62 + 0.48 * shade[..., None]); del shade
        coast = up(coast_c, rows, cols, rc); f = up(f_c, rows, cols, rc)
        sea = np.stack([150 + 60 * coast + 12 * bl, 185 + 40 * coast + 10 * bl, 205 + 25 * coast + 6 * bl], -1); del coast, bl
        sea *= (1 - 0.30 * f[..., None]); sea += np.array([112, 146, 178.0], np.float32) * (0.30 * f[..., None]); del f
        sea += fine_noise(0, H0, a0, a1, 1.2, 14, A.seed + 11)[..., None]
        col = np.where(land[..., None], col, sea); del sea
        em = np.maximum(gaussian_filter(estmask.astype(np.float32), 1.2 * S), estmask)[..., None]; del estmask
        col *= (1 - 0.88 * em); col += np.array([92, 132, 166.0], np.float32) * (0.88 * em); del em
        a = np.clip(riv * 1.6, 0, 1)[..., None] * 0.85; del riv
        col *= (1 - a); col += np.array([120, 160, 190], np.float32) * a; del a
        np.clip(col, 0, 255, out=col)
        lastland = land[-1].copy(); del land, Hm
        # oblique pass
        out = np.full((OUTH, w, 3), 247.0, np.float32)
        sy_all = (rows[:, None].astype(np.float32) * TILT - Hl * VERT + TOP).astype(np.float32); del Hl
        cidx = np.arange(w)
        for r in range(H0):
            sy = sy_all[r]; nxt = sy_all[r + 1] if r + 1 < H0 else sy + TILT
            span = np.clip(np.ceil(nxt - sy) + 1, 1, int(60 * S)).astype(int); base = np.floor(sy).astype(int)
            for kk in range(span.max()):
                m = span > kk
                out[np.clip(base[m] + kk, 0, OUTH - 1), cidx[m]] = col[r, m]
        last = sy_all[-1]; top0 = sy_all[0].copy(); del sy_all, col
        from scipy.ndimage import minimum_filter1d, gaussian_filter1d
        top0 = gaussian_filter1d(minimum_filter1d(top0, int(30 * S) | 1, mode='nearest'), 12 * S, mode='nearest')
        ybot = int(H0 * TILT) + TOP + SKIRT
        for x in range(w):
            y0 = int(last[x]) + 1; ys = np.arange(y0, min(OUTH, ybot))
            if len(ys):
                c = np.array([176, 152, 120.0]) if lastland[x] else np.array([128, 160, 182.0])
                out[ys, x] = c[None, :] * (0.92 - 0.25 * ((ys - y0) / max(1, SKIRT)))[:, None]
        # screen-space finishing
        gl = gaussian_filter(out.mean(-1), 1.0 * S)
        edge = np.clip(np.hypot(sobel(gl, 0), sobel(gl, 1)) * S / 60, 0, 1); del gl
        out *= (1 - 0.12 * edge)[..., None]; del edge
        out = gaussian_filter(out, (0.8 * S, 0.8 * S, 0))
        orows = np.arange(OUTH)
        out += (fine_noise(0, OUTH, a0, a1, 0.7, 5, A.seed + 21) + up(grain6_c, orows, cols, rc))[..., None]
        wob = up(wob_c, orows, cols, rc)
        xx2 = cols[None, :].astype(np.float32); yy2 = orows[:, None].astype(np.float32)
        dist = np.minimum(np.minimum(xx2 + 10 * S, W0 - 1 - xx2 + 10 * S), np.minimum(yy2 - (top0 - 6 * S)[None, :], OUTH - 1 - yy2))
        alpha = np.clip((dist + 14 * S * wob) / (38 * S), 0, 1); del dist, wob
        out *= alpha[..., None]; out += np.array([248, 244, 236.0], np.float32) * (1 - alpha[..., None])
        out *= (1 - 0.10 * np.clip(1 - np.abs(alpha - 0.5) * 4, 0, 1))[..., None]; del alpha
        out += fine_noise(0, OUTH, a0, a1, 0, 2, A.seed + 31)[..., None]
        np.clip(out, 0, 255, out=out)
        out_mm[:, sx0 - X0:sx1 - X0] = out[:, sx0 - a0:sx1 - a0].astype(np.uint8)
        del out
        log('strip', sx0, sx1, 'done')
    out_mm.flush()
    json.dump({'tilt': TILT, 'vx': A.vx, 'W': W0, 'H': OUTH, 'N': N, 'TOP': TOP, 'VERT': VERT, 'ext': A.ext, 'xr': [X0, X1], 'Nc': Nc, 'ZF': ZF,
               'smooth_km': A.smooth_km, 'lift_km': A.lift_km}, open(str(A.out) + '.json', 'w'))
    np.save(str(A.out) + '_Hc.npy', Hl_c)
    log('done', OUTH, OW)

    return str(A.out)
