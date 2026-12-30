"""check-deck as a user runs it: arguments, output, exit codes, refusals, and what it never does."""

import hashlib
import json
import os
import subprocess
import sys
import unicodedata
from pathlib import Path

import pytest

from slidetools.check_deck import main
from tests.samples import SETTINGS, colour_slides, slides, spoiled, write_book

ROOT = Path(__file__).resolve().parents[2]
COMMAND = ROOT / "check-deck"


def _book(tmp_path, **changes):
    return write_book(tmp_path / "book", **changes)


def _args(paths, *extra, decks=("grey", "colour")):
    return [str(paths[d]) for d in decks] + [
        "--manuscript", str(paths["manuscript"]), "--settings", str(paths["settings"]), *extra
    ]


def _run(capsys, argv):
    code = main(argv)
    out, err = capsys.readouterr()
    return code, out, err


def test_a_good_pair_passes_with_exit_0(tmp_path, capsys):
    code, out, err = _run(capsys, _args(_book(tmp_path)))
    assert (code, err) == (0, "")
    assert out.splitlines()[-1] == "RESULT: PASS"
    assert len(out.splitlines()) == 1 + 2 * 25 + 2 + 1


def test_a_fail_exits_1_with_the_count(tmp_path, capsys):
    grey = spoiled(slides(), 2, texts=["Figure 2.1", "The herding loop"])
    code, out, _ = _run(capsys, _args(_book(tmp_path, grey=grey)))
    assert code == 1
    assert out.splitlines()[-1] == "RESULT: 2 FAIL(S)"


def test_quiet_prints_only_fail_and_note_lines_and_the_result(tmp_path, capsys):
    paths = _book(tmp_path, grey=spoiled(slides(), 1, pictures=0))
    code, out, _ = _run(capsys, _args(paths, "-q", decks=("grey",)))
    assert code == 0
    assert out.splitlines() == [
        f"NOTE manuscript {paths['manuscript']}: 2 figures, 2 addresses",
        f"NOTE {paths['grey']}: 6 slides, 0.0 MB",
        (f"NOTE {paths['grey']} slide 2, Figure 1.1: the manuscript's caption ends in a raised “3”"
         " that is no note reference; the slide has “A cat ignoring a sheepdog”"),
        f"NOTE {paths['grey']} slide 2, Figure 1.1: picture placed: there is none",
        (f"NOTE {paths['grey']}: 2 figure slides (2 figures), 2 QR slides (2 addresses),"
         " 1 other listed picture slide, matched by no rule: slide 1"),
        "RESULT: PASS",
    ]


def test_json_prints_one_object_with_every_check(tmp_path, capsys):
    paths = _book(tmp_path, grey=spoiled(slides(), 0, texts=["Herding Dogs"]))
    code, out, _ = _run(capsys, _args(paths, "--json", decks=("grey",)))
    data = json.loads(out)
    assert code == 1
    assert (data["fails"], data["result"]) == (1, "RESULT: 1 FAIL(S)")
    assert data["checks"][0] == {
        "status": "NOTE", "message": f"manuscript {paths['manuscript']}: 2 figures, 2 addresses"
    }
    assert {"status": "FAIL", "message": f'{paths["grey"]}: slide 1 contains "Herding Cats"'} in data[
        "checks"
    ]


def test_json_with_quiet_leaves_out_the_ok_checks(tmp_path, capsys):
    _, out, _ = _run(capsys, _args(_book(tmp_path), "--json", "-q", decks=("grey",)))
    assert [c["status"] for c in json.loads(out)["checks"]] == ["NOTE", "NOTE", "NOTE", "NOTE"]


def test_json_counts_each_deck_separately_even_when_checks_fail(tmp_path, capsys):
    settings = dict(SETTINGS, picture_slides=["Figure", "QR", "Table", "Table 2.1"])
    grey = spoiled(slides(), 4, texts=["QR  code 1.1"], notes="ALT TEXT: No address here today.")
    grey = [grey[i] for i in (0, 1, 1, 1, 4, 3, 3)]
    paths = _book(tmp_path, grey=grey, settings=settings)
    code, out, err = _run(capsys, _args(paths, "--json", "-q"))
    data = json.loads(out)
    assert (code, err) == (1, "")
    assert data["deck_counts"] == [
        {
            "deck": str(paths["grey"]), "figure_slides": 3, "figures": 1, "qr_slides": 1,
            "addresses": 1, "other_picture_slides": 2, "unmatched_slides": [1],
        },
        {
            "deck": str(paths["colour"]), "figure_slides": 2, "figures": 2, "qr_slides": 2,
            "addresses": 2, "other_picture_slides": 1, "unmatched_slides": [1],
        },
    ]
    assert {
        "status": "NOTE",
        "message": (f"{paths['grey']}: 3 figure slides (1 figure), 1 QR slide (1 address),"
                    " 2 other listed picture slides, matched by no rule: slide 1"),
    } in data["checks"]


def test_omitted_rules_keep_json_fields_but_only_enabled_rules_show_counts(tmp_path, capsys):
    paths = _book(tmp_path, settings={"picture_slides": ["Map"]})
    code, out, _ = _run(capsys, _args(paths, "--json", "-q", decks=("grey",)))
    data = json.loads(out)
    assert code == 0
    assert data["deck_counts"] == [{
        "deck": str(paths["grey"]), "figure_slides": 0, "figures": 0, "qr_slides": 0,
        "addresses": 0, "other_picture_slides": 0, "unmatched_slides": [1, 2, 3, 4, 5, 6],
    }]
    assert data["checks"][-1] == {
        "status": "NOTE",
        "message": (f"{paths['grey']}: 0 other listed picture slides,"
                    " matched by no rule: slides 1, 2, 3, 4, 5, 6"),
    }


