"""The template of a session the week builder made, for tests that read it.

Since step C4 of the coach a planned session may be one the coach wrote, with no
template (`PlannedSession.template_id` None). The builder and the editor's
methodology commands never make one, so a test of theirs reads the id through
`template_of`, which fails the test at once on a written session.
"""

from app.planner.model import PlannedSession


def template_of(session: PlannedSession) -> str:
    """The session's template id; an AssertionError for a session the coach wrote."""
    assert session.template_id is not None, "a session of the engine names its template"
    return session.template_id
