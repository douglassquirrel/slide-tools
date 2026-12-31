"""replace-picture: put a new image on a deck's slide in place of the old one, in a new deck."""

import argparse
import json
import os
import posixpath
import re
import shutil
import subprocess
import tempfile
import zipfile
from urllib.parse import unquote

from slidetools import cli
from slidetools.cli import Refusal
from slidetools.deck import (
    DeckError,
    read_deck,
    read_entries,
    relationships,
    rels_name,
    target_part,
)
from slidetools.images import CONTENT_TYPES, image_kind, image_size
from slidetools.package import (
    add_relationship,
    ensure_default,
    new_media_name,
    next_rid,
    remove_relationship,
)
from slidetools.picture import PictureError, edit_picture, frame_of, picture_spans, placement
from slidetools.text import normal

NAME = "replace-picture"
RENDER_SECONDS = 60
RENDER_DPI = 300
EMU_PER_INCH = 914400
IMAGE_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"
PREFIXES = {
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}
SHOWN = {"png": "PNG", "jpeg": "JPEG", "tiff": "TIFF", "svg": "SVG"}
FALLBACK_HINT = "give one with --fallback PNG"


def main(argv=None):
    """Run the command; return its exit code."""
    return cli.run(NAME, _parser(), _run, argv)


def _run(args):
    try:
        deck = read_deck(args.deck)
        entries = read_entries(args.deck)
    except DeckError as error:
        raise Refusal(str(error), 1) from None
    image = _read_image(args.image)
    kind = image_kind(image)
    if kind is None:
        raise Refusal(f"{args.image}: not a PNG, JPEG, TIFF or SVG image", 1)
    if args.fallback is not None and kind != "svg":
        raise Refusal("--fallback is only for an SVG image", 2)
    size = image_size(image)
    if size is None:
        raise Refusal(f"{args.image}: cannot read the image's size", 1)
    fallback = None
    if args.fallback is not None:
        fallback = _read_image(args.fallback)
        if image_kind(fallback) != "png" or image_size(fallback) is None:
            raise Refusal(f"{args.fallback}: the fallback must be a PNG image", 1)
    renderer = shutil.which("rsvg-convert") if kind == "svg" and fallback is None else None
    if kind == "svg" and fallback is None and renderer is None:
        raise Refusal(
            "an SVG needs a PNG fallback for programs that cannot show SVG: give one with"
            " --fallback PNG, or install rsvg-convert to make it (brew install librsvg)",
            1,
        )
    out_folder = os.path.dirname(os.path.abspath(args.out))
    if os.path.lexists(args.out):
        raise Refusal(f"{args.out} already exists: give a new name with --out", 1)
    if not os.path.isdir(out_folder):
        raise Refusal(f"{os.path.dirname(args.out) or '.'}: no such folder for --out", 1)

    slide = _slide(deck, args.slide, args.title)
    parts = {info.filename: data for info, data in entries}
    xml = parts[slide.part].decode("utf-8")
    _check_prefixes(xml, slide.number)
    spans = picture_spans(xml)
    where = f"slide {slide.number} (“{slide.title}”)"
    if not spans:
        raise Refusal(f"{where} has no picture", 1)
    if args.picture is None and len(spans) > 1:
        raise Refusal(f"{where} has {len(spans)} pictures: say which with --picture 1 to {len(spans)}", 1)
    number = args.picture or 1
    if number > len(spans):
        raise Refusal(f"{where} has {len(spans)} pictures, not {number}", 1)
    start, end = spans[number - 1]
    old_picture = xml[start:end]
    try:
        placed, old_on_slide, new_on_slide = placement(xml, number, frame_of(old_picture), size)
    except PictureError as error:
        raise Refusal(f"slide {slide.number}, picture {number}: {error}", 1) from None

    rels_part = rels_name(slide.part)
    rels = parts[rels_part].decode("utf-8")
    old_targets = _targets(rels, slide.part)
    names = list(parts)
    blip_kind = "png" if kind == "svg" else kind
    blip_name = new_media_name(names, _extension(blip_kind))
    blip_rid = next_rid(rels)
    svg_name = svg_rid = None
    if kind == "svg":
        svg_name = new_media_name(names + [blip_name], "svg")
        svg_rid = next_rid(rels, also=[blip_rid])
    try:
        new_picture, used = edit_picture(old_picture, blip_rid, svg_rid, placed)
    except PictureError as error:
        raise Refusal(f"slide {slide.number}, picture {number}: {error}", 1) from None
    old_media = old_targets.get(_first_embed(old_picture), "?")

    lines = [
        f"Deck {args.deck}: {where}, picture {number} of {len(spans)} ({old_media})",
        f"Old frame: {_at(old_on_slide)}",
    ]
    new_xml = xml[:start] + new_picture + xml[end:]
    still_used = set(re.findall(r'\br:\w+="([^"]*)"', new_xml))
    new_rels = rels
    for rid in sorted(used - still_used):
        new_rels = remove_relationship(new_rels, rid)
    new_rels = add_relationship(new_rels, blip_rid, IMAGE_REL, _relative(slide.part, blip_name))
    if svg_rid:
        new_rels = add_relationship(new_rels, svg_rid, IMAGE_REL, _relative(slide.part, svg_name))

    changed = {slide.part: new_xml.encode("utf-8"), rels_part: new_rels.encode("utf-8")}
    dropped, kept = [], []
    for rid in sorted(used - still_used):
        target = old_targets.get(rid)
        if target is None or target not in parts:
            continue
        if _used_elsewhere(parts, changed, target):
            kept.append(target)
        else:
            dropped.append(target)
    types_name = "[Content_Types].xml"
    types = parts[types_name].decode("utf-8")
    new_types = ensure_default(types, _extension(blip_kind), CONTENT_TYPES[blip_kind])
    if svg_rid:
        new_types = ensure_default(new_types, "svg", CONTENT_TYPES["svg"])
    for target in dropped:
        new_types = re.sub(r'<Override\b[^>]*PartName="/' + re.escape(target) + r'"[^>]*/>', "", new_types)
    if new_types != types:
        changed[types_name] = new_types.encode("utf-8")

    if not args.dry_run and fallback is None and kind == "svg":
        fallback = _render(renderer, args.image, new_on_slide)
    description, dpi, fallback_info = _describe(args, kind, size, new_on_slide, fallback)
    lines.append(description)
    lines.append(f"Placed: {_at(new_on_slide)}, fitted inside the old frame")
    for target in dropped:
        lines.append(f"{'Would drop' if args.dry_run else 'Dropped'} {target}: nothing else in the deck uses it")
    for target in kept:
        lines.append(f"Kept {target}: another part of the deck uses it")
    if args.dry_run:
        result = f"Dry run: nothing written; would write {args.out}"
    else:
        added = [(blip_name, fallback if kind == "svg" else image)]
        if svg_rid:
            added.append((svg_name, image))
        _write(args, entries, changed, set(dropped), added)
        result = f"Wrote {args.out}"

    if args.json:
        print(json.dumps({
            "deck": args.deck, "slide": slide.number, "title": slide.title,
            "picture": number, "picture_count": len(spans), "old_media": old_media,
            "old_frame": _frame(old_on_slide), "placed": _frame(new_on_slide),
            "image": args.image, "kind": SHOWN[kind], "width": size[0], "height": size[1],
            "dpi": dpi, "fallback": fallback_info, "dropped": dropped, "kept": kept,
            "dry_run": args.dry_run, "out": args.out, "lines": lines, "result": result,
        }, ensure_ascii=False, indent=1))
    else:
        print("\n".join([*lines, result]))
    return 0


