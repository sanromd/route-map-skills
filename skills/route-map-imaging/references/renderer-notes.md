# Renderer notes (relief.py)

- **Grid.** `W0 = (L1 − L0) · cos 30° · N`, `H0 = (T1 − B0) · N`. Coarse fields sit on a grid of `Nc` (154) px per degree.
- **Lift surface.** The elevation is smoothed by `lift_km` and clipped to at least 5 m on land. Screen y = `row · tilt − Hl · VERT + TOP`, with `VERT = N / 1000 · 0.32 · vx / 35.5` and `TOP = HMAX · VERT + 10 S`, where `HMAX = max(3 600, max lift)`.
- **Colour surface.** The elevation is smoothed by `smooth_km`. The hypsometric ramp runs 0 m (196, 212, 170) → 150 → 400 → 800 → 1 300 → 2 000 → 3 000 → 4 200 → 5 200 → 6 500 m (242, 240, 238). It is mixed 55/45 with 320 m bands, with band edges darkened by 10 %.
- **Dry lands.** A sand ramp (228, 212, 172) → (184, 154, 120), at weight 0.8, faded above 2 000–3 200 m.
- **Shading.** The light comes from (−0.6, −0.55, 0.58). `ZF` is calibrated to a shade standard deviation of 0.225 on 300–1 000 m terrain. Colour × (0.62 + 0.48 · shade).
- **Sea.** A coast wash (blur 22 S) plus seabed tint up to 30 % darker over deep water (ETOPO depth), with fine noise.
- **Water.** Rivers are drawn 5 S (major) or 3 S (minor) wide, blurred 1.5 S, in colour (120, 160, 190) at weight 0.85. Lakes come from Natural Earth (scale rank ≤ 5, or named ≤ 7).
- **Oblique pass.** Each source row paints a vertical run down to the next row's screen y (capped at 60 S). The skirt (south face) is shaded down to `ybot`.
- **Screen finish.** Edge darkening (Sobel), a blur of 0.8 S, fine noise, paper grain at 6 S, and the deckled fade, `alpha = clip((dist + 14 S · wobble) / (38 S))`, to paper (248, 244, 236), with a 10 % darker rim. The top edge follows the terrain silhouette.
- **Noise.** It is block-seeded at 1 024 px, so strips join seamlessly. The seeds come from `seed`, so equal settings give identical paintings.
