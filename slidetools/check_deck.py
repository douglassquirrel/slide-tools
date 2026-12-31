"""check-deck: check one or two PowerPoint decks against a Word manuscript."""

import argparse
import json
from dataclasses import asdict

from slidetools import cli
from slidetools.cli import Refusal
from slidetools.deck import DeckError, read_deck
from slidetools.deckcheck import check
from slidetools.manuscript import ManuscriptError, read_manuscript
from slidetools.settings import SettingsError, load_settings_files


def main(argv=None):
    """Run the command; return its exit code."""
    return cli.run("check-deck", _parser(), _run, argv)


def _run(args):
    if len(args.decks) > 2:
        _parser().error(f"give one or two decks, not {len(args.decks)}")
    try:
        settings, notes = load_settings_files(args.settings)
        paragraphs = read_manuscript(args.manuscript)
        decks = [read_deck(path, tables=args.tables) for path in args.decks]
    except (SettingsError, ManuscriptError, DeckError) as error:
        raise Refusal(str(error)) from None
    report = check(decks, paragraphs, settings, manuscript_name=args.manuscript)
    report.checks[:0] = [("NOTE", note) for note in notes]
    checks = [(s, m) for s, m in report.checks if not (args.quiet and s == "OK")]
    if args.json:
        print(json.dumps(
            {
                "checks": [{"status": s, "message": m} for s, m in checks],
                "fails": report.fails,
                "result": report.result(),
                "deck_counts": [asdict(counts) for counts in report.deck_counts],
            },
            ensure_ascii=False,
            indent=1,
        ))
    else:
        for line in report.lines:
            if not (args.quiet and line.startswith("OK")):
                print(line)
        print(report.result())
    return 1 if report.fails else 0


def _parser():
    parser = argparse.ArgumentParser(
        prog="check-deck",
        description="Check one or two PowerPoint decks (a book's art decks) against its Word"
        " manuscript: captions, credit lines, alt text, QR-code addresses, pictures, and two"
        " decks against each other. One line per check, OK, FAIL or NOTE, then the result."
        " Reads only: it writes nothing. Exit 0 on a pass, 1 on any FAIL, 2 for bad arguments,"
        " settings or files.",
    )
    parser.add_argument("decks", nargs="+", metavar="DECK.pptx", help="one or two decks")
    parser.add_argument("--manuscript", required=True, metavar="MANUSCRIPT.docx")
    parser.add_argument(
        "--settings", required=True, action="append", metavar="FILE",
        help="the book's JSON settings file (repeat to combine files, later keys win)."
        " May include a check-manuscript file when repeated",
    )
    parser.add_argument(
        "-q", "--quiet", action="store_true", help="print only FAIL and NOTE lines and the result"
    )
    parser.add_argument(
        "--tables", action="store_true",
        help="include slide table cells in the text, row by row (charts and SmartArt excluded)",
    )
    parser.add_argument("--json", action="store_true", help="print one JSON object instead")
    return parser