def _read_image(path):
    try:
        with open(path, "rb") as file:
            return file.read()
    except FileNotFoundError:
        raise Refusal(f"{path}: no such file", 1) from None
    except IsADirectoryError:
        raise Refusal(f"{path}: a folder, not an image", 1) from None


def _slide(deck, number, title):
    if number is not None:
        if number > len(deck.slides):
            raise Refusal(f"the deck has {len(deck.slides)} slides, not {number}", 1)
        return deck.slides[number - 1]
    wanted = normal(title)
    exact = [s for s in deck.slides if normal(s.title) == wanted]
    if len(exact) == 1:
        return exact[0]
    starting = [s for s in deck.slides if normal(s.title).startswith(wanted)]
    if not starting:
        raise Refusal(f"no slide has a title starting “{title}”", 1)
    if len(starting) > 1:
        numbers = ", ".join(str(s.number) for s in starting)
        raise Refusal(
            f"{len(starting)} slides have titles starting “{title}”: {numbers}; use --slide", 1
        )
    return starting[0]


def _check_prefixes(xml, number):
    root = re.search(r"<p:sld\b[^>]*>", xml)
    declared = dict(re.findall(r'xmlns:(\w+)="([^"]*)"', root.group(0))) if root else {}
    if any(declared.get(prefix) != uri for prefix, uri in PREFIXES.items()):
        raise Refusal(
            f"slide {number} uses XML prefixes this command does not edit (it expects p:, a: and r:"
            " as PowerPoint writes them)",
            1,
        )


