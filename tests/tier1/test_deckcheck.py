"""The checks check-deck makes, on an invented book spoiled one way at a time."""

import pytest

from slidetools.deck import read_deck
from slidetools.deckcheck import check
from slidetools.manuscript import read_manuscript
from slidetools.settings import load_settings
from tests import samples
from tests.samples import colour_slides, slides, spoiled, write_book

# The invented book's first caption ends in a typed superscript 3, not a note reference.
SHEEPDOG_RAISED = (
    "the manuscript's caption ends in a raised “3” that is no note reference; the slide has"
    " “A cat ignoring a sheepdog”"
)


def _run(tmp_path, decks=("grey", "colour"), **book):
    paths = write_book(tmp_path / "book", **book)
    report = check(
        [read_deck(paths[name]) for name in decks],
        read_manuscript(paths["manuscript"]),
        load_settings(paths["settings"]),
        manuscript_name=paths["manuscript"],
    )
    return report, paths


def _fails(report):
    return [line for line in report.lines if line.startswith("FAIL")]


def test_the_good_book_passes_with_every_check_listed(tmp_path):
    report, paths = _run(tmp_path)
    g, c = paths["grey"], paths["colour"]

    def deck(d, cover):
        out = [
            f"NOTE {d}: 6 slides, 0.0 MB",
            f'OK   {d}: title property contains "Herding Cats"',
            f'OK   {d}: slide 1 contains "Herding Cats"',
        ]
        for n, fig in ((2, "1.1"), (3, "2.1")):
            out += [
                f"OK   {d} slide {n}, Figure {fig}: caption as in the manuscript",
                *([f"NOTE {d} slide {n}, Figure {fig}: " + SHEEPDOG_RAISED] if n == 2 else []),
                f"OK   {d} slide {n}, Figure {fig}: credit line as in the manuscript",
                f"OK   {d} slide {n}, Figure {fig}: picture placed",
                f"OK   {d} slide {n}, Figure {fig}: alt text in the notes (20 characters or more)",
            ]
        t = "Table 2.1 - Row 1 Image"
        out += [
            f"OK   {d} slide 4, {t}: picture placed",
            f"OK   {d} slide 4, {t}: alt text in the notes (20 characters or more)",
        ]
        for n, ch, url in ((5, 1, "https://cats.example/1"), (6, 2, "https://cats.example/2?v=“x”")):
            out += [
                f"OK   {d} slide {n}, QR code {ch}.1: alt text in the notes (20 characters or more)",
                (f"OK   {d} slide {n}, QR code {ch}.1: slide and notes carry chapter {ch}'s address"
                f" ({url})"),
                f"OK   {d} slide {n}, QR code {ch}.1: no placeholder in the notes",
                f"OK   {d} slide {n}, QR code {ch}.1: picture placed",
            ]
        out.append(f"OK   {d}: every figure in the manuscript has a slide (2)")
        out.append(f"OK   {d}: every address in the manuscript has a QR slide (2)")
        out.append(
            f"NOTE {d}: 2 figure slides (2 figures), 2 QR slides (2 addresses),"
            " 1 other listed picture slide, matched by no rule: slide 1"
        )
        return out

    assert report.lines == (
        [f"NOTE manuscript {paths['manuscript']}: 2 figures, 2 addresses"]
        + deck(g, "grey")
        + deck(c, "colour")
        + [
            "OK   both decks have the same number of slides (6)",
            "OK   both decks' text and notes are the same apart from the colour words",
        ]
    )
    assert (report.fails, report.result()) == (0, "RESULT: PASS")


def test_a_caption_differing_by_one_word_fails_naming_the_manuscript_caption(tmp_path):
    grey = spoiled(slides(), 1, texts=["Figure 1.1", "A cat ignoring a collie", "Photo by A. Painter, CC BY 4.0."])
    report, paths = _run(tmp_path, decks=("grey",), grey=grey)
    assert _fails(report) == [
        (f"FAIL {paths['grey']} slide 2, Figure 1.1: caption as in the manuscript:"
        " the slide lacks “A cat ignoring a sheepdog” (with or without the raised “3”)")
    ]
    assert report.result() == "RESULT: 1 FAIL(S)"


