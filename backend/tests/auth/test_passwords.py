import threading
import time

import pytest
from argon2 import extract_parameters
from argon2.low_level import Type

from app.auth import passwords
from app.auth.passwords import hash_password, verify_password


def test_hash_is_argon2id_and_verifies_its_own_password() -> None:
    encoded = hash_password("a long enough passphrase")

    assert extract_parameters(encoded).type is Type.ID
    assert verify_password("a long enough passphrase", encoded) is True


def test_wrong_password_does_not_verify() -> None:
    encoded = hash_password("a long enough passphrase")

    assert verify_password("a long enough passphrasf", encoded) is False
    assert verify_password("", encoded) is False


def test_same_password_hashes_differently_each_time() -> None:
    assert hash_password("a long enough passphrase") != hash_password("a long enough passphrase")


def test_only_one_verification_runs_at_a_time(monkeypatch: pytest.MonkeyPatch) -> None:
    # Each Argon2id verification allocates tens of MiB. On a 512 MB host
    # (spec 5.4) a burst of logins must queue instead of running side by side.
    running = 0
    most_at_once = 0
    counter_lock = threading.Lock()

    class SlowHasher:
        def verify(self, encoded_hash: str, password: str) -> bool:
            nonlocal running, most_at_once
            with counter_lock:
                running += 1
                most_at_once = max(most_at_once, running)
            time.sleep(0.02)
            with counter_lock:
                running -= 1
            return True

    monkeypatch.setattr(passwords, "_hasher", SlowHasher())

    threads = [
        threading.Thread(target=verify_password, args=("password", "hash")) for _ in range(4)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert most_at_once == 1
