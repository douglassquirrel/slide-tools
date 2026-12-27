"""Reading a manuscript: its paragraphs, its figures and its addresses."""

import pytest

from slidetools.manuscript import ManuscriptError, addresses, figures, read_manuscript, survey
from tests.deckkit import make_docx

PATTERNS = {
    "callout": r"\[Figure ([\dIVX]+\.\d+)\]",
    "caption": r"\[([^\]]+)\]",
    "credit": r"\[Credit: ([^\]]*)\]",
}


def test_reads_the_non_empty_paragraphs_with_their_runs_joined(tmp_path):
    path = make_docx(tmp_path / "m.docx", ["One ", ["Two ", "halves", None], "", "  ", "Three"])
    assert read_manuscript(path) == ["One ", "Two halves", "Three"]


def test_finds_each_figure_as_callout_caption_and_credit_paragraphs():
    paragraphs = [
        "Some text.",
        "[Figure 3.2]",
        "[Boyd’s loop12]",
        "[Credit: Diagram by A. Person, CC BY 3.0.]",
        "[Figure II.1]",
        "[Embeddings]",
        "[Credit: The author.]",
    ]
    assert figures(paragraphs, PATTERNS) == {
        "3.2": ("Boyd’s loop12", "Diagram by A. Person, CC BY 3.0."),
        "II.1": ("Embeddings", "The author."),
    }


def test_a_callout_without_a_caption_and_credit_after_it_is_not_a_figure():
    paragraphs = [
        "[Figure 1.1]", "[Caption]", "Not a credit",
        "[Figure 1.3]", "[Kept]", "[Credit: Me.]",
        "[Figure 1.2]",
    ]
    assert figures(paragraphs, PATTERNS) == {"1.3": ("Kept", "Me.")}


def test_finds_the_addresses_in_order():
    paragraphs = [
        "See https://a.example/1 or scan the QR code.",
        "Nothing here.",
        "Visit https://b.example/two?x=1 or scan the QR code below.",
    ]
    pattern = r"(?:See|Visit) (https?://\S+?) or scan the QR code"
    assert addresses(paragraphs, pattern) == ["https://a.example/1", "https://b.example/two?x=1"]


def test_refuses_a_missing_manuscript(tmp_path):
    with pytest.raises(ManuscriptError) as raised:
        read_manuscript(tmp_path / "gone.docx")
    assert str(raised.value) == f"{tmp_path / 'gone.docx'}: no such file"


def test_refuses_a_file_that_is_not_a_word_document(tmp_path):
    path = tmp_path / "m.docx"
    path.write_bytes(b"not a zip")
    with pytest.raises(ManuscriptError) as raised:
        read_manuscript(path)
    assert str(raised.value) == f"{path}: not a Word document (it is not a zip archive)"


def _refused(path):
    with pytest.raises(ManuscriptError) as raised:
        read_manuscript(path)
    return str(raised.value)


def test_refuses_a_folder(tmp_path):
    assert _refused(tmp_path) == f"{tmp_path}: a folder, not a Word document"


def test_refuses_a_zip_with_no_document_part(tmp_path):
    from tests.deckkit import write_zip

    path = write_zip(tmp_path / "m.docx", {"word/other.xml": b"<x/>"})
    assert _refused(path) == f"{path}: not a Word document (it has no word/document.xml)"


def test_refuses_a_document_part_that_is_not_well_formed(tmp_path):
    from tests.deckkit import write_zip

    path = write_zip(tmp_path / "m.docx", {"word/document.xml": b"<w:document>"})
    assert _refused(path).startswith(f"{path}: word/document.xml is not well-formed XML (")


def test_a_tab_is_kept_and_a_line_break_is_space_within_a_paragraph(tmp_path):
    from tests.deckkit import write_zip

    w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    xml = (
        f'<w:document xmlns:w="{w}"><w:body><w:p><w:r><w:t>[Figure 1.1]</w:t><w:br/>'
        "<w:t>a</w:t><w:tab/><w:t>b</w:t></w:r></w:p></w:body></w:document>"
    )
    path = write_zip(tmp_path / "m.docx", {"word/document.xml": xml.encode()})
    assert read_manuscript(path) == ["[Figure 1.1] a\tb"]


RAISED = '<w:rPr><w:vertAlign w:val="superscript"/></w:rPr>'


def _run_of(inside, properties=""):
    return f"<w:r>{properties}{inside}</w:r>"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize(
    "field",
    [
        '<w:fldSimple w:instr=" NOTEREF _Ref1 \\f ">' + _run_of("<w:t>3</w:t>", RAISED)
        + "</w:fldSimple>",
        _run_of('<w:fldChar w:fldCharType="begin"/>')
        + _run_of("<w:instrText> NOTE</w:instrText>")
        + _run_of("<w:instrText>REF _Ref1 \\f </w:instrText>")
        + _run_of('<w:fldChar w:fldCharType="separate"/>')
        + _run_of("<w:t>3</w:t>", RAISED)
        + _run_of('<w:fldChar w:fldCharType="end"/>'),
    ],
    ids=["simple", "complex"],
)
def test_a_noteref_field_is_a_note_reference_not_just_raised_digits(tmp_path, field):
    from tests.deckkit import write_zip

    w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    body = (
        "<w:p>" + _run_of("<w:t>[Figure 1.1]</w:t>") + "</w:p>"
        + "<w:p>" + _run_of("<w:t>[Cats</w:t>") + field + _run_of("<w:t>]</w:t>") + "</w:p>"
        + "<w:p>" + _run_of("<w:t>[Credit: Me.]</w:t>") + "</w:p>"
    )
    xml = f'<w:document xmlns:w="{w}"><w:body>{body}</w:body></w:document>'
    path = write_zip(tmp_path / "m.docx", {"word/document.xml": xml.encode()})
    survey_of = survey(read_manuscript(path), PATTERNS)
    assert (survey_of.found, survey_of.raised) == ({"1.1": ("Cats", "Me.")}, {})


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize(
    "paragraphs",
    [
        [["[Figure 2.1] \v[The loop]\v[Credit: Me.]"]],
        [["Intro\v [Figure 2.1]\v[The loop]\v[Credit: Me.]"]],
    ],
    ids=["space before the break", "space after the break"],
)
def test_an_anchored_callout_is_found_beside_a_space_at_a_break(tmp_path, paragraphs):
    anchored = dict(PATTERNS, callout=r"^\[Figure ([\dIVX]+\.\d+)\]$")
    path = make_docx(tmp_path / "book.docx", paragraphs)
    assert figures(read_manuscript(path), anchored) == {"2.1": ("The loop", "Me.")}


