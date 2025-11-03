from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Iterable, Optional

from umvl.core import Metric, MetricQuery


@dataclass
class SimpleMetricProvider(ABC):
    """
    Convenience base class for building metric providers that operate on an
    in-memory dataset.

    Subclasses should implement `_dataset` to return an iterable of `Metric`
    samples. The base class handles filtering logic according to the query.
    """

    name: str

    @abstractmethod
    def _dataset(self) -> Iterable[Metric]:
        raise NotImplementedError

    def fetch(self, query: MetricQuery) -> Iterable[Metric]:
        for metric in self._dataset():
            if not self._matches_name(metric, query.metric):
                continue
            if not self._matches_labels(metric, query.labels):
                continue
            if not self._matches_time(metric, query.start, query.end):
                continue
            yield metric

    @staticmethod
    def _matches_name(metric: Metric, name: Optional[str]) -> bool:
        return name is None or metric.name == name

    @staticmethod
    def _matches_labels(metric: Metric, labels: Optional[dict[str, str]]) -> bool:
        if labels is None:
            return True
        for key, value in labels.items():
            if metric.labels.get(key) != value:
                return False
        return True

    @staticmethod
    def _matches_time(
        metric: Metric,
        start: Optional[datetime],
        end: Optional[datetime],
    ) -> bool:
        if start and metric.timestamp < start:
            return False
        if end and metric.timestamp > end:
            return False
        return True

