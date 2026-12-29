"""What the server says of how a workout went: why an answer is refused, and what one changes.
The first is said on the page of a copy with its full stop, and refused without it.
"""

from app.adaptation import weekly
from app.athlete import check_in

SENTENCES = (
    check_in.SET_ASIDE,
    check_in.EFFORT_OUT_OF_RANGE,
    check_in.NOTHING_ANSWERED,
    check_in.KEPT,
    weekly.EFFORT_SENTENCE,
)
