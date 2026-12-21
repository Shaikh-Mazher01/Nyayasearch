"""Tiny in-process metrics, shown at GET /metrics.
LangSmith has the full per-request detail; this gives a quick health picture
(and the zero-citation rate the handbook asks us to watch)."""
import threading
from collections import Counter, deque

from observability.stats import percentile


class Metrics:
    def __init__(self, window: int = 1000):
        self._lock = threading.Lock()
        self.requests = 0
        self.by_route: Counter = Counter()
        self.by_language: Counter = Counter()
        self.flags: Counter = Counter()
        self.zero_citation = 0
        self.errors = 0
        self._latencies: deque = deque(maxlen=window)

    def record(self, route: str, language: str, latency_ms: float, n_citations: int, flags: list[str]) -> None:
        with self._lock:
            self.requests += 1
            self.by_route[route] += 1
            self.by_language[language] += 1
            self.flags.update(flags)
            self._latencies.append(latency_ms)
            if route != "refused" and n_citations == 0:
                self.zero_citation += 1          # an answer without a citation = hallucination risk

    def record_error(self) -> None:
        with self._lock:
            self.errors += 1

    @staticmethod
    def _pct(values: list[float], p: float) -> float:
        return percentile(values, p)

    def snapshot(self) -> dict:
        with self._lock:
            lat = list(self._latencies)
            answered = self.requests - self.by_route.get("refused", 0)
            cache_hits = self.flags.get("cache_hit", 0) + self.flags.get("cache_hit_semantic", 0)
            return {
                "requests": self.requests,
                "errors": self.errors,
                "by_route": dict(self.by_route),
                "by_language": dict(self.by_language),
                "flags": dict(self.flags),
                "zero_citation_answers": self.zero_citation,
                "zero_citation_rate": round(self.zero_citation / answered, 4) if answered else 0.0,
                "cache_hits": cache_hits,
                "cache_hit_rate": round(cache_hits / self.requests, 4) if self.requests else 0.0,
                "latency_ms_p50": self._pct(lat, 0.50),
                "latency_ms_p75": self._pct(lat, 0.75),
                "latency_ms_p95": self._pct(lat, 0.95),
                "latency_ms_p99": self._pct(lat, 0.99)
            }
