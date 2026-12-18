import pytest

from app.auth import cli
from app.auth.passwords import verify_password


def answer_prompts(monkeypatch: pytest.MonkeyPatch, *answers: str) -> None:
    remaining = list(answers)
    monkeypatch.setattr("getpass.getpass", lambda prompt="": remaining.pop(0))


def test_prints_an_env_line_whose_hash_matches_the_password(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    answer_prompts(monkeypatch, "a long enough passphrase", "a long enough passphrase")

    assert cli.main() == 0

    line = capsys.readouterr().out.strip()
    # Single quotes keep `$` literal in .env files read by Docker Compose.
    assert line.startswith("PASSWORD_HASH='$argon2id$")
    assert line.endswith("'")
    encoded = line.removeprefix("PASSWORD_HASH='").removesuffix("'")
    assert verify_password("a long enough passphrase", encoded) is True


def test_mismatched_confirmation_prints_no_hash(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    answer_prompts(monkeypatch, "a long enough passphrase", "a different passphrase!")

    assert cli.main() == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "do not match" in captured.err


def test_password_shorter_than_12_characters_is_refused(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    answer_prompts(monkeypatch, "short", "short")

    assert cli.main() == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "at least 12 characters" in captured.err


def test_a_named_account_gets_its_accounts_entry(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    answer_prompts(monkeypatch, "a long enough passphrase", "a long enough passphrase")

    assert cli.main(["alice"]) == 0

    captured = capsys.readouterr()
    line = captured.out.strip()
    assert line.startswith("ACCOUNTS='alice:$argon2id$")
    assert line.endswith("'")
    encoded = line.removeprefix("ACCOUNTS='alice:").removesuffix("'")
    assert verify_password("a long enough passphrase", encoded) is True
    assert "`;`" in captured.err


@pytest.mark.parametrize("argv", [["Alice"], ["a"], ["alice", "bruno"]])
def test_a_name_that_cannot_be_an_account_is_refused_before_the_password(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], argv: list[str]
) -> None:
    answer_prompts(monkeypatch)  # no prompt may be asked

    assert cli.main(argv) == 1

    assert capsys.readouterr().out == ""
