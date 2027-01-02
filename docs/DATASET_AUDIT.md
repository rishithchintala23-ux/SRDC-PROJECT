# Phase 7A dataset audit

## Local inventory

The reference paths below are relative to `SRDC-RansomeWare/project/SRDC` at `645e90d`. Counts come from parsing CSV and JSON as text. No binaries or serialized models were loaded.

| Asset | Rows or records | Schema and purpose |
| --- | ---: | --- |
| `after_feature_internal_semantic_process_data.csv` | 1,524 | Eight columns, family ID and seven semantic streams. 942 goodware and 582 ransomware. Candidate starting point for a new supervised split. |
| `splits/train.csv`, `splits/test.csv` | 1,219 / 305 | Nine columns, adding `is_ransomware`. Family split. |
| `splits/zero_day_train.csv`, `splits/zero_day_test.csv` | 1,390 / 268 | Nine columns. Train has 942 goodware and 448 ransomware. Test has 134 goodware and 134 ransomware. |
| `clean_splits/train.csv`, `clean_splits/test.csv` | 1,141 / 286 | Nine columns. Family split after historical deduplication. |
| `clean_splits/zero_day_train.csv`, `clean_splits/zero_day_test.csv` | 1,141 / 286 | Nine columns. Train has 744 goodware and 397 ransomware. Test has 186 goodware and 100 ransomware. Both binary split variants train on ransomware families 1–7 and test on 8–11. |
| Reference `Pretraining_Corpus/train_data.json` and development `corpus/train_data.json` | 10,255 each | Text strings for language-model adaptation. Byte-identical by SHA-256 (`f59bc9b5355305c9bbe077415448f0eaa29e6cf3b839c3e0a6553678dbee2918`). These are copies of one corpus, with no supervised labels. |

The raw `RansomwareData.csv` and `VariableNames.txt` expected by the source were absent from the inspected project, reference and research trees. The published raw benchmark has 1,524 rows and 30,970 columns (sample ID, binary label, family ID, and 30,967 indicators). Source lineage from that raw benchmark to the local semantic CSV remains unverified. The local CSV has no sample ID, origin group, observation coverage flags or official split manifest. The paper reports a separate LATAP corpus count of 10,577 entries. [AAAI paper](https://doi.org/10.1609/aaai.v39i27.35080) · [Dataset study](https://arxiv.org/abs/1609.03020)

| Family ID | Label | Semantic rows |
| ---: | --- | ---: |
| 0 | Goodware | 942 |
| 1 | Citroni | 50 |
| 2 | CryptLocker | 107 |
| 3 | CryptoWall | 46 |
| 4 | KOLLAH | 25 |
| 5 | Kovter | 64 |
| 6 | Locker | 97 |
| 7 | MATSNU | 59 |
| 8 | PGPCODER | 4 |
| 9 | Reveton | 90 |
| 10 | TeslaCrypt | 6 |
| 11 | Trojan-Ransom | 34 |

Binary mapping is 0 for goodware and 1 for family IDs 1–11. Preserve numeric IDs even where source display spellings differ.

## Coverage and leakage

Exact seven-field tuple comparison after trimming surrounding whitespace, excluding labels, yielded 1,414 unique tuples and 10 tuples with multiple family labels. Investigate conflicts by source identity and report exclusions before freezing partitions. Feature tuple identity is a minimum grouping rule. Without sample identifiers, lineage and near-duplicate checks remain limited.

| Supplied pair | Shared feature tuples | Test rows with a matching train tuple |
| --- | ---: | ---: |
| `splits` family | 19 | 30 |
| `splits` held-out-family binary | 140 | 141 |
| `clean_splits` family | 3 | 3 |
| `clean_splits` held-out-family binary | 7 | 7 |

The semantic CSV has 0, 636, 14, 365, 382, 560 and 104 blank values in official stream order. No row is blank across all seven. These blanks carry no coverage annotation. Keep them as legacy unknown-coverage inputs unless independent metadata establishes observed inactivity or missing evidence. Synthetic withholding creates a known intervention separate from those blanks.

Before a baseline run, verify local-use rights and provenance, obtain sample/run IDs and published split assignments if available, resolve conflicting groups, then freeze leakage-audited partitions. Keep the dataset, example contents and private split manifests outside Git.
