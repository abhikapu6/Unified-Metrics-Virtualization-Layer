from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, Optional

import typer

from umvl.config import MetricQuery, load_layer

app = typer.Typer(help="Unified Metrics Virtualization Layer CLI")


def _parse_labels(label_pairs: Iterable[str]) -> Dict[str, str]:
    labels: Dict[str, str] = {}
    for item in label_pairs:
        if "=" not in item:
            raise typer.BadParameter(
                f"Labels must be provided as key=value, got '{item}'"
            )
        key, value = item.split("=", 1)
        labels[key] = value
    return labels


def _parse_dt(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError as exc:  # pragma: no cover - input validation
        raise typer.BadParameter(
            "Date time values must be ISO-8601, e.g. 2024-02-01T12:30:00"
        ) from exc


@app.command()
def providers(
    config: Path = typer.Option(..., "--config", exists=True, readable=True, help="Path to UMVL YAML config"),
) -> None:
    """List registered providers defined by the configuration."""
    layer = load_layer(config)
    for provider in layer.providers():
        typer.echo(provider)


@app.command()
def query(
    metric: str = typer.Argument(..., help="Metric name or expression to query"),
    config: Path = typer.Option(..., "--config", exists=True, readable=True, help="Path to UMVL YAML config"),
    label: Optional[list[str]] = typer.Option(None, "--label", "-l", help="Label filter in key=value form"),
    start: Optional[str] = typer.Option(None, help="Start timestamp (ISO-8601)"),
    end: Optional[str] = typer.Option(None, help="End timestamp (ISO-8601)"),
    aggregation: Optional[str] = typer.Option(None, "--aggregation", "-a", help="Aggregation function"),
    group_by: Optional[list[str]] = typer.Option(None, "--group-by", "-g", help="Grouping labels for aggregation"),
    output: str = typer.Option("table", "--output", "-o", help="Output format: table or json"),
) -> None:
    """
    Execute a metrics query through the virtualization layer.

    Example:
    umvl query http_requests_total --config examples/demo-config.yaml -l env=prod --aggregation sum --group-by source
    """

    layer = load_layer(config)
    query_obj = MetricQuery(
        metric=metric,
        labels=_parse_labels(label or []),
        start=_parse_dt(start),
        end=_parse_dt(end),
        aggregation=aggregation,
        group_by=group_by,
    )
    samples = layer.query(query_obj)
    if output == "json":
        typer.echo(json.dumps([_metric_to_dict(sample) for sample in samples], indent=2, default=str))
    else:
        _render_table(samples)


def _render_table(samples) -> None:
    if not samples:
        typer.echo("No samples returned")
        return
    header = f"{'timestamp':<25} | {'metric':<30} | {'value':>12} | {'source':<20} | labels"
    typer.echo(header)
    typer.echo("-" * len(header))
    for sample in samples:
        labels = ", ".join(f"{key}={value}" for key, value in sorted(sample.labels.items()))
        typer.echo(
            f"{sample.timestamp.isoformat():<25} | {sample.name:<30} | {sample.value:>12.4f} | {sample.source:<20} | {labels}"
        )


def _metric_to_dict(metric):
    return {
        "timestamp": metric.timestamp.isoformat(),
        "metric": metric.name,
        "value": metric.value,
        "source": metric.source,
        "labels": metric.labels,
    }


if __name__ == "__main__":  # pragma: no cover
    app()

