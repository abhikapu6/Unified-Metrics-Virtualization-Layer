from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Iterable, Optional

from umvl.core import Metric, MetricQuery
from umvl.datasources.static import StaticDatasetProvider

try:
    import requests
except ModuleNotFoundError:  # pragma: no cover - optional dependency
    requests = None  # type: ignore


class DatadogProvider:
    """
    Fetch metrics from Datadog's timeseries API.

    Supports an optional offline dataset for deterministic testing.
    """

    def __init__(
        self,
        *,
        api_key: Optional[str] = None,
        app_key: Optional[str] = None,
        api_base: str = "https://api.datadoghq.com",
        name: str = "datadog",
        timeout: float = 10.0,
        offline_dataset: Optional[Iterable[Metric]] = None,
    ) -> None:
        self.name = name
        self._api_key = api_key
        self._app_key = app_key
        self._api_base = api_base.rstrip("/")
        self._timeout = timeout
        if offline_dataset is not None:
            self._offline = StaticDatasetProvider(
                name=f"{name}-offline", dataset=offline_dataset
            )
        else:
            self._offline = None

    def fetch(self, query: MetricQuery) -> Iterable[Metric]:
        if self._offline:
            yield from self._offline.fetch(query)
            return

        if requests is None:
            raise RuntimeError("requests is required for DatadogProvider remote access")
        if not self._api_key or not self._app_key:
            raise RuntimeError(
                "DatadogProvider requires api_key and app_key when not using offline mode"
            )
        if not query.metric:
            raise ValueError("Datadog queries require the metric field to be set")

        start = (query.start or datetime.utcnow() - timedelta(minutes=5)).astimezone(
            timezone.utc
        )
        end = (query.end or datetime.utcnow()).astimezone(timezone.utc)

        params = {
            "from": int(start.timestamp()),
            "to": int(end.timestamp()),
            "query": self._build_expression(query),
        }
        headers = {
            "DD-API-KEY": self._api_key,
            "DD-APPLICATION-KEY": self._app_key,
        }

        response = requests.get(  # type: ignore[misc]
            f"{self._api_base}/api/v1/query",
            params=params,
            headers=headers,
            timeout=self._timeout,
        )
        response.raise_for_status()
        payload = response.json()
        series_list = payload.get("series", [])

        for series in series_list:
            metric_name = series.get("metric", query.metric)
            tags = series.get("scope") or series.get("tag_set") or series.get("tags") or []
            labels = self._parse_tags(tags)
            for ts, value in series.get("pointlist", []):
                timestamp = datetime.fromtimestamp(float(ts) / 1000.0, tz=timezone.utc)
                yield Metric(
                    name=metric_name,
                    value=float(value),
                    timestamp=timestamp,
                    labels=labels,
                )

    @staticmethod
    def _build_expression(query: MetricQuery) -> str:
        if not query.labels:
            return query.metric or ""
        selectors = " AND ".join(f"{key}:{value}" for key, value in query.labels.items())
        return f"{query.metric}{{{selectors}}}"

    @staticmethod
    def _parse_tags(tags: Iterable[str]) -> dict[str, str]:
        labels: dict[str, str] = {}
        for tag in tags:
            if isinstance(tag, str) and ":" in tag:
                key, value = tag.split(":", 1)
                labels[key] = value
        return labels

