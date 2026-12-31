# SRDC local companion architecture

Phases 3A and 3B implement a local Chrome Native Messaging host. Chrome launches a short-lived process and communicates over standard input and output. The host has no HTTP listener or browser-control integration. It supports explicitly requested simulation, metadata workflows and opt-in, read-only reputation lookups. The four real checkpoints remain uninspected, and real inference is unavailable.

## Components

| Module | Responsibility |
| --- | --- |
| `src/srdc/native_messaging.py` | Binary framing, extension-origin verification, local operator configuration, process deadlines and stderr events |
| `src/srdc/companion.py` | Contract dispatch, fixed model availability, synthetic analysis and response safeguards |
| `src/srdc/report.py`, `src/srdc/inference.py` | Phase 2B report validation and ordered feature adapters, reused with the mock engine |
| `src/srdc/file_hashing.py` | Read-only handles for local operator-approved files and bounded, streaming SHA-256 |
| `src/srdc/storage.py` | SQLite privacy settings, scan metadata and retention |
| `src/srdc/threat_intelligence.py`, `src/srdc/virustotal.py`, `src/srdc/risk.py` | Observable validation, consent-scoped cache, read-only VirusTotal provider and advisory risk rules |
| `src/srdc/credentials.py`, `src/srdc/reputation_quota.py` | Current-user Windows Credential Manager access and shared quota counters |

## Trust, privacy and file access

- Chrome enforces the manifest's exact extension allowlist. The process separately checks Chrome's caller-origin argument against the local configuration before opening the database or any grants. That argument is not authentication when a local process launches the host directly. Protect the launcher, manifest, configuration and database directory with OS permissions. Use a standard user and a fixed, signed launcher. Browser-delivered JSON must never configure an allowlist or authorize filesystem paths.
- File grants are defined in protected local configuration by the operator before startup. The host accepts up to eight grants, each a fixed regular file of up to 128 MiB. It rejects symlinks and reparse points, and on Windows accepts fixed-drive paths with no alternate streams or UNC/device syntax. Use trusted, non-writable parent directories and a locally selected file. The host compares file metadata before and after opening, pins the handle for its lifetime, and rejects detectable changes before or during hashing. Files are never executed. The grant check is not a sandbox against a local principal who can modify approved paths or files. A future UI must acquire consent through a native file picker rather than accept file paths from the extension.
- History defaults off. Opt-in only stores scan ID, UTC timestamp, task, status, simulated marker and caller-declared evidence source. No report text, score, file path, URL, digest, or credentials are stored. The hash endpoint does not create history. Entries expire after the configured 1–90 days and history is capped at 1,000 rows. Pruning occurs on startup and history reads or writes, not while the host is stopped. Clearing or disabling history removes rows transactionally. SQLite secure deletion is enabled for ordinary row deletion, but backups and filesystem copies are outside this policy.
- Logs are structured stderr events with a fixed event name, a validated operation name and an outcome code. They omit request IDs and payloads, exception text, paths, digests, credentials and reports. Stdout is reserved for protocol frames. Use a separate protected log destination if an installer collects stderr.
- The mock can process synthetic fixtures or explicitly submitted normalized reports. Every successful analysis says it is simulated, never emits model class labels or scores, and sets all five security-action flags to false. The companion has no workflow to block, delete, quarantine, release downloads or raise security alerts. An extension must render simulation as a test status only. Evidence source is a caller-declared label, not proof of provenance.
- Reputation lookup is disabled at startup. A protected operator config and credential are separate from the two consent gates. The only outbound transport is a fixed VirusTotal HTTPS GET; web targets are never visited and no scan submission is implemented. SQLite quota state contains request timing only, and the optional report cache is volatile. Review [provider licensing and privacy](THREAT_INTELLIGENCE.md) before deployment.

## Resource limits and failure handling

The host is single-threaded for request work. It caps input frames at 96 KiB, responses at 64 KiB, and handles at most 1,000 requests per process. It bounds reports separately, caps history pagination at 100 rows, uses a 500 ms SQLite busy timeout, and checks a five-second deadline during streaming hash reads. The standalone host watchdog exits with status 124 if frame I/O exceeds 60 seconds or startup/request execution exceeds 10 seconds. A hard deadline can close a port without a response. The extension should expire its own requests, handle disconnects explicitly, and avoid replaying mutations automatically. SQLite commits each mutation atomically, but a timeout after commit can leave the caller unsure of the outcome.

The checkpoint tool is a separate command with process-wide PyTorch settings applied only in standalone worker startup. The backend imports no PyTorch or checkpoint worker. Future model inspection still requires artifact provenance, explicit approval, and a rehearsed, offline process with OS-enforced resource limits. Real inference also requires a validated artifact-to-schema and label mapping, calibration and measured model behavior. See the [validation report](MODEL_VALIDATION.md).

No Windows registry keys or persistent services were created in Phase 3A. The native transport is exercised through a child process using the same binary protocol. Browser-driven end-to-end verification and deployment packaging remain pending. See the [protocol and registration guide](NATIVE_MESSAGING_PROTOCOL.md).
