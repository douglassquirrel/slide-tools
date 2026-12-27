"""Reads a Word manuscript (.docx): its paragraphs, its figures and its addresses."""

import re
import xml.etree.ElementTree as ET
import zipfile
from typing import NamedTuple

from slidetools.text import normal

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
DOCUMENT = "word/document.xml"
STYLES = "word/styles.xml"
NOTE_REFERENCES = {f"{W}{kind}Reference" for kind in ("footnote", "endnote")}


class ManuscriptError(Exception):
    """The file cannot be read as a manuscript; the message says why."""


class _Paragraph(str):
    """A paragraph's text, with `marked`: the positions in it of characters that Word has
    raised or marks as a note; `referred`: those that are a note's own reference; and
    `breaks`: the positions of the spaces that stand for a line break."""

    def __new__(cls, text, marked, referred, breaks=()):
        paragraph = super().__new__(cls, text)
        paragraph.marked = marked
        paragraph.referred = referred
        paragraph.breaks = breaks
        return paragraph


def read_manuscript(path):
    """The paragraphs of the manuscript's body that are not blank: each is the text of its
    runs, with a line break in it read as a space."""
    parts = _read_parts(path)
    root = _parse(parts, DOCUMENT, path)
    raised = _raised_styles(_parse(parts, STYLES, path)) if STYLES in parts else set()
    paragraphs = (_paragraph(node, raised) for node in root.iter(f"{W}p"))
    return [paragraph for paragraph in paragraphs if paragraph.strip()]


def _read_parts(path):
    """The parts of the Word file that are read: name -> bytes."""
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            if DOCUMENT not in names:
                raise ManuscriptError(f"{path}: not a Word document (it has no {DOCUMENT})")
            return {name: archive.read(name) for name in (DOCUMENT, STYLES) if name in names}
    except FileNotFoundError:
        raise ManuscriptError(f"{path}: no such file") from None
    except IsADirectoryError:
        raise ManuscriptError(f"{path}: a folder, not a Word document") from None
    except (zipfile.BadZipFile, zipfile.LargeZipFile):
        raise ManuscriptError(f"{path}: not a Word document (it is not a zip archive)") from None


def _parse(parts, name, path):
    try:
        return ET.fromstring(parts[name])
    except ET.ParseError as error:
        raise ManuscriptError(f"{path}: {name} is not well-formed XML ({error})") from None


def _raises(properties):
    """Whether the run properties (a w:rPr, or None) raise the text; None if they do not say."""
    if properties is None:
        return None
    align = properties.find(f"{W}vertAlign")
    position = properties.find(f"{W}position")
    if align is None and position is None:
        return None
    if align is not None and align.get(f"{W}val") == "superscript":
        return True
    moved = "0" if position is None else position.get(f"{W}val", "0")
    return moved != "0" and not moved.startswith("-")


def _raised_styles(root):
    """The ids of the styles that raise their text, by themselves or by the style they are
    based on."""
    styles = {style.get(f"{W}styleId"): style for style in root.iter(f"{W}style")}

    def raised(ident, seen):
        style = styles.get(ident)
        if style is None or ident in seen:
            return False
        said = _raises(style.find(f"{W}rPr"))
        if said is not None:
            return said
        base = style.find(f"{W}basedOn")
        return base is not None and raised(base.get(f"{W}val"), seen | {ident})

    return {ident for ident in styles if raised(ident, set())}


def _holds_reference(run):
    return any(child.tag in NOTE_REFERENCES for child in run)


def _cross_references(node):
    """The w:t elements that are a NOTEREF field's result: a reference to a note."""
    texts = set()
    fields = []  # [instruction, whether the result has begun] for each field open
    for child in node.iter():
        if child.tag == f"{W}fldSimple" and _is_noteref(child.get(f"{W}instr", "")):
            texts.update(child.iter(f"{W}t"))
        elif child.tag == f"{W}fldChar":
            kind = child.get(f"{W}fldCharType")
            if kind == "begin":
                fields.append(["", False])
            elif kind == "separate" and fields:
                fields[-1][1] = True
            elif kind == "end" and fields:
                fields.pop()
        elif child.tag == f"{W}instrText" and fields:
            fields[-1][0] += child.text or ""
        elif child.tag == f"{W}t" and any(
            begun and _is_noteref(instruction) for instruction, begun in fields
        ):
            texts.add(child)
    return texts


def _is_noteref(instruction):
    return instruction.split()[:1] == ["NOTEREF"]


def _is_note_run(run, raised_styles):
    if _holds_reference(run):
        return True
    properties = run.find(f"{W}rPr")
    said = _raises(properties)
    if said is not None:  # what the run says of itself wins over its style
        return said
    style = None if properties is None else properties.find(f"{W}rStyle")
    return style is not None and style.get(f"{W}val") in raised_styles


def _paragraph(node, raised_styles):
    note_texts = set()
    reference_texts = _cross_references(node)
    for run in node.iter(f"{W}r"):
        if _is_note_run(run, raised_styles):
            note_texts.update(run.iter(f"{W}t"))
        if _holds_reference(run):
            reference_texts.update(run.iter(f"{W}t"))
    pieces = []
    marked = set()
    referred = set()
    breaks = []
    offset = 0
    for child in node.iter():
        if child.tag == f"{W}t":
            text = child.text or ""
        elif child.tag == f"{W}tab":
            text = "\t"
        elif child.tag in (f"{W}br", f"{W}cr"):
            text = " "
            breaks.append(offset)
        else:
            continue
        if child in note_texts:
            marked.update(range(offset, offset + len(text)))
        if child in reference_texts:
            referred.update(range(offset, offset + len(text)))
        pieces.append(text)
        offset += len(text)
    return _Paragraph("".join(pieces), marked, referred, breaks)


