---
name: research-paper-studio
description: Use when planning, drafting, revising, formatting, adding live Zotero Word citations, generating scientific figures or flowcharts, or auditing any academic manuscript, research report, or thesis in Markdown, Word (.docx), or PDF.
---

# Research Paper Studio

A domain-agnostic workflow for turning grounded research into publication-grade manuscripts, live-Zotero Word documents, and balanced typeset PDFs without AI slop or silent scientific errors.

**Violating the letter of these rules is violating the spirit of these rules.**

## 6-Step General Pipeline

### 1. Scope & Layout Lock (Never Skip)
Before drafting, pivoting, or rewriting an existing manuscript, ask 3–5 concrete clarifying questions and wait for explicit confirmation:
- Scope, target venue or reader, and language.
- Locked existing sections, methods, and verified references vs. items to change.
- **Layout Mode:**
  - **Mode A (`2col` — Journal Article):** ACS, RSC, or Elsevier style with full-width header/abstract band, balanced 2-column body, wide floats (`column-span: all`), and 3-line booktabs tables.
  - **Mode B (`1col` — Technical Explainer / Tài liệu giải thích):** Single-column readable explanation/tutorial guide with centered title block, optional clickable/Word Table of Contents (`--toc`), numbered equations, and clean float spacing.
  - **Mode C (`thesis-tdtu` — Academic Thesis / Báo cáo học tập TDTU):** Exact A4 TDTU specification (Times New Roman `13 pt`, `1.5×`, `2.5/2.5/3.0/2.0 cm` margins, double-border cover, Roman front-matter TOC/LOF/LOT, Arabic chapters, full-grid **anti-split tables**). **Always draft and verify in English first**, then translate/render into TDTU thesis layout! See `references/thesis-tdtu-style.md`.
- Edit in place vs. branch a new file.

### 2. Mandatory Companion Skill Loading

For each step you execute, **MUST** `read_file` the listed companion `SKILL.md` before starting that step. If a companion skill is not installed in the active environment, continue using the bundled scripts and references without blocking.

| Step | Companion Skills (`MUST read_file` if installed) | Bundled Resources |
| :--- | :--- | :--- |
| **2. Literature & Citations** | `literature-search-openalex`, `pubmed-database`, `literature-search-europepmc`, `literature-search-arxiv`, `paper-search`, `dataset-curator` | `scripts/export_zotero.py` |
| **3. Computation, Validation & Stats** | `analytical-method-validation`, `experimental-design`, `statistical-analysis`, `statistical-power`, `uncertainty-and-units` (plus `cheminformatics-*` / `rdkit-general` for chemistry projects) | `references/scientific-verification-gates.md`, `scripts/verify_chem_invariants.py`, `scripts/verify_equations_and_units.py` |
| **4. Figures & Schemes** | `scientific-schematics`, `scientific-visualization` | `references/zotero-ooxml-and-figures.md`, `references/bfd-matplotlib-pattern.md`, `samples/sample_bfd_dual_stream.py`, `samples/sample_pipeline_2x3_grid.py` |
| **5. Drafting, Layout & Live Zotero** | `scientific-writing`, `venue-templates`, `docx`, `pdf` | `references/prose-and-anti-slop.md`, `scripts/render_paper_pdf.py`, `scripts/render_paper_docx.py`, `scripts/export_zotero.py` |
| **6. QA, Peer Review & Citation Audit** | `peer-review`, `scholar-evaluation`, `citation-checker`, `citation-check-viewer` | `scripts/verify_citation_entailment.py`, `scripts/audit_manuscript.py` |

### 3. Step Requirements
- **Step 2 — Grounded Literature:** Search primary databases before drafting claims. Verify every reference's DOI, authors, year, volume, pages, **and** abstract/methods support for the specific claim. Export reusable `.ris` and `.bib` from verified `.csl.json` using `python <skill_dir>/scripts/export_zotero.py` (run `--help` for flags).
- **Step 3 — Computation, Chemical Invariants & Physics Gates:** Run real calculations or simulations first, then execute Layer 1 (`scripts/verify_chem_invariants.py`) and Layer 2 (`scripts/verify_equations_and_units.py`) per `references/scientific-verification-gates.md`. Lock exact 27-char InChIKeys, enforce hard chemical knock-out before OTC/cost weighting, verify mirror-image enantiomer invariance (`|d_R - d_S| < 0.02 Å`), audit ALL co-certified CRM analytes, and check SI dimensions + diluted mass balance + core–shell FRET radius-vs-diameter + autofluorescence. Mark every unmeasured empirical value as `[TBD: metric, unit]`. Never invent data or leak internal workflow jargon.
- **Step 4 — Authentic Figures & Orthogonal Arrow Routing:** Read `references/zotero-ooxml-and-figures.md` and `references/bfd-matplotlib-pattern.md` before building figures. **Copy and adapt** the bundled runnable templates instead of improvising arrow geometry:
  - Dual-stream fabrication/triage process BFD: `samples/sample_bfd_dual_stream.py` (parallel top-to-bottom streams converging via horizontal collector bus; symmetric 4-way diamond fan-out; **zero** bottom-to-top cross-column jumps).
  - Multi-step workflow grid: `samples/sample_pipeline_2x3_grid.py` (natural S-flow: Row 1 `1 → 2 → 3` left → right, straight vertical drop `3 ↓ 4`, Row 2 `4 → 5 → 6` right → left; **zero** long reverse Z-arrows or diagonal slashes).
  Ensure effective printed label size `≥ 6.5 pt`, `format=PNG`, `mode=RGB`, `min-dpi=300`, zero alpha channel.
