"""Finding a slide's pictures, fitting a new image into a frame, editing one picture's XML.

The slide's XML is edited as text, not parsed and written again, so that everything outside
the picture's `a:blip`, `a:srcRect` and `a:xfrm` keeps its exact bytes.
"""

import math
import re
import xml.etree.ElementTree as ET

from slidetools.deck import A, P

SVG_EXT = "{96DAC541-7B7A-43D3-8B79-37D633B846F1}"
SVG_NS = "http://schemas.microsoft.com/office/drawing/2016/SVG/main"
PIC = re.compile(r"<p:pic[\s>].*?</p:pic>", re.DOTALL)
BLIP = re.compile(r"<a:blip\b([^>]*?)(/>|>(.*?)</a:blip>)", re.DOTALL)
SVG_EXTENSION = re.compile(r"<a:ext\s+uri=\"" + re.escape(SVG_EXT) + r"\"\s*>.*?</a:ext>", re.DOTALL)
RID = re.compile(r'r:(?:embed|link)="([^"]*)"')
SRC_RECT = re.compile(r"<a:srcRect\b[^>]*?(?:/>|>.*?</a:srcRect>)", re.DOTALL)
XFRM = re.compile(
    r"(<p:spPr\b[^>]*>\s*<a:xfrm\b[^>]*>\s*)<a:off\b[^>]*/>\s*<a:ext\b[^>]*/>", re.DOTALL
)


class PictureError(Exception):
    """The picture cannot be replaced; the message says why."""


