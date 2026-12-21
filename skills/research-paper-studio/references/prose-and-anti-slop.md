# Academic Prose, Anti-AI-Slop & Layout Mode Guide

## Why Generic AI Drafts Look Like "Slop"
Unconstrained LLMs fall back on bullet lists, em-dash interruptions, inline code backticks, excessive parenthetical stuffing `(...)`, internal project labels (`Stage 3`, `Gate G2`), and inconsistent typography. Every rule below directly counters one of those failure modes.

## Parenthetical De-Bloating Patterns (`≤ 2.0 / 100 words`, `0` clauses `> 35 chars`)

| Bloated Draft (Avoid) | Crisp Journal Prose (Use) |
| :--- | :--- |
| `Compound A (rank #1, composite score 78.0/100; zero structural alerts) outperforms compound B (rank #3, 68.5/100).` | `Compound A ranked first with a composite score of 78.0/100 and zero structural alerts, outperforming compound B at 68.5/100.` |
| `The sensor achieved rapid detection (LOD = 8.4 μg L⁻¹, 5 min, reference bias = 0.39 μg L⁻¹).` | `The sensor achieved an LOD of 8.4 μg L⁻¹ within 5 min, with a reference method bias of 0.39 μg L⁻¹.` |
| `Films dry in an oven (45 °C for 6 h, then 60 °C for 6 h; volatile additives strictly excluded).` | `Films dry in a ventilated oven at 45 °C for 6 h followed by 60 °C for 6 h, excluding volatile additives.` |
| `The selectivity ratio (SR = [TBD: SR]; target ≥ 2.0 for analytes X, Y, and Z) confirms specificity.` | `A selectivity ratio of [TBD: SR], targeting ≥ 2.0 across analytes X, Y, and Z, confirms site specificity.` |
| `Three analytes share a conserved motif (aromatic –OH, secondary β-OH, and protonated amine at pH 5.5–8.5).` | `Three analytes share a conserved motif comprising an aromatic –OH, a secondary β-OH, and a protonated amine across pH 5.5–8.5.` |

**What stays allowed inside `(...)`:**
- Concise first-mention abbreviations: `limit of detection (LOD)`, `selectivity ratio (SR)`, `ambient pressure drying (APD)`.
- Equation numbers `(1)`–`(N)`, figure panel tags `(A)`/`(B)`, and compact unit/ratio tokens where idiomatic.
- Keep prose references clean: write `Section 2.3`, `Scheme 2`, and `Table 1` naturally without stacking nested clauses.

## Anti-AI-Slop Checklist
- **No bulleted/numbered lists** inside Introduction or Results and Discussion.
- **No em-dashes (`—`)** in running prose; use commas, colons, semicolons, or short split sentences.
- **No backticks** (`` ` ``) outside software-code documentation; write `pH 7.4`, `H₂SO₄/H₂O₂`, `μg L⁻¹`, and `Fe₃O₄@SiO₂` directly.
- **No internal workflow tags** (`Stage 0–4`, `Phase 1/2`, `Gate G1–G7`, `Go/No-Go`, `SOP-0–6`, `pre-experimental`, `dry-run`).
- **Equations:** Center each governing equation with right-aligned `(1)`–`(N)`, followed immediately by an italicized *where* ... paragraph defining every symbol and unit.
- **Tables:** 3-line booktabs only (top rule, header rule, bottom rule; zero vertical gridlines).

## Choosing Layout Mode & Bundled Renderers
- **Mode A — 2-Column Journal (ACS / RSC / Elsevier):** Best for journal submissions and compact visual density. Put title, authors, and abstract full-width, body in 2 balanced columns (`8.65–9.5 pt` serif), wide figures/tables with `column-span: all`, and optional TOC graphic via `--toc-image`. Render with `python scripts/render_paper_pdf.py --layout 2col` or `python scripts/render_paper_docx.py --layout 2col`.
- **Mode B — 1-Column Continuous (LaTeX-Style Report / Preprint / Thesis):** Best for standalone reading, advisor drafts, or course/research reports that read top-to-bottom in one stream. Keep generous margins (`0.85–1.0 in`), clean `10–10.5 pt` serif body, centered equations, inline/top-floated figures spanning `80–95%` of text width, and balanced pagination with zero orphaned headings. Render with `python scripts/render_paper_pdf.py --layout 1col` or `python scripts/render_paper_docx.py --layout 1col`.
- **Bibliography sync:** Export `.ris` and `.bib` from verified CSL-JSON using `python scripts/export_zotero.py`, and pass `--csl-json` to `render_paper_docx.py` for live Zotero OOXML fields.
- **Process flowcharts:** Follow `references/bfd-matplotlib-pattern.md` for classic orthogonal BFD diagrams.
