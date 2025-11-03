from datetime import datetime, timedelta

from umvl.core import Metric, MetricQuery, VirtualizationLayer
from umvl.datasources.static import StaticDatasetProvider


def _metric(name: str, value: float, ts: str, labels: dict[str, str]) -> Metric:
    return Metric(
        name=name,
        value=value,
        timestamp=datetime.fromisoformat(ts),
        labels=labels,
    )


def test_aggregation_sum_group_by_source():
    dataset_a = [
        _metric(
            "http_requests_total",
            100,
            "2024-05-01T10:00:00",
            {"env": "prod", "service": "cart"},
        ),
        _metric(
            "http_requests_total",
            60,
            "2024-05-01T10:01:00",
            {"env": "prod", "service": "cart"},
        ),
    ]
    dataset_b = [
        _metric(
            "http_requests_total",
            40,
            "2024-05-01T10:00:30",
            {"env": "prod", "service": "checkout"},
        ),
    ]
    layer = VirtualizationLayer(
        providers=[
            StaticDatasetProvider(name="prometheus", dataset=dataset_a),
            StaticDatasetProvider(name="datadog", dataset=dataset_b),
        ],
        cache_ttl=timedelta(seconds=1),
    )

    result = layer.query(
        MetricQuery(
            metric="http_requests_total",
            aggregation="sum",
            group_by=["source"],
        )
    )

    assert len(result) == 2
    totals = {metric.source: metric.value for metric in result}
    assert totals["prometheus"] == 160
    assert totals["datadog"] == 40


def test_label_filtering_and_cache_hit():
    dataset = [
        _metric(
            "cpu_usage_percent",
            70.5,
            "2024-05-01T10:00:00",
            {"env": "prod", "region": "us-east-1"},
        ),
        _metric(
            "cpu_usage_percent",
            45.2,
            "2024-05-01T10:00:00",
            {"env": "staging", "region": "us-east-1"},
        ),
    ]
    provider = StaticDatasetProvider(name="static", dataset=dataset)
    layer = VirtualizationLayer(providers=[provider], cache_ttl=timedelta(minutes=1))
    query = MetricQuery(metric="cpu_usage_percent", labels={"env": "prod"})

    first = layer.query(query)
    second = layer.query(query)  # served from cache

    assert len(first) == 1
    assert first[0].labels["env"] == "prod"
    assert len(second) == 1
    assert second[0].value == first[0].value

