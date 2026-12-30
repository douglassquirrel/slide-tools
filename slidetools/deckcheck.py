"""The checks check-deck makes: one or two decks against a manuscript and the settings."""

import os
import re
from dataclasses import dataclass, field

from slidetools.manuscript import Survey, addresses, survey
from slidetools.text import (
    alt_text,
    contains,
    contains_address,
    contains_whole,
    normal,
    other_addresses,
    set_aside,
)

STATUS = {"OK": "OK  ", "FAIL": "FAIL", "NOTE": "NOTE"}
SUPERSCRIPTS = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")


def _count(n, noun, suffix="s"):
    return f"{n} {noun}" + ("" if n == 1 else suffix)


@dataclass
class DeckCounts:
    """Slides matched by each rule, distinct figure numbers on slides (even those
    absent from the manuscript) and distinct addresses checked against QR slides."""

    deck: str
    figure_slides: int = 0
    figures: int = 0
    qr_slides: int = 0
    addresses: int = 0
    other_picture_slides: int = 0
    unmatched_slides: list[int] = field(default_factory=list)

    def note(self, settings):
        parts = []
        if "figures" in settings:
            parts.append(
                f"{_count(self.figure_slides, 'figure slide')} ({_count(self.figures, 'figure')})"
            )
        if "qr" in settings:
            parts.append(
                f"{_count(self.qr_slides, 'QR slide')} ({_count(self.addresses, 'address', 'es')})"
            )
        if "picture_slides" in settings:
            parts.append(_count(self.other_picture_slides, "other listed picture slide"))
        unmatched = "none"
        if self.unmatched_slides:
            label = "slide" if len(self.unmatched_slides) == 1 else "slides"
            unmatched = label + " " + ", ".join(map(str, self.unmatched_slides))
        parts.append(f"matched by no rule: {unmatched}")
        return f"{self.deck}: " + ", ".join(parts)


class Report:
    """The lines of a check, each OK, FAIL or NOTE and what was checked."""

    def __init__(self):
        self.checks = []  # (status, message)
        self.deck_counts = []

    def add(self, status, message):
        self.checks.append((status, message))

    def check(self, passed, message, why="", soft=False):
        """OK if `passed`, else FAIL (a NOTE if `soft`), with `why` after the message."""
        if passed:
            self.add("OK", message)
        else:
            self.add("NOTE" if soft else "FAIL", f"{message}: {why}" if why else message)

    @property
    def lines(self):
        return [f"{STATUS[status]} {message}" for status, message in self.checks]

    @property
    def fails(self):
        return sum(1 for status, _ in self.checks if status == "FAIL")

    def result(self):
        return "RESULT: PASS" if not self.fails else f"RESULT: {self.fails} FAIL(S)"


def check(decks, paragraphs, settings, manuscript_name=""):
    """A Report on `decks` (one or two read Decks) against the manuscript's `paragraphs`."""
    report = Report()
    said = (
        survey(paragraphs, settings["figures"])
        if "figures" in settings
        else Survey({}, [], [], [], {})
    )
    found_addresses = addresses(paragraphs, settings["qr"]["address"]) if "qr" in settings else []
    report.add(
        "NOTE",
        f"manuscript {manuscript_name}: {len(said.found)} figures,"
        f" {len(found_addresses)} addresses",
    )
    for number in said.noted:
        report.add(
            "NOTE",
            f"manuscript {manuscript_name}: Figure {number} has a callout but no caption and"
            " credit after it",
        )
    for number in said.nowhere:
        report.add(
            "FAIL",
            f"manuscript {manuscript_name}: Figure {number} is called out but no figure for it is"
            " found; it may be unfinished (a caption or credit line missing or mistyped)",
        )
    for number in said.clashing:
        report.add(
            "FAIL",
            f"manuscript {manuscript_name}: Figure {number} is called out twice with a different"
            " caption or credit",
        )
    for deck in decks:
        _deck(report, deck, settings, said, found_addresses)
    if len(decks) == 2:
        _pair(report, decks, settings.get("colour_words", []))
    return report


def _deck(report, deck, settings, said, found_addresses):
    name = deck.path
    size = os.path.getsize(deck.path) / 1e6
    report.add("NOTE", f"{name}: {len(deck.slides)} slides, {size:.1f} MB")
    if "title" in settings:
        title = settings["title"]
        wanted = normal(title)
        report.check(
            wanted in normal(deck.title),
            f'{name}: title property contains "{title}"',
            f"it is “{deck.title}”",
        )
        first = deck.slides[0].text if deck.slides else ""
        report.check(wanted in normal(first), f'{name}: slide 1 contains "{title}"')
    alt = settings["alt_text"]
    counts = DeckCounts(str(name))
    shown = set()
    chapters = set()
    checked_addresses = set()
    for slide in deck.slides:
        where = f"{name} slide {slide.number}, {slide.title}"
        required = _is_picture_slide(settings, slide.title)
        figure = _match(settings, "figures", slide.title)
        if figure is not None:
            counts.figure_slides += 1
            shown.add(figure)
            _figure(report, where, slide, figure, said, settings["figures"], alt, required)
            continue
        chapter = _match(settings, "qr", slide.title)
        if chapter is not None:
            counts.qr_slides += 1
            chapters.add(int(chapter))
            address = _qr(
                report, where, slide, chapter, found_addresses, settings["qr"], alt, required
            )
            if address:
                checked_addresses.add(normal(address))
            continue
        if required:
            counts.other_picture_slides += 1
            _picture(report, where, slide, soft=False)
            _alt(report, where, slide, alt)
        else:
            counts.unmatched_slides.append(slide.number)
    if "figures" in settings:
        missing = [number for number in said.found if number not in shown]
        report.check(
            not missing,
            f"{name}: every figure in the manuscript has a slide ({len(said.found)})",
            "none for " + ", ".join(missing),
        )
    if "qr" in settings:
        missing = _without_a_slide(found_addresses, chapters)
        report.check(
            not missing,
            f"{name}: every address in the manuscript has a QR slide ({len(found_addresses)})",
            "none for " + ", ".join(missing),
        )
    counts.figures = len(shown)
    counts.addresses = len(checked_addresses)
    report.deck_counts.append(counts)
    report.add("NOTE", counts.note(settings))


