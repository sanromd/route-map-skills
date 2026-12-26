# Data sources (downloaded on demand, cached; never bundled)

| Data | URL pattern | Licence / credit | Notes |
|---|---|---|---|
| ETOPO 2022 15″ surface (land and seabed) | `https://www.ngdc.noaa.gov/thredds/fileServer/global/ETOPO2022/15s/15s_surface_elev_netcdf/ETOPO_2022_v1_15s_{N45E030}_surface.nc` | NOAA NCEI, credit "ETOPO 2022 (NOAA NCEI)" | 15° × 15° tiles named by their top-left corner. Files run south to north, so flip them. Read with h5py (`z`, `lat`, `lon`) |
| Copernicus GLO-90 | `https://copernicus-dem-90m.s3.amazonaws.com/{tile}/{tile}.tif` | ESA/Copernicus | Used for the China A3/A0 maps (finer relief) |
| OSM simplified land polygons | `https://osmdata.openstreetmap.de/download/simplified-land-polygons-complete-3857.zip` | © OpenStreetMap contributors, ODbL | Coastline |
| Natural Earth 10 m | `https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/{name}.geojson` | Public domain | lakes, `rivers_lake_centerlines_scale_rank`, `geography_regions_polys`, `admin_0_countries[_{worldview}]`, coastline |
| Land borders by worldview | derived: country edges minus the coastline | Natural Earth | Natural Earth has no worldview border-line file |
| Geofabrik OSM extracts | `https://download.geofabrik.de/{region}-latest.osm.pbf` | © OpenStreetMap contributors, ODbL | Rail ways and stations. China is over 1 GB; read with pyosmium using an on-disk node index |
| Nominatim | `https://nominatim.openstreetmap.org/search` | ODbL; usage policy: identify the client, at most 1 request per second, cache | Confirm every result |
| Flight tracks | Flightradar24 KML export (user-supplied) | Supplier's terms | Not for redistribution; check the terms before external use |

The cache lives in `TRIPMAP_DATA` (default `~/.tripmap/data`). Keep downloaded data, user tracks and licensed fonts out of skills, packages and published pages.
