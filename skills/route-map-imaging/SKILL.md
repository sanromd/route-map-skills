---
name: "route-map-imaging"
description: Render, extend, and check the watercolour oblique-relief paintings behind route maps and videos (elevation data, renderer settings, resolution, joins, GPU). Use when a map needs a new or wider relief painting.
---

# Route-map imaging: the watercolour relief

The painting is a watercolour hypsometric relief in an oblique view from the south: an equirectangular base with x scaled by cos 30°, foreshortened by `tilt`, and the terrain lifted by `vx`.

The renderer (`scripts/tripmap/relief.py`, from tripmap) is the approved style. On 7 Dec 2026 the port reproduced the approved Home–China extension painting bit for bit (40–55° E, explicit river lists). The China maps' special handling of the Yangtze estuary maps onto the `extra_water` (upstream), `sea_water` (downstream) and `estuary` options, but was not re-verified pixel for pixel. `rivers: auto` and the default dry-land list can also differ from the approved maps, so pass explicit lists when matching them. **Don't restyle it ad hoc**; propose any style change to the user first, with a style-check crop.

## Where it runs

- **Preferred:** the user's machine, with `tripmap relief trip.yaml [--map NAME] [--gpu]`. It fetches ETOPO, OSM land and Natural Earth itself.
- **In the cloud:** call `relief.render(...)` from `scripts/tripmap/`, with data objects built by `fetch.relief_data`. Memory use is modest because it renders in strips (about 1 536 px).

## Settings (approved values)

| Map | Data | N (px/deg) | tilt | vx | smooth / lift | Notes |
|---|---|---|---|---|---|---|
| China A3 / A0 (300 dpi) | Copernicus GLO-90 | 230.55 / 615.85 | 0.58 | ≈ 35 | 0.5 / 10 km | 9 600 × 8 972 px at A0 |
| Home–China panorama (8K) | ETOPO 15″ | 220 | 0.82 | 12 | 1.0 / 10 km | 14 765 × 4 400 px; tilt 0.82 so the map fills half the page |
| Gulf close-up inset | ETOPO 15″ | 760, S = 2.1 | 0.82 | 12 | 0.5 / 4 km | `--zf 9.883` reuses the parent's shading |
| Video extension (west) | ETOPO 15″ | 220 | 0.82 | 12 | 1.0 / 10 km | Same settings as the parent, plus the parent's ZF |

- `N: auto` gives about 4.06 × the page scale. Zooms beyond that native resolution look soft: 6× and 8× were visibly soft, while 4–4.5× is the practical limit.
- `S = N/70` scales every blur, noise and edge width, so the look holds at any density. Override `S` only for small high-N insets, so they read at the parent's visual scale.
- Shading (`ZF`) is calibrated so terrain at 300–1 000 m has a shade standard deviation of 0.225. Pass the parent's ZF to any patch or extension so they match.
- `rivers` is `auto` (Natural Earth scale rank ≤ 1 major, ≤ 3 minor) or explicit lists.
- Dry lands are tinted towards sand from Natural Earth region outlines and listed countries, blurred about 30 km. This is a generalisation, not land-cover data; say so.
- `extra_water` polygons paint as river water (e.g. a wide lower river from OSM). `sea_water` polygons replace land with open water. `estuary` polygons colour open water deeper, leaving islands as land (e.g. Chongming Island). The Yangtze estuary needed all three.

## Extending a painting, or joining a patch

1. Render the extension with **identical settings** (N, tilt, vx, smooth, lift, seed, and the parent's ZF) and the **same latitude range**.
2. Register it:
   - **x offset:** `(L0_parent − L0_ext) · cos 30° · N` px.
   - **y offset:** `TOP_parent − TOP_ext`. TOP depends on the extent's highest lift, so it differs between renders.
   - Check that the overlap difference is lowest at zero shift (difference ±1–2 px); doubled coastlines mean misregistration.
3. Blend over 1.5–2°, mostly over sea, with a smoothstep. The noise fields are seeded per grid, so textures differ between renders and a blend over land can show. Keep the blend clear of the parent's deckled edge fade.
4. Mark it **video-only** unless the user approves changing the static maps. `tripmap` does this with `maps.NAME.extend: {ext, blend}`, which writes `relief_video.jpg`.

## Usable area for frame-filling cameras

The painting has a deckled fade on every side, roughly 38·S painting px wide plus up to ±14·S of wobble, and a south face (skirt) below the sea-level edge.

`video.measure_edges` finds, per column, the top and bottom of fully painted content from the image, with the bottom capped at the sea-level edge. Use it rather than a fixed margin: the fade is 29 CSS px at N = 220, 73 px on the A0 China map and 93 px at N ≈ 700.

## GPU

`--gpu` with CuPy runs the large Gaussian filters on an NVIDIA GPU; everything else stays in NumPy. Relief takes minutes, once per map. Frame capture in videos is the bigger cost, so suggest more `--workers` before GPU work.

## Checks

- Crop at 100 % at three places: a coast, a mountain range, and a river confluence. Check the plains are flat and the ranges sit where they belong.
- Check the rivers join at the right cities, the estuaries are open (e.g. Chongming Island visible), and no hard rectangles or seams show.
- Make the deckled edges consistent between the main map and any inset.
- After any renderer change, rerun the regression: render a known extent and compare it with the approved `.npy`. The maximum difference must be 0, unless the change was approved.
- Send a style-check crop before a full render, and change nothing without approval.

## Bundled files

- `scripts/tripmap/relief.py`: renderer.
- `scripts/tripmap/fetch.py`: data cache and ETOPO mosaic.
- `scripts/tripmap/pipeline.py`: extent, N, extension join, edges.
- `references/renderer-notes.md`: the formulas and colour ramps, for review.
