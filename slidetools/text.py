"""How text is compared: NFC, with each run of white space as one space."""

import re
import unicodedata

SPACE = re.compile(r"\s+")
# What an address may stand straight after, and the punctuation that may stand between an
# address and the next white space without being part of it.
OPENING = "([{<\"'‘“—–"
CLOSING = ".,;:!?…)]}>\"'’”"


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
    """`text` normalised with each of `words` removed (whole words, case ignored), then any
    parentheses left holding only punctuation and space, then runs of space and commas made
    one space."""
    text = normal(text)
    for word in sorted(words, key=len, reverse=True):
        whole = r"(?<!\w)" + re.escape(normal(word)) + r"(?!\w)"
        text = re.sub(whole, " ", text, flags=re.IGNORECASE)
    text = re.sub(r"\(\s*[\s,;:]*\)", " ", text)
    text = re.sub(r"[\s,]+", " ", text)
    return text.strip()


def alt_text(notes, marker):
    """The text after `marker` on the first line that holds it, trimmed; None if none does."""
    for line in notes.split("\n"):
        if marker in line:
            return line.split(marker, 1)[1].strip()
    return None
