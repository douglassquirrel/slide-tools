"""Made-up PowerPoint decks and Word manuscripts for the tests: tiny, hand-written, invented.

A deck is a list of slides, each a dict:
    texts     a list of text shapes; each a string (lines become paragraphs) or a list of
              paragraphs, each a string or a list of runs; "\\v" in a run is a line break
    group     text shapes put inside one group shape
    tables    a list of tables, each a list of rows of cells, after the text shapes
    pictures  how many pictures (1x1 PNGs) the slide holds, default 0
    picture_xml  raw p:pic elements, used instead of `pictures`
    notes     the notes' text (lines become paragraphs), or None for no notes slide
"""

import struct
import zipfile
import zlib
from xml.sax.saxutils import escape

P = "http://schemas.openxmlformats.org/presentationml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL = "http://schemas.openxmlformats.org/package/2006/relationships"
RT = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS = f'xmlns:a="{A}" xmlns:r="{R}" xmlns:p="{P}"'
HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
PML = "application/vnd.openxmlformats-officedocument.presentationml"


def png(width=1, height=1):
    """A valid PNG of `width` x `height` grey pixels."""
    raw = b"".join(b"\x00" + b"\x80" * width for _ in range(height))

    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    header = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


def _run(text):
    parts = text.split("\v")
    out = []
    for index, part in enumerate(parts):
        if index:
            out.append("<a:br/>")
        out.append(f"<a:r><a:rPr lang=\"en-GB\"/><a:t>{escape(part)}</a:t></a:r>")
    return "".join(out)


def _paragraphs(shape):
    if isinstance(shape, str):
        shape = shape.split("\n")
    out = []
    for paragraph in shape:
        runs = [paragraph] if isinstance(paragraph, str) else paragraph
        out.append("<a:p>" + "".join(_run(run) for run in runs) + "</a:p>")
    return "".join(out)


def text_shape(shape, ident, placeholder=None):
    ph = f'<p:ph type="{placeholder}"/>' if placeholder else ""
    return (
        f'<p:sp><p:nvSpPr><p:cNvPr id="{ident}" name="TextBox {ident}"/>'
        f'<p:cNvSpPr txBox="1"/><p:nvPr>{ph}</p:nvPr></p:nvSpPr><p:spPr/>'
        f"<p:txBody><a:bodyPr/><a:lstStyle/>{_paragraphs(shape)}</p:txBody></p:sp>"
    )


def picture(ident, rid, x=914400, y=914400, cx=3657600, cy=2743200, descr="", extra=""):
    return (
        f'<p:pic><p:nvPicPr><p:cNvPr id="{ident}" name="Picture {ident}" descr="{escape(descr)}"/>'
        '<p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>'
        f'<p:blipFill><a:blip r:embed="{rid}"/>{extra}<a:stretch><a:fillRect/></a:stretch>'
        f'</p:blipFill><p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/>'
        '</a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>'
    )


def picture_group(inner, ident, cx, cy, rotation=0):
    """A group shape holding `inner`, its 1000 x 1000 inside shown as `cx` x `cy`."""
    return (
        f'<p:grpSp><p:nvGrpSpPr><p:cNvPr id="{ident}" name="Group {ident}"/>'
        "<p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr>"
        f'<a:xfrm rot="{rotation}"><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/>'
        '<a:chOff x="0" y="0"/><a:chExt cx="1000" cy="1000"/></a:xfrm>'
        f"</p:grpSpPr>{inner}</p:grpSp>"
    )


def _slide_xml(slide):
    shapes = []
    ident = 2
    for shape in slide.get("texts", []):
        shapes.append(text_shape(shape, ident))
        ident += 1
    if slide.get("group"):
        inner = "".join(text_shape(s, ident + 1 + i) for i, s in enumerate(slide["group"]))
        shapes.append(
            f'<p:grpSp><p:nvGrpSpPr><p:cNvPr id="{ident}" name="Group {ident}"/><p:cNvGrpSpPr/>'
            f"<p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>{inner}</p:grpSp>"
        )
        ident += 1 + len(slide["group"])
    shapes.extend(table(rows) for rows in slide.get("tables", []))
    if "picture_xml" in slide:
        shapes.append(slide["picture_xml"])
    else:
        for index in range(slide.get("pictures", 0)):
            shapes.append(picture(ident, f"rId{10 + index}"))
            ident += 1
    return (
        f"{HEAD}<p:sld {NS}><p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id=\"1\" name=\"\"/>"
        "<p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>"
        + "".join(shapes)
        + "</p:spTree></p:cSld></p:sld>"
    )


