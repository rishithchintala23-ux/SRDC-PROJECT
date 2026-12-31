# SRDC Phase 2 model validation

## Results

Verified the requested Windows x64 virtual environment with Python 3.12.10, PyTorch 2.16.0+cpu (CUDA build version `None`), Transformers 5.27.1, Safetensors 0.8.0, Regex 2025.11.3 and pip 26.3.1. Imports and `pip check` passed. The pinned [requirements snapshot](../requirements-validation.txt) includes installed transitive packages. No packages were installed during verification.

The four files were inventoried by streaming raw bytes. PowerShell `Get-FileHash` independently reproduced the Python hashes on the same local files. The previous Phase 2 report had no checkpoint hashes because the directory was missing. No historical checkpoint digest was found in the reviewed repository records. The new digests are a local baseline. Independent origin, training lineage and authorization are still pending. [Checkpoint inventory](MODEL_COMPATIBILITY_MATRIX.md#local-byte-inventory)

The fixture suite passed 11 tests, including the approval guard, hash checks, mocked loader calls, source-derived tensor signatures and missing-versus-observed-empty reports. A randomly initialized GPT-2 with one layer, width 16, two attention heads and a 64-token vocabulary processed seven synthetic four-token streams on CPU. It produced finite hidden states of shape `[7, 4, 16]` with 4,592 parameters. A separate run also used Hugging Face offline settings and a Python audit hook blocking socket connections and DNS lookups. This verifies local API execution. The four checkpoints were never deserialized. Their tensor contents, accuracy, latency and memory are pending.

Phase 2B passed all 24 tests using the same environment. The additional tests included locally generated PyTorch and safetensors artifacts, malformed container and budget checks, invalid approvals and digests, report adapters and mock inference. The [benchmark harness](INFERENCE_FOUNDATION.md#cpu-benchmark) also completed a standalone 30-run simulated benchmark. These checks used no real checkpoint.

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

- The inventory path hashes raw bytes without importing PyTorch. Inspection checks the SHA-256 before parsing and uses CPU mapping and explicit `weights_only=True` for supported PyTorch archives. Only standalone inspection CLI startup sets the PyTorch thread count and clears additional safe globals registered on import. The restricted loader requires that list to be empty. The production companion imports neither PyTorch nor the inspection tool. Safetensors uses the local tensor parser. Historical training and inference entry points may use unrestricted loader defaults, remote model IDs, or outbound HTTP. Keep them out of the worker.
- Preflight bounds the raw file and declared expanded payload at 2 GiB, ZIP central directory and aggregate non-storage metadata at 2 MiB each, and ZIP storage entries at 4,096. It restricts ZIP members to state-archive records. Safetensors preflight checks the header, tensor count, dimensions, dtype and contiguous offsets before invoking its parser. Post-load checks bound total logical tensor bytes, tensor count (4,096), rank (8) and individual dimensions (1,000,000). Allowed dtypes are FP16/BF16/FP32/FP64, scalar I64 BatchNorm counts and legacy BOOL attention masks. These conservative policies can reject legitimately encoded artifacts.
- ZIP preflight checks directory declarations. It does not interpret PyTorch pickle tensor descriptors. The restricted loader can still allocate before post-load shape or dtype checks, ZIP declarations may be malformed, and the safetensors path reads the file into memory. None of the in-process budgets enforce actual peak memory, elapsed time or network isolation. [PyTorch serialization notes](https://docs.pytorch.org/docs/2.16/notes/serialization.html)
- Before any load, independently confirm the artifact origin and expected digest through a trusted release manifest or the original producer over a separate authenticated channel. Obtain explicit authorization for the specific artifact and intended inspection. Then run one artifact per process. Both `--isolated` and `--approve-load` are operator attestations. The script cannot establish external provenance, grant approval or enforce isolation. The local inventory is insufficient for this gate.
- Git ignore rules cover model directories and common weight formats, virtual environments, local credential files and generated caches. The ignore rules protect ordinary staging. Explicit force-adds or credentials embedded in a source file still require review of the staged diff.

### Externally enforced offline worker

1. Collect the producer's authenticated digest and training provenance, record explicit approval for the one artifact, and fill in the [provenance manifest](model-provenance.template.json). Do this before starting the worker.
2. Use an approved disposable VM with its virtual network adapter disconnected, no shared clipboard or host directories, no host credentials, and a standard user. Supply the reviewed code, verified offline environment, and exactly one checkpoint as read-only inputs. Use a bounded scratch volume and export only a bounded metadata report. Do not install or reconfigure host security to prepare a worker.
3. Have a trusted launcher bind the entire worker process tree to an OS-enforced memory and CPU limit before it runs. On Windows use a Job Object with job-wide committed-memory and CPU limits, no breakaway, and kill-on-close. Enforce an independent wall-clock timeout and terminate the job on timeout or failed startup checks. A starting inspection profile is 4 GiB job commit, two vCPUs, one PyTorch thread and 120 seconds elapsed, sized again after benign rehearsal. Disable network at the VM boundary and confirm the controls using benign fixtures, including a blocked connection attempt, an over-budget worker, and a wall-time kill. If the controls cannot be confirmed, do not inspect. [Windows Job Objects](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects)
4. Run one newly started worker for each approved digest. Reject unsupported formats, limit failures, mutated files and nonconforming tensor metadata. Save the reviewed result and destroy the VM. The current phase designs this process and tests the validator on harmless local fixtures. It does not certify an isolation deployment.

```powershell
# Future use only, after independent provenance verification and explicit approval.
python -I scripts/validate_checkpoints.py --inspect "$checkpoint" --sha256 "$expectedSha256" --isolated --approve-load --threads 1
```

The script emits the digest, byte count, parameter names, dimensions, dtypes, logical tensor bytes and matching architecture signatures. For PyTorch it requires stable 2.6.0 or newer as a minimum version gate. Use a currently patched release and the external isolation controls regardless of format. Missing dependencies, unsupported containers and restricted-load failures stop inspection. [PyTorch restricted-loader security advisory](https://github.com/pytorch/pytorch/security/advisories/GHSA-53q9-r3pm-6pq6)

### Dependency integrity for release and inspection

The pinned requirements snapshot records local versions. It does not authenticate package bytes. In an approved build environment, resolve the Windows x64 CPython 3.12 wheel set using trusted indexes, including the PyTorch CPU distribution. Verify each wheel and the Python installer against authenticated source or approved mirror records. Produce a platform-specific lock with SHA-256 hashes for every direct and transitive wheel. Archive the reviewed wheelhouse and lock, identify their revisions in the model manifest, and recreate the worker environment with `pip install --no-index --find-links <wheelhouse> --require-hashes --only-binary :all: -r <hashed-lock>`. Run import tests and `pip check` and record the runtime versions. A hash-verified wheelhouse was outside this phase. [pip secure installation](https://pip.pypa.io/en/stable/topics/secure-installs/)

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
