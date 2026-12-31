"""replace-picture as a user runs it, against a stand-in rsvg-convert: what it writes, what it
prints, what it refuses, and what it never does."""

import errno
import hashlib
import json
import os
import signal
import subprocess
import sys
import unicodedata
import zipfile
from pathlib import Path

import pytest

from slidetools import replace_picture as command
from slidetools.deck import read_deck
from slidetools.replace_picture import main
from tests.deckkit import deck_parts, jpeg, picture, picture_group, png, svg, tiff, write_zip

ROOT = Path(__file__).resolve().parents[2]
PROGRAM = ROOT / "replace-picture"
SVG_EXT = "{96DAC541-7B7A-43D3-8B79-37D633B846F1}"
SVG_NS = "http://schemas.microsoft.com/office/drawing/2016/SVG/main"

SLIDES = [
    {"texts": ["Herding Cats"], "notes": "Cover"},
    {"texts": ["Figure 1.1", "A cat"], "pictures": 1, "notes": "ALT TEXT: A cat, sitting."},
    {"texts": ["Figure 1.10", "Another cat"], "pictures": 1, "notes": "ALT TEXT: Another cat."},
    {"texts": ["Two pictures"], "pictures": 2, "notes": "ALT TEXT: Two cats."},
    {"texts": ["No picture"], "notes": "Nothing"},
]


def _deck(folder, parts=None):
    folder.mkdir(parents=True, exist_ok=True)
    return write_zip(folder / "deck.pptx", parts or deck_parts(SLIDES))


def _parts(path):
    with zipfile.ZipFile(path) as archive:
        return {info.filename: archive.read(info) for info in archive.infolist()}


def _names(path):
    with zipfile.ZipFile(path) as archive:
        return archive.namelist()


def _run(capsys, *argv):
    code = main([str(a) for a in argv])
    out, err = capsys.readouterr()
    return code, out, err


@pytest.fixture
def book(tmp_path):
    """A deck, an SVG, its PNG fallback, a JPEG and a TIFF, in one folder."""
    folder = tmp_path / "work"
    deck = _deck(folder)
    files = {"deck": deck, "out": folder / "new.pptx"}
    for name, data in (
        ("svg", svg("800", "600")),
        ("fallback", png(40, 30)),
        ("jpeg", jpeg(300, 600)),
        ("tiff", tiff(1200, 900)),
        ("gif", b"GIF89a not really"),
    ):
        files[name] = folder / f"image.{name}"
        files[name].write_bytes(data)
    return files


def _unchanged_apart_from(old, new, changed, removed, added):
    """Every part of `old` but `changed` and `removed` is in `new` with the same bytes and in
    the same order, and `new` has exactly the parts `added` besides."""
    old_parts, new_parts = _parts(old), _parts(new)
    kept = [n for n in _names(old) if n not in removed]
    assert _names(new) == kept + added
    for name in kept:
        if name not in changed:
            assert new_parts[name] == old_parts[name], name
    return old_parts, new_parts


def test_puts_an_svg_with_its_fallback_in_place_of_a_png_changing_nothing_else(book, capsys):
    code, out, err = _run(
        capsys, book["deck"], "--slide", 2, "--image", book["svg"], "--fallback", book["fallback"],
        "--out", book["out"],
    )
    assert (code, err) == (0, "")
    old, new = _unchanged_apart_from(
        book["deck"],
        book["out"],
        changed={"[Content_Types].xml", "ppt/slides/slide2.xml", "ppt/slides/_rels/slide2.xml.rels"},
        removed={"ppt/media/image1.png"},
        added=["ppt/media/image5.png", "ppt/media/image6.svg"],
    )
    assert new["ppt/media/image5.png"] == book["fallback"].read_bytes()
    assert new["ppt/media/image6.svg"] == book["svg"].read_bytes()
    slide = new["ppt/slides/slide2.xml"].decode()
    assert (
        f'<a:blip r:embed="rId11"><a:extLst><a:ext uri="{SVG_EXT}"><asvg:svgBlip xmlns:asvg="{SVG_NS}"'
        ' r:embed="rId12"/></a:ext></a:extLst></a:blip>'
    ) in slide
    assert slide.replace(slide[slide.index("<a:blip"):slide.index("</a:blip>") + 9], "") == (
        old["ppt/slides/slide2.xml"].decode().replace('<a:blip r:embed="rId10"/>', "")
    )
    rels = new["ppt/slides/_rels/slide2.xml.rels"].decode()
    assert 'Id="rId10"' not in rels
    assert 'Id="rId11" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/image5.png"' in rels
    assert 'Id="rId12" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/image6.svg"' in rels
    assert '<Default Extension="svg" ContentType="image/svg+xml"/>' in new["[Content_Types].xml"].decode()
    assert out.splitlines() == [
        f"Deck {book['deck']}: slide 2 (“Figure 1.1”), picture 1 of 1 (ppt/media/image1.png)",
        "Old frame: 10.16 × 7.62 cm at 2.54, 2.54 cm",
        f"New image: {book['svg']} (SVG, 800 × 600), PNG fallback {book['fallback']} (40 × 30 px)",
        "Placed: 10.16 × 7.62 cm at 2.54, 2.54 cm, fitted inside the old frame",
        "Dropped ppt/media/image1.png: nothing else in the deck uses it",
        f"Wrote {book['out']}",
    ]


def test_renders_the_fallback_with_rsvg_convert_at_300_dpi_when_none_is_given(book, capsys, stubs):
    code, out, _ = _run(capsys, book["deck"], "--slide", 2, "--image", book["svg"], "--out", book["out"])
    assert code == 0
    [call] = stubs.calls("rsvg-convert")
    assert call[:8] == ["-w", "1200", "-h", "900", "-a", "-f", "png", "-o"]
    assert call[8].endswith("/fallback.png") and call[9] == str(book["svg"].resolve())
    assert _parts(book["out"])["ppt/media/image5.png"] == png(12, 9)
    assert "PNG fallback rendered by rsvg-convert (12 × 9 px)" in out


def test_an_image_whose_name_starts_with_a_dash_reaches_the_renderer_as_a_full_path(
    book, capsys, stubs, monkeypatch
):
    monkeypatch.chdir(book["svg"].parent)
    os.rename(book["svg"], "-x.svg")
    code, _, _ = _run(capsys, book["deck"], "--slide", 2, "--image=-x.svg", "--out", book["out"])
    assert code == 0
    assert stubs.calls("rsvg-convert")[0][-1] == str(book["svg"].parent.resolve() / "-x.svg")


