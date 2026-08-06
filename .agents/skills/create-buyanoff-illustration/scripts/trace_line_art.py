#!/usr/bin/env python3
"""Trace dark line art into a fitted Buyanoff SVG without reinterpreting its contours."""

from __future__ import annotations

import argparse
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

try:
    from PIL import Image, ImageOps
except ImportError as exc:
    raise SystemExit("Pillow is required: python3 -m pip install Pillow") from exc

try:
    import vtracer
except ImportError as exc:
    raise SystemExit("vtracer is required: python3 -m pip install vtracer") from exc


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--width", type=int, default=1080)
    parser.add_argument("--height", type=int, default=540)
    parser.add_argument("--threshold", type=int, default=205)
    parser.add_argument("--resized-threshold", type=int, default=170)
    parser.add_argument("--filter-speckle", type=int, default=2)
    parser.add_argument("--length-threshold", type=float, default=8)
    parser.add_argument("--path-precision", type=int, default=0)
    parser.add_argument("--color", default="#202124")
    parser.add_argument("--background", default="#F2F8FB")
    args = parser.parse_args()

    if not args.input.is_file():
        raise SystemExit(f"input not found: {args.input}")
    if (args.width, args.height) not in {(1080, 540), (1080, 1080)}:
        raise SystemExit("canvas must be 1080×540 or 1080×1080")

    image = Image.open(args.input).convert("RGB")
    grayscale = ImageOps.grayscale(image)
    binary = grayscale.point(lambda value: 0 if value < args.threshold else 255)
    scale = min(args.width / image.width, args.height / image.height)
    scaled_size = (round(image.width * scale), round(image.height * scale))
    resized = binary.resize(scaled_size, Image.Resampling.LANCZOS)
    resized = resized.point(lambda value: 0 if value < args.resized_threshold else 255)
    canvas = Image.new("L", (args.width, args.height), 255)
    offset = ((args.width - scaled_size[0]) // 2, (args.height - scaled_size[1]) // 2)
    canvas.paste(resized, offset)

    with tempfile.TemporaryDirectory(prefix="buyanoff-trace-") as temp_dir:
        mask_path = Path(temp_dir) / "mask.png"
        raw_svg_path = Path(temp_dir) / "raw.svg"
        canvas.save(mask_path)
        vtracer.convert_image_to_svg_py(
            str(mask_path),
            str(raw_svg_path),
            colormode="binary",
            hierarchical="stacked",
            mode="spline",
            filter_speckle=args.filter_speckle,
            corner_threshold=60,
            length_threshold=args.length_threshold,
            max_iterations=10,
            splice_threshold=45,
            path_precision=args.path_precision,
        )
        raw_root = ET.parse(raw_svg_path).getroot()

    paths: list[str] = []
    for element in raw_root.iter():
        if local_name(element.tag) != "path":
            continue
        attributes = [f'd="{element.get("d", "")}"', f'fill="{args.color}"']
        if element.get("transform"):
            attributes.append(f'transform="{element.get("transform")}"')
        paths.append(f'<path {" ".join(attributes)}/>')

    svg = (
        f'<svg width="{args.width}" height="{args.height}" '
        f'viewBox="0 0 {args.width} {args.height}" fill="none" '
        'xmlns="http://www.w3.org/2000/svg">'
        f'<rect width="{args.width}" height="{args.height}" fill="{args.background}"/>'
        f'{"".join(paths)}</svg>\n'
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(svg, encoding="utf-8")
    print(
        f"Traced {args.input} -> {args.output} "
        f"({args.output.stat().st_size} bytes, {len(paths)} paths, scale {scale:.4f})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
