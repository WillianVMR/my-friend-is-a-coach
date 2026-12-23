"""Read a file that holds a recording, one at a time (spec 7.6 and 7.7).

What an upload (`app.api.activity_files`) and a fetch from Garmin (`app.ingestion.garmin_take`)
share: the most a file may be, how far ahead it may start, and the one lock they read under.
"""

import threading
from datetime import timedelta
from hashlib import sha256
from typing import Final

from app.ingestion.fit import Recording, read_fit, unpacked

# The most that is taken, as sent and once unpacked: 10 MB. Reading a FIT takes about 27
# times its size in memory, and Render's free server has 512 MB in all, so 10 MB is near the
# most it can read. A day's ride recorded every second is a few MB.
LARGEST_FILE_BYTES = 10 * 1024 * 1024

# How far ahead of now a recording may start: a watch's clock may be a time zone off.
AHEAD: Final = timedelta(hours=24)

# One file is read at a time, whoever's it is, for the same memory. Held while a file is read
# and never while the database is asked. A lock of the process is enough because production
# starts one process, which the coach's turns rest on too (`app.api.coach_stream`).
_READING = threading.Lock()


def read_file(data: bytes, timezone: str) -> tuple[str, tuple[Recording, ...]]:
    """What a file is known by, the SHA-256 of its FIT, and what it recorded.

    `data` is the FIT, or a gzip or a ZIP of it. Raises `NotAnActivityFile`. It waits for the
    file being read, so whoever calls it holds no database session.
    """
    with _READING:
        fit = unpacked(data, max_unpacked=LARGEST_FILE_BYTES)
        return sha256(fit).hexdigest(), read_fit(fit, timezone)
