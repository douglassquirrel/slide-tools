"""Finding a slide's pictures, fitting a new image into a frame, editing one picture's XML."""

import pytest

from slidetools.picture import PictureError, edit_picture, fit, picture_spans
from tests.deckkit import picture

SVG_EXT = "{96DAC541-7B7A-43D3-8B79-37D633B846F1}"


def test_fits_a_portrait_image_into_a_landscape_frame_centred_without_stretching():
    assert fit((1000, 2000, 4000, 2000), (300, 600)) == (2500, 2000, 1000, 2000)


def test_fits_a_landscape_image_into_a_portrait_frame():
    assert fit((0, 0, 2000, 4000), (800.0, 200.0)) == (0, 1750, 2000, 500)


def test_finds_each_picture_in_order_with_the_xml_around_it_untouched():
    xml = f"<p:spTree><p:sp/>{picture(2, 'rId2')}<p:grpSp>{picture(3, 'rId3')}</p:grpSp></p:spTree>"
    spans = picture_spans(xml)
    assert [xml[a:b] for a, b in spans] == [picture(2, "rId2"), picture(3, "rId3")]


def test_edits_only_the_blip_and_the_position_of_a_png_picture():
    old = picture(4, "rId2", x=100, y=200, cx=3000, cy=2000, descr="A cat")
    new, used = edit_picture(old, "rId9", None, (1100, 200, 1000, 2000))
    assert used == {"rId2"}
    assert new == old.replace('r:embed="rId2"', 'r:embed="rId9"').replace(
        '<a:off x="100" y="200"/><a:ext cx="3000" cy="2000"/>',
        '<a:off x="1100" y="200"/><a:ext cx="1000" cy="2000"/>',
    )


def test_an_svg_goes_in_with_the_png_fallback_as_the_blip_and_the_svg_as_its_extension():
    old = picture(4, "rId2")
    new, _ = edit_picture(old, "rId9", "rId10", (914400, 914400, 3657600, 2743200))
    assert (
        '<a:blip r:embed="rId9"><a:extLst><a:ext uri="' + SVG_EXT + '">'
        '<asvg:svgBlip xmlns:asvg="http://schemas.microsoft.com/office/drawing/2016/SVG/main"'
        ' r:embed="rId10"/></a:ext></a:extLst></a:blip>'
    ) in new
    assert new.replace(new[new.index("<a:blip"):new.index("</a:blip>") + 9], "") == old.replace(
        '<a:blip r:embed="rId2"/>', ""
    )


def test_replacing_an_svg_picture_drops_its_old_svg_and_keeps_other_extensions_and_effects():
    blip = (
        '<a:blip r:embed="rId2" cstate="print"><a:grayscl/><a:extLst>'
        '<a:ext uri="{28A0092B-C50C-407E-A947-70E740481C1C}"><a14:useLocalDpi val="0"/></a:ext>'
        f'<a:ext uri="{SVG_EXT}"><asvg:svgBlip r:embed="rId3"/></a:ext></a:extLst></a:blip>'
    )
    old = picture(4, "rId2").replace('<a:blip r:embed="rId2"/>', blip)
    new, used = edit_picture(old, "rId9", None, (914400, 914400, 3657600, 2743200))
    assert used == {"rId2", "rId3"}
    assert (
        '<a:blip r:embed="rId9" cstate="print"><a:grayscl/><a:extLst>'
        '<a:ext uri="{28A0092B-C50C-407E-A947-70E740481C1C}"><a14:useLocalDpi val="0"/></a:ext>'
        "</a:extLst></a:blip>"
    ) in new


def test_an_extension_list_left_empty_is_removed():
    blip = f'<a:blip r:embed="rId2"><a:extLst><a:ext uri="{SVG_EXT}"><asvg:svgBlip r:embed="rId3"/></a:ext></a:extLst></a:blip>'
    old = picture(4, "rId2").replace('<a:blip r:embed="rId2"/>', blip)
    new, _ = edit_picture(old, "rId9", None, (914400, 914400, 3657600, 2743200))
    assert '<a:blip r:embed="rId9"/>' in new and "extLst" not in new


def test_a_crop_on_the_old_picture_is_removed_and_rotation_kept():
    old = picture(4, "rId2", extra='<a:srcRect l="10" r="20"/>').replace(
        "<a:xfrm>", '<a:xfrm rot="5400000" flipH="1">'
    )
    new, _ = edit_picture(old, "rId9", None, (1, 2, 3, 4))
    assert "srcRect" not in new
    assert '<a:xfrm rot="5400000" flipH="1"><a:off x="1" y="2"/><a:ext cx="3" cy="4"/></a:xfrm>' in new


def test_refuses_a_linked_picture():
    old = picture(4, "rId2").replace('r:embed="rId2"', 'r:link="rId2"')
    with pytest.raises(PictureError) as raised:
        edit_picture(old, "rId9", None, (1, 2, 3, 4))
    assert str(raised.value) == "the picture is linked to a file outside the deck, not held in it"


def test_refuses_a_picture_with_no_position_of_its_own():
    old = picture(4, "rId2")
    start, end = old.index("<a:xfrm>"), old.index("</a:xfrm>") + len("</a:xfrm>")
    with pytest.raises(PictureError) as raised:
        edit_picture(old[:start] + old[end:], "rId9", None, (1, 2, 3, 4))
    assert str(raised.value) == (
        "the picture has no position of its own (it takes it from the slide's layout)"
    )


def test_an_svg_joins_an_extension_list_already_there():
    blip = (
        '<a:blip r:embed="rId2"><a:extLst><a:ext uri="{28A0092B-C50C-407E-A947-70E740481C1C}">'
        '<a14:useLocalDpi val="0"/></a:ext></a:extLst></a:blip>'
    )
    old = picture(4, "rId2").replace('<a:blip r:embed="rId2"/>', blip)
    new, _ = edit_picture(old, "rId9", "rId10", (1, 2, 3, 4))
    assert (
        '<a14:useLocalDpi val="0"/></a:ext><a:ext uri="' + SVG_EXT + '"><asvg:svgBlip'
    ) in new
    assert new.count("<a:extLst>") == 1
