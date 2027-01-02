# Phase 7B dataset preparation

## Provenance and permissions

The processed CSV entered the reference repository in commit `f6d3e53`. Its schema and aggregate counts match the expected semantic adaptation of the RISS/Sgandurra et al. 2016 behavioral benchmark. The reference history does not establish a raw-input checksum, preprocessing invocation, or per-row lineage. The RISS source makes the benchmark available and requests attribution, but the reviewed source does not state explicit terms for this derived CSV, research reuse, or redistribution. Confirm those rights with the custodians before training or sharing. Phase 7B performed local preparation only. [RISS dataset page](https://rissgroup.org/ransomware-dataset/) · [Original dataset repository](https://github.com/rissgrouphub/ransomwaredataset2016) · [Original study](https://arxiv.org/abs/1609.03020)

## Reproduction

From the development repository in PowerShell, choose a new output file outside all Git checkouts:

```powershell
& ../.venv/Scripts/python.exe -B scripts/prepare_dataset.py ../SRDC-RansomeWare/project/SRDC/after_feature_internal_semantic_process_data.csv ../srdc-phase7b-private-v1.json
```

Manifest v1 pins seed 42 and the source bytes. It stores one-based CSV data-record indices and feature-group fingerprints, with no copied feature text. Keep the manifest private. The tool creates a new file and refuses to overwrite an existing one. It preserves the input bytes and the API, drop, registry, files, file extensions, directories, strings contract. It trims outer whitespace for identity, retains the first record in each same-family group, and excludes every record in groups with conflicting family labels. Conflicts within the positive binary class are also excluded for consistent handling across protocols. The processed rows have no reliable sample identifiers or independent adjudication metadata. Blank strings are legacy unknown coverage. All-blank tuples would be excluded as unusable.

- Source SHA-256 is `5fa1cdd0efa58f529598b07b2aa58e083e1afc080a1fdf6cdc7ff6417c668ae0`.
- Private manifest SHA-256 is `5690880f128bfc9a882f2f7e3d92e2adddafb76a915e13d5e936be6aa259fd6f`.
- Source had 1,524 rows (942 goodware, 582 ransomware) across 1,414 distinct tuples. Excluded 32 rows in 10 conflicting groups and removed 88 same-label duplicate rows. Retained 1,404 (928 goodware, 476 ransomware).
- Family counts in ID order 0–11 were 942, 50, 107, 46, 25, 64, 97, 59, 4, 90, 6, 34 before and 928, 33, 98, 35, 20, 57, 93, 46, 4, 56, 6, 28 after.

| Protocol | Train goodware / ransomware | Validation goodware / ransomware | Test goodware / ransomware |
| --- | ---: | ---: | ---: |
| Binary | 650 / 334 | 139 / 71 | 139 / 71 |
| Held-out-family binary | 650 / 306 | 139 / 76 | 139 / 94 |

The primary binary split allocates approximately 70/15/15 per binary class. The held-out-family protocol reserves families 8–11 for test and splits seen ransomware approximately 80/20 between train and validation. Both arms use the same manifest within each protocol. Exact feature group overlap is zero in both. Held-out test ransomware support is 4, 56, 6 and 28 for families 8–11. This differs from the published experiment.

The near-duplicate audit flags rows differing in one slot with at least three shared nonblank slots. It found 351 candidate pairs among retained inputs, including 166 cross-partition pairs in the primary split and 131 in the held-out-family split. The heuristic neither establishes common lineage nor handles partial text similarity. Review those risks before a scored comparison, then group confirmed related inputs or apply a prespecified exclusion and freeze a new manifest if necessary. Source sample IDs would support a stronger check. Current manifests establish exact-input and held-out-family separation only.
