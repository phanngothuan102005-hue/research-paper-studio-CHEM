# Classic Chemical-Engineering Vertical BFD & Multi-Row Pipeline Diagrams (Matplotlib Pattern)

Copy-paste-ready Matplotlib rules and primitives for publication-grade flowcharts:
- Solid `0.95 pt` `#111111` borders, pure `#FFFFFF` canvas, restrained pastel fills (`#E8F1FA`, `#FCECEB`, `#E9F5EE`, `#F3EEF8`, `#FEF7E0`).
- Zero rounded SaaS/UI cards, zero thick colored header bars, zero drop shadows.
- Export at `300 DPI` as **RGB PNG (zero alpha channel)**.

## Ready-to-Run Sample Scripts (Copy & Adapt — Never Improvise Routing)

Two self-contained, verified templates ship inside this skill's `samples/` directory:
1. **`samples/sample_bfd_dual_stream.py`** — Classic Chemical-Engineering **Dual-Stream Vertical BFD** (two parallel top-to-bottom preparation streams converging via a shared horizontal collector bus into a centered assembly block, decision diamond, and symmetric 4-way non-crossing outcome fan-out + 4-role legend).
2. **`samples/sample_pipeline_2x3_grid.py`** — Clean **2 × 3 Natural S-Flow (Boustrophedon) Pipeline Grid** (Row 1 reads **left → right** `1 → 2 → 3`, straight vertical drop `3 ↓ 4`, Row 2 reads **right → left** `4 → 5 → 6` — zero awkward long Z-bus return lines and zero diagonal cross-grid arrows!).

Always copy the matching script from `samples/`, swap your content, keep the routing geometry intact, and visually inspect the rendered PNG with `read_file`.

---

## Mandatory Arrow-Routing & Multi-Column Geometry Rules (Anti-Stupid-Arrow Guide)

1. **BAN #1 — Bottom-to-Top Cross-Column Jumps:**
   NEVER route an arrow from the bottom of Column 1 diagonally or awkwardly back up to the top of Column 2. When a process has two parallel preparation streams (e.g., scaffold fabrication + reagent/ink synthesis), run **both streams vertically top-to-bottom in parallel** and converge them via a **shared horizontal collector bus** (`y_merge`) dropping straight down into the centered downstream block. See `samples/sample_bfd_dual_stream.py`.
2. **BAN #2 — Reverse Z-Wrap & Diagonal Snake Arrows in Grid Pipelines:**
   When wrapping a horizontal multi-step pipeline across 2 rows, use **natural S-flow (boustrophedon)**: Row 1 reads **left → right** (`1 → 2 → 3`), Step 3 drops **straight down** to Step 4 (`3 ↓ 4`), and Row 2 reads **right → left** (`4 → 5 → 6`). NEVER draw long reverse Z-connectors shooting across the whole figure, and NEVER slash diagonal lines across boxes. See `samples/sample_pipeline_2x3_grid.py`.
3. **BAN #3 — Asymmetric or Crossing Fan-Out from Decision Diamonds:**
   Route 3–4 outcomes from a decision diamond using symmetric, non-crossing orthogonal lanes:
   - Outer outcomes exit the diamond's **left and right vertices** horizontally, then drop straight down to the outer target ovals.
   - Inner outcomes exit the diamond's **lower angled flanks** down to a dedicated horizontal bus (`y_bus`), run outward without crossing, and drop straight down to the inner target ovals.
4. **BAN #4 — Unreadable Micro-Fonts on Print:**
   Always calculate the effective printed font size before finalizing a diagram:
   `effective_pt = matplotlib_pt * (pdf_target_width_in / fig_width_in)`
   Target **`effective_pt >= 6.5 pt`** for all body/condition labels (for example: `7.0 in` spanning 2-col figure, `3.3 in` single-col figure, `6.5 in` A4 1-col figure). Prefer concise text wrapping inside larger font sizes over shrinking text to fit.

---

## Copy-Paste-Ready Primitives