def test_refuses_an_svg_with_no_fallback_and_no_renderer_naming_both_ways_out(book, capsys, no_renderer):
    code, out, err = _run(capsys, book["deck"], "--slide", 2, "--image", book["svg"], "--out", book["out"])
    assert (code, out) == (1, "")
    assert err == (
        "replace-picture: an SVG needs a PNG fallback for programs that cannot show SVG: give one"
        " with --fallback PNG, or install rsvg-convert to make it (brew install librsvg)\n"
    )
    assert not book["out"].exists()


def test_refuses_when_the_renderer_fails_and_writes_nothing(book, capsys, stubs):
    stubs.answer("rsvg-convert", "exit", 1)
    stubs.answer("rsvg-convert", "stderr", "Error reading SVG: XML parse error\nmore\n")
    code, _, err = _run(capsys, book["deck"], "--slide", 2, "--image", book["svg"], "--out", book["out"])
    assert code == 1
    assert err == (
        "replace-picture: rsvg-convert could not make the PNG fallback (exit 1: Error reading SVG:"
        " XML parse error); give one with --fallback PNG\n"
    )
    assert sorted(p.name for p in book["out"].parent.iterdir()) == sorted(
        ["deck.pptx", "image.svg", "image.fallback", "image.jpeg", "image.tiff", "image.gif"]
    )


def test_refuses_when_the_renderer_takes_too_long(book, capsys, stubs, monkeypatch):
    monkeypatch.setattr(command, "RENDER_SECONDS", 0.2)
    stubs.answer("rsvg-convert", "hang", "")
    code, _, err = _run(capsys, book["deck"], "--slide", 2, "--image", book["svg"], "--out", book["out"])
    assert code == 1
    assert err == (
        "replace-picture: rsvg-convert took longer than 0.2 seconds to make the PNG fallback and"
        " was stopped; give one with --fallback PNG\n"
    )
    assert not book["out"].exists()


def test_refuses_when_the_renderer_makes_something_that_is_not_a_png(book, capsys, stubs):
    stubs.answer("rsvg-convert", "png", b"not a png")
    code, _, err = _run(capsys, book["deck"], "--slide", 2, "--image", book["svg"], "--out", book["out"])
    assert (code, err) == (
        1, "replace-picture: rsvg-convert did not make a PNG; give one with --fallback PNG\n"
    )


def test_fits_a_portrait_jpeg_into_a_landscape_frame_and_gives_its_dpi(book, capsys):
    code, out, _ = _run(capsys, book["deck"], "--title", "Figure 1.1", "--image", book["jpeg"], "--out", book["out"])
    assert code == 0
    slide = _parts(book["out"])["ppt/slides/slide2.xml"].decode()
    assert '<a:off x="2057400" y="914400"/><a:ext cx="1371600" cy="2743200"/>' in slide
    assert f"New image: {book['jpeg']} (JPEG, 300 × 600 px, 200 dpi at the placed size)" in out
    assert "Placed: 3.81 × 7.62 cm at 5.72, 2.54 cm, fitted inside the old frame" in out
    assert '<Default Extension="jpeg" ContentType="image/jpeg"/>' in _parts(book["out"])[
        "[Content_Types].xml"
    ].decode()


def test_puts_in_a_tiff_with_its_content_type(book, capsys):
    code, _, _ = _run(capsys, book["deck"], "--slide", 3, "--image", book["tiff"], "--out", book["out"])
    assert code == 0
    parts = _parts(book["out"])
    assert parts["ppt/media/image5.tiff"] == book["tiff"].read_bytes()
    assert '<Default Extension="tiff" ContentType="image/tiff"/>' in parts["[Content_Types].xml"].decode()


def test_the_new_deck_reads_back_with_the_same_slides_text_and_notes(book, capsys):
    _run(capsys, book["deck"], "--slide", 2, "--image", book["svg"], "--fallback", book["fallback"], "--out", book["out"])
    old, new = read_deck(book["deck"]), read_deck(book["out"])
    assert [(s.text, s.notes, s.pictures) for s in new.slides] == [
        (s.text, s.notes, s.pictures) for s in old.slides
    ]


def test_with_two_pictures_picture_k_replaces_only_the_kth(book, capsys):
    code, _, _ = _run(capsys, book["deck"], "--slide", 4, "--picture", 2, "--image", book["jpeg"], "--out", book["out"])
    assert code == 0
    slide = _parts(book["out"])["ppt/slides/slide4.xml"].decode()
    second = slide.split("</p:pic>")[1]
    assert picture(3, "rId10") in slide
    assert 'r:embed="rId12"' in second and 'r:embed="rId11"' not in slide
    assert 'Id="rId11"' not in _parts(book["out"])["ppt/slides/_rels/slide4.xml.rels"].decode()


@pytest.mark.parametrize(
    "argv, message",
    [
        (["--slide", "5"], "slide 5 (“No picture”) has no picture"),
        (["--slide", "4"], "slide 4 (“Two pictures”) has 2 pictures: say which with --picture 1 to 2"),
        (["--slide", "4", "--picture", "3"], "slide 4 (“Two pictures”) has 2 pictures, not 3"),
        (["--slide", "9"], "the deck has 5 slides, not 9"),
        (["--title", "Figure 1"], "2 slides have titles starting “Figure 1”: 2, 3; use --slide"),
        (["--title", "Figure 9"], "no slide has a title starting “Figure 9”"),
    ],
)
def test_refuses_when_the_slide_or_picture_is_not_exactly_one(book, capsys, argv, message):
    code, out, err = _run(capsys, book["deck"], *argv, "--image", book["jpeg"], "--out", book["out"])
    assert (code, out, err) == (1, "", f"replace-picture: {message}\n")
    assert not book["out"].exists()


def test_an_exact_title_wins_over_titles_that_only_start_with_it(book, capsys):
    code, out, _ = _run(capsys, book["deck"], "--title", "Figure 1.1", "--image", book["jpeg"], "--out", book["out"])
    assert code == 0 and "slide 2 (“Figure 1.1”)" in out


