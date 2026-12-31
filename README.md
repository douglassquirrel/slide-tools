# slide-tools

Small command-line tools for working on PowerPoint decks from Terminal on a Mac, made for a
book's art decks: one slide per figure, showing the picture, its callout, its caption and its
credit line, with the alt text in the slide's notes. `check-deck` checks the decks against the
book's Word manuscript before they go to a publisher: every caption and credit, every figure
having a slide, the QR-code slides' addresses, and a greyscale deck agreeing with a colour one.
`replace-picture` writes a copy of a deck with one slide's picture replaced by a new image (an
SVG included, stored as PowerPoint stores one), in the old picture's place, changing nothing
else. Everything particular to one book lives in a settings file or on the command line, not in
the code.

## Requirements

- macOS with its own Python 3 (`/usr/bin/python3`, 3.9 or later). No Python packages: a `.pptx`
  and a `.docx` are zip archives of XML, read with the standard library.
- Optional, for `replace-picture` only: `rsvg-convert`, to make the PNG fallback an SVG needs
  (`brew install librsvg`). Without it, give the fallback yourself with `--fallback`.

## Installation

```bash
git clone https://github.com/douglassquirrel/slide-tools.git ~/slide-tools
~/slide-tools/check-deck --help
~/slide-tools/replace-picture --help
brew install librsvg    # optional: only for replace-picture to make SVG fallbacks itself
```

Run the commands where the checkout is (`~/slide-tools/check-deck`), from any folder, or put the
checkout on your `PATH`. Never copy a command out of the checkout: it needs the `slidetools` folder
beside it.

## Quick start

`check-deck` reads only, so trying it is safe. Given two decks, a manuscript and a settings file:

<!-- example: folder=book -->

```bash
check-deck grey-deck.pptx colour-deck.pptx --manuscript book.docx --settings settings.json -q
```

```
NOTE manuscript book.docx: 2 figures, 2 addresses
NOTE grey-deck.pptx: 6 slides, 0.0 MB
NOTE grey-deck.pptx slide 2, Figure 1.1: the manuscript's caption ends in a raised “3” that is no note reference; the slide has “A cat ignoring a sheepdog”
FAIL grey-deck.pptx slide 3, Figure 2.1: credit line as in the manuscript: the slide lacks “Diagram by the author.”
NOTE grey-deck.pptx: 2 figure slides (2 figures), 2 QR slides (2 addresses), 1 other listed picture slide, matched by no rule: slide 1
NOTE colour-deck.pptx: 6 slides, 0.0 MB
NOTE colour-deck.pptx slide 2, Figure 1.1: the manuscript's caption ends in a raised “3” that is no note reference; the slide has “A cat ignoring a sheepdog”
NOTE colour-deck.pptx: 2 figure slides (2 figures), 2 QR slides (2 addresses), 1 other listed picture slide, matched by no rule: slide 1
FAIL both decks' text and notes are the same apart from the colour words: slide 3 differs
RESULT: 2 FAIL(S)
```

`replace-picture` never touches the deck it is given, and `--dry-run` writes nothing:

<!-- example: folder=book -->

```bash
replace-picture grey-deck.pptx --title "Figure 2.1" --image loop.svg --out new-deck.pptx --dry-run
```

```
Deck grey-deck.pptx: slide 3 (“Figure 2.1”), picture 1 of 1 (ppt/media/image2.png)
Old frame: 10.16 × 7.62 cm at 2.54, 2.54 cm
New image: loop.svg (SVG, 800 × 600), PNG fallback to be rendered by rsvg-convert at 1200 × 900 px
Placed: 10.16 × 7.62 cm at 2.54, 2.54 cm, fitted inside the old frame
Would drop ppt/media/image2.png: nothing else in the deck uses it
Dry run: nothing written; would write new-deck.pptx
```

(The decks, manuscript and images here are made up, from the tests.)

## Usage

### check-deck

```
check-deck DECK.pptx [DECK2.pptx] --manuscript MANUSCRIPT.docx --settings FILE [--settings FILE ...] [-q] [--tables] [--json]
```

- `DECK.pptx [DECK2.pptx]`: one deck, or two (a greyscale and a colour deck, say) that are also
  checked against each other.
- `--manuscript MANUSCRIPT.docx`: the Word manuscript.
- `--settings FILE`: the book's settings (JSON, below). Repeat to combine files.
- `--tables` includes slide table cells in the text of each deck, in the table's place among
  the text boxes. It reads each row in turn, one cell at a time, starting each cell on a new
  line. The first nonblank line can therefore be a title from a table. Notes are unchanged.
