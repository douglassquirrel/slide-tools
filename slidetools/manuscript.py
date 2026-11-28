"""Reads a Word manuscript (.docx): its paragraphs, its figures and its addresses."""

import re
import xml.etree.ElementTree as ET
import zipfile

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
DOCUMENT = "word/document.xml"
TRAILING_NUMBER = re.compile(r"\d+$")


class ManuscriptError(Exception):
    """The file cannot be read as a manuscript; the message says why."""


def read_manuscript(path):
    """The lines of the manuscript's body that are not blank: each paragraph is the text of
    its runs, and a line break in one starts a new line."""
    try:
        with zipfile.ZipFile(path) as archive:
            if DOCUMENT not in archive.namelist():
                raise ManuscriptError(f"{path}: not a Word document (it has no {DOCUMENT})")
            xml = archive.read(DOCUMENT)
    except FileNotFoundError:
        raise ManuscriptError(f"{path}: no such file") from None
    except IsADirectoryError:
        raise ManuscriptError(f"{path}: a folder, not a Word document") from None
    except (zipfile.BadZipFile, zipfile.LargeZipFile):
        raise ManuscriptError(f"{path}: not a Word document (it is not a zip archive)") from None
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as error:
        raise ManuscriptError(f"{path}: {DOCUMENT} is not well-formed XML ({error})") from None
    lines = []
    for paragraph in root.iter(f"{W}p"):
        pieces = []
        for child in paragraph.iter():
            if child.tag == f"{W}t":
                pieces.append(child.text or "")
            elif child.tag == f"{W}tab":
                pieces.append("\t")
            elif child.tag in (f"{W}br", f"{W}cr"):
                pieces.append("\n")
        lines.extend(line for line in "".join(pieces).split("\n") if line.strip())
    return lines


def figures(paragraphs, patterns):
    """number -> (caption, credit) for each paragraph matching the callout pattern that is
    followed by one matching the caption pattern and one matching the credit pattern. Each
    pattern's first group is what is kept; a number at the end of a caption is dropped."""
    callout, caption, credit = (re.compile(patterns[n]) for n in ("callout", "caption", "credit"))
    lines = [line.strip() for line in paragraphs]
    found = {}
    for index, line in enumerate(lines):
        called = callout.search(line)
        if not called or index + 2 >= len(lines):
            continue
        captioned = caption.search(lines[index + 1])
        credited = credit.search(lines[index + 2])
        if captioned and credited:
            text = TRAILING_NUMBER.sub("", captioned.group(1)).strip()
            found[called.group(1)] = (text, credited.group(1).strip())
    return found


def addresses(paragraphs, pattern):
    """The first group of each match of `pattern`, in order, over the paragraphs joined by
    new lines."""
    return [match.group(1) for match in re.finditer(pattern, "\n".join(paragraphs))]
