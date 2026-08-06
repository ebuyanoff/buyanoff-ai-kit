#!/usr/bin/env python3
"""Validate the portable and visual constraints of a Buyanoff SVG."""

from __future__ import annotations

import argparse
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


ALLOWED_TAGS = {
    "svg", "g", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon",
    "defs", "use",
}
DISALLOWED_TAGS = {
    "text", "image", "foreignObject", "script", "style", "filter", "mask",
    "pattern", "linearGradient", "radialGradient", "symbol",
}
PALETTE = {
    "#F2F8FB", "#EEF3F8", "#EAF7FA", "#F1EFF8", "#EDF2FC", "#F8F0F5", "#EEF7F6",
    "#202124", "#438DCC", "#CFE2F5", "#F26F57", "#F5A08B",
    "#175EA8", "#0F4F91", "#4D8FD4", "#E96578", "#F3A5AE",
    "#00417D", "#274288", "#001375", "#000000", "#FFFFFF",
    "#ABABAB", "#E0B8B8", "#FF0000", "#4098FF", "#00FF85", "#D97997",
    "#E6A23C", "#2EAE8B", "BLACK", "WHITE", "NONE",
}
BACKGROUNDS = {"#F2F8FB", "#EEF3F8", "#EAF7FA", "#F1EFF8", "#EDF2FC", "#F8F0F5", "#EEF7F6"}
ALLOWED_STROKE_WIDTHS = {2.0, 3.0, 4.0}
ALLOWED_SIZES = {(1080.0, 540.0), (1080.0, 1080.0)}


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def number(value: str | None) -> float | None:
    if value is None:
        return None
    match = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*(?:px)?\s*", value)
    return float(match.group(1)) if match else None


