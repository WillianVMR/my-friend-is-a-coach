"""The reader of FIT files. Every file here is invented and written by `fit_files.py`."""

import ast
import contextlib
import gzip
import io
import tracemalloc
import zipfile
from collections.abc import Callable
from pathlib import Path

import pytest

from app.ingestion import fit
from app.ingestion.fit import NotAnActivityFile, Reason, unpacked
from tests.ingestion.fit_files import ride, run
from tests.publishing.test_probe_isolation import database_modules_loaded_by_importing

APP = Path(__file__).resolve().parents[2] / "app"

RIDE = ride()


def refused(call: Callable[[], object]) -> Reason:
    """The reason of a refusal, checked to carry nothing else, not even the original error."""
    with pytest.raises(NotAnActivityFile) as raised:
        call()
    error = raised.value
    assert str(error) == error.reason
    assert error.args == (error.reason,)
    assert error.__cause__ is None
    assert error.__context__ is None
    return error.reason


# --- one FIT file out of what was given ---------------------------------------------------------


def zipped(entries: dict[str, bytes], method: int = zipfile.ZIP_DEFLATED) -> bytes:
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w", method) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return file.getvalue()


def with_a_password(archive: bytes) -> bytes:
    """The same ZIP, its one entry marked as encrypted in both places that say so."""
    marked = bytearray(archive)
    marked[archive.index(b"PK\x03\x04") + 6] |= 1
    marked[archive.index(b"PK\x01\x02") + 8] |= 1
    return bytes(marked)


def flipped(data: bytes, place: int) -> bytes:
    return data[:place] + bytes([data[place] ^ 0xFF]) + data[place + 1 :]


@pytest.mark.parametrize(
    "given",
    [
        pytest.param(RIDE, id="a FIT"),
        pytest.param(gzip.compress(RIDE), id="a gzip"),
        pytest.param(zipped({"ride.fit": RIDE}), id="a ZIP"),
        pytest.param(zipped({"ride.fit": RIDE}, zipfile.ZIP_STORED), id="a ZIP, not compressed"),
        pytest.param(zipped({"RIDE.FIT": RIDE}), id="a name in capitals"),
        pytest.param(zipped({"notes.txt": b"made up", "a/ride.fit": RIDE}), id="beside another"),
    ],
)
def test_one_fit_file_is_taken_out(given: bytes) -> None:
    assert unpacked(given) == RIDE


@pytest.mark.parametrize(
    ("given", "reason"),
    [
        pytest.param(zipped({"ride.tcx": b"made up"}), "not_one_file", id="a ZIP with no FIT"),
        pytest.param(zipped({}), "not_one_file", id="an empty ZIP"),
        pytest.param(
            zipped({"ride.fit": RIDE, "run.fit": run()}), "not_one_file", id="a ZIP with two"
        ),
        pytest.param(b"", "not_fit", id="empty"),
        pytest.param(b"a made-up line of text\n" * 9, "not_fit", id="text"),
        pytest.param(b'<?xml version="1.0"?><TrainingCenterDatabase/>', "not_fit", id="TCX"),
        pytest.param(b'<?xml version="1.0"?><gpx version="1.1"/>', "not_fit", id="GPX"),
        pytest.param(gzip.compress(b"a made-up text"), "not_fit", id="text in a gzip"),
        pytest.param(zipped({"ride.fit": b"made up"}), "not_fit", id="text in a ZIP"),
        pytest.param(gzip.compress(RIDE)[:-20], "damaged", id="a gzip cut short"),
        pytest.param(flipped(gzip.compress(RIDE), -6), "damaged", id="a gzip with a wrong sum"),
        pytest.param(flipped(gzip.compress(RIDE), 10), "damaged", id="a gzip that is no deflate"),
        pytest.param(zipped({"ride.fit": RIDE})[:-30], "damaged", id="a ZIP cut short"),
        pytest.param(
            flipped(zipped({"ride.fit": RIDE}, zipfile.ZIP_STORED), 60),
            "damaged",
            id="a ZIP with a wrong sum",
        ),
        pytest.param(with_a_password(zipped({"ride.fit": RIDE})), "damaged", id="a password"),
        # Only what can be unpacked a piece at a time is: these two hold no limit.
        pytest.param(zipped({"ride.fit": RIDE}, zipfile.ZIP_BZIP2), "damaged", id="bzip2"),
        pytest.param(zipped({"ride.fit": RIDE}, zipfile.ZIP_LZMA), "damaged", id="LZMA"),
    ],
)
def test_what_is_not_one_fit_file_is_refused(given: bytes, reason: Reason) -> None:
    assert refused(lambda: unpacked(given)) == reason


