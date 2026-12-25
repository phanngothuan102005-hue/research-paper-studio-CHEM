"""Render an academic Markdown manuscript to HTML & PDF via Playwright Chromium.

Supports two authentic publication layouts:
- 2col: 2-column journal layout (8.65 pt serif body, Arial sans headings/tables/captions,
        full-width masthead and abstract band, column-span wide tables/figures, booktabs rules).
- 1col: 1-column continuous LaTeX-style article/report/thesis (10.0 pt serif, 1.45 line height,
        0.88 in margins, centered academic title block, indented abstract, continuous flow).
"""
from __future__ import annotations

import argparse
import html
import re
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright

# Unicode superscript / subscript mapping
SUP_TRANS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻∗", "0123456789+−*")
SUB_TRANS = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")

SUB_RUN_RE = re.compile(r"([₀₁₂₃₄₅₆₇₈₉]+)")
URL_RE = re.compile(r"(https?://[^\s<>\]]+)")
TBD_RE = re.compile(r"(\[TBD:[^\]]*\])")

# ---------- General Recursive-Descent LaTeX -> HTML Math Renderer ----------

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
    # command -> (unicode_symbol, add_bin_spacing)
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
    "quad": ("\u2003", False), "qquad": ("\u2003\u2003", False),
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

DELIMITER_MAP: dict[str, str] = {
    "(": "(", ")": ")", "[": "[", "]": "]", "|": "|",
    "{": "{", "}": "}", "\\{": "{", "\\}": "}",
    "\\|": "‖", "\\langle": "⟨", "\\rangle": "⟩",
    "\\lfloor": "⌊", "\\rfloor": "⌋", "\\lceil": "⌈", "\\rceil": "⌉",
    ".": "",
}

SPACING_CMDS: dict[str, str] = {
    ",": "\u2009", ";": "\u2005", ":": "\u2005", " ": " ", "!": "",
}


def _delim_svg_html(ch: str) -> str:
    if not ch:
        return ""
    if ch == "|":
        return "<span class='abs-bar'></span>"
    if ch == "‖":
        return "<span class='abs-bar double-bar'></span>"
    svg_specs: dict[str, tuple[str, str, str]] = {
        "(": ("0 0 10 40", "delim-paren", "<path d='M8.5,1 C2.2,10 2.2,30 8.5,39' fill='none' stroke='#0F172A' stroke-width='1.05' vector-effect='non-scaling-stroke'/>"),
        ")": ("0 0 10 40", "delim-paren", "<path d='M1.5,1 C7.8,10 7.8,30 1.5,39' fill='none' stroke='#0F172A' stroke-width='1.05' vector-effect='non-scaling-stroke'/>"),
        "[": ("0 0 8 40", "delim-bracket", "<polyline points='7.0,1.2 1.8,1.2 1.8,38.8 7.0,38.8' fill='none' stroke='#0F172A' stroke-width='1.0' vector-effect='non-scaling-stroke'/>"),
        "]": ("0 0 8 40", "delim-bracket", "<polyline points='1.0,1.2 6.2,1.2 6.2,38.8 1.0,38.8' fill='none' stroke='#0F172A' stroke-width='1.0' vector-effect='non-scaling-stroke'/>"),
        "{": ("0 0 10 40", "delim-brace", "<path d='M8.5,1 C4.2,1 4.8,14 4.2,17.5 C3.6,19.4 2.4,20 1.2,20 C2.4,20 3.6,20.6 4.2,22.5 C4.8,26 4.2,39 8.5,39' fill='none' stroke='#0F172A' stroke-width='1.05' vector-effect='non-scaling-stroke'/>"),
        "}": ("0 0 10 40", "delim-brace", "<path d='M1.5,1 C5.8,1 5.2,14 5.8,17.5 C6.4,19.4 7.6,20 8.8,20 C7.6,20 6.4,20.6 5.8,22.5 C5.2,26 5.8,39 1.5,39' fill='none' stroke='#0F172A' stroke-width='1.05' vector-effect='non-scaling-stroke'/>"),
        "⟨": ("0 0 9 40", "delim-angle", "<polyline points='7.8,1.2 1.5,20.0 7.8,38.8' fill='none' stroke='#0F172A' stroke-width='1.0' vector-effect='non-scaling-stroke'/>"),
        "⟩": ("0 0 9 40", "delim-angle", "<polyline points='1.2,1.2 7.5,20.0 1.2,38.8' fill='none' stroke='#0F172A' stroke-width='1.0' vector-effect='non-scaling-stroke'/>"),
    }
    spec = svg_specs.get(ch)
    if spec is None:
        return f"<span class='paren'>{html.escape(ch)}</span>"
    vb, cls, shape = spec
    return f"<svg class='delim-svg {cls}' viewBox='{vb}' preserveAspectRatio='none' aria-hidden='true'>{shape}</svg>"


class _LatexHTMLParser:
    def __init__(self, tex: str) -> None:
        self.s = tex
        self.n = len(tex)
        self.pos = 0

    def _skip_ws(self) -> None:
        while self.pos < self.n and self.s[self.pos].isspace():
            self.pos += 1

    def _read_braced_raw(self) -> str:
        self._skip_ws()
        if self.pos >= self.n:
            return ""
        if self.s[self.pos] != "{":
            # Single token raw read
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
        self.pos += 1  # consume '{'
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
                return DELIMITER_MAP.get(cmd, self.s[start:self.pos])
            sym = "\\" + self.s[self.pos]
            self.pos += 1
            return DELIMITER_MAP.get(sym, sym[1:])
        ch = self.s[self.pos]
        self.pos += 1
        return DELIMITER_MAP.get(ch, ch)

    def _read_command(self) -> str:
        self.pos += 1  # consume '\'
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

    def _format_text_content(self, raw: str, style: str) -> str:
        # Unescape simple LaTeX escapes inside \text{...} / \mathrm{...}
        cleaned = (
            raw.replace(r"\%", "%")
            .replace(r"\_", "_")
            .replace(r"\&", "&")
            .replace(r"\#", "#")
            .replace(r"\$", "$")
            .replace(r"\{", "{")
            .replace(r"\}", "}")
            .replace(r"\ ", " ")
            .replace("~", "\u00a0")
            .replace("-", "−" if style == "math" else "-")
        )
        esc = html.escape(cleaned)
        if style == "bf":
            return f"<strong>{esc}</strong>"
        if style == "it":
            return f"<i>{esc}</i>"
        return f"<span class='mtext'>{esc}</span>"

    def _parse_group_html(self, upright: bool = False) -> str:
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
        if ch in ("}",):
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
                left_html = _delim_svg_html(beg)
                right_html = _delim_svg_html(end)
                return f"<span class='delim'>{left_html}<span class='delim-inner'>{inner}</span>{right_html}</span>"
            if cmd in ("frac", "dfrac", "tfrac"):
                num = self._parse_group_html(upright=upright)
                den = self._parse_group_html(upright=upright)
                return (
                    "<span class='frac'>"
                    f"<span class='frac-num'>{num}</span>"
                    f"<span class='frac-den'>{den}</span>"
                    "</span>"
                )
            if cmd == "sqrt":
                deg_raw = self._read_bracket_raw()
                body = self._parse_group_html(upright=upright)
                deg_html = ""
                if deg_raw is not None:
                    deg_parsed = _LatexHTMLParser(deg_raw).parse_seq()
                    deg_html = f"<sup class='sqrt-deg'>{deg_parsed}</sup>"
                return (
                    f"<span class='sqrt'>{deg_html}"
                    "<svg class='sqrt-svg' viewBox='0 0 12 24' preserveAspectRatio='none' aria-hidden='true'>"
                    "<polyline points='0.5,14 3.2,12.5 6.2,23 11.8,0.6' "
                    "fill='none' stroke='#0F172A' stroke-width='1.15' vector-effect='non-scaling-stroke'/>"
                    "</svg>"
                    f"<span class='sqrt-body'>{body}</span></span>"
                )
            if cmd in ("text", "mathrm", "textrm", "operatorname"):
                raw = self._read_braced_raw()
                return self._format_text_content(raw, "up")
            if cmd in ("mathbf", "textbf"):
                raw = self._read_braced_raw()
                return self._format_text_content(raw, "bf")
            if cmd in ("mathit", "textit"):
                raw = self._read_braced_raw()
                return self._format_text_content(raw, "it")
            if cmd in ACCENT_MAP:
                inner = self._parse_group_html(upright=upright)
                return f"{inner}{ACCENT_MAP[cmd]}"
            if cmd in GREEK_MAP:
                return html.escape(GREEK_MAP[cmd])
            if cmd in OP_MAP:
                sym, spaced = OP_MAP[cmd]
                esc = html.escape(sym)
                if spaced:
                    return f"<span class='mbin'>{esc}</span>"
                return esc
            if cmd in FUNC_NAMES:
                return f"\u2009<span class='mfn'>{cmd}</span>\u2009"
            if cmd in SPACING_CMDS:
                return SPACING_CMDS[cmd]
            if cmd in ("%", "{", "}", "_", "&", "#", "$"):
                return html.escape(cmd)
            if cmd == "|":
                return "‖"
            if cmd in ("\\",):
                return "<br/>"
            if cmd in ("big", "Big", "bigg", "Bigg", "bigl", "bigr", "Bigl", "Bigr", "displaystyle", "textstyle"):
                return ""
            return html.escape(cmd)

        if ch.isalpha():
            start = self.pos
            while self.pos < self.n and self.s[self.pos].isalpha():
                self.pos += 1
            word = self.s[start:self.pos]
            if not upright and len(word) == 1:
                return f"<i>{word}</i>"
            return f"<span class='mtext'>{word}</span>"

        if ch.isdigit() or ch == ".":
            start = self.pos
            while self.pos < self.n and (self.s[self.pos].isdigit() or self.s[self.pos] == "."):
                self.pos += 1
            return self.s[start:self.pos]

        self.pos += 1
        if ch == "-":
            return "<span class='mbin'>&minus;</span>"
        if ch in ("+", "=", "<", ">"):
            return f"<span class='mbin'>{html.escape(ch)}</span>"
        if ch == ",":
            return ",<span class='eq-comma'></span>"
        if ch == ";":
            return ";<span class='eq-comma'></span>"
        return html.escape(ch)

    def parse_seq(self, stop_brace: bool = False, stop_right: bool = False, upright: bool = False) -> str:
        out: list[str] = []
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
                # Standalone script without base
                sub_html = ""
                sup_html = ""
                while self.pos < self.n:
                    self._skip_ws()
                    if self.pos < self.n and self.s[self.pos] == "_" and not sub_html:
                        self.pos += 1
                        sub_html = self._parse_group_html(upright=upright)
                    elif self.pos < self.n and self.s[self.pos] == "^" and not sup_html:
                        self.pos += 1
                        sup_html = self._parse_group_html(upright=upright)
                    else:
                        break
                if sub_html and sup_html:
                    out.append(f"<span class='subsup'><sup>{sup_html}</sup><sub>{sub_html}</sub></span>")
                elif sub_html:
                    out.append(f"<sub>{sub_html}</sub>")
                elif sup_html:
                    out.append(f"<sup>{sup_html}</sup>")
                continue

            atom = self._parse_atom(upright=upright)
            if atom is None:
                break

            # Attach trailing subscript/superscript in any order
            sub_html = ""
            sup_html = ""
            while self.pos < self.n:
                saved = self.pos
                self._skip_ws()
                if self.pos < self.n and self.s[self.pos] == "_" and not sub_html:
                    self.pos += 1
                    sub_html = self._parse_group_html(upright=upright)
                elif self.pos < self.n and self.s[self.pos] == "^" and not sup_html:
                    self.pos += 1
                    sup_html = self._parse_group_html(upright=upright)
                else:
                    self.pos = saved
                    break
            if sub_html and sup_html:
                atom += f"<span class='subsup'><sup>{sup_html}</sup><sub>{sub_html}</sub></span>"
            elif sub_html:
                atom += f"<sub>{sub_html}</sub>"
            elif sup_html:
                atom += f"<sup>{sup_html}</sup>"
            out.append(atom)
        return "".join(out)


