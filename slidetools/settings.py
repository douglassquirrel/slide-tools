"""Read and combine check-deck settings, checking each file's keys and patterns."""

import json
import re

# Each section has required and optional keys.
SHARED_PATTERNS = ("callout", "caption", "credit")
SECTIONS = {
    "figures": (("slide_title", *SHARED_PATTERNS), ("placeholders",)),
    "qr": (("slide_title", "address"), ("placeholders",)),
    "alt_text": ((), ("marker", "min_length")),
}
PATTERNS = {"slide_title", "callout", "caption", "credit", "address"}
TOP = ("alt_text", "colour_words", "figures", "picture_slides", "qr", "title")
# Keys exclusive to check-manuscript, 30 December 2026.
MANUSCRIPT_TOP = (
    "notes", "multi_paragraph_notes", "no_links_in_notes", "margins_inches", "page_size",
    "headers_footers_empty", "max_embedded_images", "word_count", "old_titles",
    "placeholders", "line_spacing", "tag_pairs", "counts", "tables", "list_of_figures",
)
MANUSCRIPT_FIGURES = ("expect", "caption_no_full_stop")
OBJECT = "a JSON object, {…}"


class SettingsError(Exception):
    """The settings cannot be used; the message says why."""


def load_settings(path):
    """The settings in the file at `path`, checked, with defaults filled in."""
    return load_settings_files([path])[0]


def load_settings_files(paths):
    """Return the combined settings and one NOTE per file with skipped keys."""
    out = {"alt_text": {"marker": "ALT TEXT:", "min_length": 1}}
    skipped = {}
    multiple = len(paths) > 1
    for path in paths:
        settings = _read(path)
        try:
            if multiple:
                keys = _separate(settings)
                if keys:
                    skipped[path] = keys
            _merge(out, settings, multiple)
        except SettingsError as error:
            raise SettingsError(f"{path}: {error}") from None
    for section in SECTIONS:
        if section in out:
            _required(section, out[section], skipped)
    notes = []
    for path, keys in skipped.items():
        noun = "setting" if len(keys) == 1 else "settings"
        names = ", ".join(f'"{key}"' for key in keys)
        notes.append(f"{path}: skipped check-manuscript {noun} {names}")
    return out, notes


def _separate(settings):
    """Refuse mixed files and return the names of manuscript-only settings removed."""
    deck = []
    manuscript = {}

    def classify(values, deck_keys, manuscript_keys, shared, prefix=""):
        for key in values:
            if key in manuscript_keys:
                manuscript[prefix + key] = (values, key)
            elif key in deck_keys and key not in shared:
                deck.append(prefix + key)

    classify(settings, TOP, MANUSCRIPT_TOP, ("title", "figures"))
    figures = settings.get("figures")
    if isinstance(figures, dict):
        needed, optional = SECTIONS["figures"]
        classify(figures, needed + optional, MANUSCRIPT_FIGURES, SHARED_PATTERNS, "figures.")
    if not manuscript:
        return []
    if deck:
        raise SettingsError(
            f'separate the check-deck setting "{deck[0]}" and the check-manuscript setting '
            f'"{next(iter(manuscript))}" into different files'
        )
    _known(settings, ("title", "figures") + MANUSCRIPT_TOP, "")
    if isinstance(figures, dict):
        _known(figures, SHARED_PATTERNS + MANUSCRIPT_FIGURES, "figures.")
    for values, key in manuscript.values():
        values.pop(key)
    if figures == {}:
        settings.pop("figures")
    return list(manuscript)


def _read(path):
    try:
        with open(path, encoding="utf-8") as file:
            raw = file.read()
    except FileNotFoundError:
        raise SettingsError(f"{path}: no such file") from None
    except IsADirectoryError:
        raise SettingsError(f"{path}: a folder, not a settings file") from None
    except UnicodeDecodeError:
        raise SettingsError(f"{path}: not UTF-8 text") from None
    try:
        settings = json.loads(raw)
    except json.JSONDecodeError as error:
        raise SettingsError(
            f"{path}: not valid JSON (line {error.lineno}, column {error.colno}: {error.msg})"
        ) from None
    if not isinstance(settings, dict):
        raise SettingsError(f"{path}: the settings must be {OBJECT}")
    return settings


def _required(section, value, skipped=None):
    for key in SECTIONS[section][0]:
        if key in value:
            continue
        if skipped is None:
            raise SettingsError(f'{section} needs "{key}"')
        message = f"the settings together lack {section}.{key}"
        if key not in SHARED_PATTERNS:
            message += " (a deck settings file gives it)"
        names = [
            name for keys in skipped.values() for name in keys if name.startswith(section + ".")
        ]
        if names:
            message += f" (skipped in this section: {', '.join(dict.fromkeys(names))})"
        raise SettingsError(message)


def _merge(out, settings, multiple):
    _known(settings, TOP, "")
    if "title" in settings:
        _text(settings["title"], "title")
    for name in ("colour_words", "picture_slides"):
        if name in settings:
            _texts(settings[name], name)
    out.update((key, value) for key, value in settings.items() if key not in SECTIONS)
    for section, (needed, optional) in SECTIONS.items():
        if section not in settings:
            continue
        value = settings[section]
        if not isinstance(value, dict):
            raise SettingsError(f"{section} must be {OBJECT}")
        _known(value, needed + optional, f"{section}.")
        if not multiple:
            _required(section, value)
        checked = out.setdefault(section, {})
        checked.update(value)
        for key in needed:
            if key in PATTERNS and key in value:
                _pattern(value[key], f"{section}.{key}")
        if "placeholders" in optional:
            checked.setdefault("placeholders", [])
            _texts(checked["placeholders"], f"{section}.placeholders")
        if section == "alt_text":
            _text(checked["marker"], "alt_text.marker")
            length = checked["min_length"]
            if isinstance(length, bool) or not isinstance(length, int) or length < 0:
                raise SettingsError("alt_text.min_length must be a whole number, 0 or more")


def _known(value, keys, prefix):
    for key in value:
        if key not in keys:
            known = ", ".join(sorted(keys))
            raise SettingsError(f'unknown setting "{prefix}{key}" (known: {known})')


def _text(value, name):
    if not isinstance(value, str):
        raise SettingsError(f"{name} must be text")
    if not value.strip():
        raise SettingsError(f"{name} must not be empty")


def _texts(value, name):
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise SettingsError(f"{name} must be a list of texts")


def _pattern(value, name):
    _text(value, name)
    try:
        compiled = re.compile(value)
    except re.error as error:
        raise SettingsError(f'{name} is not a valid pattern ("{value}"): {error}') from None
    if compiled.groups < 1:
        raise SettingsError(f"{name} needs a group in parentheses: the part of the match it keeps")
