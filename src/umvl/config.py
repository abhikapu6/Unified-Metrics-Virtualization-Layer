from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

import yaml

from umvl.core import Metric, MetricQuery, VirtualizationLayer
from umvl.datasources import DatadogProvider, PrometheusProvider, StaticDatasetProvider

ISO_FORMATS = [
    "%Y-%m-%dT%H:%M:%S.%f%z",
    "%Y-%m-%dT%H:%M:%S%z",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S.%f",
    "%Y-%m-%dT%H:%M:%S",
]


def load_layer(config_path: str | Path) -> VirtualizationLayer:
    """
    Load a VirtualizationLayer from a YAML configuration file.

    The configuration schema supports a ``providers`` list where each entry has
    a ``type`` field (``static``, ``prometheus``, ``datadog``). Additional keys
    depend on the provider. A top-level ``cache_ttl`` value in seconds controls
    result caching.
    """

    config_path = Path(config_path)
    config = _read_yaml(config_path)
    cache_ttl = timedelta(seconds=int(config.get("cache_ttl", 15)))
    layer = VirtualizationLayer(cache_ttl=cache_ttl)
    base_dir = config_path.parent

    for provider_cfg in config.get("providers", []):
        provider_type = provider_cfg.get("type")
        name = provider_cfg.get("name", provider_type)
        if provider_type == "static":
            dataset = _load_static_dataset(provider_cfg, base_dir)
            provider = StaticDatasetProvider(name=name, dataset=dataset)
        elif provider_type == "prometheus":
            provider = PrometheusProvider(
                endpoint=provider_cfg["endpoint"],
                name=name,
                auth_token=provider_cfg.get("auth_token"),
                verify_ssl=provider_cfg.get("verify_ssl", True),
                step=timedelta(seconds=int(provider_cfg.get("step", 60))),
            )
        elif provider_type == "datadog":
            provider = DatadogProvider(
                api_key=provider_cfg.get("api_key"),
                app_key=provider_cfg.get("app_key"),
                api_base=provider_cfg.get("api_base", "https://api.datadoghq.com"),
                name=name,
            )
        else:
            raise ValueError(f"Unknown provider type '{provider_type}'")
        layer.register_provider(provider)

    return layer


def _load_static_dataset(cfg: Dict[str, Any], base_dir: Path) -> Iterable[Metric]:
    if "dataset" in cfg:
        samples = cfg["dataset"]
    elif "path" in cfg:
        samples = _load_dataset_from_file(base_dir / cfg["path"])
    else:
        raise ValueError("Static provider requires 'dataset' inline or 'path'")
    return [_metric_from_dict(entry) for entry in samples]


def _metric_from_dict(payload: Dict[str, Any]) -> Metric:
    timestamp = payload.get("timestamp")
    if isinstance(timestamp, (int, float)):
        dt = datetime.fromtimestamp(float(timestamp))
    elif isinstance(timestamp, str):
        dt = _parse_datetime(timestamp)
    else:
        raise ValueError("Metric timestamp must be a string or epoch value")

    return Metric(
        name=payload["name"],
        value=float(payload["value"]),
        timestamp=dt,
        labels={str(key): str(value) for key, value in payload.get("labels", {}).items()},
        source=payload.get("source", "static"),
    )


def _parse_datetime(value: str) -> datetime:
    for fmt in ISO_FORMATS:
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    raise ValueError(f"Unable to parse datetime '{value}'")


def _load_dataset_from_file(path: Path) -> List[Dict[str, Any]]:
    full_path = path
    if not full_path.exists():
        raise FileNotFoundError(full_path)
    content = full_path.read_text()
    if full_path.suffix in {".yaml", ".yml"}:
        return yaml.safe_load(content)
    if full_path.suffix == ".json":
        return json.loads(content)
    raise ValueError(f"Unsupported dataset format for '{path}'")


def _read_yaml(path: Path) -> Dict[str, Any]:
    return yaml.safe_load(path.read_text())


__all__ = ["load_layer", "MetricQuery", "Metric"]
