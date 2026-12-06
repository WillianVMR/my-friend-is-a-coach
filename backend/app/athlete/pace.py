"""A pace as text, the CSS from two test times, and a pace from a speed (spec 8.3, 8.4).

A pace is typed as text, `4:05`, and read here, on the server: the screen
formats and computes nothing (decided by the athlete on 2026-12-06, step 2 of
stage 3). It is kept in whole seconds, per kilometre for the run's threshold
pace and per 100 m for the swim's CSS; a CSS may stand on a half second.

The functions are pure. A text that cannot be read, and test times that give
no CSS, are refused with `Refused` and a fixed sentence, which holds no value
of the athlete's. `Refused` is the same exception a threshold that cannot be
confirmed raises (`app.athlete.thresholds`), so a route catches one kind of
refusal for both.
"""

import math
import re


class Refused(Exception):
    """A value that cannot be taken. `sentence` says why, in words for a screen."""

    def __init__(self, sentence: str) -> None:
        super().__init__(sentence)
        self.sentence = sentence


# What a pace may be at all, in seconds (decided by the athlete on 2026-12-06,
# step 2 of stage 3): a threshold pace from 2:30 to 10:00 per kilometre, a CSS
# from 0:50 to 5:00 per 100 m. Wide on purpose, like every bound of a
# threshold: they catch a slip of the finger and judge nobody's fitness.
THRESHOLD_PACE_LOWEST, THRESHOLD_PACE_HIGHEST = 150, 600
CSS_LOWEST, CSS_HIGHEST = 50, 300

# Fixed sentences: each says how the text is written. A ruling of step 2 of
# stage 3: one for a pace, one for a CSS, which may take a half second, and
# one for a test time, which is a time and not a pace.
PACE_FORM = "A pace is written as minutes and two digits of seconds, like 4:05"
CSS_FORM = (
    "A CSS is written as minutes and two digits of seconds, like 1:40,"
    " or with a half second, like 1:40.5"
)
TIME_FORM = "A test time is written as minutes and two digits of seconds, like 6:40"

# Minutes (one or two digits), a colon, two digits of seconds below 60, and,
# only where a half is allowed, `.5`. ASCII digits only. A ruling of step 2 of
# stage 3: a leading zero on the minutes is taken (`04:05`), and nothing else
# is, not `.0` nor `.50` after the seconds.
_WRITTEN = re.compile(r"([0-9]{1,2}):([0-5][0-9])(\.5)?", re.ASCII)


def _read(text: str, *, half: bool, form: str) -> float:
    # A ruling of step 2 of stage 3: spaces around the text are left out, as a
    # form field may leave them; a space inside it, or any other blank, such
    # as a tab or a line break, is refused.
    written = _WRITTEN.fullmatch(text.strip(" "))
    if written is None or (written.group(3) is not None and not half):
        raise Refused(form)
    minutes, seconds = int(written.group(1)), int(written.group(2))
    return minutes * 60 + seconds + (0.5 if written.group(3) else 0)


def read_pace(text: str, *, half: bool = False) -> float:
    """The seconds a pace stands for: `4:05` is 245.

    With `half`, for a CSS and nothing else, a half second may follow:
    `1:40.5` is 100.5. Raises Refused, with `PACE_FORM`, or `CSS_FORM` with
    `half`, for any other text.
    """
    return _read(text, half=half, form=CSS_FORM if half else PACE_FORM)


def read_time(text: str) -> int:
    """The whole seconds of a test time, written like a pace: `6:40` is 400.

    Raises Refused with `TIME_FORM` for any other text, a half second included.
    """
    return int(_read(text, half=False, form=TIME_FORM))


def write_pace(seconds: float) -> str:
    """A pace as the athlete writes it: 245 is `4:05`, 100.5 is `1:40.5`, 600 is `10:00`.

    Takes whole or half seconds from zero, what a pace is stored as; anything
    else is a mistake of the caller's and raises ValueError.
    """
    if seconds < 0 or seconds * 2 != int(seconds * 2):
        raise ValueError("a pace is written from a whole or a half second from zero")
    minutes, rest = divmod(seconds, 60)
    written = f"{int(minutes)}:{int(rest):02d}"
    return written + ".5" if rest != int(rest) else written


TIME_ABOVE_ZERO = "A test time has to be above zero"
SLOWER_400 = "The 400 m time has to be slower than the 200 m time"
# A ruling of step 2 of stage 3: test times that give a CSS outside its bounds
# are refused in a sentence that speaks of the test times, since those are
# what the athlete typed.
CSS_OUT_OF_BOUNDS = (
    f"Those test times give a CSS outside {write_pace(CSS_LOWEST)}"
    f" to {write_pace(CSS_HIGHEST)} per 100 m"
)


def css_from_test_times(t400: int, t200: int) -> float:
    """The CSS, in seconds per 100 m, from a 400 m and a 200 m test time in whole seconds.

    Spec 8.4:

        CSS (m/s) = (400 - 200) / (T400 - T200)        pace per 100 m = 100 / CSS

    so the pace per 100 m is 100 * (T400 - T200) / 200 = (T400 - T200) / 2
    seconds. It is worked out in that exact form, never through a rounded
    speed, and so it is a whole or a half number (decided by the athlete on
    2026-12-06, step 2 of stage 3: a CSS from test times may stand on a half
    second, and is stored so).

    Raises Refused for a time that is not above zero, a 400 m time that is not
    slower than the 200 m time, and a CSS outside its bounds, in that order.
    """
    if t400 <= 0 or t200 <= 0:
        raise Refused(TIME_ABOVE_ZERO)
    if t400 <= t200:
        raise Refused(SLOWER_400)
    css = (t400 - t200) / 2
    if not CSS_LOWEST <= css <= CSS_HIGHEST:
        raise Refused(CSS_OUT_OF_BOUNDS)
    return css


def pace_of_speed(speed: float, metres: int) -> int:
    """The whole seconds `speed`, in metres per second, takes over `metres`, a half going up.

    How a threshold pace Intervals.icu holds is read (spec 7.1): as a speed in
    metres per second, whatever its `pace_units` names, on the account of a
    thread on Intervals.icu's forum and because the read of 2026-12-06 fits
    it. The unit is a **Verify** for the run and for the swim (R49). So the
    run's is `pace_of_speed(speed, 1000)` seconds per kilometre and the swim's
    `pace_of_speed(speed, 100)` seconds per 100 m. To the nearest whole second,
    a half going up, as a ruling of step 2 of stage 3: Intervals.icu's speeds
    are made from whole seconds, and the value offered is one the athlete
    confirms whole.

    Raises ValueError for a speed that is not a finite number above zero,
    which covers no distance: a mistake of the caller's.
    """
    if not (math.isfinite(speed) and speed > 0):
        raise ValueError("a pace is worked out from a speed above zero")
    return math.floor(metres / speed + 0.5)
