# SRDC Native Messaging protocol

## Version 1 framing and envelope

The wire format is Chrome Native Messaging. Write a four-byte unsigned native-endian length followed by that many bytes of UTF-8 JSON. The host accepts 1–98,304 bytes per request and produces up to 65,536 bytes per response. Windows stdin and stdout are binary. A malformed length or truncated frame ends the connection after a best-effort framed error. A complete frame containing bad JSON returns an error without resetting framing. [Chrome Native Messaging](https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging)

Every request has exactly four fields. IDs are 1–64 ASCII letters, digits, underscores or hyphens. Use IDs only for correlating responses. Unknown operations, unexpected fields, duplicate keys, invalid UTF-8, non-finite JSON, and unsupported contract versions are rejected.

```json
{"version":1,"id":"req_1","op":"health","params":{}}
{"version":1,"id":"req_1","ok":true,"result":{"status":"ready"}}
{"version":1,"id":"req_2","ok":false,"error":{"code":"model_unavailable"}}
```

A response uses `version`, `id`, `ok` and exactly one of `result` or `error`. The ID is null when the host cannot safely recover one. Error codes include `invalid_json`, `invalid_request`, `unsupported_version`, `unknown_operation`, `invalid_params`, `invalid_frame_size`, `truncated_frame`, `invalid_report`, `unsupported_schema`, `input_too_large`, `model_unavailable`, `engine_error`, `file_not_authorized`, `file_changed`, `file_too_large`, `timeout`, `local_io_error`, `storage_busy`, `storage_error` and `response_too_large`. A host disconnect may leave a write outcome unknown. Re-query state before attempting a write again.

| Operation | Exact params | Result |
| --- | --- | --- |
| `health` | `{}` | Host readiness |
| `service.info` | `{}` | Service name, transport, version, operations and disabled security actions |
| `model.availability` | `{}` | `real: unavailable_unvalidated`, `mock: available_simulated` |
| `behavior.analyze` | `mode` (`mock` or `real`), `task` (`binary` or `family`), `evidence_source` (`synthetic_fixture` or `imported_behavior_report`), `report` (object) | Server-generated scan ID and UTC timestamp, status, task, evidence source, simulated notice, missing streams, recording status, and all-false security actions. `real` returns `model_unavailable`. |
| `file.sha256` | `grant_id` (operator-configured ID) | SHA-256, byte count and `local_file_bytes` evidence source. No path parameter exists. |
| `history.list` | `limit` (integer 1–100) | Latest retained scan metadata first |
| `history.clear` | `{}` | `cleared: true` |
| `privacy.get` | `{}` | `history_enabled` and `retention_days` |
| `privacy.set` | `history_enabled` (boolean), `retention_days` (integer 1–90) | Applied settings. Disabling clears history. |
| `privacy.intelligence.get` | `{}` | Host-session `online_enabled`, `cache_enabled` and `provider_configured` |
| `privacy.intelligence.set` | `online_enabled` (boolean), `cache_enabled` (boolean) | Applied session preferences. Both default false; disabling online intelligence clears the cache and disables cache use. |
| `intelligence.lookup` | `kind` (`sha256` or `url`), `value` (string), `consent` (boolean confirmed for this observable) | Normalized `reputation` (provider, status, reason, simulated marker and four counts), `cached`, advisory `risk` and disabled `security_actions`. No raw observable or credential is returned. |

The embedded report uses [the seven-stream schema](INFERENCE_FOUNDATION.md#seven-stream-report). An empty stream is observed inactivity. Null or missing evidence yields a successful response with `status: insufficient_evidence`, no class or scores and an explicit list of missing streams. All mock responses omit ransomware verdicts. The extension must never derive security decisions from them.

Reputation operations use this same version 1 envelope. With online intelligence disabled, with consent denied, or on a provider failure, lookup returns `ok: true` and `reputation.status: unavailable` with a reason such as `online_disabled`, `consent_required`, `credential_unavailable`, `local_rate_limit`, `provider_quota`, or `timeout`. Missing reports are `unknown`, not an error or evidence of safety. Invalid observables use the envelope's `invalid_params` error. Use a connected native port to preserve explicitly enabled session preferences. A new process starts offline. Show the intended transmission to the user before sending `consent: true`. [Threat intelligence](THREAT_INTELLIGENCE.md) · [Risk policy](RISK_ASSESSMENT.md)

## Secure Windows host registration design

Registration is an installer task requiring separate approval. The installer should provide a signed executable with fixed absolute paths to the approved Python runtime, pinned application code and protected local configuration. The executable should run the host with a fixed working directory and preserve stdin, stdout and stderr. Forward Chrome's origin argument and optional `--parent-window=<number>` exactly. Never generate shell command text from those arguments. Do not use a generic interpreter executable as the manifest's host path.

See the [installer preparation guide](NATIVE_HOST_INSTALLER.md) for the Phase 6A read-only manifest and preflight tool, simulated registration ownership checks, rollback, uninstall, and the Phase 6B approval checklist.

Use a manifest named for the host and substitute the exact published extension ID at packaging time. This example uses a placeholder fixture ID.

```json
{
  "name": "com.srdc.companion",
  "description": "SRDC local companion",
  "path": "C:\\Program Files\\SRDC\\srdc-native-host.exe",
  "type": "stdio",
  "allowed_origins": ["chrome-extension://aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/"]
}
```

Match that same ID in the protected local configuration. The configuration is read at startup and is never sent over the browser protocol. Use a private existing database parent directory. Keep grants empty until a local user explicitly authorizes an exact regular file.

```json
{
  "extension_ids": ["aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"],
  "database": "C:\\Users\\Example\\AppData\\Local\\SRDC\\history.sqlite3",
  "file_grants": {}
}
```

The optional `virustotal` object contains operator-controlled rate, cache and timeout settings only. Never include the API key in the config. See [operator setup](THREAT_INTELLIGENCE.md#consent-and-credentials).

The approved per-user installer registers the full manifest path as the default value of `HKCU\Software\Google\Chrome\NativeMessagingHosts\com.srdc.companion`. Apply user-scoped, least-privilege controls. Chrome checks both registry views. Verify the allowlist in the manifest and local config, and test both allowed and denied extension IDs. The extension service worker should be the only application component connecting to the host. Validate the sender and schema before forwarding UI requests. Avoid accepting arbitrary forwarded web-page or content-script messages. [Chrome registration and permissions](https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging)

For development, use the subprocess framing tests and avoid registry writes. The equivalent host entry point from the repository root is `python -B -m src.srdc.native_messaging --config <protected-local-config.json> <caller-origin>`. Interactive input is unsuitable because this command expects binary frames.
