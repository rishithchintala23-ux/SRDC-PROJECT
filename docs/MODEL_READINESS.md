# Model readiness

See [Bounded checkpoint validation](BOUNDED_MODEL_VALIDATION.md) for the Windows worker, recovered architecture candidates, and the procedure for a separately approved inspection.

Artifact identity is partially resolved. Phase 6D recomputed the raw SHA-256 of all four old/new family and binary checkpoints. Each matched the prior local inventory. The two directory names establish neither lineage nor quality. Producer identity and content remain externally dependent. [Inventory and source candidates](MODEL_COMPATIBILITY_MATRIX.md)

| Implementation | Input and architecture | Evidence gap |
| --- | --- | --- |
| Official research | Seven ordered streams with GPT-2 and LSTM launchers. Optional pooling heads pool the last tensor axis. | Published results have no verified mapping to these four digests. The paper’s eleven-feature statement has no documented mapping to the seven loader inputs. |
| Local reference | API, drop, registry, files, extensions, directories, strings. The trainer transposes before max pooling over token positions. | Filenames match save targets. The 344,064-wide head can also arise from a different pooling axis, so dimensions cannot select an implementation. Static PE proxies in the reference backend do not establish runtime coverage. |
| Development | The historical detector concatenates last-token embeddings in API, files, extensions, registry, directories, drop, strings order, with separate MLPs and family normalization. The production foundation has named adapters and simulated scoring. | Neither historical MLP input nor the production mock establishes compatibility with these four artifacts. |

[Paper and source comparison](RESEARCH_ANALYSIS.md) · [Official implementation](https://github.com/iDC-NEU/SRDC)

## Request from the original research team and checkpoint producer

- For each digest, provide an authenticated artifact manifest, exact source and training revisions, task, run identifier, architecture configuration, tensor schema, encoder revision, pooling type and axis, mask and padding behavior, and any separate normalization or head files. Identify the actual producer if the four artifacts were generated downstream.
- Provide pinned tokenizer vocabulary, merges, configuration and hashes, special token IDs, truncation and padding rules, seven-stream ordering, exact normalization and evidence extraction, and a reproducible sample-to-model-input fixture. Clarify the eleven-feature statement and distinguish observed inactivity from missing telemetry.
- Provide numeric class IDs, output ordering, thresholds and calibration, data revision and split memberships, duplicate controls, evaluation scripts, and expected logits for benign synthetic fixtures. Identify which artifact, if any, produced each reported result.
- Provide applicable licenses and explicit redistribution or adaptation terms for code, checkpoints, tokenizers, training inputs and any supplied fixtures. Confirm whether the producer can export and attest a tensor-only safetensors artifact directly.

## Validation and conversion gate

1. Verify producer pins independently and obtain separate approval for inspection. Rehearse a disposable offline VM with read-only inputs, bounded scratch space, no host credentials or shares, and externally enforced memory, CPU, and elapsed limits. Start from the existing 4 GiB worker commit, two vCPU, one torch thread and 120-second profile only after verifying host capacity and enforcing limits with harmless fixtures. Successful limit enforcement is pending. [Worker design](MODEL_VALIDATION.md)
2. Inspect one artifact at a time using the existing standalone restricted validator. Retain archive and tensor limits, verify complete keys, shapes, dtypes and expected storage semantics, and stop on any incompatibility or unsupported format. CLI approval flags do not enforce isolation. Avoid live samples and pretrained downloads.
3. Prefer producer-exported safetensors. Local conversion is conditionally feasible for supported dense tensors once provenance, rights and isolation pass. Explicitly handle shared storage and tied parameters using the reviewed model contract. Preserve tensor values, names, shape and dtype, validate the output header, round-trip tensors and compare golden logits before accepting it. Record both hashes, configuration, converter and runtime revisions, and any alias reconstruction. A conversion does not grant distribution rights.
4. Require comparable evaluation on authorized historical family holdout and contemporary time-separated behavioral reports, with representative benign cases and missing-evidence checks. Record CPU latency, memory, calibration and false positives before any production gate. Chrome metadata alone cannot supply observed Windows behavior.

Actual inspection, conversion and model enablement are blocked.