def normalize_color(value: str) -> str:
    value = value.strip()
    return value.upper() if value.startswith("#") else value.upper()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("svg", type=Path)
    parser.add_argument("--allow-color", action="append", default=[], help="Permit an extra #RRGGBB color")
    parser.add_argument("--trace", action="store_true", help="Allow exact traced contours up to the 20 KB hard limit")
    parser.add_argument(
        "--category-colors",
        action="store_true",
        help="Allow up to eight foreground colors in a compact 2–6 item classification",
    )
    args = parser.parse_args()

    errors: list[str] = []
    warnings: list[str] = []
    path = args.svg
    if path.suffix.lower() != ".svg":
        errors.append("file extension must be .svg")
    if not path.is_file():
        print(f"ERROR: file not found: {path}", file=sys.stderr)
        return 2

    size = path.stat().st_size
    source = path.read_text(encoding="utf-8")
    uses_local_glyphs = "<defs" in source and "<use" in source
    if size > 20 * 1024:
        errors.append(f"file is {size} bytes; hard limit is 20480 bytes")
    elif args.trace:
        pass
    elif uses_local_glyphs and size > 18 * 1024:
        warnings.append(f"file is {size} bytes; target for curved labels is at most 18432 bytes")
    elif not uses_local_glyphs and size > 12 * 1024:
        warnings.append(f"file is {size} bytes; target is at most 12288 bytes")

    if "<!DOCTYPE" in source.upper():
        errors.append("DOCTYPE is not allowed")
    if "calcopedia" in source.lower():
        errors.append("Calcopedia signature or label is not allowed")
    external_probe = source.replace("http://www.w3.org/2000/svg", "").replace(
        "http://www.w3.org/1999/xlink", ""
    )
    if re.search(r"(?:data:|javascript:|https?://)", external_probe, re.IGNORECASE):
        errors.append("embedded data or external URLs are not allowed")

    try:
        root = ET.fromstring(source)
    except ET.ParseError as exc:
        print(f"ERROR: invalid XML: {exc}", file=sys.stderr)
        return 2

    if local_name(root.tag) != "svg":
        errors.append("root element must be svg")
    if root.get("fill") != "none":
        errors.append('root element must set fill="none"')
    canvas_width = number(root.get("width"))
    canvas_height = number(root.get("height"))
    if (canvas_width, canvas_height) not in ALLOWED_SIZES:
        errors.append('root size must be 1080×540 or 1080×1080')
    view_box = [number(part) for part in re.split(r"[ ,]+", root.get("viewBox", "").strip()) if part]
    expected_view_box = [0.0, 0.0, canvas_width, canvas_height]
    if view_box != expected_view_box:
        errors.append("viewBox must match the selected 1080×540 or 1080×1080 canvas")

    children = list(root)
    if not children:
        errors.append("SVG has no visible content")
    else:
        background = children[0]
        valid_background = (
            local_name(background.tag) == "rect"
            and number(background.get("x", "0")) == 0
            and number(background.get("y", "0")) == 0
            and number(background.get("width")) == canvas_width
            and number(background.get("height")) == canvas_height
            and number(background.get("rx", "0")) == 0
            and number(background.get("ry", "0")) == 0
            and normalize_color(background.get("fill", "")) in BACKGROUNDS
        )
        if not valid_background:
            errors.append("first child must cover the canvas, use square corners, and use an approved light background")

    palette = PALETTE | {normalize_color(color) for color in args.allow_color}
    used_colors: set[str] = set()
    definition_elements = {
        child
        for element in root.iter()
        if local_name(element.tag) == "defs"
        for child in element.iter()
    }
    visible_elements = 0
    for element in root.iter():
        tag = local_name(element.tag)
        if tag in DISALLOWED_TAGS:
            errors.append(f"disallowed element: {tag}")
        elif tag not in ALLOWED_TAGS:
            errors.append(f"unsupported element: {tag}")

        for attribute, value in element.attrib.items():
            attr = local_name(attribute)
            if attr in {"style", "class", "font-family", "font-size"}:
                errors.append(f"disallowed attribute on {tag}: {attr}")
            if attr == "id" and tag != "path":
                errors.append(f"id is allowed only on reusable path definitions, not {tag}")
            if attr == "href" and (tag != "use" or not value.startswith("#")):
                errors.append("use may reference only a local #path")
            if "url(" in value.lower():
                errors.append(f"URL reference is not allowed on {tag}")

        if tag not in {"svg", "use"} and element not in definition_elements:
            visible_elements += 1
        for attribute in ("fill", "stroke"):
            value = element.get(attribute)
            if value:
                color = normalize_color(value)
                used_colors.add(color)
                if color not in palette:
                    errors.append(f"color {value} on {tag} is outside the brand palette")

        stroke_width = number(element.get("stroke-width"))
        if stroke_width is not None and stroke_width not in ALLOWED_STROKE_WIDTHS:
            errors.append(f"stroke-width {element.get('stroke-width')} on {tag} must be 2, 3, or 4")
        if tag in {"path", "line", "polyline"} and element.get("stroke") not in {None, "none"}:
            if element.get("stroke-linecap") != "round":
                warnings.append(f"{tag} stroke should use stroke-linecap=\"round\"")
        if tag == "path":
            d = element.get("d", "")
            if not d:
                errors.append("path is missing d")
            if element not in definition_elements:
                move = re.match(r"\s*[Mm]\s*(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)", d)
                signature_y = (canvas_height or 540) - 70
                if move and float(move.group(1)) >= 900 and float(move.group(2)) >= signature_y:
                    errors.append("path begins in the legacy bottom-right signature zone")

    non_background_colors = used_colors - BACKGROUNDS - {"NONE"}
    color_limit = 8 if args.category_colors else 5
    if len(non_background_colors) > color_limit:
        warnings.append(
            f"uses {len(non_background_colors)} foreground colors; target is at most {color_limit}"
        )
    if visible_elements - 1 > 45:
        warnings.append(f"uses {visible_elements - 1} foreground elements; target is 10–35")
    if visible_elements <= 1:
        errors.append("SVG contains only the background")

    for message in dict.fromkeys(warnings):
        print(f"WARNING: {message}")
    for message in dict.fromkeys(errors):
        print(f"ERROR: {message}", file=sys.stderr)
    if errors:
        print(f"FAIL: {len(dict.fromkeys(errors))} error(s), {len(dict.fromkeys(warnings))} warning(s)")
        return 1
    print(f"OK: {path} ({size} bytes, {visible_elements - 1} foreground elements)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