- **Step 5 — Drafting & Rendering:** Read `references/prose-and-anti-slop.md` before editing prose. Keep a **single Markdown source of truth** separate from renderers. Never replace an existing formatted renderer with an ad-hoc `python-docx` script. Enforce continuous prose, `0` em-dashes, `0` backticks, `0` draft/file leaks (`v1–v9`, `.csv/.json/.py`, local paths), Abstract `≤ 250` words with zero `[TBD:]`, `0` Intro/R&D lists, `≤ 2.0` parentheticals per 100 body words, `0` narrative parentheticals `> 35` chars, centered numbered equations with italicized *where* clauses, hedged claim tone on protocols, and 3-line booktabs tables (zero vertical borders). Compile via:
  - `python <skill_dir>/scripts/render_paper_pdf.py` (supports `--layout {2col,1col,thesis-tdtu}`, `--toc`, `--toc-title`)
  - `python <skill_dir>/scripts/render_paper_docx.py` (live Zotero OOXML, OMML equations, `--layout {1col,2col,thesis-tdtu}`, `--toc`, anti-split tables)
- **Step 6 — Pre-Delivery QA & 5-Layer Verification Gate:** Run all 3 verification gates, then run `audit_manuscript.py` with `--require-gates --render-pages --write-receipt` and inspect every rendered page PNG with `read_file`:
  ```bash
  python <skill_dir>/scripts/verify_citation_entailment.py --md paper.md --csl-json refs.csl.json --entailment entailment_matrix.json --out gates/citation_entailment_audit.json
  python <skill_dir>/scripts/audit_manuscript.py --md paper.md --docx paper.docx --pdf paper.pdf --figures-dir figures --gates-dir gates --require-gates --render-pages --write-receipt .audit_receipt.json
  ```
  Run `--help` for threshold flags. Fix every failure before reporting completion.

### 4. Cold-Read Adversarial Reviewer Separation
On major manuscripts or full revisions, the authoring pass **MUST NOT** self-certify completion. Launch a fresh, isolated reviewer pass (see `references/scientific-verification-gates.md` Layer 5):
- **DO NOT** pass `DESIGN_DOSSIER.md`, author justifications, or internal QA summaries to the reviewer in Round 1.
- Pass **only** the compiled PDF, the `.py` calculation scripts, and live PubChem/CrossRef/OpenAlex lookup access.
- Require falsification across chemistry, physics/optics, SI dimensions/mass balance, CRM/matrix/safety, claim-level citation entailment, and editorial hygiene, plus `read_file` inspection of changed PNG pages before delivery.

## Anti-Rationalization Table

| Excuse | Reality |
| :--- | :--- |
| "Deadline is tight; I'll skip clarifying questions and rewrite now." | Rewriting on an assumed layout or scope wastes far more time than 3–5 crisp questions. Ask first. |
| "I'll write a quick custom 3D cis/trans check instead of checking PubChem InChIKey." | Plane-normal heuristics silently misclassify chair conformers (e.g., `cis` vs `trans`). Lock exact 27-char InChIKeys. |
| "All DOIs resolve on CrossRef, so the citations are verified." | Real DOIs can still be off-domain mismatches (e.g., catalysis cited for food matrix). Run `verify_citation_entailment.py` + `citation-checker`. |
| "The internal dossier already matches the manuscript CSVs." | That is an echo-chamber check, not verification. Audit the `.py` code invariants, SI dimensions, and run a cold-read reviewer. |
| "I'll improvise flowchart arrows from the bottom of column 1 up to column 2." | Cross-column jumps look broken. Copy `samples/sample_bfd_dual_stream.py` or `samples/sample_pipeline_2x3_grid.py`. |
| "I'll write a quick one-off `python-docx` script to regenerate the file." | Ad-hoc scripts wipe live Zotero OOXML fields, OMML math, and booktabs styling. Edit `.md` and use the existing renderer or `scripts/render_paper_docx.py`. |
| "The script exited 0, so skipping PDF/PNG visual inspection is fine." | Automated checks cannot catch clipped labels, colliding arrows, or ugly equation wrapping. Render and `read_file` every changed page PNG. |
| "I'll put a realistic placeholder number and flag it later." | Fabricated numbers propagate into tables, abstracts, and conclusions. Write `[TBD: metric, unit]` every time. |
| "My edits are minor, so I'm following the spirit of the rules." | Violating the letter of these rules is violating the spirit of these rules. Run the gate. |

## Red Flags — STOP and Follow the Pipeline

- Drafting or overwriting an existing paper before asking Step 1 clarifying questions
- Passing an author dossier to the final reviewer instead of running a cold-read PDF + code audit
- Running cheminformatics scripts without exact InChIKey locks, mirror-symmetry tests, or hard chemical knock-out gates
- Writing equations without `verify_equations_and_units.py` or citing CRMs without auditing all co-certified analytes
- Drawing bottom-to-top cross-column flowchart arrows, diagonal snake wraps, rounded UI cards, or `< 6.5 pt` print labels
- Creating an ad-hoc `python-docx` generator instead of preserving the renderer or using `scripts/render_paper_docx.py`
- Skipping `audit_manuscript.py --require-gates --render-pages` or skipping `read_file` inspection of rendered PNGs
- Typing estimated, typical, or `[PLACEHOLDER]` numbers instead of `[TBD: metric, unit]`
- Embedding bullet lists, em-dashes, backticks, draft tags (`v2/v3`, `.csv/.json`), or `Stage/Phase/Gate/SOP/dry-run` labels in formal prose

**Any red flag means: STOP, return to the violated step, and fix it before proceeding.**

## Sharing Across Machines
Share the entire plugin folder (`plugin.json`, `rules/AGENTS.md`, `hooks.json`, `hooks/`, `skills/research-paper-studio/` including `scripts/`, `references/`, and `samples/`) so every teammate inherits the exact verification gates, Stop hook, and canonical BFD/pipeline templates.
