# anim.js CFG fields

| Field | Meaning |
|---|---|
| `hide` | layers never shown (panel layers, unvisited places, later legs) |
| `done`, `dim` | earlier legs and their opacity |
| `draw[]` | `{legs: ['leg-x'], t0, t1, mode, bar: [line1, line2], km, approx, china, reverse?, only?}`; `china` true means the leg counts in the running total |
| `pins` | `[['city-x', t], ...]` pop-in times |
| `dest` | destination layer (glide target) |
| `wide` | `'page'` or a list of layers to fit in the opening view |
| `wideMax` | cap on the opening zoom |
| `fill`, `fillInset` | wide view at least the map's width; inset (left, top, right, bottom) in container px |
| `zoom`, `scale`, `focus` | glide start and end times, close zoom, and the destination's screen position (0–1) |
| `track` | `{leg, start: {at, fx, fy, s}, end: {...}, sMid, out, in, lead, sigma}` follow-the-flight camera |
| `edges` | usable map area per column (from `measure_edges`) for frame-filling cameras |
| `homeExt` | video-only painting override `{img: {src, left, top, width, height}, u, edges, marks?, flights?, borders?, removeCard?}` |
| `mapOffset` | map container position on the page (default [100, 64]) |
| `caption` | `[kicker, place, hosts]` |
| `cum0`, `cumLabel` | running total before this clip, and its label |
| `scaleKm`, `scaleKm2`, `scaleSwitch` | scale distances and the zoom band where they cross-fade |
| `cardScaleKm` | separate scale for an inset that the camera ends on |
| `iconPx`, `fps`, `dur`, `debugScale` | icon size, frame rate, length, and keeping the map's own bar visible for checking |
