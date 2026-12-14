"""Smoke test: run after build.py.  python test_build.py
Checks every person's page, contact file, and that the printed QR decodes to the right URL."""
import re
import sys
from pathlib import Path

import cv2
import fitz
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from build import CH, CW, GX, GY, PEOPLE, PRINT, SITE, card_url, intl  # noqa: E402

fails = []


def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg)
    if not ok:
        fails.append(msg)


for p in PEOPLE:
    s = p["slug"]
    page = (SITE / s / "index.html").read_text(encoding="utf-8")
    check(f'href="tel:{intl(p["phone"])}"' in page, f"{s}: call button -> {intl(p['phone'])}")
    check(f'href="https://zalo.me/{p["zalo"]}"' in page, f"{s}: zalo button -> {p['zalo']}")
    check(f'href="../{s}.vcf"' in page, f"{s}: save-contact button -> {s}.vcf")
    check((p["facebook"] or "") in page and (p["facebook"] is not None) == ("Facebook" in page),
          f"{s}: facebook button only when set")
    for ref in re.findall(r'(?:src|href)="(\.\./[^"]+)"', page):
        check((SITE / s / ref).resolve().exists(), f"{s}: local link {ref} exists")

    raw = (SITE / f"{s}.vcf").read_bytes()
    text = raw.decode("utf-8")
    lines = raw.split(b"\r\n")
    check(text.startswith("BEGIN:VCARD\r\nVERSION:3.0\r\n") and text.endswith("END:VCARD\r\n"), f"{s}: vcf framing + CRLF")
    check(all(len(l) <= 75 for l in lines), f"{s}: vcf lines <= 75 octets")
    unfolded = text.replace("\r\n ", "")
    check(f"TEL;TYPE=CELL,VOICE,pref:{intl(p['phone'])}" in unfolded, f"{s}: vcf main phone")
    check(f"FN:{p['contact']}" in unfolded, f"{s}: vcf name '{p['contact']}'")
    check("PHOTO;ENCODING=b;TYPE=JPEG:/9j/" in unfolded, f"{s}: vcf photo")
    props = {l.split(":")[0].split(";")[0] for l in unfolded.splitlines()}
    check(not props & {"ADR", "NOTE", "URL", "X-SOCIALPROFILE"},
          f"{s}: vcf slim (no ADR/NOTE/URL) so iPhone shows 'Tạo liên hệ mới' without scrolling")
    check('id="ios-hint" hidden' in page and "Tạo liên hệ mới" in page, f"{s}: iPhone save hint present")

    doc = fitz.open(PRINT / f"{s}.pdf")
    size = [round(v / 72 * 25.4) for v in (doc[0].rect.width, doc[0].rect.height)]
    check(len(doc) == 2 and size == [94, 58], f"{s}: card pdf 2 pages 94x58mm (got {len(doc)}, {size})")
    pix = doc[1].get_pixmap(dpi=400)
    img = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3]
    found, _, _ = cv2.QRCodeDetector().detectAndDecode(np.ascontiguousarray(img))
    check(found == card_url(p), f"{s}: printed QR decodes to {card_url(p)} (got {found!r})")

doc = fitz.open(PRINT / "a4-nfc.pdf")
size = [round(v / 72 * 25.4) for v in (doc[0].rect.width, doc[0].rect.height)]
check(len(doc) == 1 and size == [210, 297], f"a4 sheet: 1 page A4 (got {len(doc)}, {size})")
for i, p in enumerate(PEOPLE):                     # row i, back card = right column
    clip = fitz.Rect(*(v / 25.4 * 72 for v in (GX + CW, GY + i * CH, GX + 2 * CW, GY + (i + 1) * CH)))
    pix = doc[0].get_pixmap(dpi=400, clip=clip)
    img = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3]
    found, _, _ = cv2.QRCodeDetector().detectAndDecode(np.ascontiguousarray(img))
    check(found == card_url(p), f"a4 sheet row {i + 1}: QR decodes to {card_url(p)} (got {found!r})")

team = (SITE / "index.html").read_text(encoding="utf-8")
for p in PEOPLE:
    check(f'href="{p["slug"]}/"' in team, f"team: links to {p['slug']}/")
    check(f'href="tel:{intl(p["phone"])}"' in team, f"team: number calls {intl(p['phone'])}")
for ref in re.findall(r'(?:src|href)="(assets/[^"]+)"', team):
    check((SITE / ref).exists(), f"team: local link {ref} exists")

print(f"\n{'ALL PASS' if not fails else f'{len(fails)} FAILED'}")
sys.exit(1 if fails else 0)