def test_a_missing_credit_fails(tmp_path):
    grey = spoiled(slides(), 2, texts=["Figure 2.1", "The herding loop"])
    report, paths = _run(tmp_path, decks=("grey",), grey=grey)
    assert _fails(report) == [
        (f"FAIL {paths['grey']} slide 3, Figure 2.1: credit line as in the manuscript:"
        " the slide lacks “Diagram by the author.”")
    ]


def test_a_placeholder_credit_in_the_manuscript_is_a_note_not_a_fail(tmp_path):
    manuscript = list(samples.MANUSCRIPT)
    manuscript[9] = "[Credit: TKTKTK]"
    settings = dict(samples.SETTINGS, figures=dict(samples.SETTINGS["figures"], placeholders=["TKTKTK"]))
    report, paths = _run(tmp_path, decks=("grey",), manuscript=manuscript, settings=settings)
    assert _fails(report) == []
    assert (
        f"NOTE {paths['grey']} slide 3, Figure 2.1: credit line as in the manuscript:"
        " the slide lacks “TKTKTK”" in report.lines
    )


def test_empty_or_short_alt_text_fails(tmp_path):
    grey = spoiled(spoiled(slides(), 1, notes="ALT TEXT:"), 3, notes="ALT TEXT: a cat")
    grey = spoiled(grey, 2, notes="No marker here at all, but long enough.")
    report, paths = _run(tmp_path, decks=("grey",), grey=grey)
    g = paths["grey"]
    assert _fails(report) == [
        f"FAIL {g} slide 2, Figure 1.1: alt text in the notes (20 characters or more): it is empty",
        (f"FAIL {g} slide 3, Figure 2.1: alt text in the notes (20 characters or more):"
        " no line holds “ALT TEXT:”"),
        (f"FAIL {g} slide 4, Table 2.1 - Row 1 Image: alt text in the notes (20 characters or more):"
        " it has only 5"),
    ]


def test_a_figure_slide_without_a_picture_is_a_note(tmp_path):
    report, paths = _run(tmp_path, decks=("grey",), grey=spoiled(slides(), 1, pictures=0))
    assert _fails(report) == []
    assert f"NOTE {paths['grey']} slide 2, Figure 1.1: picture placed: there is none" in report.lines


def test_a_qr_slide_with_another_chapters_address_fails(tmp_path):
    grey = spoiled(slides(), 5, texts=["QR code 2.1", "https://cats.example/1"])
    report, paths = _run(tmp_path, decks=("grey",), grey=grey)
    assert _fails(report) == [
        (f"FAIL {paths['grey']} slide 6, QR code 2.1: slide and notes carry chapter 2's address"
        " (https://cats.example/2?v=“x”): the slide lacks it")
    ]


def test_a_qr_slide_for_a_chapter_with_no_address_fails(tmp_path):
    grey = spoiled(slides(), 5, texts=["QR code 3.1", "https://cats.example/3"])
    report, paths = _run(tmp_path, decks=("grey",), grey=grey)
    assert (
        f"FAIL {paths['grey']} slide 6, QR code 3.1: slide and notes carry chapter 3's address:"
        " the manuscript has only 2 addresses" in _fails(report)
    )


def test_a_placeholder_left_in_qr_notes_fails(tmp_path):
    grey = spoiled(slides(), 4, notes="ALT TEXT: QR code linking to https://cats.example/1 [URL to add]")
    report, paths = _run(tmp_path, decks=("grey",), grey=grey)
    assert _fails(report) == [
        f"FAIL {paths['grey']} slide 5, QR code 1.1: no placeholder in the notes: found “[URL to add]”"
    ]


def test_a_qr_slide_without_a_picture_is_a_note(tmp_path):
    report, paths = _run(tmp_path, decks=("grey",), grey=spoiled(slides(), 4, pictures=0))
    assert _fails(report) == []
    assert f"NOTE {paths['grey']} slide 5, QR code 1.1: picture placed: there is none" in report.lines


def test_a_named_picture_slide_without_a_picture_fails(tmp_path):
    report, paths = _run(tmp_path, decks=("grey",), grey=spoiled(slides(), 3, pictures=0))
    assert _fails(report) == [
        f"FAIL {paths['grey']} slide 4, Table 2.1 - Row 1 Image: picture placed: there is none"
    ]


