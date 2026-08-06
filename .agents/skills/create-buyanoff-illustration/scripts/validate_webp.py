#!/usr/bin/env python3
"""Validate dimensions, background, opacity, and weight of a Buyanoff WebP."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from PIL import Image, ImageStat


BACKGROUNDS = {
    "#F2F8FB": (242, 248, 251),
    "#EEF3F8": (238, 243, 248),
    "#EAF7FA": (234, 247, 250),
    "#F1EFF8": (241, 239, 248),
    "#EDF2FC": (237, 242, 252),
    "#F8F0F5": (248, 240, 245),
    "#EEF7F6": (238, 247, 246),
}
ALLOWED_SIZES = {(1080, 540), (1080, 1080)}
TARGET_MIN = 50 * 1024
TARGET_MAX = 60 * 1024
HARD_MIN = 35 * 1024
HARD_MAX = 100 * 1024


def corner_color(image: Image.Image) -> tuple[int, int, int]:
    width, height = image.size
    boxes = (
        (0, 0, 16, 16),
        (width - 16, 0, width, 16),
        (0, height - 16, 16, height),
        (width - 16, height - 16, width, height),
    )
    samples = [ImageStat.Stat(image.crop(box)).mean[:3] for box in boxes]
    return tuple(round(sum(sample[channel] for sample in samples) / len(samples)) for channel in range(3))


def nearest_background(color: tuple[int, int, int]) -> tuple[str, int]:
    matches = []
    for name, expected in BACKGROUNDS.items():
        distance = max(abs(color[channel] - expected[channel]) for channel in range(3))
        matches.append((distance, name))
    distance, name = min(matches)
    return name, distance


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate a Buyanoff WebP illustration.")
    parser.add_argument("webp", type=Path)
    args = parser.parse_args()

    if not args.webp.is_file():
        print(f"ERROR: WebP not found: {args.webp}", file=sys.stderr)
        return 2

    errors: list[str] = []
    warnings: list[str] = []
    with Image.open(args.webp) as opened:
        if opened.format != "WEBP":
            errors.append("file must be a real WebP")
        if opened.size not in ALLOWED_SIZES:
            errors.append(f"canvas must be 1080×540 or 1080×1080, got {opened.size[0]}×{opened.size[1]}")
        if "A" in opened.getbands() or opened.mode in {"LA", "PA"}:
            errors.append("WebP must have an opaque background without alpha")
        image = opened.convert("RGB")

    observed = corner_color(image)
    background, distance = nearest_background(observed)
    if distance > 24:
        errors.append(
            f"corner background {observed} does not match the seven-color palette "
            f"(nearest {background}, delta {distance})"
        )

    size = args.webp.stat().st_size
    if size < HARD_MIN:
        errors.append(f"file is overcompressed: {size / 1024:.1f} KB; do not chase ~20 KB")
    elif size > HARD_MAX:
        errors.append(f"file is too heavy: {size / 1024:.1f} KB; keep it below 100 KB")
    elif not TARGET_MIN <= size <= TARGET_MAX:
        warnings.append(f"weight is {size / 1024:.1f} KB; target is 50–60 KB")

    for warning in warnings:
        print(f"WARNING: {warning}")
    for error in errors:
        print(f"ERROR: {error}", file=sys.stderr)
    if errors:
        return 1

    print(
        f"OK: {args.webp} — {image.size[0]}×{image.size[1]}, "
        f"{size / 1024:.1f} KB, background {background}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
