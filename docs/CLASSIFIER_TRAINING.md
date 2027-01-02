# Phase 7D frozen encoder and linear classifiers

The synthetic pilot verifies the pinned local RDC-GPT and GPT-2 tokenizer hashes before loading. It uses standard GPT-2 classes, Safetensors, CPU inference mode, frozen parameters, and a Python socket audit hook with offline library settings. A Windows Job Object caps committed memory at 4 GiB and the supervisor stops the worker after 240 seconds. The ten independently authored reports describe ordinary local activities. No historical samples enter the encoder or either trainer.

The final-build run on four CPU threads verified assets in 0.68 s, loaded the model in 9.87 s and extracted ten finite 344,064-element vectors in 127.86 s (12.79 s/report). Peak worker resident memory was 1,036,165,120 bytes (0.97 GiB). The SQLite cache used 15,175,680 bytes, including the reusable empty-stream row. A linear extrapolation to 1,404 reports is about 4 h 59 min, excluding model loading. This is a planning estimate from synthetic inputs, with no full historical run.

The baseline is the original reference linear head, 344,064 → 2 (688,130 trainable parameters). The enhanced arm is 344,071 → 2 (688,144 parameters). The arms share initial weights and bias, with the enhanced arm's seven new weights per class initially zero. They use the same train, validation and test indices, Adam and cross-entropy, deterministic mini-batches, and an identical maximum epoch budget and validation-loss early-stopping policy. Enhanced training samples zero to three streams uniformly and masks them with zero blocks and availability bits. The baseline substitutes separately encoded empty text for withheld test slots. An explicitly observed empty slot stays available. A report with no usable evidence abstains.

Each head exports its best validation-selected weights as an atomic Safetensors artifact tagged with its arm and cache identity. Synthetic training is small enough to restart deterministically after an interruption; optimizer state is not saved. Evaluation uses all 64 matched withholding patterns and computes accuracy, precision, recall, F1, balanced accuracy and false-positive rate, with undefined rates represented as null. The fixture labels alternate arbitrarily and serve only as engineering targets.

Both heads trained on the real encoder's synthetic features under the six-epoch cap. Early stopping ended the baseline after three epochs and the enhanced arm after five. Gradients and losses stayed finite, parameters updated, Safetensors reload matched the selected weights, and all 64 paired test patterns returned valid metric records. These checks provide no detection accuracy estimate.

Run from the repository root using a new private cache path. The trainers and evaluator are restricted to the authored synthetic pilot cache. Outputs stay outside Git.

```powershell
$py = '../.venv/Scripts/python.exe'
$pins = '../models/backbones/rdc-gpt-pins.json'
$cache = '../srdc-phase7d-synthetic-final.sqlite3'
& $py -B -m scripts.run_synthetic_pilot ../models/backbones/rdc-gpt $pins $cache
& $py -B -m scripts.train_baseline $cache $pins ../srdc-phase7d-baseline.safetensors
& $py -B -m scripts.train_enhanced $cache $pins ../srdc-phase7d-enhanced.safetensors
& $py -B -m scripts.evaluate_models $cache $pins ../srdc-phase7d-baseline.safetensors ../srdc-phase7d-enhanced.safetensors
```

## Historical preparation and permission

Manifest v2 uses connected components after exact duplicate cleaning. An edge requires equality in six streams, at least three shared nonblank streams, and case-folded whitespace-token Jaccard similarity of at least 0.90 in the differing stream. This rule conservatively groups similarly represented inputs. It cannot establish common source identity. The local audit found 234 edges across the 1,404 cleaned rows, creating 1,355 components. There is zero exact or component overlap across partitions in either protocol. Held-out evaluation quarantines two rows in a component spanning seen and held-out ransomware families.

| Protocol | Train goodware / ransomware | Validation goodware / ransomware | Test goodware / ransomware |
| --- | ---: | ---: | ---: |
| Primary binary | 650 / 333 | 139 / 72 | 139 / 71 |
| Held-out-family binary | 650 / 305 | 139 / 76 | 139 / 93 |

Generate the private manifest with `python -B -m scripts.group_similarity_splits SOURCE OUTPUT`. The local v2 SHA-256 is `7a87c6b01fe11720b2fc7260842f56742cb5ceab54ca2845bce68b69f08843a8`. Original exact-match exclusions and blank-coverage treatment remain documented in [Dataset preparation](DATASET_PREPARATION.md).

The [team audit](FEATURE_EXTRACTION.md) and the public RISS dataset and source pages document attribution but do not establish permission for the processed derivative. The shortest route is to check for existing written terms with the teammate who obtained the data, then ask the originating group for its terms and have the teammate document the transformation lineage. Imperial College lists paper coauthor and RISS lead Prof. Emil Lupu at `e.c.lupu@imperial.ac.uk`. [RISS dataset page](https://rissgroup.org/ransomware-dataset/) · [Imperial staff directory](https://www.imperial.ac.uk/security-institute/about-us/institute-staff/)

**Draft subject** — Research-use permission for the 2016 ransomware behavioral benchmark

> Dear Prof. Lupu,
>
> We are conducting a noncommercial study of missing behavioral features in the SRDC research pipeline. May we use the 2016 RISS behavioral indicator dataset and a local semantic-text derivative for training and evaluation? We plan to cite the original paper and publish only aggregate results. If there are applicable terms or another rights holder we should contact, could you point us to them?
>
> Thank you,
>
> SRDC project team
