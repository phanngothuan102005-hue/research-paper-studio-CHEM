# research-paper-studio-CHEM

Reusable, project-agnostic **Antigravity research & manuscript production pipeline** designed for chemistry, materials science, analytical chemistry, and engineering papers.

It pairs a lean always-on rules file (`AGENTS.md`) with the `research-paper-studio` skill and a standalone automated manuscript auditor (`audit_manuscript.py`) so teammates on **any machine** get consistent, publication-grade academic output instead of generic AI slop.

## What Is Included

```text
research-paper-studio-CHEM/
├── AGENTS.md                                          # Always-on guardrails (Clarify-Before-Rewrite, anti-slop, BFD/BioRender, QA gate)
├── install.ps1                                        # One-command Windows PowerShell installer
└── skills/research-paper-studio/
    ├── SKILL.md                                       # 6-step pipeline (2-column journal OR 1-column LaTeX-style continuous report)
    ├── references/
    │   ├── prose-and-anti-slop.md                     # Parenthetical de-bloating examples, typography & layout modes
    │   └── zotero-ooxml-and-figures.md                # Live Zotero OOXML fields + classic BFD & hybrid BioRender standards
    └── scripts/
        └── audit_manuscript.py                        # Generic CLI auditor for Markdown, live-Zotero DOCX, and PDF page fill
```

### Key Features
- **Clarify-Before-Rewrite Gate:** Forces the agent to ask 3–5 focused questions before discarding or rewriting an existing manuscript when you propose a topic or design change.
- **Flexible Layout Modes:** Supports both **2-column journal layouts** (ACS / RSC / Elsevier) and **1-column continuous LaTeX-style reports/theses**.
- **Anti-AI-Slop & Parenthetical Control:** Enforces flowing IMRaD prose, zero bullet lists in Introduction/Discussion, zero internal workflow jargon, zero em-dashes/backticks, `<= 2.0` parentheticals `(...)` per 100 body words, and `0` narrative parenthetical clauses `> 35` characters.
- **Authentic Scientific Figures:** Classic Chemical-Engineering / Materials **Vertical Block Flow Diagrams (BFD)** instead of rounded UI cards, plus label-free pure-white **BioRender-style base art + crisp `>= 300 DPI` vector annotations**.
- **Live Zotero Word Fields & Zero-Fabrication Policy:** Keeps unmeasured values marked `[TBD: metric, unit]` and preserves custom renderers, `ZOTERO_PREF_1` / `ADDIN ZOTERO_ITEM` / `ADDIN ZOTERO_BIBL` fields, OMML equations, and 3-line booktabs tables.
- **Automated Pre-Delivery QA:** Checks prose rules, DOCX zip/Zotero/OMML integrity, and PDF interior page fill (`>= 78%`).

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

## Cài đặt nhanh (Tiếng Việt)

Để đồng bộ nguyên **phong cách viết hàn lâm + quy trình chống AI slop + kiểm tra tự động** sang máy khác, chỉ cần mở PowerShell và chạy 3 dòng:

```powershell
git clone https://github.com/phanngothuan102005-hue/research-paper-studio-CHEM.git "$env:TEMP\rps-chem"
& "$env:TEMP\rps-chem\install.ps1" -TargetWorkspace "D:\thu-muc-de-tai" -Global -WithKDense
Remove-Item -Recurse -Force "$env:TEMP\rps-chem"
```

*(Nếu máy kia đã cài sẵn bộ K-Dense rồi thì bỏ cờ `-WithKDense` là xong.)*

---

## Running the Automated Manuscript Auditor

```powershell
python .agents\skills\research-paper-studio\scripts\audit_manuscript.py `
  --md path\to\paper.md `
  --docx path\to\paper.docx `
  --pdf path\to\paper.pdf `
  --max-parens-per-100w 2.0 `
  --max-paren-chars 35 `
  --min-fill 78 `
  --render-pages
```

Exits with code `0` when all checks pass and `1` if any prose, jargon, Zotero/DOCX integrity, or PDF page-fill check fails. Requires Python 3.10+ (`pymupdf` only if checking `--pdf`).
