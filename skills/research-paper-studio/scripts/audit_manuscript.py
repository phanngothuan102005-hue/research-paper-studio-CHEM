"""Generic manuscript QA auditor for Markdown, typeset PDF, and live-Zotero DOCX.

Usage:
    python audit_manuscript.py --md paper.md --pdf paper.pdf --docx paper.docx --render-pages
"""
from __future__ import annotations

import argparse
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


def audit_markdown(md_path: Path, max_parens_per_100w: float, max_paren_chars: int) -> tuple[bool, list[str]]:
    text = md_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    msgs: list[str] = []
    ok = True

    em_count = text.count("—")
    bt_count = text.count("`")
    ph_count = text.count("[PLACEHOLDER")
    jargon_hits = sorted(set(m.group(0) for m in JARGON_RE.finditer(text)))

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


def audit_docx(docx_path: Path) -> tuple[bool, list[str]]:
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

    # Check multi-row data tables for forbidden vertical borders (tblBorders & tcBorders)
    vert_border_hits: list[str] = []
    for tbl_idx, tbl in enumerate(root.iter(f"{W_NS}tbl"), 1):
        rows = tbl.findall(f"{W_NS}tr")
        if len(rows) < 2:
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

    if vert_border_hits:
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

    return ok, msgs


def audit_pdf(pdf_path: Path, min_fill: float, render_pages: bool, out_dir: Path | None) -> tuple[bool, list[str]]:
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

    for i, page in enumerate(doc):
        limit = page.rect.height - 40.0
        max_y = 0.0
        for blk in page.get_text("blocks"):
            if blk[3] < limit and blk[3] > max_y:
                max_y = blk[3]
        for img in page.get_images(full=True):
            for rect in page.get_image_rects(img[0]):
                if rect.y1 < limit and rect.y1 > max_y:
                    max_y = rect.y1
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
    jargon = sorted(set(m.group(0) for m in JARGON_RE.finditer(full_text)))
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


def main() -> int:
    ap = argparse.ArgumentParser(description="Audit academic manuscript Markdown, DOCX, and PDF quality.")
    ap.add_argument("--md", type=Path, help="Path to source Markdown file")
    ap.add_argument("--docx", type=Path, help="Path to compiled DOCX file")
    ap.add_argument("--pdf", type=Path, help="Path to compiled PDF file")
    ap.add_argument("--max-parens-per-100w", type=float, default=2.0)
    ap.add_argument("--max-paren-chars", type=int, default=35)
    ap.add_argument("--min-fill", type=float, default=78.0)
    ap.add_argument("--render-pages", action="store_true")
    ap.add_argument("--out-dir", type=Path, default=None)
    args = ap.parse_args()

    all_ok = True
    if args.md:
        print(f"=== Markdown Audit: {args.md} ===")
        ok, msgs = audit_markdown(args.md, args.max_parens_per_100w, args.max_paren_chars)
        print("\n".join(msgs))
        all_ok = all_ok and ok
    if args.docx:
        print(f"\n=== DOCX Audit: {args.docx} ===")
        ok, msgs = audit_docx(args.docx)
        print("\n".join(msgs))
        all_ok = all_ok and ok
    if args.pdf:
        print(f"\n=== PDF Audit: {args.pdf} ===")
        ok, msgs = audit_pdf(args.pdf, args.min_fill, args.render_pages, args.out_dir)
        print("\n".join(msgs))
        all_ok = all_ok and ok

    print(f"\nOVERALL: {'PASS' if all_ok else 'FAIL'}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
