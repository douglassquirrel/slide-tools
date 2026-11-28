"""Knowing an image by its first bytes, and reading its size."""

import pytest

from slidetools.images import image_kind, image_size
from tests.deckkit import jpeg, png, svg, tiff


@pytest.mark.parametrize(
    "data, kind",
    [
        (png(), "png"),
        (jpeg(), "jpeg"),
        (tiff(), "tiff"),
        (tiff(big_endian=True), "tiff"),
        (svg(), "svg"),
        (svg(prolog=""), "svg"),
        (b"\xef\xbb\xbf" + svg(), "svg"),
        (b"GIF89a....", None),
        (b"<html><body/></html>", None),
        (b"", None),
    ],
)
def test_knows_an_image_by_its_first_bytes_not_its_name(data, kind):
    assert image_kind(data) == kind


@pytest.mark.parametrize(
    "data, size",
    [
        (png(3, 2), (3, 2)),
        (jpeg(640, 480), (640, 480)),
        (jpeg(300, 1200, progressive=True), (300, 1200)),
        (tiff(5, 7), (5, 7)),
        (tiff(70000, 3, long_values=True), (70000, 3)),
        (tiff(9, 4, big_endian=True), (9, 4)),
    ],
)
def test_reads_a_raster_images_size_in_pixels(data, size):
    assert image_size(data) == size


@pytest.mark.parametrize(
    "data, size",
    [
        (svg("800", "600"), (800.0, 600.0)),
        (svg("80px", "60px"), (80.0, 60.0)),
        (svg("2in", "1in"), (192.0, 96.0)),
        (svg("2.54cm", "25.4mm"), (96.0, 96.0)),
        (svg("72pt", "6pc"), (96.0, 96.0)),
        (svg(None, None, "0 0 400 100"), (400.0, 100.0)),
        (svg("100%", "100%", "0,0,40,30"), (40.0, 30.0)),
    ],
)
def test_reads_an_svgs_size_from_width_and_height_or_its_view_box(data, size):
    assert image_size(data) == size


@pytest.mark.parametrize(
    "data",
    [svg(None, None), svg("100%", "50%"), png()[:20], jpeg()[:10], tiff()[:12], b"<svg"],
)
def test_an_image_whose_size_cannot_be_read_has_none(data):
    assert image_size(data) is None
