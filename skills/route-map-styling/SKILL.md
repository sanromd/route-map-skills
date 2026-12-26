---
name: "route-map-styling"
description: "House style for watercolour route maps, map pages, and video overlays: palette, typography and font licensing, label washes, markers, line styles by transport mode, number and date formats. Use whenever map text, labels, or overlays are designed or changed."
---

# Route-map styling: the house style

These styles were approved by the user across the A4, A3, A0, 8K, layered and video versions (Nov–Dec 2026). Use them as they are. If something new is needed, propose it, show a style-check crop, and wait for approval. Never change approved styling silently.

## Conventions (always)

- **Language and units:** SI units, British spelling, Oxford commas, A4 for documents.
- **Spaces:** a non-breaking space between number and unit and around ≈ and ±, and a narrow no-break space for digit grouping (1 539 km, ≈ 4 220 ± 30 km).
- **Dates:** "6–7 March", "30 October – 2 November", "26 Oct evening" in tight spaces.
- **Uncertainty markers:** keep them visible on the map. "6 kW?" becomes "6 kW (unconfirmed)", and estimated distances carry ≈.

## Typography

- **Serif:** Michelangelus (Microsoft; Regular and Italic only, since the Bold weights wrap and look heavy), aliased as `'Map Serif'`, with Cormorant Garamond as the fallback. The serif is used for map labels, headings, route titles, ticks, and the scale caption.
- **Sans:** Source Sans 3, for host bars, distances, the legend, notes, and the video bar numbers (tabular figures).
- **Licence.** Michelangelus may be installed and used on the user's own devices, but not distributed.
  - Call it only with `local()`. Never put the font file in an artifact, a project, a package, a skill, or a page.
  - PDFs may embed subsets (its embedding flag is 0).
  - PNG and video are raster, so they are fine.
  - Colleagues without the font see Cormorant.
- **Arrows:** Michelangelus has no ⇄, so use ↔. The characters →, ≈ and ↔ inside Source Sans text fall back to a system font, which is acceptable.

## Palette

| Use | Colour |
|---|---|
| Paper | #f8f4ec |
| Ink | #2f2a26 |
| Muted text | #6a5646 / #4f453d |
| Rules | #c9b9a4 |
| Air | #3c5a86, dashed (10 9 at 3.6 px) |
| Rail (high-speed) | #9a3a26, solid |
| Car | #8a6418, dotted (0.5 6, round caps) |
| Ship | #2f6f7e, dashed (6 5) |
| Borders | #6f5f52 at 62 %, dash-dot (7 4 1.5 4) |
| Water labels | #3f5f7a / #2f5a78 |

Modes must stay distinguishable without colour, through dash, solid and dotted lines.

## Labels

Each feature class has one style (see `scripts/tripmap/style.py`):

- **Country:** spaced serif capitals.
- **Sea:** blue italic.
- **Range:** spaced italic capitals.
- **Desert:** spaced italic.
- **River:** blue italic.
- **Town:** small italic.
- **City or visit:** serif semibold, about 28 px.
- **Airport:** Source Sans capitals (PVG).
- **Flight tag:** white on air blue, on a rounded tab.

Readability rules:
- Over terrain, use a **soft radial wash** behind the text, cream for land and blue-grey for water. No hard boxes, and no crisp white outlines.
- Colour must not imply meaning it doesn't have; for example, no red text, because red means rail.
- Keep labels clear of lines, markers, badges, and the frame. In oblique views, move the label rather than the true position, since tall peaks may hide features.
- Labels must be separate movable text elements, never baked into a picture. In editable canvases, warn that dragging a child out of a label group can make it vanish.

## Markers and lines

- **Visit:** a dark disc of radius 10 with a cream ring, and its number in Source Sans.
- **Airport:** a cream ring with a dark stroke.
- **Home:** a dark house with a cream outline.
- **Reference town:** a small cream dot.
- **Route lines:** draw all glows first, then all lines, so no glow veils another leg. Each glow is a faint, blurred cream line under the route (9 px wide, 55 %), never a hard light outline.
- **Badges** (A, B…): beside the line they belong to, and off other lines.

## Page furniture

- Title, kicker, subtitle, legend, trip information (visits and legs with great-circle / route distances, totals, notes), and credits on one or two lines.
- Graticule ticks sit at the frame, with labels outside. A scale bar holds in one direction only, so caption it "E–W scale at 30°N (oblique view)". Include a north arrow.
- An inset or locator map's frame must match the main map's extent, with its labels clear of the frame.

## Video overlay (approved 6 Dec 2026)

- **Bottom bar:** 230 px, outside the camera, cream with a dark top rule and a soft shadow. It holds:
  - the visit kicker (spaced capitals) with the place (84 px serif) and hosts (italic);
  - the mode icon in a ring of the mode's colour, with mode and date, then route "A → B";
  - "This leg" and the running total ("Travelled in China"), in 64 px tabular figures, rounded to 10 km and marked ≈ when estimates are included.
- **Scale bar:** bottom right on a soft cream plate, fixed on screen, growing with the zoom. Use one round distance per zoom band, cross-faded between bands. The halves must be whole numbers, so use 50/100/200/250/500/1 000 km and never 125 or 25.
- **Transport icons:** a cream badge with a ring in the mode's colour, constant on-screen size. The plane is seen from above and turns with the heading; the train and car are side views, mirrored to face the direction of travel. All are original simple drawings.

## Bundled files

- `scripts/tripmap/style.py`: CSS classes, `'Map Serif'` faces, and font links.
- `references/style-tokens.md`: every token in one table.
