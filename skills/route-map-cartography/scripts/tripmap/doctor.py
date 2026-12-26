"""Report what this machine can do: Python packages, Chromium for Playwright, ffmpeg encoders (NVENC), CUDA/CuPy, fonts, data access."""
import importlib, platform, shutil, subprocess, sys


def check(log=print):
    ok = True
    log(f'tripmap doctor: Python {sys.version.split()[0]} on {platform.system()} {platform.machine()}')
    for m in ('numpy', 'scipy', 'shapely', 'geopandas', 'rasterio', 'pyproj', 'h5py', 'PIL', 'yaml', 'requests', 'osmium', 'playwright'):
        try:
            mod = importlib.import_module(m); log(f'  ok   {m} {getattr(mod, "__version__", "")}')
        except Exception as e:
            ok = False; log(f'  MISSING {m}: {e}')
    # browser
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page()
            pg.set_content("<p style=\"font-family:'Michelangelus'\">x</p><span id=a style=\"font:40px 'Michelangelus', monospace\">Hamburgefonstiv</span><span id=b style=\"font:40px monospace\">Hamburgefonstiv</span>")
            w = pg.evaluate("[document.getElementById('a').offsetWidth, document.getElementById('b').offsetWidth]")
            log(f'  ok   Chromium {b.version}')
            log(f"  {'ok  ' if w[0] != w[1] else 'note'} Michelangelus {'installed (maps use it)' if w[0] != w[1] else 'not found: maps fall back to Cormorant Garamond'}")
            b.close()
    except Exception as e:
        ok = False; log(f'  MISSING Chromium for Playwright: run  python -m playwright install chromium  ({str(e)[:80]})')
    # ffmpeg
    from .video import encoders, _works, ffmpeg_bin
    if shutil.which('ffmpeg'):
        have = encoders(); log(f'  ok   ffmpeg at {ffmpeg_bin()}; H.264 encoders: {", ".join(have) or "none"}')
        for e in ('h264_nvenc', 'libx264'):
            if e in have: log(f"  {'ok  ' if _works(e) else 'FAIL'} {e} test encode")
        if 'libx264' not in have: log('  note libx264 missing: install the GPL build (conda install -c conda-forge "ffmpeg=*=gpl*")')
    else:
        ok = False; log('  MISSING ffmpeg')
    # GPU
    try:
        out = subprocess.run(['nvidia-smi', '--query-gpu=name,memory.total,driver_version', '--format=csv,noheader'], capture_output=True, text=True, timeout=10).stdout.strip()
        log(f'  ok   NVIDIA GPU: {out}' if out else '  note no NVIDIA GPU reported')
    except Exception:
        log('  note nvidia-smi not found (no NVIDIA driver on PATH)')
    try:
        import cupy as cp; cp.zeros(1).sum(); log(f'  ok   CuPy {cp.__version__}: relief filters can run on the GPU (--gpu)')
    except Exception as e:
        log(f'  note CuPy not usable ({str(e)[:60]}); relief runs on the CPU')
    # data access
    import requests
    from .fetch import UA, data_dir
    log(f'  data folder: {data_dir()}')
    for nm, url in (('NOAA ETOPO', 'https://www.ngdc.noaa.gov/thredds/catalog/global/ETOPO2022/catalog.html'), ('Natural Earth (GitHub)', 'https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/README.md'),
                    ('Geofabrik', 'https://download.geofabrik.de/'), ('Nominatim', 'https://nominatim.openstreetmap.org/status')):
        try:
            r = requests.head(url, timeout=15, headers={'User-Agent': UA}, allow_redirects=True); log(f"  {'ok  ' if r.status_code < 400 else 'FAIL'} {nm} ({r.status_code})")
        except Exception as e:
            log(f'  FAIL {nm}: {str(e)[:60]}')
    log('all required parts present' if ok else 'some required parts are missing (see above)')
    return ok
