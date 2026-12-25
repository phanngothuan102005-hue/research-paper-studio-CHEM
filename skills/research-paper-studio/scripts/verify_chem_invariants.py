"""Layer 1 Deterministic Gate: Chemistry & Cheminformatics Invariants.

Catches silent scientific/coding bugs BEFORE any screening table enters a manuscript:
  1. Custom 3D stereoisomer heuristics (e.g., plane-normal cis/trans voting) without InChIKey lock.
  2. Hammett functions assigning para constants (sp / sigma_p) to ortho positions (d == 1).
  3. Achiral force-field (MMFF/UFF) conformer comparisons between enantiomers (R vs S)
     without enforcing mirror-image symmetry (|d_R - d_S| < 0.02 A).
  4. Weighted multi-criteria scoring mixing chemical similarity with legal/OTC/cost weights
     without a preceding hard chemical knock-out filter.
  5. Diverging hardcoded cLogP / physicochemical constants across scripts.
  6. Stale generated .csv / .json outputs older than .py calculation scripts.
  7. Optional RDKit + manifest checks: exact 27-char InChIKey (optional live PubChem check),
     required/forbidden SMARTS substitution topology, and CRM co-analyte panel audit.

Exits 0 on PASS, 1 on FAIL.
"""
from __future__ import annotations

import argparse
import ast
import datetime as dt
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


def _finding(severity: str, rule: str, location: str, message: str) -> dict[str, str]:
    return {
        "severity": severity,
        "rule": rule,
        "location": location,
        "message": message,
    }


def _iter_py_files(paths: list[Path]) -> list[Path]:
    out: list[Path] = []
    for p in paths:
        if p.is_file() and p.suffix == ".py":
            out.append(p)
        elif p.is_dir():
            out.extend(sorted(p.rglob("*.py")))
    # Deduplicate preserving order
    seen: set[Path] = set()
    uniq: list[Path] = []
    for p in out:
        rp = p.resolve()
        if rp not in seen:
            seen.add(rp)
            uniq.append(p)
    return uniq


