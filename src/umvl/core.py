from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from threading import Lock
from typing import Callable, Dict, Iterable, Iterator, List, Optional, Protocol


@dataclass(frozen=True)
class Metric:
    """Normalized metric sample."""

    name: str
    value: float
    timestamp: datetime
    labels: Dict[str, str] = field(default_factory=dict)
    source: str = "anonymous"

    def with_source(self, source: str) -> "Metric":
        return Metric(
            name=self.name,
            value=self.value,
            timestamp=self.timestamp,
            labels=self.labels,
            source=source,
        )


@dataclass(frozen=True)
class MetricQuery:
    """Query definition used by the virtualization layer."""

    metric: Optional[str] = None
    labels: Optional[Dict[str, str]] = None
    start: Optional[datetime] = None
    end: Optional[datetime] = None
    aggregation: Optional[str] = None
    group_by: Optional[List[str]] = None


class MetricProvider(Protocol):
    """Source-specific provider interface."""

    name: str

    def fetch(self, query: MetricQuery) -> Iterable[Metric]:
        """Return samples matching the query."""


AggregatorFn = Callable[[List[float]], float]


def _aggregation_registry() -> Dict[str, AggregatorFn]:
    return {
        "avg": lambda values: sum(values) / len(values) if values else float("nan"),
        "sum": sum,
        "min": min,
        "max": max,
        "count": lambda values: float(len(values)),
        "last": lambda values: values[-1] if values else float("nan"),
        "first": lambda values: values[0] if values else float("nan"),
    }


class TTLCache:
    """Very small and thread-safe TTL cache for provider results."""

    def __init__(self, ttl: timedelta):
        self._ttl = ttl
        self._store: Dict[str, tuple[datetime, List[Metric]]] = {}
        self._lock = Lock()

    def get(self, key: str) -> Optional[List[Metric]]:
        with self._lock:
            entry = self._store.get(key)
            if not entry:
                return None
            expires_at, value = entry
            if expires_at < datetime.utcnow():
                self._store.pop(key, None)
                return None
            return value

    def set(self, key: str, value: List[Metric]) -> None:
        with self._lock:
            self._store[key] = (datetime.utcnow() + self._ttl, value)


class VirtualizationLayer:
    """Virtualizes multiple metric providers behind a unified API."""

    def __init__(
        self,
        *,
        providers: Optional[Iterable[MetricProvider]] = None,
        cache_ttl: timedelta = timedelta(seconds=10),
    ):
        self._providers: Dict[str, MetricProvider] = {}
        self._cache = TTLCache(cache_ttl)
        if providers:
            for provider in providers:
                self.register_provider(provider)

    def register_provider(self, provider: MetricProvider) -> None:
        if provider.name in self._providers:
            raise ValueError(f"Provider '{provider.name}' already registered")
        self._providers[provider.name] = provider

    def remove_provider(self, name: str) -> None:
        self._providers.pop(name, None)

    def providers(self) -> List[str]:
        return list(self._providers)

    def query(self, query: MetricQuery) -> List[Metric]:
        samples: List[Metric] = []
        for provider in self._providers.values():
            cache_key = self._cache_key(provider.name, query)
            cached = self._cache.get(cache_key)
            if cached is not None:
                samples.extend(cached)
                continue

            fetched = list(provider.fetch(query))
            normalized = [metric.with_source(provider.name) for metric in fetched]
            self._cache.set(cache_key, normalized)
            samples.extend(normalized)

        if query.aggregation:
            return self._aggregate(samples, query.aggregation, query.group_by)
        return samples

    def stream(self, query: MetricQuery) -> Iterator[Metric]:
        for provider in self._providers.values():
            yield from (
                metric.with_source(provider.name) for metric in provider.fetch(query)
            )

    def _cache_key(self, provider: str, query: MetricQuery) -> str:
        # A deterministic hash representation; labels order does not matter.
        labels = tuple(sorted((query.labels or {}).items()))
        return "|".join(
            [
                provider,
                query.metric or "*",
                repr(labels),
                (query.start or datetime.min).isoformat(),
                (query.end or datetime.max).isoformat(),
                query.aggregation or "",
                repr(tuple(query.group_by or [])),
            ]
        )

    def _aggregate(
        self, samples: List[Metric], aggregation: str, group_by: Optional[List[str]]
    ) -> List[Metric]:
        aggregation = aggregation.lower()
        aggregators = _aggregation_registry()
        if aggregation not in aggregators:
            raise ValueError(
                f"Unsupported aggregation '{aggregation}'. "
                f"Available: {', '.join(sorted(aggregators))}"
            )

        key_fn = self._build_group_key(group_by)
        buckets: Dict[str, List[Metric]] = defaultdict(list)
        for sample in samples:
            buckets[key_fn(sample)].append(sample)

        agg_fn = aggregators[aggregation]
        aggregated: List[Metric] = []
        for key, metrics in buckets.items():
            values = [metric.value for metric in metrics]
            # Use latest timestamp to represent bucket freshness.
            timestamp = max(metric.timestamp for metric in metrics)
            labels = self._merge_labels(metrics, group_by)
            aggregated.append(
                Metric(
                    name=metrics[0].name,
                    value=agg_fn(values),
                    timestamp=timestamp,
                    labels=labels,
                    source=";".join({metric.source for metric in metrics}),
                )
            )
        return aggregated

    @staticmethod
    def _build_group_key(group_by: Optional[List[str]]) -> Callable[[Metric], str]:
        if not group_by:
            return lambda _: "__all__"

        def key(metric: Metric) -> str:
            parts = []
            for field in group_by:
                if field == "source":
                    parts.append(metric.source)
                elif field == "name":
                    parts.append(metric.name)
                else:
                    parts.append(metric.labels.get(field, "__missing__"))
            return "|".join(parts)

        return key

    @staticmethod
    def _merge_labels(
        metrics: Iterable[Metric], group_by: Optional[List[str]]
    ) -> Dict[str, str]:
        merged: Dict[str, str] = {}
        for metric in metrics:
            for key, value in metric.labels.items():
                if key in merged and merged[key] != value:
                    merged[key] = "__mixed__"
                else:
                    merged[key] = value
        if group_by:
            return {
                key: merged.get(key, "__mixed__")
                for key in group_by
                if key not in {"source", "name"}
            }
        return merged