def test_a_manuscript_figure_with_no_slide_fails_naming_it(tmp_path):
    report, paths = _run(tmp_path, decks=("grey",), grey=slides()[:2] + slides()[3:])
    assert _fails(report) == [
        f"FAIL {paths['grey']}: every figure in the manuscript has a slide (2): none for 2.1"
    ]


def test_a_figure_slide_with_no_figure_in_the_manuscript_fails(tmp_path):
    grey = spoiled(slides(), 2, texts=["Figure 9.9", "The herding loop", "Diagram by the author."])
    report, paths = _run(tmp_path, decks=("grey",), grey=grey)
    assert _fails(report) == [
        f"FAIL {paths['grey']} slide 3, Figure 9.9: in the manuscript: there is no Figure 9.9",
        f"FAIL {paths['grey']}: every figure in the manuscript has a slide (2): none for 2.1",
    ]


def test_a_figure_absent_from_the_manuscript_counts_once_across_two_slides(tmp_path):
    extra = dict(slides()[1], texts=["Figure 9.9"])
    report, paths = _run(tmp_path, decks=("grey",), grey=slides() + [extra, extra])
    assert _fails(report) == [
        f"FAIL {paths['grey']} slide {n}, Figure 9.9: in the manuscript: there is no Figure 9.9"
        for n in (7, 8)
    ]
    assert report.lines[-1] == (
        f"NOTE {paths['grey']}: 4 figure slides (3 figures), 2 QR slides (2 addresses),"
        " 1 other listed picture slide, matched by no rule: slide 1"
    )


def test_a_missing_title_fails_on_the_property_and_the_first_slide(tmp_path):
    report, paths = _run(
        tmp_path, decks=("grey",), grey=spoiled(slides(), 0, texts=["Herding Dogs"]), title="Art"
    )
    g = paths["grey"]
    assert _fails(report) == [
        f'FAIL {g}: title property contains "Herding Cats": it is “Art”',
        f'FAIL {g}: slide 1 contains "Herding Cats"',
    ]


def test_two_decks_differing_in_one_slides_notes_beyond_the_colour_words_fail_naming_it(tmp_path):
    colour = spoiled(colour_slides(), 3, notes="ALT TEXT: A small drawing of a dog in a box.")
    report, _ = _run(tmp_path, colour=colour)
    assert _fails(report) == [
        "FAIL both decks' text and notes are the same apart from the colour words: slide 4 differs"
    ]


def test_two_decks_with_different_slide_counts_fail(tmp_path):
    report, _ = _run(tmp_path, colour=colour_slides()[:5])
    assert "FAIL both decks have the same number of slides: 6 and 5" in _fails(report)


def test_checks_left_out_of_the_settings_are_not_made(tmp_path):
    report, paths = _run(tmp_path, decks=("grey",), settings={})
    assert report.lines == [
        f"NOTE manuscript {paths['manuscript']}: 0 figures, 0 addresses",
        f"NOTE {paths['grey']}: 6 slides, 0.0 MB",
        f"NOTE {paths['grey']}: matched by no rule: slides 1, 2, 3, 4, 5, 6",
    ]


def test_a_mistyped_extra_slide_is_named_even_on_a_pass(tmp_path):
    grey = slides() + [{"texts": ["Figrue 2.1"], "pictures": 1}, {}]
    report, paths = _run(tmp_path, decks=("grey",), grey=grey)
    assert report.result() == "RESULT: PASS"
    assert report.lines[-1] == (
        f"NOTE {paths['grey']}: 2 figure slides (2 figures), 2 QR slides (2 addresses),"
        " 1 other listed picture slide, matched by no rule: slides 1, 7, 8"
    )


def test_repeated_addresses_and_chapters_beyond_the_book_count_only_slides(tmp_path):
    manuscript = samples.MANUSCRIPT + ["See https://cats.example/1 or scan the QR code."]
    grey = [slides()[2], slides()[4]] + [
        {"texts": [f"QR code {chapter}.1"]} for chapter in (3, 4, 0)
    ]
    report, paths = _run(tmp_path, decks=("grey",), grey=grey, manuscript=manuscript)
    assert report.lines[-1] == (
        f"NOTE {paths['grey']}: 1 figure slide (1 figure), 4 QR slides (1 address),"
        " 0 other listed picture slides, matched by no rule: none"
    )


