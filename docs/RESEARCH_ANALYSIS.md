# SRDC research analysis

## Sources and scope

Ce Zhou, Yilun Liu, Weibin Meng, Shimin Tao, Weinan Tian, Feiyu Yao, Xiaochun Li, Tao Han, Boxing Chen, and Hao Yang, “SRDC: Semantics-based Ransomware Detection and Classification with LLM-assisted Pre-training,” AAAI 2025, 39(27), pp. 28566–28574. This review covers all nine pages of the local PDF, SHA-256 `c232e732890c1c1882df1b185a927f80e6c06f8816dbe186a43db1c14fe1dd81`. [Paper and DOI](https://doi.org/10.1609/aaai.v39i27.35080)

The supplied GitHub URL redirects to `iDC-NEU/SRDC`. The review covers its public `main` preprocessor, both datasets and training entry points, and the released compressor implementations. Local baselines are reference commit `645e90d336afcd83bb412d03e91ed4ef54444651` and development commit `e16e39b46614bb7845dea0ffa74844e10593de17`. Results below come from the paper, source inspection or existing reports. No checkpoints were loaded and no executables were run. [Official repository](https://github.com/iDC-NEU/SRDC)

## LATAP and GPT-2

LATAP is continued language-model pre-training on domain text before supervised task fine-tuning. The authors combine API documentation, registry descriptions and ransomware reports. The repository attributes augmentation to GPT-3.5 Turbo with custom prompts. Table 1 lists 2,133 API entries, 8,385 registry entries and 59 ransomware introductions, totaling 10,577. The official README breaks this into 1,294 manually collected and 9,283 generated items. The paper reports four experts reviewed the generated material and found 1.8% irrelevant or incorrect. It states that benchmark ransomware sample features were excluded from LATAP. Corpus counts describe the sources and do not identify the exact training revision, split or checkpoint used in every experiment. [Official corpus description](https://github.com/iDC-NEU/SRDC#latap-training-data-generation)

The backbone is the small causal, decoder-only GPT-2, with 12 blocks, width 768, 124M parameters as reported and a 1,024-token context. The adapted backbone provides final-layer hidden states per token to supervised heads. The public `zhouce/RDC-GPT` model is the adapted language model. The downstream heads, preprocessing, and any supervised encoder updates still need their own provenance. GPT-3.5 Turbo was used in corpus preparation. Inference uses the local GPT-2 backbone and task head. [Released model](https://huggingface.co/zhouce/RDC-GPT)

`SRDC-PROJECT/corpus/train_data.json` contains 10,255 records. `scripts/step5_build_corpus.py` extracts text from those existing records. The README describes three epochs of local adaptation. The count and training description cannot establish the exact upstream corpus lineage, recipe, or equivalence to the released checkpoint.

## Dataset and semantic preprocessing

Sgandurra et al. supplied runtime-derived binary indicators from 30-second sandbox observations. There are 1,524 samples, comprising 582 ransomware and 942 goodware. The CSV is headerless. Its first three values are sample ID, binary label and family ID, followed by 30,967 binary indicator columns. `VariableNames.txt` maps index to indicator name. Binary class 0 is goodware and IDs 1–11 become class 1. Family classification keeps the individual IDs, in order from 0 through 11: Goodware, Citroni (also spelled Critroni upstream), CryptLocker, CryptoWall, KOLLAH, Kovter, Locker, MATSNU, PGPCODER, Reveton, TeslaCrypt and Trojan-Ransom. Treat aliases as presentation names and preserve numeric IDs with the checkpoint. [Original dataset study](https://arxiv.org/abs/1609.03020) · [Official family dataset](https://github.com/iDC-NEU/SRDC/blob/main/Ransomware_Family_Classification/Dataset.py)

The preprocessor renders active indicators in column order using fixed index bands. It strips Windows API naming suffixes, splits CamelCase, and turns registry, file and directory actions into phrases. It concatenates observations within each group. This order represents the indicator vocabulary, so the text does not retain execution order, timing or repetition counts. It uses a one-based lookup key with a zero-based membership guard in the row loop. Verify index translation against the dictionary and fixtures before porting it. The local development preprocessor groups by name prefix and uses its own separators and normalization. [Official semantic preprocessor](https://github.com/iDC-NEU/SRDC/blob/main/Feature_Internal_Semantic_Processing/Internal_Semantic_Processing.py)

## Seven inputs confirmed in source

Section 3.2 mentions 11 feature types fed separately, then describes seven compressed vectors. Figure 2(b) depicts seven groups and Table 9’s concatenation ablation explicitly refers to seven. The published source implements the following **ordered seven-stream contract**. There is no separate 11-stream loader, head or documented 11-to-seven mapping in the inspected implementation. The 11 ransomware families are labels and do not explain the feature-type count. The intended meaning of the paper’s 11-type statement remains unresolved.

| Slot | Official CSV column | Input semantics |
| --- | --- | --- |
| 0 | `apiFeatures` | Windows API indicators |
| 1 | `dropFeatures` | Dropped-file extension indicators |
| 2 | `regFeatures` | Registry operations |
| 3 | `filesFeatures` | File operations |
| 4 | `filesEXTFeatures` | File-extension operations |
| 5 | `dirFeatures` | Directory operations |
| 6 | `strFeatures` | String indicators |

Both official loaders select exactly this order and tokenise each stream with the GPT-2 tokenizer, right padding with EOS and truncating to 1,024 tokens. Batched token IDs and attention masks each have shape `[B, 7, 1024]`. Each group is sent through the same GPT-2 instance; each last hidden state has shape `[B, 1024, 768]`. The attention mask reaches GPT-2. The compressors do not separately remove padded positions, so changing the padding policy changes the computation. [Binary dataset](https://github.com/iDC-NEU/SRDC/blob/main/ZeroDay_Ransomware_Detection/Dataset.py) · [Family dataset](https://github.com/iDC-NEU/SRDC/blob/main/Ransomware_Family_Classification/Dataset.py)

| Path | Compression and actual classifier input |
| --- | --- |
| Official training entry points | Both import the LSTM variant. It reads each group’s 768-wide token sequence, takes the LSTM output at the final padded sequence position, and concatenates seven vectors. Binary sets LSTM width 128 and uses a 896-to-2 linear head. Family sets width 1,024 and uses a 7,168-to-12 linear head. |
| Official max/average alternatives | Adaptive 1-D pooling is applied directly to `[B, L, 768]`, so it changes the last, hidden dimension to `C`. The concatenated classifier input is `7 × 1024 × C`. The head emits logits rather than already calibrated probabilities. |
| Reference `SRDC-RansomeWare` | The Shield backend and local max-pool trainer transpose to `[B, 768, L]`, pool across sequence positions to 64, and flatten seven groups to 344,064 values for a 2- or 12-class linear head. The backend uses the official group order but generates proxy text from static inspection. |
| Development `SRDC-PROJECT` | `scripts/final_detector.py` takes the final GPT-2 token representation from each stream, concatenates `[B, 7, 768]` to `[B, 5376]`, and applies local MLP heads. Its order is API, files, file extensions, registry, directory, drop, strings. Its runtime adapter only routes five groups, leaving file extensions and strings as `no activity`. |

Official entry points and models are source evidence for these contracts. The code does not identify the winning Table 6 or Table 8 checkpoint. The family launcher uses a hard-coded local GPT-2 path and four-fold stratification; the binary launcher expects external train/test CSVs and a model path named `RDC-GPT`. [Binary launcher](https://github.com/iDC-NEU/SRDC/blob/main/ZeroDay_Ransomware_Detection/ransomware_0_day_detection.py) · [Family launcher](https://github.com/iDC-NEU/SRDC/blob/main/Ransomware_Family_Classification/ransomware_family_classifier.py) · [LSTM](https://github.com/iDC-NEU/SRDC/blob/main/ZeroDay_Ransomware_Detection/LSTM/Model.py) · [Max pooling](https://github.com/iDC-NEU/SRDC/blob/main/ZeroDay_Ransomware_Detection/Maxpooling/Model.py) · [Average pooling](https://github.com/iDC-NEU/SRDC/blob/main/ZeroDay_Ransomware_Detection/Avgpooling/Model.py)

## Published results and comparability

| Paper evidence | Reported result |
| --- | --- |
| Table 4, language-model perplexity | Average 5.0082 → 4.0765 after LATAP, about an 18.6% decrease. PGPCODER 8.3423 → 5.2901, about 36.6% lower from the printed values. The prose’s 58% should not be read as a reduction relative to the GPT-2 baseline. |
| Table 5, matched LATAP comparison | GPT-2 accuracy/recall/F1 0.955/0.940/0.955. SRDC-GPT 0.955/0.970/0.956. |
| Table 6, family classification | SRDC 54.83% balanced accuracy (mean class recall), BERT 50.25%, VarLenPSO 48.89%. The headline 12.15% is relative to VarLenPSO. The gap to the highest listed comparator is 4.58 percentage points. |
| Tables 7–8, held-out families | Train on families 1–7 with 448 ransomware and 808 goodware. Test on families 8–11 with 134 ransomware and 134 goodware. SRDC accuracy/recall/F1 0.96/0.97/0.96, against 0.93/0.95/0.92 for DCAE-ZSLHVE. |
| Figure 3, few-family training | Two seen families produce about 0.913 F1 against nine unseen families. Use the plotted metric when reporting this result. The official README separately lists 0.886 accuracy for its two-seen-classes result. |
| Table 9, ablations | Full family balanced accuracy is 0.548 and binary F1 is 0.956. Removing semantic preprocessing, compression, or separate streams reduces family balanced accuracy to 0.529, 0.528, or 0.439 and binary F1 to 0.908, 0.922, or 0.896, respectively. |

The zero-day experiment tests family holdout on one historical corpus. It does not establish performance on future threats, contemporary benign downloads, or pre-execution signals. Four PGPCODER and six TeslaCrypt examples make per-family estimates unstable. The balanced binary test prevalence differs from live downloads. Missing activity during the observation window, per-stream truncation and dataset-specific tooling can all affect transfer. The official README reports roughly 84–87 ms per supplied example in its comparison. Collection, parsing, startup and user-visible delay require separate measurement. [Official supplementary results](https://github.com/iDC-NEU/SRDC#more-recent-models)

The development README’s 98.36% accuracy and 43.90% family balanced accuracy are local reported results. `scripts/fix_task2.py` makes an 80/20 row split stratified by binary label, with no family holdout. The reference `project/SRDC/fix_splits.py` uses the paper’s ransomware family IDs but a random 80/20 goodware split, which differs from the paper’s counts. Neither result can be substituted for the publication. Epoch selection from repeated test-set reports must also be audited before asserting test independence. Checkpoint compatibility and deployment validation are specified in the [production gap analysis](RESEARCH_TO_PRODUCTION_GAP.md).
