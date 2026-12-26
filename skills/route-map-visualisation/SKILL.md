---
name: "route-map-visualisation"
description: "Build and export route-map pages and static deliverables: layer-tagged HTML pages, 8K PNG, CMYK print PDFs (A3/A0), layered SVG/PDF, and zoomable viewers. Use when a route map must be laid out, exported, or made zoomable."
---

# Route-map visualisation: pages and static outputs

## The page is the master

Every output starts from one layer-tagged HTML page: the painting as an `<img>`, an SVG overlay in painting units (borders, routes, markers, furniture), HTML labels, and a panel. Every element carries `data-layer`.

| Layer | Contents |
|---|---|
| `paper` | the page root |
| `base-map` | the painting |
| `borders` | land borders in the chosen worldview |
| `towns` | reference towns and their labels |
| `geo-labels` | seas, ranges, rivers, countries |
| `furniture` | graticule ticks, scale bar, north arrow |
| `inset` | locator or close-up map |
| `city-<id>` | one per place: marker plus label |
| `leg-<id>` | one per leg: line group, halo group (`data-part="halo"`), badge, flight tag |
| `title`, `legend`, `trip-info`, `credits` | the panel |

Videos depend on this contract, through `anim.js`: hide a layer, dim done legs, reveal a leg with a mask, pop in a pin. Keep it when changing pages.

Build with `tripmap page trip.yaml`, or `scripts/tripmap/page.py`. Lay out the 16:9 screen page at 3 840 × 2 160 CSS px, with the map 3 640 px wide at (100, 64) and the panel below it.

## Exports

- **8K PNG:** screenshot the page at device scale 2 (7 680 × 4 320) with `tripmap export --png`. A copy in Michelangelus needs the font installed where it renders.
- **RGB PDF:** Chrome print with `tripmap export --pdf`; text stays vector.
- **CMYK print PDF (A3/A0):** FOGRA39 (ISO Coated v2), 3 mm bleed, with trim and bleed boxes, relative colorimetric with black-point compensation. The approved recipe:
  - One 300 dpi CMYK JPEG underlay: painting, glows and inset composited in Python, converted with LittleCMS.
  - Under a fully vector layer: Chrome PDF of the page with the images hidden, converted to CMYK with Ghostscript.
  - Leave no transparency in the vector layer; Ghostscript 10.02 drops Chrome's soft masks.
  - Check at 1 200 dpi.
- **Layered PDF:**
  - Print each layer alone in Chrome.
  - Merge them with pikepdf, each layer a Form XObject in its own optional-content group. Route halos paint in an under-pass with their leg's group.
  - Place the painting as the untouched full-resolution JPEG (DCT image), not a Chrome-resampled copy.
- **Layered SVG:**
  - Use MuPDF (`pymupdf.get_svg_image(text_as_path=True)`) per layer, wrapped as Inkscape/Illustrator layers.
  - Text becomes outlines, so letter shapes are exact and no font is shipped, but the text isn't editable.
  - Don't use poppler's SVG writer: it turns soft label washes black.
- **Zoomable viewer:**
  - A tile pyramid of the painting (about 2 400 px base, then ×2 levels in 2 048 px tiles), with vector text and lines over it.
  - Pan and zoom by wheel, drag, pinch, double-click, and +/−/Fit.
  - Optional layer panel (group checkboxes, Show all, Hide all legs) and view toggles (`?view=cn`).
  - Fonts via `local()` only.

## Layout checks (cartographer's list, short form)

- Title, date, legend, scale, north, and credits are present, and the legend sample matches the line drawn.
- In oblique views, the scale holds in one direction only (caption it). Ticks sit at the frame, with labels outside.
- Map text agrees with the panel; totals add up; dates agree everywhere.
- Nothing in print is below about 9 pt, and contrast is checked on the real background.
- No overlaps: run `tripmap qa --labels`, which lists label/label and label/marker collisions.
- The panel fits inside the trim, and the notes are not cut off.

## Publishing

Artifacts start private. Publish viewers as artifacts. Never upload licensed font files, the user's raw tracks, or downloaded datasets. When republishing, read the live version first and keep the user's hand edits.

## Bundled files

- `scripts/tripmap/page.py`: page builder.
- `scripts/tripmap/qa.py`: label collisions and distance table.
- `scripts/tripmap/style.py`: label classes.
- `references/export-recipes.md`: commands for CMYK, layered PDF/SVG, and tiles.