def fit(frame, size):
    """The largest (x, y, cx, cy) of an image of `size` (width, height) that fits inside
    `frame` (x, y, cx, cy) without stretching, centred in it, in whole units."""
    x, y, cx, cy = frame
    width, height = size
    scale = min(cx / width, cy / height)
    new_cx, new_cy = round(width * scale), round(height * scale)
    return (x + (cx - new_cx) // 2, y + (cy - new_cy) // 2, new_cx, new_cy)


def picture_spans(xml):
    """(start, end) of each p:pic element in the slide's XML, in order."""
    return [match.span() for match in PIC.finditer(xml)]


def frame_of(xml):
    """(x, y, cx, cy) of a picture's own position and size."""
    matched = XFRM.search(xml)
    if not matched:
        raise PictureError(
            "the picture has no position of its own (it takes it from the slide's layout)"
        )
    off, ext = re.findall(r"<a:(?:off|ext)\b([^>]*)/>", matched.group(0)[len(matched.group(1)) :])
    values = dict(re.findall(r'(\w+)="(-?\d+)"', off + ext))
    return tuple(int(values[name]) for name in ("x", "y", "cx", "cy"))


def placement(xml, number, frame, size):
    """Fit in slide units, returning the local placement and both frames in slide units."""
    if not re.search(r"<p:grpSp[\s>]", xml):
        placed = fit(frame, size)
        return placed, frame, placed

    root = ET.fromstring(xml)
    picture = list(root.iter(f"{P}pic"))[number - 1]
    parents = {child: parent for parent in root.iter() for child in parent}
    groups = []
    parent = parents[picture]
    while parent is not root:
        if parent.tag == f"{P}grpSp":
            transform = parent.find(f"{P}grpSpPr/{A}xfrm")
            if transform is not None:
                named = parent.find(f"{P}nvGrpSpPr/{P}cNvPr")
                groups.append(("" if named is None else named.get("name", ""), transform))
        parent = parents[parent]
    if not groups:
        placed = fit(frame, size)
        return placed, frame, placed

    x, y, width, height = frame
    center = (x + width / 2, y + height / 2)
    transform = picture.find(f"{P}spPr/{A}xfrm")
    axes = [_rotate(axis, transform) for axis in ((1, 0), (0, 1))]
    sheared_by = None
    for name, group in groups:
        center, axes = _transform_group(group, center, axes)
        if sheared_by is None and _sheared(axes):
            sheared_by = name
    if _sheared(axes):
        raise PictureError(
            f"the group transforms shear the picture (group “{sheared_by}”); ungroup it first,"
            " then run this again"
        )
    sx, sy = (math.hypot(*axis) for axis in axes)

    placed = fit(frame, (size[0] / sx, size[1] / sy))
    if min(placed[2:]) <= 0:
        raise PictureError("the fitted picture would have no width or height")
    old_on_slide = _display_frame(center, (width * sx, height * sy))
    new_on_slide = _display_frame(center, (placed[2] * sx, placed[3] * sy))
    return placed, old_on_slide, new_on_slide


def _sheared(axes):
    """Whether the two axes are out of square by more than the eye would see: a group's size
    is in whole units, so an even resize is never quite even."""
    sx, sy = (math.hypot(*axis) for axis in axes)
    dot = sum(a * b for a, b in zip(*axes))
    return not math.isclose(dot, 0, abs_tol=1e-3 * sx * sy)


def _rotate(point, transform):
    angle = math.radians(int(transform.get("rot", "0")) / 60000)
    c, s = math.cos(angle), math.sin(angle)
    x, y = point
    return c * x - s * y, s * x + c * y


def _pair(transform, tag, names, default):
    node = transform.find(f"{A}{tag}")
    return default if node is None else tuple(int(node.get(name)) for name in names)


def _transform_group(transform, center, axes):
    ext = _pair(transform, "ext", ("cx", "cy"), (1, 1))
    child_ext = _pair(transform, "chExt", ("cx", "cy"), ext)
    if min(*ext, *child_ext) <= 0:
        raise PictureError("the group has a frame with no width or height")
    off = _pair(transform, "off", ("x", "y"), (0, 0))
    child_off = _pair(transform, "chOff", ("x", "y"), (0, 0))
    scales = tuple(
        outer / inner * (-1 if transform.get(flip) in ("1", "true") else 1)
        for outer, inner, flip in zip(ext, child_ext, ("flipH", "flipV"))
    )

    def vector(point):
        return _rotate(tuple(value * scale for value, scale in zip(point, scales)), transform)

    # Groups rotate and flip around their center, including when their child origin differs.
    relative = tuple(p - o - e / 2 for p, o, e in zip(center, child_off, child_ext))
    center = tuple(p + o + e / 2 for p, o, e in zip(vector(relative), off, ext))
    return center, [vector(axis) for axis in axes]


def _display_frame(center, size):
    x, y = (round(p - length / 2) for p, length in zip(center, size))
    return x, y, round(size[0]), round(size[1])


def edit_picture(xml, embed, svg_embed, placed):
    """The p:pic element `xml` showing the image `embed` (a relationship id) and, for an SVG,
    `svg_embed` as its SVG, at `placed` (x, y, cx, cy); and the ids its blip used before."""
    blip = BLIP.search(xml)
    if not blip or 'r:link="' in blip.group(1):
        raise PictureError("the picture is linked to a file outside the deck, not held in it")
    frame_of(xml)
    used = set(RID.findall(blip.group(0)))
    attributes = re.sub(r'r:embed="[^"]*"', f'r:embed="{embed}"', blip.group(1))
    inside = SVG_EXTENSION.sub("", blip.group(3) or "")
    inside = re.sub(r"<a:extLst>\s*</a:extLst>", "", inside)
    if svg_embed:
        extension = (
            f'<a:ext uri="{SVG_EXT}"><asvg:svgBlip xmlns:asvg="{SVG_NS}" r:embed="{svg_embed}"/>'
            "</a:ext>"
        )
        if "</a:extLst>" in inside:
            inside = inside.replace("</a:extLst>", extension + "</a:extLst>")
        else:
            inside += f"<a:extLst>{extension}</a:extLst>"
    new_blip = f"<a:blip{attributes}>{inside}</a:blip>" if inside else f"<a:blip{attributes}/>"
    out = xml[: blip.start()] + new_blip + xml[blip.end() :]
    out = SRC_RECT.sub("", out, count=1)
    x, y, cx, cy = placed
    out = XFRM.sub(
        lambda m: f'{m.group(1)}<a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/>', out, count=1
    )
    return out, used
