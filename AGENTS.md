---
description: General scientific research, clarify-before-rewrite, academic prose, authentic figure, and Zotero-safe QA rules.
---

# Scientific Research & Manuscript Rules

These rules apply to all research reports, theses, and journal manuscripts in this workspace.

## 1. Clarify-Before-Rewrite Gate (HARD RULE)
- When the user proposes a topic pivot, product/design shift, structural change, or "new version", **DO NOT** discard existing work or start a brand-new manuscript unprompted.
- Ask **3–5 crisp clarifying questions** first (scope and target reader, kept vs. changed items, layout mode: **2-column journal** vs. **1-column continuous LaTeX-style article**, edit in place vs. branch a new file) and wait for explicit confirmation.

## 2. Preserve Existing Renderers & Grounded Data
- When a workspace already has a Markdown source paired with a custom `.docx`/`.pdf` renderer (or live Zotero Word fields), edit the `.md` source and rebuild through the existing renderer. When starting fresh, use the bundled `render_paper_pdf.py`, `render_paper_docx.py`, and `export_zotero.py` scripts. **Never** overwrite formatted deliverables with an ad-hoc replacement script.
- **Zero fabricated data:** Never invent measurements, statistics, or citations. Mark unmeasured values cleanly as `[TBD: metric, unit]` and verify every cited reference DOI/metadata before citing.

## 3. Academic Prose & Anti-AI-Slop Standards
- Write flowing academic paragraphs across Abstract, Introduction, Methods, Results and Discussion, and Conclusions. **Zero** bulleted or bold-numbered lists inside Introduction or Results and Discussion.
- **Zero internal workflow jargon** anywhere in prose, headings, captions, tables, headers, or footers (no `Stage 0–4`, `Phase 1/2`, `Gate G1–G7`, `Go/No-Go`, `SOP-0–6`, `pre-experimental`, `dry-run`).
- **Zero em-dashes (`—`)** in formal prose (hard cap `< 5` only if unavoidable) and **zero inline backticks** (`` ` ``) in prose, headings, tables, or captions.
- **Parenthetical budget:** Keep body prose at **`≤ 2.0` parentheticals `(...)` per 100 words** (excluding equation tags `(1)`–`(N)`, tables, figure panel tags `(A)/(B)`, `[TBD: ...]`, and References) and **`0` narrative parenthetical clauses `> 35` characters**. Unpack long parentheticals into commas, semicolons, colons, or concise split sentences.
- Use authentic SI and chemical typography (non-breaking spaces before units), centered numbered display equations followed immediately by italicized *where* clauses, and 3-line booktabs tables (zero vertical gridlines).

## 4. Authentic Scientific Figures & Balanced Layout
- **Process flowcharts:** Use classic Chemical-Engineering / Materials vertical Block Flow Diagram (BFD) grammar (sharp rectangles, ovals, parallelograms, diamonds; thin `0.9–1.0 pt` black borders; restrained pastel fills; left feeds; right conditions; recycle loops; see `references/bfd-matplotlib-pattern.md`). **No** rounded SaaS/UI cards, thick header bars, or drop shadows.
- **Conceptual / BioRender-style artwork:** Generate clean label-free pure-white (`#FFFFFF`) base art, then overlay crisp `≥ 300 DPI` vector labels/arrows/structures. Check chemical structures bond-by-bond.
- **Layout flexibility:** Match the user's chosen format (**2-column journal** or **1-column continuous LaTeX-style report**). In both modes, use float-style figure placement so interior pages stay balanced without giant blank gaps (`≥ 78%` fill on interior pages).

## 5. Mandatory Pre-Delivery QA Gate
- Run `audit_manuscript.py` from the `research-paper-studio` skill on modified manuscripts and visually inspect changed PDF/DOCX pages rendered as PNGs via `read_file` before reporting completion.
