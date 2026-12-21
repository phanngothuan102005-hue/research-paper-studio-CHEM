# research-paper-studio-CHEM

Reusable, project-agnostic **Antigravity research & manuscript production pipeline** (v2.0) designed for chemistry, materials science, analytical chemistry, and engineering papers.

It pairs a lean always-on rules file (`AGENTS.md`) with the `research-paper-studio` skill, standalone multi-layout PDF/DOCX renderers, a CSL-JSON/RIS/BibTeX exporter, classic BFD Matplotlib primitives, and an automated manuscript auditor so teammates on **any machine** produce publication-grade academic output instead of generic AI slop.

## What Is Included

```text
research-paper-studio-CHEM/
├── AGENTS.md                                          # Always-on guardrails (Clarify-Before-Rewrite, anti-slop, BFD/BioRender, QA gate)
├── install.ps1                                        # One-command Windows PowerShell installer
└── skills/research-paper-studio/
    ├── SKILL.md                                       # 6-step pipeline, mandatory companion-skill loading & reviewer separation
    ├── references/
    │   ├── prose-and-anti-slop.md                     # Parenthetical de-bloating examples, typography & layout modes
    │   ├── zotero-ooxml-and-figures.md                # Live Zotero OOXML fields + classic BFD & hybrid BioRender standards
    │   └── bfd-matplotlib-pattern.md                  # Copy-paste-ready Matplotlib primitives for classic Vertical BFDs
    └── scripts/
        ├── render_paper_pdf.py                        # General 2-col journal / 1-col LaTeX-style PDF renderer (Playwright)
        ├── render_paper_docx.py                       # Live-Zotero OOXML & OMML equation DOCX renderer (1-col or 2-col)
        ├── export_zotero.py                           # Lossless CSL-JSON -> .ris and .bib exporter
        └── audit_manuscript.py                        # Generic CLI auditor for Markdown, live-Zotero DOCX, and PDF page fill
```

### Key Features
- **Clarify-Before-Rewrite Gate & Anti-Rationalization Rules:** Forces 3–5 focused questions before discarding or rewriting an existing manuscript, and separates authoring from independent review on major drafts.
- **Flexible Layout Modes:** Supports both **2-column journal layouts** (ACS / RSC / Elsevier) and **1-column continuous LaTeX-style reports/theses** in both PDF and Word.
- **General Math & Booktabs Engine:** Recursive-descent LaTeX-to-HTML (`render_paper_pdf.py`) and LaTeX-to-OMML (`render_paper_docx.py`) equation renderers with centered display rows and 3-line booktabs tables (zero vertical gridlines).
- **Anti-AI-Slop & Parenthetical Control:** Enforces flowing IMRaD prose, zero bullet lists in Introduction/Discussion, zero internal workflow jargon, zero em-dashes/backticks, `<= 2.0` parentheticals `(...)` per 100 body words, and `0` narrative parenthetical clauses `> 35` characters.
- **Authentic Scientific Figures:** Classic Chemical-Engineering / Materials **Vertical Block Flow Diagrams (BFD)** via `references/bfd-matplotlib-pattern.md`, plus label-free pure-white **BioRender-style base art + `>= 300 DPI` RGB vector annotations**.
- **Live Zotero Word Fields & Zero-Fabrication Policy:** Keeps unmeasured values marked `[TBD: metric, unit]` and exports `.ris`/`.bib` alongside embedded `ZOTERO_PREF_1`, `ADDIN ZOTERO_ITEM`, and `ADDIN ZOTERO_BIBL` fields.
- **Upgraded Automated Pre-Delivery QA:** Validates prose rules, numbered/parenthesized references, reconstructed Zotero CSL JSON payloads via XML parsing, zero vertical borders on multi-row tables, zero leaked `ADDIN ZOTERO_` text in `<w:t>` runs, OMML equations, and PDF interior page fill (`>= 78%`).

---

## Python Dependencies

Python 3.10+ is required. Install dependencies according to which scripts you use:

```powershell
pip install python-docx playwright pymupdf pillow matplotlib
```

