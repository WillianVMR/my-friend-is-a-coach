"""How one channel of an activity's streams is stored (spec 6)."""

import math
import struct
import zlib

from app.ingestion.encoding import decode_hr_time, decode_samples, encode_hr_time, encode_samples


def test_samples_come_back_exactly_as_they_went_in() -> None:
    samples = [0, 120, 180.5, 0.1, 31250.123456789, -3.25]

    assert decode_samples(encode_samples(samples)) == samples


def test_a_missing_sample_keeps_its_place_as_nan() -> None:
    before, missing, after = decode_samples(encode_samples([100, None, 104]))

    assert (before, after) == (100, 104)
    assert math.isnan(missing)


def test_stored_bytes_are_compressed_little_endian_float64() -> None:
    # The layout NumPy reads with np.frombuffer(raw, dtype="<f8").
    raw = zlib.decompress(encode_samples([1, 2.5, 300]))

    assert raw == struct.pack("<3d", 1.0, 2.5, 300.0)


def test_a_steady_channel_takes_far_less_than_eight_bytes_a_sample() -> None:
    an_hour_at_one_value = [150] * 3600

    assert len(encode_samples(an_hour_at_one_value)) < 360


def test_no_samples_at_all() -> None:
    assert decode_samples(encode_samples([])) == []


def test_the_time_at_each_heart_rate_comes_back_exactly_as_it_went_in() -> None:
    # Seconds at 0 to 142 beats a minute, as the formula gives them: fractions too.
    seconds = [0.0] * 140 + [12.5, 0.0, 1800.25]

    assert decode_hr_time(encode_hr_time(seconds)) == seconds
    assert zlib.decompress(encode_hr_time([1.0, 2.5])) == struct.pack("<2d", 1.0, 2.5)


def test_no_time_at_any_heart_rate_is_stored_as_no_samples() -> None:
    assert decode_hr_time(encode_hr_time([])) == []
