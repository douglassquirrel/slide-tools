"""The check-deck settings file: what it may hold, and each way it can be wrong."""

import json

import pytest

from slidetools.settings import SettingsError, load_settings

GOOD = {
    "title": "A Made-Up Book",
    "figures": {
        "slide_title": r"^Figure ([\dIVX]+\.\d+)",
        "callout": r"\[Figure ([\dIVX]+\.\d+)\]",
        "caption": r"\[([^\]]+)\]",
        "credit": r"\[Credit: ([^\]]*)\]",
    },
    "qr": {"slide_title": r"^QR code (\d+)\.1", "address": r"See (https?://\S+?) or scan"},
    "picture_slides": ["Table II.1"],
    "alt_text": {"marker": "ALT TEXT:", "min_length": 20},
    "colour_words": ["greyscale", "colour"],
}


def _write(tmp_path, value):
    path = tmp_path / "s.json"
    path.write_text(value if isinstance(value, str) else json.dumps(value), encoding="utf-8")
    return path


def _refusal(tmp_path, value):
    path = _write(tmp_path, value)
    with pytest.raises(SettingsError) as raised:
        load_settings(path)
    return str(raised.value).replace(f"{path}: ", "")


def test_loads_a_complete_settings_file_with_the_defaults_filled_in(tmp_path):
    settings = load_settings(_write(tmp_path, GOOD))
    assert settings["figures"]["placeholders"] == []
    assert settings["qr"]["placeholders"] == []
    assert settings["alt_text"] == {"marker": "ALT TEXT:", "min_length": 20}
    assert settings["title"] == "A Made-Up Book"


def test_alt_text_defaults_to_the_marker_and_one_character(tmp_path):
    assert load_settings(_write(tmp_path, {}))["alt_text"] == {"marker": "ALT TEXT:", "min_length": 1}


def test_refuses_a_missing_settings_file(tmp_path):
    with pytest.raises(SettingsError) as raised:
        load_settings(tmp_path / "gone.json")
    assert str(raised.value) == f"{tmp_path / 'gone.json'}: no such file"


def test_refuses_a_file_that_is_not_json(tmp_path):
    assert _refusal(tmp_path, '{"title": ') == (
        "not valid JSON (line 1, column 11: Expecting value)"
    )


def test_refuses_json_that_is_not_an_object(tmp_path):
    assert _refusal(tmp_path, "[]") == "the settings must be a JSON object, {…}"


def test_refuses_an_unknown_key_naming_the_known_ones(tmp_path):
    assert _refusal(tmp_path, {"titel": "x"}) == (
        'unknown setting "titel" (known: alt_text, colour_words, figures, picture_slides, qr, title)'
    )


def test_refuses_an_unknown_key_inside_a_section(tmp_path):
    bad = dict(GOOD, qr=dict(GOOD["qr"], adress="x"))
    assert _refusal(tmp_path, bad) == (
        'unknown setting "qr.adress" (known: address, placeholders, slide_title)'
    )


def test_refuses_a_section_missing_a_pattern(tmp_path):
    figures = dict(GOOD["figures"])
    del figures["credit"]
    assert _refusal(tmp_path, dict(GOOD, figures=figures)) == 'figures needs "credit"'


def test_refuses_a_bad_regular_expression(tmp_path):
    bad = dict(GOOD, figures=dict(GOOD["figures"], callout=r"\[Figure ("))
    assert _refusal(tmp_path, bad).startswith(
        r'figures.callout is not a valid pattern ("\[Figure ("): missing ), unterminated subpattern'
    )


def test_refuses_a_pattern_without_the_group_it_needs(tmp_path):
    bad = dict(GOOD, qr=dict(GOOD["qr"], slide_title="^QR code"))
    assert _refusal(tmp_path, bad) == (
        "qr.slide_title needs a group in parentheses: the part of the match it keeps"
    )


def test_refuses_values_of_the_wrong_kind(tmp_path):
    assert _refusal(tmp_path, {"title": 3}) == "title must be text"
    assert _refusal(tmp_path, {"colour_words": "colour"}) == "colour_words must be a list of texts"
    assert _refusal(tmp_path, {"figures": []}) == "figures must be a JSON object, {…}"
    assert _refusal(tmp_path, {"alt_text": {"min_length": "20"}}) == (
        "alt_text.min_length must be a whole number, 0 or more"
    )
    assert _refusal(tmp_path, {"alt_text": {"min_length": True}}) == (
        "alt_text.min_length must be a whole number, 0 or more"
    )
    assert _refusal(tmp_path, {"title": ""}) == "title must not be empty"


def test_refuses_a_folder(tmp_path):
    with pytest.raises(SettingsError) as raised:
        load_settings(tmp_path)
    assert str(raised.value) == f"{tmp_path}: a folder, not a settings file"


def test_refuses_a_file_that_is_not_utf8(tmp_path):
    path = tmp_path / "s.json"
    path.write_bytes(b'{"title": "\xff"}')
    with pytest.raises(SettingsError) as raised:
        load_settings(path)
    assert str(raised.value) == f"{path}: not UTF-8 text"
