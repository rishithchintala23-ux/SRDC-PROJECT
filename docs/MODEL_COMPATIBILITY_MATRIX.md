# SRDC checkpoint compatibility matrix

## Local byte inventory

Paths are relative to `D:\SRDC-Workspace\models`. The files were hashed without deserialization. Folder names are supplied labels and establish neither chronology nor model quality.

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `new/srdc_family_BEST.pth` | 514,331,407 | `f4c361c21289fe677dc944d6393356d5def03370a09e5e618383bdc7b4e08ec4` |
| `new/srdc_zero_day_BEST.pth` | 500,569,159 | `2d036f9cc5cc149a6b9a7f70e1057f8ef362da3308488d456d1924beb41aa695` |
| `old/srdc_family_BEST.pth` | 497,851,811 | `940521dab99919b21f79b465b679c5d2f022cc789f0115c3d38f5e247d5f8942` |
| `old/srdc_zero_day_BEST.pth` | 497,821,403 | `dbdabd6f5247c1c86154277587fd66dfcadfcea8044a9fb062110096ecf00450` |

All four digests differ. Each old/new pair shares its basename with the same reference source save targets, so the binary pair is associated with the candidate two-class path and the family pair with the candidate twelve-class path. Exact architecture, training revision, tokenizer files, feature order and metrics for each actual artifact require producer records and an approved check. A size difference alone cannot explain which tensors or metadata changed.

## Source candidates

| Source-referenced candidate | Expected keys and dimensions | Source match and remaining evidence |
| --- | --- | --- |
| `task2_fixed_best.pt` | `network.0.weight [1024, 5376]`, `network.4.weight [512, 1024]`, `network.8.weight [2, 512]`, associated biases and two BatchNorms | `scripts/fix_task2.py` saves it and `scripts/final_detector.py` loads it with the local adapted GPT-2 encoder. Need checkpoint hash, exact encoder and encoding manifest used by `all_encoded.pt`. |
| `task1_paper_v2_best.pt` | `network.{0,4,8,12,15}.weight` with widths 5376 → 2048 → 1024 → 512 → 256 → 12, associated biases and four BatchNorms | `scripts/final_detector.py` and `scripts/final_comparison_report.py` load it alongside the upstream RDC-GPT encoder. Need checkpoint hash, actual training encoder and family normalization mean/std with split provenance. |
| Both `srdc_zero_day_BEST.pth` files | Candidate `gpt2model.*` plus `fc1.weight [2, 344064]` and `fc1.bias [2]` | Reference `project/SRDC/srdc_maxpooling_training.py` saves this basename for the binary task, and `srdc_shield_backend.py` expects it. `project/SRDC/kaggle_training_notebook.py` invokes the trainer for the binary split. Verify the run manifest separately for each digest. |
| Both `srdc_family_BEST.pth` files | Candidate `gpt2model.*` plus `fc1.weight [12, 344064]` and `fc1.bias [12]` | The same reference trainer saves this basename for the family task, the Kaggle wrapper invokes it, and Shield loads it. Verify the run and numeric label manifest separately for each digest. |
| Official LSTM baseline | `gpt2model.*`, `lstm.weight_ih_l0 [4H, 768]`, `lstm.weight_hh_l0 [4H, H]`, two LSTM biases, `fc1.weight [classes, 7H]`. Binary sets `H=128`, family `H=1024`. | Both official launchers import LSTM. The public code does not link an exact checkpoint to the paper's result. [Official repository](https://github.com/iDC-NEU/SRDC) |
| Official alternative poolers | `gpt2model.*` plus `fc1.weight [classes, 7 × 1024 × C]`. Max and average pooling have no learned parameters. | Candidate matches can overlap. Hidden-axis pooling with `C=48` also produces 344,064 features, the same width as reference time-axis pooling with 64 positions and width 768. Source provenance or golden logits must resolve axis and pooling kind. |

The reference and official GPT-2 variants expect token and position embeddings named `gpt2model.wte.weight [50257, 768]` and `gpt2model.wpe.weight [1024, 768]` for the small GPT-2 configuration. The validator uses these plus head signatures to report candidates. It does not establish exact GPT-2 backbone compatibility from partial keys. For a release, compare all keys and dtypes against a pinned architecture, strictly load it and compare logits on golden fixtures.

## Checkpoint-specific input contracts

| Source path | Feature slots, in order | Tokenization, masks and encoding |
| --- | --- | --- |
| Official loaders and reference max-pool trainer | API, drop, registry, files, file extensions, directories, strings | GPT-2 vocabulary and merges, right EOS padding, 1,024 tokens per slot. Both IDs and attention mask are `[B, 7, 1024]`. Official LSTM reads the final padded position. Reference max pool operates across token positions. Neither compressor applies an additional padding mask. |
| Reference Shield inference | Same seven slots as the reference trainer | GPT-2, EOS pad token, fixed 1,024 tokens and attention masks. It supplies static proxies derived from PE content. Those proxies do not establish observed behavior. |
| Development final detector | API, files, file extensions, registry, directories, drop, strings | GPT-2 tokenizer and EOS pad token. It tokenizes each slot individually with a 1,024-token cap, passes the tokenizer's attention mask to GPT-2, and concatenates seven final-token vectors. It subtracts the training mean and divides by training std for the family head. The detector's raw adapter routes five slots and substitutes `no activity` into otherwise empty slots. Its order is verified for this source path. Checkpoint-specific training order still needs its encoding manifest. |

Binary labels are 0 Goodware and 1 Ransomware. The source family mapping for IDs 0–11 is Goodware, Citroni, CryptLocker, CryptoWall, KOLLAH, Kovter, Locker, MATSNU, PGPCODER, Reveton, TeslaCrypt and Trojan-Ransom. Bind explicit label IDs to every artifact. Use the provided aliases only for display.

Section 3.2 of the paper mentions 11 feature types. Figure 2(b), Table 9, both official loaders and the released heads support seven feature streams. No inspected source maps eleven feature types onto seven streams. Eleven ransomware families describe the label space. They provide no basis for adding feature slots. See the [Phase 1 source analysis](RESEARCH_ANALYSIS.md#seven-inputs-confirmed-in-source).

For validation, mark an observed empty category with an empty string and unobserved evidence with a missing key or `None`. The latter must yield **insufficient behavioral evidence** before tokenization. An all-zero token mask or a synthetic inactivity phrase does not prove the collector observed a category. Translate observed empties to the model's training representation only after verifying that representation for the checkpoint.

The [inference foundation](INFERENCE_FOUNDATION.md) implements both order adapters and synthetic classification. Bind a real artifact to one adapter and its label map with a reviewed [provenance manifest](model-provenance.template.json) after independent source confirmation and approved inspection.
