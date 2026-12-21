# Classic Chemical-Engineering Vertical BFD (Matplotlib Pattern)

Copy-paste-ready Matplotlib primitives for vertical Block Flow Diagrams (BFDs):
- Solid `0.95 pt` `#111111` borders, pure `#FFFFFF` canvas, restrained pastel fills (`#E8F1FA`, `#FCECEB`, `#E9F5EE`, `#F3EEF8`).
- Zero rounded SaaS/UI cards, zero thick header bars, zero drop shadows.
- Export at `300 DPI` as RGB PNG (no alpha channel).

```python
import matplotlib.pyplot as plt
from matplotlib.patches import Ellipse, Polygon, Rectangle
from PIL import Image

LINE = "#111111"
LW = 0.95
FILL_BLUE = "#E8F1FA"    # Primary unit operations
FILL_RED = "#FCECEB"     # Thermal / hazard / removal steps
FILL_GREEN = "#E9F5EE"   # Starting / final materials
FILL_VIOLET = "#F3EEF8"  # QC checks / analytical intermediates


def _label(ax, cx, cy, text, fontsize=7.6, weight="normal"):
    ax.text(cx, cy, text, ha="center", va="center", fontsize=fontsize,
            fontweight=weight, color=LINE, linespacing=1.22, zorder=4)


def draw_oval(ax, cx, cy, w, h, text, fc=FILL_GREEN, fontsize=7.6):
    """Starting material or final product terminator."""
    ax.add_patch(Ellipse((cx, cy), w, h, facecolor=fc, edgecolor=LINE, linewidth=LW, zorder=3))
    _label(ax, cx, cy, text, fontsize=fontsize, weight="bold")


def draw_rect(ax, cx, cy, w, h, text, fc=FILL_BLUE, fontsize=7.5):
    """Sharp rectangular unit-operation block."""
    ax.add_patch(Rectangle((cx - w / 2, cy - h / 2), w, h,
                           facecolor=fc, edgecolor=LINE, linewidth=LW, zorder=3))
    _label(ax, cx, cy, text, fontsize=fontsize)


def draw_parallelogram(ax, cx, cy, w, h, text, fc=FILL_VIOLET, skew=0.32, fontsize=7.3):
    """Intermediate state or quality-control sample."""
    pts = [(cx - w / 2 + skew, cy + h / 2), (cx + w / 2 + skew, cy + h / 2),
           (cx + w / 2 - skew, cy - h / 2), (cx - w / 2 - skew, cy - h / 2)]
    ax.add_patch(Polygon(pts, closed=True, facecolor=fc, edgecolor=LINE, linewidth=LW, zorder=3))
    _label(ax, cx, cy, text, fontsize=fontsize)


def draw_diamond(ax, cx, cy, w, h, text, fc="#FFFFFF", fontsize=7.1):
    """Decision or branch-point block."""
    pts = [(cx, cy + h / 2), (cx + w / 2, cy), (cx, cy - h / 2), (cx - w / 2, cy)]
    ax.add_patch(Polygon(pts, closed=True, facecolor=fc, edgecolor=LINE, linewidth=LW, zorder=3))
    _label(ax, cx, cy, text, fontsize=fontsize)


def draw_ortho_arrow(ax, points, ls="-", lw=LW):
    """Orthogonal 90-degree connector with arrowhead on the final segment."""
    xs, ys = zip(*points[:-1])
    if len(points) > 2:
        ax.plot(xs, ys, color=LINE, linestyle=ls, linewidth=lw, zorder=2)
    x0, y0 = points[-2]
    x1, y1 = points[-1]
    ax.annotate("", xy=(x1, y1), xytext=(x0, y0), zorder=2,
                arrowprops=dict(arrowstyle="-|>", color=LINE, lw=lw, ls=ls,
                                shrinkA=0, shrinkB=0, mutation_scale=9.5))


def draw_left_feed(ax, x_target, y, text, length=1.35, fontsize=6.9):
    """Reagent or solvent feed arrow entering from the left."""
    x0 = x_target - length
    draw_ortho_arrow(ax, [(x0, y), (x_target, y)])
    ax.text(x0 - 0.10, y, text, ha="right", va="center", fontsize=fontsize, color=LINE)


def draw_right_cond(ax, x_box_right, y, text, offset=0.22, fontsize=6.8):
    """Process conditions (T, t, pH, pressure) annotated outside the right edge."""
    ax.text(x_box_right + offset, y, text, ha="left", va="center",
            fontsize=fontsize, color="#222222", linespacing=1.20)


def draw_recycle_loop(ax, x_start, y_bot, y_top, x_outer, text, x_end=None, fontsize=6.7):
    """Orthogonal return arrow for washing, extraction, or recirculation loops."""
    xe = x_start if x_end is None else x_end
    draw_ortho_arrow(ax, [(x_start, y_bot), (x_outer, y_bot), (x_outer, y_top), (xe, y_top)], ls="--")
    side = "right" if x_outer < x_start else "left"
    dx = -0.10 if x_outer < x_start else 0.10
    ax.text(x_outer + dx, (y_bot + y_top) / 2, text, ha=side, va="center",
            fontsize=fontsize, color=LINE, linespacing=1.18)


def save_rgb_png(fig, out_path, dpi=300):
    """Export 300 DPI RGB PNG with pure white background and zero alpha channel."""
    tmp = str(out_path) + ".tmp.png"
    fig.savefig(tmp, dpi=dpi, facecolor="#FFFFFF", bbox_inches="tight", pad_inches=0.14)
    plt.close(fig)
    Image.open(tmp).convert("RGB").save(out_path, format="PNG", dpi=(dpi, dpi))
    import os; os.remove(tmp)
```
