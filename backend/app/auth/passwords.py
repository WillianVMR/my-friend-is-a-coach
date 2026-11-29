"""Password hashing with Argon2id (spec 5.6).

The one account's hash lives in the environment; nothing here touches storage.
"""

import threading

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

_hasher = PasswordHasher()  # Argon2id with the library's recommended parameters

# One verification at a time: each allocates the hash's memory cost (64 MiB
# with the default parameters) and the production host has 512 MB (spec 5.4).
_verify_lock = threading.Lock()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, encoded_hash: str) -> bool:
    with _verify_lock:
        try:
            return _hasher.verify(encoded_hash, password)
        except VerifyMismatchError:
            return False
