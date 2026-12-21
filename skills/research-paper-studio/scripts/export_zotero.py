"""Export verified CSL-JSON references to lossless RIS (.ris) and BibTeX (.bib) files."""
from __future__ import annotations

import argparse
import json
import re
import unicodedata
from pathlib import Path
from typing import Any

RIS_TYPE_MAP: dict[str, str] = {
    "article-journal": "JOUR",
    "article": "JOUR",
    "book": "BOOK",
    "report": "RPRT",
    "chapter": "CHAP",
    "paper-conference": "CONF",
    "thesis": "THES",
    "webpage": "ELEC",
}

BIB_TYPE_MAP: dict[str, str] = {
    "article-journal": "article",
    "article": "article",
    "book": "book",
    "report": "techreport",
    "chapter": "incollection",
    "paper-conference": "inproceedings",
    "thesis": "phdthesis",
    "webpage": "misc",
}


def _extract_year(item: dict[str, Any]) -> str:
    issued = item.get("issued")
    if isinstance(issued, dict):
        date_parts = issued.get("date-parts")
        if isinstance(date_parts, list) and date_parts and isinstance(date_parts[0], list) and date_parts[0]:
            return str(date_parts[0][0]).strip()
        raw = issued.get("raw")
        if isinstance(raw, str):
            m = re.search(r"\b(1[6-9]\d{2}|20\d{2}|21\d{2})\b", raw)
            if m:
                return m.group(1)
    return ""


def _ascii_slug(text: str) -> str:
    norm = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^A-Za-z0-9]", "", norm)


def _bib_escape(text: str) -> str:
    """Escape common BibTeX special characters in non-URL/non-DOI text fields."""
    return (
        text.replace("\\", r"\textbackslash{}")
        .replace("&", r"\&")
        .replace("%", r"\%")
        .replace("#", r"\#")
        .replace("_", r"\_")
    )


def _bib_pages(page_str: str) -> str:
    parts = re.split(r"\s*[–—-]+\s*", page_str.strip(), maxsplit=1)
    if len(parts) == 2 and parts[0] and parts[1]:
        return f"{parts[0]}--{parts[1]}"
    return page_str.strip()


def _ris_pages(page_str: str) -> tuple[str, str]:
    parts = re.split(r"\s*[–—-]+\s*", page_str.strip(), maxsplit=1)
    if len(parts) == 2:
        return parts[0].strip(), parts[1].strip()
    return page_str.strip(), ""


def _format_ris_author(author: dict[str, Any]) -> str:
    if "family" in author:
        family = str(author.get("family", "")).strip()
        given = str(author.get("given", "")).strip()
        return f"{family}, {given}" if given else family
    return str(author.get("literal", "")).strip()


def _format_bib_author(author: dict[str, Any]) -> str:
    if "family" in author:
        family = _bib_escape(str(author.get("family", "")).strip())
        given = _bib_escape(str(author.get("given", "")).strip())
        return f"{family}, {given}" if given else family
    literal = _bib_escape(str(author.get("literal", "")).strip())
    return f"{{{literal}}}" if literal else ""


def _make_bib_key(item: dict[str, Any], index: int, used_keys: set[str]) -> str:
    authors = item.get("author") or []
    first_family = ""
    if authors and isinstance(authors[0], dict):
        first_family = str(authors[0].get("family") or authors[0].get("literal") or "")
    lead = _ascii_slug(first_family) or "Ref"
    year = _extract_year(item) or "nd"
    raw_id = _ascii_slug(str(item.get("id", index)))
    base_key = f"{lead}{year}_{raw_id}" if raw_id else f"{lead}{year}_{index}"
    key = base_key
    suffix = 2
    while key in used_keys:
        key = f"{base_key}_{suffix}"
        suffix += 1
    used_keys.add(key)
    return key


def csl_to_ris(items: list[dict[str, Any]]) -> str:
    blocks: list[str] = []
    for item in items:
        csl_type = str(item.get("type", "article-journal")).strip()
        ris_type = RIS_TYPE_MAP.get(csl_type, "GEN")
        lines = [f"TY  - {ris_type}"]

        title = str(item.get("title", "")).strip()
        if title:
            lines.append(f"TI  - {title}")

        for author in item.get("author") or []:
            if isinstance(author, dict):
                formatted = _format_ris_author(author)
                if formatted:
                    lines.append(f"AU  - {formatted}")

        container = str(item.get("container-title", "")).strip()
        if container:
            if csl_type == "chapter":
                lines.append(f"T2  - {container}")
            else:
                lines.append(f"JF  - {container}")
        container_short = str(item.get("container-title-short", "")).strip()
        if container_short:
            lines.append(f"JO  - {container_short}")

        year = _extract_year(item)
        if year:
            lines.append(f"PY  - {year}")

        volume = str(item.get("volume", "")).strip()
        if volume:
            lines.append(f"VL  - {volume}")

        issue = str(item.get("issue", "")).strip()
        if issue:
            lines.append(f"IS  - {issue}")

        page = str(item.get("page", "")).strip()
        if page:
            sp, ep = _ris_pages(page)
            if sp:
                lines.append(f"SP  - {sp}")
            if ep:
                lines.append(f"EP  - {ep}")

        publisher = str(item.get("publisher", "")).strip()
        if publisher:
            lines.append(f"PB  - {publisher}")

        pub_place = str(item.get("publisher-place", "")).strip()
        if pub_place:
            lines.append(f"CY  - {pub_place}")

        edition = str(item.get("edition", "")).strip()
        if edition:
            lines.append(f"ET  - {edition}")

        issn = str(item.get("ISSN", "")).strip()
        if issn:
            lines.append(f"SN  - {issn}")
        isbn = str(item.get("ISBN", "")).strip()
        if isbn:
            lines.append(f"SN  - {isbn}")

        doi = str(item.get("DOI", "")).strip()
        if doi:
            lines.append(f"DO  - {doi}")

        url = str(item.get("URL", "")).strip()
        if url:
            lines.append(f"UR  - {url}")

        abstract = str(item.get("abstract", "")).strip()
        if abstract:
            lines.append(f"AB  - {abstract}")

        lines.append("ER  - ")
        blocks.append("\n".join(lines))

    return "\n\n".join(blocks) + ("\n" if blocks else "")