def test_alt_text_min_length_0_takes_the_marker_alone(tmp_path, capsys):
    settings = dict(SETTINGS, alt_text={"marker": "ALT TEXT:", "min_length": 0})
    paths = _book(tmp_path, grey=spoiled(slides(), 1, notes="ALT TEXT:"), settings=settings)
    code, out, _ = _run(capsys, _args(paths, decks=("grey",)))
    assert code == 0
    assert (
        f"OK   {paths['grey']} slide 2, Figure 1.1: alt text in the notes (0 characters or more)"
        in out.splitlines()
    )


@pytest.mark.parametrize(
    "spoil, message",
    [
        ("manuscript", "{manuscript}: no such file"),
        ("grey", "{grey}: no such file"),
        ("settings", "{settings}: no such file"),
    ],
)
def test_a_missing_file_exits_2_with_one_plain_line(tmp_path, capsys, spoil, message):
    paths = _book(tmp_path)
    paths[spoil].unlink()
    code, out, err = _run(capsys, _args(paths))
    assert (code, out) == (2, "")
    assert err == "check-deck: " + message.format(**paths) + "\n"


def test_a_deck_that_is_not_a_deck_exits_2(tmp_path, capsys):
    paths = _book(tmp_path)
    paths["colour"].write_text("not a deck")
    code, _, err = _run(capsys, _args(paths))
    assert (code, err) == (
        2, f"check-deck: {paths['colour']}: not a PowerPoint deck (it is not a zip archive)\n"
    )


def test_an_unknown_setting_exits_2(tmp_path, capsys):
    paths = _book(tmp_path, settings=dict(SETTINGS, colour_wrods=[]))
    code, _, err = _run(capsys, _args(paths))
    assert code == 2
    assert err.startswith(f'check-deck: {paths["settings"]}: unknown setting "colour_wrods" (known:')


def test_a_bad_pattern_exits_2(tmp_path, capsys):
    settings = dict(SETTINGS, qr=dict(SETTINGS["qr"], address="(unclosed"))
    code, _, err = _run(capsys, _args(_book(tmp_path, settings=settings)))
    assert code == 2 and "qr.address is not a valid pattern" in err


@pytest.mark.parametrize(
    "argv, wanted",
    [
        ([], "the following arguments are required"),
        (["a.pptx"], "the following arguments are required: --manuscript, --settings"),
        (["a.pptx", "b.pptx", "c.pptx", "--manuscript", "m", "--settings", "s"], "one or two decks"),
        (["a.pptx", "--manuscript", "m", "--settings", "s", "--bogus"], "unrecognized arguments"),
    ],
)
def test_bad_arguments_exit_2_with_usage(capsys, argv, wanted):
    code, out, err = _run(capsys, argv)
    assert (code, out) == (2, "")
    assert err.startswith("usage: check-deck") and wanted in err


def test_help_describes_the_command_and_exits_0(capsys):
    code, out, err = _run(capsys, ["--help"])
    assert (code, err) == (0, "")
    assert out.startswith("usage: check-deck") and "--manuscript MANUSCRIPT.docx" in out
    assert "Reads only" in out


def _digests(folder):
    return {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.iterdir())
    }


def test_never_changes_its_inputs_or_writes_a_file(tmp_path, capsys):
    paths = _book(tmp_path, colour=spoiled(colour_slides(), 2, notes="different"))
    before = _digests(paths["grey"].parent)
    times = {p: os.stat(p).st_mtime_ns for p in paths["grey"].parent.iterdir()}
    code, _, _ = _run(capsys, _args(paths))
    assert code == 1
    assert _digests(paths["grey"].parent) == before
    assert {p: os.stat(p).st_mtime_ns for p in paths["grey"].parent.iterdir()} == times


def test_file_names_with_quotes_dollars_newlines_and_non_ascii_are_data(tmp_path, capsys):
    paths = _book(tmp_path)
    odd = tmp_path / unicodedata.normalize("NFD", 'Café "$HOME" `x` \\ <script>\nnew.pptx')
    paths["grey"].rename(odd)
    paths["grey"] = odd
    code, out, _ = _run(capsys, _args(paths))
    assert code == 0
    assert f"NOTE {odd}: 6 slides, 0.0 MB\n" in out


def _program(*argv, cwd):
    return subprocess.run(
        [sys.executable, str(COMMAND), *argv], check=False, capture_output=True, text=True,
        cwd=cwd,
        env={"PATH": "/usr/bin:/bin", "HOME": str(cwd)},
    )


def test_runs_as_a_program_from_any_folder_and_passes(tmp_path):
    paths = _book(tmp_path)
    done = _program(*_args(paths), cwd=tmp_path)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout.splitlines()[-1] == "RESULT: PASS"


def test_runs_as_a_program_and_refuses_without_a_traceback(tmp_path):
    done = _program("gone.pptx", "--manuscript", "m.docx", "--settings", "s.json", cwd=tmp_path)
    assert (done.returncode, done.stdout) == (2, "")
    assert done.stderr == "check-deck: s.json: no such file\n"


def test_the_program_file_starts_with_the_env_python_line_and_is_executable():
    assert COMMAND.read_text().startswith("#!/usr/bin/env python3\n")
    assert os.access(COMMAND, os.X_OK)