def test_a_caption_with_a_line_break_still_requires_its_slide(tmp_path):
    manuscript = list(samples.MANUSCRIPT)
    manuscript[8] = "[The herding\vloop]"
    report, paths = _run(
        tmp_path, decks=("grey",), grey=slides()[:2] + slides()[3:], manuscript=manuscript,
    )
    assert _fails(report) == [
        f"FAIL {paths['grey']}: every figure in the manuscript has a slide (2): none for 2.1"
    ]


@pytest.mark.parametrize(
    "index, paragraph",
    [
        (7, "[Figure\v2.1]"),
        (8, "[The herding\vloop]"),
        (8, "[The\vherding\vloop]"),
        (9, "[Credit: Diagram by\vthe author.]"),
    ],
)
def test_a_line_break_in_a_figures_paragraph_is_white_space(tmp_path, index, paragraph):
    manuscript = list(samples.MANUSCRIPT)
    manuscript[index] = paragraph
    report, paths = _run(tmp_path, decks=("grey",), manuscript=manuscript)
    assert report.fails == 0
    assert report.lines[0] == f"NOTE manuscript {paths['manuscript']}: 2 figures, 2 addresses"


def test_an_empty_paragraph_after_a_callout_does_not_hide_the_figure(tmp_path):
    manuscript = samples.MANUSCRIPT[:8] + [""] + samples.MANUSCRIPT[8:]
    report, _ = _run(tmp_path, decks=("grey",), manuscript=manuscript)
    assert report.fails == 0


def _nowhere(number):
    return (f"Figure {number} is called out but no figure for it is found; it may be unfinished"
            " (a caption or credit line missing or mistyped)")


def test_a_callout_by_itself_whose_figure_is_nowhere_fails_naming_it(tmp_path):
    manuscript = samples.MANUSCRIPT + ["[Figure 2.2]", "[A caption with no credit]", "[Figure 2.3]"]
    report, paths = _run(tmp_path, decks=("grey",), manuscript=manuscript)
    m = paths["manuscript"]
    assert _fails(report) == [
        f"FAIL manuscript {m}: {_nowhere('2.2')}",
        f"FAIL manuscript {m}: {_nowhere('2.3')}",
    ]
    assert not [line for line in report.lines if "has a callout" in line]


def test_a_callout_in_running_text_whose_figure_is_nowhere_stays_a_note(tmp_path):
    manuscript = samples.MANUSCRIPT + ["As [Figure 3.9] will show, cats stray."]
    report, paths = _run(tmp_path, decks=("grey",), manuscript=manuscript)
    assert report.fails == 0
    assert (f"NOTE manuscript {paths['manuscript']}: Figure 3.9 has a callout but no caption and"
            " credit after it") in report.lines


def test_a_callout_quoted_in_the_text_of_a_figure_found_elsewhere_is_not_noted(tmp_path):
    manuscript = samples.MANUSCRIPT + ["As [Figure 1.1] shows, cats do not herd."]
    report, _ = _run(tmp_path, decks=("grey",), manuscript=manuscript)
    assert not [line for line in report.lines if "no caption and credit" in line]


@pytest.mark.parametrize(
    "on_the_slide",
    [
        "https://cats.example/10",
        "https://cats.example/1/",
        "https://cats.example/1?a=b",
        "https://cats.example/1#x",
        "https://cats.example/1.html",
        "https://other.example/?u=https://cats.example/1",
        "xhttps://cats.example/1",
    ],
)
def test_a_longer_address_on_the_slide_and_in_the_notes_fails(tmp_path, on_the_slide):
    grey = spoiled(
        slides(), 4, texts=["QR code 1.1", on_the_slide],
        notes=f"ALT TEXT: QR code linking to {on_the_slide}",
    )
    report, paths = _run(tmp_path, decks=("grey",), grey=grey)
    assert _fails(report) == [
        (f"FAIL {paths['grey']} slide 5, QR code 1.1: slide and notes carry chapter 1's address"
        " (https://cats.example/1): the slide and the notes lack it")
    ]