def _targets(rels, part):
    out = {}
    for row in re.findall(r"<Relationship\b[^>]*>", rels):
        values = dict(re.findall(r'(\w+)="([^"]*)"', row))
        if values.get("TargetMode") != "External" and "Id" in values and "Target" in values:
            out[values["Id"]] = target_part(part, values["Target"])
    return out


def _first_embed(picture):
    found = re.search(r'<a:blip\b[^>]*r:embed="([^"]*)"', picture)
    return found.group(1) if found else None


def _used_elsewhere(parts, changed, target):
    """Whether any relationships part names `target`, whatever its capitals or `%20`, read as
    text and by the XML parser, so that no way of writing one hides it."""
    now = {**parts, **changed}
    wanted = _same_part(target)
    for name in parts:
        if not name.endswith(".rels"):
            continue
        folder = posixpath.dirname(posixpath.dirname(name))
        source = posixpath.join(folder, posixpath.basename(name)[: -len(".rels")])
        named = list(_targets(now[name].decode("utf-8", "replace"), source).values())
        try:
            named += relationships(now, source, name).values()
        except DeckError:
            pass  # not well-formed XML: what the text shows is all there is to go by
        if wanted in map(_same_part, named):
            return True
    return False


def _same_part(name):
    """What two names of one part have in common."""
    return unquote(name).casefold()


def _relative(part, target):
    return posixpath.relpath(target, posixpath.dirname(part))


def _extension(kind):
    return {"jpeg": "jpeg", "tiff": "tiff", "png": "png", "svg": "svg"}[kind]


def _cm(emu):
    hundredths = (abs(emu) + 1800) // 3600
    sign = "-" if emu < 0 and hundredths else ""
    return f"{sign}{hundredths // 100}.{hundredths % 100:02d}"


def _at(box):
    x, y, cx, cy = box
    return f"{_cm(cx)} × {_cm(cy)} cm at {_cm(x)}, {_cm(y)} cm"


def _render_size(placed):
    return tuple(max(1, round(emu / EMU_PER_INCH * RENDER_DPI)) for emu in placed[2:])


def _frame(box):
    x, y, width, height = (float(_cm(value)) for value in box)
    return {"x_cm": x, "y_cm": y, "width_cm": width, "height_cm": height}


def _describe(args, kind, size, placed, fallback):
    """The image line and its DPI or PNG details for the JSON report."""
    width, height = size
    if kind != "svg":
        dpi = round(width / (placed[2] / EMU_PER_INCH))
        line = f"New image: {args.image} ({SHOWN[kind]}, {width} × {height} px, {dpi} dpi at the placed size)"
        return line, dpi, None
    shown = f"New image: {args.image} (SVG, {width:g} × {height:g}), PNG fallback"
    width, height = _render_size(placed) if fallback is None else image_size(fallback)
    if args.fallback is not None:
        line = f"{shown} {args.fallback} ({width} × {height} px)"
    elif fallback is None:
        line = f"{shown} to be rendered by rsvg-convert at {width} × {height} px"
    else:
        line = f"{shown} rendered by rsvg-convert ({width} × {height} px)"
    return line, None, {
        "path": args.fallback, "renderer": "rsvg-convert" if args.fallback is None else None,
        "width": width, "height": height,
    }


def _render(renderer, svg_path, placed):
    width, height = _render_size(placed)
    with tempfile.TemporaryDirectory(prefix="replace-picture-") as folder:
        out = os.path.join(folder, "fallback.png")
        command = [renderer, "-w", str(width), "-h", str(height), "-a", "-f", "png", "-o", out,
                   os.path.abspath(svg_path)]
        try:
            done = subprocess.run(
                command, capture_output=True, timeout=RENDER_SECONDS, check=False
            )
        except subprocess.TimeoutExpired:
            raise Refusal(
                f"rsvg-convert took longer than {RENDER_SECONDS:g} seconds to make the PNG fallback"
                f" and was stopped; {FALLBACK_HINT}",
                1,
            ) from None
        except OSError as error:
            raise Refusal(f"rsvg-convert could not be run ({error}); {FALLBACK_HINT}", 1) from None
        if done.returncode != 0:
            said = done.stderr.decode("utf-8", "replace").strip().split("\n")[0]
            detail = f"exit {done.returncode}: {said}" if said else f"exit {done.returncode}"
            raise Refusal(f"rsvg-convert could not make the PNG fallback ({detail}); {FALLBACK_HINT}", 1)
        data = b""
        if os.path.exists(out):
            with open(out, "rb") as file:
                data = file.read()
    if image_kind(data) != "png" or image_size(data) is None:
        raise Refusal(f"rsvg-convert did not make a PNG; {FALLBACK_HINT}", 1)
    return data


