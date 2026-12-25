"""Generic manuscript QA auditor for Markdown, typeset PDF, and live-Zotero DOCX.

Usage:
    python audit_manuscript.py --md paper.md --pdf paper.pdf --docx paper.docx --render-pages
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

JARGON_RE = re.compile(
    r"\b(Stage\s*[0-4]|Phase\s*[12]|Gate\s*G?[1-7]|Go/No-Go|SOP-\d|pre-experimental|dry-run)\b",
    re.IGNORECASE,
)
DRAFT_LEAK_RE = re.compile(
    r"(?:\b(?:v[1-9]|Rev\.\s*(?!19\d\d\b|20\d\d\b)\d+)\b|\b[\w-]+\.(?:csv|json|py)\b|\bscreening_v\d+\b|\b[A-Za-z]:\\[\w\\.-]+)"
)
PROTOCOL_CLAIM_RE = re.compile(
    r"(?:\bRelease\s+cut\b|\bresolving\b[^.]{0,40}\b(?:interference|matrix|bias)\b|\bdelivering\s+\d|\bachieving\s+(?:a\s+)?(?:LOD|recovery|IF)\b)",
    re.IGNORECASE,
)
GATE_RECEIPTS = (
    "chem_invariants_audit.json",
    "equations_units_audit.json",
    "citation_entailment_audit.json",
)
EQ_TAG_RE = re.compile(r"\\tag\{(\d+)\}")
CITE_SUP_RE = re.compile(r"[¹²³⁴⁵⁶⁷⁸⁹⁰]+(?:[,\-–][¹²³⁴⁵⁶⁷⁸⁹⁰]+)*")
SUP_MAP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹–−", "0123456789--")


REFS_HEADING_RE = re.compile(r"^#{1,3}\s+(?:\d+\.\s*)?References?\b", re.IGNORECASE)
REFS_SPLIT_RE = re.compile(r"^#{1,3}\s+(?:\d+\.\s*)?References?\b", re.IGNORECASE | re.MULTILINE)
W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
M_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
VERT_BORDER_TAGS = ("insideV", "left", "right", "start", "end")


def _extract_body_prose_lines(md_text: str) -> list[tuple[int, str]]:
    """Return (1-based line_no, text) for prose before References, skipping tables/equations/captions/images."""
    out: list[tuple[int, str]] = []
    in_refs = False
    in_math_block = False
    for idx, raw in enumerate(md_text.splitlines(), 1):
        s = raw.strip()
        if REFS_HEADING_RE.match(s):
            in_refs = True
        if in_refs:
            break
        if s.startswith("$$"):
            if s.count("$$") == 1:
                in_math_block = not in_math_block
            continue
        if in_math_block or not s:
            continue
        if (
            s.startswith("#")
            or s.startswith("|")
            or s.startswith("![")
            or s.startswith("---")
            or s.startswith("**Scheme ")
            or s.startswith("**Figure ")
            or s.startswith("**Table ")
            or s.startswith("*Note:*")
            or s.startswith("**Note:**")
            or s.startswith("*Note on ")
            or s.startswith("**Note on ")
            or s.startswith("*Corresponding ")
            or s.startswith("*Keywords:*")
            or s.startswith("**Keywords:**")
            or s.startswith("*where*")
            or s.startswith("*where* ")
        ):
            continue
        out.append((idx, s))
    return out


def _strip_allowed_parens(text: str) -> str:
    """Remove [TBD: ...], equation tags (1), and standalone panel labels (A)-(Z) before counting parens."""
    t = re.sub(r"\[TBD:[^\]]*\]", " ", text)
    t = re.sub(r"\((?:\d{1,2}|[A-Z])\)", " ", t)
    t = re.sub(r"\(\s*[A-Z]\s*,\s*[A-Z]\s*\)", " ", t)
    return t


def _expand_cite_numbers(md_text: str) -> set[int]:
    nums: set[int] = set()
    body = REFS_SPLIT_RE.split(md_text)[0]
    for tok in CITE_SUP_RE.findall(body):
        norm = tok.translate(SUP_MAP)
        for part in norm.split(","):
            part = part.strip()
            if "-" in part:
                bits = [b for b in part.split("-") if b.isdigit()]
                if len(bits) == 2:
                    a, b = int(bits[0]), int(bits[1])
                    if a <= b <= 500:
                        nums.update(range(a, b + 1))
            elif part.isdigit():
                nums.add(int(part))
    return nums


def _find_draft_leaks(text: str) -> list[str]:
    """Find leaked version labels (v1-v9, Rev. N), internal filenames (.csv/.json/.py), or local Windows paths."""
    hits: set[str] = set()
    for m in DRAFT_LEAK_RE.finditer(text):
        tok = m.group(0)
        # Skip common legitimate chemical/optical abbreviations (e.g., v/v is not matched by \bv[1-9]\b)
        hits.add(tok)
    return sorted(hits)


def _extract_abstract_block(md_text: str) -> str:
    m = re.search(
        r"^#{1,3}\s+Abstract\b.*?\n([\s\S]*?)(?=^#{1,3}\s+|\Z)",
        md_text,
        flags=re.IGNORECASE | re.MULTILINE,
    )
    if not m:
        return ""
    block = m.group(1)
    # Strip Keywords line and horizontal dividers
    kept = []
    for line in block.splitlines():
        s = line.strip()
        if not s or s.startswith("---"):
            continue
        if re.match(r"^\*{0,2}Keywords:?\*{0,2}", s, re.IGNORECASE):
            continue
        kept.append(s)
    return " ".join(kept)


def audit_markdown(
    md_path: Path,
    max_parens_per_100w: float,
    max_paren_chars: int,
    max_abstract_words: int = 250,
    allow_tbd_in_abstract: bool = False,
    doc_type: str = "auto",
) -> tuple[bool, list[str]]:
    text = md_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    msgs: list[str] = []
    ok = True

    em_count = text.count("—")
    bt_count = text.count("`")
    ph_count = text.count("[PLACEHOLDER")
    jargon_hits = sorted(set(m.group(0) for m in JARGON_RE.finditer(text)))
    body_before_refs = REFS_SPLIT_RE.split(text)[0]
    draft_leaks = _find_draft_leaks(body_before_refs)

    if em_count >= 5:
        ok = False
        msgs.append(f"[FAIL] em-dashes={em_count} (must be < 5; target 0)")
    else:
        msgs.append(f"[{'PASS' if em_count == 0 else 'WARN'}] em-dashes={em_count}")

    if bt_count > 0:
        ok = False
        msgs.append(f"[FAIL] backticks={bt_count} (must be 0)")
    else:
        msgs.append("[PASS] backticks=0")

    if ph_count > 0:
        ok = False
        msgs.append(f"[FAIL] [PLACEHOLDER leftovers={ph_count} (standardize to [TBD: ...])")
    else:
        msgs.append(f"[PASS] [PLACEHOLDER=0 | [TBD:={text.count('[TBD:')}")

    if jargon_hits:
        ok = False
        msgs.append(f"[FAIL] internal jargon found: {jargon_hits}")
    else:
        msgs.append("[PASS] internal jargon=0")

    if draft_leaks:
        ok = False
        msgs.append(f"[FAIL] draft/file leakage found ({len(draft_leaks)}): {draft_leaks[:12]}")
    else:
        msgs.append("[PASS] draft/file leakage=0")

    # Abstract word-count & [TBD] check
    abstract_text = _extract_abstract_block(text)
    if abstract_text:
        abs_words = len(abstract_text.split())
        if max_abstract_words > 0 and abs_words > max_abstract_words:
            ok = False
            msgs.append(f"[FAIL] Abstract words={abs_words} (max {max_abstract_words})")
        else:
            msgs.append(f"[PASS] Abstract words={abs_words} (max {max_abstract_words})")
        abs_tbds = abstract_text.count("[TBD:")
        if abs_tbds > 0 and not allow_tbd_in_abstract:
            ok = False
            msgs.append(f"[FAIL] [TBD:] inside Abstract={abs_tbds} (keep empirical placeholders out of Abstract or pass --allow-tbd-in-abstract)")
        else:
            msgs.append(f"[PASS] [TBD:] inside Abstract={abs_tbds}")

    # Protocol claim-tone guard
    tbd_total = text.count("[TBD:")
    is_protocol = doc_type == "protocol" or (
        doc_type == "auto" and (tbd_total >= 3 or re.search(r"\bstudy\s+protocol\b", abstract_text + "\n" + text[:600], re.IGNORECASE))
    )
    if is_protocol:
        claim_hits = sorted(set(m.group(0).strip() for m in PROTOCOL_CLAIM_RE.finditer(body_before_refs)))
        if claim_hits:
            ok = False
            msgs.append(f"[FAIL] protocol claim-tone violation (unhedged empirical/release language): {claim_hits[:8]}")
        else:
            msgs.append("[PASS] protocol claim-tone guard=0 unhedged claims")

    # Check bullet / bold-numbered lists inside Introduction and Results & Discussion
    section = ""
    list_hits: list[str] = []
    for idx, line in enumerate(lines, 1):
        s = line.strip()
        if re.match(r"^##\s+", s):
            section = s.lower()
            continue
        if ("introduction" in section or "results" in section or "discussion" in section) and (
            re.match(r"^[-*•]\s+", s) or re.match(r"^\d+[.)]\s+\*\*", s)
        ):
            list_hits.append(f"L{idx}: {s[:60]}")
    if list_hits:
        ok = False
        msgs.append(f"[FAIL] list items in Intro/R&D: {len(list_hits)} ({list_hits[:3]})")
    else:
        msgs.append("[PASS] Intro/R&D list items=0")

    # Check numbered equations + immediate *where* clause
    eq_tags: list[int] = []
    missing_where: list[int] = []
    for idx, line in enumerate(lines):
        m = EQ_TAG_RE.search(line)
        if m:
            num = int(m.group(1))
            eq_tags.append(num)
            nxt = ""
            for j in range(idx + 1, min(idx + 4, len(lines))):
                if lines[j].strip():
                    nxt = lines[j].strip()
                    break
            if not re.match(r"^\*?where\*?\b", nxt, re.IGNORECASE):
                missing_where.append(num)
    if missing_where:
        ok = False
        msgs.append(f"[FAIL] equations missing immediate 'where' clause: {missing_where}")
    else:
        msgs.append(f"[PASS] equations={len(eq_tags)} ({eq_tags}), all followed by 'where'")

    # Check references count & coverage
    refs_split = REFS_SPLIT_RE.split(text)
    ref_count = 0
    if len(refs_split) > 1:
        ref_count = len(re.findall(r"^\s*(?:\d+\.|\(\d+\))\s+", refs_split[1], flags=re.MULTILINE))
    cited_nums = _expand_cite_numbers(text)
    if ref_count > 0:
        missing_cites = [n for n in range(1, ref_count + 1) if n not in cited_nums]
        if missing_cites:
            msgs.append(f"[WARN] references count={ref_count}, uncited in superscripts={missing_cites}")
        else:
            msgs.append(f"[PASS] references={ref_count}/{ref_count} cited")

    # Parenthetical bloat check in body prose
    prose_lines = _extract_body_prose_lines(text)
    total_words = 0
    all_parens: list[tuple[int, str]] = []
    for lno, s in prose_lines:
        clean = _strip_allowed_parens(s)
        total_words += len(clean.split())
        for pm in re.finditer(r"\(([^()]*)\)", clean):
            inner = pm.group(1).strip()
            if inner:
                all_parens.append((lno, inner))
    rate = (100.0 * len(all_parens) / total_words) if total_words else 0.0
    long_parens = [(lno, inner) for lno, inner in all_parens if len(inner) > max_paren_chars]

    if rate > max_parens_per_100w:
        ok = False
        msgs.append(
            f"[FAIL] body prose parens={len(all_parens)} / {total_words} words = {rate:.2f}/100w (max {max_parens_per_100w:.2f})"
        )
    else:
        msgs.append(
            f"[PASS] body prose parens={len(all_parens)} / {total_words} words = {rate:.2f}/100w (max {max_parens_per_100w:.2f})"
        )

    if long_parens:
        ok = False
        msgs.append(f"[FAIL] long prose parens (>{max_paren_chars} chars)={len(long_parens)}:")
        for lno, inner in long_parens[:25]:
            msgs.append(f"   L{lno} ({len(inner)}c): ({inner[:80]}{'...' if len(inner)>80 else ''})")
        if len(long_parens) > 25:
            msgs.append(f"   ... and {len(long_parens) - 25} more")
    else:
        msgs.append(f"[PASS] long prose parens (>{max_paren_chars} chars)=0")

    return ok, msgs


def audit_docx(docx_path: Path, style_mode: str = "journal") -> tuple[bool, list[str]]:
    msgs: list[str] = []
    ok = True
    try:
        with zipfile.ZipFile(docx_path) as zf:
            bad = zf.testzip()
            if bad is not None:
                return False, [f"[FAIL] DOCX corrupt entry: {bad}"]
            names = set(zf.namelist())
            doc_bytes = zf.read("word/document.xml")
            custom_xml = zf.read("docProps/custom.xml").decode("utf-8") if "docProps/custom.xml" in names else ""
    except Exception as exc:
        return False, [f"[FAIL] DOCX open error: {exc}"]

    try:
        root = ET.fromstring(doc_bytes)
    except ET.ParseError as exc:
        return False, [f"[FAIL] DOCX word/document.xml parse error: {exc}"]

    zpref = "ZOTERO_PREF_1" in custom_xml
    omath = sum(1 for _ in root.iter(f"{M_NS}oMath"))

    # Walk XML in document order to count fldChar & reconstruct consecutive instrText per field
    b = s = e = 0
    field_stack: list[dict[str, object]] = []
    completed_instrs: list[str] = []
    for elem in root.iter():
        if elem.tag == f"{W_NS}fldChar":
            ftype = elem.get(f"{W_NS}fldCharType", "")
            if ftype == "begin":
                b += 1
                field_stack.append({"state": "instr", "parts": []})
            elif ftype == "separate":
                s += 1
                if field_stack:
                    field_stack[-1]["state"] = "result"
            elif ftype == "end":
                e += 1
                if field_stack:
                    frame = field_stack.pop()
                    parts = frame["parts"]
                    assert isinstance(parts, list)
                    completed_instrs.append("".join(parts))
        elif elem.tag == f"{W_NS}instrText":
            if field_stack and field_stack[-1]["state"] == "instr":
                parts = field_stack[-1]["parts"]
                assert isinstance(parts, list)
                parts.append(elem.text or "")

    # Validate reconstructed Zotero CSL JSON payloads
    zitems = 0
    zitems_valid = 0
    zbibl = 0
    zbibl_valid = 0
    invalid_zjson: list[str] = []

    for idx, raw_instr in enumerate(completed_instrs, 1):
        instr = raw_instr.strip()
        if "ADDIN ZOTERO_ITEM" in instr:
            zitems += 1
            m = re.match(r"^ADDIN\s+ZOTERO_ITEM\s+CSL_CITATION\s+(.*)$", instr, flags=re.DOTALL)
            if not m:
                invalid_zjson.append(f"field#{idx} ZOTERO_ITEM malformed header")
            else:
                try:
                    json.loads(m.group(1).strip())
                    zitems_valid += 1
                except json.JSONDecodeError as exc:
                    invalid_zjson.append(f"field#{idx} ZOTERO_ITEM invalid JSON: {exc.msg}")
        elif "ADDIN ZOTERO_BIBL" in instr:
            zbibl += 1
            m = re.match(r"^ADDIN\s+ZOTERO_BIBL\s+(.*?)\s+CSL_BIBLIOGRAPHY$", instr, flags=re.DOTALL)
            if not m:
                invalid_zjson.append(f"field#{idx} ZOTERO_BIBL malformed header")
            else:
                try:
                    json.loads(m.group(1).strip())
                    zbibl_valid += 1
                except json.JSONDecodeError as exc:
                    invalid_zjson.append(f"field#{idx} ZOTERO_BIBL invalid JSON: {exc.msg}")

    # Check multi-row data tables for forbidden vertical borders (journal/explainer) & cantSplit (thesis-tdtu)
    vert_border_hits: list[str] = []
    missing_cantsplit = 0
    for tbl_idx, tbl in enumerate(root.iter(f"{W_NS}tbl"), 1):
        rows = tbl.findall(f"{W_NS}tr")
        if len(rows) < 2:
            continue
        for tr in rows:
            trPr = tr.find(f"{W_NS}trPr")
            if trPr is None or trPr.find(f"{W_NS}cantSplit") is None:
                missing_cantsplit += 1
        if style_mode == "thesis-tdtu":
            continue
        tbl_pr = tbl.find(f"{W_NS}tblPr")
        if tbl_pr is not None:
            tbl_borders = tbl_pr.find(f"{W_NS}tblBorders")
            if tbl_borders is not None:
                for btag in VERT_BORDER_TAGS:
                    b_el = tbl_borders.find(f"{W_NS}{btag}")
                    if b_el is not None:
                        val = b_el.get(f"{W_NS}val")
                        if val is None or val.lower() not in ("none", "nil"):
                            vert_border_hits.append(f"tbl#{tbl_idx} tblBorders/{btag}={val!r}")
        for r_idx, tr in enumerate(rows, 1):
            for c_idx, tc in enumerate(tr.findall(f"{W_NS}tc"), 1):
                tc_pr = tc.find(f"{W_NS}tcPr")
                if tc_pr is None:
                    continue
                tc_borders = tc_pr.find(f"{W_NS}tcBorders")
                if tc_borders is None:
                    continue
                for btag in VERT_BORDER_TAGS:
                    b_el = tc_borders.find(f"{W_NS}{btag}")
                    if b_el is not None:
                        val = b_el.get(f"{W_NS}val")
                        if val is None or val.lower() not in ("none", "nil"):
                            vert_border_hits.append(f"tbl#{tbl_idx} r{r_idx}c{c_idx} tcBorders/{btag}={val!r}")

    # Check visible text runs (<w:t>) for leaked literal ADDIN ZOTERO_ and internal jargon
    visible_chunks: list[str] = []
    leaked_addin: list[str] = []
    for t_el in root.iter(f"{W_NS}t"):
        txt = t_el.text or ""
        visible_chunks.append(txt)
        if "ADDIN ZOTERO_" in txt:
            leaked_addin.append(txt[:80])
    jargon = sorted(set(m.group(0) for m in JARGON_RE.finditer(" ".join(visible_chunks))))
    docx_leaks = _find_draft_leaks(" ".join(visible_chunks))

    if zitems > 0 and not zpref:
        ok = False
        msgs.append("[FAIL] DOCX has ADDIN ZOTERO_ITEM but missing ZOTERO_PREF_1 in docProps/custom.xml")
    if b != s or s != e or field_stack:
        ok = False
        msgs.append(f"[FAIL] DOCX unbalanced fldChar begin/separate/end = {b}/{s}/{e}")
    else:
        msgs.append(
            f"[PASS] DOCX testzip=None | ZOTERO_PREF_1={zpref} | items={zitems} (valid={zitems_valid}) "
            f"| bibl={zbibl} (valid={zbibl_valid}) | fldChar={b}/{s}/{e} | oMath={omath}"
        )

    if invalid_zjson:
        ok = False
        msgs.append(f"[FAIL] DOCX invalid Zotero JSON ({len(invalid_zjson)}): {invalid_zjson[:5]}")
    elif zitems > 0 or zbibl > 0:
        msgs.append(f"[PASS] DOCX Zotero JSON valid ({zitems_valid} items, {zbibl_valid} bibl)")

    if style_mode == "thesis-tdtu":
        if missing_cantsplit > 0:
            ok = False
            msgs.append(f"[FAIL] DOCX table rows missing w:cantSplit={missing_cantsplit} (anti-split rule)")
        else:
            msgs.append("[PASS] DOCX thesis-tdtu: full-grid allowed & all table rows have w:cantSplit")
    elif vert_border_hits:
        ok = False
        msgs.append(f"[FAIL] DOCX vertical table borders found ({len(vert_border_hits)}): {vert_border_hits[:6]}")
    else:
        msgs.append("[PASS] DOCX multi-row table vertical borders=0")

    if leaked_addin:
        ok = False
        msgs.append(f"[FAIL] DOCX leaked literal 'ADDIN ZOTERO_' in <w:t> ({len(leaked_addin)}): {leaked_addin[:3]}")
    else:
        msgs.append("[PASS] DOCX leaked 'ADDIN ZOTERO_' in <w:t>=0")

    if jargon:
        ok = False
        msgs.append(f"[FAIL] DOCX internal jargon found: {jargon}")
    else:
        msgs.append("[PASS] DOCX internal jargon=0")

    if docx_leaks:
        ok = False
        msgs.append(f"[FAIL] DOCX draft/file leakage found ({len(docx_leaks)}): {docx_leaks[:12]}")
    else:
        msgs.append("[PASS] DOCX draft/file leakage=0")

    return ok, msgs


def audit_pdf(
    pdf_path: Path,
    min_fill: float,
    render_pages: bool,
    out_dir: Path | None,
    style_mode: str = "journal",
    require_toc: bool = False,
) -> tuple[bool, list[str]]:
    import pymupdf

    msgs: list[str] = []
    ok = True
    doc = pymupdf.open(str(pdf_path))
    n_pages = len(doc)
    low_pages: list[str] = []

    if render_pages:
        target = out_dir or (pdf_path.parent / "_audit_pages")
        target.mkdir(parents=True, exist_ok=True)
    else:
        target = None

    low_dpi_imgs: list[str] = []
    tiny_scale_imgs: list[str] = []
    for i, page in enumerate(doc):
        limit = page.rect.height - 40.0
        max_y = 0.0
        for blk in page.get_text("blocks"):
            if blk[3] < limit and blk[3] > max_y:
                max_y = blk[3]
        for img in page.get_images(full=True):
            xref = img[0]
            w_px, h_px = img[2], img[3]
            for rect in page.get_image_rects(xref):
                if rect.y1 < limit and rect.y1 > max_y:
                    max_y = rect.y1
                w_in = rect.width / 72.0
                h_in = rect.height / 72.0
                if w_in > 0.25 and h_in > 0.25 and w_px > 0 and h_px > 0:
                    eff_dpi = min(w_px / w_in, h_px / h_in)
                    scale_ratio = w_in / (w_px / 300.0)
                    if eff_dpi < 220.0:
                        low_dpi_imgs.append(f"p{i+1:02d}({eff_dpi:.0f}dpi)")
                    elif scale_ratio < 0.55 and w_in >= 2.0:
                        tiny_scale_imgs.append(f"p{i+1:02d}(scale={scale_ratio:.2f})")
        fill = (100.0 * max_y / limit) if limit > 0 else 0.0
        is_interior = i < n_pages - 1
        tag = "OK"
        if is_interior and fill < min_fill:
            tag = "LOW"
            low_pages.append(f"p{i+1:02d}={fill:.0f}%")
        msgs.append(f"   p{i+1:02d}: fill={fill:.0f}% (imgs={len(page.get_images())}) [{tag}]")
        if target is not None:
            pix = page.get_pixmap(dpi=130)
            pix.save(str(target / f"page_{i+1:02d}.png"))

    full_text = "\n".join(p.get_text() for p in doc)
    if require_toc and not re.search(r"\b(?:Table of Contents|MỤC LỤC|Mục lục|Contents)\b", full_text, re.IGNORECASE):
        ok = False
        msgs.insert(0, "[FAIL] PDF missing required Table of Contents (--require-toc)")
    # Detect captions for short/medium tables marooned at page bottom (split-table heuristic)
    if style_mode == "thesis-tdtu":
        orphan_tbl_caps: list[str] = []
        for i, page in enumerate(doc):
            h = page.rect.height
            for blk in page.get_text("blocks"):
                txt = blk[4].strip()
                if re.match(r"^(?:Bảng|Table)\s+\d+", txt) and blk[1] > h * 0.78:
                    orphan_tbl_caps.append(f"p{i+1:02d}:{txt[:35]}")
        if orphan_tbl_caps:
            ok = False
            msgs.insert(0, f"[FAIL] PDF orphan/split table caption near page bottom: {orphan_tbl_caps}")
        else:
            msgs.insert(0, "[PASS] PDF thesis-tdtu: 0 orphan table captions near page bottom")
    jargon = sorted(set(m.group(0) for m in JARGON_RE.finditer(full_text)))
    pdf_leaks = _find_draft_leaks(full_text)
    if pdf_leaks:
        ok = False
        msgs.insert(0, f"[FAIL] PDF draft/file leakage found ({len(pdf_leaks)}): {pdf_leaks[:12]}")
    else:
        msgs.insert(0, "[PASS] PDF draft/file leakage=0")
    if low_dpi_imgs:
        ok = False
        msgs.insert(0, f"[FAIL] PDF images below 220 effective DPI: {low_dpi_imgs[:8]}")
    else:
        msgs.insert(0, "[PASS] PDF embedded images effective DPI >= 220")
    if tiny_scale_imgs:
        msgs.insert(0, f"[WARN] PDF images aggressively downscaled (scale < 0.55; verify >=6.5pt labels): {tiny_scale_imgs[:8]}")
    if jargon:
        ok = False
        msgs.insert(0, f"[FAIL] PDF internal jargon found: {jargon}")
    else:
        msgs.insert(0, "[PASS] PDF internal jargon=0")

    if low_pages:
        ok = False
        msgs.insert(0, f"[FAIL] PDF interior pages below {min_fill:.0f}% fill: {low_pages}")
    else:
        msgs.insert(0, f"[PASS] PDF pages={n_pages}, all interior pages >= {min_fill:.0f}% fill")

    if target is not None:
        msgs.append(f"   Rendered PNGs -> {target}")

    return ok, msgs


def audit_figures_dir(fig_dir: Path) -> tuple[bool, list[str]]:
    from PIL import Image

    msgs: list[str] = []
    ok = True
    pngs = sorted(fig_dir.glob("*.png"))
    if not pngs:
        return True, [f"[WARN] No PNG files found in {fig_dir}"]
    for p in pngs:
        with Image.open(p) as im:
            dpi = im.info.get("dpi", (0, 0))
            min_dpi = min(dpi) if isinstance(dpi, tuple) and len(dpi) >= 2 else 0
            bad = []
            if im.format != "PNG":
                bad.append(f"format={im.format}")
            if im.mode != "RGB":
                bad.append(f"mode={im.mode}")
            if min_dpi < 299.0:
                bad.append(f"dpi={dpi}")
            if bad:
                ok = False
                msgs.append(f"[FAIL] {p.name}: {', '.join(bad)}")
            else:
                msgs.append(f"[PASS] {p.name}: {im.size[0]}x{im.size[1]} RGB {min_dpi:.0f} dpi")
    return ok, msgs


def audit_gate_receipts(gates_dir: Path, md_path: Path | None) -> tuple[bool, list[str]]:
    msgs: list[str] = []
    ok = True
    md_mtime = md_path.stat().st_mtime if md_path and md_path.exists() else 0.0
    for name in GATE_RECEIPTS:
        gp = gates_dir / name
        if not gp.exists():
            ok = False
            msgs.append(f"[FAIL] Missing gate receipt: {gp}")
            continue
        try:
            data = json.loads(gp.read_text(encoding="utf-8"))
        except Exception as exc:
            ok = False
            msgs.append(f"[FAIL] Corrupt gate receipt {name}: {exc}")
            continue
        status = str(data.get("status", "UNKNOWN")).upper()
        if status != "PASS":
            ok = False
            msgs.append(f"[FAIL] Gate {name}: status={status} (fail_count={data.get('fail_count', '?')})")
        elif md_mtime and (gp.stat().st_mtime < md_mtime - 2.0):
            ok = False
            msgs.append(f"[FAIL] Gate {name} is stale (older than {md_path.name})")
        else:
            msgs.append(f"[PASS] Gate {name}: PASS")
    return ok, msgs


def main() -> int:
    ap = argparse.ArgumentParser(description="Audit academic manuscript Markdown, DOCX, PDF, figures, and verification gates.")
    ap.add_argument("--md", type=Path, help="Path to source Markdown file")
    ap.add_argument("--docx", type=Path, help="Path to compiled DOCX file")
    ap.add_argument("--pdf", type=Path, help="Path to compiled PDF file")
    ap.add_argument("--max-parens-per-100w", type=float, default=2.0)
    ap.add_argument("--max-paren-chars", type=int, default=35)
    ap.add_argument("--max-abstract-words", type=int, default=250)
    ap.add_argument("--allow-tbd-in-abstract", action="store_true")
    ap.add_argument("--doc-type", choices=("auto", "article", "protocol"), default="auto")
    ap.add_argument("--style-mode", choices=("journal", "explainer", "thesis-tdtu"), default="journal", help="Format rule preset (thesis-tdtu allows full-grid tables and checks cantSplit/split-tables).")
    ap.add_argument("--require-toc", action="store_true", help="Fail if PDF lacks a Table of Contents heading.")
    ap.add_argument("--figures-dir", type=Path, default=None, help="Verify all PNGs are RGB, zero alpha, >=300 DPI")
    ap.add_argument("--gates-dir", type=Path, default=None, help="Directory holding the 3 scientific gate JSON receipts")
    ap.add_argument("--require-gates", action="store_true", help="Fail if any of the 3 scientific gate receipts is missing, stale, or FAIL")
    ap.add_argument("--write-receipt", type=Path, default=None, help="Optional JSON summary receipt path")
    ap.add_argument("--min-fill", type=float, default=78.0)
    ap.add_argument("--render-pages", action="store_true")
    ap.add_argument("--out-dir", type=Path, default=None)
    args = ap.parse_args()

    all_ok = True
    sections: dict[str, list[str]] = {}
    if args.md:
        print(f"=== Markdown Audit: {args.md} ===")
        ok, msgs = audit_markdown(
            args.md,
            args.max_parens_per_100w,
            args.max_paren_chars,
            max_abstract_words=args.max_abstract_words,
            allow_tbd_in_abstract=args.allow_tbd_in_abstract,
            doc_type=args.doc_type,
        )
        print("\n".join(msgs))
        sections["markdown"] = msgs
        all_ok = all_ok and ok
    if args.docx:
        print(f"\n=== DOCX Audit: {args.docx} ===")
        ok, msgs = audit_docx(args.docx, style_mode=args.style_mode)
        print("\n".join(msgs))
        sections["docx"] = msgs
        all_ok = all_ok and ok
    if args.pdf:
        print(f"\n=== PDF Audit: {args.pdf} ===")
        ok, msgs = audit_pdf(
            args.pdf, args.min_fill, args.render_pages, args.out_dir,
            style_mode=args.style_mode, require_toc=args.require_toc,
        )
        print("\n".join(msgs))
        sections["pdf"] = msgs
        all_ok = all_ok and ok
    if args.figures_dir:
        print(f"\n=== Figures Audit: {args.figures_dir} ===")
        ok, msgs = audit_figures_dir(args.figures_dir)
        print("\n".join(msgs))
        sections["figures"] = msgs
        all_ok = all_ok and ok
    if args.require_gates or args.gates_dir:
        gdir = args.gates_dir or (args.md.parent if args.md else Path("."))
        print(f"\n=== Scientific Gate Receipts: {gdir} ===")
        ok, msgs = audit_gate_receipts(gdir, args.md)
        print("\n".join(msgs))
        sections["gates"] = msgs
        all_ok = all_ok and ok

    overall = "PASS" if all_ok else "FAIL"
    print(f"\nOVERALL: {overall}")
    if args.write_receipt:
        args.write_receipt.parent.mkdir(parents=True, exist_ok=True)
        args.write_receipt.write_text(
            json.dumps(
                {
                    "overall": overall,
                    "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                    "md": str(args.md) if args.md else None,
                    "docx": str(args.docx) if args.docx else None,
                    "pdf": str(args.pdf) if args.pdf else None,
                    "sections": sections,
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
