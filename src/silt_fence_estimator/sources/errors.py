"""What can go wrong when a public service is asked for something."""

from typing import Literal

Problem = Literal[
    "timeout",  # no answer in the time allowed
    "unavailable",  # the service answered with a fault of its own, or could not be reached
    "busy",  # the service asked us to slow down
    "bad_answer",  # it answered, but not with what was asked for
    "no_match",  # it worked and has nothing for this place
    "outside",  # the place is outside what the service covers
]


class SourceError(Exception):
    """A public service did not deliver. The message is written to be shown to the estimator."""

    def __init__(self, problem: Problem, message: str, *, can_retry: bool) -> None:
        super().__init__(message)
        self.problem: Problem = problem
        self.message = message
        self.can_retry = can_retry
