"""The application's own catalogs hold the sentences the application says, and no other.

A step that translates more sentences lists them in a module like `tests/words/frame.py`
and adds its list to `LISTED`.
"""

import re
from collections import Counter
from itertools import combinations
from pathlib import Path
from typing import get_args

import pytest

import app
from app.api import adaptation
from app.athlete import critical_speed, css_laps, preferences
from app.athlete.availability import DAY_FAULTS, DAY_NAMES, WEEKDAYS, on_day, on_its_own
from app.planner import race
from app.planner.plan import refusal_text
from app.planner.ready import MISSING
from app.planner.week import Refusal
from app.validation.violation import InvariantId
from app.words.catalog import Catalogs, Entry
from app.words.languages import LANGUAGES, Language
from app.words.wording import in_language, is_known, own_catalogs
from tests.words import (
    activity,
    benchmarks,
    calendar,
    check_in,
    coach,
    conditions,
    frame,
    methodologies,
    planning_rest,
    planning_rules,
    planning_week,
    recording,
    settings_one,
    settings_two,
    sources,
    statistics,
    steady,
)

LISTED: tuple[str, ...] = (
    *frame.SENTENCES,
    *calendar.SENTENCES,
    *activity.SENTENCES,
    *coach.SENTENCES,
    *conditions.SENTENCES,
    *planning_week.SENTENCES,
    *planning_rules.SENTENCES,
    *planning_rest.SENTENCES,
    *recording.SENTENCES,
    *settings_one.SENTENCES,
    *settings_two.SENTENCES,
    *methodologies.SENTENCES,
    *sources.SENTENCES,
    *statistics.SENTENCES,
    *steady.SENTENCES,
    *check_in.SENTENCES,
    *benchmarks.SENTENCES,
)

ENTRIES = own_catalogs().entries
APP = Path(app.__file__).parent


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


def test_the_rules_of_a_week_are_62_sentences_16_checks_and_one_template() -> None:
    """A new case, or a new invariant of a week, fails here and below until it has words."""
    fixed = {one.en for one in ENTRIES if not one.is_template}

    assert (len(planning_rules.RULES), len(planning_rules.CHECKS)) == (62, 16)
    assert len(planning_rules.SENTENCES) == 79
    assert set(planning_rules.RULES) | set(planning_rules.CHECKS) <= fixed
    assert planning_rules.EVERY_CHECK_IN_THE_WAY not in fixed


def test_the_rules_of_the_outline_have_no_words_and_nothing_says_them() -> None:
    """On purpose (ruling 46 of the languages). The day a module asks for them, they need
    their entries first."""
    assert {one[0] for one in planning_rules.OUTLINE_IDS} == {"B", "P"}
    assert len(planning_rules.OF_THE_OUTLINE) == 12 + 4
    assert [one for one in planning_rules.OF_THE_OUTLINE if is_known(one)] == []

    its_own = APP / "validation" / "outline.py"
    asks = [
        str(file.relative_to(APP))
        for file in APP.rglob("*.py")
        if file != its_own and "validate_outline" in file.read_text(encoding="utf-8")
    ]
    assert asks == []


def test_the_rest_of_planning_says_68_sentences_each_an_entry_of_its_own() -> None:
    """Each is an entry to the letter, its last stop included, and none from a template."""
    fixed = {one.en for one in ENTRIES if not one.is_template}

    assert len(planning_rest.EDITOR) == 27
    assert len(planning_rest.ADAPT) == 22
    assert len(planning_rest.REPORT) == 19
    assert len(planning_rest.SENTENCES) == 68
    assert set(planning_rest.SENTENCES) <= fixed


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_refusal_of_the_editor_leaves_with_no_mark_at_its_end(language: Language) -> None:
    """The screen closes it with a full stop itself."""
    for sentence in planning_rest.EDITOR:
        said = in_language(sentence.removesuffix("."), language)
        assert said[-1].isalpha(), said


def test_the_two_refusals_of_a_report_that_cannot_be_written_are_the_entries_of_its_block() -> None:
    """One entry each, with its last stop: on Planning it is said with it, and refused
    without."""
    on_planning = adaptation.PLANNING_NOTHING
    # Not the editor's own `NOT_GENERATED`, which is another sentence.
    for refusal, said in (
        (adaptation.NO_METHODOLOGY, on_planning["no_methodology"]),
        (adaptation.NOT_GENERATED, on_planning["not_generated"]),
    ):
        assert said == f"{refusal}."
        for language in LANGUAGES:
            assert in_language(refusal, language) == in_language(said, language).removesuffix(".")


