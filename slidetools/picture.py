"""Finding a slide's pictures, fitting a new image into a frame, editing one picture's XML.

The slide's XML is edited as text, not parsed and written again, so that everything outside
the picture's `a:blip`, `a:srcRect` and `a:xfrm` keeps its exact bytes.
"""

import re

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
