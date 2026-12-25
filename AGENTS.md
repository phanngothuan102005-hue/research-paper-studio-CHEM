# Scientific Research & Manuscript Rules

These rules apply to all research reports, theses, and journal manuscripts.

## 1. Clarify-Before-Rewrite Gate (HARD RULE)
- When the user proposes a topic pivot, product/design shift, structural change, or "new version", **DO NOT** discard existing work or start a brand-new manuscript unprompted.
- Ask **3–5 crisp clarifying questions** first (scope and target reader, kept vs. changed items, layout mode: **2-column journal** vs. **1-column continuous LaTeX-style article**, edit in place vs. branch a new file) and wait for explicit confirmation.

## 2. Preserve Existing Renderers & Grounded Data
- When a workspace already has a Markdown source paired with a custom `.docx`/`.pdf` renderer (or live Zotero Word fields), edit the `.md` source and rebuild through the existing renderer. When starting fresh, use the bundled `render_paper_pdf.py`, `render_paper_docx.py`, and `export_zotero.py` scripts. **Never** overwrite formatted deliverables with an ad-hoc replacement script.
- **Zero fabricated data:** Never invent measurements, statistics, or citations. Mark unmeasured values cleanly as `[TBD: metric, unit]` and keep `[TBD:]` out of Abstracts.

## 3. Mandatory Scientific Verification Gates (HARD RULE)
- **Chemical invariants (`verify_chem_invariants.py`):** Lock exact 27-char InChIKeys against reference CIDs (ban unverified 3D cis/trans heuristics), enforce mirror-image invariance (`|d_R - d_S| < 0.02 Å`) under achiral force fields, never assign Hammett *para* constants to *ortho* sites, apply a hard chemical knock-out filter **before** OTC/cost weighting, and audit **all** co-certified analytes inside every cited CRM.
- **SI dimensions, physics & mass balance (`verify_equations_and_units.py`):** Check every numbered equation's units (no J vs eV mixing, exact `10³` scaling), diluted mass balance (including endogenous matrix water/lipids), and core–shell FRET/tunneling limits using **radius** (`R = D/2`), never diameter `D`. Keep every `.csv/.json` output newer than its producer `.py` script.
- **Claim-level citation entailment (`verify_citation_entailment.py`):** Never settle for DOI existence checks. Verify cited abstracts/methods match the exact manuscript claim, label extrapolations explicitly as analogies, and cite every named governing standard/regulation as a real reference entry.

## 4. Academic Prose & Anti-AI-Slop Standards
- Write flowing academic paragraphs across Abstract, Introduction, Methods, Results and Discussion, and Conclusions. **Zero** bulleted or bold-numbered lists inside Introduction or Results and Discussion.
- **Zero internal workflow jargon** or draft leakage anywhere in prose, headings, captions, tables, headers, or footers (no `Stage 0–4`, `Phase 1/2`, `Gate G1–G7`, `Go/No-Go`, `SOP-0–6`, `pre-experimental`, `dry-run`, `v1–v9`, `Rev. N`, `.csv/.json/.py`, or local file paths).
- **Zero em-dashes (`—`)** in formal prose (hard cap `< 5` only if unavoidable) and **zero inline backticks** (`` ` ``) in prose, headings, tables, or captions. Keep Abstracts `≤ 250` words and hedge unmeasured performance claims in study protocols.
- **Parenthetical budget:** Keep body prose at **`≤ 2.0` parentheticals `(...)` per 100 words** (excluding equation tags `(1)`–`(N)`, tables, figure panel tags `(A)/(B)`, `[TBD: ...]`, and References) and **`0` narrative parenthetical clauses `> 35` characters**.
- Use authentic SI and chemical typography (non-breaking spaces before units), centered numbered display equations followed immediately by italicized *where* clauses, and 3-line booktabs tables (zero vertical gridlines).

## 5. Authentic Scientific Figures & Orthogonal Arrow Routing
- **Three Official Layout Modes:**
  - **Mode A (`2col`):** Journal Article (3-line booktabs tables, zero vertical gridlines).
  - **Mode B (`1col`):** Technical Explainer / *Tài liệu giải thích* (with `--toc` Table of Contents).
  - **Mode C (`thesis-tdtu`):** Academic Thesis / Course Report following TDTU A4 format (`2.5/2.5/3.0/2.0 cm`, Times New Roman `13 pt`, `1.5×`, `1.27 cm` indent, double-border cover, Roman front-matter TOC/LOF/LOT, Arabic chapters). **Always draft and verify scientific content in English first**, then format/translate into `thesis-tdtu`. **Never split short/medium tables across 2 pages** (`cantSplit` + `keepNext` in DOCX, `break-inside: avoid` in PDF; rebalance figure sizes/prose so pages stay balanced at `≥ 78%` fill). See `references/thesis-tdtu-style.md`.
- **Process flowcharts & workflow grids:** Always copy and adapt the bundled templates in `skills/research-paper-studio/samples/` (`sample_bfd_dual_stream.py` and natural S-flow `sample_pipeline_2x3_grid.py`) following `references/bfd-matplotlib-pattern.md`. **BAN** bottom-to-top cross-column arrow jumps, long reverse Z-wraps, diagonal snake wraps, rounded SaaS/UI cards, thick header bars, drop shadows, and `< 6.5 pt` effective printed labels.
- **Conceptual / BioRender-style artwork:** Generate clean label-free pure-white (`#FFFFFF`) base art, then overlay crisp `≥ 300 DPI` RGB vector labels/arrows/structures (zero alpha channel).
- **Layout flexibility:** Match the user's chosen format (**2-column journal** or **1-column continuous LaTeX-style report**), keeping interior pages balanced (`≥ 78%` fill).

## 6. Cold-Read Adversarial Review & Pre-Delivery QA Gate
- On major manuscripts/revisions, the final reviewer **MUST** perform a **cold read** (compiled PDF + `.py` calculation scripts + live PubChem/CrossRef/OpenAlex ONLY — **never** fed the author's design dossier or internal self-audit memos).
- Run `audit_manuscript.py --require-gates --render-pages --write-receipt .audit_receipt.json` and visually inspect changed PDF/DOCX pages rendered as PNGs via `read_file` before reporting completion.
