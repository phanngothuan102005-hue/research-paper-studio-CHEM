---
name: research-paper-studio
description: Use when planning, drafting, revising, formatting, adding live Zotero Word citations, generating scientific figures or flowcharts, or auditing any academic manuscript, research report, or thesis in Markdown, Word (.docx), or PDF.
---

# Research Paper Studio

A domain-agnostic workflow for turning grounded research into publication-grade manuscripts, live-Zotero Word documents, and balanced typeset PDFs without AI slop.

**Violating the letter of these rules is violating the spirit of these rules.**

## 6-Step General Pipeline

### 1. Scope & Layout Lock (Never Skip)
Before drafting, pivoting, or rewriting an existing manuscript, ask 3–5 concrete clarifying questions and wait for explicit confirmation:
- Scope, target venue or reader, and language.
- Locked existing sections, methods, and verified references vs. items to change.
- **Layout Mode:**
  - **Mode A (2-Column Journal):** ACS, RSC, or Elsevier style with full-width header/abstract band, balanced 2-column body, and wide floats (`column-span: all`).
  - **Mode B (1-Column Continuous / LaTeX-Style):** Single-column top-to-bottom flow with centered title block, indented Abstract, numbered equations, booktabs tables, and clean float spacing.
- Edit in place vs. branch a new file.

### 2. Mandatory Companion Skill Loading

For each step you execute, **MUST** `read_file` the listed companion `SKILL.md` before starting that step. If a companion skill is not installed in the active environment, continue using the bundled scripts and references without blocking.

| Step | Companion Skills (`MUST read_file` if installed) | Bundled Resources |
| :--- | :--- | :--- |
| **2. Literature & Citations** | `literature-search-openalex`, `pubmed-database`, `literature-search-europepmc`, `literature-search-arxiv`, `paper-search`, `dataset-curator` | `scripts/export_zotero.py` |
| **3. Computation, Validation & Stats** | `analytical-method-validation`, `experimental-design`, `statistical-analysis`, `statistical-power`, `uncertainty-and-units` (plus `cheminformatics-*` / `rdkit-general` for chemistry projects) | — |
| **4. Figures & Schemes** | `scientific-schematics`, `scientific-visualization` | `references/zotero-ooxml-and-figures.md`, `references/bfd-matplotlib-pattern.md` |
| **5. Drafting, Layout & Live Zotero** | `scientific-writing`, `venue-templates`, `docx`, `pdf` | `references/prose-and-anti-slop.md`, `scripts/render_paper_pdf.py`, `scripts/render_paper_docx.py`, `scripts/export_zotero.py` |
| **6. QA, Peer Review & Citation Audit** | `peer-review`, `scholar-evaluation`, `citation-checker`, `citation-check-viewer` | `scripts/audit_manuscript.py` |

### 3. Step Requirements
- **Step 2 — Grounded Literature:** Search primary databases before drafting claims. Verify every reference's DOI, authors, year, volume, and pages. Export reusable `.ris` and `.bib` from verified `.csl.json` using `python <skill_dir>/scripts/export_zotero.py` (run `--help` for flags).
- **Step 3 — Computation & Validation:** Run real calculations or simulations first. Audit methods against governing frameworks (e.g., ICH Q2(R2)/Q14, ISO/IEC 17025, GUM). Mark every unmeasured empirical value as `[TBD: metric, unit]`. Never invent data or leak internal workflow jargon.
- **Step 4 — Authentic Figures:** Read `references/zotero-ooxml-and-figures.md` before building figures. Process flowcharts **MUST** use classic Chemical-Engineering Vertical BFD grammar via `references/bfd-matplotlib-pattern.md`. Conceptual artwork uses label-free pure `#FFFFFF` base art overlaid with `≥ 300 DPI` RGB vector annotations. Verify PNGs (`format=PNG`, `mode=RGB`, `min-dpi=300`, no alpha).
- **Step 5 — Drafting & Rendering:** Read `references/prose-and-anti-slop.md` before editing prose. Keep a **single Markdown source of truth** separate from renderers. Never replace an existing formatted renderer with an ad-hoc `python-docx` script. Enforce continuous prose, `0` em-dashes, `0` backticks, `0` Intro/R&D lists, `≤ 2.0` parentheticals per 100 body words, `0` narrative parentheticals `> 35` chars, centered numbered equations with italicized *where* clauses, and 3-line booktabs tables (zero vertical borders). Compile via:
  - `python <skill_dir>/scripts/render_paper_pdf.py` (supports `--layout {2col,1col}`; run `--help`)
  - `python <skill_dir>/scripts/render_paper_docx.py` (live Zotero OOXML, OMML equations, `--layout {1col,2col}`; run `--help`)