@pytest.mark.parametrize(
    "on_the_slide",
    [
        "https://cats.example/1",
        "Visit https://cats.example/1. Then scan.",
        "Visit https://cats.example/1, then scan.",
        "Scan it: https://cats.example/1; or type it.",
        "https://cats.example/1: the address",
        "(https://cats.example/1)",
        "<https://cats.example/1>",
        "“https://cats.example/1”.",
        "Read (at https://cats.example/1).",
        "Address—https://cats.example/1—for all",
        "https://cats.example/10 https://cats.example/1",
    ],
)
def test_the_whole_address_among_words_and_punctuation_passes(tmp_path, on_the_slide):
    grey = spoiled(
        slides(), 4, texts=["QR code 1.1", on_the_slide],
        notes=f"ALT TEXT: QR code linking to {on_the_slide}",
    )
    report, _ = _run(tmp_path, decks=("grey",), grey=grey)
    assert report.fails == 0


def test_a_caption_ending_in_a_different_year_fails(tmp_path):
    manuscript = list(samples.MANUSCRIPT)
    manuscript[8] = "[Revenue in 2025]"
    grey = spoiled(
        slides(), 2, texts=["Figure 2.1", "Revenue in 2024", "Diagram by the author."],
    )
    report, paths = _run(tmp_path, decks=("grey",), grey=grey, manuscript=manuscript)
    assert _fails(report) == [
        (f"FAIL {paths['grey']} slide 3, Figure 2.1: caption as in the manuscript:"
        " the slide lacks “Revenue in 2025”")
    ]


def test_a_named_figure_slide_without_a_picture_fails_once(tmp_path):
    grey = spoiled(slides(), 1, pictures=0)
    settings = dict(samples.SETTINGS, picture_slides=["Figure 1.1"])
    report, paths = _run(tmp_path, decks=("grey",), grey=grey, settings=settings)
    assert [line for line in report.lines if "slide 2" in line and "picture placed" in line] == [
        f"FAIL {paths['grey']} slide 2, Figure 1.1: picture placed: there is none"
    ]


def test_two_decks_differing_in_a_comma_fail_without_colour_words(tmp_path):
    grey = slides()
    colour = spoiled(grey, 3, notes="ALT TEXT: A small drawing of a cat, in a box.")
    settings = dict(samples.SETTINGS, colour_words=[])
    report, _ = _run(tmp_path, grey=grey, colour=colour, settings=settings)
    assert _fails(report) == [
        "FAIL both decks' text and notes are the same apart from the colour words: slide 4 differs"
    ]


def test_titles_with_differently_encoded_accents_pass(tmp_path):
    grey = spoiled(slides(), 0, texts=["Art for Cafe\u0301 Cats"])
    settings = dict(samples.SETTINGS, title="Café Cats")
    report, _ = _run(
        tmp_path, decks=("grey",), grey=grey, settings=settings, title="Cafe\u0301 Cats: Art",
    )
    assert report.fails == 0


def test_a_picture_slide_named_with_the_accent_written_the_other_way_is_checked(tmp_path):
    grey = spoiled(slides(), 3, texts=["Tableau Ge\u0301ne\u0301ral"], pictures=0)
    settings = dict(samples.SETTINGS, picture_slides=["Tableau Général"])
    report, paths = _run(tmp_path, decks=("grey",), grey=grey, settings=settings)
    assert _fails(report) == [
        f"FAIL {paths['grey']} slide 4, Tableau Ge\u0301ne\u0301ral: picture placed: there is none"
    ]


def test_a_placeholder_in_qr_notes_with_the_accent_written_the_other_way_fails(tmp_path):
    grey = spoiled(
        slides(), 4,
        notes="ALT TEXT: QR code linking to https://cats.example/1 A\u0300 venir",
    )
    settings = dict(samples.SETTINGS, qr=dict(samples.SETTINGS["qr"], placeholders=["À venir"]))
    report, paths = _run(tmp_path, decks=("grey",), grey=grey, settings=settings)
    assert _fails(report) == [
        f"FAIL {paths['grey']} slide 5, QR code 1.1: no placeholder in the notes: found “À venir”"
    ]


def test_a_placeholder_credit_with_the_accent_written_the_other_way_is_a_note(tmp_path):
    manuscript = list(samples.MANUSCRIPT)
    manuscript[9] = "[Credit: A\u0300 venir]"
    settings = dict(
        samples.SETTINGS, figures=dict(samples.SETTINGS["figures"], placeholders=["À venir"])
    )
    report, _ = _run(
        tmp_path, decks=("grey",), manuscript=manuscript, settings=settings,
    )
    assert report.fails == 0