- `-q`, `--quiet`: print only the FAIL and NOTE lines and the result.
- `--json` prints one JSON object instead. It contains `checks` (each with `status` and
  `message`), `fails`, `result` and `deck_counts`. With `-q`, the OK checks are left out of `checks`.

It prints one line per check, `OK`, `FAIL` or `NOTE`, then `RESULT: PASS` or `RESULT: N FAIL(S)`.
A NOTE is something to look at that does not fail the check: a deck's size, or a figure slide with
no picture yet when `picture_slides` does not name it.

**What the last NOTE for each deck counts.** Look at “matched by no rule” even on a PASS.
These slides matched none of the figure, QR or listed picture rules. Slide 1 above is the cover.
A mistyped title such as “Figrue 2.1” can also land here. The title check and the comparison
between decks are separate.

Each slide counts once, in the first category it matches, even if a check fails. The figure
count includes each distinct figure number on the slides, even one missing from the manuscript.
The address count includes each distinct address checked against QR slides and their notes.
A chapter with no address adds a QR slide alone.

In JSON, `deck_counts` has one entry per deck in command-line order, with `deck` (the path),
`figure_slides`, `figures`, `qr_slides`, `addresses`, `other_picture_slides` and `unmatched_slides`
(a list of slide numbers starting at 1). If the settings leave out a rule, the NOTE omits
its counts. Its fields in `deck_counts` stay at zero because the check did not run.

**What it reads.** By default a slide's *text* is the text of every text box on it, in order, a paragraph to
a line. Its *title* is the first line of that text that is not blank. Its *notes* are the text in
its notes. The deck's *title property* is the title in its document properties. The manuscript is
the paragraphs of the Word file's body, with a line break inside a paragraph read as a space.
Text is compared with each run of spaces and line breaks taken as one space, and accented
letters taken as the same however they are encoded. Slide titles are matched against
`slide_title` in the same way.

**The settings file.** Each check is made only when its key is in the settings. An example, for a book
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
| `figures` | See Figure slides below. |
| `qr` | See QR slides below. |
| `picture_slides` | Slides whose title starts with one of these must hold a picture and alt text. One that ends in a figure does not take in longer numbers: "Figure 1.1" is not "Figure 1.10". |
| `alt_text` | Alt text is what follows `marker` (default `ALT TEXT:`) on its line in the notes, at least `min_length` characters (default 1; 0 takes the marker alone). |
| `colour_words` | Set aside these words before comparing two decks. See Two decks below. |

Patterns are Python regular expressions; in JSON a backslash is written twice. A single file
and every deck settings file must use only the keys shown above.

**Sharing settings with check-manuscript.** To keep one copy of the manuscript patterns, run

```bash
check-deck grey-deck.pptx colour-deck.pptx --manuscript book.docx \
  --settings check-manuscript-book.json --settings check-deck-settings.json
```

With two or more files, you can include both publisher and book settings. A key unique to
`check-manuscript`, such as `page_size`, `notes`, `figures.expect` or
`figures.caption_no_full_stop`, identifies a manuscript file in any position. From it
`check-deck` reads `title`, `figures.callout`, `figures.caption` and `figures.credit`.
One NOTE per file lists all the keys skipped, also in quiet mode and JSON.
Keep deck-only keys such as `qr` and `figures.slide_title` in a separate file.
Mixing the two kinds of key in one file or giving an unknown key stops the run
with exit 2. For example, `expect` can go inside `figures` or `counts`, never at the top level.

Later files win key by key, including inside `figures`, `qr` and `alt_text`. Lists are
replaced in full. Each value read must be valid, even if a later file replaces it.
The combined settings must have all the required patterns. If the first file gives the three
manuscript patterns, adding `figures.slide_title` in the second completes the figure settings.

The two commands combine files differently. In `check-manuscript`, a later top-level key
replaces the whole earlier section, and `null` switches a check off. In `check-deck`, a
later `figures` keeps earlier patterns it leaves out. `check-deck` refuses `null` for keys
it reads, including `title`, `figures` and the three shared patterns. It skips manuscript-only
keys regardless of their value, including `"notes": null`.
To leave out a check, omit its key from all the files you give `check-deck`.

