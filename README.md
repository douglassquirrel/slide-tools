# slide-tools

Small command-line tools for working on PowerPoint decks from Terminal on a Mac. The first one,
`check-deck`, checks a book's art decks against its Word manuscript before they go to a
publisher. Each deck has one slide per figure, showing the picture, its callout, its caption and
its credit line, with the alt text in the slide's notes. The tool checks that every caption and
credit matches the manuscript, that every figure has a slide, that the QR-code slides carry the
right addresses, and that a greyscale deck and a colour deck agree. Everything particular to one
book lives in a settings file, not in the code.

## Requirements

- macOS with its own Python 3 (`/usr/bin/python3`, 3.9 or later). Nothing else: no Python packages.
  A `.pptx` and a `.docx` are zip archives of XML, read with the standard library.

## Installation

```bash
git clone https://github.com/douglassquirrel/slide-tools.git ~/slide-tools
~/slide-tools/check-deck --help
```

Run the commands where the checkout is (`~/slide-tools/check-deck`), from any folder, or put the
checkout on your `PATH`. Never copy a command out of the checkout: it needs the `slidetools` folder
beside it.

## Quick start

`check-deck` reads only, so trying it is safe. Given two decks, a manuscript and a settings file:

```bash
check-deck grey-deck.pptx colour-deck.pptx --manuscript book.docx --settings settings.json -q
```

```
NOTE manuscript book.docx: 2 figures, 2 addresses
NOTE grey-deck.pptx: 6 slides, 0.0 MB
FAIL grey-deck.pptx slide 3, Figure 2.1: credit line as in the manuscript: the slide lacks “Diagram by the author.”
NOTE colour-deck.pptx: 6 slides, 0.0 MB
FAIL both decks' text and notes are the same apart from the colour words: slide 3 differs
RESULT: 2 FAIL(S)
```

(The decks and manuscript here are made up, from the tests.)

## Usage

### check-deck

```
check-deck DECK.pptx [DECK2.pptx] --manuscript MANUSCRIPT.docx --settings FILE [-q] [--json]
```

- `DECK.pptx [DECK2.pptx]`: one deck, or two (a greyscale and a colour deck, say) that are also
  checked against each other.
- `--manuscript MANUSCRIPT.docx`: the Word manuscript.
- `--settings FILE`: the book's settings (JSON, below).
- `-q`, `--quiet`: print only the FAIL and NOTE lines and the result.
- `--json`: print one JSON object instead: `checks` (each with `status` and `message`), `fails`,
  `result`. With `-q`, the OK checks are left out of `checks`.

It prints one line per check, `OK`, `FAIL` or `NOTE`, then `RESULT: PASS` or `RESULT: N FAIL(S)`.
A NOTE is something to look at that does not fail the check: a deck's size, a figure slide with no
picture yet.

**What it reads.** A slide's *text* is the text of every text box on it, in order, a paragraph to
a line. Its *title* is the first line of that text that is not blank. Its *notes* are the text in
its notes. The deck's *title property* is the title in its document properties. The manuscript is
the paragraphs of the Word file's body. Text is compared with each run of spaces and line breaks
taken as one space, and accented letters taken as the same however they are encoded.

**The settings file.** Each check is made only when its key is in the file. An example, for a book
whose manuscript gives each figure as three paragraphs, `[Figure 3.2]`, `[The caption]`,
`[Credit: …]`:

```json
{
  "title": "Wrangling AI",
  "figures": {
    "slide_title": "^Figure ([\\dIVX]+\\.\\d+)",
    "callout": "\\[Figure ([\\dIVX]+\\.\\d+)\\]",
    "caption": "\\[([^\\]]+)\\]",
    "credit": "\\[Credit: ([^\\]]*)\\]",
    "placeholders": ["TKTKTK"]
  },
  "qr": {
    "slide_title": "^QR code (\\d+)\\.1",
    "address": "(?:See|Visit) (https?://\\S+?) or scan the QR code",
    "placeholders": ["[URL to add]", "TKTKTK"]
  },
  "picture_slides": ["Table II.1"],
  "alt_text": {"marker": "ALT TEXT:", "min_length": 20},
  "colour_words": ["greyscale", "grayscale", "colour", "color", "for print", "for the ebook"]
}
```

