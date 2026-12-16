import os
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request


class RateLimiter:
    """Allow at most `max_requests` per `window_seconds` for each client address.

    It remembers the time of each recent request (a "sliding window"),
    forgets the old ones, and answers 429 when a client asks too often.
    Use it as a dependency: Depends(limiter)
    """

    def __init__(self, max_requests: int, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.hits: dict[str, deque] = defaultdict(deque)

    def __call__(self, request: Request) -> None:
        client = request.client.host if request.client else "unknown"
        now = time.monotonic()
        recent = self.hits[client]

        # Forget requests that are older than the window
        while recent and now - recent[0] > self.window_seconds:
            recent.popleft()

        if len(recent) >= self.max_requests:
            wait = int(self.window_seconds - (now - recent[0])) + 1
            raise HTTPException(
                status_code=429,
                detail="Too many requests. Please slow down.",
                headers={"Retry-After": str(wait)},  # tells the client when to retry
            )
        recent.append(now)

    def reset(self) -> None:
        self.hits.clear()


def _limit(name: str, default: int) -> int:
    return int(os.getenv(name, default))


# Limits per client address, per 60 seconds. Override them with environment variables.
global_limiter = RateLimiter(_limit("RATE_LIMIT_GLOBAL", 120))   # every route
login_limiter = RateLimiter(_limit("RATE_LIMIT_LOGIN", 5))       # stops password guessing
register_limiter = RateLimiter(_limit("RATE_LIMIT_REGISTER", 5)) # stops account spam