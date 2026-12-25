"""Layer 3 Deterministic Gate: Claim-Level Citation Entailment, Standards & CRM Audit.

Moves beyond "does this DOI exist?" to catch context/claim mismatches:
  1. Checks that named governing regulations/standards (EU 2021/808, ICH Q2(R2), IEC 62471,
     ISO/IEC 17025, Circular XX/YYYY/TT-..., USP <XXXX>) appear in References / CSL-JSON.
  2. Flags off-domain title-vs-claim mismatches in citing sentences (e.g., palladium ethylene
     polymerization or antibody conjugation cited for food-matrix extraction/masking;
     freeze-drying/lyophilization cited directly as ambient-pressure drying precedent;
     bioimaging/cellular QY cited without solvent context in aqueous-sensor critique).
  3. Requires explicit CRM co-analyte verification (BOTS-1, ERM-*, NIST SRM, BCR-*) via
     --entailment matrix (`crm_coanalyte_verified: true`).
  4. Validates optional `--entailment entailment_matrix.json`: fails on any MISMATCH verdict
     or missing entailment sign-off when strict verification is run.

Exits 0 on PASS, 1 on FAIL.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

REFS_SPLIT_RE = re.compile(r"^#{1,3}\s+(?:\d+\.\s*)?References?\b", re.IGNORECASE | re.MULTILINE)
SUP_CITE_RE = re.compile(r"([¹²³⁴⁵⁶⁷⁸⁹⁰]+(?:[,\-–][¹²³⁴⁵⁶⁷⁸⁹⁰]+)*)")
SUP_MAP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹–−", "0123456789--")

STANDARD_PATTERNS = [
    ("EU 2021/808", re.compile(r"\b(?:EU\s+)?2021/808\b")),
    ("2002/657/EC", re.compile(r"\b2002/657/EC\b")),
    ("ICH Q2(R2)", re.compile(r"\bICH\s+Q2\s*\(R2\)", re.IGNORECASE)),
    ("ICH Q14", re.compile(r"\bICH\s+Q14\b", re.IGNORECASE)),
    ("IEC 62471", re.compile(r"\bIEC\s+62471\b", re.IGNORECASE)),
    ("ISO/IEC 17025", re.compile(r"\bISO(?:/IEC)?\s+17025\b", re.IGNORECASE)),
]
CIRCULAR_RE = re.compile(r"\b(?:Circular|Thông tư)\s+(\d+/\d{4}/TT-[A-Z0-9]+)", re.IGNORECASE)
USP_RE = re.compile(r"\bUSP\s*<\d+>", re.IGNORECASE)
CRM_RE = re.compile(r"\b(BOTS-1|ERM-[A-Z0-9]+|NIST\s+SRM\s*\d+[a-z]?|BCR-\d+)\b")


def _finding(severity: str, rule: str, location: str, message: str) -> dict[str, str]:
    return {
        "severity": severity,
        "rule": rule,
        "location": location,
        "message": message,
    }


def _expand_sup_cluster(tok: str) -> list[int]:
    nums: list[int] = []
    norm = tok.translate(SUP_MAP)
    for part in norm.split(","):
        part = part.strip()
        if "-" in part:
            bits = [b for b in part.split("-") if b.isdigit()]
            if len(bits) == 2:
                a, b = int(bits[0]), int(bits[1])
                if a <= b <= 500:
                    nums.extend(range(a, b + 1))
        elif part.isdigit():
            nums.append(int(part))
    return nums


def _reconstruct_openalex_abstract(inv_idx: dict[str, list[int]] | None) -> str:
    if not inv_idx or not isinstance(inv_idx, dict):
        return ""
    max_pos = -1
    for positions in inv_idx.values():
        if positions:
            max_pos = max(max_pos, max(positions))
    if max_pos < 0:
        return ""
    words = [""] * (max_pos + 1)
    for word, positions in inv_idx.items():
        for pos in positions:
            if 0 <= pos <= max_pos:
                words[pos] = word
    return " ".join(w for w in words if w).strip()


def _fetch_abstract_for_doi(doi: str) -> str:
    clean_doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", doi.strip(), flags=re.IGNORECASE)
    if not clean_doi:
        return ""
    # 1. OpenAlex
    oa_url = f"https://api.openalex.org/works/https://doi.org/{urllib.parse.quote(clean_doi, safe='/')}"
    try:
        req = urllib.request.Request(oa_url, headers={"User-Agent": "research-paper-studio/3.1 (mailto:noreply@example.org)"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            abs_txt = _reconstruct_openalex_abstract(data.get("abstract_inverted_index"))
            if abs_txt:
                return abs_txt
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
        pass
    # 2. CrossRef fallback
    cr_url = f"https://api.crossref.org/works/{urllib.parse.quote(clean_doi, safe='')}"
    try:
        req = urllib.request.Request(cr_url, headers={"User-Agent": "research-paper-studio/3.1"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            raw_abs = str(data.get("message", {}).get("abstract", ""))
            return re.sub(r"<[^>]+>", " ", raw_abs).strip()
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
        return ""


def _load_refs(md_text: str, csl_json_path: Path | None, fetch_abstracts: bool = False) -> tuple[dict[int, str], str, int]:
    """Return ({1-based ref_num: title+text+abstract}, concatenated_ref_corpus, abstracts_fetched)."""
    refs: dict[int, str] = {}
    fetched = 0
    parts = REFS_SPLIT_RE.split(md_text)
    refs_text = parts[1] if len(parts) > 1 else ""
    for m in re.finditer(r"^\s*(?:\((\d+)\)|(\d+)\.)\s+(.+)$", refs_text, flags=re.MULTILINE):
        rnum = int(m.group(1) or m.group(2))
        refs[rnum] = m.group(3).strip()

    corpus_chunks = list(refs.values())
    if csl_json_path and csl_json_path.exists():
        try:
            csl_data = json.loads(csl_json_path.read_text(encoding="utf-8"))
            if isinstance(csl_data, list):
                for idx, item in enumerate(csl_data, 1):
                    title = str(item.get("title", ""))
                    abstract = str(item.get("abstract", ""))
                    doi = str(item.get("DOI", "") or item.get("doi", ""))
                    if fetch_abstracts and not abstract and doi:
                        abstract = _fetch_abstract_for_doi(doi)
                        if abstract:
                            fetched += 1
                    container = str(item.get("container-title", ""))
                    joined = f"{title} {container} {abstract}".strip()
                    corpus_chunks.append(joined)
                    refs[idx] = f"{refs.get(idx, '')} {joined}".strip()
        except (json.JSONDecodeError, OSError):
            pass

    return refs, "\n".join(corpus_chunks), fetched


def _split_sentences(body_text: str) -> list[str]:
    # Lightweight academic sentence splitter keeping lines reasonable
    cleaned = re.sub(r"\n+", " ", body_text)
    return re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\(])", cleaned)


def _check_domain_mismatches(body_text: str, refs: dict[int, str], findings: list[dict[str, str]]) -> None:
    sentences = _split_sentences(body_text)
    seen_flags: set[tuple[int, str]] = set()

    for sent in sentences:
        low_sent = sent.lower()
        cited_refs: list[int] = []
        for m in SUP_CITE_RE.finditer(sent):
            cited_refs.extend(_expand_sup_cluster(m.group(1)))
        if not cited_refs:
            continue

        for rnum in sorted(set(cited_refs)):
            rtxt = refs.get(rnum, "").lower()
            if not rtxt:
                continue

            # Rule A: Ethylene / olefin / Pd polymerization cited in food/pork/matrix/masking context
            if re.search(r"ethylene polymerization|olefin polymerization|palladium.*polymer|pd\(ii\).*polymer", rtxt):
                if re.search(r"pork|meat|matrix|masking|dipstick|field|rapid|clenbuterol|food", low_sent):
                    key = (rnum, "off_domain_polymer_catalysis")
                    if key not in seen_flags:
                        seen_flags.add(key)
                        findings.append(_finding(
                            "FAIL",
                            "citation_context_mismatch",
                            f"Ref {rnum}",
                            f"Ref {rnum} concerns Pd/olefin/ethylene polymerization catalysis but is cited in food-matrix/field-masking prose: '{sent[:120]}...'",
                        ))

            # Rule B: Antibody conjugation / immunoassay labeling cited for non-antibody matrix masking
            if re.search(r"\bantibod(?:y|ies)\b|\bimmunoglob|\bimmunoassay\b|\belisa\b", rtxt):
                if re.search(r"masking|biogenic|matrix|pork|non-antibody|mip|imprinted", low_sent) and not re.search(r"\bantibod|immuno|elisa|lfa|lateral flow", low_sent):
                    key = (rnum, "off_domain_antibody")
                    if key not in seen_flags:
                        seen_flags.add(key)
                        findings.append(_finding(
                            "FAIL",
                            "citation_context_mismatch",
                            f"Ref {rnum}",
                            f"Ref {rnum} concerns antibody/immunoassay work but is cited for non-antibody matrix/MIP claims: '{sent[:120]}...'",
                        ))

            # Rule C: Freeze-drying / lyophilization cited directly for ambient-pressure drying (APD)
            if re.search(r"freeze[- ]dr(?:y|ying|ied)|lyophiliz", rtxt):
                if re.search(r"ambient[- ]pressure drying|\bapd\b|without freeze[- ]drying", low_sent) and not re.search(r"contrast|unlike|rather than|alternative to", low_sent):
                    key = (rnum, "fd_cited_as_apd")
                    if key not in seen_flags:
                        seen_flags.add(key)
                        findings.append(_finding(
                            "FAIL",
                            "citation_context_mismatch",
                            f"Ref {rnum}",
                            f"Ref {rnum} uses freeze-drying/lyophilization but is cited directly for ambient-pressure drying (APD) without explicit contrast: '{sent[:120]}...'",
                        ))

            # Rule D: Bioimaging / ethanol QY paper cited as aqueous ACQ/singlet-oxygen strawman
            if re.search(r"bioimaging|intracellular|cellular|living cells", rtxt):
                if re.search(r"\bacq\b|aggregation-caused quenching|singlet oxygen|¹o₂|1o2|aqueous", low_sent):
                    key = (rnum, "bioimaging_acq_extrapolation")
                    if key not in seen_flags:
                        seen_flags.add(key)
                        findings.append(_finding(
                            "WARN",
                            "citation_extrapolation_risk",
                            f"Ref {rnum}",
                            f"Ref {rnum} is a bioimaging/cellular study cited in aqueous ACQ/photostability prose; verify solvent (ethanol vs water) matches claim.",
                        ))


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify claim-level citation entailment, governing standards, and CRM co-analyte records.")
    ap.add_argument("--md", type=Path, required=True, help="Path to manuscript Markdown file")
    ap.add_argument("--csl-json", type=Path, default=None, help="Optional verified CSL-JSON library")
    ap.add_argument("--entailment", type=Path, default=None, help="Optional claim-to-evidence entailment_matrix.json")
    ap.add_argument("--fetch-abstracts", action="store_true", help="Fetch missing abstracts live via OpenAlex/CrossRef for DOIs in --csl-json")
    ap.add_argument("--out", type=Path, default=None, help="Output JSON receipt path (e.g., citation_entailment_audit.json)")
    args = ap.parse_args()

    md_text = args.md.read_text(encoding="utf-8", errors="replace")
    body_text = REFS_SPLIT_RE.split(md_text)[0]
    refs, ref_corpus, abstracts_fetched = _load_refs(md_text, args.csl_json, fetch_abstracts=args.fetch_abstracts)
    findings: list[dict[str, str]] = []

    # 1. Governing regulatory & analytical standard references
    for label, pat in STANDARD_PATTERNS:
        if pat.search(body_text) and not pat.search(ref_corpus):
            findings.append(_finding(
                "FAIL",
                "missing_standard_reference",
                label,
                f"Standard/regulation '{label}' is cited by name in body prose but has no matching primary entry in References/CSL-JSON.",
            ))
    for circ in sorted(set(CIRCULAR_RE.findall(body_text))):
        if circ.lower() not in ref_corpus.lower():
            findings.append(_finding(
                "FAIL",
                "missing_standard_reference",
                f"Circular {circ}",
                f"Regulation 'Circular {circ}' is mentioned in prose without a matching References entry.",
            ))
    for usp in sorted(set(USP_RE.findall(body_text))):
        if usp.lower() not in ref_corpus.lower():
            findings.append(_finding(
                "FAIL",
                "missing_standard_reference",
                usp,
                f"Standard '{usp}' is mentioned in prose without a matching References entry.",
            ))

    # 2. Title-vs-context off-domain citation mismatches
    _check_domain_mismatches(body_text, refs, findings)

    # 3. CRM co-analyte verification requirement
    entail_data: dict[str, Any] = {}
    claims_verified = 0
    if args.entailment is not None and args.entailment.exists():
        entail_data = json.loads(args.entailment.read_text(encoding="utf-8"))
        claims_list = entail_data.get("claims", [])
        if not claims_list:
            findings.append(_finding(
                "FAIL",
                "entailment_matrix_empty",
                str(args.entailment),
                "entailment_matrix.json contains zero claim entries.",
            ))
        for entry in claims_list:
            verdict = str(entry.get("verdict", "")).upper()
            ref_id = str(entry.get("ref", "?"))
            excerpt = str(entry.get("source_excerpt", "")).strip()
            if verdict == "MISMATCH":
                findings.append(_finding(
                    "FAIL",
                    "entailment_mismatch",
                    ref_id,
                    f"Claim entailment marked MISMATCH: {entry.get('claim', '')[:120]}",
                ))
            elif verdict == "EXTRAPOLATED" and not entry.get("explicitly_labeled_analogy", False):
                findings.append(_finding(
                    "FAIL",
                    "unlabeled_extrapolation",
                    ref_id,
                    f"Extrapolated claim must be explicitly labeled as an analogy: {entry.get('claim', '')[:120]}",
                ))
            elif len(excerpt) < 20:
                findings.append(_finding(
                    "FAIL",
                    "missing_source_excerpt",
                    ref_id,
                    f"Claim entry for {ref_id} lacks a verbatim source_excerpt (>=20 chars) from abstract/methods.",
                ))
            else:
                claims_verified += 1
    else:
        findings.append(_finding(
            "FAIL",
            "entailment_matrix_missing",
            str(args.entailment or "entailment_matrix.json"),
            "Missing claim-level entailment matrix verifying cited abstracts/methods against manuscript claims (metadata-only DOI checks are insufficient).",
        ))

    verified_crms = {
        str(k).upper(): bool(v.get("crm_coanalyte_verified", False))
        for k, v in entail_data.get("crm_audits", {}).items()
    }
    for crm_id in sorted(set(CRM_RE.findall(body_text))):
        if not verified_crms.get(crm_id.upper(), False):
            findings.append(_finding(
                "FAIL",
                "crm_coanalyte_unverified",
                crm_id,
                f"CRM '{crm_id}' is referenced without verified full-panel co-analyte audit (crm_coanalyte_verified=true in entailment matrix).",
            ))

    n_fail = sum(1 for f in findings if f["severity"] == "FAIL")
    n_warn = sum(1 for f in findings if f["severity"] == "WARN")
    status = "PASS" if n_fail == 0 else "FAIL"

    receipt: dict[str, Any] = {
        "gate": "citation_entailment",
        "status": status,
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "references_loaded": len(refs),
        "abstracts_fetched": abstracts_fetched,
        "claims_verified": claims_verified,
        "fail_count": n_fail,
        "warn_count": n_warn,
        "findings": findings,
    }

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(receipt, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"=== Citation Entailment Gate: {status} (FAIL={n_fail}, WARN={n_warn}, refs={len(refs)}, fetched={abstracts_fetched}, verified={claims_verified}) ===")
    for f in findings:
        print(f"[{f['severity']}] {f['rule']} @ {f['location']}: {f['message']}")

    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
