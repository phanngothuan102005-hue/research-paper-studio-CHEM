# research-paper-studio-CHEM (v3.1.0)

Reusable, project-agnostic **Antigravity research & manuscript production plugin** designed for chemistry, materials science, analytical chemistry, and engineering papers, technical explainers, and academic theses.

## What's New in v3.1.0
- **Natural S-Flow `2×3` Pipeline Template** (`sample_pipeline_2x3_grid.py`): Row 1 left → right (`1→2→3`), straight vertical drop (`3↓4`), Row 2 right → left (`4→5→6`) — zero awkward reverse Z-lines or diagonal slashes.
- **Hardened 5-Layer Universal Verification Gates:**
  - `verify_chem_invariants.py`: `--require-manifest` enforces exact 27-char InChIKey / SMARTS / CRM co-analyte audit.
  - `verify_equations_and_units.py`: `--require-full-spec` (100% of display equations verified in `pint`) + automatic Markdown **table arithmetic sum checker** (`Total` / `Tổng`).
  - `verify_citation_entailment.py`: `--fetch-abstracts` (live OpenAlex/CrossRef abstracts) + mandatory `source_excerpt` (≥20 chars) per claim.
  - 8-axis **Cold-Read Adversarial Reviewer Protocol** in `references/scientific-verification-gates.md`.
- **3 Official Layout Modes (PDF + Live-Zotero DOCX):**
  - **Mode A (`2col`):** Journal Article (3-line booktabs tables, zero vertical gridlines).
  - **Mode B (`1col`):** Technical Explainer / *Tài liệu giải thích* with optional clickable/Word Table of Contents (`--toc --toc-title "Mục lục"`).
  - **Mode C (`thesis-tdtu`):** Exact **TDTU A4 Thesis / Course Report** (`2.5/2.5/3.0/2.0 cm`, Times New Roman `13 pt`, `1.5×`, `1.27 cm` indent, double-border cover page, lowercase Roman front-matter `MỤC LỤC`/`DANH MỤC HÌNH ẢNH`/`DANH MỤC BẢNG`, Arabic chapters, full-grid **anti-split tables**). Draft & verify in **English first**, then translate/render into `thesis-tdtu`.
- **PDF Renderer Root Fixes:** Fixed `.frac-num`/`.frac-den` Flexbox `<sub>` baseline bug and parenthesized Elsevier DOI anchor truncation.
- **Fail-Open `Stop` QA Hook (`hooks.json`):** Reminds the agent to run `audit_manuscript.py` whenever a `manuscript*.md` was modified recently without a fresh `OVERALL: PASS` receipt. *(macOS/Linux: switch `python` to `python3` in `hooks.json` if needed.)*

## Directory Layout
```text
research-paper-studio/
├── plugin.json
├── hooks.json
├── hooks/scientific_gate_hook.py
├── rules/AGENTS.md (mirrored to AGENTS.md at repo root)
├── install.ps1
└── skills/research-paper-studio/
    ├── SKILL.md
    ├── references/
    │   ├── prose-and-anti-slop.md
    │   ├── zotero-ooxml-and-figures.md
    │   ├── bfd-matplotlib-pattern.md
    │   ├── scientific-verification-gates.md
    │   └── thesis-tdtu-style.md
    ├── samples/
    │   ├── sample_bfd_dual_stream.py
    │   └── sample_pipeline_2x3_grid.py
    └── scripts/
        ├── verify_chem_invariants.py
        ├── verify_equations_and_units.py
        ├── verify_citation_entailment.py
        ├── audit_manuscript.py
        ├── render_paper_pdf.py
        ├── render_paper_docx.py
        └── export_zotero.py
```

## Quick Install (Windows PowerShell)
```powershell
git clone https://github.com/phanngothuan102005-hue/research-paper-studio-CHEM.git "$env:TEMP\rps-chem"
& "$env:TEMP\rps-chem\install.ps1" -TargetWorkspace "D:\path\to\your-project" -Global
Remove-Item -Recurse -Force "$env:TEMP\rps-chem"
```

## CLI Examples
```powershell
# Mode A: 2-col Journal
python scripts/render_paper_pdf.py --md paper.md --pdf paper.pdf --layout 2col
python scripts/render_paper_docx.py --md paper.md --docx paper.docx --layout 2col --csl-json refs.csl.json

# Mode B: 1-col Technical Explainer ("Tài liệu giải thích") with TOC
python scripts/render_paper_pdf.py --md guide.md --pdf guide.pdf --layout 1col --page-size a4 --toc --toc-title "Mục lục"
python scripts/render_paper_docx.py --md guide.md --docx guide.docx --layout 1col --page-size a4 --toc --toc-title "Mục lục"

# Mode C: TDTU Thesis / Course Report (anti-split tables, cover, Roman front-matter, Arabic chapters)
python scripts/render_paper_pdf.py --md thesis.md --pdf thesis.pdf --layout thesis-tdtu --toc
python scripts/render_paper_docx.py --md thesis.md --docx thesis.docx --layout thesis-tdtu --toc --csl-json refs.csl.json --csl-style apa
python scripts/audit_manuscript.py --md thesis.md --docx thesis.docx --pdf thesis.pdf --style-mode thesis-tdtu --require-toc --render-pages
```