def _notes_xml(notes, number):
    return (
        f"{HEAD}<p:notes {NS}><p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id=\"1\" name=\"\"/>"
        "<p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>"
        + text_shape(notes, 2, placeholder="body")
        + text_shape(str(number), 3, placeholder="sldNum")
        + "</p:spTree></p:cSld></p:notes>"
    )


def _rels(entries):
    rows = "".join(
        f'<Relationship Id="{rid}" Type="{RT}/{kind}" Target="{target}"/>'
        for rid, kind, target in entries
    )
    return f'{HEAD}<Relationships xmlns="{REL}">{rows}</Relationships>'


def deck_parts(slides, title="A Made-Up Book", order=None):
    """The parts of a deck, name -> bytes, in the order a zip would hold them.
    `order` lists the slide files' numbers in presentation order (default 1, 2, ...)."""
    order = order or list(range(1, len(slides) + 1))
    overrides = [
        ("/ppt/presentation.xml", f"{PML}.presentation.main+xml"),
        ("/docProps/core.xml", "application/vnd.openxmlformats-package.core-properties+xml"),
    ]
    parts = {}
    media = 0
    for number, slide in enumerate(slides, 1):
        rels = []
        if slide.get("notes") is not None:
            rels.append(("rId1", "notesSlide", f"../notesSlides/notesSlide{number}.xml"))
            parts[f"ppt/notesSlides/notesSlide{number}.xml"] = _notes_xml(slide["notes"], number)
            overrides.append(
                (f"/ppt/notesSlides/notesSlide{number}.xml", f"{PML}.notesSlide+xml")
            )
        for index in range(slide.get("pictures", 0) if "picture_xml" not in slide else 0):
            media += 1
            rels.append((f"rId{10 + index}", "image", f"../media/image{media}.png"))
            parts[f"ppt/media/image{media}.png"] = png()
        rels.extend(slide.get("rels", []))
        parts[f"ppt/slides/slide{number}.xml"] = _slide_xml(slide)
        parts[f"ppt/slides/_rels/slide{number}.xml.rels"] = _rels(rels)
        overrides.append((f"/ppt/slides/slide{number}.xml", f"{PML}.slide+xml"))
    parts.update(
        {
            "ppt/presentation.xml": (
                f"{HEAD}<p:presentation {NS}><p:sldIdLst>"
                + "".join(
                    f'<p:sldId id="{255 + i}" r:id="rId{100 + n}"/>' for i, n in enumerate(order, 1)
                )
                + '</p:sldIdLst><p:sldSz cx="9144000" cy="6858000"/></p:presentation>'
            ),
            "ppt/_rels/presentation.xml.rels": _rels(
                [(f"rId{100 + n}", "slide", f"slides/slide{n}.xml") for n in order]
            ),
            "docProps/core.xml": (
                f'{HEAD}<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/'
                '2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/">'
                + (f"<dc:title>{escape(title)}</dc:title>" if title is not None else "")
                + "</cp:coreProperties>"
            ),
            "_rels/.rels": _rels(
                [
                    ("rId1", "officeDocument", "ppt/presentation.xml"),
                    ("rId2", "metadata/core-properties", "docProps/core.xml"),
                ]
            ).replace(f"{RT}/metadata/core-properties", f"{REL}/metadata/core-properties"),
        }
    )
    types = (
        f'{HEAD}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.'
        'relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
        '<Default Extension="png" ContentType="image/png"/>'
        + "".join(f'<Override PartName="{n}" ContentType="{t}"/>' for n, t in overrides)
        + "</Types>"
    )
    ordered = {"[Content_Types].xml": types, "_rels/.rels": parts.pop("_rels/.rels")}
    ordered.update(parts)
    return {name: (data.encode("utf-8") if isinstance(data, str) else data)
            for name, data in ordered.items()}


def write_zip(path, parts):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in parts.items():
            archive.writestr(name, data)
    return path


def make_deck(path, slides, **options):
    return write_zip(path, deck_parts(slides, **options))


