#!/usr/bin/env python3
"""Put the board's page together: page.html, page.css, page.js and the pictures and fonts become night-shift/NightShift.html.

The result is one file that opens without a server. Change the files here, never the result."""
import base64
import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "night-shift/NightShift.html"
sys.path.insert(0, str(OUT.parent))
sys.dont_write_bytecode = True
import themes

FONTS = (("Inter", "400 700", "inter.woff2"), ("Inter Tight", "600 800", "inter-tight.woff2"))


def text(name):
    return (HERE / name).read_text(encoding="utf-8")


def data(name, kind):
    return f"data:{kind};base64," + base64.b64encode((HERE / name).read_bytes()).decode()


page = text("page.html")
for mark, value in (
        ("FONTS", "".join(f'@font-face{{font-family:"{n}";font-weight:{w};font-display:swap;src:url({data("fonts/" + f, "font/woff2")}) format("woff2")}}\n' for n, w, f in FONTS)),
        ("CSS", text("page.css")), ("LAYOUT", text("layout.json").strip()), ("PEOPLE", " ".join(themes.PEOPLE)),
        ("JS", text("page.js")), ("SKY", data("skyline.webp", "image/webp")), ("ICON", data("icon.png", "image/png"))):
    page = page.replace(f"@{mark}@", value)
# The page compares this with what the board says, and reloads itself when a newer page is there.
page = page.replace("@VERSION@", hashlib.sha256(page.encode()).hexdigest()[:12])
OUT.write_text(page, encoding="utf-8")
print(f"{OUT} ({len(page) // 1024} KB)")
