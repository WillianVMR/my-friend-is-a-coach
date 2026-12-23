"""The application's own catalogs hold the sentences the application says, and no other.

A step that translates more sentences lists them in a module like `tests/words/frame.py`
and adds its list to `LISTED`.
"""

import pytest

from app.planner import race
from app.planner.plan import refusal_text
from app.planner.ready import MISSING
from app.planner.week import Refusal
from app.words.catalog import Catalogs, Entry
from app.words.languages import LANGUAGES, Language
from app.words.wording import in_language, is_known, own_catalogs
from tests.words import calendar, frame, planning_week, recording

LISTED: tuple[str, ...] = (
    *frame.SENTENCES,
    *calendar.SENTENCES,
    *planning_week.SENTENCES,
    *recording.SENTENCES,
)

ENTRIES = own_catalogs().entries


def test_no_sentence_is_listed_twice() -> None:
    assert len(frame.SENTENCES) == 18
    assert len(set(LISTED)) == len(LISTED)


def test_the_calendars_pages_say_56_sentences_none_from_a_template() -> None:
    fixed = {one.en for one in ENTRIES if not one.is_template}

    assert len(calendar.SENTENCES) == 56
    assert set(calendar.SENTENCES) <= fixed


def test_plannings_week_says_76_sentences_each_an_entry_of_its_own() -> None:
    """Each is an entry to the letter, its last stop included, and none from a template."""
    fixed = {one.en for one in ENTRIES if not one.is_template}

    assert len(set(planning_week.LIMITS)) == 20
    assert len(planning_week.SENTENCES) == 76
    assert set(planning_week.SENTENCES) <= fixed


def test_a_week_refused_for_what_is_in_the_way_has_no_words() -> None:
    """Neither alone nor with what follows it: half a sentence would be worded otherwise."""
    said = refusal_text(Refusal("no_week_passes", planning_week.NO_ENTRY, ("W-RAMP", "S-WINDOW")))

    assert said.startswith(f"{planning_week.NO_ENTRY} In the way: ")
    for sentence in (planning_week.NO_ENTRY, said):
        assert not is_known(sentence)
        assert not is_known(sentence.removesuffix("."))


@pytest.mark.parametrize("language", ["pt", "es"])
def test_one_missing_thing_is_worded_and_two_joined_stay_english(language: Language) -> None:
    """As a refusal of Generate says them: joined by a space, the last stop dropped."""
    one, other = MISSING["no_ftp"], MISSING["no_window"]
    joined = f"{one} {other}".removesuffix(".")

    worded = in_language(one.removesuffix("."), language)
    assert f"{worded}." == in_language(one, language) != one
    assert in_language(joined, language) == joined


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_joined_readiness_sentence_is_its_parts_joined_by_a_space(language: Language) -> None:
    assert len(calendar.JOINED) == 4
    for parts, joined in calendar.JOINED.items():
        worded = [in_language(part, language) for part in parts]
        assert in_language(joined, language) == " ".join(worded)


@pytest.mark.parametrize("sentence", LISTED)
def test_a_listed_sentence_has_its_translations(sentence: str) -> None:
    assert is_known(sentence)
    assert in_language(sentence, "en") == sentence
    assert in_language(sentence, "pt") != sentence
    assert in_language(sentence, "es") != sentence


@pytest.mark.parametrize("entry", ENTRIES, ids=lambda one: one.en)
def test_an_entry_words_a_listed_sentence(entry: Entry) -> None:
    alone = Catalogs([entry])

    assert any(alone.knows(sentence) for sentence in LISTED)


def test_a_sentence_that_starts_with_intervals_icu_starts_so_in_every_language() -> None:
    """The frontend repeats a 502 or a 503 only when its sentence starts so."""
    name = "Intervals.icu"
    about_it = [one for one in ENTRIES if one.en.startswith(name)]

    assert len(about_it) >= 5
    assert [
        one for one in about_it if not (one.pt.startswith(name) and one.es.startswith(name))
    ] == []


# What a blind reading of the translations changed (step 3 of the languages): the run that owns
# a threshold is "la carrera a pie" in Spanish, where "carrera" alone is also a race.
@pytest.mark.parametrize(
    ("sentence", "language", "said"),
    [
        (
            race.RIDE_NEEDS_A_DURATION,
            "pt",
            "A faixa da bike precisa da duração da prova:"
            " nenhuma velocidade é presumida a partir da distância.",
        ),
        (
            race.SWIM_NEEDS_A_DISTANCE,
            "pt",
            "A faixa da natação precisa da distância da prova:"
            " nenhuma velocidade é presumida a partir da duração.",
        ),
        (
            "The run's threshold pace is not set, so the run's paces are not worked out.",
            "es",
            "El ritmo umbral de la carrera a pie no está definido,"
            " por eso no se calculan los ritmos de la carrera a pie.",
        ),
        (
            "The run's LTHR is not set, so the run's heart rate ceiling is not worked out.",
            "es",
            "El LTHR de la carrera a pie no está definido,"
            " por eso no se calcula el techo de frecuencia cardíaca de la carrera a pie.",
        ),
        (
            "Sent to Intervals.icu as this page shows it.",
            "pt",
            "Enviado ao Intervals.icu como aparece nesta página.",
        ),
        (
            "Sent to Intervals.icu, and changed since: the next publish sends it again.",
            "pt",
            "Enviado ao Intervals.icu e alterado depois: a próxima publicação envia de novo.",
        ),
        (
            "Not sent to Intervals.icu yet: the next publish sends it.",
            "pt",
            "Ainda não enviado ao Intervals.icu: a próxima publicação envia.",
        ),
        ("The week's long ride.", "es", "La salida larga en bici de la semana."),
        (
            "Easy riding that brings the week to its load.",
            "es",
            "Pedaleo suave que completa la carga de la semana.",
        ),
    ],
)
def test_what_the_read_back_changed(sentence: str, language: Language, said: str) -> None:
    assert sentence in calendar.SENTENCES
    assert in_language(sentence, language) == said
