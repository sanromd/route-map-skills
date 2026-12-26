# Export recipes

## CMYK vector PDF (FOGRA39)

```
gs -o vector_cmyk.pdf -sDEVICE=pdfwrite -sColorConversionStrategy=CMYK -sProcessColorModel=DeviceCMYK \
   -sOutputICCProfile=ISOcoated_v2_eci.icc -dOverrideICC=true vector_rgb.pdf
```

1. Underlay: composite the painting, glows and inset at 300 dpi in Python. Convert with `PIL.ImageCms.profileToProfile(img, sRGB, ISOcoated_v2_eci.icc, renderingIntent=1, outputMode='CMYK', flags=ImageCms.Flags.BLACKPOINTCOMPENSATION)` and save as JPEG at quality 92.
2. Put the underlay under the vector page with pikepdf (a new page; underlay as `/Im0`, vector page as a Form XObject).
3. Set the MediaBox to trim plus 3 mm bleed, plus the TrimBox and BleedBox.

## Layered PDF (optional content)

For each layer:

1. Hide all other layers (CSS visibility) and print to PDF.
2. Turn each single-layer PDF page into a Form XObject in one target page.
3. Wrap the drawing in `/OC /oc_i BDC … EMC` and register `/OCProperties` with `/OCGs` and `/D << /Order [...] >>` (grouped: Map, Places, Route legs, Panel).

Draw halos first, each in its own leg's group. Place the base painting once as a DCT image.

## Layered SVG

- `fitz.open(layer.pdf)[0].get_svg_image(text_as_path=True)` for each layer.
- Strip the outer `<svg>` and wrap each in `<g inkscape:groupmode="layer" inkscape:label="…">`.
- Embed the painting as a base64 JPEG `<image>`.

## Tile pyramid for viewers

For each level `w` in (2 400, 4 800, 9 600, full):

1. Resize the painting to width `w`.
2. Cut 2 048 px tiles and save them as JPEG at quality 85.
3. The viewer loads the level that just exceeds the on-screen pixel width.

The vector overlay is the page's SVG and labels, scaled with CSS transform.