```python
import os
import matplotlib.pyplot as plt
from matplotlib.patches import Ellipse, FancyArrowPatch, Polygon, Rectangle
from PIL import Image

LINE = "#111111"
LW = 0.95
FILL_BLUE = "#E8F1FA"    # Primary unit operations
FILL_RED = "#FCECEB"     # Thermal / hazard / removal / positive triage
FILL_GREEN = "#E9F5EE"   # Starting / final clean materials / negative outcome
FILL_VIOLET = "#F3EEF8"  # QC checks / analytical intermediates / invalid warning
FILL_AMBER = "#FEF7E0"   # Suspect / conservative triage


def _label(ax, cx, cy, text, fontsize=9.2, weight="normal", linespacing=1.18):
    ax.text(cx, cy, text, ha="center", va="center", fontsize=fontsize,
            fontweight=weight, color=LINE, linespacing=linespacing, zorder=4)


def draw_oval(ax, cx, cy, w, h, text, fc=FILL_GREEN, fontsize=9.0, weight="bold"):
    """Starting material or final product terminator."""
    ax.add_patch(Ellipse((cx, cy), w, h, facecolor=fc, edgecolor=LINE, linewidth=LW, zorder=3))
    _label(ax, cx, cy, text, fontsize=fontsize, weight=weight)


def draw_rect(ax, cx, cy, w, h, text, fc=FILL_BLUE, fontsize=9.0, weight="normal"):
    """Sharp rectangular unit-operation block."""
    ax.add_patch(Rectangle((cx - w / 2, cy - h / 2), w, h,
                           facecolor=fc, edgecolor=LINE, linewidth=LW, zorder=3))
    _label(ax, cx, cy, text, fontsize=fontsize, weight=weight)


def draw_parallelogram(ax, cx, cy, w, h, text, fc=FILL_VIOLET, skew=0.30, fontsize=8.8, weight="normal"):
    """Intermediate state or quality-control sample."""
    pts = [(cx - w / 2 + skew, cy + h / 2), (cx + w / 2 + skew, cy + h / 2),
           (cx + w / 2 - skew, cy - h / 2), (cx - w / 2 - skew, cy - h / 2)]
    ax.add_patch(Polygon(pts, closed=True, facecolor=fc, edgecolor=LINE, linewidth=LW, zorder=3))
    _label(ax, cx, cy, text, fontsize=fontsize, weight=weight)


def draw_diamond(ax, cx, cy, w, h, text, fc="#FFFFFF", fontsize=8.8, weight="bold"):
    """Decision or branch-point block."""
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


def draw_left_feed(ax, x_target, y, text, length=0.75, fontsize=8.2):
    """Reagent or solvent feed arrow entering from the left."""
    x0 = x_target - length
    draw_ortho_arrow(ax, [(x0, y), (x_target, y)])
    ax.text(x0 - 0.12, y, text, ha="right", va="center", fontsize=fontsize,
            color=LINE, linespacing=1.16)


def draw_right_cond(ax, x_box_right, y, text, offset=0.18, fontsize=8.2):
    """Process conditions (T, t, pH, pressure) annotated outside the right edge."""
    ax.text(x_box_right + offset, y, text, ha="left", va="center",
            fontsize=fontsize, color="#222222", linespacing=1.16)


def draw_recycle_loop(ax, x_start, y_bot, y_top, x_outer, text, x_end=None, fontsize=8.0):
    """Orthogonal return arrow for washing, extraction, or recirculation loops."""
    xe = x_start if x_end is None else x_end
    draw_ortho_arrow(ax, [(x_start, y_bot), (x_outer, y_bot), (x_outer, y_top), (xe, y_top)], ls="--")
    side = "right" if x_outer < x_start else "left"
    dx = -0.10 if x_outer < x_start else 0.10
    ax.text(x_outer + dx, (y_bot + y_top) / 2, text, ha=side, va="center",
            fontsize=fontsize, color=LINE, linespacing=1.16)


def save_rgb_png(fig, out_path, dpi=300):
    """Export 300 DPI RGB PNG with pure white background and zero alpha channel."""
    tmp = str(out_path) + ".tmp.png"
    fig.savefig(tmp, dpi=dpi, facecolor="#FFFFFF", bbox_inches="tight", pad_inches=0.14)
    plt.close(fig)
    Image.open(tmp).convert("RGB").save(out_path, format="PNG", dpi=(dpi, dpi))
    os.remove(tmp)
```
