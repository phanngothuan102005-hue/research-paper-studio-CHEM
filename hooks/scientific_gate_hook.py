"""Fail-open Stop lifecycle hook checking for fresh audit PASS receipts after manuscript edits.

Rules:
- Never loops: immediately allows stop if continuationActive is True or terminationReason != "NO_TOOL_CALL".
- Fast (< 100 ms): scans only manuscript*.md files modified within the last 10 minutes inside cwd.
- Safe: always prints valid protojson and exits 0 (fail-open on any error).
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

WINDOW_SECONDS = 600.0  # 10 minutes


def _has_fresh_pass_receipt(md_path: Path) -> bool:
    md_mtime = md_path.stat().st_mtime
    search_dirs = [md_path.parent]
    try:
        for child in md_path.parent.iterdir():
            if child.is_dir() and child.name.startswith("_review"):
                search_dirs.append(child)
    except OSError:
        pass

    for d in search_dirs:
        # Check JSON receipt (.audit_receipt.json)
        rcp = d / ".audit_receipt.json"
        if rcp.exists():
            try:
                if rcp.stat().st_mtime >= md_mtime - 2.0:
                    data = json.loads(rcp.read_text(encoding="utf-8", errors="ignore"))
                    if str(data.get("overall", "")).upper() == "PASS":
                        return True
            except Exception:
                pass
        # Check audit_report*.txt containing OVERALL: PASS
        try:
            for txt_f in d.glob("audit_report*.txt"):
                if txt_f.stat().st_mtime >= md_mtime - 2.0:
                    content = txt_f.read_text(encoding="utf-8", errors="ignore")
                    if "OVERALL: PASS" in content:
                        return True
        except OSError:
            pass
    return False


def _find_unverified_manuscript(cwd: Path) -> Path | None:
    if not cwd.exists():
        return None
    now = time.time()
    skip_dirs = {".git", "node_modules", "__pycache__", ".venv", "venv", "scratch"}
    candidates: list[Path] = []
    # Shallow bounded walk (max depth 4) to stay well under 100 ms
    stack: list[tuple[Path, int]] = [(cwd, 0)]
    while stack:
        cur, depth = stack.pop()
        if depth > 4:
            continue
        try:
            entries = list(cur.iterdir())
        except OSError:
            continue
        for ent in entries:
            if ent.is_dir():
                if ent.name not in skip_dirs and not ent.name.startswith("."):
                    stack.append((ent, depth + 1))
            elif ent.is_file():
                low = ent.name.lower()
                if low.startswith("manuscript") and low.endswith(".md"):
                    try:
                        if now - ent.stat().st_mtime <= WINDOW_SECONDS:
                            candidates.append(ent)
                    except OSError:
                        pass
    if not candidates:
        return None
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    for md in candidates:
        if not _has_fresh_pass_receipt(md):
            return md
    return None


def main() -> int:
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except Exception:
        print("{}")
        return 0

    try:
        if payload.get("continuationActive"):
            print("{}")
            return 0
        if payload.get("terminationReason", "NO_TOOL_CALL") != "NO_TOOL_CALL":
            print("{}")
            return 0
        cwd_str = payload.get("cwd") or ""
        if not cwd_str:
            ws = payload.get("workspacePaths") or []
            cwd_str = ws[0] if ws else ""
        if not cwd_str:
            print("{}")
            return 0

        unverified = _find_unverified_manuscript(Path(cwd_str))
        if unverified is not None:
            print(json.dumps({
                "decision": "continue",
                "reason": (
                    f"Manuscript '{unverified.name}' was modified recently without a fresh "
                    "audit_manuscript.py PASS receipt (.audit_receipt.json or audit_report*.txt). "
                    "Run the scientific verification gates and "
                    "audit_manuscript.py --require-gates --render-pages --write-receipt .audit_receipt.json "
                    "before finishing."
                ),
            }))
            return 0
    except Exception:
        pass

    print("{}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