def _is_the_file(path, made):
    """Whether what is at `path` is the file that `made` (an os.stat) describes."""
    try:
        return os.path.samestat(os.stat(path), made)
    except OSError:
        return False


def _publish(temporary, out):
    """Give the finished file `temporary` the name `out`, only if nobody has it."""
    try:
        try:
            os.link(temporary, out)
        except FileExistsError:
            raise
        except OSError:  # a disk without hard links, exFAT for one
            _rename_onto_reserved_name(temporary, out)
    except FileExistsError:
        raise Refusal(f"{out} already exists: give a new name with --out", 1) from None


def _rename_onto_reserved_name(temporary, out):
    """Take the name `out` with an empty file and rename `temporary` over it, as lobster-tools'
    whole.py does: a kill in between leaves that empty file, never part of a deck."""
    with open(out, "xb"):
        pass
    try:
        os.replace(temporary, out)
    except BaseException:
        if os.path.exists(temporary):  # not renamed, so what is at `out` is our empty file
            os.unlink(out)
        raise


def _write(args, entries, changed, dropped, added):
    """Stage the whole deck beside its destination before giving it the final name."""
    out = args.out
    folder = os.path.dirname(os.path.abspath(out))
    handle, temporary = tempfile.mkstemp(prefix=".replace-picture-", suffix=".pptx", dir=folder)
    try:
        with os.fdopen(handle, "wb") as file:
            with zipfile.ZipFile(file, "w") as archive:
                stamp = entries[0][0].date_time if entries else (1980, 1, 1, 0, 0, 0)
                for info, data in entries:
                    if info.filename in dropped:
                        continue
                    archive.writestr(info, changed.get(info.filename, data))
                for name, data in added:
                    info = zipfile.ZipInfo(name, date_time=stamp)
                    info.compress_type = zipfile.ZIP_DEFLATED
                    archive.writestr(info, data)
            file.flush()
            os.fsync(file.fileno())
        made = os.stat(temporary)
        try:
            _publish(temporary, out)
        except BaseException:
            # A stop or an error just as the name was given: is it our file there? Only asked
            # here, for a disk such as exFAT may change a file's number when it is renamed.
            if _is_the_file(out, made):
                args.output_written = out
            raise
        args.output_written = out
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def _positive(text):
    try:
        value = int(text)
    except ValueError:
        value = 0
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def _parser():
    parser = argparse.ArgumentParser(
        prog=NAME,
        description="Write a copy of a PowerPoint deck in which one picture on one slide is a new"
        " image (PNG, JPEG, TIFF or SVG), in the old picture's place, fitted inside its frame"
        " without stretching. An SVG goes in as PowerPoint stores one, with a PNG fallback:"
        " --fallback, or one rendered by rsvg-convert. Everything else in the deck is kept as it"
        " was. It writes NEW.pptx only, never over DECK.pptx or any existing file. Exit 0 done,"
        " 1 refused, 2 bad arguments.",
    )
    parser.add_argument("deck", metavar="DECK.pptx")
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument("--slide", type=_positive, metavar="N", help="the slide's number, 1 for the first")
    which.add_argument("--title", metavar="TEXT", help="the start of the slide's title (its first line)")
    parser.add_argument("--image", required=True, metavar="FILE", help="the new image")
    parser.add_argument(
        "--fallback", metavar="PNG", help="for an SVG: the PNG shown by programs that cannot show SVG"
    )
    parser.add_argument(
        "--picture", type=_positive, metavar="K", help="which picture on the slide, if it has more than one"
    )
    parser.add_argument("--out", required=True, metavar="NEW.pptx", help="the new deck; must not exist")
    parser.add_argument("--dry-run", action="store_true", help="say what it would do; write nothing")
    parser.add_argument("--json", action="store_true", help="print one JSON object instead")
    return parser