def _split_at_breaks(paragraph):
    """The lines of `paragraph` that are not blank, each keeping which of its characters are
    marked."""
    lines = []
    start = 0
    for end in (*getattr(paragraph, "breaks", ()), len(paragraph)):
        text = paragraph[start:end]
        if text.strip():
            marked, referred = (
                {at - start for at in getattr(paragraph, kind, ()) if start <= at < end}
                for kind in ("marked", "referred")
            )
            lines.append(_Paragraph(text, marked, referred))
        start = end + 1
    return lines


def _caption_text(match, paragraph):
    """(caption, raised, with them): the caption that `match` found in the stripped
    `paragraph`, without a note number at its end; the digits so dropped that are raised but no
    note reference; and the caption with those, for they may belong to it ("m²")."""
    text = match.group(1).rstrip()
    start = len(paragraph) - len(paragraph.lstrip()) + match.start(1)
    marked = getattr(paragraph, "marked", ())
    referred = getattr(paragraph, "referred", ())
    end = len(text)
    while end and text[end - 1].isdecimal() and start + end - 1 in marked:
        end -= 1
    raised = "".join(text[at] for at in range(end, len(text)) if start + at not in referred)
    return text[:end].strip(), raised, (text[:end] + raised).strip()


def _figure_after(lines, index, patterns):
    """(caption, credit, raised, caption with them; see _caption_text) from the two lines
    after `lines[index]`, or None. A line holding a callout is not a caption or a credit."""
    callout, caption, credit = patterns
    if index + 2 >= len(lines):
        return None
    captioned = caption.search(lines[index + 1].strip())
    credited = credit.search(lines[index + 2].strip())
    if not captioned or not credited:
        return None
    if callout.search(lines[index + 1].strip()) or callout.search(lines[index + 2].strip()):
        return None
    text, raised, with_them = _caption_text(captioned, lines[index + 1])
    return text, credited.group(1).strip(), raised, with_them


def _callouts(paragraphs, patterns):
    """(number, alone, figure) for each callout, in order: `alone` if it is the whole of its
    line, `figure` what it begins (see _figure_after) or None. The first callout of a paragraph
    takes the two paragraphs after it; where that gives no figure, the first callout of each
    of its lines takes the two lines after it."""
    compiled = [re.compile(patterns[name]) for name in ("callout", "caption", "credit")]
    callout = compiled[0]
    paragraphs = list(paragraphs)
    split = [_split_at_breaks(paragraph) for paragraph in paragraphs]
    lines = [line for group in split for line in group]
    first_line = 0
    for index, paragraph in enumerate(paragraphs):
        figure = None
        if callout.search(paragraph.strip()):
            figure = _figure_after(paragraphs, index, compiled)
        if figure:
            parts = [(paragraph, figure)]
        else:
            parts = [
                (line, _figure_after(lines, at, compiled) if callout.search(line.strip()) else None)
                for at, line in enumerate(split[index], first_line)
            ]
        for text, found in parts:
            for order, match in enumerate(callout.finditer(text.strip())):
                alone = match.group() == text.strip()
                yield match.group(1), alone, found if order == 0 else None
        first_line += len(split[index])


class Survey(NamedTuple):
    """What a manuscript says of its figures."""

    found: dict  # number -> (caption, credit)
    noted: list  # the number of each callout that begins no figure and is only to be noted
    nowhere: list  # the numbers called out by themselves whose figure is found nowhere
    clashing: list  # the numbers whose figures differ in caption or credit
    raised: dict  # number -> (digits, the caption with them), see _caption_text


def survey(paragraphs, patterns):
    """The Survey of the manuscript's paragraphs. A callout quoted in running text whose
    figure is found is not noted."""
    callouts = list(_callouts(paragraphs, patterns))
    found = {}
    raised = {}
    versions = {}
    for number, _, figure in callouts:
        if figure:
            found[number] = figure[:2]
            raised[number] = figure[2:]
            versions.setdefault(number, set()).add(tuple(map(normal, figure[:2])))
    nowhere = dict.fromkeys(
        number for number, alone, _ in callouts if alone and number not in found
    )
    noted = [
        number for number, alone, figure in callouts
        if not figure and (alone if number in found else not alone)
    ]
    return Survey(
        found,
        noted,
        list(nowhere),
        [number for number, seen in versions.items() if len(seen) > 1],
        {number: said for number, said in raised.items() if said[0]},
    )


def figures(paragraphs, patterns):
    """number -> (caption, credit) for each callout with a caption and a credit after it.
    Each pattern's first group is what is kept, less a note number at a caption's end. The
    check itself uses `survey`; this is the part of it that the tests of reading look at."""
    return survey(paragraphs, patterns).found


def addresses(paragraphs, pattern):
    """The first group of each match of `pattern`, in order, over the paragraphs joined by
    new lines."""
    return [match.group(1) for match in re.finditer(pattern, "\n".join(paragraphs))]