def csl_to_bib(items: list[dict[str, Any]]) -> str:
    entries: list[str] = []
    used_keys: set[str] = set()

    for idx, item in enumerate(items, start=1):
        csl_type = str(item.get("type", "article-journal")).strip()
        bib_type = BIB_TYPE_MAP.get(csl_type, "misc")
        key = _make_bib_key(item, idx, used_keys)
        fields: list[tuple[str, str]] = []

        authors = [
            _format_bib_author(a)
            for a in (item.get("author") or [])
            if isinstance(a, dict)
        ]
        authors = [a for a in authors if a]
        if authors:
            fields.append(("author", " and ".join(authors)))

        title = str(item.get("title", "")).strip()
        if title:
            fields.append(("title", f"{{{_bib_escape(title)}}}"))

        container = str(item.get("container-title", "")).strip()
        if container:
            if csl_type == "chapter":
                fields.append(("booktitle", _bib_escape(container)))
            elif csl_type in ("article-journal", "article"):
                fields.append(("journal", _bib_escape(container)))
            elif csl_type == "paper-conference":
                fields.append(("booktitle", _bib_escape(container)))
            else:
                fields.append(("howpublished", _bib_escape(container)))

        year = _extract_year(item)
        if year:
            fields.append(("year", year))

        volume = str(item.get("volume", "")).strip()
        if volume:
            fields.append(("volume", _bib_escape(volume)))

        issue = str(item.get("issue", "")).strip()
        if issue:
            fields.append(("number", _bib_escape(issue)))

        page = str(item.get("page", "")).strip()
        if page:
            fields.append(("pages", _bib_pages(page)))

        publisher = str(item.get("publisher", "")).strip()
        if publisher:
            if csl_type == "report":
                fields.append(("institution", _bib_escape(publisher)))
            elif csl_type == "thesis":
                fields.append(("school", _bib_escape(publisher)))
            else:
                fields.append(("publisher", _bib_escape(publisher)))

        pub_place = str(item.get("publisher-place", "")).strip()
        if pub_place:
            fields.append(("address", _bib_escape(pub_place)))

        edition = str(item.get("edition", "")).strip()
        if edition:
            fields.append(("edition", _bib_escape(edition)))

        issn = str(item.get("ISSN", "")).strip()
        if issn:
            fields.append(("issn", issn))

        isbn = str(item.get("ISBN", "")).strip()
        if isbn:
            fields.append(("isbn", isbn))

        doi = str(item.get("DOI", "")).strip()
        if doi:
            fields.append(("doi", doi))

        url = str(item.get("URL", "")).strip()
        if url:
            fields.append(("url", url))

        abstract = str(item.get("abstract", "")).strip()
        if abstract:
            fields.append(("abstract", _bib_escape(abstract)))

        lines = [f"@{bib_type}{{{key},"]
        for k, v in fields:
            lines.append(f"  {k} = {{{v}}},")
        lines.append("}")
        entries.append("\n".join(lines))

    return "\n\n".join(entries) + ("\n" if entries else "")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Export verified CSL-JSON references to lossless .ris and .bib files."
    )
    parser.add_argument("--csl-json", type=Path, required=True, help="Input CSL-JSON file.")
    parser.add_argument("--out-dir", type=Path, required=True, help="Output directory.")
    parser.add_argument("--basename", type=str, required=True, help="Base filename without extension.")
    args = parser.parse_args()

    if not args.csl_json.exists():
        raise FileNotFoundError(f"CSL-JSON file not found: {args.csl_json}")

    data = json.loads(args.csl_json.read_text(encoding="utf-8-sig"))
    if not isinstance(data, list):
        raise ValueError("Expected CSL-JSON top-level structure to be a JSON array of reference objects.")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    ris_path = args.out_dir / f"{args.basename}.ris"
    bib_path = args.out_dir / f"{args.basename}.bib"

    ris_content = csl_to_ris(data)
    bib_content = csl_to_bib(data)

    ris_path.write_text(ris_content, encoding="utf-8")
    bib_path.write_text(bib_content, encoding="utf-8")

    print(f"Exported {len(data)} references:")
    print(f"  RIS: {ris_path} ({ris_path.stat().st_size:,} bytes)")
    print(f"  BIB: {bib_path} ({bib_path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
