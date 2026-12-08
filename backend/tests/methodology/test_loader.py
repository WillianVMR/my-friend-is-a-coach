"""The installed methodologies: every file of one directory (spec 9.1). Every file is made up."""

from pathlib import Path

import pytest

from app.methodology.errors import MethodologyError
from app.methodology.loader import (
    INSTALLED_DIR,
    NOT_A_FILE_OF_HERE,
    Installed,
    load_file,
    load_installed,
)
from tests.methodology.documents import document, write


def named(file_id: str, name: str) -> dict[str, object]:
    data = document()
    data.update(id=file_id, name=name)
    return data


def refused(directory: Path) -> list[str]:
    with pytest.raises(MethodologyError) as error:
        load_installed(directory)
    return list(error.value.lines)


def test_every_file_is_loaded_and_kept_by_its_id(tmp_path: Path) -> None:
    write(tmp_path, named("first", "First method"), "first.yaml")
    write(tmp_path, named("second", "Second method"), "second.yaml")

    installed = load_installed(tmp_path)

    assert isinstance(installed, Installed)
    assert len(installed) == 2
    assert installed["first"] == load_file(tmp_path / "first.yaml")
    assert installed["second"].methodology.name == "Second method"
    assert "third" not in installed


def test_the_order_is_by_name_then_by_id_whatever_the_files_are_called(tmp_path: Path) -> None:
    write(tmp_path, named("a_zeta", "Zeta method"), "a_zeta.yaml")
    write(tmp_path, named("b_alpha", "Alpha method"), "b_alpha.yaml")
    write(tmp_path, named("d_same", "Same name"), "d_same.yaml")
    write(tmp_path, named("c_same", "Same name"), "c_same.yaml")

    first = list(load_installed(tmp_path))
    again = list(load_installed(tmp_path))

    assert first == ["b_alpha", "c_same", "d_same", "a_zeta"]
    assert again == first


def test_a_readme_is_left_alone(tmp_path: Path) -> None:
    write(tmp_path, named("only", "Only method"), "only.yaml")
    (tmp_path / "README.md").write_text("What these files are.\n", encoding="utf-8")

    assert list(load_installed(tmp_path)) == ["only"]


def test_a_yml_file_is_refused_with_the_extension_to_use(tmp_path: Path) -> None:
    write(tmp_path, named("only", "Only method"), "only.yaml")
    write(tmp_path, named("other", "Other method"), "other.yml")

    assert refused(tmp_path) == ["other.yml: the extension of a methodology file is .yaml"]


def test_any_other_file_is_refused(tmp_path: Path) -> None:
    write(tmp_path, named("only", "Only method"), "only.yaml")
    (tmp_path / "notes.txt").write_text("Invented notes.\n", encoding="utf-8")
    (tmp_path / "more").mkdir()

    assert refused(tmp_path) == [
        f"more: {NOT_A_FILE_OF_HERE}",
        f"notes.txt: {NOT_A_FILE_OF_HERE}",
    ]
    assert NOT_A_FILE_OF_HERE == (
        "only methodology files, ending in .yaml, their coach notes, ending in .coach.md, "
        "and a README.md belong here"
    )


def test_an_empty_directory_is_refused(tmp_path: Path) -> None:
    directory = tmp_path / "files"
    directory.mkdir()

    assert refused(directory) == ["files: no methodology is installed"]


def test_a_directory_with_only_a_readme_is_refused(tmp_path: Path) -> None:
    directory = tmp_path / "files"
    directory.mkdir()
    (directory / "README.md").write_text("What these files are.\n", encoding="utf-8")

    assert refused(directory) == ["files: no methodology is installed"]


def test_a_missing_directory_is_refused(tmp_path: Path) -> None:
    assert refused(tmp_path / "files") == ["files: no methodology is installed"]


def test_the_problems_of_every_file_are_listed_in_the_order_of_the_files(
    tmp_path: Path,
) -> None:
    write(tmp_path, named("good", "Good method"), "good.yaml")
    no_summary = named("b_broken", "Broken method")
    no_summary.pop("summary")
    write(tmp_path, no_summary, "b_broken.yaml")
    (tmp_path / "a_broken.yaml").write_text("name: One\nname: Two\n", encoding="utf-8")
    write(tmp_path, named("c", "C method"), "c.yml")

    assert refused(tmp_path) == [
        "a_broken.yaml: line 2: the key name appears twice",
        "b_broken.yaml: summary: is required",
        "c.yml: the extension of a methodology file is .yaml",
    ]


def test_the_installed_files_live_next_to_the_code() -> None:
    backend = Path(__file__).parents[2]

    assert INSTALLED_DIR.relative_to(backend) == Path("app/methodology/files")
