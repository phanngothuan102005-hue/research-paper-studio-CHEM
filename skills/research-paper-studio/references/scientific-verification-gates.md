# Scientific Verification Gates & Cold-Read Adversarial Review Protocol

Formatting checks alone cannot catch fatal chemistry, physics, math, or citation errors. Before any manuscript passes Step 6, run all 5 deterministic + adversarial layers below.

## Layer 1 — Chemistry & Cheminformatics Invariant Gate (`scripts/verify_chem_invariants.py`)
Run **before** drafting tables or locking candidate molecules:
```bash
uv run --with rdkit python <skill_dir>/scripts/verify_chem_invariants.py \
  --audit-code <scripts_dir> \
  --data-dir <outputs_dir> \
  --manifest chem_manifest.json \
  --live-pubchem \
  --out gates/chem_invariants_audit.json
```
Mandatory invariants enforced:
1. **Exact 27-Character InChIKey Lock:** Every chiral or *cis/trans* candidate must match its exact reference PubChem CID InChIKey (connectivity + stereochemistry block). Custom 3D plane-normal heuristics (e.g., `_ring_trans`) are banned unless backed by exact InChIKey validation.
2. **Achiral Mirror-Image Symmetry Test:** Under achiral force fields (MMFF94s/UFF), `(R)` and `(S)` enantiomers must have identical intramolecular distances (`|d_R - d_S| < 0.02 Å`). Larger gaps are finite conformer-sampling noise, not stereochemical physics.
3. **SMARTS Substitution Topology & Electronic Guard:** Verify ring substitution patterns via SMARTS (e.g., `2,6-dihaloaniline` vs `2,4-dihaloaniline`). Never assign Hammett *para* constants (`sigma_p`) to *ortho* positions (`d == 1`).
4. **Two-Stage Knock-Out Rule:** Apply a hard chemical pass/fail motif filter **before** scoring procurement, cost, or legal/OTC convenience. Non-chemical weights may never rescue a chemically mismatched candidate.
5. **CRM Full-Panel Co-Analyte Audit:** For every certified reference material (e.g., `BOTS-1`, `ERM-*`, `NIST SRM`), record **all** co-certified analytes on the COA, flagging any co-analyte exceeding `10×` the target concentration or overlapping the optical/binding window.
6. **Stale-Artifact Check:** Every `.csv`/`.json` output must be newer than its producer `.py` script.

- `--require-manifest`: fails if `chem_manifest.json` is omitted or empty, preventing silent bypass of InChIKey/SMARTS/CRM checks.

## Layer 2 — Equations, SI Dimensions & Physical-Reality Gate (`scripts/verify_equations_and_units.py`)
```bash
uv run --with pint python <skill_dir>/scripts/verify_equations_and_units.py \
  --md paper.md \
  --spec equations_spec.json \
  --require-full-spec \
  --out gates/equations_units_audit.json
```
Automatically checks `--require-full-spec` (100% of numbered display equations `(1)..(N)` mapped into `pint` tests), **arithmetic sums of every Markdown table ending in `Total` / `Tổng` (`±1.5%` tolerance)**, unit mixing (Rehm–Weller Joules vs eV), missing `10^3` concentration factors (`μg/kg → nM`), radius-vs-diameter confusion in `exp(-βr)`, and internal parameter/geometry contradictions.

For **optical, sensor, and materials manuscripts**, complete this quantitative 4-item falsification checklist before drafting:
1. **Core–Shell Geometry & FRET:** State whether an undoped spacer shell (`5–8 nm`) separates emitter and quencher/acceptor, fraction of dye inside $r < R_0$, and verify **radius $R = D/2$** (never diameter $D$).
2. **Excitation Absorbance & Matrix Autofluorescence:** Compute $A_{\lambda_{\text{ex}}} = \varepsilon_{\lambda_{\text{ex}}} c l$ at the actual excitation wavelength and audit endogenous fluorophores (e.g., NADH, flavins, porphyrins, cellulose at `365 nm`).
3. **Diluted Mass Balance & Endogenous Partitioning:** Include endogenous matrix water volume (e.g., ~`0.74 mL/g` wet muscle) when computing final analyte/surfactant concentrations, plus endogenous lipid/protein partitioning.
4. **Realistic Wet-Lab Timeline:** Separate precursor/material synthesis lead time from rapid assay bench-test execution time.

