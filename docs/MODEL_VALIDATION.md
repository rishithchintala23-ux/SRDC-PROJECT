# SRDC Phase 2 model validation

## Results

Verified the requested Windows x64 virtual environment with Python 3.12.10, PyTorch 2.16.0+cpu (CUDA build version `None`), Transformers 5.27.1, Safetensors 0.8.0, Regex 2025.11.3 and pip 26.3.1. Imports and `pip check` passed. The pinned [requirements snapshot](../requirements-validation.txt) includes installed transitive packages. No packages were installed during verification.

The four files were inventoried by streaming raw bytes. PowerShell `Get-FileHash` independently reproduced the Python hashes on the same local files. The previous Phase 2 report had no checkpoint hashes because the directory was missing. No historical checkpoint digest was found in the reviewed repository records. The new digests are a local baseline. Independent origin, training lineage and authorization are still pending. [Checkpoint inventory](MODEL_COMPATIBILITY_MATRIX.md#local-byte-inventory)

The fixture suite passed 11 tests, including the approval guard, hash checks, mocked loader calls, source-derived tensor signatures and missing-versus-observed-empty reports. A randomly initialized GPT-2 with one layer, width 16, two attention heads and a 64-token vocabulary processed seven synthetic four-token streams on CPU. It produced finite hidden states of shape `[7, 4, 16]` with 4,592 parameters. A separate run also used Hugging Face offline settings and a Python audit hook blocking socket connections and DNS lookups. This verifies local API execution. The four checkpoints were never deserialized. Their tensor contents, accuracy, latency and memory are pending.

## Recreate the environment

For an approved future rebuild, use Windows x64 Python 3.12.10 and a clean virtual environment. Install the exact CPU wheel from the official CPU index before applying the full snapshot. If that exact wheel or another pin is unavailable, obtain the verified original wheel from the approved package source. A fresh installation was outside this verification.

```powershell
$python = 'D:/SRDC-Workspace/.venv/Scripts/python.exe'
& $python -m pip install --no-deps --index-url https://download.pytorch.org/whl/cpu 'torch==2.16.0+cpu'
& $python -m pip install -r requirements-validation.txt
& $python -m pip check
```

[PyTorch installation guide](https://pytorch.org/get-started/locally/)

## Reproduce the checks

Run from the development repository. Inventory only reads and hashes bytes.

```powershell
$python = 'D:/SRDC-Workspace/.venv/Scripts/python.exe'
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:HF_HUB_DISABLE_TELEMETRY = '1'
& $python -B -m unittest discover -s tests -v
& $python -IB scripts/validate_checkpoints.py --inventory D:/SRDC-Workspace/models
```

## Security audit and approval gate

- The validator's inventory path reads bytes and does not import PyTorch. Inspection uses CPU mapping and explicit `weights_only=True` for ZIP-format PyTorch files and rejects a nonempty custom allowlist. Safetensors uses the local tensor parser. There is no fallback to unrestricted loading, no pretrained downloader and no outbound network action in the validator. Several historical training and inference entry points call `torch.load` without an explicit restricted mode and/or use `from_pretrained` with remote identifiers. The reference backend also has outbound HTTP paths. Keep those entry points out of the eventual inspection process.
- The 2 GiB file check and thread cap do not limit expanded ZIP storage, allocation from tensor metadata or parser CPU time. The current safetensors path reads the file into memory, and PyTorch can allocate before post-load shape checks. Restricted loading addresses arbitrary Python object reconstruction but cannot replace runtime patching and resource isolation. Use a disposable low-privilege offline environment with hard process memory/CPU/time limits, read-only input and no host credentials. Review archive and tensor size budgets before allowing allocation. Stop on unsupported format, unexpected objects or resource-limit failures.
- Before any load, independently confirm the artifact origin and expected digest through a trusted release manifest or the original producer over a separate authenticated channel. Obtain explicit authorization for the specific artifact and intended inspection. Then run one artifact per process. Both `--isolated` and `--approve-load` are operator attestations. The script cannot establish external provenance, grant approval or enforce isolation. The local inventory is insufficient for this gate.
- Git ignore rules cover model directories and common weight formats, virtual environments, local credential files and generated caches. The ignore rules protect ordinary staging. Explicit force-adds or credentials embedded in a source file still require review of the staged diff.

```powershell
# Future use only, after independent provenance verification and explicit approval.
python -I scripts/validate_checkpoints.py --inspect "$checkpoint" --sha256 "$expectedSha256" --isolated --approve-load --threads 1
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