# The three that let a wrong PASS through.


def _manuscript_lines(report, paths, status):
    start = f"{status:<4} manuscript {paths['manuscript']}: "
    return [line[len(start):] for line in report.lines if line.startswith(start)]


def test_a_number_given_to_two_different_figures_fails(tmp_path):
    manuscript = samples.MANUSCRIPT + ["[Figure 2.1]", "[Another loop]", "[Credit: Me.]"]
    grey = spoiled(
        slides(), 2, texts=["Figure 2.1", "Another loop", "Me."],
    )
    report, paths = _run(tmp_path, decks=("grey",), grey=grey, manuscript=manuscript)
    assert _fails(report) == [
        (f"FAIL manuscript {paths['manuscript']}: Figure 2.1 is called out twice with a different"
        " caption or credit")
    ]


def test_the_same_figure_written_out_twice_is_not_a_fail(tmp_path):
    manuscript = samples.MANUSCRIPT + samples.MANUSCRIPT[7:10]
    report, _ = _run(tmp_path, decks=("grey",), manuscript=manuscript)
    assert report.fails == 0


def test_a_callout_with_no_figure_is_noted_though_its_number_is_found_elsewhere(tmp_path):
    manuscript = samples.MANUSCRIPT + ["[Figure 2.1]", "[Caption with no credit]"]
    report, paths = _run(tmp_path, decks=("grey",), manuscript=manuscript)
    assert _manuscript_lines(report, paths, "NOTE") == [
        "2 figures, 2 addresses",
        "Figure 2.1 has a callout but no caption and credit after it",
    ]


def test_a_second_callout_in_one_paragraph_is_looked_at(tmp_path):
    manuscript = list(samples.MANUSCRIPT)
    manuscript[2] = "[Figure 1.1] [Figure 1.2]"
    report, paths = _run(tmp_path, decks=("grey",), manuscript=manuscript)
    assert _manuscript_lines(report, paths, "NOTE") == [
        "2 figures, 2 addresses",
        "Figure 1.2 has a callout but no caption and credit after it",
    ]


def test_a_callout_quoted_in_running_text_whose_figure_is_found_is_not_noted(tmp_path):
    manuscript = samples.MANUSCRIPT + ["As [Figure 2.1] shows, cats stray."]
    report, paths = _run(tmp_path, decks=("grey",), manuscript=manuscript)
    assert _manuscript_lines(report, paths, "NOTE") == ["2 figures, 2 addresses"]


@pytest.mark.parametrize("has_slide", [False, True])
def test_a_one_paragraph_figure_needs_its_slide(tmp_path, has_slide):
    manuscript = samples.MANUSCRIPT[:7] + [["[Figure 2.1]\v[The herding loop]\v[Credit: Diagram by the author.]"]]
    grey = slides() if has_slide else slides()[:2] + slides()[3:]
    report, paths = _run(tmp_path, decks=("grey",), grey=grey, manuscript=manuscript)
    missing = f"FAIL {paths['grey']}: every figure in the manuscript has a slide (2): none for 2.1"
    assert _fails(report) == ([] if has_slide else [missing])


def test_a_qr_slide_taken_out_fails(tmp_path):
    grey = slides()[:4] + slides()[5:]
    report, paths = _run(tmp_path, decks=("grey",), grey=grey)
    assert _fails(report) == [
        (f"FAIL {paths['grey']}: every address in the manuscript has a QR slide (2):"
        " none for chapter 1 (https://cats.example/1)")
    ]


def test_every_missing_qr_slide_is_named(tmp_path):
    report, paths = _run(tmp_path, decks=("grey",), grey=slides()[:4])
    assert _fails(report) == [
        (f"FAIL {paths['grey']}: every address in the manuscript has a QR slide (2):"
        " none for chapter 1 (https://cats.example/1), chapter 2 (https://cats.example/2?v=“x”)")
    ]


