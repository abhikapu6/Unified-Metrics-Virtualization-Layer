from collections.abc import Iterable
from typing import List

from umvl.core import Metric
from umvl.datasources.base import SimpleMetricProvider


class StaticDatasetProvider(SimpleMetricProvider):
    """
    Provider backed by an in-memory list of metrics.

    Useful for tests, demos, or caching data pulled from other systems ahead of
    time.
    """

    def __init__(self, name: str, dataset: Iterable[Metric]):
        super().__init__(name=name)
        self._records: List[Metric] = list(dataset)

    def _dataset(self) -> Iterable[Metric]:
        return self._records