def test_what_has_no_words_on_purpose_is_known_to_no_catalog() -> None:
    """The day one of these leaves by a route, it gets words and moves to the list above."""
    assert len(planning_rest.NEVER_LEAVE) == 15
    assert len(coach.TO_THE_MODEL) == 5
    assert [one for one in (*planning_rest.NEVER_LEAVE, *coach.TO_THE_MODEL) if is_known(one)] == []


def test_the_thresholds_of_settings_say_24_sentences_each_an_entry_of_its_own() -> None:
    """The five bounds and the five forms are what the application says today: one that
    changes fails here until its entry follows."""
    fixed = {one.en for one in ENTRIES if not one.is_template}

    assert (len(settings_one.BOUNDS), len(settings_one.FORMS)) == (5, 5)
    assert len(settings_one.THRESHOLDS) == 24
    assert set(settings_one.THRESHOLDS) <= fixed


def test_what_the_training_shows_is_14_sentences_each_an_entry_of_its_own() -> None:
    """Every case of a fit that does not stand is listed, so a new one fails until it has
    words."""
    fixed = {one.en for one in ENTRIES if not one.is_template}

    assert len(critical_speed.NO_FIT_SENTENCES) == len(get_args(critical_speed.NoFit)) == 5
    assert len(css_laps.NO_FIT_SENTENCES) == len(get_args(css_laps.NoFit)) == 6
    assert len(settings_one.PROPOSALS) == 14
    assert set(settings_one.PROPOSALS) <= fixed


def test_the_files_of_settings_say_8_sentences_each_an_entry_of_its_own() -> None:
    fixed = {one.en for one in ENTRIES if not one.is_template}

    assert len(settings_one.FILES) == 8
    assert set(settings_one.FILES) <= fixed
    assert len(settings_one.SENTENCES) == 24 + 14 + 8 + 2


def test_the_goals_of_settings_say_26_sentences_each_an_entry_of_its_own() -> None:
    fixed = {one.en for one in ENTRIES if not one.is_template}

    assert len(settings_two.EVENTS) == 13
    assert len(settings_two.LEGS) == 5
    assert len(settings_two.MARKER_GOALS) == 4
    assert len(settings_two.NOTES) == 4
    assert len(settings_two.GOALS) == 26
    assert set(settings_two.GOALS) <= fixed


def test_availability_says_43_sentences_each_an_entry_of_its_own() -> None:
    fixed = {one.en for one in ENTRIES if not one.is_template}

    assert len(settings_two.DAYS) == 3
    assert (len(settings_two.OF_A_SINGLE_DAY), len(settings_two.OF_A_WEEKDAY)) == (5, 35)
    assert len(settings_two.AVAILABILITY) == 43
    assert set(settings_two.AVAILABILITY) <= fixed


# How a sentence on a weekday opens, Monday first.
ON_A_WEEKDAY: dict[Language, tuple[str, ...]] = {
    "en": tuple(f"On {one}, " for one in DAY_NAMES.values()),
    "pt": (
        "Na segunda-feira, ",
        "Na terça-feira, ",
        "Na quarta-feira, ",
        "Na quinta-feira, ",
        "Na sexta-feira, ",
        "No sábado, ",
        "No domingo, ",
    ),
    "es": (
        "El lunes, ",
        "El martes, ",
        "El miércoles, ",
        "El jueves, ",
        "El viernes, ",
        "El sábado, ",
        "El domingo, ",
    ),
}


# The one fault with a day in it already: after a weekday, these two do not say the day twice.
TOO_MANY_WINDOWS_ON_A_WEEKDAY: dict[Language, tuple[str, str]] = {
    "pt": (", um dia pode ter no máximo", ", pode haver no máximo"),
    "es": (", un día puede tener", " puede haber"),
}


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_fault_of_a_day_has_the_same_words_on_every_weekday_and_alone(
    language: Language,
) -> None:
    for tail in DAY_FAULTS:
        alone = in_language(on_its_own(tail), language)
        after_the_day = alone[0].lower() + alone[1:]
        for day, opening in zip(WEEKDAYS, ON_A_WEEKDAY[language], strict=True):
            expected = f"{opening}{after_the_day}"
            if language in TOO_MANY_WINDOWS_ON_A_WEEKDAY:
                expected = expected.replace(*TOO_MANY_WINDOWS_ON_A_WEEKDAY[language])
            assert in_language(on_day(day, tail), language) == expected