@pytest.mark.parametrize("packed", [gzip.compress(RIDE), zipped({"ride.fit": RIDE})])
def test_damage_anywhere_in_what_was_packed_is_refused_or_harmless(packed: bytes) -> None:
    # A byte of a date or of a name may change with nothing lost: then it is the same FIT.
    for place in range(0, len(packed), 3):
        for damaged in (flipped(packed, place), packed[:place]):
            with contextlib.suppress(NotAnActivityFile):
                assert unpacked(damaged) == RIDE


def test_a_file_over_the_limit_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    assert (fit.MAX_FILE_BYTES, fit.MAX_UNPACKED_BYTES) == (25 * 1024 * 1024, 50 * 1024 * 1024)
    monkeypatch.setattr(fit, "MAX_FILE_BYTES", len(RIDE))
    assert unpacked(RIDE) == RIDE

    monkeypatch.setattr(fit, "MAX_FILE_BYTES", len(RIDE) - 1)
    assert refused(lambda: unpacked(RIDE)) == "too_large"


@pytest.mark.parametrize("packed", [gzip.compress(RIDE), zipped({"ride.fit": RIDE})])
def test_a_file_over_the_limit_once_unpacked_is_refused(
    packed: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fit, "MAX_UNPACKED_BYTES", len(RIDE))
    assert unpacked(packed) == RIDE

    monkeypatch.setattr(fit, "MAX_UNPACKED_BYTES", len(RIDE) - 1)
    assert refused(lambda: unpacked(packed)) == "too_large"


@pytest.mark.parametrize("pack", [gzip.compress, lambda data: zipped({"ride.fit": data})])
def test_a_zip_is_not_unpacked_past_the_limit(
    pack: Callable[[bytes], bytes], monkeypatch: pytest.MonkeyPatch
) -> None:
    packed = pack(bytes(60 * 1024 * 1024))
    monkeypatch.setattr(fit, "MAX_UNPACKED_BYTES", 1024 * 1024)

    tracemalloc.start()
    try:
        reason = refused(lambda: unpacked(packed))
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    assert reason == "too_large"
    assert peak < 5 * 1024 * 1024


def test_a_name_in_a_zip_is_only_a_name(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    inside = tmp_path / "a" / "b"
    inside.mkdir(parents=True)
    monkeypatch.chdir(inside)

    assert unpacked(zipped({"../../x.FIT": RIDE})) == RIDE

    assert sorted(tmp_path.rglob("*")) == [tmp_path / "a", inside]


# --- what the reader may touch ------------------------------------------------------------------


def imports_fitdecode(path: Path) -> bool:
    for node in ast.walk(ast.parse(path.read_text(), filename=str(path))):
        if isinstance(node, ast.Import):
            if any(alias.name.split(".")[0] == "fitdecode" for alias in node.names):
                return True
        elif (
            isinstance(node, ast.ImportFrom)
            and node.level == 0
            and node.module is not None
            and node.module.split(".")[0] == "fitdecode"
        ):
            return True
    return False


def test_only_the_reader_imports_fitdecode() -> None:
    files = sorted(APP.rglob("*.py"))
    assert len(files) > 50, "the application's code was not found"
    importing = {path.relative_to(APP).as_posix() for path in files if imports_fitdecode(path)}

    assert importing <= {"ingestion/fit.py"}


def test_the_check_of_imports_sees_every_form_of_import(tmp_path: Path) -> None:
    for number, line in enumerate(
        [
            "import fitdecode",
            "import fitdecode.records",
            "from fitdecode import FitReader",
            "def f() -> None:\n    import fitdecode",
        ]
    ):
        path = tmp_path / f"case_{number}.py"
        path.write_text(line + "\n")
        assert imports_fitdecode(path), line
    ours = tmp_path / "ours.py"
    ours.write_text("from app.ingestion.fit import unpacked\n")
    assert not imports_fitdecode(ours)


def test_the_reader_loads_no_database_code() -> None:
    assert database_modules_loaded_by_importing("app.ingestion.fit") == ""


def test_the_reader_names_no_database_settings_or_log() -> None:
    source = (APP / "ingestion" / "fit.py").read_text()

    for name in ("app.db", "app.settings", "logging"):
        assert name not in source, name
