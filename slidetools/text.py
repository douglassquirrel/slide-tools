"""How text is compared: NFC, with each run of white space as one space."""

import re
import unicodedata

SPACE = re.compile(r"\s+")
# What an address may stand straight after, and the punctuation that may stand between an
# address and the next white space without being part of it.
OPENING = "([{<\"'‘“—–"
CLOSING = ".,;:!?…)]}>\"'’”"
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


def contains_address(text, address):
    """Whether `text` holds the whole `address`, not as part of a longer one; both normalised,
    never for an empty address."""
    address = normal(address)
    before = rf"(?<![^\s{re.escape(OPENING)}])"
    after = rf"(?=[{re.escape(CLOSING)}]*(?:\s|$|[—–]))"
    return bool(address) and bool(re.search(before + re.escape(address) + after, normal(text)))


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
        rest, removed = re.subn(word, "", match.group(), flags=re.IGNORECASE)
        return ", " if rest.count(",") > removed else _space_after_removal(match)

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
