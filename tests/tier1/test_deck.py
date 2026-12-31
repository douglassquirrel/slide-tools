"""Reading a deck: its slides in order, their text, title, pictures and notes."""

import posixpath
import re

import pytest

from slidetools.deck import DeckError, read_deck
from tests.deckkit import deck_parts, make_deck, picture, write_zip


def test_reads_slides_in_presentation_order_with_their_text_and_title(tmp_path):
    path = make_deck(
        tmp_path / "d.pptx",
        [{"texts": ["first slide"]}, {"texts": ["", "Figure 1.1", "A caption"]}],
        order=[2, 1],
    )
    deck = read_deck(path)
    assert [(s.number, s.title, s.text) for s in deck.slides] == [
        (1, "Figure 1.1", "\nFigure 1.1\nA caption"),
        (2, "first slide", "first slide"),
    ]


def test_counts_pictures_on_a_slide_and_inside_groups(tmp_path):
    grouped = (
        '<p:grpSp><p:nvGrpSpPr><p:cNvPr id="20" name="G"/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        f'<p:grpSpPr/>{picture(21, "rId10")}</p:grpSp>{picture(22, "rId10")}'
    )
    path = make_deck(
        tmp_path / "d.pptx",
        [{"texts": ["none"]}, {"texts": ["two"], "picture_xml": grouped}, {"pictures": 1}],
    )
    assert [s.pictures for s in read_deck(path).slides] == [0, 2, 1]


def test_reads_the_notes_body_only_and_empty_notes_when_a_slide_has_none(tmp_path):
    path = make_deck(
        tmp_path / "d.pptx",
        [{"texts": ["a"], "notes": "ALT TEXT: a cat\nsecond line"}, {"texts": ["b"], "notes": None}],
    )
    assert [s.notes for s in read_deck(path).slides] == ["ALT TEXT: a cat\nsecond line", ""]


def test_a_line_break_in_a_paragraph_is_a_new_line_and_groups_are_read(tmp_path):
    path = make_deck(
        tmp_path / "d.pptx",
        [{"texts": [[["Figure 2.1", "\vsecond"]]], "group": ["inside a group"]}],
    )
    assert read_deck(path).slides[0].text == "Figure 2.1\nsecond\ninside a group"


def test_reads_the_title_property_or_empty_when_there_is_none(tmp_path):
    named = make_deck(tmp_path / "a.pptx", [{"texts": ["x"]}], title="Wrangling & Co — art")
    unnamed = make_deck(tmp_path / "b.pptx", [{"texts": ["x"]}], title=None)
    assert (read_deck(named).title, read_deck(unnamed).title) == ("Wrangling & Co — art", "")


def _refusal(path):
    with pytest.raises(DeckError) as raised:
        read_deck(path)
    return str(raised.value)


def test_refuses_a_missing_file(tmp_path):
    assert _refusal(tmp_path / "gone.pptx") == f"{tmp_path / 'gone.pptx'}: no such file"


def test_refuses_a_file_that_is_not_a_zip(tmp_path):
    path = tmp_path / "x.pptx"
    path.write_text("just text")
    assert _refusal(path) == f"{path}: not a PowerPoint deck (it is not a zip archive)"


def test_refuses_a_zip_with_no_presentation_part(tmp_path):
    parts = deck_parts([{"texts": ["a"]}])
    del parts["ppt/presentation.xml"]
    path = write_zip(tmp_path / "x.pptx", parts)
    assert _refusal(path) == f"{path}: not a PowerPoint deck (it has no ppt/presentation.xml)"


def test_refuses_a_deck_whose_slide_part_is_missing(tmp_path):
    parts = deck_parts([{"texts": ["a"]}])
    del parts["ppt/slides/slide1.xml"]
    path = write_zip(tmp_path / "x.pptx", parts)
    assert _refusal(path) == f"{path}: slide 1 names ppt/slides/slide1.xml, which is not in the deck"