def test_an_address_an_earlier_chapters_slide_carries_is_not_counted_again(tmp_path):
    manuscript = samples.MANUSCRIPT + ["See https://cats.example/1 or scan the QR code."]
    report, paths = _run(tmp_path, decks=("grey",), manuscript=manuscript)
    assert report.fails == 0
    assert f"OK   {paths['grey']}: every address in the manuscript has a QR slide (3)" in report.lines


@pytest.mark.parametrize("title", ["QR code\u00a01.1", "QR  code 1.1"])
def test_a_qr_slide_title_is_matched_with_its_white_space_made_plain(tmp_path, title):
    grey = spoiled(slides(), 4, texts=[title, "https://cats.example/1"])
    report, paths = _run(tmp_path, decks=("grey",), grey=grey)
    assert report.fails == 0
    assert f"OK   {paths['grey']} slide 5, {title}: picture placed" in report.lines


def test_a_manuscript_with_no_address_and_a_deck_with_no_qr_slide_passes(tmp_path):
    manuscript = [samples.MANUSCRIPT[i] for i in (0, 2, 3, 4, 5, 7, 8, 9)]
    report, paths = _run(tmp_path, decks=("grey",), grey=slides()[:4], manuscript=manuscript)
    assert report.fails == 0
    assert f"OK   {paths['grey']}: every address in the manuscript has a QR slide (0)" in report.lines


# Raised digits that are no note reference are not dropped without a word.


def _raised_line(digits, shown):
    return (f"the manuscript's caption ends in a raised “{digits}” that is no note reference;"
            f" the slide has “{shown}”")


def _raised(report):
    return [line for line in report.lines if "raised" in line]


def _energy(tmp_path, mark, shown):
    manuscript = list(samples.MANUSCRIPT)
    manuscript[3] = "[A cat ignoring a sheepdog]"
    manuscript[8] = ["[Energy per m", ("2", mark), "]"]
    grey = spoiled(slides(), 2, texts=["Figure 2.1", shown, "Diagram by the author."])
    return _run(tmp_path, decks=("grey",), grey=grey, manuscript=manuscript)


@pytest.mark.parametrize("mark", ["superscript", "raised"])
@pytest.mark.parametrize("shown", ["Energy per m2", "Energy per m²", "Energy per m"])
def test_a_caption_ending_in_raised_digits_passes_with_them_or_without(tmp_path, mark, shown):
    report, paths = _energy(tmp_path, mark, shown)
    assert report.fails == 0
    assert _raised(report) == [
        f"NOTE {paths['grey']} slide 3, Figure 2.1: " + _raised_line("2", shown)
    ]


def test_a_caption_with_other_digits_than_the_raised_ones_fails(tmp_path):
    report, paths = _energy(tmp_path, "superscript", "Energy per m3")
    assert _fails(report) == [
        (f"FAIL {paths['grey']} slide 3, Figure 2.1: caption as in the manuscript: the slide"
         " lacks “Energy per m” (with or without the raised “2”)")
    ]


@pytest.mark.parametrize("mark", ["footnoteReference", "endnoteReference"])
def test_a_note_reference_is_dropped_without_a_note(tmp_path, mark):
    manuscript = list(samples.MANUSCRIPT)
    manuscript[3] = ["[A cat ignoring a sheepdog", ("3", mark), "]"]
    report, paths = _run(tmp_path, decks=("grey",), manuscript=manuscript)
    assert _manuscript_lines(report, paths, "NOTE") == ["2 figures, 2 addresses"]
    assert report.fails == 0


# A wrong address beside the right one is said.


def _others(report):
    return [line.split(": ", 2)[-1] for line in report.lines if "another address" in line]


def test_a_wrong_address_beside_the_right_one_is_noted(tmp_path):
    grey = spoiled(
        slides(), 4,
        notes="ALT TEXT: QR code linking to https://cats.example/10.\nhttps://cats.example/1",
    )
    report, paths = _run(tmp_path, decks=("grey",), grey=grey)
    assert report.fails == 0
    assert (f"NOTE {paths['grey']} slide 5, QR code 1.1: another address on the slide or in its"
            " notes: https://cats.example/10") in report.lines


