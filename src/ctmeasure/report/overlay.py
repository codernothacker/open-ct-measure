"""Pictures for a person to check that the outlines are where they should be."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import to_rgba
from matplotlib.lines import Line2D

COLOURS = {"muscle": "#e4572e", "sat": "#f3c623", "vat": "#2e9cca", "liver": "#e4572e",
           "spleen": "#2e9cca", "lesion": "#e4572e"}  # fmt: skip
NAMES = {"sat": "subcutaneous fat", "vat": "visceral fat"}


def _draw(ax, image, masks: dict, row_mm: float, col_mm: float, window=(400, 40)) -> None:
    width, level = window
    ax.imshow(image, cmap="gray", vmin=level - width / 2, vmax=level + width / 2,
              aspect=row_mm / col_mm)  # fmt: skip
    for name, mask in masks.items():
        if mask.any():
            ax.contour(mask, [0.5], colors=COLOURS[name], linewidths=1)
    ax.axis("off")


def _save(fig, masks: dict, path: Path) -> None:
    lines = [Line2D([], [], color=COLOURS[n], lw=3, label=NAMES.get(n, n)) for n in masks]
    fig.legend(handles=lines, loc="lower center", ncols=len(lines), frameon=False)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    fig.savefig(path, dpi=130)
    plt.close(fig)


def tissues(image, masks: dict, pixel_mm, path: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(8, 4.2))
    _draw(axes[0], image, {}, *pixel_mm)
    _draw(axes[1], image, {}, *pixel_mm)
    # Filled, because the outlines of neighbouring tissues would hide each other.
    for name, mask in masks.items():
        fill = np.zeros((*mask.shape, 4))
        fill[mask] = to_rgba(COLOURS[name], 0.55)
        axes[1].imshow(fill, aspect=pixel_mm[0] / pixel_mm[1])
    _save(fig, masks, path)


def organs(hu, masks: dict, voxel_mm, path: Path) -> None:
    """The slice and the frontal cut with the most liver, or spleen if there is no liver."""
    main = next(m for m in masks.values() if m.any())
    z, y = int(main.sum((1, 2)).argmax()), int(main.sum((0, 2)).argmax())
    fig, axes = plt.subplots(1, 2, figsize=(8, 4.2))
    _draw(axes[0], hu[z], {n: m[z] for n, m in masks.items()}, *voxel_mm[1:])
    flipped = {n: m[::-1, y] for n, m in masks.items()}  # head up
    _draw(axes[1], hu[::-1, y], flipped, voxel_mm[0], voxel_mm[2])
    _save(fig, masks, path)


def lesion(hu, mask, box, spacing_mm, window, axis_mm, path: Path) -> None:
    """``axis_mm`` holds the two ends of the long axis as (x, y) in mm from the first pixel."""
    x0, y0, x1, y1 = box
    fig, ax = plt.subplots(figsize=(4.4, 4.6))
    _draw(ax, hu, {"lesion": mask}, *spacing_mm, window)
    ax.plot([x0, x1, x1, x0, x0], [y0, y0, y1, y1, y0], color="white", ls=":", lw=1)
    ends = np.array(axis_mm) / [spacing_mm[1], spacing_mm[0]]
    ax.plot(*ends.T, color="#f3c623", lw=1.2)
    centre, half = np.array([x0 + x1, y0 + y1]) / 2, max(x1 - x0, y1 - y0)
    ax.set_xlim(centre[0] - half, centre[0] + half)
    ax.set_ylim(centre[1] + half, centre[1] - half)
    _save(fig, {"lesion": mask}, path)
