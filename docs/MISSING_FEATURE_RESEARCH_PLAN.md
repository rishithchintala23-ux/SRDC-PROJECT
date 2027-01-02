# Missing-feature-aware SRDC research plan

Phase 7B generated private split manifests and a [paired experiment configuration](../configs/missing_feature_experiment.json). The [preparation report](DATASET_PREPARATION.md) records exact-input separation and remaining near-duplicate risk. The [readiness report](TRAINING_READINESS.md) specifies the frozen token-axis pooler and asset requirements.

## Single proposed enhancement

Keep GPT-2, its per-stream tokenization and token attention masks, the seven ordered streams, and the selected reference compressor. Train the baseline with the original feature interface, with no induced dropout. In the enhanced arm, sample zero to three stream positions without replacement during training, retaining a nonzero share of unmasked samples. Start with equal probability for each count and uniform choice of positions within a count. Apply the same policy regardless of label. Zero the corresponding compressed blocks and append seven binary availability bits immediately before the existing classifier. Only its input width changes. The mask describes stream availability, independently of token attention.

Mark a stream observed only when collection or fixture metadata supports that state. An explicitly observed empty stream carries availability 1 and its existing empty representation. A deliberately withheld stream has availability 0, and its original content cannot enter the classifier. Legacy blank cells remain unknown without coverage metadata. Log their aggregate counts and scope the first experiment to controlled withholding of supplied slots. A report with no usable evidence returns insufficient evidence before classification, with no score or detection claim. The existing report schema supplies the integration boundary. Keep the extension and companion unchanged until the offline comparison is complete.

## Paired evaluation

Use the existing historical semantic benchmark first, contingent on the [dataset audit](DATASET_AUDIT.md). Freeze a versioned, deterministic train/validation/test manifest before training. Group by sample lineage where available and at minimum by normalized seven-field tuple, excluding labels from the grouping key. Check for near duplicates and conflicting labels before splitting. Keep test ransomware families unseen during training and validation for the binary held-out-family task. Draw validation from the training side with disjoint groups. Report class support and document exclusions. Freeze all cache keys and split-dependent transformations. Fit learned preprocessing and normalization on train only.

Use matching seeds, initializer for shared weights, tokenizer, encoder policy, compressor, split, optimizer budget and validation-based selection in both arms. Keep checkpoint selection, threshold choice and masking-policy tuning off the test set. For unavailable slots, the unmodified baseline receives its native empty input representation, with no availability bits. The enhanced arm receives the zeroed compressed block and corresponding mask. Neither arm sees withheld text. If running a shared frozen encoder, cache representations only under a pinned encoder and input contract, and do not feed withheld cache entries to either arm.

| Test scenario | Predeclared masks per eligible row |
| --- | ---: |
| All seven supplied slots | 1 |
| One withheld slot | 7 |
| Two withheld slots | 21 |
| Three withheld slots | 35 |

Use identical patterns and rows for both models. On this legacy dataset, “all seven” means no experimental withholding, with coverage still unknown. Report per-count metrics and variation by individual pattern. Preserve every row's prediction pairing when computing uncertainty, for example by bootstrap resampling source groups with all their patterns together. Treat this as a controlled missingness experiment. Real-world missingness can correlate with collection failures, environment or class and requires later validation.

For binary prediction report accuracy, ransomware precision, recall and F1, goodware false-positive rate `FP/(FP+TN)`, and balanced accuracy as mean sensitivity and specificity. Include confusion counts and support. If the family experiment follows, report macro precision, recall, F1, balanced accuracy as mean family recall, and one-vs-rest FPR with class support. Track insufficient-evidence coverage separately and report any conditional metrics with denominators. The primary comparison is the paired difference in mean ransomware-class F1 across the 63 nonempty withholding patterns, giving each pattern equal weight. Report each count separately, along with complete-input performance and false positives. No accuracy or improvement has been measured.