*(Note: `render_paper_pdf.py` uses Microsoft Edge via `channel="msedge"` and falls back to Playwright's bundled Chromium if installed with `playwright install chromium`. `export_zotero.py` uses the Python standard library only.)*

---

## Quick Start (Windows PowerShell)

### Option 1 — Install Skill + Rules Only (if K-Dense skills are already installed)
```powershell
git clone https://github.com/phanngothuan102005-hue/research-paper-studio-CHEM.git "$env:TEMP\rps-chem"
& "$env:TEMP\rps-chem\install.ps1" -TargetWorkspace "D:\path\to\your-project" -Global
Remove-Item -Recurse -Force "$env:TEMP\rps-chem"
```

### Option 2 — Fresh Machine Full Setup (includes 13 curated non-overlapping K-Dense skills)
```powershell
git clone https://github.com/phanngothuan102005-hue/research-paper-studio-CHEM.git "$env:TEMP\rps-chem"
& "$env:TEMP\rps-chem\install.ps1" -TargetWorkspace "D:\path\to\your-project" -Global -WithKDense
Remove-Item -Recurse -Force "$env:TEMP\rps-chem"
```

Then open a **fresh Antigravity conversation** inside `D:\path\to\your-project`.

*(Tip: Pass `-Force` if you want `install.ps1` to overwrite an existing `AGENTS.md` in your project folder.)*

---

## CLI Usage Examples

Run `--help` on any script for full options.

### 1. Export Zotero Library (`.csl.json` → `.ris` + `.bib`)
```powershell
python .agents\skills\research-paper-studio\scripts\export_zotero.py `
  --csl-json refs.csl.json `
  --out-dir zotero_library `
  --basename my_paper_refs
```

### 2. Render Typeset PDF (2-column journal OR 1-column LaTeX-style)
```powershell
# 2-column journal layout
python .agents\skills\research-paper-studio\scripts\render_paper_pdf.py `
  --md paper.md --pdf paper_2col.pdf --layout 2col --toc-image toc_graphic.png

# 1-column continuous report / thesis layout
python .agents\skills\research-paper-studio\scripts\render_paper_pdf.py `
  --md paper.md --pdf paper_1col.pdf --layout 1col
```

### 3. Render Live-Zotero Word Document (`.docx`)
```powershell
python .agents\skills\research-paper-studio\scripts\render_paper_docx.py `
  --md paper.md --docx paper.docx --layout 1col `
  --csl-json refs.csl.json --csl-style acs
```

### 4. Run Automated Manuscript Auditor
```powershell
python .agents\skills\research-paper-studio\scripts\audit_manuscript.py `
  --md paper.md `
  --docx paper.docx `
  --pdf paper_2col.pdf `
  --max-parens-per-100w 2.0 `
  --max-paren-chars 35 `
  --min-fill 78 `
  --render-pages
```

Exits with code `0` when all checks pass and `1` if any prose, jargon, Zotero JSON, vertical table border, leaked `ADDIN ZOTERO_`, or PDF page-fill check fails.

---

## Cài đặt nhanh & sử dụng (Tiếng Việt)

Để đồng bộ nguyên **phong cách viết hàn lâm + quy trình chống AI slop + bộ render PDF/DOCX/Zotero + kiểm tra tự động** sang máy khác, mở PowerShell và chạy:

```powershell
git clone https://github.com/phanngothuan102005-hue/research-paper-studio-CHEM.git "$env:TEMP\rps-chem"
& "$env:TEMP\rps-chem\install.ps1" -TargetWorkspace "D:\thu-muc-de-tai" -Global -WithKDense
Remove-Item -Recurse -Force "$env:TEMP\rps-chem"
```

Cài thư viện Python (nếu máy chưa có):

```powershell
pip install python-docx playwright pymupdf pillow matplotlib
```

*(Nếu máy đã cài sẵn bộ K-Dense thì bỏ cờ `-WithKDense`. Toàn bộ 4 script nằm trong `.agents\skills\research-paper-studio\scripts\`: `export_zotero.py`, `render_paper_pdf.py`, `render_paper_docx.py`, và `audit_manuscript.py` — thêm `--help` để xem đầy đủ tham số.)*
