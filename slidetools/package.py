"""A deck's parts as stored, and its relationships and content types edited as text, so
that what is not changed keeps its exact bytes."""

import re

RID_NUMBER = re.compile(r'\bId="rId(\d+)"')
# Capitals too: in the package format two names that differ only in them are one name.
MEDIA = re.compile(r"ppt/media/image(\d+)\.[^/]+$", re.IGNORECASE)


def next_rid(rels, also=()):
    """The relationship id one past the highest rIdN in `rels` and in `also`."""
    numbers = [int(n) for n in RID_NUMBER.findall(rels)]
    numbers += [int(rid[3:]) for rid in also if rid.startswith("rId") and rid[3:].isdigit()]
    return f"rId{max(numbers, default=0) + 1}"


def add_relationship(rels, rid, kind, target):
    """`rels` with one more Relationship at the end."""
    row = f'<Relationship Id="{rid}" Type="{kind}" Target="{target}"/>'
    at = rels.rindex("</Relationships>")
    return rels[:at] + row + rels[at:]


def remove_relationship(rels, rid):
    """`rels` without the Relationship whose Id is `rid`."""
    pattern = r"<Relationship\b[^>]*\bId=\"" + re.escape(rid) + r"\"[^>]*?(?:/>|>\s*</Relationship>)"
    return re.sub(pattern, "", rels, count=1)


def ensure_default(types, extension, content_type):
    """`types` ([Content_Types].xml) with a Default for `extension`, added only if missing."""
    known = re.findall(r'<Default\b[^>]*\bExtension="([^"]*)"', types)
    if extension.lower() in (name.lower() for name in known):
        return types
    at = types.rindex("</Types>")
    return types[:at] + f'<Default Extension="{extension}" ContentType="{content_type}"/>' + types[at:]


def new_media_name(names, extension):
    """ppt/media/imageN.extension, N one past the highest imageN among `names`."""
    numbers = [int(m.group(1)) for m in (MEDIA.match(name) for name in names) if m]
    return f"ppt/media/image{max(numbers, default=0) + 1}.{extension}"
