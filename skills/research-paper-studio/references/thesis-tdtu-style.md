# TDTU Thesis / Academic Course Report Format (`thesis-tdtu` — Mode C)

Derived directly from the verified OOXML specification of Ton Duc Thang University (TDTU) applied-science course reports and theses (`11906 × 16838 twips` A4):

## 1. Mandatory English-First Drafting Rule
Always draft, compute, verify (Layers 1–5 scientific gates), and cold-read review **in English first** to maximize technical precision and eliminate translation ambiguity. Only after the English source clears all verification gates should you translate/adapt and compile into the `thesis-tdtu` Vietnamese (or English) deliverable.

## 2. Verified Page, Margin & Typography Specification
| Parameter | Exact TDTU Specification |
| :--- | :--- |
| Paper Size | **A4** (`210 × 297 mm` = `11906 × 16838 twips`) |
| Margins | Top `2.5 cm`, Bottom `2.5 cm`, Left `3.0 cm` (binding), Right `2.0 cm`, Header/Footer `1.25 cm` |
| Body Font | **Times New Roman**, `13 pt`, justified (`both`) |
| Spacing & Indent | Line spacing `1.5×` (`line=360`), `space_after = 6 pt`, first-line indent `1.27 cm` (`720 twips`) |
| Cover Page (Sec. 0) | Double page border (`double`, `sz=6`, `space=24`), no page number |
| Front Matter (Sec. 1) | Centered **lowercase Roman** page numbers (`i, ii, iii…`, `start=1`): `MỤC LỤC`, `DANH MỤC HÌNH ẢNH`, `DANH MỤC BẢNG`, optional abbreviations & acknowledgments |
| Body Chapters (Sec. 2) | Centered **Arabic** page numbers (`1, 2, 3…`, `start=1`) |
| Headings | `H1` (`CHƯƠNG X. ...`): centered bold uppercase, starts on a new page; `H2` (`X.Y.`): left bold; `H3` (`X.Y.Z.`): left bold italic |
| Captions | Centered bold italic: `Bảng X.Y:` **above** table; `Hình X.Y:` **below** figure (+ `(Nguồn: ...)` line below when cited) |
| Tables | Full thin black grid borders (`single`, `sz=4`, `#111111`), repeated header (`tblHeader`) on multi-page tables |
| Equations | Centered display equation with right-aligned `(X.Y)` tag, followed immediately by `Trong đó:` / `Where:` variable definitions |
| References | Hanging indent, APA 7th style (or live Zotero OOXML fields via `--csl-json --csl-style apa`) |

## 3. Anti-Split Table & Full-Page Balance Playbook (HARD RULE)
Never allow a short or medium table (`≤ 18` rows / fits on 1 page) to split awkwardly across 2 pages:
1. **DOCX:** Every row receives `<w:cantSplit/>`, and for tables with `≤ 18` rows, the caption paragraph and all rows except the last receive `<w:keepNext/>` so Word moves the entire table cleanly together.
2. **PDF:** Apply `break-inside: avoid; page-break-inside: avoid;` on `.table-block`, `table`, and `figure`, and `break-after: avoid;` on captions.
3. **Prevent Half-Empty Predecessor Pages:** If keeping a large table intact leaves `< 60%` fill on the preceding page, rebalance actively (never leave huge dead whitespace!) using:
   - Slight figure scaling (within legibility limits `≥ 6.5 pt` print labels) so a table occupies a crisp single page or joins cleanly with its narrative;
   - Reordering prose vs float placement so commentary fills the page before the table;
   - Tightening or adding concise technical explanation / equation commentary where scientifically justified.
4. **Long Reference Tables (> 1 page):** Allow clean multi-page break ONLY when a table genuinely exceeds 1 printable page, with `tblHeader` repeating column headers on every continued page and `cantSplit` on every row.

## 4. Markdown Frontmatter for Cover Page
Use standard `key: value` lines at the top of the Markdown source (or `# Title` alone if skipping cover page):
```markdown
---
university: TRƯỜNG ĐẠI HỌC TÔN ĐỨC THẮNG
org_line: TỔNG LIÊN ĐOÀN LAO ĐỘNG VIỆT NAM
faculty: KHOA KHOA HỌC ỨNG DỤNG
report_type: BÁO CÁO MÔN HỌC / LUẬN VĂN
title: TÊN ĐỀ TÀI NGHIÊN CỨU
advisor: TS. Nguyễn Văn A
students: 1. Nguyễn Văn B – MSSV: 62300001
location_date: TP. Hồ Chí Minh, tháng 12 năm 2026
---
```

## 5. CLI Commands
```bash
# PDF (TDTU thesis / course report with auto TOC + LOF + LOT)
python scripts/render_paper_pdf.py --md report.md --pdf report.pdf --layout thesis-tdtu --toc

# Word DOCX (TDTU thesis with double-border cover, Roman front-matter, Arabic chapters, real Word TOC, anti-split tables)
python scripts/render_paper_docx.py --md report.md --docx report.docx --layout thesis-tdtu --toc --csl-json refs.csl.json --csl-style apa

# Mode B Technical Explainer ("Tài liệu giải thích") with TOC
python scripts/render_paper_pdf.py --md guide.md --pdf guide.pdf --layout 1col --page-size a4 --toc --toc-title "Mục lục"
python scripts/render_paper_docx.py --md guide.md --docx guide.docx --layout 1col --page-size a4 --toc --toc-title "Mục lục"
```