@pytest.mark.parametrize("mark", ["superscript", "footnoteReference", "endnoteReference"])
def test_removes_only_the_marked_digits_from_the_end_of_a_caption(tmp_path, mark):
    path = make_docx(
        tmp_path / "book.docx",
        ["[Figure 1.1]", ["[Revenue in 2025", ("12", mark), "]"], "[Credit: Me.]"],
    )
    assert figures(read_manuscript(path), PATTERNS) == {"1.1": ("Revenue in 2025", "Me.")}


def test_raised_digits_in_the_middle_of_a_caption_stay(tmp_path):
    path = make_docx(
        tmp_path / "book.docx",
        ["[Figure 1.1]", ["[Area in m", ("2", "superscript"), " per cat]"], "[Credit: Me.]"],
    )
    assert figures(read_manuscript(path), PATTERNS) == {"1.1": ("Area in m2 per cat", "Me.")}


STYLES = (
    '<w:style w:type="character" w:styleId="Marker">'
    '<w:rPr><w:vertAlign w:val="superscript"/></w:rPr></w:style>'
    '<w:style w:type="character" w:styleId="Heir"><w:basedOn w:val="Marker"/></w:style>'
)


@pytest.mark.parametrize("mark", ["raised", "style:Marker", "style:Heir"])
def test_a_note_number_raised_by_position_or_by_its_style_is_dropped(tmp_path, mark):
    path = make_docx(
        tmp_path / "book.docx",
        ["[Figure 1.1]", ["[Revenue in 2025", ("12", mark), "]"], "[Credit: Me.]"],
        styles=STYLES,
    )
    assert figures(read_manuscript(path), PATTERNS) == {"1.1": ("Revenue in 2025", "Me.")}


def test_digits_in_a_style_that_does_not_raise_them_stay(tmp_path):
    path = make_docx(
        tmp_path / "book.docx",
        ["[Figure 1.1]", ["[Revenue in ", ("2025", "style:Other"), "]"], "[Credit: Me.]"],
        styles=STYLES,
    )
    assert figures(read_manuscript(path), PATTERNS) == {"1.1": ("Revenue in 2025", "Me.")}


# What a callout begins.


def test_a_figure_typed_as_one_paragraph_with_line_breaks_is_found(tmp_path):
    path = make_docx(
        tmp_path / "book.docx",
        [["[Figure 2.1]\v[The loop]\v[Credit: Me.]"], "[Figure 2.2]", "[No credit follows]"],
    )
    assert figures(read_manuscript(path), PATTERNS) == {"2.1": ("The loop", "Me.")}


@pytest.mark.parametrize(
    "paragraphs",
    [
        [["[Figure 2.1]\v[The loop]\v[Credit: Me.]"]],
        ["[Figure 2.1]", ["[The loop]\v[Credit: Me.]"]],
        [["[Figure 2.1]\v[The loop]"], "[Credit: Me.]"],
    ],
)
def test_a_break_may_part_any_of_callout_caption_and_credit(tmp_path, paragraphs):
    path = make_docx(tmp_path / "book.docx", paragraphs)
    assert figures(read_manuscript(path), PATTERNS) == {"2.1": ("The loop", "Me.")}


def test_one_paragraph_figures_in_a_row_each_keep_their_own_caption(tmp_path):
    path = make_docx(
        tmp_path / "book.docx",
        [[f"[Figure 1.{n}]\v[Caption {n}]\v[Credit: Maker {n}.]"] for n in (1, 2, 3)],
    )
    assert figures(read_manuscript(path), PATTERNS) == {
        f"1.{n}": (f"Caption {n}", f"Maker {n}.") for n in (1, 2, 3)
    }


def test_two_figures_in_one_paragraph_are_both_found(tmp_path):
    path = make_docx(
        tmp_path / "book.docx",
        [["[Figure 1.1]\v[One]\v[Credit: A.]\v[Figure 1.2]\v[Two]\v[Credit: B.]"]],
    )
    assert figures(read_manuscript(path), PATTERNS) == {"1.1": ("One", "A."), "1.2": ("Two", "B.")}


def test_a_note_number_is_dropped_in_a_figure_typed_as_one_paragraph(tmp_path):
    path = make_docx(
        tmp_path / "book.docx",
        [["[Figure 1.1]\v[Revenue in 2025", ("12", "superscript"), "]\v[Credit: Me.]"]],
    )
    assert figures(read_manuscript(path), PATTERNS) == {"1.1": ("Revenue in 2025", "Me.")}
