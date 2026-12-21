# Academic Prose, Anti-AI-Slop & Layout Mode Guide

## Why Generic AI Drafts Look Like "Slop"
Unconstrained LLMs fall back on bullet lists, em-dash interruptions, inline code backticks, excessive parenthetical stuffing `(...)`, internal project labels (`Stage 3`, `Gate G2`), and inconsistent typography. Every rule below directly counters one of those failure modes.

## Parenthetical De-Bloating Patterns (`≤ 2.0 / 100 words`, `0` clauses `> 35 chars`)

| Bloated Draft (Avoid) | Crisp Journal Prose (Use) |
| :--- | :--- |
| `Synephrine (rank #1, composite score 78.0/100; zero PAINS or Brenk alerts) outperforms phenylephrine (rank #3, 68.5/100).` | `Synephrine ranked first with a composite score of 78.0/100 and zero PAINS or Brenk alerts, outperforming phenylephrine at 68.5/100.` |
| `The dipstick achieved rapid detection (LOD = 8.4 μg kg⁻¹, 5 min, HPLC mean bias = 0.39 μg kg⁻¹).` | `The dipstick achieved an LOD of 8.4 μg kg⁻¹ within 5 min, with an HPLC mean bias of 0.39 μg kg⁻¹.` |
| `Strips dry in an oven (45 °C for 6 h, then 60 °C for 6 h; hydrophobic silanes strictly excluded).` | `Strips dry in a ventilated oven at 45 °C for 6 h followed by 60 °C for 6 h, excluding hydrophobic silanes.` |
| `The imprinting factor (IF = [TBD: IF]; target ≥ 2.0 for SAL, CLB, and RAC) confirms selectivity.` | `An imprinting factor of [TBD: IF], targeting ≥ 2.0 for SAL, CLB, and RAC, confirms cavity selectivity.` |
| `Three targets share a conserved motif (*para*-phenolic –OH, benzylic β-OH, and monocationic amine at pH 5.5–8.5).` | `Three targets share a conserved motif comprising a *para*-phenolic –OH, a benzylic β-OH, and a monocationic amine across pH 5.5–8.5.` |

**What stays allowed inside `(...)`:**
- Concise first-mention abbreviations: `salbutamol (SAL)`, `imprinting factor (IF)`, `ambient pressure drying (APD)`.
- Equation numbers `(1)`–`(N)`, figure panel tags `(A)`/`(B)`, and compact unit/ratio tokens where idiomatic.
- Keep prose references clean: write `Section 2.3`, `Scheme 2`, and `Table 1` naturally without stacking nested clauses.

## Anti-AI-Slop Checklist
- **No bulleted/numbered lists** inside Introduction or Results and Discussion.
- **No em-dashes (`—`)** in running prose; use commas, colons, semicolons, or short split sentences.
- **No backticks** (`` ` ``) outside software-code documentation; write `pH 7.4`, `APTES/TEOS`, `μg kg⁻¹`, and `R-CDs@SiO₂` directly.
- **No internal workflow tags** (`Stage 0–4`, `Phase 1/2`, `Gate G1–G7`, `Go/No-Go`, `SOP-0–6`, `pre-experimental`, `dry-run`).
- **Equations:** Center each governing equation with right-aligned `(1)`–`(N)`, followed immediately by an italicized `*where* ...` paragraph defining every symbol and unit.
- **Tables:** 3-line booktabs only (top rule, header rule, bottom rule; zero vertical gridlines).

## Choosing Layout Mode
- **Mode A — 2-Column Journal (ACS / RSC / Elsevier):** Best for journal submissions and compact visual density. Put title/authors/abstract full-width, body in 2 balanced columns (`9–9.5 pt` serif), wide figures/tables with `column-span: all`, and TOC graphic at the end (or beside Abstract). Float tall schemes after enough prose so interior pages reach `≥ 78%` fill.
- **Mode B — 1-Column Continuous (LaTeX-Style Report / Preprint / Thesis):** Best for standalone reading, advisor drafts, or course/research reports that read *"top-to-bottom in one stream"*. Keep generous margins (`0.85–1.0 in`), clean `10–10.5 pt` serif body, centered equations, inline/top-floated figures spanning `80–95%` of text width, and balanced pagination with zero orphaned headings.
