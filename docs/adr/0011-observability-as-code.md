# 11. Observability as code

- Status: Accepted
- Date: 2026-10-09

## Context

The product spec sets SLOs: 99.9% availability for the API and search, p95 read and write latency, search latency, import parse success, preview latency and a stricter objective for the public preference page. Alerts without runbooks are noise, and dashboards edited by hand drift.

## Decision

- Services export Prometheus metrics: `http_server_request_duration_seconds` with OpenTelemetry semantic labels on the API and search, and domain counters for bus events, AI calls, outbox publishing and import parsing. Workers expose the same registry on an opt-in metrics port. Traces go to OTLP.
- SLOs are Sloth `PrometheusServiceLevel` resources in the Helm chart, other alerts are a `PrometheusRule`, and the Grafana dashboard is JSON in the chart. Every alert carries a `runbook` link to `docs/runbooks/`.
- Logs are JSON with personal data scrubbed before they leave the process.

## Consequences

- An alert, its runbook and the metric it uses change in the same pull request.
- Prometheus Operator and Sloth are cluster requirements of the chart.