def test_never_writes_over_an_existing_file_or_the_deck(book, capsys):
    book["out"].write_bytes(b"precious")
    code, _, err = _run(capsys, book["deck"], "--slide", 2, "--image", book["jpeg"], "--out", book["out"])
    assert (code, err) == (1, f"replace-picture: {book['out']} already exists: give a new name with --out\n")
    assert book["out"].read_bytes() == b"precious"
    before = hashlib.sha256(book["deck"].read_bytes()).hexdigest()
    code, _, err = _run(capsys, book["deck"], "--slide", 2, "--image", book["jpeg"], "--out", book["deck"])
    assert code == 1 and "already exists" in err
    assert hashlib.sha256(book["deck"].read_bytes()).hexdigest() == before


def test_refuses_an_out_file_in_a_folder_that_does_not_exist(book, capsys):
    out = book["out"].parent / "no such folder" / "new.pptx"
    code, _, err = _run(capsys, book["deck"], "--slide", 2, "--image", book["jpeg"], "--out", out)
    assert (code, err) == (1, f"replace-picture: {out.parent}: no such folder for --out\n")


def test_leaves_the_deck_and_the_images_as_they_were(book, capsys, stubs):
    def digests():
        return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in book["deck"].parent.iterdir()}

    before = digests()
    _run(capsys, book["deck"], "--slide", 2, "--image", book["svg"], "--out", book["out"])
    after = digests()
    del after["new.pptx"]
    assert after == before


def test_dry_run_says_what_it_would_do_and_writes_and_renders_nothing(book, capsys, stubs):
    before = sorted(book["deck"].parent.iterdir())
    code, out, _ = _run(capsys, book["deck"], "--slide", 2, "--image", book["svg"], "--out", book["out"], "--dry-run")
    assert code == 0
    assert sorted(book["deck"].parent.iterdir()) == before
    assert stubs.calls("rsvg-convert") == []
    assert out.splitlines()[2:] == [
        (f"New image: {book['svg']} (SVG, 800 × 600), PNG fallback to be rendered by rsvg-convert"
        " at 1200 × 900 px"),
        "Placed: 10.16 × 7.62 cm at 2.54, 2.54 cm, fitted inside the old frame",
        "Would drop ppt/media/image1.png: nothing else in the deck uses it",
        f"Dry run: nothing written; would write {book['out']}",
    ]


def test_dry_run_still_refuses_an_svg_when_there_is_no_way_to_a_fallback(book, capsys, no_renderer):
    code, _, err = _run(capsys, book["deck"], "--slide", 2, "--image", book["svg"], "--out", book["out"], "--dry-run")
    assert code == 1 and "brew install librsvg" in err


def test_keeps_an_old_image_another_slide_still_uses(tmp_path, capsys):
    parts = deck_parts(SLIDES)
    rels = parts["ppt/slides/_rels/slide3.xml.rels"].decode().replace("image2.png", "image1.png")
    parts["ppt/slides/_rels/slide3.xml.rels"] = rels.encode()
    deck = _deck(tmp_path / "w", parts)
    (tmp_path / "w" / "a.jpeg").write_bytes(jpeg())
    code, out, _ = _run(capsys, deck, "--slide", 2, "--image", tmp_path / "w" / "a.jpeg", "--out", tmp_path / "w" / "n.pptx")
    assert code == 0
    assert "ppt/media/image1.png" in _names(tmp_path / "w" / "n.pptx")
    assert "Kept ppt/media/image1.png: another part of the deck uses it" in out


def test_replacing_an_svg_picture_drops_the_old_svg_and_its_fallback(tmp_path, capsys):
    slides = [dict(SLIDES[1], picture_xml=picture(4, "rId10").replace(
        '<a:blip r:embed="rId10"/>',
        f'<a:blip r:embed="rId10"><a:extLst><a:ext uri="{SVG_EXT}"><asvg:svgBlip xmlns:asvg="{SVG_NS}"'
        ' r:embed="rId11"/></a:ext></a:extLst></a:blip>',
    ), rels=[("rId10", "image", "../media/image1.png"), ("rId11", "image", "../media/image2.svg")])]
    parts = deck_parts(slides)
    parts["ppt/media/image1.png"] = png()
    parts["ppt/media/image2.svg"] = svg()
    deck = _deck(tmp_path / "w", parts)
    (tmp_path / "w" / "a.jpeg").write_bytes(jpeg())
    code, _out, _ = _run(capsys, deck, "--slide", 1, "--image", tmp_path / "w" / "a.jpeg", "--out", tmp_path / "w" / "n.pptx")
    assert code == 0
    names = _names(tmp_path / "w" / "n.pptx")
    assert "ppt/media/image1.png" not in names and "ppt/media/image2.svg" not in names
    rels = _parts(tmp_path / "w" / "n.pptx")["ppt/slides/_rels/slide1.xml.rels"].decode()
    assert 'Id="rId10"' not in rels and 'Id="rId11"' not in rels
    assert "svgBlip" not in _parts(tmp_path / "w" / "n.pptx")["ppt/slides/slide1.xml"].decode()


def test_refuses_a_linked_picture(tmp_path, capsys):
    parts = deck_parts(SLIDES)
    slide = parts["ppt/slides/slide2.xml"].decode().replace('r:embed="rId10"', 'r:link="rId10"')
    parts["ppt/slides/slide2.xml"] = slide.encode()
    deck = _deck(tmp_path / "w", parts)
    (tmp_path / "w" / "a.jpeg").write_bytes(jpeg())
    code, _, err = _run(capsys, deck, "--slide", 2, "--image", tmp_path / "w" / "a.jpeg", "--out", tmp_path / "w" / "n.pptx")
    assert (code, err) == (
        1, ("replace-picture: slide 2, picture 1: the picture is linked to a file outside the deck,"
        " not held in it\n")
    )


def test_refuses_a_slide_whose_xml_uses_other_prefixes(tmp_path, capsys):
    parts = deck_parts(SLIDES)
    xml = parts["ppt/slides/slide2.xml"]
    parts["ppt/slides/slide2.xml"] = (
        xml.replace(b'xmlns:a="', b'xmlns:d="').replace(b"<a:", b"<d:").replace(b"</a:", b"</d:")
    )
    deck = _deck(tmp_path / "w", parts)
    (tmp_path / "w" / "a.jpeg").write_bytes(jpeg())
    code, _, err = _run(capsys, deck, "--slide", 2, "--image", tmp_path / "w" / "a.jpeg", "--out", tmp_path / "w" / "n.pptx")
    assert code == 1 and "uses XML prefixes this command does not edit" in err


