"""The check-deck settings file: one JSON object, every key known, every pattern compiled."""

import json
import re

# Each section: (the keys it needs, the keys it may have, the patterns among them).
SECTIONS = {
    "figures": (("slide_title", "callout", "caption", "credit"), ("placeholders",)),
    "qr": (("slide_title", "address"), ("placeholders",)),
    "alt_text": ((), ("marker", "min_length")),
}
PATTERNS = {"slide_title", "callout", "caption", "credit", "address"}
TOP = ("alt_text", "colour_words", "figures", "picture_slides", "qr", "title")
OBJECT = "a JSON object, {…}"


class SettingsError(Exception):
    """The settings cannot be used; the message says why."""


def load_settings(path):
    """The settings in the file at `path`, checked, with defaults filled in."""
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
    try:
        return _checked(settings)
    except SettingsError as error:
        raise SettingsError(f"{path}: {error}") from None


def _checked(settings):
    if not isinstance(settings, dict):
        raise SettingsError(f"the settings must be {OBJECT}")
    _known(settings, TOP, "")
    if "title" in settings:
        _text(settings["title"], "title")
    for name in ("colour_words", "picture_slides"):
        if name in settings:
            _texts(settings[name], name)
    out = dict(settings)
    out["alt_text"] = {"marker": "ALT TEXT:", "min_length": 1}
    for section, (needed, optional) in SECTIONS.items():
        if section not in settings:
            continue
        value = settings[section]
        if not isinstance(value, dict):
            raise SettingsError(f"{section} must be {OBJECT}")
        _known(value, needed + optional, f"{section}.")
        for key in needed:
            if key not in value:
                raise SettingsError(f'{section} needs "{key}"')
        checked = dict(out.get(section) or {}, **value) if section == "alt_text" else dict(value)
        for key in needed:
            if key in PATTERNS:
                _pattern(value[key], f"{section}.{key}")
        if "placeholders" in optional:
            checked["placeholders"] = value.get("placeholders", [])
            _texts(checked["placeholders"], f"{section}.placeholders")
        if section == "alt_text":
            _text(checked["marker"], "alt_text.marker")
            length = checked["min_length"]
            if isinstance(length, bool) or not isinstance(length, int) or length < 0:
                raise SettingsError("alt_text.min_length must be a whole number, 0 or more")
        out[section] = checked
    return out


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
