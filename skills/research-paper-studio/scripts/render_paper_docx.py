"""Compile a Markdown manuscript to an editable Word (.docx) document.

Features:
- 1-column continuous or 2-column journal layout (continuous section break after Abstract)
- US Letter or A4 page size with dynamically computed printable widths
- General recursive-descent LaTeX -> native editable Word OMML (<m:oMath>) equations
- Optional live Zotero OOXML citation & bibliography fields from any CSL-JSON library
- Authentic 3-line booktabs tables (zero vertical borders, proportional column widths)
- Running headers (suppressed on page 1) & native PAGE / NUMPAGES footer fields
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

from PIL import Image
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Inches, Pt, RGBColor

INCH_TO_DXA = 1440
COL_GAP_IN = 0.25  # 360 twips

CSL_STYLE_MAP: dict[str, str] = {
    "acs": "http://www.zotero.org/styles/american-chemical-society",
    "apa": "http://www.zotero.org/styles/apa",
    "ieee": "http://www.zotero.org/styles/ieee",
    "nature": "http://www.zotero.org/styles/nature",
    "rsc": "http://www.zotero.org/styles/royal-society-of-chemistry",
    "elsevier": "http://www.zotero.org/styles/elsevier-with-titles",
}

INK_HEX = "111827"
RULE_HEX = "0F172A"
MUTED_HEX = "475569"
LIGHT_RULE_HEX = "CBD5E1"
ALT_ROW_HEX = "F8FAFC"
NOTE_BG_HEX = "F1F5F9"
TBD_BG_HEX = "FEF7E0"

INK_RGB = RGBColor(0x11, 0x18, 0x27)
RULE_RGB = RGBColor(0x0F, 0x17, 0x2A)
MUTED_RGB = RGBColor(0x47, 0x55, 0x69)
TBD_RGB = RGBColor(0x7C, 0x4D, 0x00)

SUP_TRANS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻∗", "0123456789+−*")
SUB_TRANS = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")

SUP_TOKEN_RE = re.compile(r"([⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻∗]+(?:[,⁻][⁰¹²³⁴⁵⁶⁷⁸⁹]+)*)")
SUB_TOKEN_RE = re.compile(r"([₀₁₂₃₄₅₆₇₈₉]+)")
BRACKET_CIT_RE = re.compile(r"(\[\d+(?:\s*[–-]\s*\d+)?(?:\s*,\s*\d+(?:\s*[–-]\s*\d+)?)*\])")
URL_RE = re.compile(r"(https?://[^\s<>)\]]+)")
TBD_RE = re.compile(r"(\[TBD:[^\]]*\])")
INLINE_MD_RE = re.compile(r"(\*\*\*[^*]+?\*\*\*|\*\*[^*]+?\*\*|\*[^*\n]+?\*|(?<!\\)\$(?!\s)[^$\n]+?(?<!\s)\$)")

NBSP_UNIT_RE = re.compile(
    r"(\d)\s+(°C|°F|Å³?|μg|µg|mg|kg|ng|pg|mL|μL|µL|nL|cm|mm|nm|μm|µm|pm|km|"
    r"mN|kN|cm⁻³|cm⁻¹|m⁻²|kPa|MPa|GPa|mbar|bar|atm|Pa|kDa|Da|"
    r"wt%|vol%|mol%|at%|mmol|μmol|µmol|nmol|mol|mM|μM|µM|nM|"
    r"eV|keV|MeV|kJ|mW|kW|mV|kV|mA|μA|µA|Hz|kHz|MHz|GHz|rpm|"
    r"min|ms|μs|µs|ns|ppm|ppb|ppt|[gshdLKJNWMVA])(?=\b|[^A-Za-z]|$)"
)

SCI_SUB_TAIL = (
    r"(?:[0-9]{1,3}|[a-z][0-9]?|[A-Z][a-z]?|"
    r"max|min|ref|std|rel|abs|eff|app|exp|cal|obs|avg|wet|dry|lim|sat|eq|"
    r"ox|red|in|out|tot|net|opt|bulk|disp|blank|analyte|cat|ads|des|int|ext|"
    r"sys|sol|liq|gas|vol|surf|init|fin|crit|th|BET|SV|MIP|NIP|IP|UV|IR|MS|"
    r"ID|LOQ|LOD|CV|SD|ex|em|yx|a2)"
)
INLINE_SUB_ALLOW_RE = re.compile(rf"^_({SCI_SUB_TAIL})(?![A-Za-z0-9_])")
WORD_SUB_ALLOW_RE = re.compile(
    rf"(?<![A-Za-z0-9_])(pK|RSD|LOD|LOQ|ΔRatio|Ratio|IF|CR|IC|EC|LD|LC|"
    rf"[CSPKLFIRYVMTNDEHGABQWZkrtmncpλρστεΔ])_({SCI_SUB_TAIL})(?![A-Za-z0-9_])"
)


@dataclass
class BuildContext:
    accent_hex: str
    accent_rgb: RGBColor
    page_width_in: float
    page_height_in: float
    margin_lr_in: float
    margin_top_in: float
    margin_bottom_in: float
    printable_width_in: float
    col_width_in: float
    layout: str
    csl_by_id: dict[int, dict]
    csl_style_url: str
    session_id: str
    cite_brackets: bool
    cit_count: int = 0


def _hex_to_rgb(hex_color: str) -> tuple[str, RGBColor]:
    clean = hex_color.strip().lstrip("#")
    if len(clean) == 3:
        clean = "".join(c * 2 for c in clean)
    if not re.fullmatch(r"[0-9A-Fa-f]{6}", clean):
        raise ValueError(f"Invalid hex color: {hex_color}")
    r, g, b = int(clean[0:2], 16), int(clean[2:4], 16), int(clean[4:6], 16)
    return clean.upper(), RGBColor(r, g, b)


def _resolve_csl_style(style_arg: str) -> str:
    s = style_arg.strip()
    if s.startswith("http://") or s.startswith("https://"):
        return s
    key = s.lower()
    if key in CSL_STYLE_MAP:
        return CSL_STYLE_MAP[key]
    return f"http://www.zotero.org/styles/{key}"


def _default_session_id(docx_path: Path) -> str:
    digest = hashlib.sha1(docx_path.name.encode("utf-8")).hexdigest()
    return digest[:10].lower()


def _load_csl_library(csl_json_path: Path | None) -> dict[int, dict]:
    if csl_json_path is None:
        return {}
    if not csl_json_path.exists():
        raise FileNotFoundError(f"CSL-JSON file not found: {csl_json_path}")
    items = json.loads(csl_json_path.read_text(encoding="utf-8-sig"))
    if not isinstance(items, list):
        raise ValueError("CSL-JSON must be a JSON array of reference objects.")
    mapping: dict[int, dict] = {}
    for idx, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            continue
        mapping[idx] = item
    return mapping


def _protect_units(text: str) -> str:
    return NBSP_UNIT_RE.sub("\\1\u00a0\\2", text)


# ---------- Zotero OOXML Field Builders ----------

def _parse_sup_citation_nums(tok: str, prev_char: str, ctx: BuildContext) -> list[int] | None:
    if not ctx.csl_by_id:
        return None
    max_id = len(ctx.csl_by_id)
    if tok.startswith("⁻") or "⁺" in tok or "∗" in tok or prev_char.isdigit():
        return None
    if tok in ("²", "³") and prev_char in ("R", "m", "Å", "χ", "β", "η", "ω"):
        return None
    if prev_char and prev_char not in ".,;:)]\"'”abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ":
        return None
    nums: list[int] = []
    for part in tok.split(","):
        part = part.strip()
        if not part:
            return None
        if "⁻" in part:
            ps = part.split("⁻")
            if len(ps) != 2 or not ps[0] or not ps[1]:
                return None
            a_s, b_s = ps[0].translate(SUP_TRANS), ps[1].translate(SUP_TRANS)
            if not (a_s.isdigit() and b_s.isdigit()):
                return None
            a, b = int(a_s), int(b_s)
            if not (1 <= a <= b <= max_id):
                return None
            nums.extend(range(a, b + 1))
        else:
            val_s = part.translate(SUP_TRANS)
            if not val_s.isdigit():
                return None
            v = int(val_s)
            if not (1 <= v <= max_id):
                return None
            nums.append(v)
    if not nums or any(n not in ctx.csl_by_id for n in nums):
        return None
    return nums


def _parse_bracket_citation_nums(bracket_tok: str, ctx: BuildContext) -> list[int] | None:
    if not ctx.csl_by_id or not ctx.cite_brackets:
        return None
    max_id = len(ctx.csl_by_id)
    inner = bracket_tok[1:-1].strip()
    nums: list[int] = []
    for part in inner.split(","):
        part = part.strip()
        if not part:
            return None
        if "–" in part or "-" in part:
            ps = re.split(r"\s*[–-]\s*", part)
            if len(ps) != 2 or not (ps[0].isdigit() and ps[1].isdigit()):
                return None
            a, b = int(ps[0]), int(ps[1])
            if not (1 <= a <= b <= max_id):
                return None
            nums.extend(range(a, b + 1))
        else:
            if not part.isdigit():
                return None
            v = int(part)
            if not (1 <= v <= max_id):
                return None
            nums.append(v)
    if not nums or any(n not in ctx.csl_by_id for n in nums):
        return None
    return nums


def _add_fld_char(paragraph, fld_type: str) -> None:
    r = OxmlElement("w:r")
    fc = OxmlElement("w:fldChar")
    fc.set(qn("w:fldCharType"), fld_type)
    r.append(fc)
    paragraph._p.append(r)


def _add_instr_text_chunked(paragraph, instr: str, chunk_size: int = 180) -> None:
    for i in range(0, len(instr), chunk_size):
        chunk = instr[i : i + chunk_size]
        r = OxmlElement("w:r")
        it = OxmlElement("w:instrText")
        it.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        it.text = chunk
        r.append(it)
        paragraph._p.append(r)


def _emit_zotero_citation_field(
    paragraph,
    ctx: BuildContext,
    nums: list[int],
    display_text: str,
    *,
    font_name: str,
    font_size: float,
    color: RGBColor,
    bold: bool,
    italic: bool,
    sup: bool = True,
    shading_hex: str | None = None,
) -> None:
    ctx.cit_count += 1
    cit_items = [
        {
            "id": n,
            "uris": [f"http://zotero.org/users/local/{ctx.session_id}/items/REF{n:03d}"],
            "itemData": ctx.csl_by_id[n],
        }
        for n in nums
    ]
    formatted = f"<sup>{display_text}</sup>" if sup else display_text
    payload = {
        "citationID": f"{ctx.session_id}c{ctx.cit_count:03d}",
        "properties": {
            "formattedCitation": formatted,
            "plainCitation": display_text,
            "noteIndex": 0,
        },
        "citationItems": cit_items,
        "schema": "https://github.com/citation-style-language/schema/raw/master/csl-citation.json",
    }
    instr = (
        " ADDIN ZOTERO_ITEM CSL_CITATION "
        + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        + " "
    )
    _add_fld_char(paragraph, "begin")
    _add_instr_text_chunked(paragraph, instr)
    _add_fld_char(paragraph, "separate")
    _add_run(
        paragraph,
        display_text,
        ctx=ctx,
        font_name=font_name,
        font_size=font_size,
        color=color,
        bold=bold,
        italic=italic,
        sup=sup,
        shading_hex=shading_hex,
        convert_scripts=False,
        enable_zotero=False,
    )
    _add_fld_char(paragraph, "end")


def _inject_zotero_custom_props(docx_path: Path, session_id: str, csl_style_url: str) -> None:
    pref_xml = (
        '<data data-version="3" zotero-version="7.0.0">'
        f'<session id="{xml_escape(session_id)}"/>'
        f'<style id="{xml_escape(csl_style_url)}" '
        'locale="en-US" hasBibliography="1" bibliographyStyleHasBeenSet="1"/>'
        '<prefs><pref name="fieldType" value="Field"/></prefs>'
        "</data>"
    )
    custom_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties" '
        'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
        '<property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="2" name="ZOTERO_PREF_1">'
        f"<vt:lpwstr>{xml_escape(pref_xml)}</vt:lpwstr>"
        "</property></Properties>"
    ).encode("utf-8")

    raw_bytes = docx_path.read_bytes()
    buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zin, zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zout:
        existing_names = set(zin.namelist())
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "[Content_Types].xml":
                txt = data.decode("utf-8")
                if "/docProps/custom.xml" not in txt:
                    override = (
                        '<Override PartName="/docProps/custom.xml" '
                        'ContentType="application/vnd.openxmlformats-officedocument.custom-properties+xml"/>'
                    )
                    txt = txt.replace("</Types>", override + "</Types>")
                    data = txt.encode("utf-8")
            elif item.filename == "_rels/.rels":
                txt = data.decode("utf-8")
                if "docProps/custom.xml" not in txt:
                    nums = [int(x) for x in re.findall(r'Id="rId(\d+)"', txt)]
                    new_id = f"rId{(max(nums) + 1) if nums else 1}"
                    rel = (
                        f'<Relationship Id="{new_id}" '
                        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/custom-properties" '
                        'Target="docProps/custom.xml"/>'
                    )
                    txt = txt.replace("</Relationships>", rel + "</Relationships>")
                    data = txt.encode("utf-8")
            elif item.filename == "docProps/custom.xml":
                data = custom_xml
            zout.writestr(item, data)
        if "docProps/custom.xml" not in existing_names:
            zout.writestr("docProps/custom.xml", custom_xml)
    docx_path.write_bytes(buf.getvalue())


# ---------- XML Styling Helpers ----------

def _set_run_shading(run, fill_hex: str) -> None:
    rPr = run._r.get_or_add_rPr()
    rPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{fill_hex}"/>'))


def _set_cell_shading(cell, fill_hex: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    for ex in tcPr.findall(qn("w:shd")):
        tcPr.remove(ex)
    tcPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{fill_hex}"/>'))


def _set_cell_margins(cell, top_pt: float = 2.8, bottom_pt: float = 2.8, left_pt: float = 3.2, right_pt: float = 3.2) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    for ex in tcPr.findall(qn("w:tcMar")):
        tcPr.remove(ex)
    tcMar = OxmlElement("w:tcMar")
    for side, pts in (("top", top_pt), ("bottom", bottom_pt), ("left", left_pt), ("right", right_pt)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(int(round(pts * 20))))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def _set_cell_borders(
    cell,
    *,
    top: tuple[str, str] | None = None,
    bottom: tuple[str, str] | None = None,
    left: tuple[str, str] | None = None,
    right: tuple[str, str] | None = None,
) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    for ex in tcPr.findall(qn("w:tcBorders")):
        tcPr.remove(ex)
    parts = [f'<w:tcBorders {nsdecls("w")}>']
    for side, spec in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        if spec is None:
            parts.append(f'<w:{side} w:val="none"/>')
        else:
            sz, col = spec
            parts.append(f'<w:{side} w:val="single" w:sz="{sz}" w:space="0" w:color="{col}"/>')
    parts.append("</w:tcBorders>")
    tcPr.append(parse_xml("".join(parts)))


def _set_table_no_borders(table) -> None:
    tblPr = table._tbl.tblPr
    for ex in tblPr.findall(qn("w:tblBorders")):
        tblPr.remove(ex)
    tblPr.append(
        parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            '<w:top w:val="none"/><w:bottom w:val="none"/><w:left w:val="none"/>'
            '<w:right w:val="none"/><w:insideH w:val="none"/><w:insideV w:val="none"/>'
            "</w:tblBorders>"
        )
    )


def _set_table_grid_borders(table) -> None:
    tblPr = table._tbl.tblPr
    for ex in tblPr.findall(qn("w:tblBorders")):
        tblPr.remove(ex)
    tblPr.append(
        parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            f'<w:top w:val="single" w:sz="4" w:space="0" w:color="111111"/>'
            f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="111111"/>'
            f'<w:left w:val="single" w:sz="4" w:space="0" w:color="111111"/>'
            f'<w:right w:val="single" w:sz="4" w:space="0" w:color="111111"/>'
            f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="111111"/>'
            f'<w:insideV w:val="single" w:sz="4" w:space="0" w:color="111111"/>'
            "</w:tblBorders>"
        )
    )


def _set_table_booktabs_borders(table) -> None:
    tblPr = table._tbl.tblPr
    for ex in tblPr.findall(qn("w:tblBorders")):
        tblPr.remove(ex)
    tblPr.append(
        parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            f'<w:top w:val="single" w:sz="12" w:space="0" w:color="{RULE_HEX}"/>'
            f'<w:bottom w:val="single" w:sz="12" w:space="0" w:color="{RULE_HEX}"/>'
            '<w:left w:val="none"/><w:right w:val="none"/>'
            '<w:insideH w:val="none"/><w:insideV w:val="none"/>'
            "</w:tblBorders>"
        )
    )


def _set_table_fixed_widths_in(table, col_widths_in: list[float]) -> None:
    col_dxa = [int(round(w * INCH_TO_DXA)) for w in col_widths_in]
    total_dxa = sum(col_dxa)
    tblPr = table._tbl.tblPr
    for tag in ("w:tblW", "w:tblLayout"):
        for ex in tblPr.findall(qn(tag)):
            tblPr.remove(ex)
    tblW = OxmlElement("w:tblW")
    tblW.set(qn("w:w"), str(total_dxa))
    tblW.set(qn("w:type"), "dxa")
    tblPr.append(tblW)

    tblLayout = OxmlElement("w:tblLayout")
    tblLayout.set(qn("w:type"), "fixed")
    tblPr.append(tblLayout)

    tblGrid = table._tbl.tblGrid
    if tblGrid is not None:
        for ch in list(tblGrid):
            tblGrid.remove(ch)
        for d in col_dxa:
            gc = OxmlElement("w:gridCol")
            gc.set(qn("w:w"), str(d))
            tblGrid.append(gc)

    for row in table.rows:
        for idx, d in enumerate(col_dxa):
            if idx < len(row.cells):
                tcPr = row.cells[idx]._tc.get_or_add_tcPr()
                for ex in tcPr.findall(qn("w:tcW")):
                    tcPr.remove(ex)
                tcW = OxmlElement("w:tcW")
                tcW.set(qn("w:w"), str(d))
                tcW.set(qn("w:type"), "dxa")
                tcPr.append(tcW)


def _set_paragraph_border(
    paragraph,
    *,
    top: tuple[str, str] | None = None,
    bottom: tuple[str, str] | None = None,
    left: tuple[str, str] | None = None,
    space: str = "3",
) -> None:
    pPr = paragraph._p.get_or_add_pPr()
    for ex in pPr.findall(qn("w:pBdr")):
        pPr.remove(ex)
    parts = [f'<w:pBdr {nsdecls("w")}>']
    if top:
        parts.append(f'<w:top w:val="single" w:sz="{top[0]}" w:space="{space}" w:color="{top[1]}"/>')
    if bottom:
        parts.append(f'<w:bottom w:val="single" w:sz="{bottom[0]}" w:space="{space}" w:color="{bottom[1]}"/>')
    if left:
        parts.append(f'<w:left w:val="single" w:sz="{left[0]}" w:space="6" w:color="{left[1]}"/>')
    parts.append("</w:pBdr>")
    pPr.append(parse_xml("".join(parts)))


def _set_section_columns(section, num_cols: int, space_twips: int = 360) -> None:
    sectPr = section._sectPr
    for ex in sectPr.findall(qn("w:cols")):
        sectPr.remove(ex)
    cols = OxmlElement("w:cols")
    cols.set(qn("w:num"), str(num_cols))
    if num_cols > 1:
        cols.set(qn("w:space"), str(space_twips))
    sectPr.append(cols)


def _add_continuous_section(doc: Document, ctx: BuildContext, num_cols: int) -> None:
    sec = doc.add_section(WD_SECTION.CONTINUOUS)
    sec.page_width = Inches(ctx.page_width_in)
    sec.page_height = Inches(ctx.page_height_in)
    sec.left_margin = Inches(ctx.margin_lr_in)
    sec.right_margin = Inches(ctx.margin_lr_in)
    sec.top_margin = Inches(ctx.margin_top_in)
    sec.bottom_margin = Inches(ctx.margin_bottom_in)
    sec.header_distance = Inches(0.32)
    sec.footer_distance = Inches(0.32)
    sec.different_first_page_header_footer = False
    sec.header.is_linked_to_previous = True
    sec.footer.is_linked_to_previous = True
    _set_section_columns(sec, num_cols, space_twips=int(round(COL_GAP_IN * INCH_TO_DXA)))


def _add_field(
    paragraph,
    field_name: str,
    font_name: str = "Arial",
    font_size: float = 7.5,
    color: RGBColor = MUTED_RGB,
    bold: bool = False,
) -> None:
    r = paragraph.add_run()
    r.font.name = font_name
    r.font.size = Pt(font_size)
    r.font.color.rgb = color
    r.bold = bold
    r._r.append(parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="begin"/>'))
    r._r.append(parse_xml(f'<w:instrText {nsdecls("w")} xml:space="preserve"> {field_name} </w:instrText>'))
    r._r.append(parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="separate"/>'))
    r._r.append(parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="end"/>'))


def _add_hyperlink(paragraph, url: str, link_hex: str, font_name: str = "Georgia", font_size: float = 7.6) -> None:
    part = paragraph.part
    r_id = part.relate_to(url, RT.HYPERLINK, is_external=True)
    hl = OxmlElement("w:hyperlink")
    hl.set(qn("r:id"), r_id)
    new_run = OxmlElement("w:r")
    rPr = OxmlElement("w:rPr")
    rFonts = OxmlElement("w:rFonts")
    rFonts.set(qn("w:ascii"), font_name)
    rFonts.set(qn("w:hAnsi"), font_name)
    rPr.append(rFonts)
    sz = OxmlElement("w:sz")
    sz.set(qn("w:val"), str(int(round(font_size * 2))))
    rPr.append(sz)
    col = OxmlElement("w:color")
    col.set(qn("w:val"), link_hex)
    rPr.append(col)
    u = OxmlElement("w:u")
    u.set(qn("w:val"), "single")
    rPr.append(u)
    new_run.append(rPr)
    t = OxmlElement("w:t")
    t.text = url
    new_run.append(t)
    hl.append(new_run)
    paragraph._p.append(hl)


# ---------- General Recursive-Descent LaTeX -> OMML Builder ----------

GREEK_MAP: dict[str, str] = {
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ",
    "epsilon": "ε", "varepsilon": "ε", "zeta": "ζ", "eta": "η",
    "theta": "θ", "vartheta": "ϑ", "iota": "ι", "kappa": "κ",
    "lambda": "λ", "mu": "μ", "nu": "ν", "xi": "ξ",
    "pi": "π", "varpi": "ϖ", "rho": "ρ", "varrho": "ϱ",
    "sigma": "σ", "varsigma": "ς", "tau": "τ", "upsilon": "υ",
    "phi": "φ", "varphi": "φ", "chi": "χ", "psi": "ψ", "omega": "ω",
    "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ",
    "Xi": "Ξ", "Pi": "Π", "Sigma": "Σ", "Upsilon": "Υ",
    "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω",
}

OP_MAP: dict[str, tuple[str, bool]] = {
    "times": ("×", True), "div": ("÷", True), "pm": ("±", True), "mp": ("∓", True),
    "cdot": ("·", False), "cdots": ("⋯", False), "ldots": ("…", False), "dots": ("…", False),
    "vdots": ("⋮", False), "ddots": ("⋱", False),
    "le": ("≤", True), "leq": ("≤", True), "ge": ("≥", True), "geq": ("≥", True),
    "ne": ("≠", True), "neq": ("≠", True), "approx": ("≈", True), "equiv": ("≡", True),
    "sim": ("∼", True), "simeq": ("≃", True), "cong": ("≅", True), "propto": ("∝", True),
    "ll": ("≪", True), "gg": ("≫", True),
    "to": ("→", True), "rightarrow": ("→", True), "leftarrow": ("←", True),
    "leftrightarrow": ("↔", True), "Rightarrow": ("⇒", True), "Leftarrow": ("⇐", True),
    "Leftrightarrow": ("⇔", True), "mapsto": ("↦", True),
    "infty": ("∞", False), "partial": ("∂", False), "nabla": ("∇", False),
    "sum": ("∑", False), "prod": ("∏", False), "int": ("∫", False),
    "iint": ("∬", False), "oint": ("∮", False),
    "in": ("∈", True), "notin": ("∉", True), "subset": ("⊂", True), "subseteq": ("⊆", True),
    "supset": ("⊃", True), "supseteq": ("⊇", True), "cup": ("∪", True), "cap": ("∩", True),
    "emptyset": ("∅", False), "forall": ("∀", False), "exists": ("∃", False),
    "neg": ("¬", False), "wedge": ("∧", True), "vee": ("∨", True),
    "perp": ("⊥", True), "parallel": ("∥", True), "angle": ("∠", False),
    "circ": ("°", False), "degree": ("°", False), "prime": ("′", False),
    "hbar": ("ℏ", False), "ell": ("ℓ", False),
    "langle": ("⟨", False), "rangle": ("⟩", False),
    "quad": ("   ", False), "qquad": ("      ", False),
}

FUNC_NAMES: set[str] = {
    "cos", "sin", "tan", "cot", "sec", "csc",
    "arcsin", "arccos", "arctan", "sinh", "cosh", "tanh",
    "log", "ln", "exp", "lim", "min", "max", "sup", "inf",
    "det", "arg", "deg", "dim", "ker", "hom", "mod", "erf", "erfc",
}

ACCENT_MAP: dict[str, str] = {
    "bar": "\u0304",
    "hat": "\u0302",
    "tilde": "\u0303",
    "vec": "\u20d7",
    "dot": "\u0307",
    "ddot": "\u0308",
}

DELIM_MAP: dict[str, str] = {
    "(": "(", ")": ")", "[": "[", "]": "]", "|": "|",
    "{": "{", "}": "}", "\\{": "{", "\\}": "}",
    "\\|": "‖", "\\langle": "⟨", "\\rangle": "⟩",
    "\\lfloor": "⌊", "\\rfloor": "⌋", "\\lceil": "⌈", "\\rceil": "⌉",
    ".": "",
}

SPACING_CMDS: dict[str, str] = {
    ",": "\u2009", ";": "\u2005", ":": "\u2005", " ": " ", "!": "",
}


def _xml_attr(val: str) -> str:
    return val.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _om_r(text: str, italic: bool = False, bold: bool = False, sz_half_pt: int = 20) -> str:
    if not text:
        return ""
    if bold and italic:
        sty = '<m:sty m:val="bi"/>'
    elif bold:
        sty = '<m:sty m:val="b"/>'
    elif italic:
        sty = ""
    else:
        sty = '<m:sty m:val="p"/>'
    esc = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return (
        f"<m:r><m:rPr>{sty}</m:rPr>"
        f'<w:rPr><w:rFonts w:ascii="Cambria Math" w:hAnsi="Cambria Math"/><w:sz w:val="{sz_half_pt}"/></w:rPr>'
        f'<m:t xml:space="preserve">{esc}</m:t></m:r>'
    )


def _om_f(num: str, den: str) -> str:
    return f"<m:f><m:num>{num or _om_r('')}</m:num><m:den>{den or _om_r('')}</m:den></m:f>"


def _om_sub(base: str, sub: str) -> str:
    return f"<m:sSub><m:e>{base}</m:e><m:sub>{sub}</m:sub></m:sSub>"


def _om_sup(base: str, sup: str) -> str:
    return f"<m:sSup><m:e>{base}</m:e><m:sup>{sup}</m:sup></m:sSup>"


def _om_subsup(base: str, sub: str, sup: str) -> str:
    return f"<m:sSubSup><m:e>{base}</m:e><m:sub>{sub}</m:sub><m:sup>{sup}</m:sup></m:sSubSup>"


def _om_rad(body: str, deg: str | None = None) -> str:
    if deg is None:
        return f'<m:rad><m:radPr><m:degHide m:val="1"/></m:radPr><m:deg/><m:e>{body}</m:e></m:rad>'
    return f"<m:rad><m:deg>{deg}</m:deg><m:e>{body}</m:e></m:rad>"


def _om_delim(inner: str, beg: str = "(", end: str = ")") -> str:
    return (
        f'<m:d><m:dPr><m:begChr m:val="{_xml_attr(beg)}"/><m:endChr m:val="{_xml_attr(end)}"/></m:dPr>'
        f"<m:e>{inner}</m:e></m:d>"
    )


class _LatexOMMLParser:
    def __init__(self, tex: str, sz_half_pt: int = 20) -> None:
        self.s = tex
        self.n = len(tex)
        self.pos = 0
        self.sz = sz_half_pt

    def _skip_ws(self) -> None:
        while self.pos < self.n and self.s[self.pos].isspace():
            self.pos += 1

    def _read_braced_raw(self) -> str:
        self._skip_ws()
        if self.pos >= self.n:
            return ""
        if self.s[self.pos] != "{":
            if self.s[self.pos] == "\\":
                start = self.pos
                self.pos += 1
                if self.pos < self.n and self.s[self.pos].isalpha():
                    while self.pos < self.n and self.s[self.pos].isalpha():
                        self.pos += 1
                elif self.pos < self.n:
                    self.pos += 1
                return self.s[start:self.pos]
            ch = self.s[self.pos]
            self.pos += 1
            return ch
        self.pos += 1
        depth = 1
        start = self.pos
        while self.pos < self.n and depth > 0:
            ch = self.s[self.pos]
            if ch == "\\" and self.pos + 1 < self.n:
                self.pos += 2
                continue
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    res = self.s[start:self.pos]
                    self.pos += 1
                    return res
            self.pos += 1
        return self.s[start:]

    def _read_bracket_raw(self) -> str | None:
        saved = self.pos
        self._skip_ws()
        if self.pos >= self.n or self.s[self.pos] != "[":
            self.pos = saved
            return None
        self.pos += 1
        depth = 1
        start = self.pos
        while self.pos < self.n and depth > 0:
            ch = self.s[self.pos]
            if ch == "[":
                depth += 1
            elif ch == "]":
                depth -= 1
                if depth == 0:
                    res = self.s[start:self.pos]
                    self.pos += 1
                    return res
            self.pos += 1
        return self.s[start:]

    def _read_delim(self) -> str:
        self._skip_ws()
        if self.pos >= self.n:
            return ""
        if self.s[self.pos] == "\\":
            self.pos += 1
            if self.pos >= self.n:
                return ""
            if self.s[self.pos].isalpha():
                start = self.pos
                while self.pos < self.n and self.s[self.pos].isalpha():
                    self.pos += 1
                cmd = "\\" + self.s[start:self.pos]
                return DELIM_MAP.get(cmd, self.s[start:self.pos])
            sym = "\\" + self.s[self.pos]
            self.pos += 1
            return DELIM_MAP.get(sym, sym[1:])
        ch = self.s[self.pos]
        self.pos += 1
        return DELIM_MAP.get(ch, ch)

    def _read_command(self) -> str:
        self.pos += 1
        if self.pos >= self.n:
            return ""
        if self.s[self.pos].isalpha():
            start = self.pos
            while self.pos < self.n and self.s[self.pos].isalpha():
                self.pos += 1
            return self.s[start:self.pos]
        ch = self.s[self.pos]
        self.pos += 1
        return ch

    def _clean_text(self, raw: str) -> str:
        return (
            raw.replace(r"\%", "%")
            .replace(r"\_", "_")
            .replace(r"\&", "&")
            .replace(r"\#", "#")
            .replace(r"\$", "$")
            .replace(r"\{", "{")
            .replace(r"\}", "}")
            .replace(r"\ ", " ")
            .replace("~", "\u00a0")
        )

    def _parse_group(self, upright: bool = False) -> str:
        self._skip_ws()
        if self.pos >= self.n:
            return ""
        if self.s[self.pos] == "{":
            self.pos += 1
            return self.parse_seq(stop_brace=True, upright=upright)
        atom = self._parse_atom(upright=upright)
        return atom if atom is not None else ""

    def _parse_atom(self, upright: bool = False) -> str | None:
        self._skip_ws()
        if self.pos >= self.n:
            return None
        ch = self.s[self.pos]
        if ch == "}":
            return None
        if ch == "{":
            self.pos += 1
            return self.parse_seq(stop_brace=True, upright=upright)
        if ch == "\\":
            saved = self.pos
            cmd = self._read_command()
            if cmd == "right":
                self.pos = saved
                return None
            if cmd == "left":
                beg = self._read_delim()
                inner = self.parse_seq(stop_right=True, upright=upright)
                end = self._read_delim() if self.pos < self.n else ""
                return _om_delim(inner, beg, end)
            if cmd in ("frac", "dfrac", "tfrac"):
                num = self._parse_group(upright=upright)
                den = self._parse_group(upright=upright)
                return _om_f(num, den)
            if cmd == "sqrt":
                deg_raw = self._read_bracket_raw()
                body = self._parse_group(upright=upright)
                deg_omml = _LatexOMMLParser(deg_raw, self.sz).parse_seq() if deg_raw is not None else None
                return _om_rad(body, deg_omml)
            if cmd in ("text", "mathrm", "textrm", "operatorname"):
                return _om_r(self._clean_text(self._read_braced_raw()), italic=False, sz_half_pt=self.sz)
            if cmd in ("mathbf", "textbf"):
                return _om_r(self._clean_text(self._read_braced_raw()), italic=False, bold=True, sz_half_pt=self.sz)
            if cmd in ("mathit", "textit"):
                return _om_r(self._clean_text(self._read_braced_raw()), italic=True, sz_half_pt=self.sz)
            if cmd in ACCENT_MAP:
                inner = self._parse_group(upright=upright)
                acc = ACCENT_MAP[cmd]
                return f'<m:acc><m:accPr><m:chr m:val="{acc}"/></m:accPr><m:e>{inner}</m:e></m:acc>'
            if cmd in GREEK_MAP:
                return _om_r(GREEK_MAP[cmd], italic=False, sz_half_pt=self.sz)
            if cmd in OP_MAP:
                sym, spaced = OP_MAP[cmd]
                txt = f" {sym} " if spaced else sym
                return _om_r(txt, italic=False, sz_half_pt=self.sz)
            if cmd in FUNC_NAMES:
                return _om_r(f"{cmd}\u2009", italic=False, sz_half_pt=self.sz)
            if cmd in SPACING_CMDS:
                return _om_r(SPACING_CMDS[cmd], italic=False, sz_half_pt=self.sz)
            if cmd in ("%", "{", "}", "_", "&", "#", "$"):
                return _om_r(cmd, italic=False, sz_half_pt=self.sz)
            if cmd == "|":
                return _om_r("‖", italic=False, sz_half_pt=self.sz)
            if cmd in ("big", "Big", "bigg", "Bigg", "bigl", "bigr", "Bigl", "Bigr", "displaystyle", "textstyle"):
                return ""
            return _om_r(cmd, italic=False, sz_half_pt=self.sz)

        if ch.isalpha():
            start = self.pos
            while self.pos < self.n and self.s[self.pos].isalpha():
                self.pos += 1
            word = self.s[start:self.pos]
            is_italic = (not upright) and (len(word) == 1)
            return _om_r(word, italic=is_italic, sz_half_pt=self.sz)

        if ch.isdigit() or ch == ".":
            start = self.pos
            while self.pos < self.n and (self.s[self.pos].isdigit() or self.s[self.pos] == "."):
                self.pos += 1
            return _om_r(self.s[start:self.pos], italic=False, sz_half_pt=self.sz)

        self.pos += 1
        if ch == "-":
            return _om_r(" − ", italic=False, sz_half_pt=self.sz)
        if ch in ("+", "=", "<", ">"):
            return _om_r(f" {ch} ", italic=False, sz_half_pt=self.sz)
        if ch in (",", ";"):
            return _om_r(f"{ch} ", italic=False, sz_half_pt=self.sz)
        return _om_r(ch, italic=False, sz_half_pt=self.sz)

    def parse_seq(self, stop_brace: bool = False, stop_right: bool = False, upright: bool = False) -> str:
        parts: list[str] = []
        while self.pos < self.n:
            self._skip_ws()
            if self.pos >= self.n:
                break
            ch = self.s[self.pos]
            if stop_brace and ch == "}":
                self.pos += 1
                break
            if stop_right and self.s.startswith(r"\right", self.pos):
                nxt = self.pos + 6
                if nxt >= self.n or not self.s[nxt].isalpha():
                    self.pos = nxt
                    break
            if ch in ("_", "^"):
                base = _om_r("", sz_half_pt=self.sz)
                sub = ""
                sup = ""
                while self.pos < self.n:
                    self._skip_ws()
                    if self.pos < self.n and self.s[self.pos] == "_" and not sub:
                        self.pos += 1
                        sub = self._parse_group(upright=upright)
                    elif self.pos < self.n and self.s[self.pos] == "^" and not sup:
                        self.pos += 1
                        sup = self._parse_group(upright=upright)
                    else:
                        break
                if sub and sup:
                    parts.append(_om_subsup(base, sub, sup))
                elif sub:
                    parts.append(_om_sub(base, sub))
                elif sup:
                    parts.append(_om_sup(base, sup))
                continue

            atom = self._parse_atom(upright=upright)
            if atom is None:
                break
            sub = ""
            sup = ""
            while self.pos < self.n:
                saved = self.pos
                self._skip_ws()
                if self.pos < self.n and self.s[self.pos] == "_" and not sub:
                    self.pos += 1
                    sub = self._parse_group(upright=upright)
                elif self.pos < self.n and self.s[self.pos] == "^" and not sup:
                    self.pos += 1
                    sup = self._parse_group(upright=upright)
                else:
                    self.pos = saved
                    break
            if sub and sup:
                atom = _om_subsup(atom, sub, sup)
            elif sub:
                atom = _om_sub(atom, sub)
            elif sup:
                atom = _om_sup(atom, sup)
            parts.append(atom)
        return "".join(parts)


def latex_to_omml_element(tex: str, sz_half_pt: int = 20):
    inner = _LatexOMMLParser(tex.strip(), sz_half_pt=sz_half_pt).parse_seq()
    return parse_xml(
        '<m:oMath xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math" '
        'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"{inner}</m:oMath>"
    )


# ---------- Run & Inline Markdown Emitters ----------

def _add_run(
    paragraph,
    text: str,
    *,
    ctx: BuildContext,
    font_name: str = "Georgia",
    font_size: float = 9.5,
    color: RGBColor = INK_RGB,
    bold: bool = False,
    italic: bool = False,
    sub: bool = False,
    sup: bool = False,
    shading_hex: str | None = None,
    convert_scripts: bool = True,
    enable_zotero: bool = True,
) -> None:
    if not text:
        return

    if convert_scripts and not sub and not sup and ctx.cite_brackets and enable_zotero and BRACKET_CIT_RE.search(text):
        pos = 0
        for bm in BRACKET_CIT_RE.finditer(text):
            if bm.start() > pos:
                _add_run(
                    paragraph, text[pos:bm.start()], ctx=ctx, font_name=font_name,
                    font_size=font_size, color=color, bold=bold, italic=italic,
                    shading_hex=shading_hex, convert_scripts=True, enable_zotero=enable_zotero,
                )
            tok = bm.group(1)
            nums = _parse_bracket_citation_nums(tok, ctx)
            if nums:
                _emit_zotero_citation_field(
                    paragraph, ctx, nums, tok, font_name=font_name, font_size=font_size,
                    color=color, bold=bold, italic=italic, sup=False, shading_hex=shading_hex,
                )
            else:
                _add_run(
                    paragraph, tok, ctx=ctx, font_name=font_name, font_size=font_size,
                    color=color, bold=bold, italic=italic, shading_hex=shading_hex,
                    convert_scripts=False, enable_zotero=False,
                )
            pos = bm.end()
        if pos < len(text):
            _add_run(
                paragraph, text[pos:], ctx=ctx, font_name=font_name, font_size=font_size,
                color=color, bold=bold, italic=italic, shading_hex=shading_hex,
                convert_scripts=True, enable_zotero=enable_zotero,
            )
        return

    if convert_scripts and not sub and not sup and (SUP_TOKEN_RE.search(text) or SUB_TOKEN_RE.search(text)):
        combined = re.compile(r"([⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻∗]+(?:[,⁻][⁰¹²³⁴⁵⁶⁷⁸⁹]+)*|[₀₁₂₃₄₅₆₇₈₉]+)")
        pos = 0
        for m in combined.finditer(text):
            if m.start() > pos:
                _add_run(
                    paragraph, text[pos:m.start()], ctx=ctx, font_name=font_name,
                    font_size=font_size, color=color, bold=bold, italic=italic,
                    shading_hex=shading_hex, convert_scripts=False, enable_zotero=False,
                )
            tok = m.group(1)
            if tok[0] in "₀₁₂₃₄₅₆₇₈₉":
                _add_run(
                    paragraph, tok.translate(SUB_TRANS), ctx=ctx, font_name=font_name,
                    font_size=font_size, color=color, bold=bold, italic=italic,
                    sub=True, shading_hex=shading_hex, convert_scripts=False, enable_zotero=False,
                )
            else:
                conv = tok.translate(SUP_TRANS)
                prev_char = text[m.start() - 1] if m.start() > 0 else ""
                is_math_exp = tok.startswith("⁻") or "⁺" in tok or "∗" in tok or prev_char.isdigit()
                if not is_math_exp:
                    conv = conv.replace("−", "–")
                cit_nums = _parse_sup_citation_nums(tok, prev_char, ctx) if enable_zotero else None
                if cit_nums:
                    _emit_zotero_citation_field(
                        paragraph, ctx, cit_nums, conv, font_name=font_name, font_size=font_size,
                        color=color, bold=bold, italic=italic, sup=True, shading_hex=shading_hex,
                    )
                else:
                    _add_run(
                        paragraph, conv, ctx=ctx, font_name=font_name, font_size=font_size,
                        color=color, bold=bold, italic=italic, sup=True, shading_hex=shading_hex,
                        convert_scripts=False, enable_zotero=False,
                    )
            pos = m.end()
        if pos < len(text):
            _add_run(
                paragraph, text[pos:], ctx=ctx, font_name=font_name, font_size=font_size,
                color=color, bold=bold, italic=italic, shading_hex=shading_hex,
                convert_scripts=False, enable_zotero=False,
            )
        return

    run = paragraph.add_run(text)
    run.font.name = font_name
    run.font.size = Pt(font_size)
    run.font.color.rgb = color
    run.bold = bold
    run.italic = italic
    if sub:
        run.font.subscript = True
    if sup:
        run.font.superscript = True
    if shading_hex:
        _set_run_shading(run, shading_hex)


def _emit_with_word_subs(
    paragraph,
    text: str,
    *,
    ctx: BuildContext,
    font_name: str,
    font_size: float,
    color: RGBColor,
    bold: bool,
    italic: bool,
    shading_hex: str | None = None,
    enable_zotero: bool = True,
) -> None:
    text = _protect_units(text)
    pos = 0
    for m in WORD_SUB_ALLOW_RE.finditer(text):
        if m.start() > pos:
            _add_run(
                paragraph, text[pos:m.start()], ctx=ctx, font_name=font_name,
                font_size=font_size, color=color, bold=bold, italic=italic,
                shading_hex=shading_hex, enable_zotero=enable_zotero,
            )
        _add_run(
            paragraph, m.group(1), ctx=ctx, font_name=font_name, font_size=font_size,
            color=color, bold=bold, italic=italic, shading_hex=shading_hex, enable_zotero=False,
        )
        _add_run(
            paragraph, m.group(2), ctx=ctx, font_name=font_name, font_size=font_size,
            color=color, bold=bold, italic=italic, sub=True, shading_hex=shading_hex,
            convert_scripts=False, enable_zotero=False,
        )
        pos = m.end()
    if pos < len(text):
        _add_run(
            paragraph, text[pos:], ctx=ctx, font_name=font_name, font_size=font_size,
            color=color, bold=bold, italic=italic, shading_hex=shading_hex, enable_zotero=enable_zotero,
        )


def _emit_plain(
    paragraph,
    text: str,
    *,
    ctx: BuildContext,
    font_name: str,
    font_size: float,
    color: RGBColor,
    bold: bool,
    italic: bool,
    linkify: bool = True,
    enable_zotero: bool = True,
) -> None:
    for part in TBD_RE.split(text):
        if not part:
            continue
        if TBD_RE.fullmatch(part):
            _emit_with_word_subs(
                paragraph, part, ctx=ctx, font_name="Arial", font_size=max(font_size - 0.6, 6.2),
                color=TBD_RGB, bold=False, italic=True, shading_hex=TBD_BG_HEX, enable_zotero=False,
            )
        elif linkify:
            for up in URL_RE.split(part):
                if not up:
                    continue
                if URL_RE.fullmatch(up):
                    clean_u = up.rstrip(".,;")
                    trail = up[len(clean_u):]
                    _add_hyperlink(paragraph, clean_u, ctx.accent_hex, font_name=font_name, font_size=font_size)
                    if trail:
                        _emit_with_word_subs(
                            paragraph, trail, ctx=ctx, font_name=font_name, font_size=font_size,
                            color=color, bold=bold, italic=italic, enable_zotero=enable_zotero,
                        )
                else:
                    _emit_with_word_subs(
                        paragraph, up, ctx=ctx, font_name=font_name, font_size=font_size,
                        color=color, bold=bold, italic=italic, enable_zotero=enable_zotero,
                    )
        else:
            _emit_with_word_subs(
                paragraph, part, ctx=ctx, font_name=font_name, font_size=font_size,
                color=color, bold=bold, italic=italic, enable_zotero=enable_zotero,
            )


def add_inline(
    paragraph,
    text: str,
    *,
    ctx: BuildContext,
    font_name: str = "Georgia",
    font_size: float = 9.5,
    color: RGBColor = INK_RGB,
    bold: bool = False,
    italic: bool = False,
    linkify: bool = True,
    enable_zotero: bool = True,
) -> None:
    pos = 0
    for m in INLINE_MD_RE.finditer(text):
        if m.start() > pos:
            _emit_plain(
                paragraph, text[pos:m.start()], ctx=ctx, font_name=font_name,
                font_size=font_size, color=color, bold=bold, italic=italic,
                linkify=linkify, enable_zotero=enable_zotero,
            )
        tok = m.group(0)
        if tok.startswith("***") and tok.endswith("***"):
            add_inline(
                paragraph, tok[3:-3], ctx=ctx, font_name=font_name, font_size=font_size,
                color=color, bold=True, italic=True, linkify=linkify, enable_zotero=enable_zotero,
            )
        elif tok.startswith("**") and tok.endswith("**"):
            add_inline(
                paragraph, tok[2:-2], ctx=ctx, font_name=font_name, font_size=font_size,
                color=color, bold=True, italic=italic, linkify=linkify, enable_zotero=enable_zotero,
            )
        elif tok.startswith("*") and tok.endswith("*"):
            add_inline(
                paragraph, tok[1:-1], ctx=ctx, font_name=font_name, font_size=font_size,
                color=color, bold=bold, italic=True, linkify=linkify, enable_zotero=enable_zotero,
            )
        elif tok.startswith("$") and tok.endswith("$"):
            sz_hp = max(int(round(font_size * 2)), 14)
            paragraph._p.append(latex_to_omml_element(tok[1:-1], sz_half_pt=sz_hp))
        pos = m.end()
        if tok.startswith("*") and pos < len(text) and text[pos] == "_":
            sm = INLINE_SUB_ALLOW_RE.match(text[pos:])
            if sm:
                _add_run(
                    paragraph, sm.group(1), ctx=ctx, font_name=font_name, font_size=font_size,
                    color=color, bold=bold, italic=False, sub=True, convert_scripts=False, enable_zotero=False,
                )
                pos += sm.end()
    if pos < len(text):
        _emit_plain(
            paragraph, text[pos:], ctx=ctx, font_name=font_name, font_size=font_size,
            color=color, bold=bold, italic=italic, linkify=linkify, enable_zotero=enable_zotero,
        )


# ---------- Block Builders ----------

def add_equation_row(doc: Document, ctx: BuildContext, tag: str, eq_tex: str, width_in: float) -> None:
    side_w = 0.45 if width_in >= 5.0 else 0.36
    mid_w = max(width_in - 2 * side_w, 1.5)
    tbl = doc.add_table(rows=1, cols=3)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_no_borders(tbl)
    _set_table_fixed_widths_in(tbl, [side_w, mid_w, side_w])
    row = tbl.rows[0]
    row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))

    for c in row.cells:
        _set_cell_margins(c, top_pt=4.0, bottom_pt=3.0, left_pt=1.5, right_pt=1.5)
        c.vertical_alignment = WD_ALIGN_VERTICAL.CENTER

    p_eq = row.cells[1].paragraphs[0]
    p_eq.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_eq.paragraph_format.space_before = Pt(0)
    p_eq.paragraph_format.space_after = Pt(0)
    p_eq.paragraph_format.keep_with_next = True
    sz_hp = 19 if ctx.layout == "2col" else 20
    p_eq._p.append(latex_to_omml_element(eq_tex, sz_half_pt=sz_hp))

    p_num = row.cells[2].paragraphs[0]
    p_num.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_num.paragraph_format.space_before = Pt(0)
    p_num.paragraph_format.space_after = Pt(0)
    _add_run(
        p_num, f"({tag})" if tag else "", ctx=ctx, font_name="Georgia",
        font_size=8.8 if ctx.layout == "2col" else 9.5, color=MUTED_RGB, enable_zotero=False,
    )


def _compute_col_widths(headers: list[str], rows: list[list[str]], total_width_in: float) -> list[float]:
    n = len(headers)
    if n == 0:
        return []
    weights: list[float] = []
    for col_idx in range(n):
        hdr_len = len(re.sub(r"[*_`]", "", headers[col_idx]))
        # Consider longest unbroken header word to discourage awkward wraps
        longest_word = max((len(w) for w in re.split(r"\s+", headers[col_idx]) if w), default=1)
        max_len = max(hdr_len, min(longest_word + 2, 18))
        for r in rows:
            if col_idx < len(r):
                cell_plain = re.sub(r"[*_`]", "", r[col_idx])
                max_len = max(max_len, min(len(cell_plain), 68))
        weights.append(max(max_len ** 0.58, 2.2))
    total = sum(weights)
    widths = [total_width_in * (w / total) for w in weights]
    min_col = min(0.36, total_width_in / max(n, 1) * 0.65)
    if any(w < min_col for w in widths):
        clamped = [max(w, min_col) for w in widths]
        scale = total_width_in / sum(clamped)
        widths = [w * scale for w in clamped]
    return widths


def _is_wide_table(headers: list[str]) -> bool:
    return len(headers) >= 4 or sum(len(h) for h in headers) > 42


def _add_tdtu_toc_block(doc: Document, ctx: BuildContext, body_md: str, toc_title: str, is_tdtu: bool) -> None:
    headings: list[tuple[int, str]] = []
    figs: list[str] = []
    tbls: list[str] = []
    in_code = False
    for raw in body_md.splitlines():
        s = raw.strip()
        if s.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        hm = re.match(r"^(#{2,4})\s+(.+)$", s)
        if hm:
            headings.append((len(hm.group(1)) - 1, re.sub(r"[*_`]", "", hm.group(2)).strip()))
        elif re.match(r"^\*{1,2}(?:Figure|Scheme|Hình)\s+\d+", s, re.IGNORECASE):
            figs.append(re.sub(r"[*_`]", "", s).strip()[:140])
        elif re.match(r"^\*{1,2}(?:Table|Bảng)\s+\d+", s, re.IGNORECASE):
            tbls.append(re.sub(r"[*_`]", "", s).strip()[:140])

    # Enable updateFields in settings.xml so Word refreshes real TOC page numbers on open
    settings_el = doc.settings.element
    if settings_el.find(qn("w:updateFields")) is None:
        uf = OxmlElement("w:updateFields")
        uf.set(qn("w:val"), "true")
        settings_el.append(uf)

    th = doc.add_paragraph()
    th.alignment = WD_ALIGN_PARAGRAPH.CENTER if is_tdtu else WD_ALIGN_PARAGRAPH.LEFT
    th.paragraph_format.space_before = Pt(4 if is_tdtu else 10)
    th.paragraph_format.space_after = Pt(10 if is_tdtu else 4)
    _add_run(
        th, toc_title.upper() if is_tdtu else toc_title, ctx=ctx,
        font_name="Times New Roman" if is_tdtu else "Arial",
        font_size=14.0 if is_tdtu else 10.0,
        color=RULE_RGB if is_tdtu else ctx.accent_rgb, bold=True, enable_zotero=False,
    )

    # Real Word TOC field with cached readable outline lines
    toc_p = doc.add_paragraph()
    toc_p.paragraph_format.space_after = Pt(2)
    _add_fld_char(toc_p, "begin")
    _add_instr_text_chunked(toc_p, ' TOC \\o "1-3" \\h \\z \\u ')
    _add_fld_char(toc_p, "separate")
    last_p = toc_p
    for lvl, htxt in headings:
        ep = doc.add_paragraph()
        ep.paragraph_format.left_indent = Inches(0.28 * (lvl - 1))
        ep.paragraph_format.space_before = Pt(2 if lvl == 1 else 0.5)
        ep.paragraph_format.space_after = Pt(2)
        ep.paragraph_format.line_spacing = 1.25 if is_tdtu else 1.15
        _add_run(
            ep, htxt, ctx=ctx,
            font_name="Times New Roman" if is_tdtu else "Georgia",
            font_size=12.0 if is_tdtu else 9.0,
            color=INK_RGB, bold=(lvl == 1), italic=(lvl == 3), enable_zotero=False,
        )
        last_p = ep
    _add_fld_char(last_p, "end")

    if is_tdtu and figs:
        doc.add_page_break()
        fh = doc.add_paragraph()
        fh.alignment = WD_ALIGN_PARAGRAPH.CENTER
        fh.paragraph_format.space_after = Pt(10)
        _add_run(fh, "DANH MỤC HÌNH ẢNH", ctx=ctx, font_name="Times New Roman", font_size=14.0, color=RULE_RGB, bold=True, enable_zotero=False)
        for fx in figs:
            fp = doc.add_paragraph()
            fp.paragraph_format.space_after = Pt(4)
            fp.paragraph_format.line_spacing = 1.3
            _add_run(fp, fx, ctx=ctx, font_name="Times New Roman", font_size=12.0, color=INK_RGB, enable_zotero=False)
    if is_tdtu and tbls:
        doc.add_page_break()
        bh = doc.add_paragraph()
        bh.alignment = WD_ALIGN_PARAGRAPH.CENTER
        bh.paragraph_format.space_after = Pt(10)
        _add_run(bh, "DANH MỤC BẢNG", ctx=ctx, font_name="Times New Roman", font_size=14.0, color=RULE_RGB, bold=True, enable_zotero=False)
        for tx in tbls:
            tp = doc.add_paragraph()
            tp.paragraph_format.space_after = Pt(4)
            tp.paragraph_format.line_spacing = 1.3
            _add_run(tp, tx, ctx=ctx, font_name="Times New Roman", font_size=12.0, color=INK_RGB, enable_zotero=False)


def add_booktabs_table(
    doc: Document,
    ctx: BuildContext,
    headers: list[str],
    aligns: list[str],
    rows: list[list[str]],
    caption: str,
    footnote: str,
    table_width_in: float,
) -> None:
    is_tdtu = ctx.layout == "thesis-tdtu"
    keep_together = is_tdtu and len(rows) <= 18
    tbl_font_name = "Times New Roman" if is_tdtu else "Arial"
    if caption:
        pc = doc.add_paragraph()
        pc.alignment = WD_ALIGN_PARAGRAPH.CENTER if is_tdtu else WD_ALIGN_PARAGRAPH.LEFT
        pc.paragraph_format.space_before = Pt(8)
        pc.paragraph_format.space_after = Pt(3)
        pc.paragraph_format.keep_with_next = True
        pc.paragraph_format.line_spacing = 1.15
        add_inline(pc, caption, ctx=ctx, font_name=tbl_font_name, font_size=12.0 if is_tdtu else 8.2, color=INK_RGB, bold=is_tdtu, italic=is_tdtu, linkify=False)

    ncols = len(headers)
    tbl = doc.add_table(rows=1 + len(rows), cols=ncols)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    if is_tdtu:
        _set_table_grid_borders(tbl)
    else:
        _set_table_booktabs_borders(tbl)
    col_widths = _compute_col_widths(headers, rows, table_width_in)
    _set_table_fixed_widths_in(tbl, col_widths)

    tbl_font_pt = (11.5 if ncols <= 6 else 10.0) if is_tdtu else (5.75 if ncols >= 12 else (6.4 if ncols >= 10 else (7.1 if ncols >= 7 else 7.8)))
    pad_lr = 4.0 if is_tdtu else (1.6 if ncols >= 12 else 2.8)

    hdr_row = tbl.rows[0]
    trPr = hdr_row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:tblHeader"))
    trPr.append(OxmlElement("w:cantSplit"))
    for idx, h in enumerate(headers):
        cell = hdr_row.cells[idx]
        if not is_tdtu:
            _set_cell_borders(cell, top=("12", RULE_HEX), bottom=("6", RULE_HEX))
        _set_cell_margins(cell, top_pt=3.5 if is_tdtu else 3.0, bottom_pt=3.5 if is_tdtu else 3.0, left_pt=pad_lr, right_pt=pad_lr)
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER if is_tdtu else WD_ALIGN_VERTICAL.BOTTOM
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.15 if is_tdtu else 1.08
        if keep_together:
            p.paragraph_format.keep_with_next = True
        al = aligns[idx] if idx < len(aligns) else ("center" if is_tdtu else "left")
        p.alignment = {"center": WD_ALIGN_PARAGRAPH.CENTER, "right": WD_ALIGN_PARAGRAPH.RIGHT}.get(al, WD_ALIGN_PARAGRAPH.LEFT)
        add_inline(p, h, ctx=ctx, font_name=tbl_font_name, font_size=tbl_font_pt, color=RULE_RGB, bold=True, linkify=False)

    for r_idx, r in enumerate(rows):
        row = tbl.rows[1 + r_idx]
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        is_last = r_idx == len(rows) - 1
        for c_idx in range(ncols):
            val = r[c_idx] if c_idx < len(r) else ""
            cell = row.cells[c_idx]
            if not is_tdtu:
                if is_last:
                    _set_cell_borders(cell, bottom=("12", RULE_HEX))
                else:
                    _set_cell_borders(cell)
                if r_idx % 2 == 1:
                    _set_cell_shading(cell, ALT_ROW_HEX)
            _set_cell_margins(cell, top_pt=3.2 if is_tdtu else 2.5, bottom_pt=3.2 if is_tdtu else 2.5, left_pt=pad_lr, right_pt=pad_lr)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER if is_tdtu else WD_ALIGN_VERTICAL.TOP
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.15 if is_tdtu else 1.08
            if keep_together and not is_last:
                p.paragraph_format.keep_with_next = True
            al = aligns[c_idx] if c_idx < len(aligns) else "left"
            p.alignment = {"center": WD_ALIGN_PARAGRAPH.CENTER, "right": WD_ALIGN_PARAGRAPH.RIGHT}.get(al, WD_ALIGN_PARAGRAPH.LEFT)
            add_inline(p, val, ctx=ctx, font_name=tbl_font_name, font_size=tbl_font_pt, color=INK_RGB, linkify=False)

    if footnote:
        pf = doc.add_paragraph()
        pf.alignment = WD_ALIGN_PARAGRAPH.LEFT
        pf.paragraph_format.space_before = Pt(2)
        pf.paragraph_format.space_after = Pt(6)
        pf.paragraph_format.line_spacing = 1.08
        add_inline(pf, footnote, ctx=ctx, font_name="Arial", font_size=6.8, color=MUTED_RGB, linkify=False)
    else:
        sp = doc.add_paragraph()
        sp.paragraph_format.space_before = Pt(0)
        sp.paragraph_format.space_after = Pt(5)


def add_figure_block(
    doc: Document,
    ctx: BuildContext,
    img_path: Path,
    caption: str,
    max_w_in: float,
    max_h_in: float = 4.9,
) -> None:
    if not img_path.exists():
        p = doc.add_paragraph()
        _add_run(
            p, f"[Missing image: {img_path}]", ctx=ctx, font_name="Arial",
            font_size=8.5, color=TBD_RGB, italic=True, enable_zotero=False,
        )
        return
    with Image.open(img_path) as im:
        w_px, h_px = im.size
    aspect = h_px / max(w_px, 1)
    width_in = max_w_in
    height_in = width_in * aspect
    if height_in > max_h_in:
        height_in = max_h_in
        width_in = height_in / max(aspect, 1e-6)

    pi = doc.add_paragraph()
    pi.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pi.paragraph_format.space_before = Pt(8)
    pi.paragraph_format.space_after = Pt(3)
    pi.paragraph_format.keep_with_next = True
    pi.add_run().add_picture(str(img_path), width=Inches(width_in))

    if caption:
        pc = doc.add_paragraph()
        pc.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        pc.paragraph_format.space_before = Pt(0)
        pc.paragraph_format.space_after = Pt(8)
        pc.paragraph_format.line_spacing = 1.12
        add_inline(pc, caption, ctx=ctx, font_name="Arial", font_size=7.9, color=INK_RGB, linkify=False)


# ---------- Document Setup & Frontmatter ----------

def _truncate_title(title: str, max_len: int = 55) -> str:
    clean = re.sub(r"\s+", " ", re.sub(r"[*_`]", "", title)).strip()
    if len(clean) <= max_len:
        return clean
    return clean[: max_len - 1].rstrip() + "…"


def _setup_document(
    ctx: BuildContext,
    *,
    running_left: str,
    running_right: str,
    footer_left: str,
) -> Document:
    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Inches(ctx.page_width_in)
    sec.page_height = Inches(ctx.page_height_in)
    sec.left_margin = Inches(ctx.margin_lr_in)
    sec.right_margin = Inches(ctx.margin_lr_in)
    sec.top_margin = Inches(ctx.margin_top_in)
    sec.bottom_margin = Inches(ctx.margin_bottom_in)
    sec.header_distance = Inches(0.32)
    sec.footer_distance = Inches(0.32)
    sec.different_first_page_header_footer = True
    _set_section_columns(sec, 1)

    hdr = sec.header
    hp = hdr.paragraphs[0]
    hp.paragraph_format.space_after = Pt(2)
    _set_paragraph_border(hp, bottom=("4", LIGHT_RULE_HEX), space="2")
    _add_run(hp, f"{running_left}\t", ctx=ctx, font_name="Arial", font_size=7.5, color=MUTED_RGB, enable_zotero=False)
    _add_run(hp, running_right, ctx=ctx, font_name="Arial", font_size=7.5, color=MUTED_RGB, italic=True, enable_zotero=False)
    hp._p.get_or_add_pPr().append(
        parse_xml(f'<w:tabs {nsdecls("w")}><w:tab w:val="right" w:pos="{int(round(ctx.printable_width_in * INCH_TO_DXA))}"/></w:tabs>')
    )

    for ftr in (sec.footer, sec.first_page_footer):
        fp = ftr.paragraphs[0]
        fp.paragraph_format.space_before = Pt(2)
        if footer_left:
            fp.alignment = WD_ALIGN_PARAGRAPH.LEFT
            _add_run(fp, f"{footer_left}\t", ctx=ctx, font_name="Arial", font_size=7.0, color=MUTED_RGB, enable_zotero=False)
            fp._p.get_or_add_pPr().append(
                parse_xml(f'<w:tabs {nsdecls("w")}><w:tab w:val="right" w:pos="{int(round(ctx.printable_width_in * INCH_TO_DXA))}"/></w:tabs>')
            )
        else:
            fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _add_run(fp, "Page ", ctx=ctx, font_name="Arial", font_size=7.5, color=MUTED_RGB, enable_zotero=False)
        _add_field(fp, "PAGE", font_size=7.5, color=MUTED_RGB, bold=True)
        _add_run(fp, " of ", ctx=ctx, font_name="Arial", font_size=7.5, color=MUTED_RGB, enable_zotero=False)
        _add_field(fp, "NUMPAGES", font_size=7.5, color=MUTED_RGB, bold=True)

    normal = doc.styles["Normal"]
    normal.font.name = "Georgia"
    normal.font.size = Pt(8.65 if ctx.layout == "2col" else 9.8)
    normal.font.color.rgb = INK_RGB
    return doc


def _parse_frontmatter(md_text: str) -> tuple[dict[str, str], str]:
    meta = {
        "title": "", "authors": "", "affiliation": "", "email": "", "abstract": "", "keywords": "", "note": "",
        "org_line": "", "university": "", "faculty": "", "report_type": "", "advisor": "", "students": "", "location_date": "",
    }
    if md_text.startswith("---"):
        ym = re.match(r"^---\s*\n([\s\S]*?)\n---\s*\n", md_text)
        if ym:
            for ln in ym.group(1).splitlines():
                if ":" in ln:
                    k, v = ln.split(":", 1)
                    kk = k.strip().lower()
                    if kk in meta:
                        meta[kk] = v.strip().strip('"').strip("'")
            md_text = md_text[ym.end():]
    lines = md_text.splitlines()
    i = 0
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i < len(lines) and lines[i].startswith("# "):
        meta["title"] = lines[i][2:].strip()
        i += 1
    hdr_lines: list[str] = []
    while i < len(lines):
        s = lines[i].strip()
        if s.startswith("## ") or s == "---":
            break
        if s:
            hdr_lines.append(s)
        i += 1
    if hdr_lines:
        meta["authors"] = hdr_lines[0]
    if len(hdr_lines) >= 2:
        meta["affiliation"] = hdr_lines[1]
    if len(hdr_lines) >= 3:
        meta["email"] = " ".join(hdr_lines[2:])

    while i < len(lines) and (not lines[i].strip() or lines[i].strip() == "---"):
        i += 1
    if i < len(lines) and lines[i].strip().lower().startswith("## abstract"):
        i += 1
        paras: list[str] = []
        while i < len(lines):
            s = lines[i].strip()
            if s.startswith("## ") or s == "---":
                break
            if re.match(r"^\*\*keywords?:\*\*|^keywords?:", s, flags=re.I):
                meta["keywords"] = re.sub(r"^\*\*keywords?:\*\*\s*|^keywords?:\s*", "", s, flags=re.I)
                i += 1
                break
            if s:
                paras.append(s)
            i += 1
        meta["abstract"] = " ".join(paras)
    while i < len(lines) and (not lines[i].strip() or lines[i].strip() == "---"):
        i += 1
    if not meta["keywords"] and i < len(lines):
        s = lines[i].strip()
        if re.match(r"^\*\*keywords?:\*\*|^keywords?:", s, flags=re.I):
            meta["keywords"] = re.sub(r"^\*\*keywords?:\*\*\s*|^keywords?:\s*", "", s, flags=re.I)
            i += 1
            while i < len(lines) and (not lines[i].strip() or lines[i].strip() == "---"):
                i += 1
    if i < len(lines) and re.match(r"^\*\*note\b[^:]*:\*\*", lines[i].strip(), flags=re.I):
        meta["note"] = lines[i].strip()
        i += 1
        while i < len(lines) and (not lines[i].strip() or lines[i].strip() == "---"):
            i += 1
    return meta, "\n".join(lines[i:])


def build_docx(
    md_text: str,
    md_dir: Path,
    docx_path: Path,
    *,
    ctx: BuildContext,
    masthead_tag: str,
    running_left: str,
    running_right: str | None,
    footer_left: str | None,
    toc_image: Path | None,
    show_toc: bool = False,
    toc_title: str | None = None,
) -> None:
    meta, body_md = _parse_frontmatter(md_text)
    resolved_rr = running_right if running_right is not None else _truncate_title(meta["title"], 55)
    if footer_left is None:
        resolved_fl = "Pending experimental entries marked [TBD]" if "[TBD:" in md_text else ""
    else:
        resolved_fl = footer_left

    is_tdtu = ctx.layout == "thesis-tdtu"
    if is_tdtu:
        from docx.enum.section import WD_SECTION
        doc = Document()
        # Section 0: Cover page with exact TDTU double border (no page number)
        s0 = doc.sections[0]
        s0.page_width = Cm(21.0)
        s0.page_height = Cm(29.7)
        s0.top_margin = Cm(2.5)
        s0.bottom_margin = Cm(2.5)
        s0.left_margin = Cm(3.0)
        s0.right_margin = Cm(2.0)
        s0.header_distance = Cm(1.25)
        s0.footer_distance = Cm(1.25)
        s0._sectPr.append(parse_xml(
            f'<w:pgBorders {nsdecls("w")} w:offsetFrom="page">'
            '<w:top w:val="double" w:sz="6" w:space="24" w:color="111111"/>'
            '<w:left w:val="double" w:sz="6" w:space="24" w:color="111111"/>'
            '<w:bottom w:val="double" w:sz="6" w:space="24" w:color="111111"/>'
            '<w:right w:val="double" w:sz="6" w:space="24" w:color="111111"/>'
            '</w:pgBorders>'
        ))
        normal = doc.styles["Normal"]
        normal.font.name = "Times New Roman"
        normal.font.size = Pt(13)
        normal.font.color.rgb = INK_RGB

        for txt, sz, bld, sp_after in [
            (meta["org_line"], 12.0, False, 4),
            (meta["university"] or "TRƯỜNG ĐẠI HỌC TÔN ĐỨC THẮNG", 13.0, True, 4),
            (meta["faculty"] or "KHOA KHOA HỌC ỨNG DỤNG", 13.0, True, 6),
        ]:
            if txt:
                cp = doc.add_paragraph()
                cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                cp.paragraph_format.space_after = Pt(sp_after)
                _add_run(cp, txt, ctx=ctx, font_name="Times New Roman", font_size=sz, color=RULE_RGB, bold=bld, enable_zotero=False)

        rp_rule = doc.add_paragraph()
        rp_rule.alignment = WD_ALIGN_PARAGRAPH.CENTER
        rp_rule.paragraph_format.space_after = Pt(64)
        _add_run(rp_rule, "------------------------------------------", ctx=ctx, font_name="Times New Roman", font_size=12.0, color=RULE_RGB, enable_zotero=False)

        cpt = doc.add_paragraph()
        cpt.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cpt.paragraph_format.space_after = Pt(20)
        _add_run(cpt, (meta["report_type"] or "BÁO CÁO / LUẬN VĂN").upper(), ctx=ctx, font_name="Times New Roman", font_size=14.0, color=RULE_RGB, bold=True, enable_zotero=False)

        ct = doc.add_paragraph()
        ct.alignment = WD_ALIGN_PARAGRAPH.CENTER
        ct.paragraph_format.space_after = Pt(72)
        ct.paragraph_format.line_spacing = 1.4
        _add_run(ct, meta["title"].upper(), ctx=ctx, font_name="Times New Roman", font_size=16.0, color=RULE_RGB, bold=True, enable_zotero=False)

        if meta["advisor"]:
            ap = doc.add_paragraph()
            ap.paragraph_format.left_indent = Cm(1.5)
            ap.paragraph_format.space_after = Pt(8)
            _add_run(ap, "GIẢNG VIÊN HƯỚNG DẪN: ", ctx=ctx, font_name="Times New Roman", font_size=13.0, color=RULE_RGB, bold=True, enable_zotero=False)
            _add_run(ap, meta["advisor"], ctx=ctx, font_name="Times New Roman", font_size=13.0, color=RULE_RGB, enable_zotero=False)
        if meta["students"] or meta["authors"]:
            sp_h = doc.add_paragraph()
            sp_h.paragraph_format.left_indent = Cm(1.5)
            sp_h.paragraph_format.space_after = Pt(4)
            _add_run(sp_h, "SINH VIÊN THỰC HIỆN:", ctx=ctx, font_name="Times New Roman", font_size=13.0, color=RULE_RGB, bold=True, enable_zotero=False)
            for st_ln in (meta["students"] or meta["authors"]).split(";"):
                st_ln = st_ln.strip()
                if st_ln:
                    slp = doc.add_paragraph()
                    slp.paragraph_format.left_indent = Cm(1.8)
                    slp.paragraph_format.space_after = Pt(4)
                    _add_run(slp, st_ln, ctx=ctx, font_name="Times New Roman", font_size=13.0, color=RULE_RGB, enable_zotero=False)
        if meta["location_date"]:
            dp = doc.add_paragraph()
            dp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            dp.paragraph_format.space_before = Pt(80)
            _add_run(dp, meta["location_date"], ctx=ctx, font_name="Times New Roman", font_size=13.0, color=RULE_RGB, bold=True, enable_zotero=False)

        # Section 1: Front-matter (lowerRoman centered footer)
        s1 = doc.add_section(WD_SECTION.NEW_PAGE)
        s1.page_width = Cm(21.0); s1.page_height = Cm(29.7)
        s1.top_margin = Cm(2.5); s1.bottom_margin = Cm(2.5); s1.left_margin = Cm(3.0); s1.right_margin = Cm(2.0)
        s1.header_distance = Cm(1.25); s1.footer_distance = Cm(1.25)
        s1.footer.is_linked_to_previous = False
        s1._sectPr.append(parse_xml(f'<w:pgNumType {nsdecls("w")} w:fmt="lowerRoman" w:start="1"/>'))
        fp1 = s1.footer.paragraphs[0]
        fp1.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _add_field(fp1, "PAGE", font_size=11.0, color=RULE_RGB)
        _add_tdtu_toc_block(doc, ctx, body_md, toc_title or "MỤC LỤC", True)

        # Section 2: Main body chapters (Arabic centered footer starting at 1)
        s2 = doc.add_section(WD_SECTION.NEW_PAGE)
        s2.page_width = Cm(21.0); s2.page_height = Cm(29.7)
        s2.top_margin = Cm(2.5); s2.bottom_margin = Cm(2.5); s2.left_margin = Cm(3.0); s2.right_margin = Cm(2.0)
        s2.header_distance = Cm(1.25); s2.footer_distance = Cm(1.25)
        s2.footer.is_linked_to_previous = False
        s2._sectPr.append(parse_xml(f'<w:pgNumType {nsdecls("w")} w:start="1"/>'))
        fp2 = s2.footer.paragraphs[0]
        fp2.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _add_field(fp2, "PAGE", font_size=11.0, color=RULE_RGB)
    else:
        doc = _setup_document(ctx, running_left=running_left, running_right=resolved_rr, footer_left=resolved_fl)

    # Title / Masthead block (full width, 1-column) — skipped for thesis-tdtu (already has cover)
    if not is_tdtu and masthead_tag:
        ptag = doc.add_paragraph()
        ptag.alignment = WD_ALIGN_PARAGRAPH.LEFT if ctx.layout == "2col" else WD_ALIGN_PARAGRAPH.CENTER
        ptag.paragraph_format.space_before = Pt(0)
        ptag.paragraph_format.space_after = Pt(4)
        _set_paragraph_border(ptag, top=("18", ctx.accent_hex), space="4")
        _add_run(
            ptag, masthead_tag.upper(), ctx=ctx, font_name="Arial", font_size=7.4,
            color=ctx.accent_rgb, bold=True, enable_zotero=False,
        )

    if not is_tdtu:
        pt = doc.add_paragraph()
        pt.alignment = WD_ALIGN_PARAGRAPH.LEFT if ctx.layout == "2col" else WD_ALIGN_PARAGRAPH.CENTER
        pt.paragraph_format.space_before = Pt(0)
        pt.paragraph_format.space_after = Pt(5)
        pt.paragraph_format.line_spacing = 1.15
        if not masthead_tag and ctx.layout == "1col":
            _set_paragraph_border(pt, top=("10", ctx.accent_hex), space="6")
        add_inline(
            pt, meta["title"], ctx=ctx,
            font_name="Arial" if ctx.layout == "2col" else "Georgia",
            font_size=15.5 if ctx.layout == "2col" else 16.0,
            color=RULE_RGB, bold=True, linkify=False, enable_zotero=False,
        )

        if meta["authors"]:
            pa = doc.add_paragraph()
            pa.alignment = WD_ALIGN_PARAGRAPH.LEFT if ctx.layout == "2col" else WD_ALIGN_PARAGRAPH.CENTER
            pa.paragraph_format.space_before = Pt(0)
            pa.paragraph_format.space_after = Pt(2)
            add_inline(
                pa, meta["authors"], ctx=ctx,
                font_name="Arial" if ctx.layout == "2col" else "Georgia",
                font_size=9.5 if ctx.layout == "2col" else 10.0,
                color=INK_RGB, bold=True, linkify=False, enable_zotero=False,
            )

        for key in ("affiliation", "email"):
            if meta[key]:
                paf = doc.add_paragraph()
                paf.alignment = WD_ALIGN_PARAGRAPH.LEFT if ctx.layout == "2col" else WD_ALIGN_PARAGRAPH.CENTER
                paf.paragraph_format.space_before = Pt(0)
                paf.paragraph_format.space_after = Pt(1.5)
                add_inline(paf, meta[key], ctx=ctx, font_name="Georgia", font_size=8.4, color=MUTED_RGB, italic=True, linkify=False, enable_zotero=False)

        # Abstract band (full width)
        if meta["abstract"] or meta["keywords"] or meta["note"]:
            atbl = doc.add_table(rows=1, cols=1)
            atbl.alignment = WD_TABLE_ALIGNMENT.CENTER
            _set_table_fixed_widths_in(atbl, [ctx.printable_width_in])
            _set_table_no_borders(atbl)
            ac = atbl.rows[0].cells[0]
            _set_cell_borders(ac, top=("8", ctx.accent_hex), bottom=("8", ctx.accent_hex))
            _set_cell_shading(ac, ALT_ROW_HEX)
            _set_cell_margins(ac, top_pt=6.0, bottom_pt=6.0, left_pt=9.0, right_pt=9.0)
            ap = ac.paragraphs[0]
            ap.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            ap.paragraph_format.space_before = Pt(0)
            ap.paragraph_format.space_after = Pt(3 if meta["keywords"] else 0)
            ap.paragraph_format.line_spacing = 1.16
            _add_run(ap, "ABSTRACT: ", ctx=ctx, font_name="Arial", font_size=8.2, color=ctx.accent_rgb, bold=True, enable_zotero=False)
            add_inline(ap, meta["abstract"], ctx=ctx, font_name="Georgia", font_size=8.8, color=INK_RGB, linkify=False)
            if meta["keywords"]:
                kp = ac.add_paragraph()
                kp.alignment = WD_ALIGN_PARAGRAPH.LEFT
                kp.paragraph_format.space_before = Pt(2)
                kp.paragraph_format.space_after = Pt(0)
                _set_paragraph_border(kp, top=("4", LIGHT_RULE_HEX), space="2")
                _add_run(kp, "KEYWORDS: ", ctx=ctx, font_name="Arial", font_size=7.8, color=ctx.accent_rgb, bold=True, enable_zotero=False)
                add_inline(kp, meta["keywords"], ctx=ctx, font_name="Arial", font_size=7.8, color=MUTED_RGB, linkify=False)
            if meta["note"]:
                np = ac.add_paragraph()
                np.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                np.paragraph_format.space_before = Pt(3)
                np.paragraph_format.space_after = Pt(0)
                np.paragraph_format.line_spacing = 1.12
                add_inline(np, meta["note"], ctx=ctx, font_name="Georgia", font_size=7.8, color=MUTED_RGB, italic=True, linkify=False)

        if show_toc and ctx.layout == "1col":
            _add_tdtu_toc_block(doc, ctx, body_md, toc_title or "Table of Contents", False)

    # Switch to 2-column continuous section after Abstract when --layout 2col
    in_two_col = False
    if ctx.layout == "2col":
        _add_continuous_section(doc, ctx, 2)
        in_two_col = True

    active_width = ctx.col_width_in if in_two_col else ctx.printable_width_in
    body_font_pt = 13.0 if is_tdtu else (8.65 if ctx.layout == "2col" else 9.6)
    h2_font_pt = 14.0 if is_tdtu else (9.2 if ctx.layout == "2col" else 11.2)
    h3_font_pt = 13.0 if is_tdtu else (8.4 if ctx.layout == "2col" else 9.8)
    body_font_name = "Times New Roman" if is_tdtu else "Georgia"
    head_font_name = "Times New Roman" if is_tdtu else ("Arial" if ctx.layout == "2col" else "Georgia")

    ref_split = re.split(r"(?m)^##\s+(?:\d+\.\s*)?REFERENCES?\s*$", body_md, flags=re.I)
    main_md = ref_split[0]
    ref_md = ref_split[1] if len(ref_split) > 1 else ""

    lines = main_md.splitlines()
    i = 0
    first_para = True
    seen_h2 = False

    while i < len(lines):
        s = lines[i].strip()
        if not s or s == "---":
            i += 1
            continue

        # Block equation $$ ... \tag{N} $$
        if s.startswith("$$"):
            if s.endswith("$$") and len(s) > 3:
                eq_raw = s[2:-2]
            else:
                eq_buf = [s[2:]]
                while i + 1 < len(lines):
                    i += 1
                    nxt = lines[i].strip()
                    if nxt.endswith("$$"):
                        eq_buf.append(nxt[:-2])
                        break
                    eq_buf.append(nxt)
                eq_raw = " ".join(eq_buf)
            tag_m = re.search(r"\\tag\{([^}]+)\}", eq_raw)
            tag = tag_m.group(1) if tag_m else ""
            eq_clean = re.sub(r"\\tag\{[^}]+\}", "", eq_raw).strip()
            add_equation_row(doc, ctx, tag, eq_clean, active_width)
            first_para = True
            i += 1
            continue

        # Headings
        if s.startswith("## "):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(0 if is_tdtu else 11)
            p.paragraph_format.space_after = Pt(12 if is_tdtu else 4)
            p.paragraph_format.keep_with_next = True
            if is_tdtu:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                if seen_h2:
                    p.paragraph_format.page_break_before = True
                seen_h2 = True
            else:
                _set_paragraph_border(p, bottom=("6", ctx.accent_hex), space="2")
            heading_txt = s[3:].strip().upper() if (ctx.layout == "2col" or is_tdtu) else s[3:].strip()
            add_inline(
                p, heading_txt, ctx=ctx,
                font_name=head_font_name,
                font_size=h2_font_pt, color=RULE_RGB if is_tdtu else ctx.accent_rgb, bold=True, linkify=False, enable_zotero=False,
            )
            first_para = True
            i += 1
            continue
        if s.startswith("### "):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(10 if is_tdtu else 8)
            p.paragraph_format.space_after = Pt(3 if is_tdtu else 2.5)
            p.paragraph_format.keep_with_next = True
            add_inline(
                p, s[4:].strip(), ctx=ctx,
                font_name=head_font_name,
                font_size=h3_font_pt, color=RULE_RGB, bold=True, linkify=False, enable_zotero=False,
            )
            first_para = True
            i += 1
            continue
        if s.startswith("#### "):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(8 if is_tdtu else 6)
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.keep_with_next = True
            add_inline(
                p, s[5:].strip(), ctx=ctx, font_name=body_font_name, font_size=body_font_pt if is_tdtu else body_font_pt + 0.3,
                color=RULE_RGB, bold=True, italic=True, linkify=False, enable_zotero=False,
            )
            first_para = True
            i += 1
            continue

        # Blockquote callout
        if s.startswith("> "):
            bq_lines = [s[2:].strip()]
            while i + 1 < len(lines) and lines[i + 1].strip().startswith("> "):
                i += 1
                bq_lines.append(lines[i].strip()[2:].strip())
            if in_two_col:
                _add_continuous_section(doc, ctx, 1)
            ntbl = doc.add_table(rows=1, cols=1)
            ntbl.alignment = WD_TABLE_ALIGNMENT.CENTER
            _set_table_fixed_widths_in(ntbl, [ctx.printable_width_in])
            _set_table_no_borders(ntbl)
            nc = ntbl.rows[0].cells[0]
            _set_cell_borders(nc, left=("18", ctx.accent_hex))
            _set_cell_shading(nc, NOTE_BG_HEX)
            _set_cell_margins(nc, top_pt=4.5, bottom_pt=4.5, left_pt=8.0, right_pt=7.0)
            ntbl.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
            np = nc.paragraphs[0]
            np.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            np.paragraph_format.space_before = Pt(0)
            np.paragraph_format.space_after = Pt(0)
            np.paragraph_format.line_spacing = 1.12
            add_inline(np, " ".join(bq_lines), ctx=ctx, font_name="Arial", font_size=7.9, color=MUTED_RGB, linkify=False)
            sp = doc.add_paragraph()
            sp.paragraph_format.space_before = Pt(0)
            sp.paragraph_format.space_after = Pt(4)
            if in_two_col:
                _add_continuous_section(doc, ctx, 2)
            first_para = True
            i += 1
            continue

        # Figure / Scheme
        img_m = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)$", s)
        if img_m:
            alt, rel_src = img_m.group(1), img_m.group(2)
            raw_path = Path(rel_src)
            abs_img = raw_path.resolve() if raw_path.is_absolute() else (md_dir / raw_path).resolve()
            cap = ""
            j = i + 1
            while j < len(lines) and not lines[j].strip():
                j += 1
            if j < len(lines) and re.match(r"^\*{1,2}(?:Figure|Scheme|Hình)\s+\d+", lines[j].strip()):
                cap = lines[j].strip()
                if cap.startswith("*") and cap.endswith("*") and not cap.startswith("**"):
                    cap = cap[1:-1]
                i = j + 1
            else:
                i += 1
            max_h = 8.0 if ("flowchart" in rel_src.lower() or "bfd" in rel_src.lower()) else (4.4 if "scheme" in rel_src.lower() else 5.2)
            if in_two_col:
                _add_continuous_section(doc, ctx, 1)
                add_figure_block(doc, ctx, abs_img, cap, max_w_in=ctx.printable_width_in, max_h_in=max_h)
                _add_continuous_section(doc, ctx, 2)
            else:
                add_figure_block(doc, ctx, abs_img, cap, max_w_in=ctx.printable_width_in * 0.94, max_h_in=max_h)
            first_para = True
            continue

        # Table title above table
        pending_cap = ""
        if re.match(r"^\*\*(?:Table|Bảng)\s+\d+", s):
            pending_cap = s
            k = i + 1
            while k < len(lines) and not lines[k].strip():
                k += 1
            if k < len(lines) and lines[k].strip().startswith("|"):
                i = k
                s = lines[i].strip()
            else:
                p = doc.add_paragraph()
                p.paragraph_format.space_before = Pt(6)
                p.paragraph_format.space_after = Pt(2)
                add_inline(p, s, ctx=ctx, font_name="Arial", font_size=8.2, color=INK_RGB, linkify=False)
                i += 1
                continue

        # Markdown Table
        if s.startswith("|") and i + 1 < len(lines) and lines[i + 1].strip().startswith("|") and "---" in lines[i + 1]:
            headers = [c.strip() for c in s.strip("|").split("|")]
            align_raw = [c.strip() for c in lines[i + 1].strip().strip("|").split("|")]
            aligns = ["center" if a.startswith(":") and a.endswith(":") else ("right" if a.endswith(":") else "left") for a in align_raw]
            i += 2
            rows: list[list[str]] = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            footnote = ""
            j = i
            while j < len(lines) and not lines[j].strip():
                j += 1
            if j < len(lines):
                cand = lines[j].strip()
                if re.match(r"^\*Table\s+\d+", cand) and not pending_cap:
                    pending_cap = cand.strip("*")
                    i = j + 1
                elif re.match(r"^\*(?:Note|[a-e])\b", cand) or cand.startswith("ᵃ") or re.match(r"^Notes?:", cand):
                    footnote = cand
                    i = j + 1
            span_wide = in_two_col and _is_wide_table(headers)
            if span_wide:
                _add_continuous_section(doc, ctx, 1)
                add_booktabs_table(doc, ctx, headers, aligns, rows, pending_cap, footnote, ctx.printable_width_in)
                _add_continuous_section(doc, ctx, 2)
            else:
                tw = ctx.col_width_in if in_two_col else ctx.printable_width_in
                add_booktabs_table(doc, ctx, headers, aligns, rows, pending_cap, footnote, tw)
            first_para = True
            continue

        # Regular paragraph / where clause
        p = doc.add_paragraph()
        if re.match(r"^\*?(?:where|trong đó)\*?\s*[: ]", s, flags=re.I):
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(5)
            p.paragraph_format.line_spacing = 1.35 if is_tdtu else 1.15
            add_inline(p, s, ctx=ctx, font_name=body_font_name, font_size=12.5 if is_tdtu else max(body_font_pt - 0.4, 8.0), color=INK_RGB, linkify=False)
        else:
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(6 if is_tdtu else (4 if ctx.layout == "2col" else 5))
            p.paragraph_format.line_spacing = 1.5 if is_tdtu else (1.15 if ctx.layout == "2col" else 1.28)
            if is_tdtu:
                p.paragraph_format.first_line_indent = Cm(1.27)
            elif not first_para:
                p.paragraph_format.first_line_indent = Inches(0.16 if ctx.layout == "2col" else 0.22)
            add_inline(p, s, ctx=ctx, font_name=body_font_name, font_size=body_font_pt, color=INK_RGB, linkify=True)
        first_para = False
        i += 1

    # References section (wrapped in balanced ADDIN ZOTERO_BIBL when --csl-json supplied)
    if ref_md.strip():
        rh = doc.add_paragraph()
        rh.paragraph_format.space_before = Pt(11)
        rh.paragraph_format.space_after = Pt(4)
        rh.paragraph_format.keep_with_next = True
        _set_paragraph_border(rh, bottom=("6", ctx.accent_hex), space="2")
        _add_run(
            rh, "REFERENCES", ctx=ctx,
            font_name="Arial" if ctx.layout == "2col" else "Georgia",
            font_size=h2_font_pt, color=ctx.accent_rgb, bold=True, enable_zotero=False,
        )

        ref_lines = [ln.strip() for ln in ref_md.splitlines() if ln.strip() and ln.strip() != "---"]
        last_rp = None
        ref_font = 7.0 if ctx.layout == "2col" else 8.4
        for r_idx, s in enumerate(ref_lines):
            m = re.match(r"^\((\d+)\)\s+(.*)$", s) or re.match(r"^(\d+)\.\s+(.*)$", s)
            rp = doc.add_paragraph()
            rp.alignment = WD_ALIGN_PARAGRAPH.LEFT
            rp.paragraph_format.left_indent = Inches(0.28)
            rp.paragraph_format.first_line_indent = Inches(-0.28)
            rp.paragraph_format.space_before = Pt(0)
            rp.paragraph_format.space_after = Pt(2.4)
            rp.paragraph_format.line_spacing = 1.14
            if r_idx == 0 and ctx.csl_by_id:
                _add_fld_char(rp, "begin")
                _add_instr_text_chunked(
                    rp,
                    ' ADDIN ZOTERO_BIBL {"uncited":[],"omitted":[],"custom":[]} CSL_BIBLIOGRAPHY ',
                )
                _add_fld_char(rp, "separate")
            if m:
                _add_run(
                    rp, f"({m.group(1)})\t", ctx=ctx, font_name="Arial", font_size=ref_font - 0.2,
                    color=ctx.accent_rgb, bold=True, enable_zotero=False,
                )
                rp._p.get_or_add_pPr().append(
                    parse_xml(f'<w:tabs {nsdecls("w")}><w:tab w:val="left" w:pos="{int(0.28 * INCH_TO_DXA)}"/></w:tabs>')
                )
                add_inline(rp, m.group(2), ctx=ctx, font_name="Georgia", font_size=ref_font, color=INK_RGB, linkify=True, enable_zotero=False)
            else:
                add_inline(rp, s, ctx=ctx, font_name="Georgia", font_size=ref_font, color=INK_RGB, linkify=True, enable_zotero=False)
            last_rp = rp
        if last_rp is not None and ctx.csl_by_id:
            _add_fld_char(last_rp, "end")

    # Optional TOC Graphic — ONLY when --toc-image is explicitly supplied
    if toc_image is not None:
        abs_toc = toc_image.resolve()
        if not abs_toc.exists():
            raise FileNotFoundError(f"TOC image not found: {abs_toc}")
        if in_two_col:
            _add_continuous_section(doc, ctx, 1)
        th = doc.add_paragraph()
        th.alignment = WD_ALIGN_PARAGRAPH.CENTER
        th.paragraph_format.space_before = Pt(14)
        th.paragraph_format.space_after = Pt(4)
        th.paragraph_format.keep_with_next = True
        _add_run(th, "FOR TABLE OF CONTENTS ONLY", ctx=ctx, font_name="Arial", font_size=8.2, color=ctx.accent_rgb, bold=True, enable_zotero=False)

        tt = doc.add_table(rows=1, cols=1)
        tt.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_fixed_widths_in(tt, [3.50])
        _set_table_no_borders(tt)
        tc = tt.rows[0].cells[0]
        _set_cell_borders(tc, top=("6", RULE_HEX), bottom=("6", RULE_HEX), left=("6", RULE_HEX), right=("6", RULE_HEX))
        _set_cell_margins(tc, top_pt=4, bottom_pt=4, left_pt=4, right_pt=4)
        tt.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        tp = tc.paragraphs[0]
        tp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        tp.paragraph_format.space_before = Pt(0)
        tp.paragraph_format.space_after = Pt(0)
        tp.add_run().add_picture(str(abs_toc), width=Inches(3.35))

    docx_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(docx_path))
    if ctx.csl_by_id:
        _inject_zotero_custom_props(docx_path, ctx.session_id, ctx.csl_style_url)
    print(
        f"Wrote {docx_path} ({docx_path.stat().st_size:,} bytes; "
        f"layout={ctx.layout}; Zotero in-text={ctx.cit_count}, bib={1 if ctx.csl_by_id else 0})"
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compile a Markdown manuscript to an editable Word (.docx) document with OMML math and optional live Zotero fields."
    )
    parser.add_argument("--md", type=Path, required=True, help="Input Markdown manuscript path.")
    parser.add_argument("--docx", type=Path, required=True, help="Output DOCX path.")
    parser.add_argument("--layout", choices=["1col", "2col", "thesis-tdtu"], default="1col", help="Page layout mode: 1col (technical explainer), 2col (journal), thesis-tdtu (TDTU A4 thesis/report).")
    parser.add_argument("--toc", action="store_true", help="Include Word Table of Contents field (auto-enabled for thesis-tdtu).")
    parser.add_argument("--toc-title", type=str, default=None, help="Custom TOC heading (e.g., 'Mục lục' or 'Table of Contents').")
    parser.add_argument("--page-size", choices=["letter", "a4"], default="letter", help="Paper size.")
    parser.add_argument("--csl-json", type=Path, default=None, help="Optional CSL-JSON library for live Zotero fields.")
    parser.add_argument(
        "--csl-style",
        type=str,
        default="acs",
        help="CSL style alias (acs, apa, ieee, nature, rsc, elsevier) or full style URL.",
    )
    parser.add_argument(
        "--session-id",
        type=str,
        default=None,
        help="Optional Zotero session ID (default: first 10 hex chars of SHA-1 of output filename).",
    )
    parser.add_argument(
        "--cite-brackets",
        action="store_true",
        help="Also wrap bracketed numeric citations like [1], [1,2], [1–3] in live Zotero fields.",
    )
    parser.add_argument(
        "--masthead-tag",
        type=str,
        default=None,
        help='Optional masthead label (default: "Research Article" in 2col, "" in 1col).',
    )
    parser.add_argument("--running-left", type=str, default="Manuscript", help="Running header left text.")
    parser.add_argument(
        "--running-right",
        type=str,
        default=None,
        help="Running header right text (default: auto-truncated first 55 chars of # Title).",
    )
    parser.add_argument(
        "--footer-left",
        type=str,
        default=None,
        help='Running footer left text (defaults to [TBD] notice if "[TBD:" appears in Markdown).',
    )
    parser.add_argument("--accent-color", type=str, default="#0B3C6D", help="Primary hex accent color.")
    parser.add_argument(
        "--toc-image",
        type=Path,
        default=None,
        help="Optional TOC graphic image; only renders TOC box when explicitly supplied.",
    )
    args = parser.parse_args()

    md_path = args.md.resolve()
    if not md_path.exists():
        raise FileNotFoundError(f"Markdown file not found: {md_path}")
    docx_path = args.docx.resolve()

    if args.page_size == "a4" or args.layout == "thesis-tdtu":
        page_w, page_h = 8.2677, 11.6929
    else:
        page_w, page_h = 8.5, 11.0

    margin_lr = 0.984 if args.layout == "thesis-tdtu" else (0.58 if args.layout == "2col" else 0.75)
    margin_top = 0.984 if args.layout == "thesis-tdtu" else (0.62 if args.layout == "2col" else 0.70)
    margin_bottom = 0.984 if args.layout == "thesis-tdtu" else (0.60 if args.layout == "2col" else 0.68)
    printable_w = page_w - 2 * margin_lr
    col_w = (printable_w - COL_GAP_IN) / 2.0

    accent_hex, accent_rgb = _hex_to_rgb(args.accent_color)
    csl_by_id = _load_csl_library(args.csl_json.resolve() if args.csl_json else None)
    session_id = args.session_id.strip() if args.session_id else _default_session_id(docx_path)
    csl_style_url = _resolve_csl_style(args.csl_style)

    ctx = BuildContext(
        accent_hex=accent_hex,
        accent_rgb=accent_rgb,
        page_width_in=page_w,
        page_height_in=page_h,
        margin_lr_in=margin_lr,
        margin_top_in=margin_top,
        margin_bottom_in=margin_bottom,
        printable_width_in=printable_w,
        col_width_in=col_w,
        layout=args.layout,
        csl_by_id=csl_by_id,
        csl_style_url=csl_style_url,
        session_id=session_id,
        cite_brackets=args.cite_brackets,
    )

    masthead_tag = (
        ("Research Article" if args.layout == "2col" else "")
        if args.masthead_tag is None
        else args.masthead_tag
    )

    build_docx(
        md_path.read_text(encoding="utf-8-sig"),
        md_path.parent,
        docx_path,
        ctx=ctx,
        masthead_tag=masthead_tag,
        running_left=args.running_left,
        running_right=args.running_right,
        footer_left=args.footer_left,
        toc_image=args.toc_image,
        show_toc=args.toc,
        toc_title=args.toc_title,
    )


if __name__ == "__main__":
    main()
