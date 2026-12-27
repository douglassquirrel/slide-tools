"""How text is compared: NFC, white space, the colour words, alt text."""

import unicodedata

import pytest

from slidetools.text import alt_text, contains, set_aside

WORDS = ["greyscale", "grayscale", "colour", "color", "for print", "for the ebook"]


def test_contains_ignores_runs_of_white_space_and_line_breaks():
    assert contains("Figure 3.2\nBoyd’s   Observe-Orient\tloop", "Boyd’s Observe-Orient loop")


def test_contains_treats_nfc_and_nfd_spellings_as_the_same():
    nfd = unicodedata.normalize("NFD", "Café Müller")
    assert contains(f"A photo of {nfd}.", "Café Müller") and contains("Café Müller", nfd)


def test_contains_is_false_for_a_caption_differing_by_one_word():
    slide = "Boyd’s Observe-Orient-Decide-Act cycle"
    assert contains(slide, "Boyd’s Observe-Orient-Decide-Act cycle")
    assert not contains(slide, "Boyd’s Observe-Orient-Decide-Act loop")


def test_contains_is_false_for_empty_wanted_text():
    assert contains("anything", "thing") and not contains("anything", "  ")


def test_set_aside_makes_the_two_decks_wording_the_same():
    grey = "Art manuscript — greyscale, for print · 13 figures (greyscale)"
    colour = "Art manuscript — Colour, for the ebook · 13 figures (colour, for the ebook)"
    assert set_aside(grey, WORDS) == set_aside(colour, WORDS) == "Art manuscript — · 13 figures"


def test_set_aside_keeps_other_differences():
    assert set_aside("a red chart (greyscale)", WORDS) == "a red chart"
    assert set_aside("a blue chart (colour)", WORDS) == "a blue chart"


def test_set_aside_matches_whole_words_only():
    assert set_aside("colourful colour", WORDS) == "colourful"


def test_alt_text_is_what_follows_the_marker_on_its_line():
    notes = "Working note\nALT TEXT:  A loop of four boxes.  \nMore notes"
    assert alt_text(notes, "ALT TEXT:") == "A loop of four boxes."


def test_alt_text_is_none_without_the_marker():
    assert alt_text("A loop of four boxes.", "ALT TEXT:") is None


def test_set_aside_keeps_commas_unrelated_to_removed_words():
    assert set_aside("Cats, dogs (colour), birds, and fish", WORDS) == "Cats, dogs, birds, and fish"
    assert set_aside("Cats, dogs; birds, colour", WORDS) == "Cats, dogs; birds"


def test_each_removed_colour_word_can_account_for_one_comma():
    assert set_aside("Cats, greyscale, for print", WORDS) == "Cats"
    assert set_aside("Cats, greyscale, for print, and dogs", WORDS) == "Cats, and dogs"


def test_set_aside_keeps_parentheses_that_were_already_empty():
    assert set_aside("Cats (,) (colour)", WORDS) == "Cats (,)"
    assert set_aside(" Cats,   dogs () ", []) == "Cats, dogs ()"


def test_a_comma_beside_a_removed_word_in_a_list_goes_with_it():
    assert set_aside("grey, white and blue", ["grey"]) == "white and blue"


def test_a_removed_word_before_a_quotation_leaves_the_space():
    assert set_aside('say colour "cat"', WORDS) == set_aside('say "cat"', WORDS)


# One comma is left where one stood on each side.


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_decks_with_more_colour_words_in_one_than_the_other_read_the_same():
    grey = "Art manuscript, greyscale, 13 figures"
    colour = "Art manuscript, colour for the ebook, 13 figures"
    assert set_aside(grey, WORDS) == set_aside(colour, WORDS) == "Art manuscript, 13 figures"
