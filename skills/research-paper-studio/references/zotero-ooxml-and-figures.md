# Live Zotero OOXML Fields & Authentic Scientific Figure Standards

## 1. Live Zotero Word Integration (`.docx`)
To embed editable, refresh-ready Zotero citations directly in a generated `.docx` (without touching `zotero.sqlite` directly):

1. **Export companion library files** from verified CSL-JSON metadata using `python scripts/export_zotero.py` (produces lossless `.ris` and `.bib`; run `--help` for flags).
2. **Generate live-Zotero DOCX automatically** with `python scripts/render_paper_docx.py --csl-json refs.csl.json --csl-style acs --layout {1col,2col}` (run `--help` for all options). Under the hood, the renderer performs steps 3–5 below.
3. **Register `docProps/custom.xml`** in both:
   - `[Content_Types].xml`: `ContentType="application/vnd.openxmlformats-officedocument.custom-properties+xml"`
   - `_rels/.rels`: `Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/custom-properties"`
   Inside `docProps/custom.xml`, store property `ZOTERO_PREF_1` pointing to the chosen CSL style (e.g., `http://www.zotero.org/styles/american-chemical-society`) with `fieldType="Field"` and `hasBibliography="1"`.
4. **Wrap each in-text citation cluster** inside a balanced OOXML complex field:
   - `<w:r><w:fldChar w:fldCharType="begin"/></w:r>`
   - Chunked (`≤ 200` chars/run, `xml:space="preserve"`) `<w:r><w:instrText xml:space="preserve"> ADDIN ZOTERO_ITEM CSL_CITATION {...} </w:instrText></w:r>` containing valid JSON (`citationID`, `properties`, `citationItems` with embedded `itemData`, `schema`).
   - `<w:r><w:fldChar w:fldCharType="separate"/></w:r>`
   - Visible formatted run (e.g., superscript `1,2` or `3–6`).
   - `<w:r><w:fldChar w:fldCharType="end"/></w:r>`
5. **Wrap the multi-paragraph References block** inside one complex field:
   - Place `begin` → `ADDIN ZOTERO_BIBL {"uncited":[],"omitted":[],"custom":[]} CSL_BIBLIOGRAPHY` → `separate` before the first reference entry text, and `end` after the last reference entry text.
6. **Verify with `python scripts/audit_manuscript.py --docx paper.docx`:** checks `zipfile.testzip() == None`, `ZOTERO_PREF_1`, equal counts of `begin`/`separate`/`end`, strict `json.loads()` validity inside reconstructed `instrText` payloads, zero vertical borders on multi-row tables, and zero leaked literal `ADDIN ZOTERO_` text inside visible `<w:t>` runs.

*(For typeset PDF output with matching 3-line booktabs tables and recursive LaTeX-to-HTML equations, run `python scripts/render_paper_pdf.py --layout {2col,1col}`.)*

## 2. Authentic Figure & Schematic Grammar

### A. Process Flowcharts — Classic Chemical-Engineering Vertical BFD
Use this grammar whenever illustrating synthesis, extraction, fabrication, or assay workflows. Ready-to-copy Matplotlib helper primitives (`draw_oval`, `draw_rect`, `draw_parallelogram`, `draw_diamond`, `draw_ortho_arrow`, `draw_left_feed`, `draw_right_cond`, `draw_recycle_loop`) live in `references/bfd-matplotlib-pattern.md`.
- **Orientation:** Top-to-bottom vertical main stream (two parallel vertical streams converging cleanly below when making a composite).
- **Standard shapes:** Ovals = starting/final materials; sharp rectangles = unit operations; parallelograms = QC/intermediates; diamonds = decisions/branch points.
- **Line & color discipline:** Thin `0.9–1.0 pt` solid `#111111` borders, orthogonal 90° connectors with crisp arrowheads, pure `#FFFFFF` background, ultra-light classic pastel fills (`#E8F1FA`, `#FCECEB`, `#E9F5EE`, `#F3EEF8`).
- **Stream conventions:** Reagent/solvent feeds entering from the **left**; process conditions (T, t, pH, size) annotated cleanly on the **right** outside boxes; recycle loops drawn as orthogonal return arrows (e.g., `× 5–8 cycles`); waste/byproduct exits branched clearly.
- **Hard bans:** Zero rounded SaaS/UI cards, zero thick colored header bands, zero drop shadows, zero dark dashboard tiles.

### B. Conceptual & Lab Workflow Art — Hybrid BioRender + Vector
1. Generate **label-free, border-free, pure `#FFFFFF`** base art using an image generator (no text, no letters, no numbers, no UI pills).
2. Composite razor-sharp `≥ 300 DPI` RGB (no alpha) vector text, panel labels `(A)/(B)/(C)/(D)`, callout arrows, wavelengths, and **exact chemical skeletal structures** using Matplotlib/RDKit.
3. Inspect zoomed crops pixel-by-pixel for heteroatoms, bond connectivity, H-bond anchor atoms, and transparent-background labels (no opaque white clipping boxes).
4. Always verify exported PNGs with `image_metadata.py` (`format=PNG`, `mode=RGB`, `min-dpi=300`, `alpha-policy=forbid`).
