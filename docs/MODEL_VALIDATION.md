# SRDC Phase 2 model validation

## Results

The requested `D:\SRDC-Workspace\models` directory does not exist in the visible workspace. A recursive search, including ignored and hidden files, found no checkpoint or tokenizer files in either repository. The hash inventory command stopped with `FileNotFoundError`. No real file sizes, hashes, tensor structures, predictions, latency, process memory or accuracy were measured. No serialized model objects were opened.

The bundled Python runtime has no PyTorch, Transformers or safetensors installed. The standard-library test suite passed eight tests covering streamed hashing, hash mismatch rejection, restricted loader arguments and preflight checks, exact development head signatures, pooling ambiguity, the official LSTM signature, and synthetic reports with ordered slots and absent versus observed-empty evidence. The loader tests use mocks. Synthetic report fixtures exercise the input contract without running an encoder. This is a compatibility procedure with source-derived candidates, not an empirical model comparison. See the [compatibility matrix](MODEL_COMPATIBILITY_MATRIX.md).

## Reproduce the checks

Run from the development repository. Inventory only reads and hashes bytes.

```powershell
python -B -m unittest discover -s tests -v
python scripts/validate_checkpoints.py --inventory D:/SRDC-Workspace/models
```

Inspect in a disposable offline environment with a current patched CPU PyTorch build, a current safetensors package if needed, a read-only artifact mount and CPU, memory and time limits. Verify provenance and obtain the expected digest independently. The script's `--isolated` flag records operator confirmation. Isolation must be configured externally. Pass only one checkpoint per process.

```powershell
python -I scripts/validate_checkpoints.py --inspect "$checkpoint" --sha256 "$expectedSha256" --isolated --threads 1
```

The script emits the digest, byte count, parameter names, dimensions, dtypes, logical tensor bytes and matching architecture signatures. For PyTorch it requires stable 2.6.0 or newer as a minimum version gate, restricts input to ZIP serialization, enforces CPU placement and explicitly requests `weights_only=True` with no user allowlist. Use the latest patched release and the external isolation controls regardless of format. Missing dependencies, unsupported containers and restricted-load failures stop inspection. [PyTorch serialization](https://docs.pytorch.org/docs/stable/notes/serialization.html) · [PyTorch restricted-loader security advisory](https://github.com/pytorch/pytorch/security/advisories/GHSA-53q9-r3pm-6pq6)

For an exact development head candidate, append `--head-smoke 20` to run a strict CPU state load and a deterministic synthetic embedding forward pass in evaluation mode. It checks output shape, finite logits and repeatability, and emits median warm forward latency. This mode excludes tokenization, the encoder and any normalization. Logical tensor bytes are the sum of tensor element sizes and can count shared storage more than once. They are not process memory. Full GPT-2/LSTM/pooling smoke is pending the checkpoints, pinned local tokenizer/encoder artifacts and confirmed contracts.

## Complete the comparison when artifacts are available

1. Inventory and pin all four files and their source revisions. Obtain local tokenizer files, exact GPT-2 configuration, and any separate encoder or normalization artifacts. Verify feature order and special token IDs with a distinct marker in each stream. Check masks for partially populated, observed-empty and truncated streams. Unavailable categories must prevent scoring before they reach GPT-2.
2. Compare complete state-dict keys, dtypes and shapes to the selected architecture, then compare local logits on a golden fixture created by its training/preprocessing implementation. Synthetic complete reports should yield finite outputs of shape `[1, 2]` or `[1, 12]`, as appropriate. Use the same benign report corpus and known coverage to compare systems. Different schemas require model-specific adapters for the same source report. Missing evidence must be reported independently of model scores.
3. Measure cold load, first forward, warm median and p95 on the same CPU with fixed thread counts and equivalent evidence. Record process peak working set from an external monitor, alongside model tensor bytes. Measure tokenizer, encoder, head and end-to-end time separately. A smaller, newer or faster artifact has no demonstrated accuracy advantage without comparable test results.

## Data required for accuracy claims

- The exact Sgandurra indicator matrix, variable dictionary and family map with stable row IDs, plus authorized split membership. Recreate the seven-seen/four-unseen family test and balanced goodware allocation before comparing to the paper.
- A contemporary, time-separated Windows behavior set with verified benign and ransomware labels, program and family provenance, observation windows, and capture coverage. Obtain approved existing telemetry or reports. Keep variants and near-duplicate artifacts together across splits.
- Representative benign Chrome download cases for false-positive measurement, plus intentionally incomplete, unsupported and observed-idle reports to measure abstention and absent-evidence handling. Use no live samples on the host.
- Distinct calibration and untouched test sets. Report sample counts, family-level support, balanced accuracy, precision/recall/F1, false positives at plausible prevalence, calibration and abstention. Synthetic reports are functional fixtures and provide no accuracy estimate.
