from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Iterable, Optional

from umvl.core import Metric, MetricQuery
from umvl.datasources.static import StaticDatasetProvider

try:
    import requests
except ModuleNotFoundError:  # pragma: no cover - optional dependency
    requests = None  # type: ignore


class PrometheusProvider:
    """
    Fetch metrics from Prometheus using the query_range endpoint.

    The provider can operate in two modes:
    1. Remote mode (default) hitting the Prometheus HTTP API.
    2. Offline mode backed by a static dataset of metrics, useful for tests.
    """

    def __init__(
        self,
        *,
        endpoint: str,
        name: str = "prometheus",
        auth_token: Optional[str] = None,
        verify_ssl: bool = True,
        step: timedelta = timedelta(minutes=1),
        timeout: float = 10.0,
        offline_dataset: Optional[Iterable[Metric]] = None,
    ) -> None:
        self.name = name
        self._endpoint = endpoint.rstrip("/")
        self._auth_token = auth_token
        self._verify_ssl = verify_ssl
        self._step = step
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
            raise RuntimeError(
                "requests is required for PrometheusProvider remote access"
            )

        if not query.metric:
            raise ValueError("Prometheus queries require the metric field to be set")

        expression = self._build_expression(query)
        start = (query.start or datetime.utcnow() - timedelta(minutes=5)).astimezone(
            timezone.utc
        )
        end = (query.end or datetime.utcnow()).astimezone(timezone.utc)

        params = {
            "query": expression,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "step": int(self._step.total_seconds()),
        }

        headers = {"Accept": "application/json"}
        if self._auth_token:
            headers["Authorization"] = f"Bearer {self._auth_token}"

        response = requests.get(  # type: ignore[misc]
            f"{self._endpoint}/api/v1/query_range",
            params=params,
            headers=headers,
            timeout=self._timeout,
            verify=self._verify_ssl,
        )
        response.raise_for_status()
        payload = response.json()
        if payload.get("status") != "success":
            error = payload.get("error", "unknown error")
            raise RuntimeError(f"Prometheus query failed: {error}")

        data = payload.get("data", {})
        result_type = data.get("resultType")
        result = data.get("result", [])
        if result_type not in {"matrix", "vector"}:
            raise RuntimeError(f"Unsupported Prometheus result type: {result_type}")

        for series in result:
            metric_labels = series.get("metric", {})
            metric_name = metric_labels.pop("__name__", query.metric)
            if result_type == "matrix":
                points = series.get("values") or []
            else:
                # Vector responses return single sample as [timestamp, value]
                value = series.get("value")
                points = [value] if value else []
            for ts, value in points:
                yield Metric(
                    name=metric_name,
                    value=float(value),
                    timestamp=datetime.fromtimestamp(float(ts), tz=timezone.utc),
                    labels={k: str(v) for k, v in metric_labels.items()},
                )

    @staticmethod
    def _build_expression(query: MetricQuery) -> str:
        if not query.labels:
            return query.metric or ""
        selectors = ",".join(f'{key}="{value}"' for key, value in query.labels.items())
        return f'{query.metric}{{{selectors}}}'
