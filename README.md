# Route map skills

Private backup of the skills that make watercolour route maps and map videos. The five `route-map-*` skills each contain the same copy of the `tripmap` package, because each skill must work alone.

These files are exact copies of the skills in Damian's claude.ai account on 2026-12-26. claude.ai stays the source that Claude Code syncs from.

| Skill | Use |
|---|---|
| `route-map-cartography` | Turn trip data (KML/CSV flight tracks, city names with dates, rail and car legs) into accurate map geometry and distances for route maps and videos. Use before drawing any trip route map. |
| `route-map-imaging` | Render, extend, and check the watercolour oblique-relief paintings behind route maps and videos (elevation data, renderer settings, resolution, joins, GPU). Use when a map needs a new or wider relief painting. |
| `route-map-styling` | House style for watercolour route maps, map pages, and video overlays: palette, typography and font licensing, label washes, markers, line styles by transport mode, number and date formats. Use whenever map text, labels, or overlays are designed or changed. |
| `route-map-visualisation` | Build and export route-map pages and static deliverables: layer-tagged HTML pages, 8K PNG, CMYK print PDFs (A3/A0), layered SVG/PDF, and zoomable viewers. Use when a route map must be laid out, exported, or made zoomable. |
| `route-map-video` | Plan, render, and review animated route-map clips (opening slides per destination, PowerPoint-ready 4K MP4) on watercolour maps: timeline, camera, bottom bar, scale bar, transport icons, encoding, and QA. Use for any route or travel map animation. |
| `illustrated-map-cartographer` | Review, critique, and guide edits to illustrated or artistic maps (watercolour, oblique relief, route maps): find errors, omissions, and inconsistencies, then propose specific fixes. |

## Update the backup

1. Copy the changed skill folder from `~/.claude/skills/synced/<id>/` to `skills/`.
2. Run `git diff` and read the changes.
3. Commit and push.

## Restore a skill

1. Make a zip file of the skill folder, for example `cd skills && zip -r route-map-cartography.zip route-map-cartography`.
2. Upload the zip file as a skill in claude.ai.