**Figure slides.** A slide whose title matches `slide_title` is figure N (the pattern's group).
In the manuscript, a paragraph matching `callout` followed by one matching `caption` and one
matching `credit` is a figure; where the paragraphs give none, so is a line matching `callout`
followed by the two lines after it, a paragraph being split at its line breaks (Shift+Return). A
paragraph with a callout in it is never taken as a caption or credit. Each pattern's group is what
is kept. A figure called out by itself on its line, and found nowhere, is a FAIL: it may be
unfinished. Any other callout that begins no figure is named in a NOTE (one quoted in running text
is not, if its figure is found). A figure number whose figures differ in caption or credit is a
FAIL. A number at the end of a caption is dropped only when Word has it raised (superscript or a
raised position, set on it or by its character style) or as a footnote or endnote reference. Raised
digits that are no note reference may belong to the caption ("m²"): the slide may show them or not,
and a NOTE says which it has. A number in ordinary type stays part of the caption. Each figure
slide must contain its caption and credit, with no letter or figure straight before or after either
(nor, after one that ends in a figure, a longer number such as "2025–26" or "3.5"), and have alt
text. No picture is a NOTE unless
`picture_slides` names the slide, in which case it is a FAIL. A figure slide with no figure in
the manuscript fails, and so does a manuscript figure with no slide. A credit in the manuscript
containing one of `placeholders` (optional) makes that slide's credit check a NOTE.

**QR slides.** A slide whose title matches `slide_title` is the QR code for chapter N (the
group). The Nth match of `address` in the manuscript is chapter N's address (the group).
The slide's text and its notes must both contain the whole address: before it the start, white
space, an opening bracket or quote or a dash; after it nothing but closing punctuation up to
white space, a dash or the end (an address followed by "…" or "..." has been cut short, and does
not count). Any other `http` address on the slide or in its notes is named in a NOTE. Its notes
must have alt text, and none of `qr.placeholders` (optional) may be left in its notes.
With repeated `--settings`, a top-level `placeholders` in a file without deck-only keys
belongs to `check-manuscript` and is skipped, so those terms get no QR check. Every address
in the manuscript must have its QR slide; one that an earlier chapter's slide already carries is
not asked for again.
No picture is a NOTE unless `picture_slides` names the slide, in which case it is a FAIL.

**Two decks** must have the same number of slides, and each slide the same text and notes once
the colour words are set aside. The check names the slides that differ. It ignores case when
matching whole colour words, and sets aside the commas beside them and any parentheses left empty
by the removal; where a comma stood both before and after, one is left. Every other comma
counts.

### replace-picture

```
replace-picture DECK.pptx (--slide N | --title TEXT) --image FILE [--fallback PNG] [--picture K]
                --out NEW.pptx [--dry-run] [--json]
```

- `--slide N` or `--title TEXT`: the slide, by its number (1 for the first) or by the start of
  its title (its first line of text). A title equal to TEXT wins over titles that only start with
  it, so `--title "Figure 1.1"` finds "Figure 1.1" and not "Figure 1.10".
- `--image FILE`: the new image, PNG, JPEG, TIFF or SVG, known by its contents, not its name.
- `--fallback PNG`: for an SVG only, the PNG shown by programs that cannot show SVG. Without it,
  `rsvg-convert` makes one at 300 dpi at the size the picture is placed.
- `--picture K`: which picture, when the slide has more than one (1 for the first).
- `--out NEW.pptx`: the new deck. It must not exist.
- `--dry-run`: say what it would do; write and render nothing.
- `--json` prints one object on success. `lines` holds the description and `result` the final line.
  Refusals still go to stderr. The object names the `deck`, `slide`, `title`, `picture`,
  `picture_count` and `old_media`. Both `old_frame` and `placed` give `x_cm`, `y_cm`, `width_cm`
  and `height_cm` as shown on the slide. The new `image` path comes with its `kind`, `width` and
  `height` in pixels (CSS pixels for SVG), and `dpi` at the placed size (`null` for SVG).
  Only SVG has a non-null `fallback`, with a PNG `path` or a `renderer` and pixel `width` and
  `height`. When `dry_run` is true, renderer dimensions are planned, `dropped` lists what
  would be dropped and `out` is only a proposed path. `kept` lists old media used elsewhere.

The new image goes where the old picture was, as large as fits inside the old picture's frame
without stretching, and centred in it; the frame's rotation is kept and any crop removed. An SVG
goes in as PowerPoint stores one: the picture shows the PNG, and carries the SVG for programs that
can show it. The slide's text, notes, alt text and other shapes, and every other slide, are kept
exactly as they were. The old image is dropped from the new deck if nothing else uses it,
whatever capitals or `%20` another part writes its name with.

For a picture in a group, the fit uses the frame as it appears on the slide, including any
resizing by enclosing groups. If the group transforms shear the picture, the tool refuses
with exit 1, naming the group: ungroup it, then run the command again.

Run the SVG command from Quick start without `--dry-run` to write `new-deck.pptx`.

<!-- example: folder=book -->

```
$ replace-picture grey-deck.pptx --title "Figure 2.1" --image loop.svg --out new-deck.pptx
Deck grey-deck.pptx: slide 3 (“Figure 2.1”), picture 1 of 1 (ppt/media/image2.png)
Old frame: 10.16 × 7.62 cm at 2.54, 2.54 cm
New image: loop.svg (SVG, 800 × 600), PNG fallback rendered by rsvg-convert (1200 × 900 px)
Placed: 10.16 × 7.62 cm at 2.54, 2.54 cm, fitted inside the old frame
Dropped ppt/media/image2.png: nothing else in the deck uses it
Wrote new-deck.pptx
```

Use that deck for the next replacement.

<!-- example: folder=book -->

```
$ replace-picture new-deck.pptx --slide 2 --image cat-scan.jpg --out newer-deck.pptx
Deck new-deck.pptx: slide 2 (“Figure 1.1”), picture 1 of 1 (ppt/media/image1.png)
Old frame: 10.16 × 7.62 cm at 2.54, 2.54 cm
New image: cat-scan.jpg (JPEG, 1500 × 1800 px, 600 dpi at the placed size)
Placed: 6.35 × 7.62 cm at 4.45, 2.54 cm, fitted inside the old frame
Dropped ppt/media/image1.png: nothing else in the deck uses it
Wrote newer-deck.pptx
```

To replace pictures in two decks, or several pictures, run it once for each, each time on the
deck the last run wrote. Then check the result with `check-deck`.

## Errors and exit codes

### check-deck

| Exit | When | What to do |
|---|---|---|
| 0 | Every check passed (NOTEs allowed). | |
| 1 | At least one FAIL. | Read the FAIL lines: each says what was checked and what was wrong. |
| 2 | Bad arguments (usage is printed), a missing file, a folder, a bad deck (not a zip, or no `ppt/presentation.xml`) or a bad Word document. A settings file must be a UTF-8 JSON object. Unknown keys, mixed deck-only and manuscript-only keys, values of the wrong kind, invalid patterns, patterns without a group in parentheses and missing required patterns are refused. | Read the line on stderr. It names the file and problem or the pattern missing from the combined settings. |
| 3 | An unexpected error (a bug). | Nothing was written. Report it with the command you ran. |
| 130 | Stopped with Ctrl-C. | |

It never prints a Python traceback, and it never writes or changes a file.

### replace-picture

| Exit | When | What to do |
|---|---|---|
| 0 | The new deck was written (or, with `--dry-run`, would be). | |
| 1 | Refused: the deck or image is missing or unreadable; the image is not PNG, JPEG, TIFF or SVG, or its size cannot be read; the fallback is not a PNG; no slide or several match (they are named); the slide has no picture, or several and no `--picture`, or fewer than K; the picture is linked, not held in the deck, or takes its place from the layout; a group round the picture shears it (ungroup it first) or has no width or height; `--out` exists or its folder does not; an SVG with no `--fallback` and no `rsvg-convert`; `rsvg-convert` failed, took over 60 seconds or made no PNG. | The one line on stderr says which, and what to give or install. Nothing was written. |
| 2 | Bad arguments (usage is printed), or `--fallback` with an image that is not an SVG. | |
| 3 | An unexpected error (a bug). | Report it with the command you ran. |
| 130 | Stopped with Ctrl-C. | |

A stop or an error that comes once the new deck is in place says where it is.

It writes the new deck beside `--out` under a temporary name and puts the completed deck in
place only if `--out` still does not exist. A forced stop can leave the temporary file behind
(`.replace-picture-….pptx`). On a disk without hard links, such as exFAT, it takes the name
`--out` with an empty file and renames the finished deck over it, so a forced stop at that instant
can leave an empty file there, never part of a deck.

## Testing

From the checkout, with the dev tools in `.venv/` (see Contributing):

```bash
.venv/bin/pytest
.venv/bin/ruff check .
```

The suite needs no network and no program beyond Python: every deck, manuscript and image in it
is made up by `tests/deckkit.py` and `tests/samples.py`, and `rsvg-convert` is replaced by a
stand-in, `tests/stubs/rsvg-convert`, that `tests/conftest.py` links onto each test's `PATH`.
`tests/tier1/` tests the readers, the settings, the text rules, the checks, image sizes, fitting
and the XML edits; `tests/tier2/` runs the commands as a user does, mostly by calling their
`main`, a few as programs. No test is slow. Coverage: 98% of lines (27 December 2026), 318 tests,
about 4 seconds.

`tests/tier2/test_readme.py` checks that the marked examples print exactly what this README shows.

**Manual checks (Tier 3)**, read only, against a book's real decks:

```bash
shasum -a 256 DECK.pptx DECK2.pptx MANUSCRIPT.docx > before.sha256
check-deck DECK.pptx DECK2.pptx --manuscript MANUSCRIPT.docx --settings SETTINGS.json -q
shasum -a 256 -c before.sha256
```

The result should agree with any earlier check of the same files, and the checksums must still
match. For `replace-picture`, on copies in a scratch folder: a `--dry-run`, then the real run;
compare the two decks' parts (only the slide, its relationships, `[Content_Types].xml` and the
media should differ); run `check-deck` on the result; and open it in PowerPoint and Keynote.

