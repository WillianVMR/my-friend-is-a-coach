"""The seal on an account's Intervals.icu key and on its Garmin token (spec 5.6, 7.8).

Every key, secret and id here is made up.
"""

import uuid

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from pydantic import SecretStr

from app.auth.seal import seal, unseal

SECRET = SecretStr("a-credentials-key-made-up-for-the-tests-0123456789")
OTHER_SECRET = SecretStr("another-credentials-key-made-up-for-the-tests-012")
ACCOUNT = uuid.UUID("01900000-0000-7000-8000-000000000001")
OTHER_ACCOUNT = uuid.UUID("01900000-0000-7000-8000-000000000002")
KEY = "made-up-intervals-key"
# KEY sealed with SECRET for ACCOUNT by the code of before a seal had a purpose.
SEALED_BEFORE_PURPOSES = bytes.fromhex(
    "01019e75165dd27302c9e6296c589a56f093832e934af3fdf5b5ccd28ea979e0"
    "357ae1b7fbbb371ee267f68e6afcbb23961c"
)


def test_a_key_sealed_before_purposes_still_opens() -> None:
    assert unseal(SECRET, ACCOUNT, SEALED_BEFORE_PURPOSES) == SecretStr(KEY)
    assert unseal(SECRET, ACCOUNT, SEALED_BEFORE_PURPOSES, purpose="intervals_key") == SecretStr(
        KEY
    )


def test_a_garmin_token_opens_as_one() -> None:
    sealed = seal(SECRET, ACCOUNT, SecretStr(KEY), purpose="garmin_token")

    assert unseal(SECRET, ACCOUNT, sealed, purpose="garmin_token") == SecretStr(KEY)


def test_a_garmin_token_does_not_open_as_an_intervals_key() -> None:
    sealed = seal(SECRET, ACCOUNT, SecretStr(KEY), purpose="garmin_token")

    assert unseal(SECRET, ACCOUNT, sealed) is None
    assert unseal(SECRET, ACCOUNT, sealed, purpose="intervals_key") is None


def test_an_intervals_key_does_not_open_as_a_garmin_token() -> None:
    sealed = seal(SECRET, ACCOUNT, SecretStr(KEY))

    assert unseal(SECRET, ACCOUNT, sealed, purpose="garmin_token") is None


@given(key=st.text(), account_id=st.uuids())
@example(key="\ud800 not valid text", account_id=ACCOUNT)
def test_what_was_sealed_opens(key: str, account_id: uuid.UUID) -> None:
    opened = unseal(SECRET, account_id, seal(SECRET, account_id, SecretStr(key)))

    assert opened is not None
    assert opened.get_secret_value() == key


def test_two_seals_of_one_key_differ() -> None:
    first, second = (seal(SECRET, ACCOUNT, SecretStr(KEY)) for _ in range(2))

    assert first[1:13] != second[1:13]
    assert first[13:] != second[13:]


def test_the_sealed_bytes_are_a_version_a_nonce_and_a_ciphertext_without_the_key() -> None:
    sealed = seal(SECRET, ACCOUNT, SecretStr(KEY))

    assert sealed[0] == 1
    assert len(sealed) == 1 + 12 + len(KEY) + 16
    assert KEY.encode() not in sealed


def test_another_secret_does_not_open_it() -> None:
    assert unseal(OTHER_SECRET, ACCOUNT, seal(SECRET, ACCOUNT, SecretStr(KEY))) is None


def test_another_account_does_not_open_it() -> None:
    assert unseal(SECRET, OTHER_ACCOUNT, seal(SECRET, ACCOUNT, SecretStr(KEY))) is None


def test_no_changed_byte_opens() -> None:
    # Every place: the version, the nonce, the ciphertext and its tag.
    sealed = seal(SECRET, ACCOUNT, SecretStr(KEY))

    for place in range(len(sealed)):
        changed = bytearray(sealed)
        changed[place] ^= 1
        assert unseal(SECRET, ACCOUNT, bytes(changed)) is None


def test_no_shortened_value_opens() -> None:
    sealed = seal(SECRET, ACCOUNT, SecretStr(KEY))

    for length in range(len(sealed)):
        assert unseal(SECRET, ACCOUNT, sealed[:length]) is None
    assert unseal(SECRET, ACCOUNT, sealed + b"\x00") is None


@given(value=st.binary(max_size=80))
def test_bytes_that_are_no_seal_do_not_open(value: bytes) -> None:
    assert unseal(SECRET, ACCOUNT, value) is None
    assert unseal(SECRET, ACCOUNT, b"\x01" + value) is None


def test_nothing_printed_carries_the_key(capfd: pytest.CaptureFixture[str]) -> None:
    sealed = seal(SECRET, ACCOUNT, SecretStr(KEY))
    opened = unseal(SECRET, ACCOUNT, sealed)
    unseal(OTHER_SECRET, ACCOUNT, sealed)

    assert KEY not in repr(opened)
    assert KEY not in str(opened)
    assert KEY not in repr(sealed)
    out, err = capfd.readouterr()
    assert out == err == ""
