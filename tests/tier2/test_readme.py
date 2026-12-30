"""Run the marked README examples in a temporary copy of the invented book."""

import json
import shlex
from pathlib import Path

from slidetools import check_deck, replace_picture
from tests.deckkit import jpeg, make_deck, make_docx, png, svg
from tests.samples import MANUSCRIPT, SETTINGS, colour_slides, slides

README = Path(__file__).resolve().parents[2] / "README.md"


def _book(folder):
    folder.mkdir()
    grey = slides()
    grey[2]["texts"].pop()  # The missing credit and the difference between the decks.
    make_deck(folder / "grey-deck.pptx", grey, title=SETTINGS["title"])
    make_deck(folder / "colour-deck.pptx", colour_slides(), title=SETTINGS["title"])
    make_docx(folder / "book.docx", MANUSCRIPT)
    (folder / "settings.json").write_text(json.dumps(SETTINGS), encoding="utf-8")
    (folder / "loop.svg").write_bytes(svg("800", "600"))
    (folder / "cat-scan.jpg").write_bytes(jpeg(1500, 1800))


def _examples(readme):
    sections = readme.split("<!-- example:")[1:]
    assert len(sections) == 4, "Expected both Quick start examples and both picture replacements"
    for section in sections:
        marker, _, block = section.partition("\n")
        assert marker == " folder=book -->", marker
        block = block.lstrip("\n")
        if block.startswith("```bash\n"):
            command, separator, output = block.removeprefix("```bash\n").partition("\n```\n\n```\n")
        else:
            assert block.startswith("```\n$ ")
            command, separator, output = block.removeprefix("```\n$ ").partition("\n")
        assert separator and "\n" not in command, command
        expected, end, _ = output.partition("\n```\n")
        assert end, command
        yield command, expected + "\n"


def test_readme_examples(tmp_path, monkeypatch, capsys, stubs):
    folder = tmp_path / "book"
    _book(folder)
    monkeypatch.chdir(folder)
    stubs.answer("rsvg-convert", "png", png(1200, 900))
    commands = {"check-deck": (check_deck.main, 1), "replace-picture": (replace_picture.main, 0)}

    for command, expected in _examples(README.read_text(encoding="utf-8")):
        program, *args = shlex.split(command)
        main, exit_code = commands[program]
        # The examples use only file names in the invented book's folder.
        assert all("/" not in arg and arg != ".." for arg in args), command
        code = main(args)
        out, err = capsys.readouterr()
        assert (code, err) == (exit_code, ""), command
        assert out == expected, command

    # Only the SVG replacement renders a fallback.
    assert len(stubs.calls("rsvg-convert")) == 1
