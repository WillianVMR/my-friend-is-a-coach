"""How one channel of an activity's streams is stored (spec 6).

The samples are packed as little-endian 64-bit floats and compressed with zlib.
Float64 holds every number exactly as the API sent it, so nothing is rounded on
the way in. A sample the device missed is NaN: it keeps its place, and every
channel of an activity stays as long as its `time` channel.

Uncompressed, the bytes are what NumPy reads with
`np.frombuffer(raw, dtype="<f8")`. On real data seven channels take about ten
bytes per sample after compression.

The times an activity keeps are packed the same way: the seconds at each heart rate
(`encode_hr_time`), and those at each power and at each speed (`activity.power_time`,
`activity.speed_time`), by `encode_samples` as they are.
"""

import math
import struct
import zlib
from collections.abc import Sequence

_BYTES_PER_SAMPLE = 8
_COMPRESSION_LEVEL = 6


def encode_samples(samples: Sequence[float | None]) -> bytes:
    values = [math.nan if sample is None else sample for sample in samples]
    return zlib.compress(struct.pack(f"<{len(values)}d", *values), _COMPRESSION_LEVEL)


def decode_samples(data: bytes) -> list[float]:
    """The samples of a stored channel; NaN where one was missing."""
    raw = zlib.decompress(data)
    return list(struct.unpack(f"<{len(raw) // _BYTES_PER_SAMPLE}d", raw))


def encode_hr_time(seconds: Sequence[float]) -> bytes:
    """Pack an activity's time at each heart rate (`activity.hr_time`).

    Item `b` is the seconds spent at `b` beats a minute, from 0 to the highest
    heart rate with time (`app.athlete.heart.time_at_heart_rate`), packed as a
    channel is. An activity whose heart-rate stream has no sample that counts
    stores the empty list: worked out, and no time at any heart rate. That is
    not NULL, which means not worked out or no heart-rate stream.
    """
    return encode_samples(seconds)


def decode_hr_time(data: bytes) -> list[float]:
    """An activity's stored time at each heart rate, as `encode_hr_time` packed it."""
    return decode_samples(data)
