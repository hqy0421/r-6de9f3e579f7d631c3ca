"""A local image envelope for repair documentation."""

from dataclasses import asdict, dataclass
import base64
import binascii
from datetime import date
import json
import struct
from uuid import uuid4

from bookmend.case.documents import atomic_text, list_value, object_value, read_payload, text


PHASES = ("Survey", "Dry fit", "Completed repair", "Storage ready")
MAX_IMAGE_BYTES = 790_000
MAX_ENVELOPE_BYTES = 8_600_000
PNG_PREFIX = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"


@dataclass(frozen=True)
class Photo:
    id: str
    accession: str
    phase: str
    taken: str
    observer: str
    caption: str
    filename: str
    png: str

    @property
    def dimensions(self):
        return png_dimensions(base64.b64decode(self.png))


def png_dimensions(data):
    if len(data) <= 32 or len(data) > MAX_IMAGE_BYTES or not data.startswith(PNG_PREFIX):
        raise ValueError("Choose a PNG image below 790 KB.")
    width, height = struct.unpack(">II", data[16:24])
    if not (1 <= width <= 2600 and 1 <= height <= 2600 and width * height <= 4_200_000):
        raise ValueError("Choose a PNG of at most 2600 pixels per side and 4.2 megapixels.")
    if data[24] not in (1, 2, 4, 8, 16) or data[25] not in (0, 2, 3, 4, 6):
        raise ValueError("PNG color format is not supported.")
    return width, height


def photo_from(raw):
    object_value(raw, ("id", "accession", "phase", "taken", "observer", "caption", "filename", "png"), "Photo")
    identity = text(raw["id"], 40, "Image identity")
    if len(identity) != 32 or any(char not in "0123456789abcdef" for char in identity):
        raise ValueError("The photograph has an invalid identifier.")
    if raw["phase"] not in PHASES:
        raise ValueError("Choose a known repair stage.")
    taken = text(raw["taken"], 10, "Photo date")
    if date.fromisoformat(taken).isoformat() != taken:
        raise ValueError("Use YYYY-MM-DD for the photograph date.")
    encoded = raw["png"]
    if not isinstance(encoded, str) or len(encoded) > 4 * ((MAX_IMAGE_BYTES + 2) // 3):
        raise ValueError("The photograph exceeds the envelope limits.")
    try:
        png_dimensions(base64.b64decode(encoded, validate=True))
    except (ValueError, binascii.Error) as error:
        raise ValueError("The envelope contains an invalid PNG.") from error
    return Photo(
        identity, text(raw["accession"], 65, "Accession"), raw["phase"], taken,
        text(raw["observer"], 60, "Observer"), text(raw["caption"], 160, "Caption"),
        text(raw["filename"], 90, "Image filename"), encoded,
    )


def read_local_png(path, accession, phase, taken, observer, caption):
    with path.open("rb") as source:
        value = source.read(MAX_IMAGE_BYTES + 1)
    png_dimensions(value)
    return photo_from({
        "id": uuid4().hex, "accession": accession, "phase": phase, "taken": taken, "observer": observer,
        "caption": caption, "filename": path.name, "png": base64.b64encode(value).decode("ascii"),
    })


def photo_search(values, accession, stage, needle):
    search = needle.casefold().strip()
    target = accession.casefold().strip()
    return tuple(item for item in sorted(values, key=lambda row: (row.taken, row.id), reverse=True)
                 if (not target or target == item.accession.casefold()) and (not stage or stage == item.phase)
                 and (not search or search in f"{item.caption} {item.observer} {item.filename}".casefold()))


class PhotoBook:
    def __init__(self, path):
        self.path = path

    def list(self):
        try:
            raw = read_payload(self.path, MAX_ENVELOPE_BYTES)
        except FileNotFoundError:
            return ()
        object_value(raw, ("bookmend_photo", "records"), "Photo envelope")
        if raw["bookmend_photo"] != 1:
            raise ValueError("Unsupported photo envelope.")
        values = tuple(photo_from(item) for item in list_value(raw["records"], 45, "Photographs"))
        if len({row.id for row in values}) != len(values):
            raise ValueError("Photograph IDs are duplicated.")
        return values

    def _write(self, entries):
        document = json.dumps({"bookmend_photo": 1, "records": [asdict(entry) for entry in entries]},
                              ensure_ascii=False) + "\n"
        if len(entries) > 45 or len(document.encode("utf-8")) > MAX_ENVELOPE_BYTES:
            raise ValueError("The local photo envelope is full.")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        atomic_text(self.path, document)

    def add(self, photo):
        current = self.list()
        if any(row.id == photo.id for row in current):
            raise ValueError("That photograph already exists.")
        self._write((*current, photo))
        return photo

    def remove(self, photo):
        current = self.list()
        remaining = tuple(row for row in current if row.id != photo.id)
        if len(remaining) == len(current):
            raise ValueError("That photograph is no longer in the envelope.")
        self._write(remaining)
