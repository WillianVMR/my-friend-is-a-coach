"""Why an uploaded file is refused, in the language asked for (decision D23; step 7 of the
languages). Every file is invented, as in `tests.api.test_activity_files`.
"""

import pytest
from fastapi.testclient import TestClient

from tests.accounts import TwoAccounts
from tests.api import test_activity_files as files
from tests.api.test_calendar_in_words import in_each_language
from tests.api.unbound import unbind
from tests.ingestion.fit_files import run

pytestmark = pytest.mark.db

people = files.people


def refused(client: TestClient, header: str | None, data: bytes) -> tuple[int, str]:
    response = client.post(
        files.FILES, content=data, headers={} if header is None else {"Accept-Language": header}
    )
    return response.status_code, response.json()["detail"]


@in_each_language
def test_a_file_that_cannot_be_read(people: TwoAccounts, header: str | None, language: str) -> None:
    assert refused(people.owner, header, b"a made-up line of text\n" * 9) == (
        422,
        {
            "en": "This is not a FIT file",
            "pt": "Isto não é um arquivo FIT",
            "es": "Esto no es un archivo FIT",
        }[language],
    )
    two_in_one = files.zipped({"a.fit": run(), "b.fit": run()})
    assert refused(people.owner, header, two_in_one) == (
        422,
        {
            "en": "This holds no FIT file, or more than one. Choose one FIT file",
            "pt": (
                "Isto não contém nenhum arquivo FIT, ou contém mais de um."
                " Escolha um só arquivo FIT"
            ),
            "es": (
                "Esto no contiene ningún archivo FIT, o contiene más de uno."
                " Elige un solo archivo FIT"
            ),
        }[language],
    )


@in_each_language
def test_a_file_before_there_is_an_athlete(
    people: TwoAccounts, header: str | None, language: str
) -> None:
    unbind(people)

    assert refused(people.second, header, run()) == (
        409,
        {
            "en": "Sync with Intervals.icu once before you add a file",
            "pt": "Sincronize com o Intervals.icu uma vez antes de adicionar um arquivo",
            "es": "Sincroniza con Intervals.icu una vez antes de añadir un archivo",
        }[language],
    )
