"""How one channel of an activity's streams is stored (spec 6).

The samples are packed as little-endian 64-bit floats and compressed with zlib.
Float64 holds every number exactly as the API sent it, so nothing is rounded on
the way in. A sample the device missed is NaN: it keeps its place, and every
channel of an activity stays as long as its `time` channel.

Uncompressed, the bytes are what NumPy reads with
`np.frombuffer(raw, dtype="<f8")`. On real data seven channels take about ten
bytes per sample after compression.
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