## Layer 3 — Claim-Level Citation Entailment Gate (`scripts/verify_citation_entailment.py`)
DOI existence checks only prove a paper is real—not that it supports your sentence.
```bash
python <skill_dir>/scripts/verify_citation_entailment.py \
  --md paper.md \
  --csl-json refs.csl.json \
  --fetch-abstracts \
  --entailment entailment_matrix.json \
  --out gates/citation_entailment_audit.json
```
- `--fetch-abstracts` fetches real abstracts live via OpenAlex/CrossRef for any DOI missing an abstract before running context-mismatch checks.
- Populate `entailment_matrix.json` with `(ref, claim, source_excerpt [≥20 chars], verdict: SUPPORTED | EXTRAPOLATED | MISMATCH, explicitly_labeled_analogy)` verified via `citation-checker`.
- Record CRM co-analyte verification under `"crm_audits": {"BOTS-1": {"crm_coanalyte_verified": true, "co_analytes": [...]}}`.
- Cite every named governing regulation/standard (`EU 2021/808`, `ICH Q2(R2)`, `IEC 62471`, `ISO/IEC 17025`, national circulars, `USP <N>`) as a real primary entry in References.

## Layer 4 — Upgraded Automated Auditor (`scripts/audit_manuscript.py`)
Run with `--require-gates` and `--write-receipt` to enforce all 3 scientific gate receipts plus prose, draft-leakage (`v1–v9`, `.csv/.json/.py`, local paths), Abstract word count (`≤ 250w`) and `[TBD]` ban, protocol claim-tone guard, Zotero XML validity, zero vertical borders, PDF page fill (`≥ 78%`), embedded image effective DPI (`≥ 220`), and downscale risk (`scale < 0.55`).

## Layer 5 — Cold-Read Adversarial Reviewer Protocol
On major manuscripts or full revisions, the final reviewer **MUST** run in a fresh conversation/subagent with **strict information isolation**:
- **FORBIDDEN inputs (Round 1):** Do NOT feed the reviewer `DESIGN_DOSSIER.md`, internal scoring memos, or the author's self-audit reports.
- **ALLOWED inputs ONLY:**
  1. The compiled final PDF (and `.md` only if inspecting equations/text extraction).
  2. The actual `.py` calculation scripts behind the numbers.
  3. Live primary lookup access (PubChem, CrossRef, OpenAlex).
- **Mandate:** Act as a hostile Scopus Q1 Reviewer #1 attempting to falsify the manuscript across **8 mandatory axes**:
  1. Structural & synthetic chemistry (exact stereoisomers, substitution patterns, reaction thermodynamics/solvent compatibility).
  2. Core–shell, optical & thermal physics (spacer shells, FRET $R_0$, excitation OD, matrix autofluorescence, conduction vs reaction heat).
  3. 100%-equation SI dimensions, algebra & mass balance (every equation independently re-derived).
  4. Table, prose & figure numeric parity (additive sums, cross-chapter references, geometry offsets vs gaps).
  5. Real matrix, CRM co-analytes & safety/food-regulation boundaries.
  6. Claim-level abstract entailment & primary standard citations.
  7. Statistical power, sample size, control matching & assumption validity.
  8. Layout, anti-split table integrity & print legibility (`≥ 6.5 pt` labels).

*(Note: No automated gate can guarantee 100% zero Major issues on novel research—automated scripts catch deterministic/structural bugs, while **2-pass Cold-Read Adversarial Review + real bench validation** close the remaining domain-reasoning gap.)*
