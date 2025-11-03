# Unified Production Metrics Virtualization Layer

The Unified Production Metrics Virtualization Layer (UMVL) provides a single insight surface over heterogeneous monitoring backends such as Prometheus, Datadog, and static or pre-aggregated datasets. It normalizes metric schemas, exposes uniform querying semantics, and offers pluggable aggregation so teams can stitch together fragmented telemetry without rewriting dashboards or alerting logic.

## Features

- Virtualizes multiple metric providers behind a consistent query interface.
- Normalizes samples into a common schema with label filtering and time slicing.
- Supports aggregation (`sum`, `avg`, `min`, `max`, `count`, `first`, `last`) and grouping across providers.
- Pluggable provider architecture with ready-to-use adapters for Prometheus, Datadog, and static datasets.
- YAML-based configuration for wiring providers together with optional offline fixtures.
- CLI tooling for ad hoc exploration plus programmatic API for integrations.

## Project Layout

```
src/umvl/
├── core.py                # Metric domain model, caching, virtualization engine
├── cli.py                 # Typer-based CLI entrypoint
├── config.py              # YAML configuration loader and helpers
└── datasources/
    ├── base.py            # Shared provider helper for dataset filtering
    ├── static.py          # Static dataset provider (tests, demos)
    ├── prometheus.py      # Prometheus HTTP API adapter (with offline mode)
    └── datadog.py         # Datadog timeseries API adapter (with offline mode)
examples/
├── demo-config.yaml       # Example UMVL configuration
└── data/static-metrics.yaml
tests/
└── test_virtualization.py # Core engine unit coverage
```

## Installation

UMVL targets Python 3.10+. Install with pip in editable mode to develop locally:

```bash
pip install -e ".[dev]"
```

This installs runtime dependencies (`typer`, `pyyaml`, `requests`) along with optional testing tools (`pytest`).

## Configuration

UMVL reads provider definitions from a YAML file. The demo configuration ships with the repository:

```yaml
cache_ttl: 30
providers:
  - type: static
    name: local-static
    path: examples/data/static-metrics.yaml
```

Static providers can embed records inline via `dataset` or reference a JSON/YAML file via `path`. Prometheus and Datadog providers accept their respective credentials and connection details:

```yaml
providers:
  - type: prometheus
    name: prod-prom
    endpoint: https://prometheus.example.com
    auth_token: ${PROM_TOKEN}
    step: 30          # seconds
  - type: datadog
    name: dd-prod
    api_key: ${DD_API_KEY}
    app_key: ${DD_APP_KEY}
```

Relative paths are resolved from the configuration file’s directory, making it easy to co-locate fixture data with configs.

## CLI Usage

Once installed, the `umvl` CLI can execute queries across all configured providers:

```bash
# List providers declared in the config
umvl providers --config examples/demo-config.yaml

# Query metrics with label filters and aggregation
umvl query http_requests_total \
  --config examples/demo-config.yaml \
  --label env=prod \
  --aggregation sum \
  --group-by source

# Emit JSON instead of a table
umvl query cpu_usage_percent \
  --config examples/demo-config.yaml \
  --output json
```

Parameters:

- `--label / -l` adds key=value label filters (repeatable).
- `--aggregation / -a` selects an aggregation function.
- `--group-by / -g` groups aggregation by label keys or the special `source` keyword.
- `--start` and `--end` accept ISO-8601 timestamps to bound the query window.

## Python API

Developers can embed UMVL directly:

```python
from umvl.config import load_layer, MetricQuery

layer = load_layer("examples/demo-config.yaml")
samples = layer.query(
    MetricQuery(
        metric="http_requests_total",
        labels={"env": "prod"},
        aggregation="sum",
        group_by=["source"],
    )
)
```

The `VirtualizationLayer` API also supports `stream()` for generator-style access without caching or aggregation.

## Testing

Unit coverage is provided through `pytest`:

```bash
pytest
```

Tests require `pytest` (installed via the `dev` extra).

## Roadmap

- Add adapters for additional observability backends (e.g., CloudWatch, New Relic).
- Incorporate metric schema discovery and automatic label mapping.
- Extend CLI with streaming tail mode and alert preview tooling.
- Provide Docker image / containerized deployment of the CLI service.