def test_preferences_say_8_sentences_of_their_own_and_6_of_the_briefs() -> None:
    fixed = {one.en for one in ENTRIES if not one.is_template}
    of_the_brief = {
        preferences.BRICK_ON_REST_DAY,
        preferences.BRICK_ON_LONG_RIDE_DAY,
        preferences.BRICK_ON_LONG_RUN_DAY,
        preferences.SPLIT_OFF_THE_STEPS,
        preferences.SPLIT_BELOW_THE_LEAST,
        preferences.SPLIT_NOT_THE_WHOLE,
    }

    assert len(settings_two.PREFERENCES) == 8
    assert len(of_the_brief) == 6
    assert set(settings_two.PREFERENCES) | of_the_brief <= fixed
    assert of_the_brief <= set(planning_week.SENTENCES)
    assert len(settings_two.SENTENCES) == 26 + 43 + 8


def test_the_methodologies_say_each_text_from_an_entry_of_its_own() -> None:
    """The list is made from the installed files, so a text or a value one changes fails here
    until its entry follows."""
    fixed = {one.en for one in ENTRIES if not one.is_template}

    for texts in (
        methodologies.NAMES,
        methodologies.SUMMARIES,
        methodologies.BUILT,
        methodologies.TEMPLATE_NAMES,
        methodologies.DESCRIPTIONS,
        methodologies.TEST_NAMES,
    ):
        assert texts
        assert set(texts) <= fixed


def test_what_a_source_backs_is_an_entry_of_its_own_or_only_field_paths() -> None:
    """Of every installed file. A text with one word in it asks for an entry; one of only field
    paths says the same in every language, and has none."""
    fixed = {one.en for one in ENTRIES if not one.is_template}

    assert sources.SENTENCES
    assert sources.ONLY_PATHS
    assert set(sources.SENTENCES) <= fixed
    assert [one for one in sources.ONLY_PATHS if is_known(one)] == []
    assert set(sources.SENTENCES) | set(sources.ONLY_PATHS) == set(sources.SUPPORTS)
    assert not set(sources.SENTENCES) & set(sources.ONLY_PATHS)


@pytest.mark.parametrize("language", ["pt", "es"])
@pytest.mark.parametrize("text", sources.SENTENCES)
def test_what_a_source_backs_keeps_its_field_paths_and_its_quotations(
    text: str, language: Language
) -> None:
    """To the letter: a path or an id is the file's own, and a quotation is as published."""
    said = in_language(text, language)

    assert Counter(sources.paths_in(said)) == Counter(sources.paths_in(text))
    assert re.findall(r'"[^"]*"', said) == re.findall(r'"[^"]*"', text)


def test_the_coachs_panel_says_each_sentence_from_an_entry_of_its_own() -> None:
    """A new end of a turn, a new case of a written week or a new tool fails until it has
    words. Each is an entry to the letter, as it leaves, and none from a template."""
    fixed = {one.en for one in ENTRIES if not one.is_template}

    assert len(coach.ENDS) == 11
    assert len(coach.ROUTES) == 7
    assert (len(coach.EDITOR), len(coach.WRITTEN)) == (2, 10)
    assert len(coach.LABELS) == 13
    assert len(coach.SENT) == 19
    assert set(coach.SENTENCES) <= fixed


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_draft_of_the_coachs_that_cannot_be_used_is_refused_with_no_mark_at_its_end(
    language: Language,
) -> None:
    """The screen closes it with a full stop itself."""
    for sentence in (*coach.EDITOR, *coach.WRITTEN):
        said = in_language(sentence, language)
        assert said[-1].isalpha(), said


# --- a sync or an import refused over deletions -----------------------------------------------

DELETIONS: dict[Language, tuple[str, str]] = {
    "pt": (
        "Atividades salvas deste período que faltam no Intervals.icu: {counts}. Nada foi alterado.",
        " Se o que falta realmente não existe mais, importe o histórico e confirme as exclusões",
    ),
    "es": (
        "Actividades guardadas de este período que faltan en Intervals.icu: {counts}."
        " No se modificó nada.",
        " Si lo que falta realmente ya no existe, importa el historial y confirma las"
        " eliminaciones",
    ),
}