def latex_to_html(tex: str) -> str:
    return _LatexHTMLParser(tex.strip()).parse_seq()


# ---------- Generic Scientific Typography Helpers ----------

SCI_SUB_BASE = (
    r"(?:</em>|</i>|"
    r"(?<![A-Za-z0-9_])(?:pK|RSD|LOD|LOQ|ΔRatio|Ratio|IF|CR|IC|EC|LD|LC|"
    r"[CSPKLFIRYVMTNDEHGABQWZkr tmn cpλρστεΔ]))"
).replace(" ", "")

SCI_SUB_TAIL = (
    r"(?:[0-9]{1,3}|[a-z][0-9]?|[A-Z][a-z]?|"
    r"max|min|ref|std|rel|abs|eff|app|exp|cal|obs|avg|wet|dry|lim|sat|eq|"
    r"ox|red|in|out|tot|net|opt|bulk|disp|blank|analyte|cat|ads|des|int|ext|"
    r"sys|sol|liq|gas|vol|surf|init|fin|crit|th|BET|SV|MIP|NIP|IP|UV|IR|MS|"
    r"ID|LOQ|LOD|CV|SD|ex|em|yx|a2)"
)

SCI_SUB_RE = re.compile(rf"({SCI_SUB_BASE})_({SCI_SUB_TAIL})(?![A-Za-z0-9_])")

NBSP_UNIT_RE = re.compile(
    r"(\d)\s+(°C|°F|Å³?|μg|µg|mg|kg|ng|pg|mL|μL|µL|nL|cm|mm|nm|μm|µm|pm|km|"
    r"mN|kN|cm⁻³|cm⁻¹|m⁻²|kPa|MPa|GPa|mbar|bar|atm|Pa|kDa|Da|"
    r"wt%|vol%|mol%|at%|mmol|μmol|µmol|nmol|mol|mM|μM|µM|nM|"
    r"eV|keV|MeV|kJ|mW|kW|mV|kV|mA|μA|µA|Hz|kHz|MHz|GHz|rpm|"
    r"min|ms|μs|µs|ns|ppm|ppb|ppt|[gshdLKJNWMVA])(?=\b|[^A-Za-z]|$)"
)


def _apply_outside_tags(html_text: str, fn) -> str:
    parts = re.split(r"(<[^>]+>)", html_text)
    for idx in range(0, len(parts), 2):
        if parts[idx]:
            parts[idx] = fn(parts[idx])
    return "".join(parts)


def _apply_sci_subscripts_html(t: str) -> str:
    return SCI_SUB_RE.sub(lambda m: f"{m.group(1)}<sub>{m.group(2)}</sub>", t)


def _protect_units_html(t: str) -> str:
    return NBSP_UNIT_RE.sub("\\1\u00a0\\2", t)


def _convert_unicode_scripts_html(text: str) -> str:
    def repl_sup(m: re.Match[str]) -> str:
        raw = m.group(1)
        start = m.start()
        prev_char = text[start - 1] if start > 0 else ""
        if raw.startswith("⁻") or "⁺" in raw or "∗" in raw or prev_char.isdigit():
            conv = raw.translate(SUP_TRANS)
            return f"<sup>{conv}</sup>"
        conv = raw.translate(SUP_TRANS).replace("−", "–")
        return f"<sup>{conv}</sup>"

    t = re.sub(r"([⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻∗]+(?:[,⁻][⁰¹²³⁴⁵⁶⁷⁸⁹]+)*)", repl_sup, text)
    t = SUB_RUN_RE.sub(lambda m: f"<sub>{m.group(1).translate(SUB_TRANS)}</sub>", t)
    while True:
        nt = re.sub(r"</sup>,<sup>", "<sup>,</sup>", t)
        nt = re.sub(r"</sup><sup>", "", nt)
        if nt == t:
            break
        t = nt
    return t


INLINE_MATH_RE = re.compile(r"(?<!\\)\$(?!\s)([^$\n]+?)(?<!\s)\$")


