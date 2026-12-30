"""What the server says of an activity's recording it cannot draw (step 1 of the activity
page): the two sentences of its own. The third, of one not fetched yet, is
`app.api.matched`'s, listed in `tests/words/calendar.py`. And why an activity has no route.
"""

from app.api import recording, route

SENTENCES = (
    recording.NO_RECORDING,
    recording.REFUSED,
    route.NO_ROUTE["none"],
    route.NO_ROUTE["not_from_intervals"],
    route.NO_ROUTE["indoors"],
)