def _audit_python_file(py_path: Path, findings: list[dict[str, str]], clogp_registry: dict[str, list[tuple[str, float]]]) -> None:
    try:
        src = py_path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        findings.append(_finding("FAIL", "read_error", str(py_path), f"Cannot read script: {exc}"))
        return

    try:
        tree = ast.parse(src, filename=str(py_path))
    except SyntaxError as exc:
        findings.append(_finding("WARN", "syntax_parse", str(py_path), f"AST parse failed at L{exc.lineno}: {exc.msg}"))
        tree = None

    has_inchikey_lock = bool(re.search(r"MolToInchiKey|InChIKey|inchikey", src, re.IGNORECASE))
    lines = src.splitlines()

    # Check 1: Custom 3D cis/trans plane-normal heuristic without InChIKey lock
    if re.search(r"def\s+_?(?:ring_trans|is_trans|is_cis|check_cis_trans)\b", src, re.IGNORECASE) or (
        re.search(r"opposite faces|mean plane|ring.*plane", src, re.IGNORECASE)
        and re.search(r"\bvotes\b|\bdot\(", src)
    ):
        if not has_inchikey_lock:
            findings.append(_finding(
                "FAIL",
                "custom_stereo_heuristic",
                str(py_path),
                "Custom 3D stereoisomer heuristic (e.g., _ring_trans / plane-normal voting) found without exact 27-char InChIKey lock against PubChem/reference CID.",
            ))
        else:
            findings.append(_finding(
                "WARN",
                "custom_stereo_heuristic",
                str(py_path),
                "Custom 3D stereoisomer heuristic detected alongside InChIKey reference; verify every stereoisomer matches full 27-char InChIKey.",
            ))

    # Check 2: Hammett ortho=para bug (d == 2 -> sm else sp without explicit d == 1 handling)
    for m in re.finditer(r"def\s+(\w*hammett\w*)\s*\([^)]*\):([\s\S]{0,1800}?)(?=\ndef\s|\nclass\s|\nif\s+__name__|\Z)", src, re.IGNORECASE):
        fn_name = m.group(1)
        body = m.group(2)
        uses_else_sp = bool(re.search(r"if\s+\w+\s*==\s*2\s+else\s+(?:sp|sigma_p|s_p)\b", body))
        uses_if_else_sp = bool(re.search(r"if\s+\w+\s*==\s*2\s*:[\s\S]{0,120}\b(?:sm|sigma_m)\b[\s\S]{0,120}else\s*:[\s\S]{0,80}\b(?:sp|sigma_p)\b", body))
        handles_ortho = bool(re.search(r"(?:==\s*1|ortho|sigma_o|\bso\b)", body, re.IGNORECASE))
        if (uses_else_sp or uses_if_else_sp) and not handles_ortho:
            lineno = src[:m.start()].count("\n") + 1
            findings.append(_finding(
                "FAIL",
                "hammett_ortho_as_para",
                f"{py_path}:{lineno} ({fn_name})",
                f"Function '{fn_name}' assigns meta (sm) for d==2 and para (sp) in the else branch without excluding ortho (d==1). Ortho substituents cannot use para Hammett sigma_p blindly.",
            ))

    # Check 3: Achiral FF (MMFF/UFF) enantiomer comparison without mirror-symmetry check
    uses_achiral_ff = bool(re.search(r"\b(?:MMFFOptimizeMolecule|MMFFGetMoleculeProperties|UFFOptimizeMolecule)\b", src))
    compares_enantiomers = bool(
        re.search(r"['\"]?\(R\)-|['\"]?\(S\)-|_R\b.*_S\b|enantiomer", src, re.IGNORECASE)
        and re.search(r"ETKDG|EmbedMultipleConfs", src)
    )
    has_mirror_test = bool(re.search(r"mirror|reflect|enantiomer_sym|abs\(.*R.*-.*S.*\)\s*<\s*0?\.0[125]", src, re.IGNORECASE))
    if uses_achiral_ff and compares_enantiomers and not has_mirror_test:
        findings.append(_finding(
            "FAIL",
            "achiral_ff_enantiomer_sampling",
            str(py_path),
            "Script embeds/optimizes (R)/(S) enantiomers with an achiral force field (MMFF/UFF) without a mirror-image invariance assertion (|d_R - d_S| < 0.02 A). Finite conformer sampling produces fake R/S geometric differences.",
        ))

    # Check 4: Weighted MC/composite scoring mixing chemical similarity + legal/OTC/cost without hard chemical knockout
    mixes_procure_weights = bool(
        re.search(r"legal_score|C9_Legal|otc|procure_score|C10_Procure", src, re.IGNORECASE)
        and re.search(r"Composite|weight|Dirichlet|Sim2D|Sim3D|Pharm", src, re.IGNORECASE)
    )
    has_hard_knockout = bool(re.search(
        r"hard_knockout|chem_knockout|pharmacophore_pass|mandatory_motif|knockout_gate|require_smarts",
        src,
        re.IGNORECASE,
    ))
    if mixes_procure_weights and not has_hard_knockout:
        findings.append(_finding(
            "FAIL",
            "missing_hard_chem_knockout",
            str(py_path),
            "Multi-criteria scoring combines chemical/pharmacophore similarity with legal/OTC/procurement weights without an explicit preceding hard chemical knock-out gate (stage 1 pass/fail motif filter).",
        ))

    # Check 5: Hardcoded cLogP / logP constant parity across scripts
    for idx, line in enumerate(lines, 1):
        m = re.match(r"^\s*([A-Z][A-Z0-9_]*LOGP)\s*=\s*(-?\d+(?:\.\d+)?)\b", line)
        if m:
            key = m.group(1).upper()
            val = float(m.group(2))
            clogp_registry.setdefault(key, []).append((f"{py_path}:{idx}", val))

    # Silence unused variable warning if AST parsed cleanly
    _ = tree


def _check_stale_outputs(code_files: list[Path], data_dirs: list[Path], findings: list[dict[str, str]]) -> None:
    if not code_files:
        return
    # Group code files by immediate parent directory to avoid unrelated cross-folder noise
    code_by_dir: dict[Path, list[Path]] = {}
    for cf in code_files:
        code_by_dir.setdefault(cf.parent.resolve(), []).append(cf)

    checked_pairs: set[tuple[Path, Path]] = set()
    for d in data_dirs:
        if not d.exists():
            continue
        out_files = [
            p for p in sorted(d.rglob("*"))
            if p.is_file()
            and p.suffix.lower() in (".csv", ".json")
            and "audit" not in p.name.lower()
            and "manifest" not in p.name.lower()
            and "raw_evidence" not in str(p).lower()
        ]
        for out_f in out_files:
            # Compare against scripts in the same directory only (deterministic direct producer heuristic)
            producers = code_by_dir.get(out_f.parent.resolve(), [])
            if not producers:
                continue
            newest_py = max(producers, key=lambda p: p.stat().st_mtime)
            pair = (newest_py.resolve(), out_f.resolve())
            if pair in checked_pairs:
                continue
            checked_pairs.add(pair)
            delta_s = newest_py.stat().st_mtime - out_f.stat().st_mtime
            if delta_s > 2.0:
                findings.append(_finding(
                    "FAIL",
                    "stale_artifact",
                    str(out_f),
                    f"Output '{out_f.name}' is older than script '{newest_py.name}' by {delta_s:.1f} s; re-run script to prevent stale data leakage.",
                ))