def _inline(text: str, *, linkify_urls: bool = True) -> str:
    # Protect inline math BEFORE HTML escaping so LaTeX parser sees raw LaTeX
    maths: list[str] = []

    def hold_math(m: re.Match[str]) -> str:
        idx = len(maths)
        maths.append(latex_to_html(m.group(1)))
        return f"@@MATH{idx}@@"

    raw = INLINE_MATH_RE.sub(hold_math, text)
    t = html.escape(raw)

    # Protect URLs before italic parsing (underscores in URLs)
    urls: list[str] = []
    if linkify_urls:
        def hold_url(m: re.Match[str]) -> str:
            raw_u = m.group(1)
            u = raw_u
            while True:
                if u and u[-1] in ".,;:":
                    u = u[:-1]
                elif u.endswith(")") and u.count(")") > u.count("("):
                    u = u[:-1]
                else:
                    break
            trail = raw_u[len(u):]
            idx = len(urls)
            urls.append(u)
            return f"@@URL{idx}@@{trail}"

        t = URL_RE.sub(hold_url, t)

    # Protect [TBD: ...] placeholders
    tbds: list[str] = []

    def hold_tbd(m: re.Match[str]) -> str:
        idx = len(tbds)
        tbds.append(m.group(1))
        return f"@@TBD{idx}@@"

    t = TBD_RE.sub(hold_tbd, t)

    # Markdown bold & italic
    t = re.sub(r"\*\*\*([^*]+?)\*\*\*", r"<strong><em>\1</em></strong>", t)
    t = re.sub(r"\*\*([^*]+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"\*([^*\n]+?)\*", r"<em>\1</em>", t)

    # Explicit ^sup^ support
    t = re.sub(r"\^([^^\s]+)\^", r"<sup>\1</sup>", t)

    # Unicode scripts, scientific subscripts, SI non-breaking spaces
    t = _apply_outside_tags(t, _convert_unicode_scripts_html)
    t = _apply_sci_subscripts_html(t)
    t = _apply_outside_tags(t, _protect_units_html)

    # Restore inline math
    for idx, mhtml in enumerate(maths):
        t = t.replace(f"@@MATH{idx}@@", f"<span class='math'>{mhtml}</span>")

    # Restore [TBD: ...]
    for idx, val in enumerate(tbds):
        inner = _protect_units_html(_apply_sci_subscripts_html(_convert_unicode_scripts_html(val)))
        t = t.replace(f"@@TBD{idx}@@", f"<span class='tbd'>{inner}</span>")

    # Restore URLs as clickable links
    for idx, u in enumerate(urls):
        t = t.replace(f"@@URL{idx}@@", f"<a class='doi' href='{u}'>{u}</a>")

    return t


# ---------- Markdown Frontmatter & Body Parser ----------

def _parse_frontmatter_and_sections(md_text: str) -> tuple[dict[str, str], str]:
    meta: dict[str, str] = {
        "title": "",
        "authors": "",
        "affiliation": "",
        "email": "",
        "abstract": "",
        "keywords": "",
        "note": "",
        "org_line": "",
        "university": "",
        "faculty": "",
        "report_type": "",
        "advisor": "",
        "students": "",
        "location_date": "",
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

    header_lines: list[str] = []
    while i < len(lines):
        s = lines[i].strip()
        if s.startswith("## ") or s == "---":
            break
        if s:
            header_lines.append(s)
        i += 1
    if header_lines:
        meta["authors"] = header_lines[0]
    if len(header_lines) >= 2:
        meta["affiliation"] = header_lines[1]
    if len(header_lines) >= 3:
        meta["email"] = " ".join(header_lines[2:])

    while i < len(lines) and (not lines[i].strip() or lines[i].strip() == "---"):
        i += 1

    if i < len(lines) and lines[i].strip().lower().startswith("## abstract"):
        i += 1
        abs_paras: list[str] = []
        while i < len(lines):
            s = lines[i].strip()
            if s.startswith("## ") or s == "---":
                break
            if re.match(r"^\*\*keywords?:\*\*|^keywords?:", s, flags=re.I):
                meta["keywords"] = re.sub(r"^\*\*keywords?:\*\*\s*|^keywords?:\s*", "", s, flags=re.I)
                i += 1
                break
            if s:
                abs_paras.append(s)
            i += 1
        meta["abstract"] = " ".join(abs_paras)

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


def _is_wide_table(headers: list[str]) -> bool:
    if len(headers) >= 4:
        return True
    return sum(len(h) for h in headers) > 42


def _body_md_to_html(
    md_body: str,
    md_dir: Path,
    layout: str,
    toc_image: Path | None,
) -> str:
    ref_split = re.split(r"(?m)^##\s+(?:\d+\.\s*)?REFERENCES?\s*$", md_body, flags=re.I)
    main_md = ref_split[0]
    ref_md = ref_split[1] if len(ref_split) > 1 else ""

    lines = main_md.splitlines()
    out: list[str] = []
    i = 0
    first_para_after_heading = False

    while i < len(lines):
        s = lines[i].strip()
        if not s or s == "---":
            i += 1
            continue

        # Block Equation $$ ... \tag{N} $$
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
            eq_html = latex_to_html(eq_clean)
            num_html = f"({html.escape(tag)})" if tag else ""
            out.append(
                "<div class='eq-row'>"
                f"<div class='eq-expr eq-math'>{eq_html}</div>"
                f"<div class='eq-num'>{num_html}</div>"
                "</div>"
            )
            first_para_after_heading = True
            i += 1
            continue

        # Headings
        if s.startswith("## "):
            out.append(f"<h2>{_inline(s[3:].strip())}</h2>")
            first_para_after_heading = True
            i += 1
            continue
        if s.startswith("### "):
            out.append(f"<h3>{_inline(s[4:].strip())}</h3>")
            first_para_after_heading = True
            i += 1
            continue
        if s.startswith("#### "):
            out.append(f"<h4>{_inline(s[5:].strip())}</h4>")
            first_para_after_heading = True
            i += 1
            continue

        # Blockquote
        if s.startswith("> "):
            bq_lines = [s[2:].strip()]
            while i + 1 < len(lines) and lines[i + 1].strip().startswith("> "):
                i += 1
                bq_lines.append(lines[i].strip()[2:].strip())
            out.append(f"<div class='note-box'>{_inline(' '.join(bq_lines))}</div>")
            first_para_after_heading = True
            i += 1
            continue

        # Image + Caption (Figure or Scheme)
        img_m = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)$", s)
        if img_m:
            alt, rel_src = img_m.group(1), img_m.group(2)
            raw_path = Path(rel_src)
            abs_img = raw_path.resolve() if raw_path.is_absolute() else (md_dir / raw_path).resolve()
            cap = ""
            j = i + 1
            while j < len(lines) and not lines[j].strip():
                j += 1
            if j < len(lines) and re.match(r"^\*\*(?:Figure|Scheme)\s+\d+", lines[j].strip()):
                cap = lines[j].strip()
                i = j + 1
            elif j < len(lines) and re.match(r"^\*(?:Figure|Scheme)\s+\d+", lines[j].strip()):
                cap = lines[j].strip().strip("*")
                i = j + 1
            else:
                i += 1
            is_scheme = "scheme" in alt.lower() or "scheme" in rel_src.lower()
            is_bfd = "flowchart" in rel_src.lower() or "bfd" in rel_src.lower()
            cls = "wide-block figure-block" if layout == "2col" else "figure-block"
            if is_bfd:
                cls += " bfd-block"
            elif is_scheme:
                cls += " scheme-block"
            img_tag = (
                f"<img src='{abs_img.as_uri()}' alt='{html.escape(alt)}'/>"
                if abs_img.exists()
                else f"<div class='missing-img'>[Missing image: {html.escape(str(abs_img))}]</div>"
            )
            out.append(
                f"<figure class='{cls}'>"
                f"{img_tag}"
                f"{f'<figcaption>{_inline(cap)}</figcaption>' if cap else ''}"
                "</figure>"
            )
            first_para_after_heading = True
            continue

        # Table caption directly above a table
        pending_cap = ""
        if re.match(r"^\*\*Table\s+\d+\.?\*\*", s):
            pending_cap = s
            k = i + 1
            while k < len(lines) and not lines[k].strip():
                k += 1
            if k < len(lines) and lines[k].strip().startswith("|"):
                i = k
                s = lines[i].strip()
            else:
                out.append(f"<p class='table-cap-top'>{_inline(s)}</p>")
                i += 1
                continue

        # Markdown Table
        if s.startswith("|") and i + 1 < len(lines) and lines[i + 1].strip().startswith("|") and "---" in lines[i + 1]:
            headers = [c.strip() for c in s.strip("|").split("|")]
            align_cells = [c.strip() for c in lines[i + 1].strip().strip("|").split("|")]
            aligns = [
                "center" if a.startswith(":") and a.endswith(":")
                else ("right" if a.endswith(":") else "left")
                for a in align_cells
            ]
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

            wide = layout == "2col" and _is_wide_table(headers)
            cls = "wide-block table-block" if wide else "table-block"
            compact_cls = " compact-tbl" if len(headers) >= 10 else ""
            thtml = [f"<div class='{cls}'>"]
            if pending_cap:
                thtml.append(f"<p class='table-cap'>{_inline(pending_cap)}</p>")
            thtml.append(f"<table class='booktabs{compact_cls}'><thead><tr>")
            for idx, h in enumerate(headers):
                al = aligns[idx] if idx < len(aligns) else "left"
                thtml.append(f"<th style='text-align:{al}'>{_inline(h)}</th>")
            thtml.append("</tr></thead><tbody>")
            for r in rows:
                thtml.append("<tr>")
                for idx in range(len(headers)):
                    c = r[idx] if idx < len(r) else ""
                    al = aligns[idx] if idx < len(aligns) else "left"
                    thtml.append(f"<td style='text-align:{al}'>{_inline(c)}</td>")
                thtml.append("</tr>")
            thtml.append("</tbody></table>")
            if footnote:
                thtml.append(f"<p class='table-fn'>{_inline(footnote)}</p>")
            thtml.append("</div>")
            out.append("".join(thtml))
            first_para_after_heading = True
            continue

        # Standard paragraph
        if re.match(r"^\*?where\*?\s+", s, flags=re.I):
            out.append(f"<p class='eq-where'>{_inline(s)}</p>")
            first_para_after_heading = False
        elif s.startswith("**Figure ") or s.startswith("**Scheme "):
            out.append(f"<p class='fig-cap-inline'>{_inline(s)}</p>")
            first_para_after_heading = True
        else:
            pcls = "noindent" if first_para_after_heading else "indent"
            out.append(f"<p class='{pcls}'>{_inline(s)}</p>")
            first_para_after_heading = False
        i += 1

    # References
    ref_items: list[str] = []
    for line in ref_md.splitlines():
        s = line.strip()
        if not s or s == "---":
            continue
        m = re.match(r"^\((\d+)\)\s+(.*)$", s) or re.match(r"^(\d+)\.\s+(.*)$", s)
        if m:
            num, body = m.group(1), m.group(2)
            ref_items.append(
                f"<div class='ref-item'><span class='ref-num'>({num})</span>"
                f"<span class='ref-text'>{_inline(body)}</span></div>"
            )
        else:
            ref_items.append(f"<p class='ref-hang'>{_inline(s)}</p>")

    ref_html = ""
    if ref_items:
        ref_html = (
            "<div class='refs-section'>"
            "<h2>REFERENCES</h2>"
            + "\n".join(ref_items)
            + "</div>"
        )

    # Optional TOC Graphic box — ONLY rendered when --toc-image is explicitly passed
    toc_html = ""
    if toc_image is not None:
        abs_toc = toc_image.resolve()
        if not abs_toc.exists():
            raise FileNotFoundError(f"TOC image not found: {abs_toc}")
        toc_html = (
            "<div class='toc-section'>"
            "<div class='toc-heading'>FOR TABLE OF CONTENTS ONLY</div>"
            "<div class='toc-box'>"
            f"<img src='{abs_toc.as_uri()}' alt='TOC Graphic'/>"
            "</div>"
            "</div>"
        )

    return "\n".join(out) + "\n" + ref_html + "\n" + toc_html


def _css_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


def _truncate_title(title: str, max_len: int = 55) -> str:
    clean = re.sub(r"\s+", " ", re.sub(r"[*_`]", "", title)).strip()
    if len(clean) <= max_len:
        return clean
    return clean[: max_len - 1].rstrip() + "…"


def _build_css(
    *,
    layout: str,
    page_size: str,
    running_left: str,
    running_right: str,
    footer_left: str,
    accent: str,
) -> str:
    rl = _css_escape(running_left)
    rr = _css_escape(running_right)
    fl = _css_escape(footer_left)
    top_left_rule = f'content: "{rl}";' if rl else "content: none;"
    top_right_rule = f'content: "{rr}";' if rr else "content: none;"
    bot_left_rule = f'content: "{fl}";' if fl else 'content: "";'

    common_math_and_misc = f"""
  * {{ box-sizing: border-box; }}
  .tbd {{
    font-family: Arial, Helvetica, sans-serif;
    font-size: 0.89em;
    font-style: italic;
    color: #7C4D00;
    background: #FEF7E0;
    border-bottom: 0.5pt dotted #C59B27;
    padding: 0 2pt;
    border-radius: 1.5pt;
    box-decoration-break: clone;
    -webkit-box-decoration-break: clone;
  }}
  sup {{ font-size: 0.68em; line-height: 0; vertical-align: super; }}
  sub {{ font-size: 0.68em; line-height: 0; vertical-align: sub; }}
  .eq-row {{
    display: table;
    width: 100%;
    margin: 6pt 0 4pt 0;
    padding: 3pt 2pt;
    break-inside: avoid;
    page-break-inside: avoid;
    break-after: avoid;
  }}
  .eq-expr {{
    display: table-cell;
    text-align: center;
    vertical-align: middle;
    font-family: Georgia, "Times New Roman", serif;
    color: #0F172A;
    padding-left: 18pt;
  }}
  .eq-num {{
    display: table-cell;
    width: 28pt;
    text-align: right;
    vertical-align: middle;
    font-family: Georgia, "Times New Roman", serif;
    color: #334155;
  }}
  .eq-math, .math {{ font-variant-numeric: lining-nums; }}
  .eq-math .mtext, .math .mtext {{ font-style: normal; }}
  .eq-math .mfn, .math .mfn {{ font-style: normal; }}
  .eq-math .mbin, .math .mbin {{ padding: 0 0.16em; }}
  .eq-comma {{ display: inline-block; width: 0.25em; }}
  .frac {{
    display: inline-flex;
    flex-direction: column;
    align-items: stretch;
    text-align: center;
    vertical-align: middle;
    margin: 0 1.8pt;
    font-size: 0.90em;
    line-height: 1.12;
  }}
  .frac-num {{
    border-bottom: 0.6pt solid #0F172A;
    padding: 0 3pt 1.5pt 3pt;
    display: block;
    text-align: center;
    white-space: nowrap;
  }}
  .frac-den {{
    padding: 1.5pt 3pt 0 3pt;
    display: block;
    text-align: center;
    white-space: nowrap;
  }}
  .sqrt {{
    display: inline-flex;
    align-items: stretch;
    vertical-align: middle;
    margin: 0 1.5pt;
  }}
  .sqrt-deg {{
    font-size: 0.62em;
    line-height: 1;
    margin-right: -1.5pt;
    padding-top: 0.25em;
    align-self: flex-start;
  }}
  .sqrt-svg {{
    width: 0.52em;
    min-width: 6pt;
    align-self: stretch;
    flex-shrink: 0;
    margin-right: -0.3pt;
  }}
  .sqrt-body {{
    border-top: 0.6pt solid #0F172A;
    padding: 1.4pt 2.5pt 0 1.8pt;
    display: inline-flex;
    align-items: center;
  }}
  .delim {{ display: inline-flex; align-items: stretch; vertical-align: middle; margin: 0 0.6pt; }}
  .delim-inner {{ display: inline-block; white-space: nowrap; padding: 0.8pt 1.2pt; }}
  .math sub, .eq-math sub, .frac-num sub, .frac-den sub, .delim-inner sub {{
    vertical-align: -0.22em;
    line-height: 0;
    font-size: 0.72em;
  }}
  .math sup, .eq-math sup, .frac-num sup, .frac-den sup, .delim-inner sup {{
    vertical-align: 0.42em;
    line-height: 0;
    font-size: 0.72em;
  }}
  .delim-svg {{ align-self: stretch; flex-shrink: 0; display: block; }}
  .delim-paren {{ width: 0.44em; min-width: 4.5pt; }}
  .delim-bracket {{ width: 0.34em; min-width: 3.5pt; }}
  .delim-brace {{ width: 0.48em; min-width: 5.0pt; }}
  .delim-angle {{ width: 0.42em; min-width: 4.2pt; }}
  .paren {{ font-size: 1.18em; align-self: center; margin: 0 0.5pt; font-weight: 400; }}
  .abs-bar {{
    display: inline-block;
    width: 0;
    border-left: 0.65pt solid #0F172A;
    margin: 0 2pt;
    align-self: stretch;
  }}
  .double-bar {{
    width: 1.8pt;
    border-left: 0.6pt solid #0F172A;
    border-right: 0.6pt solid #0F172A;
  }}
  .delim + sub {{ align-self: flex-end; line-height: 1; vertical-align: baseline; transform: translateY(-0.18em); margin-left: 0.4pt; }}
  .delim + sup {{ align-self: flex-start; line-height: 1; vertical-align: baseline; transform: translateY(0.18em); margin-left: 0.4pt; }}
  .subsup {{
    display: inline-flex;
    flex-direction: column;
    justify-content: center;
    font-size: 0.68em;
    line-height: 1.05;
    vertical-align: -0.22em;
    text-align: left;
    margin: 0 0.12em 0 0.06em;
    gap: 0.08em;
  }}
  .subsup sup, .subsup sub {{
    font-size: 1em;
    line-height: 1;
    vertical-align: baseline;
  }}
  .missing-img {{
    border: 0.75pt dashed #C59B27;
    background: #FEF7E0;
    color: #7C4D00;
    padding: 12pt;
    text-align: center;
    font-family: Arial, Helvetica, sans-serif;
    font-size: 8pt;
  }}
  a.doi {{
    color: {accent};
    text-decoration: none;
    border-bottom: 0.35pt dotted #64748B;
  }}
  .toc-section {{ margin-top: 10pt; text-align: center; break-inside: avoid; }}
  .toc-heading {{
    font-family: Arial, Helvetica, sans-serif;
    font-size: 7.0pt;
    font-weight: 700;
    letter-spacing: 0.7pt;
    color: {accent};
    margin-bottom: 2.5pt;
  }}
  .toc-box {{
    display: inline-block;
    border: 0.75pt solid #0F172A;
    padding: 2.5pt;
    background: #FFFFFF;
    width: 100%;
    max-width: 3.25in;
  }}
  .toc-box img {{ display: block; width: 100%; height: auto; }}
"""

    if layout == "thesis-tdtu":
        return f"""
  @page {{
    size: A4;
    margin: 2.5cm 2.0cm 2.5cm 3.0cm;
    @bottom-center {{
      content: counter(page);
      font-family: "Times New Roman", Times, serif;
      font-size: 11pt;
      color: #111111;
    }}
  }}
  @page cover {{
    size: A4;
    margin: 1.8cm 1.6cm 1.8cm 2.2cm;
    @bottom-center {{ content: none; }}
  }}
  @page front {{
    size: A4;
    margin: 2.5cm 2.0cm 2.5cm 3.0cm;
    @bottom-center {{
      content: counter(page, lower-roman);
      font-family: "Times New Roman", Times, serif;
      font-size: 11pt;
      color: #111111;
    }}
  }}
  * {{ box-sizing: border-box; }}
  body {{
    font-family: "Times New Roman", Times, serif;
    font-size: 13pt;
    line-height: 1.5;
    color: #111111;
    margin: 0;
    padding: 0;
  }}
  .tdtu-cover {{
    page: cover;
    border: 3pt double #111111;
    padding: 2.2cm 1.6cm;
    min-height: 25.4cm;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    text-align: center;
    break-after: page;
  }}
  .tdtu-cover .cov-org {{ font-size: 12pt; line-height: 1.4; }}
  .tdtu-cover .cov-uni {{ font-size: 13pt; font-weight: 700; text-transform: uppercase; }}
  .tdtu-cover .cov-fac {{ font-size: 13pt; font-weight: 700; text-transform: uppercase; }}
  .tdtu-cover .cov-rule {{ width: 45%; margin: 10pt auto; border-top: 1pt dashed #111111; }}
  .tdtu-cover .cov-type {{ font-size: 14pt; font-weight: 700; text-transform: uppercase; margin: 24pt 0 12pt 0; }}
  .tdtu-cover .cov-title {{ font-size: 16pt; font-weight: 700; text-transform: uppercase; line-height: 1.4; margin: 12pt 0 28pt 0; }}
  .tdtu-cover .cov-meta {{ text-align: left; width: 82%; margin: 0 auto; font-size: 13pt; line-height: 1.65; }}
  .tdtu-cover .cov-date {{ font-size: 13pt; font-weight: 700; margin-top: 24pt; }}
  .tdtu-toc, .toc-subpage {{ page: front; break-after: page; }}
  .toc-heading {{
    font-size: 14pt;
    font-weight: 700;
    text-align: center;
    text-transform: uppercase;
    margin: 0 0 14pt 0;
  }}
  .toc-list {{ list-style: none; padding: 0; margin: 0; }}
  .toc-list li {{ margin: 3pt 0; font-size: 12.5pt; line-height: 1.38; }}
  .toc-list li.toc-l1 {{ font-weight: 700; margin-top: 7pt; }}
  .toc-list li.toc-l2 {{ padding-left: 0.7cm; }}
  .toc-list li.toc-l3 {{ padding-left: 1.4cm; font-style: italic; }}
  .toc-list a {{ color: #111111; text-decoration: none; }}
  .tdtu-body {{ counter-reset: page 1; }}
  h2 {{
    font-size: 14pt;
    font-weight: 700;
    text-align: center;
    text-transform: uppercase;
    margin: 0 0 12pt 0;
    break-before: page;
    break-after: avoid;
  }}
  h2:first-child {{ break-before: auto; }}
  h3 {{ font-size: 13pt; font-weight: 700; text-align: left; margin: 12pt 0 4pt 0; break-after: avoid; }}
  h4 {{ font-size: 13pt; font-weight: 700; font-style: italic; text-align: left; margin: 10pt 0 3pt 0; break-after: avoid; }}
  p {{ margin: 0 0 6pt 0; text-align: justify; orphans: 2; widows: 2; }}
  p.indent {{ text-indent: 1.27cm; }}
  p.noindent, p.eq-where {{ text-indent: 0; }}
  .eq-row {{ display: flex; justify-content: space-between; align-items: center; margin: 8pt 0; break-inside: avoid; }}
  .eq-expr {{ flex: 1; text-align: center; }}
  .eq-num {{ width: 52pt; text-align: right; font-size: 12.5pt; }}
  .frac {{ display: inline-flex; flex-direction: column; align-items: stretch; text-align: center; vertical-align: middle; margin: 0 2pt; font-size: 0.92em; line-height: 1.12; }}
  .frac-num {{ border-bottom: 0.7pt solid #111111; padding: 0 3pt 1.5pt 3pt; display: block; text-align: center; white-space: nowrap; }}
  .frac-den {{ padding: 1.5pt 3pt 0 3pt; display: block; text-align: center; white-space: nowrap; }}
  .math sub, .eq-math sub, .frac-num sub, .frac-den sub, .delim-inner sub {{ vertical-align: -0.22em; line-height: 0; font-size: 0.72em; }}
  .math sup, .eq-math sup, .frac-num sup, .frac-den sup, .delim-inner sup {{ vertical-align: 0.42em; line-height: 0; font-size: 0.72em; }}
  .delim {{ display: inline-flex; align-items: stretch; vertical-align: middle; margin: 0 0.6pt; }}
  .delim-inner {{ display: inline-block; white-space: nowrap; padding: 0.8pt 1.2pt; }}
  .delim-svg {{ align-self: stretch; flex-shrink: 0; display: block; }}
  .delim-paren {{ width: 0.44em; min-width: 4.5pt; }}
  figure {{ margin: 10pt 0; text-align: center; break-inside: avoid; page-break-inside: avoid; }}
  figure img {{ display: block; margin: 0 auto; max-width: 96%; max-height: 9.5cm; height: auto; object-fit: contain; }}
  figcaption, p.fig-cap-inline {{ font-size: 12pt; font-style: italic; font-weight: 700; text-align: center; margin: 5pt 0 2pt 0; }}
  .table-block {{ margin: 10pt 0; break-inside: avoid; page-break-inside: avoid; }}
  p.table-cap, p.table-cap-top {{ font-size: 12pt; font-style: italic; font-weight: 700; text-align: center; margin: 6pt 0 4pt 0; break-after: avoid; }}
  table.booktabs, table {{
    width: 100%;
    border-collapse: collapse;
    font-family: "Times New Roman", Times, serif;
    font-size: 11.5pt;
    line-height: 1.28;
    border: 0.65pt solid #111111;
    break-inside: avoid;
    page-break-inside: avoid;
  }}
  table.booktabs th, table.booktabs td, table th, table td {{
    border: 0.55pt solid #111111;
    padding: 4pt 5pt;
    vertical-align: middle;
  }}
  table.booktabs thead tr {{ border-bottom: 0.85pt solid #111111; }}
  table.booktabs th {{ font-weight: 700; text-align: center; background: #FFFFFF; }}
  table.booktabs tbody tr:nth-child(even) td {{ background: #FFFFFF; }}
  .refs-section {{ break-before: page; }}
  .ref-item, p.ref-hang {{ font-size: 12.5pt; line-height: 1.45; padding-left: 1.0cm; text-indent: -1.0cm; margin: 0 0 6pt 0; break-inside: avoid; }}
"""

    if layout == "1col":
        return f"""
  @page {{
    size: {page_size};
    margin: 0.88in 0.88in 0.88in 0.88in;
    @top-left {{
      {top_left_rule}
      font-family: Georgia, "Times New Roman", serif;
      font-size: 8.0pt;
      color: #64748B;
      border-bottom: 0.4pt solid #CBD5E1;
      padding-bottom: 3pt;
      margin-bottom: 10pt;
      vertical-align: bottom;
    }}
    @top-center {{
      content: "\\00a0";
      border-bottom: 0.4pt solid #CBD5E1;
      padding-bottom: 3pt;
      margin-bottom: 10pt;
      vertical-align: bottom;
    }}
    @top-right {{
      {top_right_rule}
      font-family: Georgia, "Times New Roman", serif;
      font-size: 8.0pt;
      font-style: italic;
      color: #64748B;
      border-bottom: 0.4pt solid #CBD5E1;
      padding-bottom: 3pt;
      margin-bottom: 10pt;
      vertical-align: bottom;
    }}
    @bottom-left {{
      {bot_left_rule}
      font-family: Arial, Helvetica, sans-serif;
      font-size: 7.2pt;
      color: #94A3B8;
      white-space: nowrap;
    }}
    @bottom-right {{
      content: "Page " counter(page) " of " counter(pages);
      font-family: Georgia, "Times New Roman", serif;
      font-size: 8.0pt;
      color: #475569;
      white-space: nowrap;
    }}
  }}
  @page :first {{
    margin-top: 0.82in;
    @top-left {{ content: none; border: none; }}
    @top-center {{ content: none; border: none; }}
    @top-right {{ content: none; border: none; }}
  }}
  {common_math_and_misc}
  body {{
    font-family: Georgia, "Times New Roman", serif;
    font-size: 10.0pt;
    line-height: 1.45;
    color: #111827;
    margin: 0;
    padding: 0;
  }}
  .title-block {{
    text-align: center;
    padding: 6pt 0 12pt 0;
    border-top: 1.2pt solid {accent};
    border-bottom: 0.6pt solid #CBD5E1;
    margin-bottom: 12pt;
  }}
  .journal-tag {{
    font-family: Arial, Helvetica, sans-serif;
    font-size: 7.8pt;
    font-weight: 700;
    letter-spacing: 0.9pt;
    text-transform: uppercase;
    color: {accent};
    margin-bottom: 7pt;
  }}
  h1.paper-title {{
    font-family: Georgia, "Times New Roman", serif;
    font-size: 16.5pt;
    font-weight: 700;
    line-height: 1.24;
    color: #0F172A;
    margin: 0 0 8pt 0;
  }}
  .authors-line {{
    font-family: Georgia, "Times New Roman", serif;
    font-size: 10.2pt;
    font-weight: 600;
    color: #1E293B;
    margin: 0 0 3pt 0;
  }}
  .affil-line {{
    font-family: Georgia, "Times New Roman", serif;
    font-size: 8.8pt;
    font-style: italic;
    color: #475569;
    margin: 0 0 1.5pt 0;
  }}
  .abstract-band {{
    margin: 0 0.42in 14pt 0.42in;
    padding: 8pt 0;
    border-bottom: 0.6pt solid #CBD5E1;
  }}
  .abstract-heading {{
    font-family: Arial, Helvetica, sans-serif;
    font-size: 8.8pt;
    font-weight: 700;
    letter-spacing: 0.6pt;
    text-transform: uppercase;
    text-align: center;
    color: {accent};
    margin: 0 0 5pt 0;
  }}
  .abstract-text {{
    font-size: 9.2pt;
    line-height: 1.40;
    text-align: justify;
    margin: 0 0 6pt 0;
  }}
  .keywords {{
    font-size: 8.6pt;
    line-height: 1.35;
    color: #334155;
    margin: 4pt 0 0 0;
  }}
  .pending-note {{
    font-size: 8.2pt;
    font-style: italic;
    color: #475569;
    margin: 4pt 0 0 0;
  }}
  .doc-toc {{
    margin: 6pt 0 14pt 0;
    padding: 8pt 12pt;
    border: 0.6pt solid #CBD5E1;
    background: #F8FAFC;
    break-inside: avoid;
  }}
  .doc-toc .toc-heading {{
    font-family: Arial, Helvetica, sans-serif;
    font-size: 8.8pt;
    font-weight: 700;
    letter-spacing: 0.5pt;
    text-transform: uppercase;
    color: {accent};
    margin: 0 0 5pt 0;
  }}
  .doc-toc .toc-list {{ list-style: none; padding: 0; margin: 0; }}
  .doc-toc .toc-list li {{ font-size: 8.6pt; line-height: 1.38; margin: 1.5pt 0; }}
  .doc-toc .toc-list li.toc-l1 {{ font-weight: 700; margin-top: 3pt; }}
  .doc-toc .toc-list li.toc-l2 {{ padding-left: 12pt; }}
  .doc-toc .toc-list li.toc-l3 {{ padding-left: 24pt; font-style: italic; }}
  .doc-toc a {{ color: #1E293B; text-decoration: none; }}
  .body-flow {{ width: 100%; }}
  h2 {{
    font-family: Georgia, "Times New Roman", serif;
    font-size: 11.8pt;
    font-weight: 700;
    color: {accent};
    margin: 16pt 0 6pt 0;
    padding-bottom: 2pt;
    border-bottom: 0.6pt solid {accent};
    break-after: avoid;
    page-break-after: avoid;
  }}
  h3 {{
    font-family: Georgia, "Times New Roman", serif;
    font-size: 10.3pt;
    font-weight: 700;
    color: #0F172A;
    margin: 11pt 0 4pt 0;
    break-after: avoid;
    page-break-after: avoid;
  }}
  h4 {{
    font-family: Georgia, "Times New Roman", serif;
    font-size: 9.8pt;
    font-style: italic;
    font-weight: 700;
    color: #1E293B;
    margin: 8pt 0 3pt 0;
    break-after: avoid;
  }}
  p {{
    margin: 0 0 5.5pt 0;
    text-align: justify;
    orphans: 2;
    widows: 2;
  }}
  p.indent {{ text-indent: 1.5em; }}
  p.noindent {{ text-indent: 0; }}
  p.eq-where {{
    text-indent: 0;
    font-size: 9.4pt;
    line-height: 1.38;
    color: #1F2937;
    margin: 1pt 0 6pt 0;
  }}
  .eq-expr {{ font-size: 10.2pt; }}
  .eq-num {{ font-size: 9.6pt; }}
  .note-box {{
    margin: 8pt 0 10pt 0;
    padding: 7pt 11pt;
    border-left: 2.5pt solid {accent};
    background: #F8FAFC;
    font-size: 8.8pt;
    line-height: 1.38;
    color: #334155;
    break-inside: avoid;
  }}
  figure {{
    margin: 12pt 0;
    padding: 0;
    text-align: center;
    break-inside: avoid;
    page-break-inside: avoid;
  }}
  figure img {{
    display: block;
    margin: 0 auto;
    max-width: 92%;
    max-height: 4.5in;
    height: auto;
    object-fit: contain;
  }}
  figcaption, p.fig-cap-inline {{
    font-family: Arial, Helvetica, sans-serif;
    font-size: 8.6pt;
    line-height: 1.34;
    color: #1F2937;
    margin: 5pt auto 0 auto;
    max-width: 94%;
    text-align: justify;
    text-indent: 0;
  }}
  .table-block {{
    margin: 11pt 0;
    break-inside: avoid;
    page-break-inside: avoid;
  }}
  p.table-cap, p.table-cap-top {{
    font-family: Arial, Helvetica, sans-serif;
    font-size: 8.7pt;
    line-height: 1.32;
    color: #0F172A;
    margin: 0 0 4pt 0;
    text-align: left;
    text-indent: 0;
    break-after: avoid;
  }}
  table.booktabs {{
    width: 100%;
    border-collapse: collapse;
    font-family: Arial, Helvetica, sans-serif;
    font-size: 8.2pt;
    line-height: 1.28;
    border-top: 1.4pt solid #0F172A;
    border-bottom: 1.4pt solid #0F172A;
  }}
  table.booktabs.compact-tbl {{ font-size: 7.2pt; line-height: 1.22; }}
  table.booktabs thead tr {{ border-bottom: 0.75pt solid #0F172A; }}
  table.booktabs th {{
    font-weight: 700;
    color: #0F172A;
    background: #FFFFFF;
    padding: 4pt 4pt;
    border: none;
    vertical-align: bottom;
  }}
  table.booktabs td {{
    padding: 3pt 4pt;
    border: none;
    vertical-align: top;
    color: #1F2937;
  }}
  table.booktabs tbody tr:nth-child(even) td {{ background: #F8FAFC; }}
  p.table-fn {{
    font-family: Arial, Helvetica, sans-serif;
    font-size: 7.6pt;
    line-height: 1.28;
    color: #475569;
    margin: 3pt 0 0 0;
    text-align: left;
    text-indent: 0;
  }}
  .refs-section {{ margin-top: 14pt; }}
  .ref-item {{
    display: table;
    width: 100%;
    font-family: Georgia, "Times New Roman", serif;
    font-size: 8.8pt;
    line-height: 1.35;
    margin-bottom: 3.5pt;
    color: #1F2937;
    break-inside: avoid;
  }}
  .ref-num {{
    display: table-cell;
    width: 24pt;
    vertical-align: top;
    color: {accent};
    font-weight: 700;
    font-family: Arial, Helvetica, sans-serif;
    font-size: 8.4pt;
  }}
  .ref-text {{
    display: table-cell;
    vertical-align: top;
    text-align: left;
    overflow-wrap: anywhere;
  }}
  p.ref-hang {{
    font-size: 8.8pt;
    line-height: 1.35;
    padding-left: 22pt;
    text-indent: -22pt;
    margin: 0 0 3.5pt 0;
    overflow-wrap: anywhere;
  }}
"""

    # Default: 2col journal layout
    return f"""
  @page {{
    size: {page_size};
    margin: 0.58in 0.52in 0.56in 0.52in;
    @top-left {{
      {top_left_rule}
      font-family: Arial, Helvetica, sans-serif;
      font-size: 7.0pt;
      color: #64748B;
      border-bottom: 0.5pt solid #CBD5E1;
      padding-bottom: 3pt;
      margin-bottom: 7pt;
      text-align: left;
      vertical-align: bottom;
    }}
    @top-center {{
      content: "\\00a0";
      border-bottom: 0.5pt solid #CBD5E1;
      padding-bottom: 3pt;
      margin-bottom: 7pt;
      vertical-align: bottom;
    }}
    @top-right {{
      {top_right_rule}
      font-family: Arial, Helvetica, sans-serif;
      font-size: 7.0pt;
      font-style: italic;
      color: #64748B;
      border-bottom: 0.5pt solid #CBD5E1;
      padding-bottom: 3pt;
      margin-bottom: 7pt;
      text-align: right;
      vertical-align: bottom;
    }}
    @bottom-left {{
      {bot_left_rule}
      font-family: Arial, Helvetica, sans-serif;
      font-size: 6.7pt;
      color: #94A3B8;
      white-space: nowrap;
    }}
    @bottom-right {{
      content: "Page " counter(page) " of " counter(pages);
      font-family: Arial, Helvetica, sans-serif;
      font-size: 7.0pt;
      font-weight: 700;
      color: #475569;
      white-space: nowrap;
    }}
  }}
  @page :first {{
    margin-top: 0.42in;
    @top-left {{ content: none; border: none; }}
    @top-center {{ content: none; border: none; }}
    @top-right {{ content: none; border: none; }}
  }}
  {common_math_and_misc}
  body {{
    font-family: Georgia, "Times New Roman", serif;
    font-size: 8.65pt;
    line-height: 1.35;
    color: #111827;
    margin: 0;
    padding: 0;
  }}
  .masthead {{
    border-top: 3pt solid {accent};
    padding-top: 6pt;
    margin-bottom: 9pt;
  }}
  .journal-tag {{
    font-family: Arial, Helvetica, sans-serif;
    font-size: 7.2pt;
    font-weight: 700;
    letter-spacing: 0.9pt;
    text-transform: uppercase;
    color: {accent};
    margin-bottom: 5pt;
  }}
  h1.paper-title {{
    font-family: Arial, Helvetica, sans-serif;
    font-size: 16.2pt;
    font-weight: 700;
    line-height: 1.2;
    color: #0F172A;
    margin: 0 0 6pt 0;
  }}
  .authors-line {{
    font-family: Arial, Helvetica, sans-serif;
    font-size: 9.2pt;
    font-weight: 600;
    color: #1E293B;
    margin: 0 0 2.5pt 0;
  }}
  .affil-line {{
    font-family: Georgia, "Times New Roman", serif;
    font-size: 7.8pt;
    font-style: italic;
    color: #475569;
    margin: 0 0 1.5pt 0;
  }}
  .abstract-band {{
    margin: 8pt 0 10pt 0;
    padding: 7pt 10pt 6pt 10pt;
    border-top: 1pt solid {accent};
    border-bottom: 1pt solid {accent};
    background: #F8FAFC;
  }}
  .abstract-label {{
    font-family: Arial, Helvetica, sans-serif;
    font-size: 7.8pt;
    font-weight: 700;
    letter-spacing: 0.6pt;
    color: {accent};
    margin-right: 4pt;
  }}
  .abstract-text {{
    font-family: Georgia, "Times New Roman", serif;
    font-size: 8.35pt;
    line-height: 1.35;
    text-align: justify;
    margin: 0 0 4.5pt 0;
  }}
  .keywords {{
    font-family: Arial, Helvetica, sans-serif;
    font-size: 7.5pt;
    line-height: 1.3;
    color: #334155;
    margin: 0;
    padding-top: 3pt;
    border-top: 0.5pt solid #CBD5E1;
  }}
  .pending-note {{
    font-family: Georgia, "Times New Roman", serif;
    font-size: 7.4pt;
    font-style: italic;
    line-height: 1.28;
    color: #475569;
    margin: 3.5pt 0 0 0;
    text-align: justify;
  }}
  .two-col {{
    column-count: 2;
    column-gap: 0.24in;
    column-fill: balance;
  }}
  h2 {{
    font-family: Arial, Helvetica, sans-serif;
    font-size: 9.2pt;
    font-weight: 700;
    letter-spacing: 0.3pt;
    color: {accent};
    text-transform: uppercase;
    margin: 11pt 0 4pt 0;
    padding-bottom: 1.5pt;
    border-bottom: 0.75pt solid {accent};
    break-after: avoid;
    page-break-after: avoid;
  }}
  h3 {{
    font-family: Arial, Helvetica, sans-serif;
    font-size: 8.4pt;
    font-weight: 700;
    color: #0F172A;
    margin: 7.5pt 0 2.5pt 0;
    break-after: avoid;
    page-break-after: avoid;
  }}
  h4 {{
    font-family: Arial, Helvetica, sans-serif;
    font-size: 8.0pt;
    font-style: italic;
    font-weight: 700;
    color: #1E293B;
    margin: 6pt 0 2pt 0;
    break-after: avoid;
  }}
  p {{
    margin: 0 0 4.2pt 0;
    text-align: justify;
    orphans: 2;
    widows: 2;
  }}
  p.indent {{ text-indent: 1.1em; }}
  p.noindent {{ text-indent: 0; }}
  p.eq-where {{
    text-indent: 0;
    font-size: 8.2pt;
    line-height: 1.3;
    color: #1F2937;
    margin: 1pt 0 5pt 0;
  }}
  .eq-expr {{ font-size: 9.0pt; }}
  .eq-num {{ font-size: 8.6pt; }}
  .note-box {{
    column-span: all;
    margin: 4pt 0 7pt 0;
    padding: 5pt 8pt;
    border-left: 2.5pt solid {accent};
    background: #F1F5F9;
    font-family: Arial, Helvetica, sans-serif;
    font-size: 7.4pt;
    line-height: 1.32;
    color: #334155;
    break-inside: avoid;
  }}
  .wide-block {{
    column-span: all;
    width: 100%;
    margin: 5pt 0 5.5pt 0;
    break-inside: avoid;
    page-break-inside: avoid;
  }}
  figure {{
    margin: 7pt 0;
    padding: 0;
    break-inside: avoid;
    page-break-inside: avoid;
  }}
  figure img {{
    display: block;
    margin: 0 auto;
    max-width: 100%;
    max-height: 4.1in;
    height: auto;
    object-fit: contain;
  }}
  figure.scheme-block img {{ max-height: 3.3in; }}
  figure.bfd-block img {{ max-height: 7.9in; }}
  figcaption, p.fig-cap-inline {{
    font-family: Arial, Helvetica, sans-serif;
    font-size: 7.45pt;
    line-height: 1.32;
    color: #1F2937;
    margin: 3.5pt 0 0 0;
    text-align: justify;
    text-indent: 0;
  }}
  .table-block {{
    margin: 7pt 0;
    break-inside: avoid;
    page-break-inside: avoid;
  }}
  p.table-cap, p.table-cap-top {{
    font-family: Arial, Helvetica, sans-serif;
    font-size: 7.6pt;
    line-height: 1.3;
    color: #0F172A;
    margin: 0 0 3pt 0;
    text-align: left;
    text-indent: 0;
    break-after: avoid;
  }}
  table.booktabs {{
    width: 100%;
    border-collapse: collapse;
    font-family: Arial, Helvetica, sans-serif;
    font-size: 6.75pt;
    line-height: 1.25;
    border-top: 1.4pt solid #0F172A;
    border-bottom: 1.4pt solid #0F172A;
  }}
  table.booktabs.compact-tbl {{ font-size: 6.1pt; line-height: 1.2; }}
  table.booktabs thead tr {{ border-bottom: 0.75pt solid #0F172A; }}
  table.booktabs th {{
    font-weight: 700;
    color: #0F172A;
    background: #FFFFFF;
    padding: 3.5pt 3pt;
    border: none;
    vertical-align: bottom;
  }}
  table.booktabs td {{
    padding: 2.2pt 2.8pt;
    border: none;
    vertical-align: top;
    color: #1F2937;
  }}
  table.booktabs tbody tr:nth-child(even) td {{ background: #F8FAFC; }}
  p.table-fn {{
    font-family: Arial, Helvetica, sans-serif;
    font-size: 6.5pt;
    line-height: 1.25;
    color: #475569;
    margin: 2.5pt 0 0 0;
    text-align: left;
    text-indent: 0;
  }}
  .refs-section {{ margin-top: 6pt; }}
  .ref-item {{
    display: table;
    width: 100%;
    font-family: Georgia, "Times New Roman", serif;
    font-size: 6.75pt;
    line-height: 1.22;
    margin-bottom: 1.4pt;
    color: #1F2937;
    break-inside: avoid;
  }}
  .ref-num {{
    display: table-cell;
    width: 20pt;
    vertical-align: top;
    color: {accent};
    font-weight: 700;
    font-family: Arial, Helvetica, sans-serif;
    font-size: 6.85pt;
  }}
  .ref-text {{
    display: table-cell;
    vertical-align: top;
    text-align: left;
    overflow-wrap: anywhere;
  }}
  p.ref-hang {{
    font-size: 6.75pt;
    line-height: 1.22;
    padding-left: 16pt;
    text-indent: -16pt;
    margin: 0 0 1.4pt 0;
    overflow-wrap: anywhere;
  }}
"""


def _extract_toc_entries_html(body_md: str) -> tuple[list[tuple[int, str, str]], list[str], list[str]]:
    headings: list[tuple[int, str, str]] = []
    figs: list[str] = []
    tbls: list[str] = []
    idx = 0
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
            lvl = len(hm.group(1)) - 1
            txt = re.sub(r"[*_`]", "", hm.group(2)).strip()
            idx += 1
            headings.append((lvl, f"sec-{idx}", txt))
        elif re.match(r"^\*{1,2}(?:Figure|Scheme|Hình)\s+\d+", s, re.IGNORECASE):
            figs.append(re.sub(r"[*_`]", "", s).strip()[:140])
        elif re.match(r"^\*{1,2}(?:Table|Bảng)\s+\d+", s, re.IGNORECASE):
            tbls.append(re.sub(r"[*_`]", "", s).strip()[:140])
    return headings, figs, tbls


def _build_toc_html(headings: list[tuple[int, str, str]], figs: list[str], tbls: list[str], toc_title: str, is_tdtu: bool) -> str:
    if not headings:
        return ""
    items = [f"<li class='toc-l{lvl}'><a href='#{hid}'>{html.escape(htxt)}</a></li>" for lvl, hid, htxt in headings]
    extra = ""
    if is_tdtu:
        if figs:
            fi = "".join(f"<li>{html.escape(x)}</li>" for x in figs)
            extra += f"<div class='toc-subpage'><div class='toc-heading'>DANH MỤC HÌNH ẢNH</div><ul class='toc-list'>{fi}</ul></div>"
        if tbls:
            ti = "".join(f"<li>{html.escape(x)}</li>" for x in tbls)
            extra += f"<div class='toc-subpage'><div class='toc-heading'>DANH MỤC BẢNG</div><ul class='toc-list'>{ti}</ul></div>"
    return (
        f"<nav class='doc-toc{' tdtu-toc' if is_tdtu else ''}'>"
        f"<div class='toc-heading'>{html.escape(toc_title)}</div>"
        f"<ul class='toc-list'>{''.join(items)}</ul>"
        f"</nav>{extra}"
    )


def _inject_heading_anchors(body_html: str) -> str:
    counter = 0

    def repl(m: re.Match[str]) -> str:
        nonlocal counter
        counter += 1
        tag, attrs, inner = m.group(1), m.group(2), m.group(3)
        if "id=" in attrs:
            return m.group(0)
        return f"<{tag}{attrs} id='sec-{counter}'>{inner}</{tag}>"

    return re.sub(r"<(h[234])([^>]*)>([\s\S]*?)</\1>", repl, body_html)


def build_html(
    md_text: str,
    md_dir: Path,
    *,
    layout: str,
    page_size: str,
    masthead_tag: str,
    running_left: str,
    running_right: str | None,
    footer_left: str | None,
    accent_color: str,
    toc_image: Path | None,
    show_toc: bool = False,
    toc_title: str | None = None,
) -> str:
    meta, body_md = _parse_frontmatter_and_sections(md_text)
    body_html = _body_md_to_html(body_md, md_dir, layout, toc_image)
    is_tdtu = layout == "thesis-tdtu"
    if show_toc or is_tdtu:
        body_html = _inject_heading_anchors(body_html)
        headings, figs, tbls = _extract_toc_entries_html(body_md)
        resolved_toc_title = toc_title or ("MỤC LỤC" if is_tdtu else "Table of Contents")
        toc_block = _build_toc_html(headings, figs, tbls, resolved_toc_title, is_tdtu)
    else:
        toc_block = ""

    resolved_rr = running_right if running_right is not None else _truncate_title(meta["title"], 55)
    if footer_left is None:
        resolved_fl = "Pending experimental entries marked [TBD]" if "[TBD:" in md_text else ""
    else:
        resolved_fl = footer_left

    css = _build_css(
        layout=layout,
        page_size=page_size,
        running_left=running_left,
        running_right=resolved_rr,
        footer_left=resolved_fl,
        accent=accent_color,
    )

    tag_html = f"<div class='journal-tag'>{html.escape(masthead_tag)}</div>" if masthead_tag else ""
    affil_html = f"<div class='affil-line'>{_inline(meta['affiliation'])}</div>" if meta["affiliation"] else ""
    email_html = f"<div class='affil-line'>{_inline(meta['email'])}</div>" if meta["email"] else ""
    authors_html = f"<div class='authors-line'>{_inline(meta['authors'])}</div>" if meta["authors"] else ""
    kw_html = (
        f"<p class='keywords'><strong>KEYWORDS:</strong> {_inline(meta['keywords'])}</p>"
        if meta["keywords"]
        else ""
    )
    note_html = f"<p class='pending-note'>{_inline(meta['note'])}</p>" if meta["note"] else ""

    if layout == "thesis-tdtu":
        cov_meta_lines = []
        if meta["advisor"]:
            cov_meta_lines.append(f"<div><strong>GIẢNG VIÊN HƯỚNG DẪN:</strong> {html.escape(meta['advisor'])}</div>")
        if meta["students"]:
            cov_meta_lines.append(f"<div><strong>SINH VIÊN THỰC HIỆN:</strong><br>{html.escape(meta['students']).replace('; ', '<br>')}</div>")
        elif meta["authors"]:
            cov_meta_lines.append(f"<div><strong>TÁC GIẢ:</strong> {html.escape(meta['authors'])}</div>")
        header_block = f"""
  <section class="tdtu-cover">
    <div>
      {f"<div class='cov-org'>{html.escape(meta['org_line'])}</div>" if meta['org_line'] else ""}
      <div class="cov-uni">{html.escape(meta['university'] or 'TRƯỜNG ĐẠI HỌC TÔN ĐỨC THẮNG')}</div>
      <div class="cov-fac">{html.escape(meta['faculty'] or 'KHOA KHOA HỌC ỨNG DỤNG')}</div>
      <div class="cov-rule"></div>
    </div>
    <div>
      <div class="cov-type">{html.escape(meta['report_type'] or 'BÁO CÁO / LUẬN VĂN')}</div>
      <div class="cov-title">{html.escape(meta['title'])}</div>
    </div>
    <div class="cov-meta">{''.join(cov_meta_lines)}</div>
    <div class="cov-date">{html.escape(meta['location_date'] or '')}</div>
  </section>"""
        abs_block = toc_block
        body_wrap = f"<main class='tdtu-body'>\n{body_html}\n</main>"
    elif layout == "1col":
        header_block = f"""
  <div class="title-block">
    {tag_html}
    <h1 class="paper-title">{_inline(meta['title'])}</h1>
    {authors_html}
    {affil_html}
    {email_html}
  </div>"""
        abs_block = ""
        if meta["abstract"] or meta["keywords"] or meta["note"]:
            abs_block = f"""
  <div class="abstract-band">
    <div class="abstract-heading">Abstract</div>
    {f'<p class="abstract-text">{_inline(meta["abstract"])}</p>' if meta["abstract"] else ""}
    {kw_html}
    {note_html}
  </div>"""
        abs_block += toc_block
        body_wrap = f"<div class='body-flow'>\n{body_html}\n</div>"
    else:
        header_block = f"""
  <div class="masthead">
    {tag_html}
    <h1 class="paper-title">{_inline(meta['title'])}</h1>
    {authors_html}
    {affil_html}
    {email_html}
  </div>"""
        abs_block = ""
        if meta["abstract"] or meta["keywords"] or meta["note"]:
            abs_block = f"""
  <div class="abstract-band">
    {f'<p class="abstract-text"><span class="abstract-label">ABSTRACT:</span>{_inline(meta["abstract"])}</p>' if meta["abstract"] else ""}
    {kw_html}
    {note_html}
  </div>"""
        body_wrap = f"<div class='two-col'>\n{body_html}\n</div>"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>{html.escape(meta['title'])}</title>
<style>{css}</style>
</head>
<body>
{header_block}
{abs_block}
{body_wrap}
</body>
</html>
"""


def _render_pdf(html_path: Path, pdf_path: Path, page_size: str) -> None:
    fmt = "A4" if page_size == "a4" else "Letter"
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="msedge")
        except Exception:
            browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(html_path.as_uri(), wait_until="networkidle")
        page.pdf(
            path=str(pdf_path),
            format=fmt,
            print_background=True,
            prefer_css_page_size=True,
        )
        browser.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Render a Markdown manuscript to publication-ready HTML and PDF via Playwright."
    )
    parser.add_argument("--md", type=Path, required=True, help="Input Markdown manuscript path.")
    parser.add_argument("--pdf", type=Path, required=True, help="Output PDF path.")
    parser.add_argument("--html", type=Path, default=None, help="Optional output HTML path.")
    parser.add_argument("--layout", choices=["2col", "1col", "thesis-tdtu"], default="2col", help="Page layout mode: 2col (journal), 1col (technical explainer), thesis-tdtu (TDTU A4 thesis/report).")
    parser.add_argument("--toc", action="store_true", help="Include clickable Table of Contents (auto-enabled for thesis-tdtu).")
    parser.add_argument("--toc-title", type=str, default=None, help="Custom TOC heading (e.g., 'Mục lục' or 'Table of Contents').")
    parser.add_argument("--page-size", choices=["letter", "a4"], default="letter", help="Paper size.")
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
    pdf_path = args.pdf.resolve()
    pdf_path.parent.mkdir(parents=True, exist_ok=True)

    masthead_tag = (
        ("Research Article" if args.layout == "2col" else "")
        if args.masthead_tag is None
        else args.masthead_tag
    )

    md_text = md_path.read_text(encoding="utf-8-sig")
    resolved_page_size = "a4" if args.layout == "thesis-tdtu" else args.page_size
    html_out = build_html(
        md_text,
        md_path.parent,
        layout=args.layout,
        page_size=resolved_page_size,
        masthead_tag=masthead_tag,
        running_left=args.running_left,
        running_right=args.running_right,
        footer_left=args.footer_left,
        accent_color=args.accent_color,
        toc_image=args.toc_image,
        show_toc=args.toc,
        toc_title=args.toc_title,
    )

    if args.html is not None:
        html_path = args.html.resolve()
        html_path.parent.mkdir(parents=True, exist_ok=True)
        html_path.write_text(html_out, encoding="utf-8")
        print(f"Wrote {html_path} ({html_path.stat().st_size:,} bytes)")
        _render_pdf(html_path, pdf_path, resolved_page_size)
    else:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_html = Path(tmpdir) / "manuscript.html"
            tmp_html.write_text(html_out, encoding="utf-8")
            _render_pdf(tmp_html, pdf_path, resolved_page_size)

    print(f"Wrote {pdf_path} ({pdf_path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
