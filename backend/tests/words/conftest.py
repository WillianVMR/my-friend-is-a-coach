"""Catalogs of the tests' own, in `tests/words/catalogs`: every text in them is made up.

A test that calls the wording itself says `with using(made_up):`. An application takes
them whole: `create_app(..., catalogs_dir=MADE_UP_DIR)`, or, for one made in a test,
`add_middleware(LanguageMiddleware, catalogs=made_up)`.
"""

from pathlib import Path

import pytest

from app.words.catalog import Catalogs, load_catalogs

MADE_UP_DIR = Path(__file__).parent / "catalogs"


@pytest.fixture(scope="session")
def made_up() -> Catalogs:
    return load_catalogs(MADE_UP_DIR)