## Known limitations and non-goals

- Slide text comes from text boxes and placeholders. Only `check-deck --tables` also reads
  tables. Charts and SmartArt are always left out. With `--tables`, any text held in a cell that a
  merge hides is read too, so it can satisfy a check although the slide does not show it.
- Only the manuscript's body is read, not its notes, headers or text boxes.
- `check-deck` only reports; it never fixes a deck.
- `replace-picture` replaces one picture a run, and edits slides whose XML uses the usual
  `p:`, `a:` and `r:` prefixes PowerPoint writes; it refuses any other.
- It does not convert EPS or AI files: give it an SVG, PNG, JPEG or TIFF.

## Notes for users

- 31 December 2026 — `check-deck` takes `--tables`, which also reads the text in slide tables.
  Without it nothing changes.
- 31 December 2026 — `replace-picture` takes `--json`. A picture that hangs over the left or top
  edge of its slide now has its place printed correctly: 2.54 cm to the left reads `-2.54`, where
  it used to read `-3.46`.
- 30 December 2026 — `check-deck` now combines repeated `--settings` files, with later keys winning.
- 30 December 2026 — `check-deck` now gives each deck's counts and the slides matched by
  no rule in a NOTE and in the JSON `deck_counts` array. Look at those slides even on decks
  that passed before. A mistyped title can keep a slide out of the checks.
