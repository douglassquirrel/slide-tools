"""Knowing an image by its first bytes, and reading its size: PNG, JPEG, TIFF and SVG."""

import re
import struct
import xml.etree.ElementTree as ET

# CSS pixels per unit, for an SVG's width and height.
UNITS = {"": 1.0, "px": 1.0, "in": 96.0, "cm": 96 / 2.54, "mm": 96 / 25.4, "pt": 96 / 72, "pc": 16.0}
LENGTH = re.compile(r"\s*([0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?)\s*([a-z]*)\s*$")
EXTENSIONS = {"png": "png", "jpeg": "jpeg", "tiff": "tiff", "svg": "svg"}
CONTENT_TYPES = {
    "png": "image/png",
    "jpeg": "image/jpeg",
    "tiff": "image/tiff",
    "svg": "image/svg+xml",
}


def image_kind(data):
    """"png", "jpeg", "tiff" or "svg", from the first bytes of `data`; None for anything else."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if data[:4] in (b"II*\x00", b"MM\x00*"):
        return "tiff"
    if _svg_root(data) is not None:
        return "svg"
    return None


def image_size(data):
    """(width, height): pixels for a raster image, CSS pixels (floats) for an SVG; None if
    the size cannot be read."""
    kind = image_kind(data)
    try:
        if kind == "png":
            return struct.unpack(">II", data[16:24]) if data[12:16] == b"IHDR" else None
        if kind == "jpeg":
            return _jpeg_size(data)
        if kind == "tiff":
            return _tiff_size(data)
    except struct.error:
        return None
    if kind == "svg":
        return _svg_size(_svg_root(data))
    return None


def _jpeg_size(data):
    at = 2
    while at + 4 <= len(data):
        if data[at] != 0xFF:
            return None
        marker = data[at + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            at += 2
            continue
        (length,) = struct.unpack(">H", data[at + 2 : at + 4])
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack(">HH", data[at + 5 : at + 9])
            return (width, height)
        at += 2 + length
    return None


def _tiff_size(data):
    order = "<" if data[:2] == b"II" else ">"
    (offset,) = struct.unpack(order + "I", data[4:8])
    (count,) = struct.unpack(order + "H", data[offset : offset + 2])
    found = {}
    for index in range(count):
        entry = data[offset + 2 + 12 * index : offset + 14 + 12 * index]
        tag, kind, _ = struct.unpack(order + "HHI", entry[:8])
        if tag in (256, 257):
            found[tag] = struct.unpack(order + ("H" if kind == 3 else "I"), entry[8 : 10 if kind == 3 else 12])[0]
    return (found[256], found[257]) if len(found) == 2 else None


def _svg_root(data):
    head = data[:4096].lstrip(b"\xef\xbb\xbf").lstrip()
    if not head.startswith((b"<?xml", b"<!--", b"<svg")):
        return None
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return None
    return root if root.tag in ("svg", "{http://www.w3.org/2000/svg}svg") else None


def _svg_size(root):
    if root is None:
        return None
    width, height = (_length(root.get(name)) for name in ("width", "height"))
    if width and height:
        return (width, height)
    box = re.split(r"[\s,]+", (root.get("viewBox") or "").strip())
    try:
        _, _, box_width, box_height = (float(value) for value in box)
    except ValueError:
        return None
    return (box_width, box_height) if box_width > 0 and box_height > 0 else None


def _length(value):
    matched = LENGTH.match(value or "")
    if not matched or matched.group(2) not in UNITS:
        return None
    pixels = float(matched.group(1)) * UNITS[matched.group(2)]
    return round(pixels, 6) if pixels > 0 else None
