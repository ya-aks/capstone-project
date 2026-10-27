"""The monitoring configuration parses and only queries metrics the application actually exports."""

import json
import re
from pathlib import Path

import yaml
from prometheus_client import REGISTRY

import src.monitoring  # noqa: F401  registers the metrics

ROOT = Path(__file__).resolve().parent.parent


def exported_names() -> set[str]:
    """Series names from the metric definitions, so labelled metrics count before they are first used."""
    suffixes = {"counter": ["_total"], "histogram": ["_bucket", "_sum", "_count"], "gauge": [""]}
    return {metric.name + suffix for metric in REGISTRY.collect() for suffix in suffixes.get(metric.type, [""])}


def test_configuration_files_parse():
    for path in ["docker-compose.yml", "monitoring/prometheus.yml",
                 "monitoring/grafana/provisioning/datasources/prometheus.yml",
                 "monitoring/grafana/provisioning/dashboards/provider.yml"]:
        assert yaml.safe_load((ROOT / path).read_text())


def test_dashboard_queries_reference_exported_metrics():
    dashboard = json.loads((ROOT / "monitoring/grafana/dashboards/support.json").read_text())
    exported = exported_names()
    queried = {name for panel in dashboard["panels"] for target in panel["targets"]
               for name in re.findall(r"\b([a-z_]+_(?:total|bucket|disabled))\b", target["expr"])}
    assert queried, "the dashboard should query something"
    assert queried <= exported, f"dashboard queries metrics the app never exports: {queried - exported}"