def test_refuses_a_part_that_is_not_well_formed_xml(tmp_path):
    parts = deck_parts([{"texts": ["a"]}])
    parts["ppt/slides/slide1.xml"] = b"<p:sld><unclosed>"
    path = write_zip(tmp_path / "x.pptx", parts)
    assert _refusal(path).startswith(f"{path}: ppt/slides/slide1.xml is not well-formed XML (")


def test_refuses_a_folder(tmp_path):
    assert _refusal(tmp_path) == f"{tmp_path}: a folder, not a PowerPoint deck"


def test_a_slide_with_no_relationships_part_or_a_dangling_notes_link_has_empty_notes(tmp_path):
    parts = deck_parts([{"texts": ["a"], "notes": "n"}, {"texts": ["b"], "notes": "n"}])
    del parts["ppt/slides/_rels/slide1.xml.rels"]
    del parts["ppt/notesSlides/notesSlide2.xml"]
    path = write_zip(tmp_path / "x.pptx", parts)
    assert [s.notes for s in read_deck(path).slides] == ["", ""]


def test_a_deck_with_no_core_properties_has_an_empty_title(tmp_path):
    parts = deck_parts([{"texts": ["a"]}])
    del parts["docProps/core.xml"]
    assert read_deck(write_zip(tmp_path / "x.pptx", parts)).title == ""


def test_external_links_are_not_parts_and_a_deck_without_presentation_rels_has_no_slides(tmp_path):
    from slidetools.deck import relationships

    rels = (
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="x/hyperlink" Target="https://a.example/" TargetMode="External"/>'
        '<Relationship Id="rId2" Type="x/image" Target="../media/image1.png"/></Relationships>'
    )
    parts = {"ppt/slides/_rels/slide1.xml.rels": rels.encode()}
    assert relationships(parts, "ppt/slides/slide1.xml", "d") == {"rId2": "ppt/media/image1.png"}
    assert relationships({}, "ppt/presentation.xml", "d") == {}


def test_reads_a_deck_whose_targets_are_all_written_from_its_root(tmp_path):
    parts = deck_parts([{"texts": ["Figure 1.1"], "notes": "ALT TEXT: a cat"}])
    for name in [name for name in parts if name.endswith(".rels")]:
        folder = posixpath.dirname(posixpath.dirname(name))
        parts[name] = re.sub(
            r'Target="([^"/][^"]*)"',
            lambda m, folder=folder: f'Target="/{posixpath.normpath(posixpath.join(folder, m.group(1)))}"',
            parts[name].decode(),
        ).encode()
    deck = read_deck(write_zip(tmp_path / "d.pptx", parts))
    assert [(slide.text, slide.notes) for slide in deck.slides] == [
        ("Figure 1.1", "ALT TEXT: a cat")
    ]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_optional_tables_in_shape_order_with_cell_boundaries_and_breaks(tmp_path):
    from tests.deckkit import picture_group, table, text_shape

    first = table([["", "Title"], [[["one", " & two"], "three\vfour"], "five"]])
    other = (
        '<a:graphicData><a:txBody><a:p><a:r><a:t>outside a table</a:t></a:r></a:p>'
        '</a:txBody></a:graphicData>'
    )
    shapes = (picture_group(first, 8, 1000, 1000) + other + text_shape("middle", 9)
              + table([["six", "seven"]]) + text_shape("end", 10))
    path = make_deck(tmp_path / "t.pptx", [{"picture_xml": shapes, "notes": "notes"}])
    original = read_deck(path).slides[0]
    assert (original.title, original.text) == ("middle", "middle\nend")
    slide = read_deck(path, tables=True).slides[0]
    assert (slide.title, slide.notes) == ("Title", "notes")
    assert slide.text == "\nTitle\none & two\nthree\nfour\nfive\nmiddle\nsix\nseven\nend"
