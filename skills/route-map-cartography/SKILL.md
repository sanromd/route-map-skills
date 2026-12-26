---
name: "route-map-cartography"
description: Turn trip data (KML/CSV flight tracks, city names with dates, rail and car legs) into accurate map geometry and distances for route maps and videos. Use before drawing any trip route map.
---

# Route-map cartography: data to geometry

This skill covers getting the geography right before anything is painted or animated. It follows the method behind the HPL China trip maps (Nov–Dec 2026).

The companion skills are:
- **route-map-imaging**: the watercolour relief.
- **route-map-styling**: the house style.
- **route-map-visualisation**: static outputs.
- **route-map-video**: clips.

The review skill **illustrated-map-cartographer** judges the result.

## Where the work runs

- **Preferred: the user's own machine, with the `tripmap` package** (`tripmap geocode | ingest | route`). It has direct internet, more cores, and any licensed fonts installed. Ask the user to run it and send back the output files, or work through a connected shell if this session has one.
- **In a cloud session:** use the bundled `scripts/tripmap/` (a copy of the package). The data hosts may be blocked; say so and ask for the files instead of guessing.

## Inputs the user may give

| Input | Read with | Notes |
|---|---|---|
| Flightradar24 KML (one Point per position, with `<when>`) | `ingest.read_kml` | Altitude 0 marks the ground; the airborne part runs from the last ground point to the first one after landing |
| Generic KML (LineString, gx:Track) | `ingest.read_kml` | Usually no altitude; treat the whole line as the flight |
| CSV track: `time, lon, lat, alt` (any case) | `ingest.read_csv_track` | Time is optional |
| City names with dates | `geocode.run`, then the user confirms | Never use a lookup result unconfirmed |
| Rail leg: stations in order | `rail.run` on a Geofabrik extract | Station names as tagged in OSM (`name`, `name:en`, `name:zh`…) or `lat,lon` |
| Car or ship leg | straight or stylised line | Distance is an estimate: mark it ≈ |

The file formats are in `references/input-formats.md`.

## Method

1. **Places.** Use coordinates the user gives. Otherwise look them up with Nominatim: identify the client, wait at least 1 s between requests, cache results, and ask for English names. Write a confirmation table and wait for the user's "confirmed".
   - Airports: use the airport position, not the city centre.
   - Visits: use the venue or district if known, otherwise the city.
   - Note which positions are inferred (e.g. "Foshan West is inferred from 'by train to Nanhai'").
2. **Flights.** Draw the real track whenever a track exists.
   - Report the airborne distance, the gate-to-gate distance, the great-circle distance, and any gaps over 15 minutes. Gaps are drawn straight, so the distance is an underestimate; say so.
   - Simplify final approach loops only if they clash with other features, and say what was simplified. The distance still includes the loop.
   - With no track, use a great-circle arc. Never invent a track.
3. **Rail.** Find the shortest path on OSM track through the stations the leg serves, weighting high-speed track first (other track × 1.6).
   - A smooth arc that bypasses intermediate stations is an error.
   - Check where each station snaps to the track; snaps over about 1 km need a look.
   - Report the lines used.
4. **Car.** Draw stylised straight or gently curved lines unless the user asks for road routing. Estimate the distance (about 1.15 × great-circle, or the user's figure) and mark it ≈.
5. **Distances.**
   - Give both great-circle (WGS84 geodesic) and route distance for each leg.
   - Totals: the great-circle sum and the distance travelled.
   - State uncertainty where figures are estimates, for example ≈ 4 220 ± 30 km. Combine independent uncertainties in quadrature and say what dominates.
   - Report per-mode subtotals.
6. **Extent.** Use the places and tracks plus a margin of about 2°. Widen the map if a close-up would sit against the map's edge.
   - Example: home lay 2.5° from the west edge, so the video painting was extended west by 7.5°.
   - Painting scale `N` (px per degree) of about 4.06 × the page scale keeps zooms up to about 4× sharp.
7. **Borders and names.**
   - Choose the Natural Earth worldview to suit the audience (e.g. `chn` for maps used in China). Say which one was used and what that implies (Taiwan, the nine-dash line, Kashmir).
   - Use neutral names where usage is disputed ("The Gulf").
   - Formal publication in China needs a Ministry of Natural Resources standard map and a review number.

## Rules

- Never fill a gap from memory. If a position, date or station is missing, ask.
- Never upgrade certainty. "6 kW?" becomes "6 kW (unconfirmed)"; an estimated leg stays ≈.
- Units: SI, with a non-breaking space before units and around ≈ and ±, and a narrow space for digit grouping (1 539 km).
- Credit the data on every output: ETOPO 2022 (NOAA NCEI); © OpenStreetMap contributors (ODbL); Natural Earth; the track supplier.
- Flightradar24's terms for sharing derived maps outside the organisation are unchecked; flag this whenever a map leaves the organisation.

## Checks before handing over geometry

- Each place is in the right relative position, and coastal versus inland is correct (e.g. Nantong lies on the north bank of the Yangtze, not on the coast).
- Each route passes through the cities it actually served, and map text agrees with the panel (starts, ends, stations, dates, modes).
- Legs add up to the totals, per-mode subtotals add up, and ≈ appears wherever an estimate went in.
- A distance table from `tripmap qa` or `scripts/tripmap/qa.py`, sent to the user.

## Bundled files

- `scripts/tripmap/ingest.py`, `geo.py`, `geocode.py`, `rail.py`, `fetch.py`: the package modules (also usable directly).
- `references/input-formats.md`: CSV and YAML fields.
- `references/data-sources.md`: URLs, licences, and caching.
