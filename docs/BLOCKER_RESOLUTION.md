# Phase 6D blocker resolution

| Blocker | Status | Exit evidence |
| --- | --- | --- |
| Local checkpoint identity | Partially resolved | Four raw hashes match the local inventory. Obtain producer-attested manifests. |
| Model contract, evaluation and redistribution | Externally dependent | Obtain exact training and inference inputs, golden fixtures, split evidence and rights. |
| Isolation rehearsal, safetensors and real inference | Blocked | Approved offline resource-limited worker and verified model contract. |
| License selection and release rights | Externally dependent | Owner approves code license and artifact-specific rights and release allowlist. |
| Free signing and production artifacts | Externally dependent | Eligible license, documented qualifying release, verifiable build and authorized signing governance. |
| Read-only preflight and simulated rollback | Resolved for preparation | Existing fixtures cover path, integrity, ownership conflicts and rollback. |
| Registered Chrome integration | Blocked | Independently pinned signed package, ACL and registry ownership review, explicit registration approval and harmless Chrome rehearsal. |
| Protocol and local UI fixture verification | Resolved for preparation | Existing automated suites and separate Chrome fixtures exercise these boundaries. They do not exercise a registered host. |

## Installation and rollback checklist

1. Pin a verified build revision, signed launcher and Python, all runtime artifacts, and a detached inventory. Confirm the exact Chrome extension ID and both matching allowlists. Keep online intelligence off, real AI unavailable and initial grants empty.
2. Inspect package, config and data owners and inherited ACLs, parent directories, reparse points and hard links. Separate mutable SQLite and receipts from verified program files. A same-user attacker is outside a per-user installation's isolation boundary.
3. Run the existing read-only preflight against the real paths and independent signer and inventory digests. Inspect both HKCU and HKLM views and stop on conflicts or uncertain ownership. Identical HKCU reads may alias a shared physical key.
4. After explicit approval, record the previous owned registration and intended value in a protected receipt. Stage and verify before changing the single approved per-user target. Recheck ownership before writing and read back both views. Verify allowed and denied origins with harmless fixtures and confirm the offline and unvalidated status.
5. On failure, restore only the prior owned value or remove the newly created value if it still matches the receipt. Stop on concurrent changes. Verify the resulting Chrome state. Preserve configuration, data and credentials unless separately approved for removal.

[Read-only tooling and installer design](NATIVE_HOST_INSTALLER.md) · [Model readiness](MODEL_READINESS.md) · [Licensing audit](LICENSING_AUDIT.md) · [Signing feasibility](SIGNING_FEASIBILITY.md)