| Key | What it switches on |
|---|---|
| `title` | The deck's title property and its first slide both contain this text. |
| `figures` | A slide whose title matches `slide_title` is figure N (the pattern's group). In the manuscript, a paragraph matching `callout` followed by one matching `caption` and one matching `credit` is a figure (each pattern's group is what is kept; a number at the end of a caption, a note marker's, is dropped). Each figure slide must contain its caption and credit, and have alt text; no picture is a NOTE. A figure slide with no figure in the manuscript fails, and so does a manuscript figure with no slide. A credit in the manuscript containing one of `placeholders` (optional) makes that slide's credit check a NOTE, not a FAIL. |
| `qr` | A slide whose title matches `slide_title` is the QR code for chapter N (the group). The Nth match of `address` in the manuscript is chapter N's address (the group). The slide's text and its notes must both contain it, its notes must have alt text, and none of `placeholders` (optional) may be left in its notes; no picture is a NOTE. |
| `picture_slides` | Slides whose title starts with one of these must hold a picture and alt text. |
| `alt_text` | Alt text is what follows `marker` (default `ALT TEXT:`) on its line in the notes, at least `min_length` characters (default 1; 0 takes the marker alone). |
| `colour_words` | With two decks: these words (whole words, case ignored) are set aside before the decks' slides are compared, and so are parentheses left empty by them. |

Patterns are Python regular expressions; in JSON a backslash is written twice. Any key not in the
table is refused, so a misspelt key is caught.

**Two decks** must have the same number of slides, and each slide the same text and notes once the
colour words are set aside; the slides that differ are named.

## Errors and exit codes

| Exit | When | What to do |
|---|---|---|
| 0 | Every check passed (NOTEs allowed). | |
| 1 | At least one FAIL. | Read the FAIL lines: each says what was checked and what was wrong. |
| 2 | Bad arguments (usage is printed); a file that is missing, a folder, not a deck (not a zip, or no `ppt/presentation.xml`) or not a Word document; a settings file that is not UTF-8 JSON, is not an object, has an unknown key, lacks a pattern, has a pattern that is not valid or has no group in parentheses, or a value of the wrong kind. | The one line on stderr names the file and the problem. |
| 3 | An unexpected error (a bug). | Nothing was written. Report it with the command you ran. |
| 130 | Stopped with Ctrl-C. | |

It never prints a Python traceback, and it never writes or changes a file.

## Testing

From the checkout, with the dev tools in `.venv/` (see Contributing):

```bash
.venv/bin/pytest
.venv/bin/ruff check .
```

The suite needs no network and no program beyond Python: every deck and manuscript in it is made
up by `tests/deckkit.py` and `tests/samples.py`. `tests/tier1/` tests the readers, the settings,
the text rules and the checks; `tests/tier2/` runs the commands as a user does, mostly by calling
their `main`, a few as programs. No test is slow. Coverage: 99% of lines (28 November 2026). The
whole suite runs in about 1.6 seconds.

**Manual checks (Tier 3)**, read only, against a book's real decks:

```bash
shasum -a 256 DECK.pptx DECK2.pptx MANUSCRIPT.docx > before.sha256
check-deck DECK.pptx DECK2.pptx --manuscript MANUSCRIPT.docx --settings SETTINGS.json -q
shasum -a 256 -c before.sha256
```

The result should agree with any earlier check of the same files, and the checksums must still
match.

## Known limitations and non-goals

- Text is read from text boxes and placeholders, not from tables, charts or SmartArt on a slide.
- Only the manuscript's body is read, not its notes, headers or text boxes.
- `check-deck` only reports; it never fixes a deck.

## Notes for users

- 28 November 2026: `check-deck` is new.

## Contributing

Dev tools only, never needed to run the commands:
`/usr/bin/python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt`. Every change
starts with a failing test.
