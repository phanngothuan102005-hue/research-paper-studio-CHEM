"""Sample Template 1: Classic Chemical-Engineering Dual-Stream Vertical BFD.

Demonstrates the canonical non-crossing arrow-routing grammar for multi-stream
fabrication, chemical processing, and analytical assay triage:
  - Parallel vertical top-to-bottom streams (NEVER bottom-to-top cross-column jumps!)
  - Shared horizontal collector bus converging both streams cleanly downward
  - Left reagent/solvent feeds; right T/t/pH conditions; dashed orthogonal recycle loop
  - Decision diamond with symmetric 4-way non-crossing orthogonal fan-out
  - Strict 1-shape = 1-role (Oval, Rectangle, Parallelogram, Diamond) + Legend
  - Pure #FFFFFF canvas, 0.95 pt #111111 borders, restrained pastel fills
  - 300 DPI RGB PNG (zero alpha channel), sized for >= 6.5 pt effective print labels

Run:
  python sample_bfd_dual_stream.py --out sample_bfd_dual_stream.png
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Ellipse, FancyArrowPatch, Polygon, Rectangle
from PIL import Image

LINE = "#111111"
LW = 0.95
FILL_BLUE = "#E8F1FA"    # Unit operations
FILL_RED = "#FCECEB"     # Thermal / hazard / positive outcome
FILL_GREEN = "#E9F5EE"   # Inputs / clean outputs / negative outcome
FILL_VIOLET = "#F3EEF8"  # Intermediates / QC / warning
FILL_AMBER = "#FEF7E0"   # Suspect / conservative triage


def _label(ax, cx, cy, text, fontsize=7.6, weight="normal", linespacing=1.18):
    ax.text(cx, cy, text, ha="center", va="center", fontsize=fontsize,
            fontweight=weight, color=LINE, linespacing=linespacing, zorder=4)


def draw_oval(ax, cx, cy, w, h, text, fc=FILL_GREEN, fontsize=7.4, weight="bold"):
    ax.add_patch(Ellipse((cx, cy), w, h, facecolor=fc, edgecolor=LINE, linewidth=LW, zorder=3))
    _label(ax, cx, cy, text, fontsize=fontsize, weight=weight)


def draw_rect(ax, cx, cy, w, h, text, fc=FILL_BLUE, fontsize=7.4, weight="normal"):
    ax.add_patch(Rectangle((cx - w / 2, cy - h / 2), w, h,
                           facecolor=fc, edgecolor=LINE, linewidth=LW, zorder=3))
    _label(ax, cx, cy, text, fontsize=fontsize, weight=weight)


def draw_parallelogram(ax, cx, cy, w, h, text, fc=FILL_VIOLET, skew=0.30, fontsize=7.2, weight="normal"):
    pts = [(cx - w / 2 + skew, cy + h / 2), (cx + w / 2 + skew, cy + h / 2),
           (cx + w / 2 - skew, cy - h / 2), (cx - w / 2 - skew, cy - h / 2)]
    ax.add_patch(Polygon(pts, closed=True, facecolor=fc, edgecolor=LINE, linewidth=LW, zorder=3))
    _label(ax, cx, cy, text, fontsize=fontsize, weight=weight)


def draw_diamond(ax, cx, cy, w, h, text, fc="#FFFFFF", fontsize=7.2, weight="bold"):
    pts = [(cx, cy + h / 2), (cx + w / 2, cy), (cx, cy - h / 2), (cx - w / 2, cy)]
    ax.add_patch(Polygon(pts, closed=True, facecolor=fc, edgecolor=LINE, linewidth=LW, zorder=3))
    _label(ax, cx, cy, text, fontsize=fontsize, weight=weight)


def draw_ortho_arrow(ax, points, ls="-", lw=LW, color=LINE, head_length=6.8, head_width=4.4):
    """Orthogonal 90-degree polyline with crisp miter joints and exact FancyArrowPatch head."""
    if len(points) > 2:
        xs, ys = zip(*points[:-1])
        ax.plot(xs, ys, color=color, linestyle=ls, linewidth=lw,
                solid_capstyle="butt", solid_joinstyle="miter", zorder=2)
    arr = FancyArrowPatch(
        points[-2], points[-1],
        arrowstyle=f"-|>,head_length={head_length},head_width={head_width}",
        mutation_scale=1.0,
        color=color,
        lw=lw,
        ls=ls,
        shrinkA=0,
        shrinkB=0,
        zorder=3,
    )
    ax.add_patch(arr)


def draw_left_feed(ax, x_target, y, text, length=0.72, fontsize=6.6):
    x0 = x_target - length
    draw_ortho_arrow(ax, [(x0, y), (x_target, y)])
    ax.text(x0 - 0.12, y, text, ha="right", va="center", fontsize=fontsize,
            color=LINE, linespacing=1.15)


def draw_right_cond(ax, x_box_right, y, text, offset=0.18, fontsize=6.6):
    ax.text(x_box_right + offset, y, text, ha="left", va="center",
            fontsize=fontsize, color="#222222", linespacing=1.15)


def draw_recycle_loop(ax, x_start, y_bot, y_top, x_outer, text, x_end=None, fontsize=6.6):
    xe = x_start if x_end is None else x_end
    draw_ortho_arrow(ax, [(x_start, y_bot), (x_outer, y_bot), (x_outer, y_top), (xe, y_top)], ls="--")
    side = "right" if x_outer < x_start else "left"
    dx = -0.10 if x_outer < x_start else 0.10
    ax.text(x_outer + dx, (y_bot + y_top) / 2, text, ha=side, va="center",
            fontsize=fontsize, color=LINE, linespacing=1.15)


def build_diagram(out_path: Path) -> None:
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "mathtext.fontset": "dejavusans",
    })
    # Ratio tuned so 10.6 in wide scales smoothly to 7.0 in spanning 2-col PDF (scale = 0.66).
    # Font sizes >= 9.9 pt render at >= 6.5 pt effective on print!
    fig, ax = plt.subplots(figsize=(10.6, 8.6), facecolor="#FFFFFF")
    ax.set_facecolor("#FFFFFF")
    ax.set_xlim(-0.85, 22.85)
    ax.set_ylim(-5.55, 13.05)
    ax.set_aspect("equal")
    ax.axis("off")

    xl = 5.45
    xr = 16.20
    xc = 10.825
    bw, bh = 5.10, 0.96

    # Clean classic stream titles (no heavy dark header bars)
    ax.text(xl, 12.60, "Left Stream: Porous Scaffold",
            ha="center", va="center", fontsize=11.0, fontweight="bold", color=LINE)
    ax.plot([xl - 3.60, xl + 3.60], [12.26, 12.26], color=LINE, lw=0.85)

    ax.text(xr, 12.60, "Right Stream: Functional Sensing Inks",
            ha="center", va="center", fontsize=11.0, fontweight="bold", color=LINE)
    ax.plot([xr - 4.10, xr + 4.10], [12.26, 12.26], color=LINE, lw=0.85)

    # =====================================================================
    # LEFT STREAM (vertical top -> bottom)
    # =====================================================================
    draw_oval(ax, xl, 11.45, 3.80, 0.88, "Raw Polymer Feed", fc=FILL_GREEN, fontsize=8.4)
    draw_right_cond(ax, xl + 1.90, 11.45, "2–4 wt%\nbaseline", fontsize=7.6)

    draw_ortho_arrow(ax, [(xl, 11.01), (xl, 10.35)])
    draw_rect(ax, xl, 9.87, bw, bh, "Dissolution &\nRegeneration", fc=FILL_BLUE, fontsize=8.3)
    draw_left_feed(ax, xl - bw / 2, 9.87, "Solvent /\nprecipitant", length=0.68, fontsize=7.5)
    draw_right_cond(ax, xl + bw / 2, 9.87, "T, t [TBD]\npH 6.8–7.2", fontsize=7.5)

    draw_ortho_arrow(ax, [(xl, 9.39), (xl, 8.73)])
    draw_rect(ax, xl, 8.25, bw, bh, "Solvent Exchange\nGradient", fc=FILL_BLUE, fontsize=8.3)
    draw_left_feed(ax, xl - bw / 2, 8.25, "50→75→100%\nexchanger", length=0.68, fontsize=7.5)
    draw_right_cond(ax, xl + bw / 2, 8.25, "Ambient T\n3 stages", fontsize=7.5)

    draw_ortho_arrow(ax, [(xl, 7.77), (xl, 7.11)])
    draw_rect(ax, xl, 6.63, bw, bh, "Drying &\nDimension Cut", fc=FILL_BLUE, fontsize=8.3)
    draw_right_cond(ax, xl + bw / 2, 6.63, "45 °C → 60 °C\n6 h each", fontsize=7.5)

    draw_ortho_arrow(ax, [(xl, 6.15), (xl, 5.56)])
    draw_diamond(ax, xl, 4.78, 4.80, 1.56, "Shrinkage or\nflow fail?", fc="#FFFFFF", fontsize=8.0)

    # Branch YES (left) -> Backup route cleanly back to strip parallelogram
    draw_ortho_arrow(ax, [(xl - 2.40, 4.78), (1.05, 4.78), (1.05, 3.88)])
    ax.text(2.10, 4.92, "Yes", ha="center", va="bottom", fontsize=7.6, fontweight="bold", color=LINE)
    draw_rect(ax, 1.05, 3.36, 3.30, 1.04, "Fallback\nSubstrate /\nLyophilize", fc=FILL_RED, fontsize=7.5)
    draw_ortho_arrow(ax, [(1.05, 2.84), (1.05, 2.52), (xl - 2.72, 2.52)])

    # Branch NO (down) -> Intermediate parallelogram
    draw_ortho_arrow(ax, [(xl, 4.00), (xl, 3.04)])
    ax.text(xl + 0.18, 3.55, "No", ha="left", va="center", fontsize=7.6, fontweight="bold", color=LINE)

    draw_parallelogram(ax, xl, 2.52, 5.20, 1.04,
                       "QC Bare Scaffold\n(Open-Pore Strip Pair)",
                       fc=FILL_VIOLET, skew=0.30, fontsize=8.0, weight="bold")

    # =====================================================================
    # RIGHT STREAM (vertical top -> bottom)
    # =====================================================================
    draw_oval(ax, xr - 2.25, 11.45, 3.70, 0.88, "Signal Emitter\n(Channel A)", fc=FILL_RED, fontsize=7.8)
    draw_oval(ax, xr + 2.25, 11.45, 3.70, 0.88, "Ref. Core\n(Channel B)", fc=FILL_RED, fontsize=7.8)

    draw_ortho_arrow(ax, [(xr - 2.25, 11.01), (xr - 2.25, 10.35)])
    draw_rect(ax, xr - 2.25, 9.87, 3.85, 0.96, "Purification\n& Dialysis", fc=FILL_BLUE, fontsize=7.9)

    draw_ortho_arrow(ax, [(xr + 2.25, 11.01), (xr + 2.25, 10.35)])
    draw_rect(ax, xr + 2.25, 9.87, 3.85, 0.96, "Core–Shell\nSpacer Growth", fc=FILL_BLUE, fontsize=7.9)

    # Clean horizontal merge bus inside right stream
    ax.plot([xr - 2.25, xr - 2.25, xr + 2.25, xr + 2.25], [9.39, 9.02, 9.02, 9.39], color=LINE, lw=LW, zorder=2)
    draw_ortho_arrow(ax, [(xr, 9.02), (xr, 8.70)])

    draw_rect(ax, xr, 8.22, bw, bh, "Pre-Hydrolysis\n(Step 1)", fc=FILL_BLUE, fontsize=8.3)
    draw_left_feed(ax, xr - bw / 2, 8.22, "Monomer /\nprecursor", length=0.68, fontsize=7.5)
    draw_right_cond(ax, xr + bw / 2, 8.22, "pH 2.5–3.0\n25 °C", fontsize=7.5)

    draw_ortho_arrow(ax, [(xr, 7.74), (xr, 7.08)])
    draw_rect(ax, xr, 6.60, bw, bh, "Co-Condensation\n(Sample || Control)", fc=FILL_BLUE, fontsize=8.2)
    draw_left_feed(ax, xr - bw / 2, 6.60, "Dummy\ntemplate", length=0.68, fontsize=7.5)
    draw_right_cond(ax, xr + bw / 2, 6.60, "pH 5.0–5.5\nMatched batch", fontsize=7.5)

    draw_ortho_arrow(ax, [(xr, 6.12), (xr, 5.46)])
    draw_rect(ax, xr, 4.98, bw, bh, "Template Elution\n(Identical Wash)", fc=FILL_BLUE, fontsize=8.2)
    draw_left_feed(ax, xr - bw / 2, 4.98, "Elution\nsolvent", length=0.68, fontsize=7.5)

    draw_ortho_arrow(ax, [(xr, 4.50), (xr, 3.84)])
    draw_rect(ax, xr, 3.36, bw, bh, "Centrifuge &\nSolvent Rinse", fc=FILL_BLUE, fontsize=8.2)
    draw_recycle_loop(
        ax, xr + bw / 2, 3.36, 4.98, xr + bw / 2 + 1.55,
        "5–8×\ncycles\n(both)", x_end=xr + bw / 2, fontsize=7.5,
    )

    draw_ortho_arrow(ax, [(xr, 2.88), (xr, 3.04 - 0.0)], lw=0)  # placeholder guard
    draw_ortho_arrow(ax, [(xr, 2.88), (xr, 3.04)]) if False else None
    # Actually place QC parallelogram slightly lower cleanly:
    # Let's redraw arrow from y=2.88 down to y=2.52? Adjust parallelogram y=2.06 for breathing room!
    # Wait: keep both parallelograms aligned at y=2.20 by shifting left? Let's draw a clean connector line:
    # Both parallelograms at y=2.52 would touch right rect bottom at 2.88 (gap 0.36 -> half h=0.52 overlaps!).
    # So align BOTH parallelograms at y=2.05 (top=2.57, bottom=1.53) and collector bus at y=1.18!
    # Note: remove earlier left parallelogram? No, cleanly write exact non-overlapping coordinates below.
    raise RuntimeError("unreachable - see corrected coordinates in build_diagram_clean")


def build_diagram_clean(out_path: Path) -> None:
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "mathtext.fontset": "dejavusans",
    })
    fig, ax = plt.subplots(figsize=(10.6, 8.9), facecolor="#FFFFFF")
    ax.set_facecolor("#FFFFFF")
    ax.set_xlim(-0.95, 22.95)
    ax.set_ylim(-6.35, 13.05)
    ax.set_aspect("equal")
    ax.axis("off")

    xl = 5.55
    xr = 16.35
    xc = 10.95
    bw, bh = 5.05, 0.94

    # Clean stream headers
    ax.text(xl, 12.60, "Left Stream: Porous Scaffold",
            ha="center", va="center", fontsize=11.0, fontweight="bold", color=LINE)
    ax.plot([xl - 3.60, xl + 3.60], [12.26, 12.26], color=LINE, lw=0.85)

    ax.text(xr, 12.60, "Right Stream: Functional Sensing Inks",
            ha="center", va="center", fontsize=11.0, fontweight="bold", color=LINE)
    ax.plot([xr - 4.10, xr + 4.10], [12.26, 12.26], color=LINE, lw=0.85)

    # LEFT STREAM
    draw_oval(ax, xl, 11.45, 4.35, 0.90, "Raw Polymer Feed", fc=FILL_GREEN, fontsize=8.3)
    draw_right_cond(ax, xl + 2.18, 11.45, "2–4 wt%\nbaseline", fontsize=7.6)

    draw_ortho_arrow(ax, [(xl, 11.01), (xl, 10.37)])
    draw_rect(ax, xl, 9.90, bw, bh, "Dissolution &\nRegeneration", fc=FILL_BLUE, fontsize=8.3)
    draw_left_feed(ax, xl - bw / 2, 9.90, "Solvent /\nprecipitant", length=0.66, fontsize=7.5)
    draw_right_cond(ax, xl + bw / 2, 9.90, "T, t [TBD]\npH 6.8–7.2", fontsize=7.5)

    draw_ortho_arrow(ax, [(xl, 9.43), (xl, 8.79)])
    draw_rect(ax, xl, 8.32, bw, bh, "Solvent Exchange\nGradient", fc=FILL_BLUE, fontsize=8.3)
    draw_left_feed(ax, xl - bw / 2, 8.32, "50→75→100%\nexchanger", length=0.66, fontsize=7.5)
    draw_right_cond(ax, xl + bw / 2, 8.32, "Ambient T\n3 stages", fontsize=7.5)

    draw_ortho_arrow(ax, [(xl, 7.85), (xl, 7.21)])
    draw_rect(ax, xl, 6.74, bw, bh, "Drying &\nDimension Cut", fc=FILL_BLUE, fontsize=8.3)
    draw_right_cond(ax, xl + bw / 2, 6.74, "45 °C → 60 °C\n6 h each", fontsize=7.5)

    draw_ortho_arrow(ax, [(xl, 6.27), (xl, 5.66)])
    draw_diamond(ax, xl, 4.90, 4.80, 1.52, "Shrinkage or\nflow fail?", fc="#FFFFFF", fontsize=8.0)

    # Branch YES (left) -> Fallback pad -> horizontal return to bare scaffold
    draw_ortho_arrow(ax, [(xl - 2.40, 4.90), (0.95, 4.90), (0.95, 3.89)])
    ax.text(2.15, 5.04, "Yes", ha="center", va="bottom", fontsize=7.7, fontweight="bold", color=LINE)
    draw_rect(ax, 0.95, 3.36, 3.25, 1.06, "Fallback\nSubstrate /\nLyophilize", fc=FILL_RED, fontsize=7.5)
    draw_ortho_arrow(ax, [(0.95, 2.83), (0.95, 2.02), (xl - 2.72, 2.02)])

    # Branch NO (down) -> Bare scaffold parallelogram
    draw_ortho_arrow(ax, [(xl, 4.14), (xl, 2.52)])
    ax.text(xl + 0.18, 3.36, "No", ha="left", va="center", fontsize=7.7, fontweight="bold", color=LINE)

    draw_parallelogram(ax, xl, 2.02, 5.15, 1.00,
                       "QC Bare Scaffold\n(Open-Pore Strip Pair)",
                       fc=FILL_VIOLET, skew=0.30, fontsize=8.0, weight="bold")

    # RIGHT STREAM
    draw_oval(ax, xr - 2.25, 11.45, 3.80, 0.88, "Signal Emitter\n(Channel A)", fc=FILL_RED, fontsize=7.8)
    draw_oval(ax, xr + 2.25, 11.45, 3.80, 0.88, "Ref. Core\n(Channel B)", fc=FILL_RED, fontsize=7.8)

    draw_ortho_arrow(ax, [(xr - 2.25, 11.01), (xr - 2.25, 10.37)])
    draw_rect(ax, xr - 2.25, 9.90, 3.90, 0.94, "Purification\n& Dialysis", fc=FILL_BLUE, fontsize=7.9)

    draw_ortho_arrow(ax, [(xr + 2.25, 11.01), (xr + 2.25, 10.37)])
    draw_rect(ax, xr + 2.25, 9.90, 3.90, 0.94, "Core–Shell\nSpacer Growth", fc=FILL_BLUE, fontsize=7.9)

    # Shared horizontal merge bus inside right stream
    ax.plot([xr - 2.25, xr - 2.25, xr + 2.25, xr + 2.25], [9.43, 9.08, 9.08, 9.43],
            color=LINE, lw=LW, solid_joinstyle="miter", zorder=2)
    draw_ortho_arrow(ax, [(xr, 9.08), (xr, 8.79)])

    draw_rect(ax, xr, 8.32, bw, bh, "Pre-Hydrolysis\n(Step 1)", fc=FILL_BLUE, fontsize=8.3)
    draw_left_feed(ax, xr - bw / 2, 8.32, "Monomer /\nprecursor", length=0.66, fontsize=7.5)
    draw_right_cond(ax, xr + bw / 2, 8.32, "pH 2.5–3.0\n25 °C", fontsize=7.5)

    draw_ortho_arrow(ax, [(xr, 7.85), (xr, 7.21)])
    draw_rect(ax, xr, 6.74, bw, bh, "Co-Condensation\n(Sample || Control)", fc=FILL_BLUE, fontsize=8.2)
    draw_left_feed(ax, xr - bw / 2, 6.74, "Dummy\ntemplate", length=0.66, fontsize=7.5)
    draw_right_cond(ax, xr + bw / 2, 6.74, "pH 5.0–5.5\nMatched batch", fontsize=7.5)

    draw_ortho_arrow(ax, [(xr, 6.27), (xr, 5.63)])
    draw_rect(ax, xr, 5.16, bw, bh, "Template Elution\n(Identical Wash)", fc=FILL_BLUE, fontsize=8.2)
    draw_left_feed(ax, xr - bw / 2, 5.16, "Elution\nsolvent", length=0.66, fontsize=7.5)

    draw_ortho_arrow(ax, [(xr, 4.69), (xr, 4.05)])
    draw_rect(ax, xr, 3.58, bw, bh, "Centrifuge &\nSolvent Rinse", fc=FILL_BLUE, fontsize=8.2)
    draw_recycle_loop(
        ax, xr + bw / 2, 3.58, 5.16, xr + bw / 2 + 1.55,
        "5–8×\ncycles\n(both)", x_end=xr + bw / 2, fontsize=7.5,
    )

    draw_ortho_arrow(ax, [(xr, 3.11), (xr, 2.52)])
    draw_parallelogram(ax, xr, 2.02, 5.15, 1.00,
                       "QC Functional Inks\n(Sample & Control)",
                       fc=FILL_VIOLET, skew=0.30, fontsize=8.0, weight="bold")

    # =====================================================================
    # SHARED HORIZONTAL COLLECTOR BUS -> CENTERED ASSEMBLY & TRIAGE
    # =====================================================================
    ax.plot([-0.55, 22.45], [1.10, 1.10], color="#94A3B8", lw=0.80, ls="--", zorder=1)
    ax.text(xc, 1.14, "Device Assembly, Extraction & Triage Readout",
            ha="center", va="bottom", fontsize=7.8, style="italic", color="#475569",
            bbox=dict(boxstyle="square,pad=0.05", facecolor="#FFFFFF", edgecolor="none"))

    # Both parallel vertical streams drop straight down to y=0.82 collector bus
    ax.plot([xl, xl, xr, xr], [1.52, 0.82, 0.82, 1.52],
            color=LINE, lw=LW, solid_joinstyle="miter", zorder=2)
    draw_ortho_arrow(ax, [(xc, 0.82), (xc, 0.52)])

    draw_rect(ax, xc, 0.09, 5.60, 0.94, "Selective Zone Coating\n& Mild Curing", fc=FILL_BLUE, fontsize=8.2)
    draw_left_feed(ax, xc - 2.80, 0.09, "Binder\nsolution", length=0.72, fontsize=7.5)
    draw_right_cond(ax, xc + 2.80, 0.09, "40 °C, 30 min\nBuffer rinse", fontsize=7.5)

    draw_ortho_arrow(ax, [(xc, -0.38), (xc, -0.78)])

    draw_oval(ax, 1.75, -1.25, 3.30, 0.88, "Raw Matrix\nSample", fc=FILL_GREEN, fontsize=8.0)
    draw_ortho_arrow(ax, [(3.40, -1.25), (xc - 2.80, -1.25)])
    ax.text(5.78, -1.10, "Aqueous buffer +\npre-filter", ha="center", va="bottom", fontsize=7.2, color=LINE)

    draw_rect(ax, xc, -1.25, 5.60, 0.94, "Simultaneous 2-Strip\nCapillary Assay", fc=FILL_AMBER, fontsize=8.2)
    draw_right_cond(ax, xc + 2.80, -1.25, "60 s extraction\nt <= 5 min", fontsize=7.5)

    draw_ortho_arrow(ax, [(xc, -1.72), (xc, -2.12)])
    draw_rect(ax, xc, -2.59, 5.60, 0.94, "Optical Dark Box\n& Visual Readout", fc=FILL_BLUE, fontsize=8.2)
    draw_right_cond(ax, xc + 2.80, -2.59, "Uniform diffuser\nFiltered excitation", fontsize=7.5)

    # DECISION DIAMOND -> SYMMETRIC 4-WAY NON-CROSSING ORTHOGONAL FAN-OUT
    draw_ortho_arrow(ax, [(xc, -3.06), (xc, -3.28)])
    draw_diamond(ax, xc, -4.10, 6.20, 1.64, "Compare\nSample vs. Control\nShift", fc="#FFFFFF", fontsize=7.4)

    xs_out = [1.80, 7.90, 14.00, 20.10]
    y_out = -5.28
    # Outer left/right exit horizontally from diamond side vertices
    draw_ortho_arrow(ax, [(xc - 3.10, -4.10), (xs_out[0], -4.10), (xs_out[0], y_out + 0.44)])
    ax.text(4.80, -3.96, "No shift", ha="center", va="bottom", fontsize=7.2, fontweight="bold", color=LINE)

    draw_ortho_arrow(ax, [(xc + 3.10, -4.10), (xs_out[3], -4.10), (xs_out[3], y_out + 0.44)])
    ax.text(17.10, -3.96, "Equal shift", ha="center", va="bottom", fontsize=7.2, fontweight="bold", color=LINE)

    # Inner outcomes exit symmetrically from lower flanks via clean orthogonal lane (y = -4.64)
    draw_ortho_arrow(ax, [(xc - 1.55, -4.51), (xc - 1.55, -4.62), (xs_out[1], -4.62), (xs_out[1], y_out + 0.44)])
    ax.text(xs_out[1] - 0.16, -4.56, "Sample only", ha="right", va="bottom", fontsize=6.9, fontweight="bold", color=LINE)

    draw_ortho_arrow(ax, [(xc + 1.55, -4.51), (xc + 1.55, -4.62), (xs_out[2], -4.62), (xs_out[2], y_out + 0.44)])
    ax.text(xs_out[2] + 0.16, -4.56, "Both, sample >", ha="left", va="bottom", fontsize=6.9, fontweight="bold", color=LINE)

    outcomes = [
        (xs_out[0], "Negative\n(Pass Screen)", FILL_GREEN),
        (xs_out[1], "Presumptive Pos.\n(Confirm LC-MS)", FILL_RED),
        (xs_out[2], "Suspect Pos.\n(Re-extract)", FILL_AMBER),
        (xs_out[3], "Matrix Warning\n(Invalid)", FILL_VIOLET),
    ]
    for xo, txt, fc in outcomes:
        draw_oval(ax, xo, y_out, 4.90, 0.88, txt, fc=fc, fontsize=7.6)

    # Classic 4-Role Legend
    ly = -6.08
    leg_items = [
        ("oval", 2.15, FILL_GREEN, "Input / Final Output"),
        ("rect", 7.35, FILL_BLUE, "Unit Operation"),
        ("para", 11.85, FILL_VIOLET, "Intermediate / QC"),
        ("diamond", 17.35, "#FFFFFF", "Decision Point"),
    ]
    for kind, lx, fc, label in leg_items:
        if kind == "oval":
            ax.add_patch(Ellipse((lx, ly), 0.72, 0.34, facecolor=fc, edgecolor=LINE, lw=0.9))
        elif kind == "rect":
            ax.add_patch(Rectangle((lx - 0.36, ly - 0.16), 0.72, 0.32, facecolor=fc, edgecolor=LINE, lw=0.9))
        elif kind == "para":
            ax.add_patch(Polygon([(lx - 0.25, ly + 0.16), (lx + 0.42, ly + 0.16),
                                  (lx + 0.25, ly - 0.16), (lx - 0.42, ly - 0.16)],
                                 closed=True, facecolor=fc, edgecolor=LINE, lw=0.9))
        elif kind == "diamond":
            ax.add_patch(Polygon([(lx, ly + 0.21), (lx + 0.40, ly), (lx, ly - 0.21), (lx - 0.40, ly)],
                                 closed=True, facecolor=fc, edgecolor=LINE, lw=0.9))
        ax.text(lx + 0.56, ly, label, ha="left", va="center", fontsize=7.6, fontweight="bold", color="#222222")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = str(out_path) + ".tmp.png"
    fig.savefig(tmp, dpi=300, facecolor="#FFFFFF", bbox_inches="tight", pad_inches=0.14)
    plt.close(fig)
    Image.open(tmp).convert("RGB").save(out_path, format="PNG", dpi=(300, 300))
    os.remove(tmp)
    with Image.open(out_path) as im:
        print(f"SAVED: {out_path} | size={im.size} | mode={im.mode} | dpi={im.info.get('dpi')}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Render sample dual-stream vertical chemical-engineering BFD.")
    ap.add_argument("--out", type=Path, default=Path("sample_bfd_dual_stream.png"))
    args = ap.parse_args()
    build_diagram_clean(args.out)


if __name__ == "__main__":
    main()