@pytest.mark.parametrize(
    "image, message",
    [
        ("gif", "{gif}: not a PNG, JPEG, TIFF or SVG image"),
        ("missing", "{missing}: no such file"),
    ],
)
def test_refuses_an_image_it_cannot_use(book, capsys, image, message):
    book["missing"] = book["deck"].parent / "gone.png"
    code, _, err = _run(capsys, book["deck"], "--slide", 2, "--image", book[image], "--out", book["out"])
    assert (code, err) == (1, "replace-picture: " + message.format(**book) + "\n")


def test_refuses_an_image_whose_size_cannot_be_read(book, capsys):
    book["svg"].write_bytes(svg(None, None))
    code, _, err = _run(capsys, book["deck"], "--slide", 2, "--image", book["svg"], "--fallback", book["fallback"], "--out", book["out"])
    assert (code, err) == (1, f"replace-picture: {book['svg']}: cannot read the image's size\n")


def test_refuses_a_fallback_that_is_not_a_png(book, capsys):
    code, _, err = _run(capsys, book["deck"], "--slide", 2, "--image", book["svg"], "--fallback", book["jpeg"], "--out", book["out"])
    assert (code, err) == (1, f"replace-picture: {book['jpeg']}: the fallback must be a PNG image\n")


def test_refuses_a_missing_deck_or_one_that_is_not_a_deck(book, capsys):
    code, _, err = _run(capsys, book["deck"].parent / "gone.pptx", "--slide", 2, "--image", book["jpeg"], "--out", book["out"])
    assert (code, err) == (1, f"replace-picture: {book['deck'].parent / 'gone.pptx'}: no such file\n")
    code, _, err = _run(capsys, book["gif"], "--slide", 2, "--image", book["jpeg"], "--out", book["out"])
    assert (code, err) == (1, f"replace-picture: {book['gif']}: not a PowerPoint deck (it is not a zip archive)\n")


@pytest.mark.parametrize(
    "argv, wanted",
    [
        (["d.pptx", "--image", "i.png", "--out", "n.pptx"], "one of the arguments --slide --title is required"),
        (["d.pptx", "--slide", "1", "--title", "x", "--image", "i.png", "--out", "n.pptx"], "not allowed with"),
        (["d.pptx", "--slide", "0", "--image", "i.png", "--out", "n.pptx"], "--slide: must be 1 or more"),
        (["d.pptx", "--slide", "1", "--picture", "0", "--image", "i.png", "--out", "n.pptx"], "--picture: must be 1 or more"),
        (["d.pptx", "--slide", "one", "--image", "i.png", "--out", "n.pptx"], "--slide: must be 1 or more"),
        (["d.pptx", "--slide", "1", "--image", "i.png"], "the following arguments are required: --out"),
    ],
)
def test_bad_arguments_exit_2_with_usage(capsys, argv, wanted):
    code, out, err = _run(capsys, *argv)
    assert (code, out) == (2, "")
    assert err.startswith("usage: replace-picture") and wanted in err


def test_a_fallback_for_an_image_that_is_not_an_svg_is_a_bad_argument(book, capsys):
    code, _, err = _run(capsys, book["deck"], "--slide", 2, "--image", book["jpeg"], "--fallback", book["fallback"], "--out", book["out"])
    assert (code, err) == (2, "replace-picture: --fallback is only for an SVG image\n")


def test_help_says_what_it_does(capsys):
    code, out, _ = _run(capsys, "--help")
    assert code == 0 and out.startswith("usage: replace-picture")
    assert "never over DECK.pptx or any existing file" in " ".join(out.split())


def test_a_failure_while_putting_the_file_in_place_leaves_nothing_behind(book, capsys, monkeypatch):
    def taken(source, target):
        raise FileExistsError(target)

    monkeypatch.setattr(command.os, "link", taken)
    code, _, err = _run(capsys, book["deck"], "--slide", 2, "--image", book["jpeg"], "--out", book["out"])
    assert (code, err) == (1, f"replace-picture: {book['out']} already exists: give a new name with --out\n")
    assert sorted(p.name for p in book["out"].parent.iterdir()) == sorted(
        ["deck.pptx", "image.svg", "image.fallback", "image.jpeg", "image.tiff", "image.gif"]
    )


def test_where_hard_links_are_not_allowed_it_still_writes_only_a_new_file(book, capsys, monkeypatch):
    def refused(source, target):
        raise PermissionError(target)

    monkeypatch.setattr(command.os, "link", refused)
    code, _, _ = _run(capsys, book["deck"], "--slide", 2, "--image", book["jpeg"], "--out", book["out"])
    assert code == 0
    assert sorted(p.name for p in book["out"].parent.iterdir()) == sorted(
        ["deck.pptx", "image.svg", "image.fallback", "image.jpeg", "image.tiff", "image.gif", "new.pptx"]
    )
    assert read_deck(book["out"]).slides[1].pictures == 1


def test_odd_file_names_are_data(book, capsys, stubs):
    odd = book["svg"].parent / unicodedata.normalize("NFD", 'Café "$HOME" `x` \\ <script>\n.svg')
    os.rename(book["svg"], odd)
    out_file = book["out"].parent / "new $(touch pwned) ’.pptx"
    code, _out, _ = _run(capsys, book["deck"], "--slide", 2, "--image", odd, "--out", out_file)
    assert code == 0 and out_file.exists()
    assert not (book["out"].parent / "pwned").exists() and not Path("pwned").exists()
    assert stubs.calls("rsvg-convert")[0][-2:] == str(odd.resolve()).split("\n")


def _program(*argv, cwd, env=None):
    return subprocess.run(
        [sys.executable, str(PROGRAM), *map(str, argv)], check=False, capture_output=True,
        text=True, cwd=cwd, env=env or {"PATH": "/usr/bin:/bin", "HOME": str(cwd)},
    )


def test_runs_as_a_program_and_writes_the_new_deck(book):
    done = _program(book["deck"], "--slide", 2, "--image", book["jpeg"], "--out", book["out"], cwd=book["deck"].parent)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout.splitlines()[-1] == f"Wrote {book['out']}"


def test_runs_as_a_program_and_refuses_without_a_traceback(tmp_path):
    done = _program("gone.pptx", "--slide", 1, "--image", "x.png", "--out", "n.pptx", cwd=tmp_path)
    assert (done.returncode, done.stdout, done.stderr) == (1, "", "replace-picture: gone.pptx: no such file\n")


