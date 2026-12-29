"""What the server says of a workout's conditions: why what the athlete said, or a number of the
profile, is refused, and what Statistics says of the workouts marked."""

from app.athlete import conditions, conditions_log

SENTENCES = (
    conditions.SET_ASIDE,
    conditions.TEMPERATURE_OUT_OF_RANGE,
    conditions.HOT_FROM_OUT_OF_RANGE,
    conditions.ALTITUDE_FROM_OUT_OF_RANGE,
    conditions_log.CONDITIONS_NOTE,
    conditions_log.HEART_RATE_IN_CONDITIONS,
    conditions_log.AFTER_ALTITUDE,
)
