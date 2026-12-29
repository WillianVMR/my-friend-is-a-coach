"""`DAY_FAULTS` holds every fault of a day's windows (step 8 of the languages).

The sentences of a day are listed for the catalogs from that tuple, so a fault outside it
would leave the server in English with no test to say so.
"""

import ast
import inspect

from app.athlete import availability


def test_day_fault_answers_nothing_outside_its_faults() -> None:
    """Read from the function's own source: each `return` in it is None or a name of the
    module, and those names are the tuple's. A fault answered in any other way fails here,
    since what it says could not be known by reading."""
    function = ast.parse(inspect.getsource(availability.day_fault))
    answers = [one.value for one in ast.walk(function) if isinstance(one, ast.Return)]
    names = [one.id for one in answers if isinstance(one, ast.Name)]
    nothing = [one for one in answers if isinstance(one, ast.Constant) and one.value is None]

    assert len(names) + len(nothing) == len(answers)
    # In the order they are checked, which is the tuple's.
    in_order = sorted((one for one in answers if isinstance(one, ast.Name)), key=_line)
    assert tuple(getattr(availability, one.id) for one in in_order) == availability.DAY_FAULTS
    assert len(set(availability.DAY_FAULTS)) == 5


def _line(name: ast.Name) -> int:
    return name.lineno