def test_the_program_file_starts_with_the_env_python_line_and_is_executable():
    assert PROGRAM.read_text().startswith("#!/usr/bin/env python3\n")
    assert os.access(PROGRAM, os.X_OK)


def test_refuses_a_picture_with_no_position_of_its_own(tmp_path, capsys):
    parts = deck_parts(SLIDES)
    xml = parts["ppt/slides/slide2.xml"].decode()
    start, end = xml.index("<a:xfrm>"), xml.index("</a:xfrm>") + len("</a:xfrm>")
    parts["ppt/slides/slide2.xml"] = (xml[:start] + xml[end:]).encode()
    deck = _deck(tmp_path / "w", parts)
    (tmp_path / "w" / "a.jpeg").write_bytes(jpeg())
    code, _, err = _run(capsys, deck, "--slide", 2, "--image", tmp_path / "w" / "a.jpeg", "--out", tmp_path / "w" / "n.pptx")
    assert (code, err) == (
        1, ("replace-picture: slide 2, picture 1: the picture has no position of its own (it takes"
        " it from the slide's layout)\n")
    )


def test_an_old_image_missing_from_the_deck_is_neither_dropped_nor_kept(tmp_path, capsys):
    parts = deck_parts(SLIDES)
    del parts["ppt/media/image1.png"]
    deck = _deck(tmp_path / "w", parts)
    (tmp_path / "w" / "a.jpeg").write_bytes(jpeg())
    code, out, _ = _run(capsys, deck, "--slide", 2, "--image", tmp_path / "w" / "a.jpeg", "--out", tmp_path / "w" / "n.pptx")
    assert code == 0 and "Dropped" not in out and "Kept" not in out


def test_a_png_into_a_deck_that_knows_png_leaves_the_content_types_as_they_were(book, capsys):
    code, _, _ = _run(capsys, book["deck"], "--slide", 2, "--image", book["fallback"], "--out", book["out"])
    assert code == 0
    assert _parts(book["out"])["[Content_Types].xml"] == _parts(book["deck"])["[Content_Types].xml"]


def test_refuses_an_image_that_is_a_folder(book, capsys):
    code, _, err = _run(capsys, book["deck"], "--slide", 2, "--image", book["deck"].parent, "--out", book["out"])
    assert (code, err) == (1, f"replace-picture: {book['deck'].parent}: a folder, not an image\n")


def test_a_title_start_matching_one_slide_finds_it(book, capsys):
    code, out, _ = _run(capsys, book["deck"], "--title", "Two", "--picture", 1, "--image", book["jpeg"], "--out", book["out"])
    assert code == 0 and "slide 4 (“Two pictures”), picture 1 of 2" in out


def test_a_hyperlink_on_the_slide_is_kept(tmp_path, capsys):
    parts = deck_parts(SLIDES)
    rels = parts["ppt/slides/_rels/slide2.xml.rels"].decode().replace(
        "</Relationships>",
        '<Relationship Id="rId5" Type="x/hyperlink" Target="https://a.example/" TargetMode="External"/>'
        "</Relationships>",
    )
    parts["ppt/slides/_rels/slide2.xml.rels"] = rels.encode()
    deck = _deck(tmp_path / "w", parts)
    (tmp_path / "w" / "a.jpeg").write_bytes(jpeg())
    code, _, _ = _run(capsys, deck, "--slide", 2, "--image", tmp_path / "w" / "a.jpeg", "--out", tmp_path / "w" / "n.pptx")
    assert code == 0
    assert 'Id="rId5"' in _parts(tmp_path / "w" / "n.pptx")["ppt/slides/_rels/slide2.xml.rels"].decode()


def test_refuses_when_the_renderer_cannot_be_started(book, capsys, stubs, monkeypatch):
    def cannot(*args, **kwargs):
        raise PermissionError("Permission denied")

    monkeypatch.setattr(command.subprocess, "run", cannot)
    code, _, err = _run(capsys, book["deck"], "--slide", 2, "--image", book["svg"], "--out", book["out"])
    assert (code, err) == (
        1, ("replace-picture: rsvg-convert could not be run (Permission denied); give one with"
        " --fallback PNG\n")
    )


def test_refuses_when_the_renderer_succeeds_but_writes_no_file(book, capsys, stubs, monkeypatch):
    monkeypatch.setattr(
        command.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, b"", b"")
    )
    code, _, err = _run(capsys, book["deck"], "--slide", 2, "--image", book["svg"], "--out", book["out"])
    assert (code, err) == (
        1, "replace-picture: rsvg-convert did not make a PNG; give one with --fallback PNG\n"
    )


def test_where_hard_links_are_not_allowed_a_file_appearing_meanwhile_is_not_written_over(
    book, capsys, monkeypatch
):
    def appears(source, target):
        Path(target).write_bytes(b"someone else's")
        raise PermissionError(target)

    monkeypatch.setattr(command.os, "link", appears)
    code, _, err = _run(capsys, book["deck"], "--slide", 2, "--image", book["jpeg"], "--out", book["out"])
    assert (code, err) == (1, f"replace-picture: {book['out']} already exists: give a new name with --out\n")
    assert book["out"].read_bytes() == b"someone else's"
    assert not [p for p in book["out"].parent.iterdir() if p.name.startswith(".replace-picture-")]


def test_an_external_link_that_looks_like_the_old_image_does_not_keep_it(tmp_path, capsys):
    parts = deck_parts(SLIDES)
    rels = parts["ppt/slides/_rels/slide5.xml.rels"].decode().replace(
        "</Relationships>",
        '<Relationship Id="rId7" Type="x/image" Target="../media/image1.png" TargetMode="External"/>'
        "</Relationships>",
    )
    parts["ppt/slides/_rels/slide5.xml.rels"] = rels.encode()
    deck = _deck(tmp_path / "w", parts)
    (tmp_path / "w" / "a.jpeg").write_bytes(jpeg())
    code, out, _ = _run(capsys, deck, "--slide", 2, "--image", tmp_path / "w" / "a.jpeg", "--out", tmp_path / "w" / "n.pptx")
    assert code == 0
    assert "Dropped ppt/media/image1.png: nothing else in the deck uses it" in out


