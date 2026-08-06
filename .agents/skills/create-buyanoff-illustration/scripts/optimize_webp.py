#!/usr/bin/env python3
"""Encode a Buyanoff raster illustration as a quality-controlled WebP."""

from __future__ import annotations

import argparse
import io
from pathlib import Path
import sys

from PIL import Image


TARGET_MIN_KB = 50
TARGET_MAX_KB = 60
TARGET_KB = 55
HARD_MIN_KB = 35
DEFAULT_MIN_QUALITY = 60


def encode(image: Image.Image, quality: int) -> bytes:
    buffer = io.BytesIO()
    image.save(
        buffer,
        format="WEBP",
        quality=quality,
        method=6,
        exact=True,
    )
    return buffer.getvalue()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Encode WebP near 50–60 KB without chasing destructive minimum weight."
    )
    parser.add_argument("source", type=Path, help="Source PNG, WebP, JPEG, or other Pillow image")
    parser.add_argument("output", type=Path, help="Output .webp file")
    parser.add_argument(
        "--min-quality",
        type=int,
        default=DEFAULT_MIN_QUALITY,
        help=f"Lowest WebP quality to try (default: {DEFAULT_MIN_QUALITY})",
    )
    args = parser.parse_args()

    if not args.source.is_file():
        print(f"ERROR: source not found: {args.source}", file=sys.stderr)
        return 2
    if args.output.suffix.lower() != ".webp":
        print("ERROR: output filename must end with .webp", file=sys.stderr)
        return 2
    if not 1 <= args.min_quality <= 100:
        print("ERROR: --min-quality must be between 1 and 100", file=sys.stderr)
        return 2

    with Image.open(args.source) as opened:
        image = opened.convert("RGB")

    candidates: list[tuple[int, int, bytes]] = []
    for quality in range(args.min_quality, 101):
        data = encode(image, quality)
        candidates.append((quality, len(data), data))

    target_min = TARGET_MIN_KB * 1024
    target_max = TARGET_MAX_KB * 1024
    hard_min = HARD_MIN_KB * 1024
    target = TARGET_KB * 1024

    in_target = [candidate for candidate in candidates if target_min <= candidate[1] <= target_max]
    if in_target:
        chosen = max(in_target, key=lambda item: item[0])
    else:
        safe = [candidate for candidate in candidates if candidate[1] >= hard_min]
        if safe:
            chosen = min(safe, key=lambda item: (abs(item[1] - target), -item[0]))
        else:
            # A very simple flat image can stay small even at maximum quality.
            # Never lower quality just to hit a nominal byte count.
            chosen = max(candidates, key=lambda item: item[0])

    quality, size, data = chosen
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(data)

    size_kb = size / 1024
    if size < hard_min:
        status = "WARNING: below 35 KB even at the best available quality; inspect at 100%"
    elif target_min <= size <= target_max:
        status = "OK: inside the 50–60 KB target"
    elif size > 100 * 1024:
        status = "WARNING: above 100 KB; simplify or inspect before publishing"
    else:
        status = "WARNING: outside the target but inside the quality guardrails"

    print(f"{args.output}: {size_kb:.1f} KB, quality={quality}, {status}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
