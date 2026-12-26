"""House style: label classes, fonts, colours. The serif face is aliased as 'Map Serif' so the typeface changes in one place.
Licensed faces (e.g. Michelangelus) are called with local() only: they render where installed and are never copied or shipped."""

SER = "'Map Serif', 'Cormorant Garamond', serif"


def font_faces(style):
    faces = []
    for fam in style.get('serif', []):
        if fam == 'Cormorant Garamond': continue
        nm = fam.replace(' ', '')
        faces.append(f"@font-face{{font-family:'Map Serif';font-style:normal;font-weight:400 600;src:local('{fam} Regular'),local('{nm}-Regular'),local('{fam}')}}")
        faces.append(f"@font-face{{font-family:'Map Serif';font-style:italic;font-weight:400 600;src:local('{fam} Italic'),local('{nm}-Italic')}}")
    return '\n'.join(faces) + '\n'


def font_links():
    return ('<link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,500;0,600;1,500;1,600'
            '&amp;family=Source+Sans+3:wght@400;600&amp;display=swap" rel="stylesheet">')


CSS = f"""body{{margin:0}}
.map div{{position: absolute; white-space: nowrap}}
.lb-cty{{font: 600 25px/1 {SER}; letter-spacing: 0.32em; color: #5e4c3e; background: radial-gradient(closest-side, rgba(250, 245, 234, 0.6) 40%, rgba(250, 245, 234, 0) 100%); padding: 6px 16px}}
.lb-sea{{font: italic 500 30px/1 {SER}; letter-spacing: 0.12em; color: #3f5f7a; background: radial-gradient(closest-side, rgba(200, 216, 225, 0.7) 45%, rgba(200, 216, 225, 0) 100%); padding: 6px 16px}}
.lb-range{{font: italic 600 23px/1 {SER}; letter-spacing: 0.3em; text-transform: uppercase; color: #3f2e22; background: radial-gradient(closest-side, rgba(250, 245, 234, 0.72) 40%, rgba(250, 245, 234, 0) 100%); padding: 6px 16px}}
.lb-dsrt{{font: italic 500 22px/1 {SER}; letter-spacing: 0.3em; color: #6a4e30; padding: 6px 16px}}
.lb-river{{font: italic 600 23px/1 {SER}; letter-spacing: 0.06em; color: #2f5a78; background: radial-gradient(closest-side, rgba(200, 216, 225, 0.7) 45%, rgba(200, 216, 225, 0) 100%); padding: 5px 14px}}
.lb-town{{font: italic 500 24px/1 {SER}; color: #3a2f27; background: radial-gradient(closest-side, rgba(250, 245, 234, 0.75) 45%, rgba(250, 245, 234, 0) 100%); padding: 4px 12px}}
.lb-city{{font: 600 28px/1 {SER}; color: #231b15; background: radial-gradient(closest-side, rgba(250, 245, 234, 0.9) 50%, rgba(250, 245, 234, 0) 100%); padding: 6px 14px}}
.lb-ap{{font: 600 20px/1 'Source Sans 3', sans-serif; letter-spacing: 0.06em; color: #2f2a26; background: radial-gradient(closest-side, rgba(250, 245, 234, 0.85) 50%, rgba(250, 245, 234, 0) 100%); padding: 4px 10px}}
.lb-home{{font: 600 30px/1 {SER}; color: #231b15; background: radial-gradient(closest-side, rgba(250, 245, 234, 0.92) 50%, rgba(250, 245, 234, 0) 100%); padding: 6px 14px}}
.lb-flt{{font: 600 21px/1 'Source Sans 3', sans-serif; color: #fffaf0; background: #3c5a86; border-radius: 4px; padding: 4px 9px}}
"""