def _fetch_pubchem_inchikey(cid: int | str) -> str | None:
    url = f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/{cid}/property/InChIKey/JSON"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "research-paper-studio-gate/3.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            props = data.get("PropertyTable", {}).get("Properties", [])
            if props:
                return str(props[0].get("InChIKey", "")).strip()
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
        return None
    return None


def _audit_manifest(manifest_path: Path, live_pubchem: bool, findings: list[dict[str, str]]) -> bool:
    rdkit_available = False
    Chem = None
    try:
        from rdkit import Chem as _Chem  # type: ignore
        Chem = _Chem
        rdkit_available = True
    except ImportError:
        findings.append(_finding(
            "WARN",
            "rdkit_unavailable",
            str(manifest_path),
            "RDKit is not installed in this Python interpreter; run via `uv run --with rdkit ...` to enable SMILES/InChIKey/SMARTS verification.",
        ))

    data = json.loads(manifest_path.read_text(encoding="utf-8"))

    # Candidates verification
    for cand in data.get("candidates", []):
        name = cand.get("name", "<unnamed>")
        smiles = cand.get("smiles", "")
        expected_ik = (cand.get("expected_inchikey") or "").strip()
        cid = cand.get("pubchem_cid")

        if live_pubchem and cid:
            pc_ik = _fetch_pubchem_inchikey(cid)
            if pc_ik is None:
                findings.append(_finding("WARN", "pubchem_lookup_failed", name, f"Could not fetch PubChem InChIKey for CID {cid}."))
            elif expected_ik and pc_ik != expected_ik:
                findings.append(_finding(
                    "FAIL",
                    "inchikey_mismatch",
                    name,
                    f"Manifest expected_inchikey ({expected_ik}) != PubChem CID {cid} ({pc_ik}).",
                ))
            elif not expected_ik:
                expected_ik = pc_ik

        if rdkit_available and Chem is not None and smiles:
            mol = Chem.MolFromSmiles(smiles)
            if mol is None:
                findings.append(_finding("FAIL", "invalid_smiles", name, f"RDKit failed to parse SMILES: {smiles}"))
                continue
            actual_ik = Chem.MolToInchiKey(mol)
            if expected_ik and actual_ik != expected_ik:
                level = "exact 27-char" if actual_ik[:14] == expected_ik[:14] else "connectivity + stereo"
                findings.append(_finding(
                    "FAIL",
                    "inchikey_mismatch",
                    name,
                    f"SMILES InChIKey ({actual_ik}) != expected ({expected_ik}) [{level} mismatch; likely wrong stereoisomer/cis-trans!].",
                ))
            for smarts in cand.get("required_smarts", []):
                pat = Chem.MolFromSmarts(smarts)
                if pat is None:
                    findings.append(_finding("FAIL", "invalid_smarts", name, f"Invalid required SMARTS: {smarts}"))
                elif not mol.HasSubstructMatch(pat):
                    findings.append(_finding("FAIL", "required_smarts_missing", name, f"Molecule fails required motif SMARTS: {smarts}"))
            for smarts in cand.get("forbidden_smarts", []):
                pat = Chem.MolFromSmarts(smarts)
                if pat is None:
                    findings.append(_finding("FAIL", "invalid_smarts", name, f"Invalid forbidden SMARTS: {smarts}"))
                elif mol.HasSubstructMatch(pat):
                    findings.append(_finding("FAIL", "forbidden_smarts_hit", name, f"Molecule matches forbidden motif SMARTS: {smarts}"))

        # Optional reported R/S distance invariance check
        en_pair = cand.get("enantiomer_distances_angstrom")
        if isinstance(en_pair, dict) and "R" in en_pair and "S" in en_pair:
            diff = abs(float(en_pair["R"]) - float(en_pair["S"]))
            if diff >= 0.02:
                findings.append(_finding(
                    "FAIL",
                    "enantiomer_symmetry_violation",
                    name,
                    f"Reported achiral intramolecular distance differs between (R)={en_pair['R']} and (S)={en_pair['S']} (|diff|={diff:.3f} A >= 0.02 A).",
                ))

    # CRM co-analyte panel audit
    for crm in data.get("crm_panel", []):
        crm_name = crm.get("crm_name", "<CRM>")
        target_conc = float(crm.get("target_conc", 0.0) or 0.0)
        for co in crm.get("co_analytes", []):
            co_name = co.get("name", "<co-analyte>")
            co_conc = float(co.get("conc", 0.0) or 0.0)
            risk = str(co.get("interference_risk", "")).strip().lower()
            mitigated = bool(co.get("mitigated", False))
            if target_conc > 0 and co_conc > 10.0 * target_conc and not mitigated:
                ratio = co_conc / target_conc
                findings.append(_finding(
                    "FAIL",
                    "crm_coanalyte_excess",
                    f"{crm_name}:{co_name}",
                    f"Co-certified analyte '{co_name}' ({co_conc}) is {ratio:.1f}x target ({target_conc}) without mitigation.",
                ))
            if risk in ("high", "fluorescent", "optical", "binding") and not mitigated:
                findings.append(_finding(
                    "FAIL",
                    "crm_coanalyte_interference",
                    f"{crm_name}:{co_name}",
                    f"Co-certified analyte '{co_name}' poses '{risk}' interference in '{crm_name}' without explicit mitigation.",
                ))

    return rdkit_available


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify chemistry & cheminformatics invariants before drafting.")
    ap.add_argument("--audit-code", action="append", type=Path, default=[], help="Python script or directory to audit (repeatable)")
    ap.add_argument("--manifest", type=Path, default=None, help="Optional chem_manifest.json with InChIKeys, SMARTS, and CRM panel")
    ap.add_argument("--require-manifest", action="store_true", help="Fail if --manifest is omitted or contains zero candidates")
    ap.add_argument("--live-pubchem", action="store_true", help="Cross-check manifest pubchem_cid values against live PubChem REST API")
    ap.add_argument("--data-dir", action="append", type=Path, default=[], help="Directory to check for stale .csv/.json outputs (repeatable)")
    ap.add_argument("--out", type=Path, default=None, help="Output JSON receipt path (e.g., chem_invariants_audit.json)")
    args = ap.parse_args()

    findings: list[dict[str, str]] = []
    rdkit_available = False
    try:
        import rdkit  # type: ignore  # noqa: F401
        rdkit_available = True
    except ImportError:
        rdkit_available = False

    code_files = _iter_py_files(args.audit_code)
    clogp_registry: dict[str, list[tuple[str, float]]] = {}
    for py_path in code_files:
        _audit_python_file(py_path, findings, clogp_registry)

    # Report diverging hardcoded cLogP constants across scripts
    for key, entries in clogp_registry.items():
        uniq_vals = sorted(set(v for _, v in entries))
        if len(uniq_vals) > 1:
            detail = ", ".join(f"{loc}={val}" for loc, val in entries)
            findings.append(_finding(
                "FAIL",
                "diverging_logp_constant",
                key,
                f"Hardcoded constant '{key}' diverges across scripts: {detail}. Use a single source of truth.",
            ))

    data_dirs = list(args.data_dir)
    if not data_dirs and args.audit_code:
        data_dirs = [p if p.is_dir() else p.parent for p in args.audit_code]
    _check_stale_outputs(code_files, data_dirs, findings)

    if args.manifest is not None:
        if args.manifest.exists():
            try:
                m_cands = json.loads(args.manifest.read_text(encoding="utf-8")).get("candidates", [])
            except Exception:
                m_cands = []
            if args.require_manifest and not m_cands:
                findings.append(_finding("FAIL", "manifest_empty", str(args.manifest), "--require-manifest failed: manifest has zero candidates."))
            rdkit_available = _audit_manifest(args.manifest, args.live_pubchem, findings) or rdkit_available
        else:
            findings.append(_finding("FAIL", "manifest_missing", str(args.manifest), "Specified --manifest file does not exist."))
    elif args.require_manifest:
        findings.append(_finding("FAIL", "manifest_missing", "chem_manifest.json", "--require-manifest failed: no --manifest provided for InChIKey/SMARTS/CRM checks."))

    n_fail = sum(1 for f in findings if f["severity"] == "FAIL")
    n_warn = sum(1 for f in findings if f["severity"] == "WARN")
    status = "PASS" if n_fail == 0 else "FAIL"

    receipt: dict[str, Any] = {
        "gate": "chem_invariants",
        "status": status,
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "rdkit_available": rdkit_available,
        "code_files_checked": len(code_files),
        "fail_count": n_fail,
        "warn_count": n_warn,
        "findings": findings,
    }

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(receipt, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"=== Chemistry Invariants Gate: {status} (FAIL={n_fail}, WARN={n_warn}, files={len(code_files)}, RDKit={rdkit_available}) ===")
    for f in findings:
        print(f"[{f['severity']}] {f['rule']} @ {f['location']}: {f['message']}")

    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
