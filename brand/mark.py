import cairosvg
GRAD = '<linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#3B82F6"/><stop offset="1" stop-color="#4F46E5"/></linearGradient>'
def glyph(fg="#fff", paper="#DBE5FF", wing="#C7D7FE", wing2="#A5B8FC", line="#4F46E5", slot="#1E3A8A", trail=True):
    t = f'<path d="M206 222 C 196 170, 236 140, 270 132" fill="none" stroke="{fg}" stroke-opacity=".8" stroke-width="13" stroke-linecap="round" stroke-dasharray="1 25"/>' if trail else ""
    return f'''{t}
<polygon points="430,58 250,128 314,158" fill="{fg}"/>
<polygon points="430,58 314,158 336,206" fill="{wing}"/>
<polygon points="314,158 336,206 306,174" fill="{wing2}"/>
<rect x="76" y="226" width="360" height="160" rx="42" fill="{fg}"/>
<rect x="150" y="252" width="212" height="14" rx="7" fill="{slot}" fill-opacity=".3"/>
<circle cx="384" cy="292" r="12" fill="#22C55E"/>
<rect x="148" y="338" width="216" height="118" rx="14" fill="{paper}" stroke="{line}" stroke-opacity=".28" stroke-width="6"/>
<rect x="180" y="372" width="150" height="12" rx="6" fill="{line}" fill-opacity=".38"/>
<rect x="180" y="404" width="108" height="12" rx="6" fill="{line}" fill-opacity=".38"/>'''
def app_icon(r=114):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><defs>{GRAD}</defs><rect width="512" height="512" rx="{r}" fill="url(#g)"/>{glyph()}</svg>'
if __name__ == "__main__":
    s = app_icon(); open("mark.svg","w").write(s)
    for px in (256, 32, 16):
        cairosvg.svg2png(bytestring=s.encode(), write_to=f"mark_{px}.png", output_width=px, output_height=px)
