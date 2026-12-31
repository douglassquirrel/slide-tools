"""Reads a PowerPoint deck (.pptx): its slides in order, their text, title, pictures and notes."""

import posixpath
import xml.etree.ElementTree as ET
import zipfile

P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"


class DeckError(Exception):
    """The file cannot be read as a deck; the message says why, in plain words."""


class Slide:
    def __init__(self, number, part, text, pictures=0, notes=""):
        self.number = number  # 1 for the first slide in the deck's order
        self.part = part  # its name in the zip, like ppt/slides/slide3.xml
        self.text = text
        self.pictures = pictures  # how many p:pic elements it holds, groups included
        self.notes = notes  # the text of its notes slide's body placeholder
        self.title = next((line.strip() for line in text.split("\n") if line.strip()), "")


class Deck:
    def __init__(self, path, slides, title=""):
        self.path = path
        self.slides = slides
        self.title = title  # the title property, dc:title in docProps/core.xml


def read_deck(path, *, tables=False):
    parts = read_parts(path)
    presentation = "ppt/presentation.xml"
    if presentation not in parts:
        raise DeckError(f"{path}: not a PowerPoint deck (it has no {presentation})")
    targets = relationships(parts, presentation, path)
    slides = []
    for number, slide_id in enumerate(parse(parts, presentation, path).iter(f"{P}sldId"), 1):
        part = targets.get(slide_id.get(f"{R}id"))
        if part not in parts:
            raise DeckError(f"{path}: slide {number} names {part}, which is not in the deck")
        root = parse(parts, part, path)
        pictures = sum(1 for _ in root.iter(f"{P}pic"))
        notes = _notes(parts, part, path)
        text = shape_text(root, tables=tables)
        slides.append(Slide(number, part, text, pictures, notes))
    return Deck(path, slides, _title(parts, path))


def read_parts(path):
    """Every entry of the zip at `path`: name -> bytes."""
    return {info.filename: data for info, data in read_entries(path)}


def read_entries(path):
    """Every entry of the zip at `path`, in order, as (ZipInfo, bytes)."""
    try:
        with zipfile.ZipFile(path) as archive:
            return [(info, archive.read(info)) for info in archive.infolist()]
    except FileNotFoundError:
        raise DeckError(f"{path}: no such file") from None
    except IsADirectoryError:
        raise DeckError(f"{path}: a folder, not a PowerPoint deck") from None
    except (zipfile.BadZipFile, zipfile.LargeZipFile):
        raise DeckError(f"{path}: not a PowerPoint deck (it is not a zip archive)") from None


def parse(parts, part, path):
    try:
        return ET.fromstring(parts[part])
    except ET.ParseError as error:
        raise DeckError(f"{path}: {part} is not well-formed XML ({error})") from None


def _notes(parts, part, path):
    if rels_name(part) not in parts:
        return ""
    for rel in parse(parts, rels_name(part), path).iter(f"{REL}Relationship"):
        if rel.get("Type", "").endswith("/notesSlide"):
            target = target_part(part, rel.get("Target"))
            if target not in parts:
                return ""
            root = parse(parts, target, path)
            for shape in root.iter(f"{P}sp"):
                placeholder = shape.find(f"{P}nvSpPr/{P}nvPr/{P}ph")
                if placeholder is not None and placeholder.get("type") == "body":
                    return shape_text(shape)
    return ""


def _title(parts, path):
    core = "docProps/core.xml"
    if core not in parts:
        return ""
    found = parse(parts, core, path).find("{http://purl.org/dc/elements/1.1/}title")
    return (found.text or "") if found is not None else ""


def rels_name(part):
    folder, name = posixpath.split(part)
    return posixpath.join(folder, "_rels", name + ".rels")


def target_part(part, target):
    """Resolve a relationship target to its name in the zip."""
    return posixpath.normpath(posixpath.join(posixpath.dirname(part), target)).lstrip("/")


def relationships(parts, part, path):
    """The relationships of `part`: id -> the part it targets, as a name in the zip."""
    name = rels_name(part)
    if name not in parts:
        return {}
    out = {}
    for rel in parse(parts, name, path).iter(f"{REL}Relationship"):
        if rel.get("TargetMode") == "External" or rel.get("Target") is None:
            continue
        out[rel.get("Id")] = target_part(part, rel.get("Target"))
    return out


def shape_text(root, *, tables=False):
    """Read text shapes and optionally table cells in document order."""
    if not tables:
        return "\n".join(_body_text(body) for body in root.iter(f"{P}txBody"))

    texts = []
    for node in root.iter():
        if node.tag == f"{P}txBody":
            texts.append(_body_text(node))
        elif node.tag == f"{A}tbl":
            for cell in node.iterfind(f"{A}tr/{A}tc"):
                body = cell.find(f"{A}txBody")
                texts.append(_body_text(body) if body is not None else "")
    return "\n".join(texts)


def _body_text(body):
    lines = []
    for paragraph in body.iter(f"{A}p"):
        pieces = []
        for child in paragraph.iter():
            if child.tag in (f"{A}t",):
                pieces.append(child.text or "")
            elif child.tag == f"{A}br":
                pieces.append("\n")
        lines.append("".join(pieces))
    return "\n".join(lines)
