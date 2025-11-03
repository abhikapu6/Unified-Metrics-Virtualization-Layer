"""
Unified Metrics Virtualization Layer (UMVL).

This package provides a modular framework for federating metrics across
heterogeneous production monitoring backends. Providers encapsulate
source-specific access patterns, while the virtualization layer offers a
unified querying surface with aggregation, caching, and enrichment.
"""

from .core import Metric, MetricQuery, VirtualizationLayer

__all__ = ["Metric", "MetricQuery", "VirtualizationLayer"]

