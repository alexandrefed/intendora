"""A photo in place of a square's icon (night plan I, server half).

The page re-encodes the picture on a canvas, which drops its hidden data (place, camera, time), and sends the bytes. Here only a plain JPEG or PNG
under `MAX_BYTES` with no metadata block is kept: a JPEG's APP1 (Exif, XMP), APP13 (IPTC) and comment segments, a PNG's text, time and Exif chunks
are refused, never stripped, so nothing the person did not see is ever stored. The file goes in a folder beside the store, named by the node and
its content; the node records the name as `image` in an ordinary `edit_node` event, so History shows it and Reverse undoes it. A file once kept is
never deleted, so a Reverse never points at nothing. Only the name reaches the export and the AI's read.
"""

import hashlib
import os
import re
from pathlib import Path

from intendora import queries as q
from intendora.ops import Invalid, NotFound, Refused, ids, run
from intendora.ops.events import append_event

MAX_BYTES = 2_000_000
NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}-[0-9a-f]{12}\.(jpg|png)$")
TYPES = {"jpg": "image/jpeg", "png": "image/png"}
_JPEG_HIDDEN = {0xE1: "Exif or XMP", 0xED: "IPTC", 0xFE: "a comment"}
_PNG_HIDDEN = {b"tEXt", b"zTXt", b"iTXt", b"eXIf", b"tIME"}


def images_dir(store):
    """The folder of the store's photos: beside the store, so a rehearsal store keeps its own."""
    return images_dir_of(store.path)


def images_dir_of(store_path):
    """`<store folder>-images`, for a store given by its folder (the backup and the restore have no open store)."""
    path = Path(store_path)
    return path.with_name(path.name + "-images")


def _jpeg_problem(data):
    if not (data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9")):
        return "it is not a whole JPEG"
    at = 2
    while at + 4 <= len(data):
        if data[at] != 0xFF:
            return "it is not a whole JPEG"
        marker = data[at + 1]
        if marker == 0xDA:  # the picture itself begins: no metadata after this point
            return None
        length = int.from_bytes(data[at + 2 : at + 4], "big")
        if marker in _JPEG_HIDDEN:
            return f"it carries {_JPEG_HIDDEN[marker]}"
        at += 2 + length
    return "it is not a whole JPEG"


def _png_problem(data):
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "it is not a whole PNG"
    at, seen_end = 8, False
    while at + 8 <= len(data):
        length = int.from_bytes(data[at : at + 4], "big")
        kind = data[at + 4 : at + 8]
        if kind in _PNG_HIDDEN:
            return "it carries text or a date"
        if kind == b"IEND":
            seen_end = True
            break
        at += 12 + length
    return None if seen_end else "it is not a whole PNG"


def check_photo(data, content_type):
    """The extension of a photo that may be kept (`jpg` or `png`), or a refusal that says why in plain words."""
    if not data:
        raise Invalid("a_photo_is_needed", "Choose a photo to use.", "image")
    if len(data) > MAX_BYTES:
        raise Invalid("a_photo_is_at_most_two_megabytes", "This photo is too large. Choose one under 2 MB.", "image")
    kind = (content_type or "").split(";")[0].strip().lower()
    if kind == "image/jpeg":
        ext, problem = "jpg", _jpeg_problem(data)
    elif kind == "image/png":
        ext, problem = "png", _png_problem(data)
    else:
        raise Invalid("a_photo_is_a_jpeg_or_a_png", "Use a JPEG or a PNG photo.", "image")
    if problem:
        raise Invalid(
            "a_photo_carries_no_hidden_data",
            f"This photo was not kept: {problem}. Choose it again in the app.",
            "image",
        )
    return ext


def set_node_image(store, node_id, data, content_type, *, actor, via, now=None):
    """Keep the photo and name it on the node; the person's own app only."""
    if actor != "person":
        raise Refused("only_the_person_sets_a_photo", "Only you can set a square's photo, in your app.", "image")
    ext = check_photo(data, content_type)
    if not isinstance(node_id, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", node_id):
        raise NotFound("no_such_node", "That square was not found.", "node_id")
    name = f"{node_id}-{hashlib.sha256(data).hexdigest()[:12]}.{ext}"
    command = {"node_id": node_id, "image": name}

    def work(tx, ctx, _seen):
        rows = tx.query(q.NODE_BY_ID, {"id": node_id})
        if not rows:
            raise NotFound("no_such_node", "That square was not found.", "node_id")
        props = rows[0]["props"]
        if props.get("archived_at") is not None:
            raise Refused("a_parked_or_archived_node_takes_no_events", "This square is archived.", "node_id")
        if props.get("image") == name:
            return {"replayed": False, "node_id": node_id, "image": name, "changed": False}, []
        folder = images_dir(store)
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / name
        if not target.exists():  # the same content is the same name: written once
            tmp = folder / f".{name}.part"
            fd = os.open(
                tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600
            )  # the owner only, from the start (security review 2b)
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            os.replace(tmp, target)
        tx.query(q.UPDATE_NODE, {"id": node_id, "props": {**props, "image": name}})
        event = append_event(
            tx, ctx, "edit_node", node_id=node_id,
            before={"id": node_id, "image": props.get("image")}, after={"id": node_id, "image": name},
        )  # fmt: skip
        return {"replayed": False, "node_id": node_id, "image": name, "changed": True}, [event]

    key = ids.idempotency_key(
        "photo"
    )  # a fresh key: the same photo set again after a Reverse is a new edit, not a replay
    return run.write(
        store, actor=actor, via=via, op="set_node_image", idempotency_key=key, command=command, work=work, now=now
    )


def read_image(store, name):
    """`(bytes, content type)` of a kept photo; refused for a name that is not one."""
    if not isinstance(name, str) or not NAME.fullmatch(name):
        raise Invalid("a_photo_name_is_refused", "That is not a photo's name.", "name")
    path = images_dir(store) / name
    if not path.is_file():
        raise NotFound("no_such_photo", "That photo was not found.", "name")
    return path.read_bytes(), TYPES[name.rsplit(".", 1)[1]]
