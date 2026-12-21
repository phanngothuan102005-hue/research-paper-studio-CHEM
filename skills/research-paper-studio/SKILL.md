---
name: research-paper-studio
description: >-
  Project-agnostic end-to-end scientific research and manuscript production
  pipeline supporting both 2-column journal layouts (ACS/RSC/Elsevier) and
  1-column continuous LaTeX-style reports or theses. Use when planning,
  drafting, revising, formatting, adding live Zotero Word fields, creating
  authentic BFD/BioRender scientific schemes, or auditing any academic paper.
---

# Research Paper Studio

A reusable, domain-independent workflow for turning grounded research into publication-grade manuscripts, editable live-Zotero Word documents, and balanced typeset PDFs without AI slop.

## Companion Skills (Use Without Duplicating)
- **Writing & Review:** `scientific-writing`, `venue-templates`, `docx`, `pdf`, `peer-review`, `scholar-evaluation`
- **Analytical & Stats:** `analytical-method-validation`, `experimental-design`, `statistical-analysis`, `statistical-power`, `uncertainty-and-units`
- **Figures & Literature:** `scientific-schematics`, `scientific-visualization`, plus installed `chemistry` / `scientific-literature` plugins (`citation-checker`, `citation-check-viewer`, `dataset-curator`)

## 6-Step General Pipeline

### 1. Scope & Layout Lock (Never Skip)
Before drafting or modifying an existing paper on a major change, ask 3–5 concrete questions:
- Scope, target venue/reader, and language.
- Which existing sections, chemistry/methods, and verified references stay locked vs. change.
- **Layout Mode:**
  - **Mode A (2-Column Journal):** ACS, RSC, or Elsevier style with full-width header/TOC graphic, balanced 2-column body, and `column-span: all` wide floats.
  - **Mode B (1-Column Continuous / LaTeX-Style):** Single-column top-to-bottom flow with Abstract, IMRaD sections, numbered equations, booktabs tables, and clean float spacing.
- Edit in place vs. branch a new file.

### 2. Grounded Literature & Reference Verification
- Search primary databases (OpenAlex, PubMed, Europe PMC, arXiv) before drafting claims.
- Verify every reference's DOI, authors, year, volume, and pages against authoritative metadata.
- Export reusable library files (`.ris`, `.bib`, `.csl.json`) so citations stay synchronized across Word/Zotero and PDF.

### 3. Computation, Methodology & Validation Audit
- Run real domain calculations/simulations first (e.g., cheminformatics, modeling, power calculations, uncertainty budgets).
- Audit methods and statistics against governing frameworks (e.g., ICH Q2(R2)/Q14, ISO/IEC 17025, GUM).
- Mark every unmeasured empirical value as `[TBD: metric, unit]`. Never fabricate data or leak internal workflow jargon (`Stage/Phase/Gate/Go/No-Go/SOP/dry-run`).

### 4. Authentic Figures & Schemes
Read [zotero-ooxml-and-figures.md](./references/zotero-ooxml-and-figures.md) before creating diagrams:
- Process flowcharts → **Classic Chemical-Engineering Vertical BFD** (no SaaS/UI cards).
- Visual workflows / mechanisms → **Label-free pure-white AI/illustration base art + `≥ 300 DPI` vector annotations & exact chemical structures**.
- Quantitative plots → Harmonized sans-serif typography, colorblind-safe palettes, `≥ 300 DPI`, RGB opaque `#FFFFFF`.

### 5. Academic Drafting, Live Zotero Word & Typeset PDF
Read [prose-and-anti-slop.md](./references/prose-and-anti-slop.md) before editing prose:
- Maintain a **single Markdown source of truth** separated from `.py` renderers. Never replace an existing formatted renderer with an ad-hoc script.
- Enforce continuous academic prose, `0` em-dashes, `0` backticks, `0` Intro/R&D lists, **`≤ 2.0` parentheticals `(...)` per 100 body words**, **`0` narrative parenthetical clauses `> 35` chars**, centered numbered equations with italicized *where* clauses, and 3-line booktabs tables.
- Embed live Zotero OOXML fields (`ZOTERO_PREF_1`, `ADDIN ZOTERO_ITEM CSL_CITATION`, `ADDIN ZOTERO_BIBL CSL_BIBLIOGRAPHY`) when producing editable Word deliverables.
- Use float-style figure placement relative to prose so interior pages never suffer large blank canyons.

### 6. Mandatory Pre-Delivery QA Gate
Run the generic audit script:
```bash
python <skill_dir>/scripts/audit_manuscript.py \
  --md path/to/paper.md \
  --pdf path/to/paper.pdf \
  --docx path/to/paper.docx \
  --max-parens-per-100w 2.0 \
  --max-paren-chars 35 \
  --min-fill 78 \
  --render-pages
```
Fix every reported failure (prose bloat, internal jargon, low-fill interior page, broken Zotero `fldChar`), visually inspect rendered PNGs via `read_file`, run `peer-review` / `scholar-evaluation` on major drafts, and run `citation-checker` + `citation-check-viewer` whenever cited claims or references change.

## Sharing Across Machines
To replicate exact style, guardrails, and output quality on another machine, share the workspace root containing `AGENTS.md`, `.agents/skills/` (including `research-paper-studio/`), the project's `.md` source, renderer scripts, figure assets, and exported Zotero library files.