def _without_a_slide(found_addresses, chapters):
    """"chapter N (address)" for each address with no QR slide: one that an earlier chapter's
    slide carries already is not counted again."""
    carried = set()
    missing = []
    for number, address in enumerate(found_addresses, 1):
        if number in chapters:
            carried.add(address)
        elif address not in carried:
            missing.append(f"chapter {number} ({address})")
    return missing


def _is_picture_slide(settings, title):
    title = normal(title)
    return any(_begins(title, normal(start)) for start in settings.get("picture_slides", []))


def _begins(title, start):
    """Whether `title` begins with `start`; "Figure 1.1" does not begin "Figure 1.10"."""
    longer_number = start[-1:].isdecimal() and title[len(start) : len(start) + 1].isdecimal()
    return title.startswith(start) and not longer_number


def _match(settings, section, title):
    if section not in settings:
        return None
    matched = re.search(settings[section]["slide_title"], normal(title))
    return matched.group(1) if matched else None


def _figure(report, where, slide, number, said, setting, alt, required):
    if number not in said.found:
        report.check(False, f"{where}: in the manuscript", f"there is no Figure {number}")
    else:
        caption, credit = said.found[number]
        _caption(report, where, slide, caption, said.raised.get(number))
        report.check(
            contains_whole(slide.text, credit),
            f"{where}: credit line as in the manuscript",
            f"the slide lacks “{credit}”",
            soft=any(contains(credit, text) for text in setting["placeholders"]),
        )
    _picture(report, where, slide, soft=not required)
    _alt(report, where, slide, alt)


def _caption(report, where, slide, caption, raised):
    """The caption's check. `raised` is (digits, caption with them) where the manuscript's
    caption ends in raised digits that are no note reference: the slide may show them or not."""
    digits, with_them = raised or ("", "")
    forms = [caption]
    if digits:
        start = with_them[: -len(digits)]
        forms = [with_them, start + digits.translate(SUPERSCRIPTS), caption]
    shown = next((form for form in forms if contains_whole(slide.text, form)), None)
    either = f" (with or without the raised “{digits}”)" if digits else ""
    report.check(
        shown is not None,
        f"{where}: caption as in the manuscript",
        f"the slide lacks “{caption}”{either}",
    )
    if digits and shown is not None:
        report.add(
            "NOTE",
            f"{where}: the manuscript's caption ends in a raised “{digits}” that is no note"
            f" reference; the slide has “{shown}”",
        )


def _qr(report, where, slide, chapter, found_addresses, setting, alt, required):
    """Check a QR slide and return the address tested, if its chapter has one."""
    _alt(report, where, slide, alt)
    index = int(chapter) - 1
    address = None
    message = f"{where}: slide and notes carry chapter {chapter}'s address"
    if not 0 <= index < len(found_addresses):
        report.check(False, message, f"the manuscript has only {len(found_addresses)} addresses")
    else:
        address = found_addresses[index]
        lacking = [
            what for what, text in (("slide", slide.text), ("notes", slide.notes))
            if not contains_address(text, address)
        ]
        why = "the " + " and the ".join(lacking) + (" lack it" if len(lacking) > 1 else " lacks it")
        report.check(not lacking, f"{message} ({address})", why)
        others = other_addresses(f"{slide.text}\n{slide.notes}", address)
        if others:
            report.add(
                "NOTE", f"{where}: another address on the slide or in its notes: {', '.join(others)}"
            )
    left = [text for text in setting["placeholders"] if contains(slide.notes, text)]
    if setting["placeholders"]:
        report.check(
            not left,
            f"{where}: no placeholder in the notes",
            "found " + ", ".join(f"“{text}”" for text in left),
        )
    _picture(report, where, slide, soft=not required)
    return address


def _picture(report, where, slide, soft):
    report.check(slide.pictures >= 1, f"{where}: picture placed", "there is none", soft=soft)


def _alt(report, where, slide, alt):
    marker, least = alt["marker"], alt["min_length"]
    text = alt_text(slide.notes, marker)
    if text is None:
        why = f"no line holds “{marker}”"
    elif not text:
        why = "it is empty"
    else:
        why = f"it has only {len(text)}"
    report.check(
        text is not None and len(text) >= least,
        f"{where}: alt text in the notes ({least} characters or more)",
        why,
    )


def _pair(report, decks, words):
    first, second = (deck.slides for deck in decks)
    report.check(
        len(first) == len(second),
        f"both decks have the same number of slides ({len(first)})"
        if len(first) == len(second)
        else "both decks have the same number of slides",
        f"{len(first)} and {len(second)}",
    )
    differ = [
        a.number
        for a, b in zip(first, second)
        if set_aside(a.text, words) != set_aside(b.text, words)
        or set_aside(a.notes, words) != set_aside(b.notes, words)
    ]
    report.check(
        not differ,
        "both decks' text and notes are the same apart from the colour words",
        ("slide " if len(differ) == 1 else "slides ") + ", ".join(map(str, differ)) + " differ"
        + ("s" if len(differ) == 1 else ""),
    )
