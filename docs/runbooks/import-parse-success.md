# Import parse success

**Alert:** `AhanrobaImportParseSuccess` · **SLO:** at least 97% of clean resume documents parse · **Severity:** ticket

## What it means

`ahanroba_import_documents_total{outcome="failed"}` is high compared with `outcome="parsed"`. Documents rejected by the virus scan (`outcome="rejected"`) do not count against the SLO.

## Check

1. Which batches fail: the import report in the product (`/imports/{id}`) lists each failed file with its reason; `import_failed` and `import_rejected` in `ahanroba-import` logs carry the batch id.
2. Core document parsing: `POST /platform/v1/documents` failures show up as `parse_failed`. Check Core's logs and the `prompts/core/cv_parser` calls.
3. File mix: scanned images without text, encrypted PDFs (`encrypted`) and unsupported formats (`unsupported`) are reported per file and are expected in small numbers.
4. AI: CV parsing uses the AI gateway; see [ai-degraded.md](ai-degraded.md) when the gateway reports `ai-unavailable`.

## Mitigate

- Core or AI outage: nothing is lost. The batch stays in its state and can be processed again from the product once Core is healthy.
- A new file type in the wild: add a fixture to `apps/import/tests` and support it in `ahanroba_import/sources.py`.
- Pressure on the worker: KEDA scales `ahanroba-import` on the lag of `ahanroba-int.imports`; raise `components.import.keda.maxReplicas` or `AHANROBA_IMPORT_PARSE_CONCURRENCY` carefully, since Core parsing is the bottleneck.