def test_the_two_refusals_over_deletions_are_two_templates_that_never_fit_each_other() -> None:
    templates = [
        one
        for one in ENTRIES
        if one.is_template and any(Catalogs([one]).knows(said) for said in settings_one.DELETIONS)
    ]
    assert len(templates) == 2

    for gone, stored in ((1, 1), (1, 40), (11, 12), (1200, 3400)):
        alone = settings_one.refused_over(gone, stored)
        followed = settings_one.sync_refused_over(gone, stored)
        for said in (alone, alone.removesuffix("."), followed):
            assert sum(Catalogs([one]).knows(said) for one in templates) == 1, said


@pytest.mark.parametrize("language", ["pt", "es"])
@pytest.mark.parametrize(
    ("gone", "stored"), [(1, 1), (1, 40), (11, 12)], ids=["the only one", "one", "many"]
)
def test_a_refusal_over_deletions_says_one_and_many_alike(
    language: Language, gone: int, stored: int
) -> None:
    """Nothing agrees with the count, which stands after a colon."""
    found, to_do = DELETIONS[language]
    found = found.format(counts=f"{gone} de {stored}")
    alone = settings_one.refused_over(gone, stored)

    # As the status holds it, with its stop, and as the import's refusal, without it.
    assert in_language(alone, language) == found
    assert in_language(alone.removesuffix("."), language) == found.removesuffix(".")
    assert in_language(settings_one.sync_refused_over(gone, stored), language) == found + to_do


# --- what is in the way -----------------------------------------------------------------------


def in_the_way(*ids: InvariantId) -> str:
    return refusal_text(Refusal("no_week_passes", planning_week.NO_ENTRY, ids))


IDS = tuple(one.id for one in planning_rules.OF_A_WEEK)
CHECK = {one.id: one.check for one in planning_rules.OF_A_WEEK}
LEAD: dict[Language, str] = {
    "en": f"{planning_week.NO_ENTRY} In the way: ",
    "pt": (
        "Nenhuma semana que caiba nas janelas respeita as regras da metodologia. O que impede: "
    ),
    "es": (
        "Ninguna semana que quepa en las franjas respeta las reglas de la metodología."
        " Lo que lo impide: "
    ),
}


def test_the_first_sentence_of_what_is_in_the_way_has_no_words_alone() -> None:
    assert not is_known(planning_week.NO_ENTRY)
    assert not is_known(planning_week.NO_ENTRY.removesuffix("."))


def test_a_list_of_the_checks_splits_back_one_way() -> None:
    """For every list of them, by what the checks are, with no list tried.

    A part is what stands between two "; ". Each part of a check stands in one entry of all
    the catalogs, at one place. So whoever reads a list part by part knows, at each part,
    the only entry it can be of: there is one way to split, and it gives back the checks.
    """
    parts_of = [one.en.split("; ") for one in ENTRIES if not one.is_template]
    times = Counter(part for parts in parts_of for part in parts)
    of_the_checks = [part for check in planning_rules.CHECKS for part in check.split("; ")]

    # Two of the sixteen hold the separator: the argument is about something.
    assert len(of_the_checks) == 16 + 2
    assert {part: times[part] for part in of_the_checks} == dict.fromkeys(of_the_checks, 1)


@pytest.mark.parametrize("language", LANGUAGES)
def test_what_is_in_the_way_is_its_checks_worded_one_by_one(language: Language) -> None:
    """One, every two, and all sixteen, with the last stop and without it."""
    lists = [*combinations(IDS, 1), *combinations(IDS, 2), IDS]
    assert len(lists) == 16 + 120 + 1

    for ids in lists:
        checks = "; ".join(in_language(CHECK[one], language) for one in ids)
        said = in_the_way(*ids)
        assert in_language(said, language) == f"{LEAD[language]}{checks}."
        assert in_language(said.removesuffix("."), language) == f"{LEAD[language]}{checks}"


@pytest.mark.parametrize(
    ("language", "said"),
    [
        (
            "pt",
            "Pelo menos o mínimo de horas entre treinos-chave; Treino dentro de uma janela de"
            " disponibilidade que permite o esporte dele; sem sobreposição.",
        ),
        (
            "es",
            "Al menos el mínimo de horas entre sesiones clave; Sesión dentro de una franja de"
            " disponibilidad que permite su deporte; sin superposición.",
        ),
    ],
)
def test_two_checks_one_of_which_holds_the_separator(language: Language, said: str) -> None:
    assert in_language(in_the_way("W-SPACING", "S-WINDOW"), language) == f"{LEAD[language]}{said}"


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
