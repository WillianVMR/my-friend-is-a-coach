"""What the server says of a ride whose steady work is not measured, on the page of the
activity. Three more it says there are listed where they are raised: the recording's two in
`tests/words/recording.py`, and the one of a recording not fetched yet in
`tests/words/calendar.py`.
"""

from app.api import steady

SENTENCES = (
    steady.NO_MEASURED_POWER,
    steady.NO_HEART_RATE,
    steady.HOLES,
    steady.TOO_SHORT,
    steady.NOT_STEADY,
)