- 27 December 2026: run `check-deck` again on anything that passed before. A figure number used for
  two different figures now fails, and so does a figure called out by itself whose caption and
  credit are not found; a figure typed as one paragraph with line breaks is found again; an address
  in the manuscript with no QR slide fails; a caption or credit inside a longer one, or one ending
  in a figure inside a longer number, no longer passes. A caption ending in raised digits ("m²")
  passes with or without them, and a NOTE says which the slide has; another address on a QR slide
  is a NOTE too. Decks that differ only in colour words no longer fail over commas, and a
  `picture_slides` entry ending in a figure no longer takes in longer numbers.
- 27 December 2026: `replace-picture` replaces a turned picture in an evenly resized group, keeps an
  image another part names with other capitals or `%20`, names the group it refuses, and says
  where the new deck is if it is stopped after writing it.
- 26 December 2026: `check-deck` is stricter, so a deck that passed before may now fail: for a QR
  address that does not stand whole (a longer one that begins or ends with the right one no longer
  passes), a figure whose caption has a line break in Word (now counted), a different number at a
  caption's end that Word has not raised or made a note, no picture on a slide that
  `picture_slides` names, or a comma that differs between two decks away from a colour word. A
  callout with no caption and credit after it is named in a NOTE. Accented titles, placeholders and
  picture slides now match however the accent is encoded.
- 26 December 2026: `replace-picture` keeps an image another slide names by its whole path, keeps a
  picture's proportions inside resized groups (and refuses a group that shears it), and gives
  `--out` its name only when the deck is whole.
- 28 November 2026: `check-deck` is new.
- 28 November 2026: `replace-picture` is new.

## Contributing

Dev tools only, never needed to run the commands:
`/usr/bin/python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt`. Every change
starts with a failing test.
