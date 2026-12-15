"""Routing provider interface plus shared HTTP plumbing (timeouts, retry, error mapping)."""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

import requests

from routing.exceptions import UpstreamTimeoutError, UpstreamUnavailableError

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class LatLon:
    lat: float
    lon: float


@dataclass(slots=True)
class RouteResult:
    """A driving route. ``polyline`` is always Google-encoded with precision 6."""

    distance_miles: float
    duration_hours: float
    polyline: str
    provider: str

    def to_cache(self) -> dict[str, Any]:
        return {
            "distance_miles": self.distance_miles,
            "duration_hours": self.duration_hours,
            "polyline": self.polyline,
            "provider": self.provider,
        }

    @classmethod
    def from_cache(cls, data: dict[str, Any]) -> RouteResult:
        return cls(**data)


@dataclass
class CallCounter:
    """Counts outbound HTTP requests (retries included) so the API can report them."""

    calls: int = 0
    log: list[str] = field(default_factory=list)


class RoutingProvider(ABC):
    """A driving-directions backend. Implementations make exactly one logical call per route."""

    name: str = "base"

    def __init__(
        self,
        *,
        connect_timeout: float = 3.0,
        read_timeout: float = 10.0,
        retries: int = 1,
        backoff: float = 0.3,
        session: requests.Session | None = None,
    ) -> None:
        self.timeout = (connect_timeout, read_timeout)
        self.retries = retries
        self.backoff = backoff
        self.session = session or requests.Session()

    @abstractmethod
    def route(self, start: LatLon, end: LatLon, counter: CallCounter) -> RouteResult:
        """Return the driving route between two points."""

    def _request(self, method: str, url: str, counter: CallCounter, **kwargs: Any) -> requests.Response:
        """HTTP call with timeouts and ``retries`` retries (exponential backoff) on transient errors.

        4xx responses are returned to the caller (they are not transient); timeouts map to
        504 and connection errors / 5xx to 502 once retries are exhausted.
        """
        last_exc: Exception | None = None
        for attempt in range(self.retries + 1):
            if attempt:
                time.sleep(self.backoff * 2 ** (attempt - 1))
            counter.calls += 1
            counter.log.append(f"{self.name}:{method} {url.split('?')[0]}")
            try:
                resp = self.session.request(method, url, timeout=self.timeout, **kwargs)
            except requests.Timeout as exc:
                last_exc = exc
                logger.warning("%s timeout (attempt %d)", self.name, attempt + 1)
                continue
            except requests.RequestException as exc:
                last_exc = exc
                logger.warning("%s connection error (attempt %d): %s", self.name, attempt + 1, exc)
                continue
            if resp.status_code >= 500 or resp.status_code == 429:
                last_exc = UpstreamUnavailableError(
                    f"Routing provider '{self.name}' returned HTTP {resp.status_code}.",
                    {"provider": self.name, "status": resp.status_code},
                )
                continue
            return resp
        if isinstance(last_exc, requests.Timeout):
            raise UpstreamTimeoutError(
                f"Routing provider '{self.name}' timed out.", {"provider": self.name}
            ) from last_exc
        if isinstance(last_exc, UpstreamUnavailableError):
            raise last_exc
        raise UpstreamUnavailableError(
            f"Routing provider '{self.name}' is unreachable.", {"provider": self.name}
        ) from last_exc
