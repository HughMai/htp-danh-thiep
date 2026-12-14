"""HTP Door — danh thiếp NFC.

One source of truth (PEOPLE below) -> everything else:
  docs/<slug>/index.html   the page an NFC tap / QR scan opens
  docs/<slug>.vcf          "Lưu danh bạ" contact file (photo = HTP door mark)
  docs/index.html          team page
  print/<slug>.pdf         card for the print shop: 2 pages (front, back), 94x58mm = 90x54 + 2mm bleed

Run:  PYTHONIOENCODING=utf-8 python build.py
Edit a person -> run again -> commit + push (GitHub Pages redeploys). The chip/QR never changes:
it holds BASE/<slug>/, so cards already handed out keep working.
"""
import base64
import html
import io
import shutil
import subprocess
import tempfile
from pathlib import Path

import segno
import numpy as np
from PIL import Image, ImageChops, ImageOps

HERE = Path(__file__).resolve().parent
SITE = HERE / "docs"          # GitHub Pages serves main:/docs
PRINT = HERE / "print"
WEB = HERE / "art" / "web"     # shipped rasters, cached so their embedded provenance survives rebuilds
PRINT_ART = HERE / "art" / "print"   # untinted line drawings for the A4 NFC sticker sheet
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

BASE = "https://hughmai.github.io/htp-danh-thiep"   # GitHub Pages. Chip + QR hold BASE/<slug>/ — never change once printed.

COMPANY = "Hưng Thành Phát Door"
ADDRESS = "235-237 Võ Văn Kiệt (281 cũ), P. Bình Thủy, TP. Cần Thơ"
WEBSITE = "https://hungthanhphat.vn"
DIRECTIONS = "https://maps.google.com/?cid=12813694263297788443"
REVIEW = "https://www.google.com/maps/place//data=!4m3!3m2!1s0x31a08946f6a96a07:0xb1d3630ae8534a1b!12e1"
PRODUCTS = "Cửa cuốn · Cửa kéo · Cửa nhôm kính"

PEOPLE = [
    # part / dims: the 3D drawing on the page (art/raw/<slug>.png + <slug>-line.png, Nano Banana); dims are illustrative.
    dict(slug="trung", name="Mai Văn Trung", title="Giám đốc",
         phone="0963021639", zalo="0913574077", facebook=None,
         contact="Mai Văn Trung (HTP Door)", part="Nhà phố · cửa cuốn, nhôm kính", dims=("4.000", "7.200")),
    dict(slug="hieu", name="Mai Trung Hiếu", title="Quản lý kinh doanh",
         phone="0974387181", zalo="0974387181", facebook=None,
         contact="Mai Trung Hiếu (HTP Door)", part="Bộ mẫu cửa", dims=("5.400", "2.700")),
    dict(slug="hai", name="Hải", title="Kỹ thuật viên cửa cuốn, cửa kéo",
         phone="0913080060", zalo="0913080060", facebook=None,
         contact="Hải (Cửa cuốn HTP)", part="Cửa cuốn · cửa kéo", dims=("6.000", "3.000")),
    dict(slug="duong", name="Dương", title="Kỹ thuật viên nhôm kính",
         phone="0973695058", zalo="0973695058",
         facebook="https://www.facebook.com/sua.cua.cuon.keo",
         contact="Dương (Nhôm kính HTP)", part="Cửa nhôm kính", dims=("3.200", "2.700")),
]


def show(num):          # 0963021639 -> 0963 021 639
    return f"{num[:4]} {num[4:7]} {num[7:]}"


def card_url(p):      # what goes on the NFC chip and in the QR
    return f"{BASE}/{p['slug']}/"


def intl(num):          # 0963021639 -> +84963021639
    return "+84" + num[1:]


esc = html.escape

