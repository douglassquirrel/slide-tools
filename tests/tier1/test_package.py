"""Editing a deck's relationships and content types as text, and naming new media."""

import pytest

from slidetools.package import (
    add_relationship,
    ensure_default,
    new_media_name,
    next_rid,
    remove_relationship,
)

RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="t/notesSlide" Target="../notesSlides/notesSlide1.xml"/>'
    '<Relationship Id="rId12" Type="t/image" Target="../media/image3.png"/>'
    "</Relationships>"
)
IMAGE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"


def test_the_next_relationship_id_is_one_past_the_highest():
    assert next_rid(RELS) == "rId13"
    assert next_rid(RELS, also=["rId13"]) == "rId14"


def test_adds_a_relationship_at_the_end_leaving_the_rest_as_it_was():
    out = add_relationship(RELS, "rId13", IMAGE, "../media/image9.svg")
    assert out == RELS.replace(
        "</Relationships>",
        f'<Relationship Id="rId13" Type="{IMAGE}" Target="../media/image9.svg"/></Relationships>',
    )


def test_removes_one_relationship_by_id_only():
    out = remove_relationship(RELS, "rId12")
    assert out == RELS.replace('<Relationship Id="rId12" Type="t/image" Target="../media/image3.png"/>', "")
    assert remove_relationship(RELS, "rId1") == RELS.replace(
        '<Relationship Id="rId1" Type="t/notesSlide" Target="../notesSlides/notesSlide1.xml"/>', ""
    )


def test_ensure_default_adds_a_type_only_for_an_extension_not_yet_known():
    types = '<Types xmlns="x"><Default Extension="PNG" ContentType="image/png"/></Types>'
    assert ensure_default(types, "png", "image/png") == types
    assert ensure_default(types, "svg", "image/svg+xml") == types.replace(
        "</Types>", '<Default Extension="svg" ContentType="image/svg+xml"/></Types>'
    )


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_new_media_name_counts_images_named_with_capitals():
    assert new_media_name(["ppt/media/Image3.PNG"], "png") == "ppt/media/image4.png"


def test_a_new_media_name_is_one_past_the_highest_image_number():
    names = ["ppt/media/image1.png", "ppt/media/image12.jpeg", "ppt/media/media3.mp4", "ppt/slides/slide1.xml"]
    assert new_media_name(names, "svg") == "ppt/media/image13.svg"
    assert new_media_name(names + ["ppt/media/image13.svg"], "png") == "ppt/media/image14.png"
    assert new_media_name([], "png") == "ppt/media/image1.png"