@pytest.mark.parametrize("absolute_on_replaced_slide", [False, True])
def test_an_absolute_and_relative_image_target_keep_the_shared_image(
    book, capsys, absolute_on_replaced_slide,
):
    parts = _parts(book["deck"])
    second = "ppt/slides/_rels/slide2.xml.rels"
    third = "ppt/slides/_rels/slide3.xml.rels"
    parts[third] = parts[third].replace(b"image2.png", b"image1.png")
    absolute = second if absolute_on_replaced_slide else third
    parts[absolute] = parts[absolute].replace(b"../media/", b"/ppt/media/")
    write_zip(book["deck"], parts)
    code, out, err = _run(
        capsys, book["deck"], "--slide", 2, "--image", book["jpeg"], "--out", book["out"],
    )
    assert (code, err) == (0, "")
    assert "Kept ppt/media/image1.png: another part of the deck uses it" in out
    assert _parts(book["out"])["ppt/media/image1.png"] == parts["ppt/media/image1.png"]


def _grouped_deck(book, wrap):
    inner = picture(4, "rId10", x=100, y=300, cx=1200, cy=900)
    slide = dict(
        SLIDES[1], picture_xml=wrap(inner), rels=[("rId10", "image", "../media/image1.png")],
    )
    parts = deck_parts([slide])
    parts["ppt/media/image1.png"] = png()
    write_zip(book["deck"], parts)
    book["jpeg"].write_bytes(jpeg(300, 300))


@pytest.mark.parametrize("nested", [False, True])
def test_a_picture_in_a_resized_group_fits_in_slide_proportions(book, capsys, nested):
    def wrap(inner):
        if nested:
            inner = picture_group(inner, 5, 1000, 3000)
        return picture_group(inner, 6, 2000, 1000)

    _grouped_deck(book, wrap)
    code, _, err = _run(
        capsys, book["deck"], "--slide", 1, "--image", book["jpeg"], "--out", book["out"],
    )
    assert (code, err) == (0, "")
    slide = _parts(book["out"])["ppt/slides/slide1.xml"]
    expected = (
        b'<a:off x="100" y="350"/><a:ext cx="1200" cy="800"/>'
        if nested else b'<a:off x="475" y="300"/><a:ext cx="450" cy="900"/>'
    )
    assert expected in slide


def test_refuses_a_turned_group_whose_picture_is_sheared_by_its_parent(book, capsys):
    _grouped_deck(book, lambda inner: picture_group(
        picture_group(inner, 5, 1000, 1000, rotation=2700000), 6, 2000, 1000,
    ))
    code, _, err = _run(
        capsys, book["deck"], "--slide", 1, "--image", book["jpeg"], "--out", book["out"],
    )
    assert code == 1
    assert "shear" in err and "slide 1, picture 1" in err
    assert not book["out"].exists()


def test_a_turned_group_can_be_fitted_when_it_does_not_shear_the_picture(book, capsys):
    _grouped_deck(book, lambda inner: picture_group(inner, 6, 2000, 1000, rotation=2700000))
    code, _, err = _run(
        capsys, book["deck"], "--slide", 1, "--image", book["jpeg"], "--out", book["out"],
    )
    assert (code, err) == (0, "")
    slide = _parts(book["out"])["ppt/slides/slide1.xml"]
    assert b'<a:off x="475" y="300"/><a:ext cx="450" cy="900"/>' in slide


@pytest.mark.parametrize("stop", [OSError(errno.ENOSPC, "disk full"), KeyboardInterrupt()])
def test_without_hard_links_the_deck_is_never_copied_to_its_final_name(
    book, capsys, monkeypatch, stop,
):
    def refused(source, target):
        raise OSError(errno.ENOTSUP, "hard links unavailable")

    def interrupted_copy(source, target):
        target.write(source.read(16))
        raise stop

    monkeypatch.setattr(command.os, "link", refused)
    monkeypatch.setattr(command.shutil, "copyfileobj", interrupted_copy)
    code, _, err = _run(
        capsys, book["deck"], "--slide", 2, "--image", book["jpeg"], "--out", book["out"],
    )
    assert (code, err) == (0, "")
    with zipfile.ZipFile(book["out"]) as deck:
        assert deck.testzip() is None


@pytest.mark.parametrize("published", [False, True])
def test_sigkill_at_publication_without_hard_links_leaves_no_partial_deck(book, published):
    script = """
import errno
import os
import signal
import sys

from slidetools import replace_picture as command

def refused(source, target):
    raise OSError(errno.ENOTSUP, "hard links unavailable")

replace = os.replace

def stop_at_rename(source, target):
    if sys.argv[1] == "True":
        replace(source, target)
    os.kill(os.getpid(), signal.SIGKILL)

command.os.link = refused
command.os.replace = stop_at_rename
sys.exit(command.main(sys.argv[2:]))
"""
    result = subprocess.run(
        [sys.executable, "-c", script, str(published), str(book["deck"]), "--slide", "2",
         "--image", str(book["jpeg"]), "--out", str(book["out"])],
        cwd=ROOT, capture_output=True, timeout=10, check=False,
    )
    assert result.returncode == -signal.SIGKILL
    if published:
        with zipfile.ZipFile(book["out"]) as deck:
            assert deck.testzip() is None
    else:
        assert book["out"].stat().st_size == 0  # only the name was taken: no part of a deck


@pytest.mark.parametrize(
    "stop, expected", [(OSError(errno.ENOSPC, "disk full"), 3), (KeyboardInterrupt(), 130)]
)
def test_a_stop_while_naming_a_deck_without_hard_links_takes_the_name_back(
    book, capsys, monkeypatch, stop, expected,
):
    def refused(source, target):
        raise OSError(errno.ENOTSUP, "hard links unavailable")

    def stopped(source, target):
        raise stop

    monkeypatch.setattr(command.os, "link", refused)
    monkeypatch.setattr(command.os, "replace", stopped)
    code, _, _ = _run(
        capsys, book["deck"], "--slide", 2, "--image", book["jpeg"], "--out", book["out"],
    )
    assert code == expected
    assert not book["out"].exists()
    assert not list(book["out"].parent.glob(".replace-picture-*"))


def test_without_hard_links_a_name_taken_at_the_last_moment_is_left_alone(
    book, capsys, monkeypatch,
):
    def taken_then_refused(source, target):
        with open(target, "wb") as file:
            file.write(b"somebody's")
        raise OSError(errno.ENOTSUP, "hard links unavailable")

    monkeypatch.setattr(command.os, "link", taken_then_refused)
    code, _, err = _run(
        capsys, book["deck"], "--slide", 2, "--image", book["jpeg"], "--out", book["out"],
    )
    assert code == 1 and "already exists" in err
    assert book["out"].read_bytes() == b"somebody's"


