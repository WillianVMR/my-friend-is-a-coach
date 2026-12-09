"""The coach's fixed sentences, in one place (spec 15; step C1 of the coach).

What the athlete is told when a turn stops or fails, and what the model is told
when a tool gives no result. Each is fixed and carries no value: the only value
a failure carries is the wait of a rate limit, beside its sentence, in whole
seconds.
"""

from typing import Literal

# Why a turn stopped before the coach finished: the bound on tool rounds or on
# time, the provider's ceiling on output tokens, the athlete's stop, or a new
# message sent while it was unfinished (seen when the turn is sent again).
StoppedKind = Literal["rounds", "time", "max_tokens", "stopped", "closed"]

# Why a turn failed: no provider or key set, the key refused, the provider's
# rate limit, the provider too busy, any other failure of the provider, the
# model's refusal, or the athlete's ceiling of turns for the day.
FailedKind = Literal[
    "not_configured",
    "key_refused",
    "rate_limited",
    "overloaded",
    "provider_error",
    "refused",
    "ceiling",
]

STOPPED_HERE = "The coach stopped here. Ask it to go on."

STOPPED: dict[StoppedKind, str] = {
    "rounds": STOPPED_HERE,
    "time": STOPPED_HERE,
    "max_tokens": "The reply reached its length limit. Ask the coach to go on.",
    "stopped": "You stopped the coach.",
    "closed": "This answer was left unfinished when a new message was sent.",
}

FAILED: dict[FailedKind, str] = {
    "not_configured": "The coach is not connected: no model provider is set",
    "key_refused": "The model provider did not accept the API key",
    "rate_limited": "The model provider's rate limit was reached",
    "overloaded": "The model provider is overloaded",
    "provider_error": "The model provider could not be reached",
    "refused": "The model declined to answer this",
    "ceiling": "The coach's limit of turns for today is reached",
}

# What the model is shown, as an error result, for a call that gave no result of
# its own.
UNKNOWN_TOOL = "No such tool"
BAD_ARGUMENTS = "The arguments do not match the tool's schema"
TOOL_FAILED = "The tool failed"
NOT_RUN = "The turn ended before this tool ran"
# A second call, in one answer of the model, of a tool that runs at most once an
# answer: the draft of a week's brief (step C3 of the coach).
ONE_BRIEF = "One brief at a time"
