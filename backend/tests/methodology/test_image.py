"""The production image carries the installed methodology files (spec 9.1) and their coach
notes (step C2 of the coach).

They live next to the code, so the image has them if it copies the code and
the build context keeps them. The patterns are tested against the path of one of the
notes files that ship, the one beside the Polarized file.
"""

from fnmatch import fnmatch
from pathlib import Path

from app.methodology.notes import notes_path

REPOSITORY = Path(__file__).resolve().parents[3]
FILES = "backend/app/methodology/files"
SHIPPED = f"{FILES}/polarized_80_20.yaml"
# Where the Polarized file's coach notes go (`app.methodology.notes.notes_path`).
NOTES = f"{FILES}/polarized_80_20.coach.md"


def production_stage() -> list[str]:
    lines = (REPOSITORY / "Dockerfile").read_text().splitlines()
    start = next(
        i for i, line in enumerate(lines) if line.startswith("FROM ") and " AS production" in line
    )
    rest = lines[start + 1 :]
    end = next((i for i, line in enumerate(rest) if line.startswith("FROM ")), len(rest))
    return [line.strip() for line in rest[:end]]


def ignore_patterns() -> list[str]:
    lines = (REPOSITORY / ".dockerignore").read_text().splitlines()
    return [
        line.strip().lstrip("/")
        for line in lines
        if line.strip() and not line.lstrip().startswith(("#", "!"))
    ]


def ignored(path: str, pattern: str) -> bool:
    # A pattern leaves out the path it matches and everything under it; one
    # starting **/ matches at any depth.
    parts = path.split("/")
    prefixes = ["/".join(parts[: n + 1]) for n in range(len(parts))]
    if pattern.startswith("**/"):
        tail = pattern.removeprefix("**/")
        return any(fnmatch(part, tail) for part in parts) or any(
            fnmatch(prefix, pattern) for prefix in prefixes
        )
    return any(fnmatch(prefix, pattern) for prefix in prefixes)


def test_the_production_stage_copies_the_code_with_its_files() -> None:
    assert "COPY backend/app ./app" in production_stage()


def test_the_build_context_keeps_the_methodology_files() -> None:
    patterns = ignore_patterns()
    assert patterns, "the .dockerignore was not read"
    shipped = f"{FILES}/polarized_80_20.yaml"
    for pattern in patterns:
        assert not ignored(shipped, pattern), f"{pattern} leaves out {shipped}"
        assert not fnmatch("any.yaml", pattern), f"{pattern} leaves out .yaml files"


def test_the_notes_path_is_where_the_loader_looks() -> None:
    assert notes_path(REPOSITORY / SHIPPED) == REPOSITORY / NOTES
    assert (REPOSITORY / NOTES).is_file()


def test_the_build_context_keeps_coach_notes() -> None:
    patterns = ignore_patterns()
    assert patterns, "the .dockerignore was not read"
    for pattern in patterns:
        assert not ignored(NOTES, pattern), f"{pattern} leaves out {NOTES}"
        assert not fnmatch("any.coach.md", pattern), f"{pattern} leaves out .coach.md files"
        assert not fnmatch("any.md", pattern), f"{pattern} leaves out .md files"


def test_the_check_of_the_build_context_sees_a_pattern_that_would_leave_notes_out() -> None:
    assert ignored(NOTES, "**/*.md")
    assert ignored(NOTES, "**/*.coach.md")
    assert ignored(NOTES, "backend/app/methodology/files/*")
    assert not ignored(NOTES, "docs")
    assert not ignored(NOTES, "**/__pycache__")


def test_the_check_of_the_build_context_sees_a_pattern_that_would_leave_them_out() -> None:
    shipped = f"{FILES}/polarized_80_20.yaml"

    assert ignored(shipped, "backend/app")
    assert ignored(shipped, "**/files")
    assert ignored(shipped, "**/*.yaml")
    assert ignored(shipped, "backend/app/methodology/files/*")
    assert not ignored(shipped, "frontend/dist")
    assert not ignored(shipped, "**/__pycache__")