def test_a_reporting_error_after_publication_does_not_deny_writing(book, capsys, monkeypatch):
    def failed_print(*args, **kwargs):
        raise OSError("cannot write to stdout")

    monkeypatch.setattr(command, "print", failed_print, raising=False)
    code, _, err = _run(
        capsys, book["deck"], "--slide", 2, "--image", book["jpeg"], "--out", book["out"],
    )
    assert code == 3
    assert "cannot write to stdout" in err and "nothing was written" not in err
    assert read_deck(book["out"]).slides[1].pictures == 1


def test_a_disk_error_flushing_the_new_deck_prevents_publication(book, capsys, monkeypatch):
    def full_disk(file):
        raise OSError(errno.ENOSPC, "disk full")

    monkeypatch.setattr(command.os, "fsync", full_disk)
    code, _, err = _run(
        capsys, book["deck"], "--slide", 2, "--image", book["jpeg"], "--out", book["out"],
    )
    assert code == 3
    assert "disk full" in err and "nothing was written" in err
    assert not book["out"].exists()
    assert not list(book["out"].parent.glob(".replace-picture-*"))


# Turned pictures, shared images, the stop message and the shear refusal.


def test_a_turned_picture_in_an_evenly_resized_group_is_replaced(book, capsys):
    def wrap(inner):
        turned = inner.replace("<p:spPr><a:xfrm>", '<p:spPr><a:xfrm rot="1800000">')
        return picture_group(turned, 6, 5000001, 2812501).replace(
            '<a:chExt cx="1000" cy="1000"/>', '<a:chExt cx="3657600" cy="2057400"/>'
        )

    _grouped_deck(book, wrap)
    code, _, err = _run(
        capsys, book["deck"], "--slide", 1, "--image", book["jpeg"], "--out", book["out"],
    )
    assert (code, err) == (0, "")
    slide = _parts(book["out"])["ppt/slides/slide1.xml"]
    assert b'rot="1800000"' in slide
    assert b'<a:off x="250" y="300"/><a:ext cx="900" cy="900"/>' in slide


# Images named with a capital, and a disk whose file numbers change.


def test_a_new_picture_never_shares_a_name_with_an_old_one_in_other_capitals(book, capsys):
    parts = {
        name.replace("media/image", "media/Image"): data.replace(b"media/image", b"media/Image")
        for name, data in _parts(book["deck"]).items()
    }
    write_zip(book["deck"], parts)
    code, out, err = _run(
        capsys, book["deck"], "--slide", 2, "--image", book["fallback"], "--out", book["out"],
    )
    assert (code, err) == (0, "")
    names = _names(book["out"])
    assert len({name.casefold() for name in names}) == len(names)
    assert "Dropped ppt/media/Image1.png: nothing else in the deck uses it" in out


def test_a_deck_named_without_trouble_is_known_to_be_written(book, capsys, monkeypatch):
    def failed_print(*args, **kwargs):
        raise OSError("cannot write to stdout")

    # A disk whose file numbers change when a file is renamed, as exFAT's may.
    monkeypatch.setattr(command.os.path, "samestat", lambda one, other: False)
    monkeypatch.setattr(command, "print", failed_print, raising=False)
    code, _, err = _run(
        capsys, book["deck"], "--slide", 2, "--image", book["jpeg"], "--out", book["out"],
    )
    assert code == 3
    assert f"; the new deck is at {book['out']}." in err


def test_the_refusal_of_a_sheared_group_names_it_and_the_way_on(book, capsys):
    _grouped_deck(book, lambda inner: picture_group(
        picture_group(inner, 5, 1000, 1000, rotation=2700000), 6, 2000, 1000,
    ))
    code, _, err = _run(
        capsys, book["deck"], "--slide", 1, "--image", book["jpeg"], "--out", book["out"],
    )
    assert (code, err) == (
        1,
        ("replace-picture: slide 1, picture 1: the group transforms shear the picture (group"
        " “Group 6”); ungroup it first, then run this again\n"),
    )


THIRD = "ppt/slides/_rels/slide3.xml.rels"


def _replace_slide_2(book, capsys, parts):
    write_zip(book["deck"], parts)
    code, out, err = _run(
        capsys, book["deck"], "--slide", 2, "--image", book["jpeg"], "--out", book["out"],
    )
    assert (code, err) == (0, "")
    return out


def test_an_image_another_slide_names_with_other_capitals_is_kept(book, capsys):
    parts = _parts(book["deck"])
    parts[THIRD] = parts[THIRD].replace(b"image2.png", b"Image1.png")
    out = _replace_slide_2(book, capsys, parts)
    assert "Kept ppt/media/image1.png: another part of the deck uses it" in out
    assert "ppt/media/image1.png" in _names(book["out"])


def test_an_image_another_slide_names_with_a_percent_escape_is_kept(book, capsys):
    parts = _parts(book["deck"])
    parts["ppt/media/image 1.png"] = parts.pop("ppt/media/image1.png")
    second = "ppt/slides/_rels/slide2.xml.rels"
    parts[second] = parts[second].replace(b"image1.png", b"image 1.png")
    parts[THIRD] = parts[THIRD].replace(b"image2.png", b"image%201.png")
    out = _replace_slide_2(book, capsys, parts)
    assert "Kept ppt/media/image 1.png: another part of the deck uses it" in out
    assert "ppt/media/image 1.png" in _names(book["out"])


@pytest.mark.parametrize("written", ["prefixed", "single quotes"])
def test_an_image_named_by_rels_the_pattern_cannot_read_is_kept(book, capsys, written):
    parts = _parts(book["deck"])
    rels = parts[THIRD].replace(b"image2.png", b"image1.png")
    if written == "prefixed":
        rels = rels.replace(b"<Relationship", b"<r:Relationship").replace(
            b"</Relationships>", b"</r:Relationships>"
        ).replace(b"<r:Relationships xmlns=", b"<r:Relationships xmlns:r=")
    else:
        rels = rels.replace(b'"', b"'")
    parts[THIRD] = rels
    out = _replace_slide_2(book, capsys, parts)
    assert "Kept ppt/media/image1.png: another part of the deck uses it" in out


