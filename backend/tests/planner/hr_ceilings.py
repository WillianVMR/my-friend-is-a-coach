"""Made-up methodology files with a heart rate ceiling (the Norwegian step of stage 3).

No shipped file carries a heart rate ceiling yet, so the tests write their own:
a shipped file, or the made-up file of `tests.methodology.documents`, with
`hr_ceiling: {below_lthr: N}` on its key templates of the bike and the run.
Every number here is made up; none is a recommendation.
"""

import copy
import functools
import tempfile
from pathlib import Path
from typing import Any

import yaml

from app.methodology.loader import INSTALLED_DIR, LoadedMethodology, load_file
from app.methodology.schema import Sport
from tests.methodology.documents import write

POLARIZED_FILE = "polarized_80_20.yaml"
PYRAMIDAL_FILE = "pyramidal.yaml"
# The id of a made-up file that is the Polarized file with ceilings, so that it can be
# installed beside the shipped one.
CEILINGED_ID = "polarized_with_hr_ceilings"


def shipped(file: str) -> dict[str, Any]:
    """A shipped file as the data YAML reads from it."""
    data: dict[str, Any] = yaml.safe_load((INSTALLED_DIR / file).read_text(encoding="utf-8"))
    return data


def with_hr_ceilings(
    data: dict[str, Any], below: int, sports: tuple[Sport, ...] = ("bike", "run")
) -> dict[str, Any]:
    """The file's data with `hr_ceiling: {below_lthr: below}` on every key template of
    `sports`, the file's own phases' templates included."""
    changed = copy.deepcopy(data)
    blocks = [changed, *(changed.get("phases") or {}).values()]
    for block in blocks:
        for template in (block or {}).get("key_sessions", {}).get("templates", []):
            if template["sport"] in sports:
                template["hr_ceiling"] = {"below_lthr": below}
    return changed


def loaded(data: dict[str, Any], name: str) -> LoadedMethodology:
    """The file of `data`, written as `name` to a temporary directory of its own and loaded."""
    with tempfile.TemporaryDirectory() as directory:
        return load_file(write(Path(directory), data, name))


@functools.cache
def ceilinged(
    file: str = POLARIZED_FILE,
    below: int = 5,
    sports: tuple[Sport, ...] = ("bike", "run"),
    methodology_id: str | None = None,
) -> LoadedMethodology:
    """A shipped file with heart rate ceilings on the key templates of `sports`, under its
    own id unless `methodology_id` names another (the file is then named after it)."""
    data = with_hr_ceilings(shipped(file), below, sports)
    if methodology_id is None:
        return loaded(data, file)
    data["id"] = methodology_id
    return loaded(data, f"{methodology_id}.yaml")
