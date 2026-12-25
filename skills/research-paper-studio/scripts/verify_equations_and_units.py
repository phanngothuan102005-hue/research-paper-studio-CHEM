"""Layer 2 Deterministic Gate: Equations, SI Dimensions, Mass-Balance & Physics Plausibility.

Checks manuscript Markdown (and optional pint equations spec JSON) for fatal errors:
  1. Rehm-Weller / electrochemistry unit mixing (Coulomb term in Joules e^2/(4*pi*eps0*epsr*r)
     added directly to E_ox/E_red/E_00 in eV without elementary charge division).
  2. Concentration unit-conversion factor errors (e.g., ug/kg -> nM formula missing 10^3).
  3. Electron-tunneling / FRET attenuation claims exp(-beta * r) < 10^-N impossible even at
     the center (R = D/2) of the stated nanoparticle core diameter D.
  4. Internal parameter / geometry contradictions across equations and prose (e.g., extraction
     volume V = 1.5 mL vs 2.24 mL, strip center offset x = +/-5 mm with 5 mm width = 5 mm gap
     contradicting ~2 mm gap, diverging cLogP values).
  5. Optional `--spec equations_spec.json` executed with `pint` when installed.

Exits 0 on PASS, 1 on FAIL.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import re
from pathlib import Path
from typing import Any

EQ_BLOCK_RE = re.compile(r"\$\$([\s\S]*?)\\tag\{([\d.A-Za-z-]+)\}([\s\S]*?)\$\$")


def _finding(severity: str, rule: str, location: str, message: str) -> dict[str, str]:
    return {
        "severity": severity,
        "rule": rule,
        "location": location,
        "message": message,
    }


SUP_DIGITS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻−", "0123456789--")


def _norm_sup(s: str) -> str:
    return s.translate(SUP_DIGITS)


def _check_markdown_equations_and_physics(md_path: Path, findings: list[dict[str, str]]) -> int:
    text = md_path.read_text(encoding="utf-8", errors="replace")
    text_norm = _norm_sup(text)
    eqs = list(EQ_BLOCK_RE.finditer(text))

    for m in eqs:
        eq_num = m.group(2)
        tex = (m.group(1) + m.group(3)).strip()
        loc = f"Eq ({eq_num})"

        # Check 1: Rehm-Weller Coulomb term in Joules vs eV
        if re.search(r"varepsilon_0|epsilon_0", tex) and re.search(r"E_\{?\\text\{?(?:ox|red)\}?", tex):
            has_e2 = bool(re.search(r"e\^2|e\^\{2\}", tex))
            has_e_div = bool(re.search(r"4\\pi\s*\\(?:var)?epsilon_0\s*\\(?:var)?epsilon_r\s*e\b|/\s*e\b|\\text\{eV\}", tex))
            if has_e2 and not re.search(r"1\.44\s*(?:\\text\{)?eV", tex):
                # Look at immediate where clause too
                after = text[m.end():m.end() + 500]
                if not re.search(r"divide[sd]?\s+by\s+e\b|1\.602\s*\\?times\s*10\^?\{?[-−]19|in\s+(?:units\s+of\s+)?J\b", after, re.IGNORECASE) or re.search(r"\beV\b", after):
                    if not has_e_div:
                        findings.append(_finding(
                            "FAIL",
                            "rehm_weller_joules_vs_ev",
                            loc,
                            "Rehm-Weller equation mixes e^2/(4*pi*eps0*epsr*r) (Joules) with E_ox/E_red/E_00 (eV). Use e/(4*pi*eps0*epsr*r) in eV (or 1.44 eV*nm / (epsr * r_nm)) or explicitly divide by elementary charge e.",
                        ))

        # Check 2: Concentration conversion C_ext / theta_L missing 10^3 factor for nM
        if re.search(r"C_\{\\text\{ext\}\}|C_ext", tex) and re.search(r"\\theta_L|K_d", tex):
            window = text_norm[max(0, m.start() - 350):min(len(text_norm), m.end() + 750)]
            mentions_nm = bool(re.search(r"\bnM\b|nmol\s*(?:L|dm)-1", window))
            mentions_ug_kg = bool(re.search(r"(?:μg|ug|ng)\s*(?:kg|g)-1|(?:μg|ug)/kg|ng/g", window))
            has_scale_factor = bool(re.search(r"10\^\{?3\}?|1000|×\s*10³", tex))
            if mentions_nm and mentions_ug_kg and not has_scale_factor:
                findings.append(_finding(
                    "FAIL",
                    "missing_1e3_unit_factor",
                    loc,
                    "Equation converts ug/kg (ng/g) over M (g/mol) and V (mL) alongside nM units without an explicit 10^3 conversion factor (1 ng / ((g/mol)*mL) = 1 uM = 1000 nM).",
                ))

        # Check 2b: Algebraic tau^2 placement in Lucas-Washburn cake-resistance form
        if re.search(r"\\tau\^2", tex) and re.search(r"R_\{?c", tex) and re.search(r"L\^2\s*\+\s*2\s*R_\{?c", tex):
            findings.append(_finding(
                "WARN",
                "lucas_washburn_tortuosity_check",
                loc,
                "Check algebra: multiplying tau^2 across both L^2 and 2*Rc*L assumes cake resistance scales identically with membrane tortuosity squared. Verify derivation dimensionally and physically.",
            ))

        # Check 2c: Unsigned |Y_MIP - Y_0| drops turn-on vs turn-off sign
        if re.search(r"\|Y_\{?\\text\{MIP\}\}?\s*-\s*Y_0\|", tex):
            findings.append(_finding(
                "WARN",
                "unsigned_ratiometric_delta",
                loc,
                "Absolute value |Y_MIP - Y_0| discards sign and cannot distinguish fluorescence enhancement from quenching. Use signed delta or specify directional inequality.",
            ))

    # Check 3: Tunneling/FRET exp(-beta * r) < 10^-N (supports both LaTeX 10^{-60} and Unicode 10⁻⁶⁰)
    exp_claims = re.finditer(r"(?:exp|e\^|tunneling|attenuat|k_ET)[^.\n]{0,45}?(?:<|≤|≈|=)\s*10\^?\{?-(\d{2,3})\}?", text_norm, re.IGNORECASE)
    diam_matches = re.findall(r"(?:diameter|core|SiO₂|SiO2)[^.\n]{0,45}?(\d+(?:\.\d+)?)\s*(?:–|-|to)\s*(\d+(?:\.\d+)?)\s*nm", text, re.IGNORECASE)
    if not diam_matches:
        diam_matches = re.findall(r"(\d+(?:\.\d+)?)\s*(?:–|-|to)\s*(\d+(?:\.\d+)?)\s*nm[^.\n]{0,35}?(?:core|SiO₂|SiO2)", text, re.IGNORECASE)
    if diam_matches:
        min_diam_nm = min(float(a) for a, _ in diam_matches)
        max_radius_angstrom = (min_diam_nm / 2.0) * 10.0  # R = D / 2 in Angstrom
        # Find stated beta in A^-1 (default upper bound 1.4 A^-1 if absent)
        beta_m = re.search(r"(?:beta|β)[^.\n]{0,35}?(\d+\.\d+)(?:\s*[–-]\s*(\d+\.\d+))?\s*(?:Å|A|angstrom)", text, re.IGNORECASE)
        beta_max = float(beta_m.group(2) or beta_m.group(1)) if beta_m else 1.4
        for em in exp_claims:
            n_exp = int(em.group(1))
            r_req_angstrom = (n_exp * math.log(10.0)) / beta_max
            if n_exp >= 40 and max_radius_angstrom < r_req_angstrom:
                pos_line = text_norm[:em.start()].count("\n") + 1
                max_possible_exp = (beta_max * max_radius_angstrom) / math.log(10.0)
                findings.append(_finding(
                    "FAIL",
                    "radius_vs_diameter_attenuation",
                    f"{md_path.name}:L{pos_line}",
                    f"Claimed attenuation < 10^-{n_exp} requires r >= {r_req_angstrom/10.0:.2f} nm (at beta_max={beta_max:.2f} A^-1), impossible even at the center (R = D/2 = {min_diam_nm/2.0:.1f} nm) of a {min_diam_nm:.1f} nm core (max attenuation ~10^-{max_possible_exp:.1f}).",
                ))

    # Check 4: Internal parameter contradictions (strip gap vs x = +/- offset)
    offset_m = re.search(r"x\s*=\s*±\s*(\d+(?:\.\d+)?)\s*mm", text)
    width_m = re.search(r"(\d+(?:\.\d+)?)\s*(?:×|x)\s*(\d+(?:\.\d+)?)\s*(?:×|x)\s*\d+(?:\.\d+)?\s*mm", text)
    gap_m = re.search(r"~?\s*(\d+(?:\.\d+)?)\s*mm\s+(?:inter-strip\s+|air\s+|edge-to-edge\s+)?gap", text, re.IGNORECASE)
    if offset_m and width_m and gap_m:
        x_off = float(offset_m.group(1))
        strip_w = float(width_m.group(2))
        claimed_gap = float(gap_m.group(1))
        implied_gap = 2.0 * x_off - strip_w
        if implied_gap > 0 and abs(implied_gap - claimed_gap) > 0.75:
            findings.append(_finding(
                "FAIL",
                "geometry_gap_contradiction",
                md_path.name,
                f"Strip centers at x = +/-{x_off:g} mm with width {strip_w:g} mm imply an edge-to-edge gap of {implied_gap:g} mm, contradicting prose/figure claim of ~{claimed_gap:g} mm gap.",
            ))

    # Check 4b: Extraction concentration mismatch (e.g., 1.5 mL vs 2.24 mL total liquid volume)
    # Detect explicit "24–48 nM" style value alongside 1.0 g sample, 10–20 ug/kg, 313 g/mol, V = 2.24 mL, R = 0.75
    has_24_48 = bool(re.search(r"\b24[–-]48\s*nM\b", text))
    has_v224_r75 = bool(re.search(r"2\.24\s*mL", text) and re.search(r"0\.75|75%", text))
    if has_24_48 and has_v224_r75:
        findings.append(_finding(
            "FAIL",
            "mass_balance_concentration_mismatch",
            md_path.name,
            "Prose reports '24–48 nM' (consistent with V=1.5 mL, R=1.0), contradicting diluted mass balance V=2.24 mL, R=0.75 (~12.1–24.2 nM).",
        ))

    # Check 4c: Diluted surfactant check (0.02% w/v Tween-20 added to 1.0 g pork with ~0.74 mL water)
    if re.search(r"0\.02%\s*w/v\s*Tween[- ]?20", text, re.IGNORECASE) and re.search(r"0\.74\s*mL|2\.24\s*mL", text):
        if not re.search(r"0\.0134%|0\.013%|diluted\s+to\s+~?0\.013", text, re.IGNORECASE):
            findings.append(_finding(
                "WARN",
                "surfactant_dilution_uncorrected",
                md_path.name,
                "Check Tween-20 CMC/micelle dilution: 1.5 mL of 0.02% w/v diluted by ~0.74 mL endogenous meat water drops to ~0.0134% w/v.",
            ))

    # Check 4d: General cLogP internal consistency across manuscript
    clogp_vals = sorted(set(float(v) for v in re.findall(r"cLogP\s*(?:=|≈|:)\s*(-?\d+\.\d+)", text)))
    if len(clogp_vals) > 1:
        # Only warn if the same molecule isn't clearly differentiated — keep conservative check for >0.25 spread with <=3 values
        if len(clogp_vals) == 2 and abs(clogp_vals[1] - clogp_vals[0]) >= 0.25:
            findings.append(_finding(
                "WARN",
                "multiple_clogp_values",
                md_path.name,
                f"Multiple cLogP values detected ({clogp_vals}); verify they refer to distinct molecules/states and match calculation scripts.",
            ))

    return len(eqs)


def _parse_num_token(raw: str) -> float | None:
    """Parse numeric table cell value handling spaces, thousands separators, and decimal commas."""
    s = re.sub(r"\*\*|\*|`|~|≈|±.*", "", raw).strip()
    s = s.replace("\u00a0", " ")
    m = re.match(r"^[+\-−]?\s*[\d.,\s]+(?=%|\b)", s)
    if not m:
        return None
    tok = m.group(0).replace("−", "-").replace(" ", "").strip()
    if not tok or not any(ch.isdigit() for ch in tok):
        return None
    # Skip ranges like 1-3 or ratios/dates
    if re.search(r"\d[-–]\d", s[:12]):
        return None
    # Normalize European decimal comma vs thousands separator
    if "," in tok and "." in tok:
        if tok.rfind(",") > tok.rfind("."):
            tok = tok.replace(".", "").replace(",", ".")
        else:
            tok = tok.replace(",", "")
    elif "," in tok:
        parts = tok.split(",")
        if len(parts) == 2 and len(parts[1]) in (1, 2, 3, 4):
            tok = tok.replace(",", ".")
        else:
            tok = tok.replace(",", "")
    try:
        return float(tok)
    except ValueError:
        return None


def _check_table_totals(text: str, md_path: Path, findings: list[dict[str, str]]) -> int:
    """Verify arithmetic sums of Markdown tables ending in a Total / Tổng row."""
    checked = 0
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        if not lines[i].strip().startswith("|"):
            i += 1
            continue
        tbl_lines: list[tuple[int, list[str]]] = []
        while i < len(lines) and lines[i].strip().startswith("|"):
            cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
            tbl_lines.append((i + 1, cells))
            i += 1
        # Need header + sep + >=2 data rows + total row
        if len(tbl_lines) < 4:
            continue
        sep_cells = tbl_lines[1][1]
        if not all(re.match(r"^:?-{2,}:?$", c.replace(" ", "")) for c in sep_cells if c):
            continue
        body_rows = tbl_lines[2:]
        tot_idx = None
        for r_i, (_, rcells) in enumerate(body_rows):
            head_txt = re.sub(r"\*\*|\*", "", " ".join(rcells[:2])).strip().lower()
            if re.match(r"^(?:total|tổng|tổng cộng)\b", head_txt):
                tot_idx = r_i
                break
        if tot_idx is None or tot_idx < 2:
            continue
        checked += 1
        tot_lno, tot_cells = body_rows[tot_idx]
        data_rows = body_rows[:tot_idx]
        ncols = min(len(tot_cells), len(tbl_lines[0][1]))
        for c in range(1, ncols):
            tval = _parse_num_token(tot_cells[c])
            if tval is None or abs(tval) < 1e-12:
                continue
            vals = []
            valid_col = True
            for _, dcells in data_rows:
                if c >= len(dcells):
                    valid_col = False
                    break
                raw_c = re.sub(r"\*\*|\*", "", dcells[c]).strip()
                if raw_c in ("", "-", "–", "—", "N/A"):
                    continue
                dv = _parse_num_token(raw_c)
                if dv is None:
                    valid_col = False
                    break
                vals.append(dv)
            if not valid_col or len(vals) < 2:
                continue
            s = sum(vals)
            rel_err = abs(s - tval) / max(abs(tval), 1e-12)
            # Only flag plausible additive sums (skip columns where total is a ratio/average like 100% if already exact)
            if rel_err > 0.015:
                col_hdr = re.sub(r"\*\*|\*", "", tbl_lines[0][1][c]).strip()
                findings.append(_finding(
                    "FAIL",
                    "table_sum_mismatch",
                    f"{md_path.name}:L{tot_lno} ({col_hdr})",
                    f"Column '{col_hdr}' entries sum to {s:.4g}, disagreeing with stated Total {tval:.4g} (rel_err={rel_err:.2%} > 1.5%).",
                ))
    return checked


def _check_spec_with_pint(spec_path: Path, eq_tags: list[str], require_full_spec: bool, findings: list[dict[str, str]]) -> bool:
    pint_available = False
    ureg = None
    try:
        import pint  # type: ignore
        ureg = pint.UnitRegistry()
        pint_available = True
    except ImportError:
        findings.append(_finding(
            "WARN",
            "pint_unavailable",
            str(spec_path),
            "pint is not installed in this interpreter; run via `uv run --with pint ...` for full symbolic SI dimensional evaluation.",
        ))

    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    spec_tags: set[str] = set()
    for eq in spec.get("equations", []):
        if eq.get("tag") is not None:
            spec_tags.add(str(eq.get("tag")).strip())
        name = eq.get("name", "<equation>")
        lhs_expr = eq.get("lhs_expr")
        rhs_expr = eq.get("rhs_expr")
        claimed = eq.get("claimed_value")
        claimed_unit = eq.get("claimed_unit")
        tol = float(eq.get("rel_tol", 0.02))
        if not pint_available or ureg is None:
            continue
        try:
            env = {k: ureg.Quantity(v["value"], v["unit"]) for k, v in eq.get("vars", {}).items()}
            env["Q"] = ureg.Quantity
            lhs = eval(lhs_expr, {"__builtins__": {}, "math": math}, env) if lhs_expr else None
            rhs = eval(rhs_expr, {"__builtins__": {}, "math": math}, env)
            if lhs is not None and not lhs.check(rhs.dimensionality):
                findings.append(_finding(
                    "FAIL",
                    "dimensional_mismatch",
                    name,
                    f"LHS dimensionality {lhs.dimensionality} != RHS dimensionality {rhs.dimensionality}.",
                ))
            if claimed is not None and claimed_unit:
                target_q = ureg.Quantity(claimed, claimed_unit)
                if not rhs.check(target_q.dimensionality):
                    findings.append(_finding(
                        "FAIL",
                        "dimensional_mismatch",
                        name,
                        f"Computed RHS dimensionality {rhs.dimensionality} incompatible with claimed unit '{claimed_unit}'.",
                    ))
                else:
                    calc_val = rhs.to(claimed_unit).magnitude
                    rel_err = abs(calc_val - claimed) / max(abs(claimed), 1e-30)
                    if rel_err > tol:
                        findings.append(_finding(
                            "FAIL",
                            "numeric_parity_mismatch",
                            name,
                            f"Computed {calc_val:.4g} {claimed_unit} disagrees with claimed {claimed} {claimed_unit} (rel_err={rel_err:.2%} > {tol:.1%}).",
                        ))
        except Exception as exc:
            findings.append(_finding("FAIL", "pint_eval_error", name, f"Failed evaluating spec equation: {exc}"))
    if require_full_spec:
        missing_tags = [t for t in eq_tags if t not in spec_tags]
        if missing_tags:
            findings.append(_finding(
                "FAIL",
                "incomplete_equation_spec",
                str(spec_path),
                f"--require-full-spec failed: display equations missing from equations_spec.json: {missing_tags}.",
            ))
    return pint_available


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify display equations, SI dimensions, mass balance, and physical plausibility.")
    ap.add_argument("--md", type=Path, required=True, help="Path to manuscript Markdown file")
    ap.add_argument("--spec", type=Path, default=None, help="Optional equations_spec.json for pint evaluation")
    ap.add_argument("--require-full-spec", action="store_true", help="Fail unless --spec covers 100%% of numbered display equations in --md")
    ap.add_argument("--out", type=Path, default=None, help="Output JSON receipt path (e.g., equations_units_audit.json)")
    args = ap.parse_args()

    findings: list[dict[str, str]] = []
    md_text = args.md.read_text(encoding="utf-8", errors="replace")
    eq_tags = [m.group(2) for m in EQ_BLOCK_RE.finditer(md_text)]
    eq_count = _check_markdown_equations_and_physics(args.md, findings)
    tables_checked = _check_table_totals(md_text, args.md, findings)

    pint_available = False
    try:
        import pint  # type: ignore  # noqa: F401
        pint_available = True
    except ImportError:
        pint_available = False

    if args.spec is not None:
        if args.spec.exists():
            pint_available = _check_spec_with_pint(args.spec, eq_tags, args.require_full_spec, findings) or pint_available
        else:
            findings.append(_finding("FAIL", "spec_missing", str(args.spec), "Specified --spec file does not exist."))
    elif args.require_full_spec and eq_tags:
        findings.append(_finding(
            "FAIL",
            "incomplete_equation_spec",
            str(args.md),
            f"--require-full-spec failed: no --spec provided to cover display equations {eq_tags}.",
        ))

    n_fail = sum(1 for f in findings if f["severity"] == "FAIL")
    n_warn = sum(1 for f in findings if f["severity"] == "WARN")
    status = "PASS" if n_fail == 0 else "FAIL"

    receipt: dict[str, Any] = {
        "gate": "equations_and_units",
        "status": status,
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "pint_available": pint_available,
        "equations_scanned": eq_count,
        "tables_sum_checked": tables_checked,
        "fail_count": n_fail,
        "warn_count": n_warn,
        "findings": findings,
    }

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(receipt, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"=== Equations & Units Gate: {status} (FAIL={n_fail}, WARN={n_warn}, eqs={eq_count}, tables={tables_checked}, pint={pint_available}) ===")
    for f in findings:
        print(f"[{f['severity']}] {f['rule']} @ {f['location']}: {f['message']}")

    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