def make_docx(path, paragraphs, styles=""):
    """A Word file whose body is `paragraphs`: each a string, or a list of runs (strings, a
    vertical tab for a line break; a run of None is an endnote reference; a (text, mark) pair is
    a run marked "superscript", "raised", "footnoteReference", "endnoteReference" or
    "style:ID"). `styles` is the w:style elements of word/styles.xml, if any."""
    W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    body = []
    for paragraph in paragraphs:
        runs = [paragraph] if isinstance(paragraph, str) else paragraph
        xml = []
        for run in runs:
            if run is None:
                xml.append('<w:r><w:rPr><w:rStyle w:val="EndnoteReference"/></w:rPr>'
                           '<w:endnoteReference w:id="1"/></w:r>')
            else:
                text, mark = run if isinstance(run, tuple) else (run, None)
                pieces = '</w:t><w:br/><w:t xml:space="preserve">'.join(
                    escape(piece) for piece in text.split("\v")
                )
                xml.append(f'<w:r>{_mark(mark)}<w:t xml:space="preserve">{pieces}</w:t></w:r>')
        body.append("<w:p>" + "".join(xml) + "</w:p>")
    document = (
        f'{HEAD}<w:document xmlns:w="{W}"><w:body>' + "".join(body) + "</w:body></w:document>"
    )
    types = (
        f'{HEAD}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.'
        'relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-'
        'officedocument.wordprocessingml.document.main+xml"/></Types>'
    )
    parts = {
        "[Content_Types].xml": types.encode(),
        "_rels/.rels": _rels([("rId1", "officeDocument", "word/document.xml")]).encode(),
        "word/document.xml": document.encode("utf-8"),
    }
    if styles:
        parts["word/styles.xml"] = f'{HEAD}<w:styles xmlns:w="{W}">{styles}</w:styles>'.encode()
    return write_zip(path, parts)


def _mark(mark):
    """What goes before a run's text to mark it."""
    if mark is None:
        return ""
    if mark == "superscript":
        return '<w:rPr><w:vertAlign w:val="superscript"/></w:rPr>'
    if mark == "raised":
        return '<w:rPr><w:position w:val="6"/></w:rPr>'
    if mark.startswith("style:"):
        return f'<w:rPr><w:rStyle w:val="{mark[6:]}"/></w:rPr>'
    return f'<w:{mark} w:id="1" w:customMarkFollows="1"/>'


def jpeg(width=4, height=3, progressive=False):
    """The header of a JPEG of `width` x `height`: enough for its size to be read."""
    app0 = b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    dht = b"\xff\xc4" + struct.pack(">H", 5) + b"\x00\x00\x00"
    sof = (b"\xff\xc2" if progressive else b"\xff\xc0") + struct.pack(
        ">HBHHB", 17, 8, height, width, 3
    ) + b"\x01\x11\x00\x02\x11\x01\x03\x11\x01"
    return b"\xff\xd8" + app0 + dht + sof + b"\xff\xd9"


def tiff(width=5, height=7, big_endian=False, long_values=False):
    """A TIFF header with one directory giving `width` and `height`."""
    order = ">" if big_endian else "<"
    kind, pack = (4, "I") if long_values else (3, "H")
    entries = b""
    for tag, value in ((256, width), (257, height)):
        field = struct.pack(order + pack, value).ljust(4, b"\x00")
        entries += struct.pack(order + "HHI", tag, kind, 1) + field
    head = (b"MM\x00*" if big_endian else b"II*\x00") + struct.pack(order + "I", 8)
    return head + struct.pack(order + "H", 2) + entries + struct.pack(order + "I", 0)


def svg(width="800", height="600", view_box=None, prolog='<?xml version="1.0"?>\n<!-- x -->\n'):
    attrs = "".join(
        f' {name}="{value}"'
        for name, value in (("width", width), ("height", height), ("viewBox", view_box))
        if value is not None
    )
    return (
        f'{prolog}<svg xmlns="http://www.w3.org/2000/svg"{attrs}><rect width="10" height="10"/></svg>'
    ).encode()


def table(rows):
    """A slide table with the same paragraphs and runs as text_shape in each cell."""
    body = []
    for row in rows:
        cells = "".join(
            f"<a:tc><a:txBody><a:bodyPr/>{_paragraphs(cell)}</a:txBody><a:tcPr/></a:tc>"
            for cell in row
        )
        body.append(f'<a:tr h="1000">{cells}</a:tr>')
    return (
        f'<p:graphicFrame><a:graphic><a:graphicData uri="{A.rsplit("/", 1)[0]}/table">'
        f'<a:tbl>{"".join(body)}</a:tbl></a:graphicData></a:graphic></p:graphicFrame>'
    )
