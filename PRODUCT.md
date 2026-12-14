# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Two groups, about equally (Hughie, 14/12/2026):
- **Homeowners** who are getting a quote, or just had a door installed, and were handed a card.
- **Dealers and builders** (đại lý, contractors, other trades) who meet HTP staff on a job or at the showroom.

They open a page by tapping the NFC card or scanning its QR, on their own phone, usually outdoors or on a job site, often on 4G. Many are older Mekong Delta customers. The job takes seconds: keep this person's number, call or Zalo them now, or find the showroom.

## Product Purpose

A living business card for each HTP Door staff member. Success is the contact saved to the phone, or a call / Zalo started. Secondary: directions to the showroom, a Google review, the website.

Because the card holds only a link, a number or button can change without reprinting cards.

## Positioning

HTP manufactures its own roller shutters, sliding doors and aluminium-glass doors in Cần Thơ, since 2005. The card puts a named person from that workshop in the customer's phone, not a call centre.

## Operating Context

- NFC card (NTAG215, PVC, "in card visit NFC") plus a printed QR, both holding `https://hughmai.github.io/htp-danh-thiep/<slug>/`.
- iPhone shows a vCard as a preview: the save is **Tạo liên hệ mới** then ✓; the top ✓ only closes it. No website can skip this.
- Android Chrome downloads the `.vcf` and hands it to Contacts.
- Pages are Vietnamese.

## Capabilities and Constraints

- Static site: `build.py` generates `docs/` (GitHub Pages, `main:/docs`) and `print/<slug>.pdf` from `PEOPLE`. No backend.
- **Printed URLs are permanent.** Never rename the repo, the GitHub account or a slug.
- vCard kept short (name, org, title, phones, photo) so iPhone's save button shows without scrolling.
- Must load fast on 4G: the page is the first thing after a tap.
- People (14/12/2026):
  - Mai Văn Trung, Giám đốc: call 0963 021 639, Zalo 0913 574 077
  - Mai Trung Hiếu (Hughie), Quản lý kinh doanh: call + Zalo 0974 387 181 (the number all online channels use)
  - Hải, KTV cửa cuốn, cửa kéo: 0913 080 060 (call + Zalo)
  - Dương, KTV nhôm kính: 097 369 5058 (call + Zalo), own Facebook page

## Brand Commitments

- Name: Hưng Thành Phát Door (HTP Door), tagline "Bảo Vệ Ngôi Nhà Bạn". Logo: `logo-src.png` (brown door mark + gold HTP).
- Vietnamese copy, plain and direct; reader-facing text passes the humanizer and `Enki/htp/copy-rubric.md` §5b.
- AI imagery is allowed (Hughie asked for Nano Banana 3D renders) but is never presented as a real HTP job.

## Evidence on Hand

- Logo: `logo-src.png`.
- Real job photos: `C:\Users\mth97\Enki\htp\cong-trinh\projects\`.
- Facts used on print materials: in business since 2005; address 235–237 Võ Văn Kiệt (281 cũ), P. Bình Thủy, TP. Cần Thơ; hungthanhphat.vn.
- No staff portraits exist: do not generate or fake faces of real people.
- No testimonials on the card pages; do not invent any.

## Product Principles

1. Save first: the contact save is the primary action on every person page.
2. One thumb, outdoors: big targets, high contrast, readable in sun.
3. Never break a printed card: URLs and slugs are frozen.
4. Real over invented: facts and numbers only from HTP's own records.
5. Fast on 4G: nothing on the page may delay the save button.

## Accessibility & Inclusion

Older customers: large text and tap targets, strong contrast, full Vietnamese diacritics, honours reduced-motion.
