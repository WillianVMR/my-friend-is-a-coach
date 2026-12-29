"""The coach is shown what each source of the methodology backs in English, whatever language
the athlete's request asks for (step 9b of the languages).

The page's field is worded as it leaves; the tool's is its own, and is not.
"""

import json

import pytest
from sqlalchemy import Engine, update
from sqlalchemy.orm import Session

from app.chat.tools.methodology import GET_METHODOLOGY
from app.db.models import PlanningSetting
from app.methodology.loader import INSTALLED_DIR, load_installed
from app.words.languages import LANGUAGES
from app.words.wording import in_language, speaking
from tests.chat.tools.world import Rows, call

pytestmark = pytest.mark.db

FILES = load_installed(INSTALLED_DIR)


@pytest.mark.parametrize("methodology_id", sorted(FILES))
def test_what_the_sources_back(engine: Engine, rows: Rows, methodology_id: str) -> None:
    with Session(engine) as session, session.begin():
        session.execute(update(PlanningSetting).values(methodology_id=methodology_id))
    written = [one.supports for one in FILES[methodology_id].methodology.sources]

    for language in LANGUAGES:
        with speaking(language):
            result = call(engine, FILES, rows.athlete_id, GET_METHODOLOGY, {})
        given = [one["supports"] for one in result["sources"]]
        assert json.dumps(given).encode() == json.dumps(written).encode()

    # The catalog has words for some of them, so a field worded by mistake would fail above.
    for language in ("pt", "es"):
        assert [one for one in written if in_language(one, language) != one]
