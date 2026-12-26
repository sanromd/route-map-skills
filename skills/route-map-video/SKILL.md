---
name: "route-map-video"
description: "Plan, render, and review animated route-map clips (opening slides per destination, PowerPoint-ready 4K MP4) on watercolour maps: timeline, camera, bottom bar, scale bar, transport icons, encoding, and QA. Use for any route or travel map animation."
---

# Route-map video: opening-slide clips

This is the end-to-end order for a new trip; the other skills supply each step.

1. Geometry and distances (**route-map-cartography**).
2. Painting (**route-map-imaging**).
3. Page (**route-map-visualisation**, styled by **route-map-styling**).
4. Clips (this skill).
5. Review with **illustrated-map-cartographer**.

Run the heavy steps on the user's machine with `tripmap`. There, frame capture is parallel (`--workers`), NVENC is used if present, and licensed fonts are installed. In a cloud session use `scripts/tripmap/` the same way: `video.py` plus `assets/anim.js`.

## What the user approved (design rules)

These come from the user's review rounds, 4–7 Dec 2026.

- **Output and length:**
  - One clip per destination, in trip order, plus one for the return home if asked.
  - 4K (3 840 × 2 160), 30 fps, H.264 High, yuv420p, faststart: plays in PowerPoint.
  - Under 20 s, typically 11–17 s, ending on a 2.2 s still.
  - File names `<slug>-opening-<n>-<Place>-4K.mp4`. If a set is re-rendered, say whether the timings changed, because decks may already use the old files.
- **Earlier legs stay visible, dimmed:** 62 % on the China map, 50 % on the panorama. The new leg draws along its real path, revealed by a mask so the dash patterns stay intact. Its badge or flight tag fades in on arrival, and the destination pin pops in.
- **One continuous scene:** no pause at the start and none before the zoom.
  - Travel starts at 0.3 s at near-constant speed, with short ramps (a trapezoid velocity profile, 14 % ramps).
  - The camera never stops between travel and zoom.
- **Camera, glide:** hold a wide view, start gliding in at about 60 % of the journey, and settle 1 s after arrival. Zoom about 2.8× on regional maps, scaled geometrically (zooming towards a fixed point).
  - **Fill the frame:** the wide view is at least the map's width. The fade inset is measured from the painting, so no paper or deckled edge shows.
  - Frame the wide view on the drawn leg and its ends, not on the whole trip.
- **Camera, track** (long flights, a single map that fills the page):
  - Start close on the origin (about 4.3×, origin about a third in from the side the flight leaves towards).
  - Widen to the frame-filling limit (about 2×) while following the plane with a 3.5 % lead. Zoom out over the first 22 % of the flight and in over the last 30 %.
  - Close in on the destination.
  - Smooth the view rectangle (centre and width) with a 0.45 s Gaussian, and clamp it to the usable area before and after smoothing.
  - A panorama cannot show the whole route while filling the frame, so the camera pans. Tell the user.
- **No side panel in videos:** the panel doesn't update, so title, legend, trip information and credits are hidden.
- **Bottom bar overlay, outside the camera:** destination and hosts; mode icon, mode, date, route; "This leg" counting up as the line draws; and a running total ("Travelled in China", starting at zero on arrival, route distances, flights to and from home excluded).
- **Scale bar:** fixed at the bottom right, scaling with the zoom, on a soft plate. Use one distance per zoom band, cross-faded between bands. Mention any moment where it switches maps (e.g. to an inset scale).
- **Transport icons:** a plane, train or car riding the tip of the line, at constant screen size. The plane turns with the heading; the train and car face the direction of travel. The icon fades after arrival.
- **Video-only map changes are allowed when needed:** for example, painting extended west, markers or short flights added to the main map, an inset card removed. Always list them for the user and leave the static maps unchanged.

## Clip definition (trip.yaml)

```yaml
clips:
  - id: 2-shenzhen
    map: china
    draw: [{leg: B, T: 12.0}]                       # seconds of travel per leg; legs run in order with 0.2 s gaps
    camera: {mode: glide, scale: 2.8, focus: [0.45, 0.58], fill: true}
  - id: 1-nantong
    map: home
    draw: [{leg: qr1109, T: 2.5}, {leg: qr872, T: 8.0}, {leg: a, T: 2.4}]
    camera: {mode: track, follow: qr872, start: {at: home, fx: 0.36, fy: 0.5, s: 4.3},
             end: {at: nantong, fx: 0.6, fy: 0.45, s: 3.4}, s_mid: 1.5}
  - id: locked-2                                     # reproduce an approved clip exactly
    page: path/to/page.html
    raw: {...}                                       # the anim.js CFG it was rendered with
```

The following are auto-filled: earlier legs, pins, caption ("Visit k of n · dates / place / hosts"), bar lines, km, scale distances, and duration. Per-leg options are `reverse: true` (e.g. a return drive) and `only: [i]` (draw one of a leg's paths). Timeline-editor edits override any field and are saved to `<trip>.edits.json`.

## Review workflow (the user's standing rules)

1. **Style check first.** Render stills (`tripmap video --preview`) or two test clips, send them, and wait. Make no changes without approval.
2. **Lock approved clips.** Keep their MP4s, and confirm the code still reproduces their stills pixel for pixel (`raw` clips) before rendering others.
3. **Check before sending:**
   - Run `tripmap qa --smooth` (zoom step ≤ about 2 % per frame, no spikes) and the edge scan. Paper-coloured pixels at frame edges are either fade (fix) or label washes (look before acting).
   - Crop corners and the scale-bar area at full size, at start, mid-glide, and end.
4. **Send as a review set.** Name what departs from the user's wording, what was video-only, and what could not be checked (e.g. "I haven't watched it play"; "Windows/NVENC untested here").

## Rendering notes

- `setFrame(t)` is a pure function of time, so a cold frame equals the same frame reached in sequence. Workers can split the frame range, at about one worker per two cores.
- Pages load fonts, then wait 800 ms before the first frame. Use `--allow-file-access-from-files`.
- Encoders: `h264_nvenc` (`-preset p7 -tune hq -rc vbr -cq 19`) if a test encode works; otherwise `libx264` (`-preset veryfast -crf 16`, using the conda-forge GPL ffmpeg); otherwise `libopenh264`.
- A 4K clip is roughly 9–28 MB.

## Bundled files

- `scripts/tripmap/video.py`: timeline builder, renderer, encoders, measured edges.
- `scripts/tripmap/pipeline.py`: clip set-up, extension and edges, overrides.
- `scripts/tripmap/qa.py`: edge scan and camera smoothness.
- `assets/anim.js`: the timeline driver.
- `references/anim-cfg.md`: every CFG field.
