"""The checks check-deck makes: one or two decks against a manuscript and the settings."""

import os
import re

from slidetools.manuscript import addresses, survey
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


class Report:
    """The lines of a check, each OK, FAIL or NOTE and what was checked."""

    def __init__(self):
        self.checks = []  # (status, message)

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
    found, unfound, clashing, raised = (
        survey(paragraphs, settings["figures"]) if "figures" in settings else ({}, [], [], {})
    )
    found_addresses = addresses(paragraphs, settings["qr"]["address"]) if "qr" in settings else []
    report.add(
        "NOTE",
        f"manuscript {manuscript_name}: {len(found)} figures, {len(found_addresses)} addresses",
    )
    for number in unfound:
        report.add(
            "NOTE",
            f"manuscript {manuscript_name}: Figure {number} has a callout but no caption and"
            " credit after it",
        )
    for number, digits in raised.items():
        report.add(
            "NOTE",
            f"manuscript {manuscript_name}: Figure {number}: a raised “{digits}” was dropped from"
            f" the end of the caption “{found[number][0]}” (not a note reference)",
        )
    for number in clashing:
        report.add(
            "FAIL",
            f"manuscript {manuscript_name}: Figure {number} is called out twice with a different"
            " caption or credit",
        )
    for deck in decks:
        _deck(report, deck, settings, found, found_addresses)
    if len(decks) == 2:
        _pair(report, decks, settings.get("colour_words", []))
    return report


def _deck(report, deck, settings, found, found_addresses):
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
    shown = set()
    chapters = set()
    for slide in deck.slides:
        where = f"{name} slide {slide.number}, {slide.title}"
        required = _is_picture_slide(settings, slide.title)
        figure = _match(settings, "figures", slide.title)
        if figure is not None:
            shown.add(figure)
            _figure(report, where, slide, figure, found, settings["figures"], alt, required)
            continue
        chapter = _match(settings, "qr", slide.title)
        if chapter is not None:
            chapters.add(int(chapter))
            _qr(report, where, slide, chapter, found_addresses, settings["qr"], alt, required)
            continue
        if required:
            _picture(report, where, slide, soft=False)
            _alt(report, where, slide, alt)
    if "figures" in settings:
        missing = [number for number in found if number not in shown]
        report.check(
            not missing,
            f"{name}: every figure in the manuscript has a slide ({len(found)})",
            "none for " + ", ".join(missing),
        )
    if "qr" in settings:
        numbers = range(1, len(found_addresses) + 1)
        missing = [str(number) for number in numbers if number not in chapters]
        report.check(
            not missing,
            f"{name}: every address in the manuscript has a QR slide ({len(found_addresses)})",
            "none for chapter " + ", ".join(missing),
        )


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


def _figure(report, where, slide, number, found, setting, alt, required):
    if number not in found:
        report.check(False, f"{where}: in the manuscript", f"there is no Figure {number}")
    else:
        caption, credit = found[number]
        report.check(
            contains_whole(slide.text, caption),
            f"{where}: caption as in the manuscript",
            f"the slide lacks “{caption}”",
        )
        report.check(
            contains_whole(slide.text, credit),
            f"{where}: credit line as in the manuscript",
            f"the slide lacks “{credit}”",
            soft=any(contains(credit, text) for text in setting["placeholders"]),
        )
    _picture(report, where, slide, soft=not required)
    _alt(report, where, slide, alt)


def _qr(report, where, slide, chapter, found_addresses, setting, alt, required):
    _alt(report, where, slide, alt)
    index = int(chapter) - 1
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
    left =[text for text in setting["placeholders"] if contains(slide.notes, text)]
    if setting["placeholders"]:
        report.check(
            not left,
            f"{where}: no placeholder in the notes",
            "found " + ", ".join(f"“{text}”" for text in left),
        )
    _picture(report, where, slide, soft=not required)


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
