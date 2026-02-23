import time
from collections import defaultdict


class RequestStats:
    """In-memory request statistics. Resets on server restart."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self._total: int = 0
        self._errors: int = 0
        self._endpoints: dict[str, int] = defaultdict(int)
        self._recent: list[float] = []  # timestamps of recent requests
        self._recent_errors: list[float] = []
        self._response_times: list[float] = []

    def record_request(self, endpoint: str, response_time_ms: float = 0.0) -> None:
        now = time.time()
        self._total += 1
        self._endpoints[endpoint] += 1
        self._recent.append(now)
        if response_time_ms > 0:
            self._response_times.append(response_time_ms)
        # Keep only last hour
        cutoff = now - 3600
        self._recent = [t for t in self._recent if t > cutoff]

    def record_error(self) -> None:
        now = time.time()
        self._errors += 1
        self._recent_errors.append(now)
        cutoff = now - 3600
        self._recent_errors = [t for t in self._recent_errors if t > cutoff]

    def to_dict(self) -> dict:
        now = time.time()
        cutoff = now - 3600

        recent_count = sum(1 for t in self._recent if t > cutoff)
        recent_errors = sum(1 for t in self._recent_errors if t > cutoff)

        avg_ms = 0.0
        if self._response_times:
            avg_ms = sum(self._response_times[-1000:]) / min(len(self._response_times), 1000)

        return {
            "requests_total": self._total,
            "requests_last_hour": recent_count,
            "errors_total": self._errors,
            "errors_last_hour": recent_errors,
            "avg_response_ms": round(avg_ms, 1),
            "endpoints_hit": dict(self._endpoints),
        }
