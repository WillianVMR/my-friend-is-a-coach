"""Read the file a watch or Zwift writes, a FIT file.

Pure: bytes in, no database, no settings, no log and nothing written to disk. What is in a
file is health data, so an error says one of the fixed reasons below and nothing of the file.
"""

import gzip
import io
import struct
import zipfile
import zlib
from typing import IO, Literal

# What may be given, and what it may become once unpacked.
MAX_FILE_BYTES = 25 * 1024 * 1024
MAX_UNPACKED_BYTES = 50 * 1024 * 1024

type Reason = Literal[
    "too_large", "not_one_file", "not_fit", "damaged", "not_an_activity", "no_recording"
]

_PIECE_BYTES = 64 * 1024

_GZIP = b"\x1f\x8b"
# A ZIP begins with its first entry, or with its end when it holds none.
_ZIP = (b"PK\x03\x04", b"PK\x05\x06")

# The ways of compressing an entry that Python unpacks a piece at a time. With the others a
# few bytes can become gigabytes before the first piece is given back. No watch or service
# is known to use them for a FIT.
_IN_PIECES = (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)

# What Python raises for a gzip or a ZIP that is broken.
_BROKEN = (
    zipfile.BadZipFile,
    zlib.error,
    struct.error,
    EOFError,
    OSError,
    ValueError,
    NotImplementedError,
)


class NotAnActivityFile(Exception):
    """What was given cannot be read as a recorded activity, and why."""

    def __init__(self, reason: Reason) -> None:
        super().__init__(reason)
        self.reason: Reason = reason


# Every error here is raised after its `except` block has ended, not inside it. Raised inside,
# the original exception stays attached as context, and those originals hold parts of the file.


def unpacked(data: bytes) -> bytes:
    """The one FIT file in what was given: itself, or out of a gzip or a ZIP.

    Told by the first bytes, never by a name. Raises `NotAnActivityFile`.
    """
    if len(data) > MAX_FILE_BYTES:
        raise NotAnActivityFile("too_large")
    if data.startswith((_GZIP, *_ZIP)):
        broken = False
        try:
            data = _from_gzip(data) if data.startswith(_GZIP) else _from_zip(data)
        except _BROKEN:
            broken = True
        if broken:
            raise NotAnActivityFile("damaged")
    if not _is_fit(data):
        raise NotAnActivityFile("not_fit")
    return data


def _is_fit(data: bytes) -> bool:
    return data[8:12] == b".FIT"


def _from_gzip(data: bytes) -> bytes:
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as file:
        return _up_to_the_limit(file)


def _from_zip(data: bytes) -> bytes:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        # A name is only compared: nothing is written, so it is never a path.
        entries = [entry for entry in archive.infolist() if entry.filename.lower().endswith(".fit")]
        if len(entries) != 1:
            raise NotAnActivityFile("not_one_file")
        (entry,) = entries
        needs_a_password = entry.flag_bits & 1
        if needs_a_password or entry.compress_type not in _IN_PIECES:
            raise NotAnActivityFile("damaged")
        with archive.open(entry) as file:
            return _up_to_the_limit(file)


def _up_to_the_limit(file: IO[bytes] | gzip.GzipFile) -> bytes:
    """All of it, or a refusal at the first piece past the limit, the rest left packed."""
    pieces: list[bytes] = []
    size = 0
    while piece := file.read(_PIECE_BYTES):
        size += len(piece)
        if size > MAX_UNPACKED_BYTES:
            raise NotAnActivityFile("too_large")
        pieces.append(piece)
    return b"".join(pieces)
