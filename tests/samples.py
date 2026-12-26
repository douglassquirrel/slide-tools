"""An invented book whose manuscript and two decks agree, to be spoiled one way at a time."""

import copy
import json

from tests.deckkit import make_deck, make_docx

SETTINGS = {
    "title": "Herding Cats",
    "figures": {
        "slide_title": r"^Figure ([\dIVX]+\.\d+)",
        "callout": r"\[Figure ([\dIVX]+\.\d+)\]",
        "caption": r"\[([^\]]+)\]",
        "credit": r"\[Credit: ([^\]]*)\]",
    },
    "qr": {
        "slide_title": r"^QR code (\d+)\.1",
        "address": r"(?:See|Visit) (https?://\S+?) or scan the QR code",
        "placeholders": ["[URL to add]", "TKTKTK"],
    },
    "picture_slides": ["Table 2.1"],
    "alt_text": {"marker": "ALT TEXT:", "min_length": 20},
    "colour_words": ["greyscale", "grayscale", "colour", "color", "for print", "for the ebook"],
}

MANUSCRIPT = [
    "Chapter 1",
    "Cats do not herd. See https://cats.example/1 or scan the QR code.",
    "[Figure 1.1]",
    ["[A cat ignoring a sheepdog", ("3", "superscript"), "]"],
    "[Credit: Photo by A. Painter, CC BY 4.0.]",
    "Chapter 2",
    "Visit https://cats.example/2?v=“x” or scan the QR code below.",
    "[Figure 2.1]",
    "[The herding loop]",
    "[Credit: Diagram by the author.]",
]


def slides(mode="greyscale, for print"):
    """The slides of the deck for `mode`: a cover, two figures, a table image, two QR codes."""
    return [
        {"texts": ["Herding Cats", f"Art manuscript ({mode})"], "notes": "Cover"},
        {
            "texts": ["Figure 1.1", "A cat ignoring a sheepdog", "Photo by A. Painter, CC BY 4.0."],
            "pictures": 1,
            "notes": "ALT TEXT: A grey cat sits with its back to a sheepdog.",
        },
        {
            "texts": ["Figure 2.1", "The herding loop", "Diagram by the author."],
            "pictures": 1,
            "notes": f"ALT TEXT: Four boxes in a loop, drawn in {mode.split(',')[0]}.",
        },
        {
            "texts": ["Table 2.1 - Row 1 Image"],
            "pictures": 1,
            "notes": "ALT TEXT: A small drawing of a cat in a box.",
        },
        {
            "texts": ["QR code 1.1", "https://cats.example/1"],
            "pictures": 1,
            "notes": "ALT TEXT: QR code linking to https://cats.example/1",
        },
        {
            "texts": ["QR code 2.1", "https://cats.example/2?v=“x”"],
            "pictures": 1,
            "notes": "ALT TEXT: QR code linking to https://cats.example/2?v=“x”",
        },
    ]


def colour_slides():
    return slides("colour, for the ebook")


def write_book(folder, grey=None, colour=None, manuscript=None, settings=None, title="Herding Cats"):
    """Write the manuscript, both decks and the settings into `folder`; return their paths."""
    folder.mkdir(parents=True, exist_ok=True)
    paths = {
        "grey": make_deck(folder / "grey deck.pptx", slides() if grey is None else grey, title=title),
        "colour": make_deck(
            folder / "colour deck.pptx",
            colour_slides() if colour is None else colour,
            title=title,
        ),
        "manuscript": make_docx(folder / "book.docx", MANUSCRIPT if manuscript is None else manuscript),
        "settings": folder / "settings.json",
    }
    paths["settings"].write_text(
        json.dumps(SETTINGS if settings is None else settings), encoding="utf-8"
    )
    return paths


def spoiled(slide_list, index, **changes):
    """A copy of `slide_list` with slide `index` (0 for the cover) changed."""
    out = copy.deepcopy(slide_list)
    out[index].update(changes)
    return out
