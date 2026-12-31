# SRDC inference foundation

The current engine is deterministic simulation for backend and Chrome UI development. It emits `simulated: true` and a visible notice on every response, including errors. The displayed label and scores are synthetic values. Do not use them to warn, block, release or delete a download.

## Seven-stream report

Send UTF-8 JSON bytes with the schema identifier and streams object. The parser allows up to 64 KiB for the JSON document and 8 KiB of UTF-8 text per stream. Unknown fields, duplicate keys, invalid Unicode and non-text stream values are rejected. Text is already normalized by an external collector adapter. The schema does not establish collector trust or run any collection.

```json
{
  "schema": "srdc.behavior.v1",
  "streams": {
    "api": "queried system information",
    "drop": "",
    "registry": "read a registry entry",
    "files": "opened a text file",
    "extensions": "",
    "directories": "",
    "strings": ""
  }
}
```

An empty string means the collector observed the stream and saw no activity. A missing key or JSON null means the stream could not be observed. Any missing stream returns `insufficient_evidence` with the missing stream names and no class or scores. Other statuses are `invalid_report`, `unsupported_schema`, `input_too_large` and `engine_error`. Responses never echo report text or internal engine exceptions.

| Adapter | Ordered streams |
| --- | --- |
| `official-reference` | API, drop, registry, files, extensions, directories, strings |
| `development` | API, files, extensions, registry, directories, drop, strings |

`ClassifierConfig` selects the task, adapter and ordered labels. Binary requires 2 labels and family requires 12. Each can be called independently. The `InferenceEngine` interface consumes ordered normalized text and emits finite class scores. Scores are uncalibrated. The mock hashes the synthetic input and configuration to produce stable output. Production integration must bind the adapter, preprocessing, tokenizer, and label map to an independently verified checkpoint. See the [compatibility matrix](MODEL_COMPATIBILITY_MATRIX.md) and [provenance manifest template](model-provenance.template.json).

## CPU benchmark

Run from the repository root using the existing validation environment.

```powershell
& ../.venv/Scripts/python.exe -B -m src.srdc.benchmark --warm-runs 30
```

The CLI uses only the mock. The harness accepts a classifier factory and the same report fixture for future engine comparisons. It reports wall and process CPU time for factory initialization and first classification, plus warm median and p95. Peak working set is the OS-reported high-water mark for the process lifetime, including imports. It is not an incremental model-memory estimate. Start a fresh process per configuration and record CPU model, thread settings, package lock, fixture and artifact digests before comparing results. The mock run verifies benchmark instrumentation and cannot estimate GPT-2 latency, memory or accuracy.
