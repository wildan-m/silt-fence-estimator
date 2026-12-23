"""One careful GET, shared by both clients: timeouts, two retries on a server fault, none when asked to slow down."""

import time
from collections.abc import Callable, Mapping

import httpx2

from silt_fence_estimator.sources.errors import SourceError

USER_AGENT = "silt-fence-estimator/1.0"
SERVER_FAULTS = {500, 502, 503, 504}
PAUSES_S = (2.0, 6.0)


def careful_get(
    client: httpx2.Client,
    url: str,
    params: Mapping[str, str],
    *,
    service: str,
    timeout: httpx2.Timeout,
    pause: Callable[[float], None] = time.sleep,
) -> httpx2.Response:
    """GET with a retry on faults that pass by themselves. A 429 is obeyed at once and never retried."""
    last: SourceError | None = None
    for wait in (*PAUSES_S, None):
        try:
            answer = client.get(url, params=dict(params), timeout=timeout)
        except httpx2.TimeoutException:
            last = SourceError(
                "timeout",
                f"{service} did not answer in time. Nothing was lost: try again in a minute.",
                can_retry=True,
            )
        except httpx2.TransportError:
            last = SourceError(
                "unavailable",
                f"{service} could not be reached. Check the network connection, then try again.",
                can_retry=True,
            )
        else:
            if answer.status_code == httpx2.codes.TOO_MANY_REQUESTS:
                raise SourceError(
                    "busy",
                    f"{service} asked us to slow down. Wait a few minutes before trying again.",
                    can_retry=True,
                )
            if answer.status_code not in SERVER_FAULTS:
                if answer.is_success:
                    return answer
                raise SourceError(
                    "bad_answer",
                    f"{service} refused the request (HTTP {answer.status_code}).",
                    can_retry=False,
                )
            last = SourceError(
                "unavailable",
                f"{service} has a fault at the moment (HTTP {answer.status_code}). Try again in a minute.",
                can_retry=True,
            )
        if wait is not None:
            pause(wait)
    assert last is not None
    raise last
