"""What each source of a methodology backs, in the language asked for (decision D23; step 9b
of the languages). Its title and its author are as published in every one.

The files are the installed ones, as the application reads them.
"""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.methodology.loader import INSTALLED_DIR, load_installed
from app.words.languages import Language
from tests.api.test_calendar_in_words import answer, in_each_language
from tests.conftest import TEST_PASSWORD, make_settings
from tests.words.sources import is_only_paths

pytestmark = pytest.mark.db

FILES = load_installed(INSTALLED_DIR)


@pytest.fixture
def api(migrated_database: str) -> Iterator[TestClient]:
    with TestClient(create_app(make_settings(database_url=migrated_database))) as client:
        assert client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
        yield client


@in_each_language
@pytest.mark.parametrize("methodology_id", sorted(FILES))
def test_a_source_says_what_it_backs_in_the_language_asked_for(
    api: TestClient, methodology_id: str, header: str | None, language: Language
) -> None:
    written = FILES[methodology_id].methodology.sources
    sent = answer(api, header, f"methodologies/{methodology_id}")["sources"]

    for source, one in zip(written, sent, strict=True):
        assert (one["title"], one["author"], one["year"], one["url"]) == (
            source.title,
            source.author,
            source.year,
            source.url,
        )
        as_written = language == "en" or is_only_paths(source.supports)
        assert (one["supports"].encode() == source.supports.encode()) == as_written
    # Of both kinds in every file, so neither half of the line above says nothing.
    assert {is_only_paths(source.supports) for source in written} == {True, False}


@in_each_language
def test_three_sources_of_norwegian(api: TestClient, header: str | None, language: str) -> None:
    sources = answer(api, header, "methodologies/norwegian")["sources"]
    backs = {(one["author"], one["year"]): one["supports"] for one in sources}

    # Words among the paths, decimals and a percent.
    assert (
        backs["Tjelta LI", 2013]
        == {
            "en": (
                "intensity_distribution.zones.moderate (26.1% at threshold for one elite runner);"
                " threshold at around 90% of maximum heart rate, behind hr_ceiling"
            ),
            "pt": (
                "intensity_distribution.zones.moderate (26,1% no limiar em um corredor de elite);"
                " o limiar em torno de 90% da frequência cardíaca máxima, base de hr_ceiling"
            ),
            "es": (
                "intensity_distribution.zones.moderate (26,1\u00a0% en el umbral en un corredor de"
                " élite); el umbral en torno al 90\u00a0% de la frecuencia cardíaca máxima, base de"
                " hr_ceiling"
            ),
        }[language]
    )
    # A published sentence stays as published.
    assert (
        '"at least one full easy day between sessions is not optional"' in backs["Bakken M", 2026]
    )
    assert backs["Wang Z, Wang YT, Gao W, Zhong Y", 2023] == "phases.taper keep_intensity"