- **Step 6 — Pre-Delivery QA Gate:** Run the auditor and inspect every rendered page PNG with `read_file`:
  ```bash
  python <skill_dir>/scripts/audit_manuscript.py --md paper.md --docx paper.docx --pdf paper.pdf --render-pages
  ```
  Run `--help` for threshold flags. Fix every failure (prose bloat, jargon, low interior page fill, invalid Zotero JSON, vertical table borders, leaked `ADDIN ZOTERO_`) before reporting completion.

### 4. Author vs. Independent Reviewer Separation
On major manuscripts or full revisions, the authoring pass **MUST NOT** self-certify completion. Run an **independent review pass** (a separate review turn or fresh subagent) that executes `peer-review`, `citation-checker` + `citation-check-viewer` (when references/claims changed), `python <skill_dir>/scripts/audit_manuscript.py --render-pages`, and `read_file` visual inspection of every changed PNG page before delivery.

## Anti-Rationalization Table

| Excuse | Reality |
| :--- | :--- |
| "Deadline is tight; I'll skip clarifying questions and rewrite now." | Rewriting on an assumed layout or scope wastes far more time than 3–5 crisp questions. Ask first. |
| "I'll write a quick one-off `python-docx` script to regenerate the file." | Ad-hoc scripts wipe live Zotero OOXML fields, OMML math, and booktabs styling. Edit `.md` and use the existing renderer or `scripts/render_paper_docx.py`. |
| "The script exited 0, so skipping PDF/PNG visual inspection is fine." | Automated checks cannot catch clipped labels, colliding arrows, or ugly equation wrapping. Render and `read_file` every changed page PNG. |
| "Rounded SaaS/UI cards look cleaner than a classic BFD flowchart." | Journal reviewers reject UI cards as AI slop. Use orthogonal classic BFD geometry from `references/bfd-matplotlib-pattern.md`. |
| "I'll put a realistic placeholder number and flag it later." | Fabricated numbers propagate into tables, abstracts, and conclusions. Write `[TBD: metric, unit]` every time. |
| "This companion skill is slow; I'll just rely on memory." | Memory hallucinates formatting, statistics, and validation rules. Call `read_file` on installed companion skills before the step. |
| "My edits are minor, so I'm following the spirit of the rules." | Violating the letter of these rules is violating the spirit of these rules. Run the gate. |

## Red Flags — STOP and Follow the Pipeline

- Drafting or overwriting an existing paper before asking Step 1 clarifying questions
- Creating an ad-hoc `python-docx` generator instead of preserving the renderer or using `scripts/render_paper_docx.py`
- Skipping `audit_manuscript.py --render-pages` or skipping `read_file` inspection of rendered PNGs
- Drawing rounded cards, thick colored header bars, or drop shadows in process flowcharts
- Typing estimated, typical, or `[PLACEHOLDER]` numbers instead of `[TBD: metric, unit]`
- Skipping an independent reviewer pass on a major manuscript or full revision
- Embedding bullet lists, em-dashes, backticks, or `Stage/Phase/Gate/SOP/dry-run` labels in formal prose

**Any red flag means: STOP, return to the violated step, and fix it before proceeding.**

## Sharing Across Machines
Share the workspace root containing `AGENTS.md`, `.agents/skills/` (including `research-paper-studio/`), the project's `.md` source, renderer scripts, figure assets, and exported `.csl.json`/`.ris`/`.bib` library files.
