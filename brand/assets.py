import io, cairosvg
from PIL import Image, ImageDraw, ImageFilter
from mark import GRAD, glyph, app_icon

def small_icon():
    # ≤32px: no trail/lines, chunkier shapes
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><defs>{GRAD}</defs>
<rect width="512" height="512" rx="104" fill="url(#g)"/>
<polygon points="452,40 236,124 316,162" fill="#fff"/><polygon points="452,40 316,162 342,226" fill="#C7D7FE"/>
<rect x="52" y="222" width="408" height="176" rx="44" fill="#fff"/>
<rect x="132" y="340" width="248" height="136" rx="16" fill="#DBE5FF" stroke="#4F46E5" stroke-opacity=".35" stroke-width="10"/>
</svg>'''

def png(svg, px):
    return Image.open(io.BytesIO(cairosvg.svg2png(bytestring=svg.encode(), output_width=px, output_height=px))).convert("RGBA")

def mac_icon(px=1024):
    """Big Sur grid: 824px squircle-ish body centred on 1024 with soft shadow."""
    body = png(app_icon(r=185), 824)
    canvas = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
    sh = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([100, 112, 924, 936], radius=185, fill=(15, 23, 42, 90))
    canvas.alpha_composite(sh.filter(ImageFilter.GaussianBlur(14)))
    canvas.alpha_composite(body, (100, 100))
    return canvas.resize((px, px), Image.LANCZOS)

def wordmark(dark=False, icon=True, h=160):
    ink = "#F8FAFC" if dark else "#0F172A"
    ic = f'<g transform="translate(0,0) scale({h/512})">{app_icon()[app_icon().index(">")+1:-6]}</g>' if icon else ""
    x = h * 1.22 if icon else 0
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{int(x + h*3.95)}" height="{h}" viewBox="0 0 {int(x + h*3.95)} {h}">
<defs>{GRAD}<linearGradient id="t" x1="0" x2="1"><stop offset="0" stop-color="#3B82F6"/><stop offset="1" stop-color="#6366F1"/></linearGradient></defs>
{ic}<text x="{x}" y="{h*0.70}" font-family="Inter Display" font-weight="700" font-size="{h*0.62}" letter-spacing="{-h*0.012}" fill="{ink}">Print<tspan fill="url(#t)">Relay</tspan></text></svg>'''

if __name__ == "__main__":
    open("icon.svg","w").write(app_icon()); open("icon-small.svg","w").write(small_icon())
    for d in (False, True):
        s = wordmark(dark=d); open(f"lockup-{'dark' if d else 'light'}.svg","w").write(s)
        cairosvg.svg2png(bytestring=s.encode(), write_to=f"lockup-{'dark' if d else 'light'}.png", output_height=320)
    mac_icon().save("mac-icon-1024.png")
    # tray: small mark + status ring
    for name, col in (("green",(34,197,94)),("red",(239,68,68)),("grey",(148,163,184))):
        im = png(small_icon(), 64); d = ImageDraw.Draw(im)
        d.ellipse([38,38,63,63], fill=(255,255,255,255)); d.ellipse([42,42,59,59], fill=col+(255,))
        im.save(f"tray-{name}.png")
    print("ok")
