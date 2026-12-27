"""How text is compared: NFC, with each run of white space as one space."""

import re
import unicodedata

SPACE = re.compile(r"\s+")
# What an address may stand straight after, and the punctuation that may stand between an
# address and the next white space without being part of it.
OPENING = "([{<\"'‘“—–"
# A full stop, comma, slash, hyphen or dash with a figure straight after it: more of a number.
LONGER_NUMBER = r"(?![.,/\-‐-―−]\d)"
CLOSING = ".,;:!?)]}>\"'’”"  # not "…": an address before it has been cut short
# What takes no space before it, or after it, where a colour word is taken out.
BEFORE_NO_SPACE = ("", ".", ",", ";", ":", "!", "?", "…", ")", "]", "}", "’", "”")
AFTER_NO_SPACE = ("(", "[", "{", "‘", "“")


def normal(text):
    """`text` in NFC with each run of white space as one space, trimmed."""
    return SPACE.sub(" ", unicodedata.normalize("NFC", text)).strip()


def contains(text, wanted):
    """Whether `text` holds `wanted`, both normalised; never for empty `wanted`."""
    wanted = normal(wanted)
    return bool(wanted) and wanted in normal(text)


def contains_whole(text, wanted):
    """Whether `text` holds `wanted` with no letter or figure straight before or after it, nor,
    after one that ends in a figure, a longer number ("2025–26", "3.5"); both normalised, never
    for empty `wanted`."""
    wanted = normal(wanted)
    after = r"(?![^\W_])" + (LONGER_NUMBER if wanted[-1:].isdecimal() else "")
    pattern = rf"(?<![^\W_]){re.escape(wanted)}{after}"
    return bool(wanted) and bool(re.search(pattern, normal(text)))


def _standing(address):
    """The pattern for `address` where it stands by itself, not cut short."""
    before = rf"(?<![^\s{re.escape(OPENING)}])"
    closing = re.escape(CLOSING)
    after = rf"(?![{closing}]*\.\.\.)(?=[{closing}]*(?:\s|$|[—–]))"
    return before + re.escape(address) + after


def contains_address(text, address):
    """Whether `text` holds the whole `address`, not as part of a longer one; both normalised,
    never for an empty address."""
    address = normal(address)
    return bool(address) and bool(re.search(_standing(address), normal(text)))


def other_addresses(text, address):
    """Each `http` address in `text` that is not `address`, once each, in order."""
    rest = re.sub(_standing(normal(address)), " ", normal(text))
    found = re.findall(r"https?://\S*", rest, flags=re.IGNORECASE)
    return list(dict.fromkeys(
        other if other.endswith("...") else other.rstrip(CLOSING + "—–") for other in found
    ))


def set_aside(text, words):
    """`text` normalised without each of `words` (whole words, case ignored), the commas beside
    them and any parentheses they alone filled. Every other comma stays."""
    text = normal(text)
    words = [word for word in map(normal, words) if word]
    if not words:
        return text
    choices = "|".join(re.escape(word) for word in sorted(words, key=len, reverse=True))
    word = rf"(?<!\w)(?:{choices})(?!\w)"

    def empty_parentheses(match):
        inside = match.group(1)
        rest = re.sub(word, "", inside, flags=re.IGNORECASE)
        if rest != inside and re.fullmatch(r"[\s,;:]*", rest):
            return _space_after_removal(match)
        return match.group()

    def remove_words(match):
        # A comma on each side parted what stood before from what follows: one stays.
        between = match.group().startswith(",") and match.group().endswith(",")
        return ", " if between else _space_after_removal(match)

    text = re.sub(r"\s*\(([^()]*)\)\s*", empty_parentheses, text)
    with_commas = rf",?\s*{word}(?:\s*,?\s*{word})*\s*,?"
    return normal(re.sub(with_commas, remove_words, text, flags=re.IGNORECASE))


def _space_after_removal(match):
    """What goes where words were taken out: a space, unless punctuation or a bracket is there
    to hold the surviving text apart."""
    following = match.string[match.end() : match.end() + 1]
    preceding = match.string[max(0, match.start() - 1) : match.start()]
    return "" if following in BEFORE_NO_SPACE or preceding in AFTER_NO_SPACE else " "


def alt_text(notes, marker):
    """The text after `marker` on the first line that holds it, trimmed; None if none does."""
    for line in notes.split("\n"):
        if marker in line:
            return line.split(marker, 1)[1].strip()
    return None
