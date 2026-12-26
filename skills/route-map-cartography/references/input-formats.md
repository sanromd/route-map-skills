# Input formats (tripmap)

## places.csv

`id, name, kind, lat, lon, date_from, date_to, hosts, side, label, query`

- `id`: short key used by legs and clips (e.g. `khi`).
- `kind`: `home` (house marker), `visit` (numbered dark disc, numbered by `date_from`), `airport` (ring), `town` (small dot).
- `lat`/`lon`: decimal degrees. Leave empty to look up; then confirm `places_geocoded.csv` (`confirmed = yes`).
- `date_from`/`date_to`: ISO dates. They print as "6–7 March" or "30 October – 2 November".
- `hosts`: several values separated by `;`. They appear in the clip caption and the panel.
- `side`: label side, `left`, `right`, `above` or `below`.
- `label`: text on the map if different from `name` (e.g. "Home · Dhahran").
- `query`: lookup text if different from `name`.

## legs.csv

`id, seq, mode, from, to, date, label, track, via, osm_region, km, approx`

- `mode`: `air`, `rail`, `car` or `ship`.
- `track`: a path to KML or CSV. It is used for air and drawn along the airborne part.
- `via` (rail): station names in travel order, separated by `;`, e.g. `Wuhan;Zhengzhou East;Shijiazhuang;Beijing West`.
- `osm_region`: the Geofabrik extract name (`asia/china`, `europe/germany`, `asia/gcc-states`, …).
- `km`: overrides the distance. `approx = true` prints ≈ (default for car and ship without `km`).
- Rail options (in YAML): `highspeed: true|false`, `penalty: 1.6`, `corridor_deg: 0.6`.

## Track CSV

Columns `time, lon, lat, alt` (or `longitude`, `latitude`, `altitude`, `timestamp`), with ISO UTC times. Ground points have `alt = 0`.

## trip.yaml (outline)

```yaml
trip: {title, slug, kicker, subtitle, track_credit}
places: places.csv
legs: legs.csv
osm_region: asia/china            # default for rail legs
maps:
  NAME:
    extent: auto | [lon0, lon1, lat0, lat1]
    margin_deg: 2.0
    N: auto                       # painting px per degree
    tilt: 0.82                    # 0.58 for the China maps
    vx: 12                        # vertical exaggeration; China maps ≈ 35
    worldview: default | chn | ind | ...
    rivers: auto | {major: [...], minor: [...]}
    labels: [{text, lon, lat, cls: country|sea|range|desert|river}]
    towns: [{name, lon, lat, side}]
    extend: {ext: [lon0, lon1, lat0, lat1], blend: [lon_a, lon_b]}    # video only
cum: {label: Travelled in China, legs: [ids]}
clips: [...]                      # see route-map-video
video: {width: 3840, height: 2160, fps: 30, hold: 2.2, encoder: auto, crf: 16, workers: auto}
style: {serif: [Michelangelus, Cormorant Garamond]}
```
