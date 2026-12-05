"""Draws docs/images/new_pipeline.png: the planned pipeline (allowed, blocked, find more sources).
Run: python docs/images/make_new_pipeline.py"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

OUT = Path(__file__).parent / "new_pipeline.png"
INK, GREY = "#1A1A1A", "#555555"
GREEN, GREEN_FILL = "#2E7D32", "#EAF4EA"
RED, RED_FILL = "#B03A2E", "#FBEDEB"
BLUE, BLUE_FILL = "#1F5FAD", "#EAF1FB"
W, H = 15.0, 15.4


def box(ax, x, y, w, h, title, sub="", edge=INK, fill="white", size=12.5):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.14", fc=fill, ec=edge, lw=1.8))
    if sub:
        ax.text(x + w / 2, y + h - 0.27, title, ha="center", va="center", fontsize=size, fontweight="bold", color=INK)
        ax.text(x + w / 2, y + (h - 0.42) / 2, sub, ha="center", va="center", fontsize=size - 2.5, color=GREY,
                linespacing=1.4)
    else:
        ax.text(x + w / 2, y + h / 2, title, ha="center", va="center", fontsize=size, fontweight="bold", color=INK,
                linespacing=1.4)


def arrow(ax, x1, y1, x2, y2, color=INK, dashed=False):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=18, lw=1.8, color=color,
                                 linestyle="--" if dashed else "-"))


def column(ax, x, w, steps, edge, fill, top, gap=0.34):
    """Boxes stacked downwards; returns the bottom of the last one."""
    y = top
    for i, (title, sub, h) in enumerate(steps):
        y -= h
        box(ax, x, y, w, h, title, sub, edge, fill)
        if i < len(steps) - 1:
            arrow(ax, x + w / 2, y - 0.02, x + w / 2, y - gap + 0.02, edge)
            y -= gap
    return y


fig, ax = plt.subplots(figsize=(W, H))
ax.set_xlim(0, W); ax.set_ylim(0, H); ax.axis("off")
ax.text(W / 2, H - 0.35, "Our new pipeline", ha="center", fontsize=22, fontweight="bold", color=INK)

box(ax, 1.9, 13.3, 7.4, 1.05, "For each company: does its own website\nallow us to read it?", size=14)
ax.text(2.95, 12.9, "YES", fontsize=14, fontweight="bold", color=GREEN, ha="left", va="center")
ax.text(8.95, 12.9, "NO", fontsize=14, fontweight="bold", color=RED, ha="left", va="center")
arrow(ax, 2.55, 13.27, 2.55, 12.47, GREEN)
arrow(ax, 8.55, 13.27, 8.55, 12.47, RED)

# ---- A: allowed ----
ax.text(2.55, 12.22, "A. Allowed website", ha="center", fontsize=15, fontweight="bold", color=GREEN)
a_end = column(ax, 0.3, 4.5, [
    ("Read its website", "its news pages only,\nslowly and politely", 1.15),
    ("Take the facts", "company, date, technology,\nshort fact, link", 1.15),
    ("Clean", "remove repeats,\nmerge company names", 1.15),
    ("Filter", "compressor, North America,\ntrusted, recent", 1.15),
    ("Done", "no searching needed,\nno credits used", 1.15),
], GREEN, GREEN_FILL, 11.95)

# ---- B: blocked ----
ax.text(8.55, 12.22, "B. Blocked website (ABC)", ha="center", fontsize=15, fontweight="bold", color=RED)
b_end = column(ax, 5.5, 6.1, [
    ("Never open ABC's website", "no tricks, no archive copies", 0.9),
    ("Search for ABC", "search service gives headlines and links\n(+ official government filings, free)", 1.15),
    ("Search each top headline", "who else is telling the same story?\n(up to 5 headlines)", 1.15),
    ("Does that website allow us?", "YES: read it\nNO: keep headline and link only", 1.15),
    ("Same steps as A", "take the facts, clean, filter;\ncopies of one article count once", 1.15),
    ("Show where it came from", "\"ABC blocked us: ABC link (not opened)\nGathered from: site 1 link, site 2 link\"", 1.15),
    ("A person checks", "Correct or Wrong (top 5 stories)", 0.9),
], RED, RED_FILL, 11.95)

# ---- C: find more sources ----
ax.text(13.45, 12.22, "C. Find more sources", ha="center", fontsize=15, fontweight="bold", color=BLUE)
column(ax, 12.1, 2.7, [
    ("You click", "\"Find more\nsources\"", 1.15),
    ("Search", "websites not in\nour list", 1.15),
    ("Check access", "may we read\neach one?", 1.15),
    ("Show 2 or 3", "only the valid\nones", 1.15),
    ("You click Add", "it joins the\nnext run", 1.15),
], BLUE, BLUE_FILL, 11.95)
ax.annotate("", xy=(9.35, 13.85), xytext=(13.45, 12.5),
            arrowprops=dict(arrowstyle="-|>", color=BLUE, lw=1.8, ls="--", connectionstyle="angle,angleA=90,angleB=0,rad=8"))
ax.text(12.0, 14.05, "added websites join here", fontsize=10.5, color=BLUE, ha="center")

# ---- results ----
y = min(a_end, b_end) - 1.55
box(ax, 0.3, y, 11.3, 1.1, "Results on our website", "Facts  |  Companies  |  Sources  |  Report", INK, "#F2F2F2", 15)
arrow(ax, 2.55, a_end - 0.03, 2.55, y + 1.12, GREEN)
arrow(ax, 8.55, b_end - 0.03, 8.55, y + 1.12, RED)
ax.text(0.3, y - 0.45, "Search credits are used only in B and C, and only when a new search is made. Reading pages is free.",
        fontsize=11.5, color=GREY)
ax.set_ylim(y - 0.8, H)
fig.set_size_inches(W, H - (y - 0.8))
fig.savefig(OUT, dpi=140, bbox_inches="tight", facecolor="white")
print("wrote", OUT)