@pytest.mark.parametrize(
    "stop, code, said",
    [
        (KeyboardInterrupt(), 130, "replace-picture: stopped; the new deck is at {out}\n"),
        (
            OSError("cannot write to stdout"), 3,
            ("replace-picture: unexpected error (OSError: cannot write to stdout); the new deck is"
            " at {out}. Please report it with the command you ran.\n"),
        ),
    ],
)
def test_a_stop_after_the_deck_is_in_place_says_where_it_is(
    book, capsys, monkeypatch, stop, code, said,
):
    def stopped(*args, **kwargs):
        raise stop

    monkeypatch.setattr(command, "print", stopped, raising=False)
    got, _, err = _run(
        capsys, book["deck"], "--slide", 2, "--image", book["jpeg"], "--out", book["out"],
    )
    assert (got, err) == (code, said.format(out=book["out"]))


@pytest.mark.parametrize("hard_links", [True, False])
def test_a_stop_just_as_the_deck_is_named_says_where_it_is(book, capsys, monkeypatch, hard_links):
    link, rename = os.link, os.replace

    def link_then_stop(source, target):
        if not hard_links:
            raise OSError(errno.ENOTSUP, "hard links unavailable")
        link(source, target)
        raise KeyboardInterrupt

    def rename_then_stop(source, target):
        rename(source, target)
        raise KeyboardInterrupt

    monkeypatch.setattr(command.os, "link", link_then_stop)
    monkeypatch.setattr(command.os, "replace", rename_then_stop)
    code, _, err = _run(
        capsys, book["deck"], "--slide", 2, "--image", book["jpeg"], "--out", book["out"],
    )
    assert (code, err) == (130, f"replace-picture: stopped; the new deck is at {book['out']}\n")
    assert read_deck(book["out"]).slides[1].pictures == 1


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_negative_picture_coordinates_in_text_and_json(book, tmp_path, capsys):
    slide = {
        "picture_xml": picture(2, "rId10", x=-914400, y=-45000),
        "rels": [("rId10", "image", "../media/image1.png")],
    }
    parts = deck_parts([slide])
    parts["ppt/media/image1.png"] = png()
    deck = _deck(tmp_path, parts)
    args = [deck, "--slide", 1, "--image", book["tiff"], "--out", book["out"], "--dry-run"]

    code, out, err = _run(capsys, *args)
    assert (code, err) == (0, "")
    assert "Old frame: 10.16 × 7.62 cm at -2.54, -0.13 cm" in out.splitlines()
    assert "Placed: 10.16 × 7.62 cm at -2.54, -0.13 cm, fitted inside the old frame" in out.splitlines()

    code, out, err = _run(capsys, *args, "--json")
    assert (code, err) == (0, "")
    report = json.loads(out)
    for frame in (report["old_frame"], report["placed"]):
        assert (frame["x_cm"], frame["y_cm"]) == (-2.54, -0.13)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_json_reports_the_selected_picture_and_the_written_deck(book, capsys):
    before = {path: path.read_bytes() for path in book["deck"].parent.iterdir()}
    code, out, err = _run(capsys, book["deck"], "--title", "Figure 1.1", "--image", book["jpeg"],
                          "--out", book["out"], "--json")
    assert (code, err) == (0, "")
    report = json.loads(out)
    assert report["deck"] == str(book["deck"])
    assert (report["slide"], report["title"]) == (2, "Figure 1.1")
    assert (report["picture"], report["picture_count"]) == (1, 1)
    assert report["old_media"] == "ppt/media/image1.png"
    assert report["old_frame"] == {"x_cm": 2.54, "y_cm": 2.54, "width_cm": 10.16, "height_cm": 7.62}
    assert report["placed"] == {"x_cm": 5.72, "y_cm": 2.54, "width_cm": 3.81, "height_cm": 7.62}
    assert report["image"] == str(book["jpeg"])
    assert (report["kind"], report["width"], report["height"]) == ("JPEG", 300, 600)
    assert (report["dpi"], report["fallback"]) == (200, None)
    assert report["dropped"] == [report["old_media"]]
    assert report["kept"] == []
    assert report["dry_run"] is False
    assert report["out"] == str(book["out"])
    assert report["result"] == f"Wrote {book['out']}"
    assert _parts(book["out"])["ppt/media/image5.jpeg"] == book["jpeg"].read_bytes()
    assert all(path.read_bytes() == data for path, data in before.items())


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("dry", [False, True])
@pytest.mark.parametrize("supplied", [False, True])
def test_json_svg_fallback_planned_or_actual(book, capsys, stubs, dry, supplied):
    args = ["--fallback", book["fallback"]] if supplied else []
    if dry:
        args.append("--dry-run")
    code, out, err = _run(capsys, book["deck"], "--slide", 4, "--picture", 2,
                          "--image", book["svg"], "--out", book["out"], "--json", *args)
    assert (code, err) == (0, "")
    report = json.loads(out)
    assert (report["picture"], report["picture_count"]) == (2, 2)
    assert report["dry_run"] is dry
    assert report["dpi"] is None
    width, height = (40, 30) if supplied else (1200, 900) if dry else (12, 9)
    assert report["fallback"] == {
        "path": str(book["fallback"]) if supplied else None,
        "renderer": None if supplied else "rsvg-convert",
        "width": width, "height": height,
    }
    assert len(stubs.calls("rsvg-convert")) == (0 if dry or supplied else 1)
    assert book["out"].exists() != dry
    if dry:
        assert report["result"] == f"Dry run: nothing written; would write {book['out']}"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_json_refusal_still_goes_to_stderr(book, capsys):
    original = book["deck"].read_bytes()
    code, out, err = _run(capsys, book["deck"], "--slide", 2, "--image", book["jpeg"],
                          "--out", book["deck"], "--json")
    assert (code, out) == (1, "")
    assert "already exists" in err
    assert book["deck"].read_bytes() == original


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_json_includes_the_same_lines_for_a_shared_image(book, tmp_path, capsys):
    parts = deck_parts(SLIDES)
    rels = "ppt/slides/_rels/slide3.xml.rels"
    parts[rels] = parts[rels].replace(b"image2.png", b"image1.png")
    deck = _deck(tmp_path / "shared", parts)
    args = [deck, "--slide", 2, "--image", book["jpeg"], "--out", book["out"], "--dry-run"]
    code, text, err = _run(capsys, *args)
    assert (code, err) == (0, "")
    code, out, err = _run(capsys, *args, "--json")
    assert (code, err) == (0, "")
    report = json.loads(out)
    assert report["kept"] == ["ppt/media/image1.png"]
    assert report["dropped"] == []
    assert [*report["lines"], report["result"]] == text.splitlines()
