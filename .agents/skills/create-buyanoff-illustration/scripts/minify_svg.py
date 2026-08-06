#!/usr/bin/env python3
"""Apply conservative whitespace cleanup to a self-contained SVG."""

from __future__ import annotations

import argparse
import re
from pathlib import Path


def minify(svg: str) -> str:
    svg = re.sub(r"<!--.*?-->", "", svg, flags=re.DOTALL)
    svg = re.sub(r"^\s*<\?xml[^>]*>\s*", "", svg)
    svg = re.sub(r">\s+<", "><", svg)
    svg = re.sub(r"[ \t]{2,}", " ", svg)
    svg = re.sub(r"\s+/>", "/>", svg)
    return svg.strip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    destination = parser.add_mutually_exclusive_group(required=True)
    destination.add_argument("--output", type=Path)
    destination.add_argument("--in-place", action="store_true")
    args = parser.parse_args()

    source = args.input.read_text(encoding="utf-8")
    output = args.input if args.in_place else args.output
    assert output is not None
    output.write_text(minify(source), encoding="utf-8")
    print(f"Minified {args.input} -> {output} ({output.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
