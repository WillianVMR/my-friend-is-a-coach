"""The texts of step 9 of the languages: the methodologies. What each installed file says of
itself and of its templates, the sentences the code builds from its values, and the names of
the threshold tests, which become a session's title as a template's name does.

Made from the installed files through the application's own functions, never written here: a
file that changes a text or a value fails `test_real_catalogs.py` until its entry follows.
What a source backs, its title and its author are not listed: they leave as the file holds
them.
"""

from collections.abc import Iterator

from app.api.methodologies import (
    NOT_INSTALLED,
    MethodologyDetail,
    MethodologyTemplate,
    read_methodology,
)
from app.methodology.loader import INSTALLED_DIR, load_installed
from app.methodology.threshold_tests import load_threshold_tests

DETAILS = tuple(read_methodology(one) for one in load_installed(INSTALLED_DIR).values())


def _templates(detail: MethodologyDetail) -> Iterator[MethodologyTemplate]:
    """The base's, then those a phase writes for itself."""
    yield from detail.templates
    for phase in detail.phases:
        yield from phase.key_templates or ()


def _built(detail: MethodologyDetail) -> Iterator[str | None]:
    """Every sentence the code builds about a file, None where it has none to say."""
    yield None if detail.meant_for is None else detail.meant_for.sentence
    yield detail.progression
    yield from (rule.sentence for rule in detail.rules)
    yield from (template.hr_ceiling for template in _templates(detail))
    for block in (detail.key_sessions.double_days, *(one.double_days for one in detail.phases)):
        yield None if block is None else block.sentence
    yield from (phase.progression for phase in detail.phases)


def _each_once(*texts: str | None) -> tuple[str, ...]:
    """Without the line breaks a folded text of a file ends in: an entry has none."""
    return tuple(dict.fromkeys(one.rstrip("\n") for one in texts if one is not None))


NAMES = _each_once(*(detail.name for detail in DETAILS))
SUMMARIES = _each_once(*(detail.summary for detail in DETAILS))
BUILT = _each_once(*(said for detail in DETAILS for said in _built(detail)))
TEMPLATE_NAMES = _each_once(*(one.name for detail in DETAILS for one in _templates(detail)))
DESCRIPTIONS = _each_once(*(one.description for detail in DETAILS for one in _templates(detail)))
TEST_NAMES = _each_once(*(test.name for test in load_threshold_tests().file.tests))

SENTENCES = (
    NOT_INSTALLED,
    *NAMES,
    *SUMMARIES,
    *BUILT,
    *TEMPLATE_NAMES,
    *DESCRIPTIONS,
    *TEST_NAMES,
)