@pytest.mark.parametrize(
    "shown",
    [
        "(https://cats.example/1).",
        "<https://cats.example/1>",
        "Address—https://cats.example/1—for all",
    ],
)
def test_the_right_address_with_punctuation_is_no_other_address(tmp_path, shown):
    grey = spoiled(
        slides(), 4, texts=["QR code 1.1", shown], notes=f"ALT TEXT: QR code linking to {shown}",
    )
    report, _ = _run(tmp_path, decks=("grey",), grey=grey)
    assert (report.fails, _others(report)) == (0, [])


def test_an_address_cut_short_with_an_ellipsis_is_not_the_address(tmp_path):
    grey = spoiled(slides(), 4, texts=["QR code 1.1", "https://cats.example/1…"])
    report, paths = _run(tmp_path, decks=("grey",), grey=grey)
    assert _fails(report) == [
        (f"FAIL {paths['grey']} slide 5, QR code 1.1: slide and notes carry chapter 1's address"
         " (https://cats.example/1): the slide lacks it")
    ]
    assert _others(report) == ["https://cats.example/1…"]


# A caption or credit counts only where it stands by itself.


@pytest.mark.parametrize(
    "caption, credit, lacking",
    [
        ("The herding loops", "Diagram by the author.", "caption"),
        ("The herding loop3", "Diagram by the author.", "caption"),
        ("The herding loop", "XDiagram by the author.", "credit line"),
    ],
)
def test_a_caption_inside_a_longer_one_fails(tmp_path, caption, credit, lacking):
    grey = spoiled(slides(), 2, texts=["Figure 2.1", caption, credit])
    report, paths = _run(tmp_path, decks=("grey",), grey=grey)
    wanted = "The herding loop" if lacking == "caption" else "Diagram by the author."
    assert _fails(report) == [
        (f"FAIL {paths['grey']} slide 3, Figure 2.1: {lacking} as in the manuscript:"
         f" the slide lacks “{wanted}”")
    ]


def test_a_caption_among_quotes_and_brackets_passes(tmp_path):
    grey = spoiled(
        slides(), 2, texts=["Figure 2.1", "(“The herding loop”)", "Diagram by the author."],
    )
    report, _ = _run(tmp_path, decks=("grey",), grey=grey)
    assert report.fails == 0


def _revenue(tmp_path, caption, shown):
    manuscript = list(samples.MANUSCRIPT)
    manuscript[8] = f"[{caption}]"
    grey = spoiled(slides(), 2, texts=["Figure 2.1", shown, "Diagram by the author."])
    report, _ = _run(tmp_path, decks=("grey",), grey=grey, manuscript=manuscript)
    return report


@pytest.mark.parametrize(
    "caption, shown",
    [
        ("Revenue in 2025", "Revenue in 2025–26"),
        ("Revenue in 2025", "Revenue in 2025/26"),
        ("Revenue in 2025", "Revenue in 2025,000"),
        ("Results for GPT-3", "Results for GPT-3.5"),
        ("Results for GPT-3", "Results for GPT-3-5"),
    ],
)
def test_a_caption_ending_in_a_number_does_not_pass_on_a_longer_number(tmp_path, caption, shown):
    assert _revenue(tmp_path, caption, shown).fails == 1


@pytest.mark.parametrize(
    "shown", ["Revenue in 2025.", "Revenue in 2025, by region", "Revenue in 2025 – 26 cats"],
)
def test_punctuation_after_a_captions_number_still_passes(tmp_path, shown):
    assert _revenue(tmp_path, "Revenue in 2025", shown).fails == 0


def test_an_address_cut_short_with_three_full_stops_is_not_the_address(tmp_path):
    grey = spoiled(slides(), 4, texts=["QR code 1.1", "https://cats.example/1..."])
    report, paths = _run(tmp_path, decks=("grey",), grey=grey)
    assert _fails(report) == [
        (f"FAIL {paths['grey']} slide 5, QR code 1.1: slide and notes carry chapter 1's address"
         " (https://cats.example/1): the slide lacks it")
    ]
    assert _others(report) == ["https://cats.example/1..."]


# A listed title that ends in a figure does not take in longer numbers.


def test_a_picture_slide_entry_ending_in_a_figure_leaves_longer_numbers_alone(tmp_path):
    grey = slides() + [{"texts": ["Table 2.10 - overview"], "notes": "none"}]
    report, _ = _run(tmp_path, decks=("grey",), grey=grey)
    assert _fails(report) == []