# ---------------------------------------------------------------- images
def make_images():
    logo = Image.open(HERE / "logo-src.png").convert("RGB")
    WEB.mkdir(parents=True, exist_ok=True)
    w = 720
    if not (WEB / "logo.png").exists():
        logo.resize((w, round(logo.height * w / logo.width)), Image.LANCZOS).save(WEB / "logo.png", optimize=True)
    if not (WEB / "mark.png").exists():   # title-block cell: door icon + HTP DOOR; the name is set as text beside it
        tb = logo.copy()
        tb.paste("white", (457, 470, logo.width, logo.height))   # name + tagline bands, right of the icon (measured on logo-src)
        tb.resize((229, 104), Image.LANCZOS).save(WEB / "mark.png", optimize=True)
    # square mark = the door icon on the left of the logo, padded white
    mark = logo.crop((0, 0, 450, logo.height))
    side = max(mark.size) + 120
    sq = Image.new("RGB", (side, side), "white")
    sq.paste(mark, ((side - mark.width) // 2, (side - mark.height) // 2))
    if not (WEB / "icon.png").exists():
        sq.resize((256, 256), Image.LANCZOS).save(WEB / "icon.png", optimize=True)
    buf = io.BytesIO()
    sq.resize((240, 240), Image.LANCZOS).save(buf, "JPEG", quality=82)
    return base64.b64encode(buf.getvalue()).decode()


PAPER = (251, 252, 253)              # --paper; baked in so the pages need no blend modes


def make_art():
    """art/raw/<slug>.png + <slug>-line.png -> art/web/<slug>{,-line}.webp, cropped tight to the door
    (so the page's dimension lines hug it) and tinted to the paper colour. Sets p["art"] = (w, h)."""
    for p in PEOPLE:
        raw = [HERE / "art" / "raw" / f"{p['slug']}{x}.png" for x in ("", "-line")]
        out = [WEB / f"{p['slug']}{x}.webp" for x in ("", "-line")] + [PRINT_ART / f"{p['slug']}-line.png"]
        if not all(o.exists() and o.stat().st_mtime >= max(r.stat().st_mtime for r in raw) for o in out):
            render, line = (flat(r) for r in raw)
            # Gemini redraws the line version on the same framing (checked by overlay), so one crop fits both
            box = tight_box(render)
            render, line = render.crop(box), line.resize(render.size, Image.LANCZOS).crop(box)
            render = feather(render, round(.03 * max(render.size)))
            scale = 900 / max(render.size)
            size = (round(render.width * scale), round(render.height * scale))
            tint = Image.new("RGB", size, PAPER)
            for im, o in zip((render, line), out):
                ImageChops.multiply(im.resize(size, Image.LANCZOS), tint).save(o, quality=82, method=6)
            PRINT_ART.mkdir(parents=True, exist_ok=True)   # print copy stays pure white: a paper tint prints as a grey box
            line.resize(size, Image.LANCZOS).save(out[2], optimize=True)
        p["art"] = Image.open(out[0]).size
        p["geo"] = geometry(out[1])


def feather(im, ramp):                # fade the crop's edges to white: a floor shadow cut by the crop never shows a hard box
    xs = np.minimum(np.arange(im.width), np.arange(im.width)[::-1]) / ramp
    ys = np.minimum(np.arange(im.height), np.arange(im.height)[::-1]) / ramp
    mask = Image.fromarray((np.clip(np.minimum.outer(ys, xs), 0, 1) * 255).astype("uint8"))
    return Image.composite(im, Image.new("RGB", im.size, "white"), mask)


def geometry(line_path):
    """Door extents and a callout anchor, as fractions of the frame, from the line drawing (ink only, no shadow)."""
    ink = np.asarray(Image.open(line_path).convert("L")) < 200
    h, w = ink.shape
    ys, xs = np.nonzero(ink)
    l, r, t, b = xs.min() / w, (xs.max() + 1) / w, ys.min() / h, (ys.max() + 1) / h
    ax = l + .12 * (r - l)
    ay = np.argmax(ink[:, int(ax * w)]) / h        # first ink from the top in that column: a point on the door's outline
    return dict(l=l, t=t, r=r, b=b, ax=ax, ay=ay)


def flat(path):                       # RGBA/RGB file -> RGB on white
    im = Image.open(path).convert("RGBA")
    return Image.alpha_composite(Image.new("RGBA", im.size, "white"), im).convert("RGB")


def tight_box(im, pad=.03):           # bbox of the non-white subject, padded
    l, t, r, b = ImageOps.invert(im).convert("L").point(lambda v: 255 if v > 10 else 0).getbbox()
    d = round(pad * max(im.size))
    return max(l - d, 0), max(t - d, 0), min(r + d, im.width), min(b + d, im.height)


# ---------------------------------------------------------------- vCard 3.0
def vtext(s):
    return s.replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\n", "\\n")


def fold(line):
    """RFC 2425 folding: <=75 octets per line, never split a UTF-8 character."""
    out, cur, size = [], "", 0
    for ch in line:
        n = len(ch.encode())
        limit = 75 if not out else 74          # continuation lines start with a space
        if size + n > limit:
            out.append(cur)
            cur, size = "", 0
        cur += ch
        size += n
    out.append(cur)
    return "\r\n ".join(out)


def vcard(p, photo_b64):
    lines = [
        "BEGIN:VCARD", "VERSION:3.0",
        f"N:;{vtext(p['contact'])};;;",
        f"FN:{vtext(p['contact'])}",
        f"ORG:{vtext(COMPANY)}",
        f"TITLE:{vtext(p['title'])}",
        f"TEL;TYPE=CELL,VOICE,pref:{intl(p['phone'])}",
    ]
    if p["zalo"] != p["phone"]:
        lines.append(f"TEL;TYPE=WORK,VOICE:{intl(p['zalo'])}")
    # Kept short on purpose: no address / website / note. Each extra field (the address adds a
    # map) pushes iPhone's "Tạo liên hệ mới" button below the fold, and people tap ✓ instead,
    # which only closes the preview. Address, website, Facebook are on the page.
    lines += [
        f"PHOTO;ENCODING=b;TYPE=JPEG:{photo_b64}",
        "END:VCARD",
    ]
    return "\r\n".join(fold(l) for l in lines) + "\r\n"


# ---------------------------------------------------------------- web page
ICONS = {
    "save": '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M19 8v6M22 11h-6"/>',
    "call": '<path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1.9.4 1.8.7 2.7a2 2 0 0 1-.5 2.1L8 9.8a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 2.7.7a2 2 0 0 1 1.7 2z"/>',
    "chat": '<path d="M21 11.5a8.4 8.4 0 0 1-9 8.4 8.4 8.4 0 0 1-3.8-.9L3 21l1.9-5.2A8.4 8.4 0 0 1 12 3a8.4 8.4 0 0 1 9 8.5z"/>',
    "fb": '<path d="M18 2h-3a5 5 0 0 0-5 5v3H7v4h3v8h4v-8h3l1-4h-4V7a1 1 0 0 1 1-1h3z"/>',
    "pin": '<path d="M21 10c0 7-9 13-9 13S3 17 3 10a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/>',
    "star": '<path d="m12 2 3.1 6.3 6.9 1-5 4.9 1.2 6.8L12 17.8 5.8 21l1.2-6.8-5-4.9 6.9-1z"/>',
    "web": '<circle cx="12" cy="12" r="10"/><path d="M2 12h20M12 2a15 15 0 0 1 0 20 15 15 0 0 1 0-20z"/>',
}


def icon(name):
    return (f'<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" '
            f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</svg>')


def font_faces(root):
    faces = []
    for fam, file, weights in (("Barlow", "barlow", (400, 500, 600)), ("Barlow C", "barlow-condensed", (600, 700, 800))):
        for w in weights:
            faces.append(f"""@font-face {{ font-family: "{fam}"; font-weight: {w}; font-display: swap;
  src: url("{root}fonts/{file}-{w}-latin.woff2") format("woff2"); unicode-range: {LATIN}; }}
@font-face {{ font-family: "{fam}"; font-weight: {w}; font-display: swap;
  src: url("{root}fonts/{file}-{w}-vietnamese.woff2") format("woff2"); unicode-range: {VIET}; }}""")
    return "\n".join(faces)


LATIN = ("U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, "
         "U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD")
VIET = ("U+0102-0103, U+0110-0111, U+0128-0129, U+0168-0169, U+01A0-01A1, U+01AF-01B0, U+0300-0301, "
        "U+0303-0304, U+0308-0309, U+0323, U+0329, U+1EA0-1EF9, U+20AB")

# Direction: the card is an HTP shop drawing (bản vẽ) — drawing field on top, title block (khung tên) below.
PAGE_CSS = """
:root { color-scheme: light; --paper: #FBFCFD; --grid: #E6ECF2; --grid2: #D2DCE6; --ink: #12325A;
  --ink2: #48627F; --red: #C8102E; --red-d: #9E0C24; --wash: #EDF2F7; --ease: cubic-bezier(.16, 1, .3, 1); --plot: cubic-bezier(.45, 0, .25, 1); }
* { box-sizing: border-box; margin: 0; }
html { -webkit-text-size-adjust: 100%; background: var(--paper); }
body { min-height: 100vh; color: var(--ink); font: 400 17px/1.45 "Barlow", system-ui, sans-serif;
  font-variant-numeric: tabular-nums; background-color: var(--paper);
  background-image: linear-gradient(var(--grid2) 1px, transparent 1px), linear-gradient(90deg, var(--grid2) 1px, transparent 1px),
    linear-gradient(var(--grid) 1px, transparent 1px), linear-gradient(90deg, var(--grid) 1px, transparent 1px);
  background-size: 60px 60px, 60px 60px, 12px 12px, 12px 12px; }
::selection { background: var(--ink); color: var(--paper); }
a { color: inherit; text-decoration: none; -webkit-tap-highlight-color: transparent; }
a:focus-visible { outline: 3px solid var(--red); outline-offset: -3px; }
svg { width: 22px; height: 22px; flex: none; fill: none; stroke: currentColor; stroke-width: 1.75;
  stroke-linecap: round; stroke-linejoin: round; }

.sheet { max-width: 480px; margin: 0 auto; padding: 18px 16px 24px; }
.paper { position: relative; border: 2px solid var(--ink); background: var(--paper); }
.paper::before { content: ""; position: absolute; inset: -8px; border: 1px solid var(--ink2); pointer-events: none; }
.paper::after { content: ""; position: absolute; left: 0; right: 0; top: -8px; bottom: -8px; pointer-events: none;
  background: repeating-linear-gradient(90deg, var(--ink2) 0 1px, transparent 1px 25%) top / 100% 7px no-repeat,
    repeating-linear-gradient(90deg, var(--ink2) 0 1px, transparent 1px 25%) bottom / 100% 7px no-repeat; }

.field { position: relative; height: clamp(300px, 44svh, 400px); border-bottom: 2px solid var(--ink); overflow: hidden; }
.stage { position: absolute; inset: 48px 56px 50px 22px; margin: 0; container-type: size; display: grid; place-items: center; }
.frame { position: relative; aspect-ratio: var(--ar); width: min(100cqw, 100cqh * var(--ar));
  animation: float 7s ease-in-out 2.4s infinite; }
.art { position: absolute; inset: 0; }
.art img { position: absolute; inset: 0; width: 100%; height: 100%; }
.render { animation: reveal 1.8s var(--plot) .5s both; }
.scan { position: absolute; inset: 0; border-right: 2px solid var(--ink); opacity: 0; animation: scan 1.8s var(--plot) .5s both; }
.art::after { content: ""; position: absolute; inset: 0; pointer-events: none; mix-blend-mode: soft-light;
  background: linear-gradient(105deg, transparent 42%, rgba(255,255,255,.9) 50%, transparent 58%) 160% 0 / 260% 100% no-repeat;
  animation: sweep 7s ease-in-out 2.6s infinite; }
@keyframes reveal { from { clip-path: inset(0 100% 0 0); } to { clip-path: inset(0 0 0 0); } }
@keyframes scan { from { transform: translateX(-100%); opacity: 1; } 90% { opacity: 1; } to { transform: none; opacity: 0; } }
@keyframes float { 50% { transform: translateY(-5px); } }
@keyframes sweep { 0%, 35% { background-position: 160% 0; } 70%, 100% { background-position: -60% 0; } }

.dim { position: absolute; color: var(--ink); font: 600 15px/1 "Barlow C", sans-serif; letter-spacing: .04em; }
.dim::before { content: ""; position: absolute; animation: drawline .9s var(--ease) .15s both; }
.dim span { position: absolute; background: var(--paper); padding: 2px 6px; }
/* extension lines start 4px off the door's own edges (--l --t --r --b, measured from its line drawing);
   the dimension line crosses them 18px out, ends marked with oblique ticks */
.dim::after { content: ""; position: absolute; --tick: linear-gradient(135deg, transparent 44%, var(--ink) 44% 56%, transparent 56%); }
.dim-w { left: var(--l); right: calc(100% - var(--r)); top: calc(var(--b) + 4px); height: 24px; border-inline: 1px solid var(--ink); }
.dim-w::before { left: 0; right: 0; top: 18px; border-top: 1px solid var(--ink); }
.dim-w::after { left: -6px; right: -6px; top: 13px; height: 11px; background: var(--tick) left / 11px 11px no-repeat, var(--tick) right / 11px 11px no-repeat; }
.dim-w span { left: 50%; top: 18px; transform: translate(-50%, -50%); }
.dim-h { top: var(--t); bottom: calc(100% - var(--b)); left: calc(var(--r) + 4px); width: 24px; border-block: 1px solid var(--ink); }
.dim-h::before { top: 0; bottom: 0; left: 18px; border-left: 1px solid var(--ink); }
.dim-h::after { top: -6px; bottom: -6px; left: 13px; width: 11px; background: var(--tick) top / 11px 11px no-repeat, var(--tick) bottom / 11px 11px no-repeat; }
.dim-h span { left: 18px; top: 50%; transform: translate(-50%, -50%) rotate(-90deg); white-space: nowrap; }
@keyframes drawline { from { transform: scale(0); } to { transform: none; } }
/* callout: label up-left of a point on the door's outline (--ax --ay), leader ends in a dot on the door */
.callout { position: absolute; z-index: 1; left: calc(var(--ax) - 14px); bottom: calc(100% - var(--ay) + 26px); white-space: nowrap;
  font: 700 15px/1 "Barlow C", sans-serif; letter-spacing: .06em; text-transform: uppercase; padding-bottom: 4px;
  border-bottom: 1px solid var(--ink); }
.callout::after { content: ""; position: absolute; left: 0; top: 100%; width: 30px; border-top: 1px solid var(--ink);
  transform-origin: 0 0; transform: rotate(62deg); }
.callout::before { content: ""; position: absolute; left: 14px; top: calc(100% + 26px); width: 6px; height: 6px;
  border-radius: 50%; background: var(--ink); transform: translate(-50%, -50%); }
.note { position: absolute; right: 12px; bottom: 10px; padding: 3px 7px; border: 1px solid var(--ink2); color: var(--ink2);
  font: 600 13px/1 "Barlow C", sans-serif; letter-spacing: .08em; text-transform: uppercase; }

.co { display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 6px 12px;
  border-bottom: 1px solid var(--ink); font: 700 17px/1.1 "Barlow C", sans-serif; letter-spacing: .06em; text-transform: uppercase; }
.co img { width: 114px; height: 52px; mix-blend-mode: multiply; }
.nm { padding: 14px 12px 0; font: 800 clamp(38px, 11.5vw, 52px)/.95 "Barlow C", sans-serif; text-transform: uppercase;
  letter-spacing: .005em; text-wrap: balance; }
.ro { padding: 6px 12px 14px; font: 500 17px/1.3 "Barlow", sans-serif; color: var(--ink2); border-bottom: 1px solid var(--ink); }
.save { display: flex; align-items: center; justify-content: center; gap: 10px; min-height: 66px; padding: 10px 12px;
  background: var(--red); color: #fff; border-bottom: 1px solid var(--ink);
  font: 700 23px/1 "Barlow C", sans-serif; letter-spacing: .05em; text-transform: uppercase; transition: background .2s; }
.save:hover { background: var(--red-d); }
.save:active { transform: translateY(1px); }
.hint { padding: 10px 12px; background: var(--wash); border-bottom: 1px solid var(--ink); font: 500 15px/1.4 "Barlow", sans-serif; }
.hint[hidden] { display: none; }
.row { display: flex; justify-content: space-between; align-items: center; gap: 12px; min-height: 64px; padding: 8px 12px;
  border-bottom: 1px solid var(--ink); transition: background .2s; }
.row .k { display: flex; align-items: center; gap: 10px; color: var(--ink2); font: 600 17px/1 "Barlow C", sans-serif;
  letter-spacing: .06em; text-transform: uppercase; }
.row .v { font: 700 28px/1 "Barlow C", sans-serif; letter-spacing: .02em; text-align: right; overflow-wrap: anywhere; }
.row .v.sm { font-size: 19px; }
a.row:hover, .team .row a:hover, .more a:hover { background: var(--wash); }
.more { display: grid; grid-template-columns: repeat(3, 1fr); border-bottom: 1px solid var(--ink); }
.more a { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 6px; min-height: 76px;
  padding: 10px 4px; text-align: center; font: 600 14px/1.2 "Barlow", sans-serif; transition: background .2s; }
.more a + a { border-left: 1px solid var(--ink); }
.foot { padding: 12px 12px 14px; color: var(--ink2); font: 400 14px/1.5 "Barlow", sans-serif; }
.foot b { display: block; color: var(--ink); font: 700 15px/1.3 "Barlow C", sans-serif; letter-spacing: .06em; text-transform: uppercase; }
.team .row { display: grid; grid-template-columns: 1fr 138px; align-items: stretch; min-height: 76px; padding: 0; gap: 0; }
.team .row a { display: flex; align-items: center; padding: 8px 8px 8px 12px; transition: background .2s; }
.team .row .who { flex: 1; display: grid; align-content: center; gap: 4px; }
.team .row .who b { font: 700 25px/1 "Barlow C", sans-serif; text-transform: uppercase; color: var(--ink); letter-spacing: .02em; }
.team .row .who span { color: var(--ink2); font: 500 14px/1.2 "Barlow", sans-serif; }
.team .row .v { justify-content: flex-end; gap: 6px; padding-inline: 8px 10px; font-size: 19px; border-left: 1px solid var(--ink); }
.team .row .v svg { width: 16px; height: 16px; }

@media (min-width: 880px) {
  body { display: grid; align-content: center; }
  .sheet { width: 100%; max-width: 1000px; padding: 40px 32px; }
  .paper { display: grid; grid-template-columns: 1.1fr 1fr; }
  .field { height: auto; min-height: 520px; border-bottom: 0; border-right: 2px solid var(--ink); }
  .stage { inset: 64px 76px 72px 40px; }
}
@media (prefers-reduced-motion: reduce) {
  .frame, .render, .scan, .art::after, .dim::before { animation: none !important; }
  .scan { display: none; }
}
"""


def head(title, desc, url, root, preload=()):
    links = "".join(f'\n<link rel="preload" as="image" href="{h}">' for h in preload)
    return f"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="theme-color" content="#FBFCFD">
<meta property="og:type" content="profile">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{BASE}/assets/logo.png">
<link rel="icon" href="{root}assets/icon.png">
<link rel="apple-touch-icon" href="{root}assets/icon.png">{links}
<style>{font_faces(root)}{PAGE_CSS}</style>
</head>"""


def field(p, root):
    s = p["slug"]
    w, h = p["dims"]
    aw, ah = p["art"]
    geo = "; ".join(f"--{k}: {v * 100:.2f}%" for k, v in p["geo"].items())
    return f"""<section class="field" aria-label="Bản vẽ minh hoạ">
  <figure class="stage">
   <div class="frame" style="--ar: {aw / ah:.4f}; {geo}">
    <p class="callout">{esc(p['part'])}</p>
    <div class="art">
     <img class="line" src="{root}assets/{s}-line.webp" alt="" width="{aw}" height="{ah}">
     <img class="render" src="{root}assets/{s}.webp" alt="Hình 3D minh hoạ {esc(p['part'].lower())}" width="{aw}" height="{ah}">
     <span class="scan" aria-hidden="true"></span>
    </div>
    <div class="dim dim-w" aria-hidden="true"><span>{w}</span></div>
    <div class="dim dim-h" aria-hidden="true"><span>{h}</span></div>
   </div>
  </figure>
  <p class="note">Hình minh hoạ</p>
 </section>"""


CO = f"""<div class="co"><img src="{{root}}assets/mark.png" alt="HTP Door" width="114" height="52"><span>Hưng Thành Phát</span></div>"""

MORE = f"""<nav class="more" aria-label="Thêm">
   <a href="{DIRECTIONS}">{{pin}}Chỉ đường</a>
   <a href="{REVIEW}">{{star}}Đánh giá Google</a>
   <a href="{WEBSITE}">{{web}}Website</a>
  </nav>"""

FOOT = f"""<footer class="foot"><b>{PRODUCTS}</b>{esc(ADDRESS)}<br>Sản xuất và lắp đặt tại Cần Thơ từ 2005.
   Hình 3D trên trang là hình minh hoạ.</footer>"""

IOS_JS = """<script>
if (/iP(hone|ad|od)/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1))
  document.getElementById("ios-hint").hidden = false;
</script>"""


def more():
    return MORE.format(pin=icon("pin"), star=icon("star"), web=icon("web"))


def person_page(p):
    s = p["slug"]
    fb = (f'\n  <a class="row" href="{esc(p["facebook"])}"><span class="k">{icon("fb")}Facebook</span>'
          f'<span class="v sm">{esc(p["facebook"].rstrip("/").rsplit("/", 1)[-1])}</span></a>' if p["facebook"] else "")
    return head(f"{p['name']} · {p['title']} · HTP Door", f"{p['title']} · {COMPANY} · {PRODUCTS} · Cần Thơ",
                card_url(p), "../", preload=(f"../assets/{s}.webp",)) + f"""
<body>
<main class="sheet">
 <div class="paper">
 {field(p, "../")}
 <section class="tb" aria-label="Khung tên">
  {CO.format(root="../")}
  <h1 class="nm">{esc(p['name'])}</h1>
  <p class="ro">{esc(p['title'])}</p>
  <a class="save" href="../{s}.vcf">{icon("save")}<span>Lưu vào danh bạ</span></a>
  <p class="hint" id="ios-hint" hidden>iPhone: bấm <b>Tạo liên hệ mới</b> ở cuối màn hình, rồi bấm <b>✓</b> để lưu.
   Nút ✓ ở màn hình đầu tiên chỉ là đóng lại.</p>
  <a class="row" href="tel:{intl(p['phone'])}"><span class="k">{icon("call")}Gọi</span><span class="v">{show(p['phone'])}</span></a>
  <a class="row" href="https://zalo.me/{p['zalo']}"><span class="k">{icon("chat")}Zalo</span><span class="v">{show(p['zalo'])}</span></a>{fb}
  {more()}
  {FOOT}
 </section>
 </div>
</main>
{IOS_JS}
</body>
</html>
"""


def team_page():
    lead = PEOPLE[0]
    rows = "\n".join(
        f'  <div class="row"><a class="who" href="{p["slug"]}/"><b>{esc(p["name"])}</b><span>{esc(p["title"])}</span></a>'
        f'<a class="v" href="tel:{intl(p["phone"])}" aria-label="Gọi {esc(p["name"])} {show(p["phone"])}">{icon("call")}{show(p["phone"])}</a></div>'
        for p in PEOPLE)
    return head(f"{COMPANY} · Liên hệ", f"{COMPANY} · {PRODUCTS} · Cần Thơ", BASE + "/", "",
                preload=(f"assets/{lead['slug']}.webp",)) + f"""
<body>
<main class="sheet">
 <div class="paper">
 {field(lead, "")}
 <section class="tb team" aria-label="Khung tên">
  {CO.format(root="")}
  <h1 class="nm">Liên hệ</h1>
  <p class="ro">Chọn người để gọi, nhắn Zalo hoặc lưu số.</p>
{rows}
  {more()}
  {FOOT}
 </section>
 </div>
</main>
</body>
</html>
"""


# ---------------------------------------------------------------- print card
CARD_CSS = """
@page { size: 94mm 58mm; margin: 0; }
* { box-sizing: border-box; margin: 0; }
html, body { width: 94mm; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { font-family: "Segoe UI", Arial, sans-serif; color: #2A1A10; }
.pg { width: 94mm; height: 58mm; position: relative; overflow: hidden; page-break-after: always; }
.pg:last-child { page-break-after: auto; }
/* safe area = 2mm bleed + 3mm margin */
.front { background: #fff; }
.front .logo { position: absolute; left: 6mm; top: 6mm; width: 40mm; }
.front .who { position: absolute; left: 6mm; right: 6mm; top: 26.5mm; }
.front h1 { font: 800 17pt/1 "Barlow C", sans-serif; text-transform: uppercase; color: #4A2511; letter-spacing: .01em; }
.front .role { margin-top: 1mm; font-size: 7.6pt; font-weight: 600; color: #7A6656; }
.front .bar { position: absolute; left: 0; right: 0; bottom: 0; height: 13mm; background: #4A2511;
  display: flex; align-items: center; gap: 4mm; padding: 0 6mm 2mm; }
.front .bar .n { font: 800 15pt/1 "Barlow C", sans-serif; color: #F5B800; letter-spacing: .02em; }
.front .bar .z { font-size: 7.4pt; color: #fff; line-height: 1.2; }
.front .bar .z b { font-weight: 700; }
.front .stripe { position: absolute; right: 0; top: 0; width: 12mm; height: 45mm;
  background: repeating-linear-gradient(180deg, #F5B800 0 2.2mm, #fff 2.2mm 3mm); opacity: .9; }
.back { background: #4A2511; color: #fff; }
.back .txt { position: absolute; left: 6mm; top: 6mm; right: 33mm; }
.back .prod { font: 800 12.5pt/1.05 "Barlow C", sans-serif; text-transform: uppercase; color: #F5B800; }
.back .tag { margin-top: 1.4mm; font-size: 7pt; color: #EADFD2; }
.back .addr { position: absolute; left: 6mm; right: 33mm; bottom: 6mm; font-size: 6.6pt; line-height: 1.35; color: #fff; }
.back .addr b { color: #F5B800; font-weight: 700; }
.back .qr { position: absolute; right: 6mm; top: 6mm; width: 24mm; text-align: center; }
.back .qr .box { background: #fff; border-radius: 1.6mm; padding: 1.2mm; }
.back .qr .box svg { display: block; width: 100%; height: auto; }
.back .qr p { margin-top: 1.4mm; font-size: 6.2pt; line-height: 1.25; color: #fff; }
.back .qr p b { display: block; color: #F5B800; font: 700 8pt/1.1 "Barlow C", sans-serif; text-transform: uppercase; letter-spacing: .03em; }
.nfc { display: inline-block; width: 3.4mm; height: 3.4mm; vertical-align: -0.6mm; margin-right: .6mm; }
"""

NFC_SVG = ('<svg class="nfc" viewBox="0 0 24 24" fill="none" stroke="#F5B800" stroke-width="2.4" '
           'stroke-linecap="round"><path d="M6 8.5a5 5 0 0 1 0 7"/><path d="M10 6a9 9 0 0 1 0 12"/>'
           '<path d="M14 3.5a13 13 0 0 1 0 17"/></svg>')


def qr_svg(url, dark="#2A1A10"):
    buf = io.BytesIO()
    segno.make(url, error="m").save(buf, kind="svg", border=0, dark=dark, xmldecl=False,
                                    svgns=True, omitsize=True)
    return buf.getvalue().decode()


def card_html(p):
    zalo_line = (f"<b>Zalo</b> {show(p['zalo'])}" if p["zalo"] != p["phone"] else "<b>Gọi · Zalo</b>")
    fonts = font_faces("../")
    return f"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><title>Danh thiếp — {esc(p['name'])}</title>
<style>{fonts}{CARD_CSS}</style></head>
<body>
<section class="pg front">
 <div class="stripe"></div>
 <img class="logo" src="../docs/assets/logo.png" alt="">
 <div class="who"><h1>{esc(p['name'])}</h1><p class="role">{esc(p['title'])}</p></div>
 <div class="bar"><span class="n">{show(p['phone'])}</span><span class="z">{zalo_line}</span></div>
</section>
<section class="pg back">
 <div class="txt"><p class="prod">Cửa cuốn<br>Cửa kéo<br>Cửa nhôm kính</p>
  <p class="tag">Sản xuất &amp; lắp đặt tại Cần Thơ từ 2005</p></div>
 <p class="addr">235-237 Võ Văn Kiệt (281 cũ)<br>P. Bình Thủy, TP. Cần Thơ<br><b>hungthanhphat.vn</b></p>
 <div class="qr"><div class="box">{qr_svg(card_url(p))}</div>
  <p><b>{NFC_SVG}Chạm hoặc quét</b>để lưu số vào máy</p></div>
</section>
</body></html>
"""


def pdf(html_path, out):
    # Own profile dir: with the default one, a running Edge window swallows the job and
    # no PDF is written (silently keeping the old file). Delete first so a miss can't pass.
    out.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory() as prof:
        subprocess.run([EDGE, "--headless", "--disable-gpu", "--no-first-run", "--no-pdf-header-footer",
                        f"--user-data-dir={prof}", "--run-all-compositor-stages-before-draw",
                        "--virtual-time-budget=4000", f"--print-to-pdf={out}", html_path.as_uri()],
                       check=True, capture_output=True)
    if not out.exists():
        raise SystemExit(f"Edge wrote no PDF: {out}")


# ---------------------------------------------------------------- A4 sticker sheet (DIY NFC cards)
# One row per person: front | back, 85 x 54 mm each, edge to edge. Printed at 100 %, cut on the
# marks, stuck on both faces of a blank NFC card. Same drafting world as the pages (DESIGN.md).
CW, CH = 85, 54                      # card, mm
GX, GY = (210 - 2 * CW) / 2, 14      # grid origin on the A4, mm

A4_CSS = """
@page { size: 210mm 297mm; margin: 0; }
* { box-sizing: border-box; margin: 0; }
html, body { width: 210mm; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { position: relative; height: 297mm; overflow: hidden; color: #12325A; font-family: "Barlow", sans-serif;
  font-variant-numeric: tabular-nums; }
i { position: absolute; background: #12325A; }
.grid { position: absolute; display: grid; grid-template-columns: 85mm 85mm; grid-auto-rows: 54mm; }
.card { position: relative; overflow: hidden; background: #fff; outline: .1mm dashed #C3CEDA; outline-offset: -.05mm; }
.fr { position: absolute; inset: 3mm; border: .35mm solid #12325A; display: grid; }
.front { grid-template-columns: 36mm 1fr; }
.back { grid-template-columns: 29mm 1fr; }

.dw { position: relative; border-right: .25mm solid #12325A;
  background-image: linear-gradient(#E6ECF2 .1mm, transparent .1mm), linear-gradient(90deg, #E6ECF2 .1mm, transparent .1mm);
  background-size: 2.5mm 2.5mm; }
.st { position: absolute; left: 2.5mm; right: 6.5mm; top: 3mm; bottom: 10mm; container-type: size;
  display: grid; place-items: center; }
.fm { position: relative; aspect-ratio: var(--ar); width: min(100cqw, 100cqh * var(--ar)); }
.fm img { position: absolute; inset: 0; width: 100%; height: 100%; mix-blend-mode: multiply; }
.dm { position: absolute; font: 600 5pt/1 "Barlow C", sans-serif; letter-spacing: .03em; }
.dm::before, .dm::after { content: ""; position: absolute; }
.dm span { position: absolute; background: #fff; padding: 0 .5mm; }
.dm::after { --tk: linear-gradient(135deg, transparent 44%, #12325A 44% 56%, transparent 56%); }
.dm-w { left: var(--l); right: calc(100% - var(--r)); top: calc(var(--b) + .6mm); height: 3mm; border-inline: .2mm solid #12325A; }
.dm-w::before { left: 0; right: 0; top: 2.2mm; border-top: .2mm solid #12325A; }
.dm-w::after { left: -.8mm; right: -.8mm; top: 1.4mm; height: 1.6mm; background: var(--tk) left / 1.6mm 1.6mm no-repeat, var(--tk) right / 1.6mm 1.6mm no-repeat; }
.dm-w span { left: 50%; top: 2.2mm; transform: translate(-50%, -50%); }
.dm-h { top: var(--t); bottom: calc(100% - var(--b)); left: calc(var(--r) + .6mm); width: 3mm; border-block: .2mm solid #12325A; }
.dm-h::before { top: 0; bottom: 0; left: 2.2mm; border-left: .2mm solid #12325A; }
.dm-h::after { top: -.8mm; bottom: -.8mm; left: 1.4mm; width: 1.6mm; background: var(--tk) top / 1.6mm 1.6mm no-repeat, var(--tk) bottom / 1.6mm 1.6mm no-repeat; }
.dm-h span { left: 2.2mm; top: 50%; transform: translate(-50%, -50%) rotate(-90deg); white-space: nowrap; }
.cap { position: absolute; left: 0; right: 0; bottom: 2mm; text-align: center; font: 700 5pt/1 "Barlow C", sans-serif;
  letter-spacing: .06em; text-transform: uppercase; }
.cap span { border-bottom: .2mm solid #12325A; padding: 0 .6mm .5mm; background: #fff; }

.tb, .info { display: flex; flex-direction: column; min-width: 0; }
.tb > *, .info > * { border-bottom: .25mm solid #12325A; padding: 0 1.8mm; }
.tb > :last-child, .info > :last-child { border-bottom: 0; }
.co { height: 7mm; display: flex; align-items: center; justify-content: space-between;
  font: 700 5.5pt/1 "Barlow C", sans-serif; letter-spacing: .05em; text-transform: uppercase; }
.co img { height: 4.4mm; }
.who { flex: 1; display: flex; flex-direction: column; justify-content: center; }
.who h1 { font: 800 14pt/.95 "Barlow C", sans-serif; text-transform: uppercase; letter-spacing: .005em; white-space: nowrap; }
.who p { margin-top: .9mm; font: 500 6pt/1.2 "Barlow", sans-serif; color: #48627F; }
.ph { height: 9.5mm; display: flex; align-items: center; justify-content: space-between; }
.ph.two { height: 7mm; }
.ph .k { font: 600 5.5pt/1 "Barlow C", sans-serif; letter-spacing: .06em; text-transform: uppercase; color: #48627F; }
.ph .v { font: 700 13.5pt/1 "Barlow C", sans-serif; letter-spacing: .02em; }
.ph.two .v { font-size: 11pt; }
.tap { height: 8mm; display: flex; align-items: center; justify-content: center; gap: 1.2mm; background: #C8102E; color: #fff;
  font: 700 6.6pt/1 "Barlow C", sans-serif; letter-spacing: .05em; text-transform: uppercase; }
.tap svg { width: 3.4mm; height: 3.4mm; }

.qr { border-right: .25mm solid #12325A; display: flex; flex-direction: column; align-items: center; justify-content: center;
  gap: 1.5mm; text-align: center; }
.qr svg { width: 21mm; height: auto; }
.qr p { font: 700 5.5pt/1.25 "Barlow C", sans-serif; letter-spacing: .05em; text-transform: uppercase; }
.qr p span { display: block; font: 500 5pt/1.25 "Barlow", sans-serif; letter-spacing: 0; text-transform: none; color: #48627F; }
.lg { flex: 1; display: flex; align-items: center; justify-content: center; }
.lg img { height: 13mm; }
.pr { padding-block: 1.6mm; font: 700 6.2pt/1 "Barlow C", sans-serif; letter-spacing: .04em; text-transform: uppercase; }
.ad { padding-block: 1.6mm 2mm; font: 400 5.6pt/1.4 "Barlow", sans-serif; color: #48627F; }
.ad b { display: block; margin-top: .8mm; font: 700 7pt/1 "Barlow C", sans-serif; letter-spacing: .03em; color: #12325A; }

.howto { position: absolute; left: 20mm; width: 170mm; font: 400 7.5pt/1.45 "Barlow", sans-serif; }
.howto h2 { font: 700 9pt/1 "Barlow C", sans-serif; letter-spacing: .05em; text-transform: uppercase; margin-bottom: 1.6mm; }
.howto p + p { margin-top: 1.2mm; }
.ruler { position: relative; width: 50mm; height: 2.4mm; margin: 1.6mm 0 3.2mm; border: .25mm solid #12325A; border-top: 0; }
.ruler span { position: absolute; left: 50%; top: 2.8mm; transform: translateX(-50%); font: 600 6.5pt/1 "Barlow C", sans-serif; }
.urls { display: grid; grid-template-columns: 1fr 1fr; gap: .4mm 6mm; margin-top: .8mm; font-size: 7pt; }
.urls b { font-weight: 600; }
"""

NFC_WHITE = NFC_SVG.replace('stroke="#F5B800"', 'stroke="currentColor"')


def card_front(p):
    w, h = p["dims"]
    aw, ah = p["art"]
    geo = "; ".join(f"--{k}: {v * 100:.2f}%" for k, v in p["geo"].items())
    if p["zalo"] == p["phone"]:
        phones = f'<div class="ph"><span class="k">Gọi · Zalo</span><span class="v">{show(p["phone"])}</span></div>'
    else:
        phones = (f'<div class="ph two"><span class="k">Gọi</span><span class="v">{show(p["phone"])}</span></div>'
                  f'<div class="ph two"><span class="k">Zalo</span><span class="v">{show(p["zalo"])}</span></div>')
    return f"""<div class="card"><div class="fr front">
 <div class="dw"><div class="st"><div class="fm" style="--ar: {aw / ah:.4f}; {geo}">
  <img src="../art/print/{p['slug']}-line.png" alt="">
  <div class="dm dm-w"><span>{w}</span></div><div class="dm dm-h"><span>{h}</span></div>
 </div></div><p class="cap"><span>{esc(p['part'])}</span></p></div>
 <div class="tb">
  <div class="co"><img src="../docs/assets/mark.png" alt=""><span>Hưng Thành Phát</span></div>
  <div class="who"><h1>{esc(p['name'])}</h1><p>{esc(p['title'])}</p></div>
  {phones}
  <div class="tap">{NFC_WHITE}Chạm điện thoại để lưu số</div>
 </div>
</div></div>"""


def card_back(p):
    return f"""<div class="card"><div class="fr back">
 <div class="qr">{qr_svg(card_url(p), "#12325A")}<p>Quét để lưu số<span>{esc(p['name'])}</span></p></div>
 <div class="info">
  <div class="lg"><img src="../docs/assets/logo.png" alt="HTP Door"></div>
  <p class="pr">{PRODUCTS}</p>
  <p class="ad">Sản xuất và lắp đặt tại Cần Thơ từ 2005<br>{esc(ADDRESS)}<b>{WEBSITE.split("//")[1]}</b></p>
 </div>
</div></div>"""


def a4_sheet():
    xs = [GX + i * CW for i in range(3)]
    ys = [GY + i * CH for i in range(len(PEOPLE) + 1)]
    end = ys[-1]
    marks = "".join(f'<i style="left:{x - .1:.2f}mm;top:{GY - 10}mm;width:.2mm;height:7mm"></i>'
                    f'<i style="left:{x - .1:.2f}mm;top:{end + 3}mm;width:.2mm;height:7mm"></i>' for x in xs)
    marks += "".join(f'<i style="top:{y - .1:.2f}mm;left:{GX - 10}mm;height:.2mm;width:7mm"></i>'
                     f'<i style="top:{y - .1:.2f}mm;left:{xs[-1] + 3}mm;height:.2mm;width:7mm"></i>' for y in ys)
    cards = "\n".join(card_front(p) + card_back(p) for p in PEOPLE)
    urls = "".join(f"<span><b>{esc(p['name'])}:</b> {card_url(p).split('//')[1]}</span>" for p in PEOPLE)
    return f"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><title>Tờ dán thẻ NFC · HTP Door</title>
<style>{font_faces("../")}{A4_CSS}</style></head>
<body>
{marks}
<div class="grid" style="left:{GX}mm;top:{GY}mm">
{cards}
</div>
<section class="howto" style="top:{end + 13}mm">
 <h2>Tờ dán thẻ NFC · mỗi thẻ 85 × 54 mm</h2>
 <p>In khổ A4 ở tỉ lệ 100% (Actual size). Không chọn “Vừa trang” (Fit to page). Thanh này phải đo đúng 50 mm:</p>
 <div class="ruler"><span>50 mm</span></div>
 <p>Cắt theo các dấu ở mép giấy. Mỗi hàng là một người: mặt trước bên trái, mặt sau bên phải, dán lên hai mặt thẻ.</p>
 <p>Ghi chip bằng app NFC Tools (Write, URL), mỗi người một địa chỉ. Chạm thử bằng điện thoại, đúng trang rồi mới khoá chip:</p>
 <div class="urls">{urls}</div>
</section>
</body></html>
"""


# ---------------------------------------------------------------- main
def main():
    if SITE.exists():
        shutil.rmtree(SITE)
    SITE.mkdir()
    shutil.copytree(HERE / "fonts", SITE / "fonts")
    (SITE / ".nojekyll").write_text("")
    photo = make_images()
    make_art()
    shutil.copytree(WEB, SITE / "assets")
    (SITE / "index.html").write_text(team_page(), encoding="utf-8")
    for p in PEOPLE:                                   # web first: never blocked by a PDF
        (SITE / p["slug"]).mkdir()
        (SITE / p["slug"] / "index.html").write_text(person_page(p), encoding="utf-8")
        (SITE / f"{p['slug']}.vcf").write_bytes(vcard(p, photo).encode("utf-8"))
        print(f"web {p['slug']:6} {card_url(p)}")
    PRINT.mkdir(exist_ok=True)
    locked = []
    for p in PEOPLE:
        h = PRINT / f"{p['slug']}.html"
        h.write_text(card_html(p), encoding="utf-8")
        try:
            pdf(h, PRINT / f"{p['slug']}.pdf")
            print(f"pdf {p['slug']}")
        except PermissionError:
            locked.append(p["slug"])
    h = PRINT / "a4-nfc.html"
    h.write_text(a4_sheet(), encoding="utf-8")
    try:
        pdf(h, PRINT / "a4-nfc.pdf")
        print("pdf a4-nfc")
    except PermissionError:
        locked.append("a4-nfc")
    if locked:
        raise SystemExit(f"PDF open in another program, close it and re-run: {', '.join(locked)}")


if __name__ == "__main__":
    main()
