"""What the server says of how a workout went: why an answer is refused, and what one changes.
The refusal of a copy set aside is also said on its page, with a full stop: one entry,
found with it and without.
"""

from app.athlete import check_in

SENTENCES = (
    f"{check_in.SET_ASIDE}.",
    check_in.EFFORT_OUT_OF_RANGE,
    check_in.NOTHING_ANSWERED,
    check_in.KEPT,
)
