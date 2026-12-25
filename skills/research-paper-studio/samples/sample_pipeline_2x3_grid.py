"""Sample Template 2: 2x3 Multi-Row Computational & Experimental Pipeline Grid (Natural S-Flow).

Demonstrates the canonical S-flow (boustrophedon) 2-row workflow layout with zero
long reverse connectors and zero diagonal slashes:
  - Row 1 reads LEFT -> RIGHT:  Step 1 -> Step 2 -> Step 3
  - Straight vertical drop:     Step 3 -> Step 4 (right column)
  - Row 2 reads RIGHT -> LEFT:  Step 4 -> Step 5 -> Step 6
  - Sharp rectangular blocks, thin pastel header tint, dashed output strip, zero drop shadows
  - 300 DPI RGB PNG (zero alpha channel), sized for >= 6.5 pt effective print labels

Run:
  python sample_pipeline_2x3_grid.py --out sample_pipeline_2x3_grid.png
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, Rectangle
from PIL import Image

BG_WHITE = "#FFFFFF"
INK = "#111111"
INK_MUTED = "#333333"
LINE_DARK = "#111111"

STEP_FILLS = [
    "#E8F1FA",  # Step 1 — pale blue
    "#E9F5EE",  # Step 2 — pale sage green
    "#F3EEF8",  # Step 3 — pale lavender
    "#FFF6E5",  # Step 4 — pale cream amber
    "#E8F1FA",  # Step 5 — pale blue
    "#FCECEB",  # Step 6 — pale rose (verification gate)
]

HEADER_TINTS = [
    "#D6E6F6",
    "#D7ECE0",
    "#E7DEF2",
    "#FBEBC9",
    "#D6E6F6",
    "#F7D8D6",
]

STEPS = [
    {
        "num": "STEP 1",
        "title": "Data & Structure Lock",
        "lines": [
            ("norm", "• Primary IDs & canonical SMILES"),
            ("norm", "• Exact 27-char InChIKey check"),
            ("norm", "• Stereoisomer & pH protonation"),
            ("norm", "• Mirror-image symmetry test"),
        ],
        "out": "→ Validated molecular inputs",
    },
    {
        "num": "STEP 2",
        "title": "Hard Chemical Gate",
        "lines": [
            ("norm", "• Required SMARTS motif filter"),
            ("norm", "• Separate ortho vs para electronics"),
            ("norm", "• Multi-lens 2D/3D similarity"),
            ("bold", "• Knock out mismatches FIRST"),
        ],
        "out": "→ Eligible candidate pool",
    },
    {
        "num": "STEP 3",
        "title": "Ranking & Robustness",
        "lines": [
            ("norm", "• Rank eligible set only"),
            ("norm", "• Weight-sensitivity sweep"),
            ("norm", "• Fixed-seed Monte Carlo check"),
            ("norm", "• Cost, safety & CRM audit"),
        ],
        "out": "→ Shortlist + co-analyte table",
    },
    {
        "num": "STEP 4",
        "title": "Physics & Units Audit",
        "lines": [
            ("norm", "• SI dimensions on 100% equations"),
            ("norm", "• Diluted mass balance (incl. matrix)"),
            ("norm", "• Core–shell FRET / radius check"),
            ("norm", "• Excitation OD & autofluorescence"),
        ],
        "out": "→ Verified equations & limits",
    },
    {
        "num": "STEP 5",
        "title": "Citation Entailment",
        "lines": [
            ("norm", "• Verify DOI & live abstracts"),
            ("norm", "• Match claim vs abstract/methods"),
            ("norm", "• Cite primary standards/laws"),
            ("norm", "• Flag extrapolations explicitly"),
        ],
        "out": "→ Auditable reference matrix",
    },
    {
        "num": "STEP 6",
        "title": "Cold-Read & Lab Gate",
        "lines": [
            ("bold", "• Cold-read reviewer (PDF only)"),
            ("norm", "• Automated audit PASS receipt"),
            ("norm", "• Keep unmeasured values [TBD]"),
            ("norm", "• Run fail-fast wet-lab tests"),
        ],
        "out": "→ Ready for submission / lab",
    },
]


def draw_ortho_arrow(ax, pts, lw=1.35, color=LINE_DARK, head_length=7.2, head_width=4.8):
    """Draw a crisp straight/orthogonal segment with a solid arrowhead."""
    if len(pts) > 2:
        xs = [p[0] for p in pts[:-1]]
        ys = [p[1] for p in pts[:-1]]
        ax.plot(xs, ys, color=color, lw=lw, solid_capstyle="butt", solid_joinstyle="miter", zorder=3)
    arr = FancyArrowPatch(
        pts[-2], pts[-1],
        arrowstyle=f"-|>,head_length={head_length},head_width={head_width}",
        mutation_scale=1.0,
        color=color,
        lw=lw,
        shrinkA=0,
        shrinkB=0,
        zorder=4,
    )
    ax.add_patch(arr)


def build_diagram(out_path: Path) -> None:
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "mathtext.fontset": "dejavusans",
        "figure.facecolor": BG_WHITE,
        "savefig.facecolor": BG_WHITE,
        "text.color": INK,
    })

    # Target print width = 6.5–7.0 in (scale ~0.68–0.73).
    fig_w, fig_h = 9.6, 5.95
    fig = plt.figure(figsize=(fig_w, fig_h), dpi=300, facecolor=BG_WHITE)
    ax = fig.add_axes([0.0, 0.0, 1.0, 1.0])
    ax.set_xlim(0.0, fig_w)
    ax.set_ylim(0.0, fig_h)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_facecolor(BG_WHITE)
    ax.add_patch(Rectangle((0, 0), fig_w, fig_h, facecolor=BG_WHITE, edgecolor="none", zorder=0))

    # Title band
    ax.text(
        fig_w / 2.0, 5.54,
        "Six-Step Verified Modeling & Manuscript Pipeline (S-Flow Template)",
        ha="center", va="center", fontsize=13.0, fontweight="bold", color=INK,
    )
    ax.text(
        fig_w / 2.0, 5.20,
        "S-flow layout: Row 1 left → right (1→2→3), straight drop (3↓4), Row 2 right → left (4→5→6)",
        ha="center", va="center", fontsize=8.8, color=INK_MUTED,
    )
    ax.plot([0.22, fig_w - 0.22], [4.99, 4.99], color="#CCCCCC", lw=0.75, zorder=1)

    # 2 rows × 3 cols grid geometry
    margin_x = 0.22
    gap_x = 0.30
    box_w = (fig_w - 2 * margin_x - 2 * gap_x) / 3.0  # 2.853 in
    box_h = 2.02
    hdr_h = 0.46
    foot_h = 0.31

    y_row1_top = 4.82
    y_row1_bot = y_row1_top - box_h
    gap_y = 0.36
    y_row2_top = y_row1_bot - gap_y
    y_row2_bot = y_row2_top - box_h

    xs = [margin_x + i * (box_w + gap_x) for i in range(3)]
    # Natural S-flow (boustrophedon):
    #   Row 1: STEP 1 (left), STEP 2 (mid), STEP 3 (right)
    #   Row 2: STEP 4 (right), STEP 5 (mid), STEP 6 (left)
    coords = [
        (xs[0], y_row1_bot), (xs[1], y_row1_bot), (xs[2], y_row1_bot),
        (xs[2], y_row2_bot), (xs[1], y_row2_bot), (xs[0], y_row2_bot),
    ]

    for idx, step in enumerate(STEPS):
        bx, by = coords[idx]
        ax.add_patch(Rectangle(
            (bx, by), box_w, box_h,
            facecolor=STEP_FILLS[idx], edgecolor=LINE_DARK, lw=1.05, zorder=2,
        ))
        ax.add_patch(Rectangle(
            (bx, by + box_h - hdr_h), box_w, hdr_h,
            facecolor=HEADER_TINTS[idx], edgecolor="none", zorder=2.1,
        ))
        ax.plot(
            [bx, bx + box_w], [by + box_h - hdr_h, by + box_h - hdr_h],
            color=LINE_DARK, lw=0.80, zorder=2.5,
        )
        ax.add_patch(Rectangle(
            (bx, by), box_w, box_h,
            facecolor="none", edgecolor=LINE_DARK, lw=1.05, zorder=3,
        ))
        ax.plot(
            [bx + 0.08, bx + box_w - 0.08], [by + foot_h, by + foot_h],
            color="#888888", lw=0.55, ls="--", zorder=2.5,
        )

        # Header
        ax.text(
            bx + 0.11, by + box_h - hdr_h / 2.0 + 0.105,
            step["num"],
            ha="left", va="center", fontsize=7.6, fontweight="bold",
            color="#7F1D1D" if idx == 5 else "#1E3A5F", zorder=4,
        )
        ax.text(
            bx + 0.11, by + box_h - hdr_h / 2.0 - 0.085,
            step["title"],
            ha="left", va="center", fontsize=9.8, fontweight="bold",
            color=INK, zorder=4,
        )

        # Body bullets
        body_top = by + box_h - hdr_h - 0.19
        body_bot = by + foot_h + 0.19
        n_lines = len(step["lines"])
        line_step = (body_top - body_bot) / max(n_lines - 1, 1)
        for li, (style, txt) in enumerate(step["lines"]):
            ly = body_top - li * line_step
            ax.text(
                bx + 0.10, ly, txt,
                ha="left", va="center", fontsize=8.55,
                fontweight="bold" if style == "bold" else "normal",
                color=INK, zorder=4,
            )

        # Footer output line
        ax.text(
            bx + 0.10, by + foot_h / 2.0,
            step["out"],
            ha="left", va="center", fontsize=8.0, fontweight="bold",
            color="#7F1D1D" if idx == 5 else "#1B4332", zorder=4,
        )

    # 5 short straight arrows forming a crisp natural S-flow:
    mid_y_r1 = y_row1_bot + box_h / 2.0
    mid_y_r2 = y_row2_bot + box_h / 2.0

    # Row 1: STEP 1 -> STEP 2 -> STEP 3 (left -> right)
    draw_ortho_arrow(ax, [(xs[0] + box_w, mid_y_r1), (xs[1] - 0.015, mid_y_r1)])
    draw_ortho_arrow(ax, [(xs[1] + box_w, mid_y_r1), (xs[2] - 0.015, mid_y_r1)])

    # Straight vertical drop: STEP 3 ↓ STEP 4 (right column)
    draw_ortho_arrow(ax, [
        (xs[2] + box_w / 2.0, y_row1_bot),
        (xs[2] + box_w / 2.0, y_row2_top + 0.015),
    ])

    # Row 2: STEP 4 -> STEP 5 -> STEP 6 (right -> left)
    draw_ortho_arrow(ax, [(xs[2], mid_y_r2), (xs[1] + box_w + 0.015, mid_y_r2)])
    draw_ortho_arrow(ax, [(xs[1], mid_y_r2), (xs[0] + box_w + 0.015, mid_y_r2)])

    # Subtle bottom-left / inter-row indicator note
    y_corridor = (y_row1_bot + y_row2_top) / 2.0
    ax.text(
        xs[1] + box_w / 2.0, y_corridor,
        "Row 2 continues right → left (natural S-flow, zero cross-grid jump)",
        ha="center", va="center", fontsize=7.6, color="#555555", style="italic",
    )

    # Bottom note
    ax.plot([0.22, fig_w - 0.22], [0.27, 0.27], color="#CCCCCC", lw=0.65, zorder=1)
    ax.text(
        fig_w / 2.0, 0.135,
        "S-flow layout: Row 1 left → right (1→2→3), straight drop (3↓4), Row 2 right → left (4→5→6) • 300 DPI RGB, zero alpha.",
        ha="center", va="center", fontsize=7.8, color=INK_MUTED, style="italic",
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = str(out_path) + ".tmp.png"
    fig.savefig(tmp, dpi=300, facecolor=BG_WHITE, transparent=False)
    plt.close(fig)
    Image.open(tmp).convert("RGB").save(out_path, format="PNG", dpi=(300, 300), optimize=True)
    os.remove(tmp)
    with Image.open(out_path) as im:
        print(f"SAVED: {out_path} | size={im.size} | mode={im.mode} | dpi={im.info.get('dpi')}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Render sample 2x3 natural S-flow pipeline grid diagram.")
    ap.add_argument("--out", type=Path, default=Path("sample_pipeline_2x3_grid.png"))
    args = ap.parse_args()
    build_diagram(args.out)


if __name__ == "__main__":
    main()
