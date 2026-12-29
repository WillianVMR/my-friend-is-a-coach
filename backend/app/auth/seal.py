"""The seal on a secret kept in the database (spec 5.6): an account's Intervals.icu key, or
its Garmin token of the day.

Pure functions. A secret is encrypted with AES-256-GCM. The encryption key is derived
from CREDENTIALS_KEY with HKDF-SHA256, so the setting may be any long text, and each
purpose has its own: what was sealed for one does not open for another. The account's id
is authenticated with it: a sealed secret copied to another account's row does not open
there.

What is stored is one version byte, the nonce, and the ciphertext with its tag.
"""

import os
import uuid
from typing import Literal

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from pydantic import SecretStr

_VERSION = b"\x01"
_KEY_BYTES = 32
_NONCE_BYTES = 12
_TAG_BYTES = 16

type Purpose = Literal["intervals_key", "garmin_token"]

# Names each use, so that the same CREDENTIALS_KEY derives another key for another one. A
# changed line closes for good everything sealed under it.
_INFO: dict[Purpose, bytes] = {
    "intervals_key": b"my-friend-is-a-coach/intervals-api-key/v1",
    "garmin_token": b"my-friend-is-a-coach/garmin-access-token/v1",
}


def seal(
    secret: SecretStr,
    account_id: uuid.UUID,
    key: SecretStr,
    *,
    purpose: Purpose = "intervals_key",
) -> bytes:
    """`key` encrypted for the account; two seals of one key are never the same bytes."""
    nonce = os.urandom(_NONCE_BYTES)
    ciphertext = _cipher(secret, purpose).encrypt(nonce, _bytes(key), account_id.bytes)
    return _VERSION + nonce + ciphertext


def unseal(
    secret: SecretStr,
    account_id: uuid.UUID,
    sealed: bytes,
    *,
    purpose: Purpose = "intervals_key",
) -> SecretStr | None:
    """The key that was sealed, or None for anything that does not open.

    That is another CREDENTIALS_KEY, another account's id, another purpose,
    changed or cut bytes, or a version this code does not know.
    """
    if sealed[:1] != _VERSION or len(sealed) < 1 + _NONCE_BYTES + _TAG_BYTES:
        return None
    nonce, ciphertext = sealed[1 : 1 + _NONCE_BYTES], sealed[1 + _NONCE_BYTES :]
    try:
        opened = _cipher(secret, purpose).decrypt(nonce, ciphertext, account_id.bytes)
    except InvalidTag:
        return None
    return SecretStr(opened.decode("utf-8", "surrogatepass"))


def _cipher(secret: SecretStr, purpose: Purpose) -> AESGCM:
    derived = HKDF(algorithm=SHA256(), length=_KEY_BYTES, salt=None, info=_INFO[purpose])
    return AESGCM(derived.derive(_bytes(secret)))


def _bytes(text: SecretStr) -> bytes:
    # `surrogatepass`: a text UTF-8 refuses would raise an error that carries it whole.
    return text.get_secret_value().encode("utf-8", "surrogatepass")
