"""Every word supplied to deckkit belongs on the slide where we put it."""

import json
import random

from slidetools import check_deck
from slidetools.deck import read_deck
from tests import deckkit, samples


def _shape(rng, expected):
    """Remember the words before splitting paragraphs into formatting runs."""
    paragraphs = []
    for _ in range(rng.randrange(1, 5)):
        words = []
        for _ in range(rng.randrange(6)):
            stem = rng.choice(["cat", "café", "cafe\u0301", "水", "🦊", "<box>", "A&B"])
            word = f"{stem}{len(expected)}"
            expected.append(word)
            words.append(word)
        text = rng.choice([" ", "  ", "\t", "\v", "\u00a0"]).join(words)
        cuts = sorted(rng.choices(range(len(text) + 1), k=rng.randrange(5)))
        paragraphs.append([text[a:b] for a, b in zip([0, *cuts], [*cuts, len(text)])])
    return paragraphs


def _slide(rng):
    title = rng.choice(["", "Figure 1.1", "QR code 2.1", "Table 2.1", "Herding Cats"])
    expected = title.split()
    texts = [title] if title else []
    texts.extend(_shape(rng, expected) for _ in range(rng.randrange(4)))
    group = [_shape(rng, expected) for _ in range(rng.randrange(3))]
    slide = {"texts": texts, "group": group, "notes": rng.choice([None, "", "ALT TEXT: notes only"])}
    # Use deckkit's raw shape slot for real p:ph elements, sometimes inside nested groups.
    placeholders = []
    for index in range(rng.randrange(4)):
        kind = rng.choice(["title", "ctrTitle", "subTitle", "body", "obj", "ftr", "sldNum"])
        shape = deckkit.text_shape(_shape(rng, expected), 20 + index, placeholder=kind)
        for depth in range(rng.randrange(3)):
            shape = deckkit.picture_group(shape, 30 + 2 * index + depth, 1000, 1000)
        placeholders.append(shape)
    if placeholders:
        slide["picture_xml"] = "".join(placeholders)
    else:
        slide["pictures"] = rng.randrange(3)
    return slide, expected


def test_check_deck_preserves_words_on_each_slide(tmp_path, capsys):
    rng = random.Random(20261231)
    manuscript = deckkit.make_docx(tmp_path / "book.docx", samples.MANUSCRIPT)
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps(samples.SETTINGS), encoding="utf-8")
    for case in range(300):
        slides, expected = [], []
        for _ in range(rng.randint(1, 5)):
            slide, words = _slide(rng)
            slides.append(slide)
            expected.append(words)
        order = list(range(1, len(slides) + 1))
        rng.shuffle(order)
        path = deckkit.make_deck(tmp_path / f"deck-{case}.pptx", slides, order=order)
        before = path.read_bytes()
        code = check_deck.main([str(path), "--manuscript", str(manuscript),
                                "--settings", str(settings), "--json"])
        out, err = capsys.readouterr()
        # A random deck need not agree with the manuscript. A refusal or crash is a failure.
        assert code in (0, 1) and not err, (case, code, err)
        assert code == int(json.loads(out)["fails"] > 0), case
        deck = read_deck(path)
        assert len(deck.slides) == len(order), case
        for slide, number in zip(deck.slides, order):
            assert slide.text.split() == expected[number - 1], (case, slide.part)
        assert path.read_bytes() == before, case
