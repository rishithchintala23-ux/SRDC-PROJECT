# Phase 7C frozen GPT-2 feature extraction

## Dataset gate

RISS releases the 2016 behavioral benchmark and requests citation of Sgandurra, Muñoz-González, Mohsen and Lupu, *Automated Dynamic Analysis of Ransomware: Benefits, Limitations and Use for Detection* (2016). The reviewed public pages do not state explicit terms for research use of this processed derivative or redistribution. The local CSV lacks a raw-data checksum and sample lineage. Obtain documented permission and provenance before extracting dataset features. [RISS dataset page](https://rissgroup.org/ransomware-dataset/) · [Source repository](https://github.com/rissgrouphub/ransomwaredataset2016)

The Phase 7B manifest remains the frozen candidate, with SHA-256 `5690880f128bfc9a882f2f7e3d92e2adddafb76a915e13d5e936be6aa259fd6f`. It covers 1,404 retained samples from 1,524 inputs. Phase 7B removed 88 duplicate rows and excluded 32 rows across 10 unresolved conflict groups. Train/validation/test counts are 984/210/210 for binary and 956/215/233 for held-out-family binary. Both have zero exact overlap.

Of 351 near-duplicate candidate pairs, 335 share a family label, 16 differ by family, none crosses binary labels, and two connect seen and held-out ransomware families. In 234 pairs, the differing slot has case-folded whitespace-token Jaccard similarity of at least 0.90. Feature similarity cannot establish sample identity. No additional samples were discarded or re-assigned. Confirm lineage before grouping and freezing a final evaluation manifest. The candidate has 166 and 131 near-duplicate pairs across partitions respectively. See the [dataset preparation report](DATASET_PREPARATION.md).

## Asset contract

The reference trainer points to `zhouce/RDC-GPT`, whose model card labels it Apache-2.0. Hugging Face metadata resolves revision `e0fae3ae629c0f8a383a740de2e9258c806baca2` and `model.safetensors` (497,774,208 bytes, SHA-256 `0f06328bad894c2591404f38fc425c6d96bcef5d9e2b09d1eef3305fca338748`). That release has no tokenizer files. The reference calls the original GPT-2 tokenizer, so the allowlist includes its pinned `openai-community/gpt2` files at `607a30d783dfa663caf39e06633721c8d4cfcd7e`. The five files are `model.safetensors`, `config.json`, `vocab.json`, `merges.txt` and `tokenizer_config.json`, totaling 499,273,797 bytes. Base GPT-2 weights remain a separate fallback. [Research model card](https://huggingface.co/zhouce/RDC-GPT) · [Pinned research files](https://huggingface.co/zhouce/RDC-GPT/tree/e0fae3ae629c0f8a383a740de2e9258c806baca2) · [Pinned tokenizer files](https://huggingface.co/openai-community/gpt2/tree/607a30d783dfa663caf39e06633721c8d4cfcd7e)

The five approved files were downloaded and verified in `models/backbones/rdc-gpt` outside the checkout, with a sibling `rdc-gpt-pins.json` recording the revision and per-file sizes and SHA-256 digests. Offline checks matched the GPT-2 configuration, the token and positional embedding dimensions in the Safetensors header, and right EOS padding and attention masks using harmless text. The tensor payload was not loaded during verification. The extractor verifies every allowlisted file and loads standard GPT-2 classes from local files with Safetensors when invoked.

## Execution and restart

After the dataset and split gates are satisfied, use the final approved manifest in place of the candidate path shown:

```powershell
& ../.venv/Scripts/python.exe -B scripts/extract_gpt2_features.py `
  ../SRDC-RansomeWare/project/SRDC/after_feature_internal_semantic_process_data.csv `
  ../srdc-phase7b-private-v1.json ../models/backbones/rdc-gpt `
  ../models/backbones/rdc-gpt-pins.json ../srdc-feature-pilot.sqlite3 --limit 10 --batch-size 1
```

The extractor freezes the CPU encoder and disables gradients and KV caching. It sends tokenizer attention masks to GPT-2 and retains the reference compressor's treatment of padded positions. Stream order is API, drop, registry, files, extensions, directories, strings. Adaptive max pooling across tokens yields 64 positions, then the output returns to position-major order and flattens to 7 × 64 × 768 values.

SQLite commits each sample atomically, binds the cache to source and manifest identity, model assets, batch size and package versions, and verifies cached checksums and size on reuse. Resume with identical inputs and the same cache path. The limit is the total number of selected rows, including completed rows. The cache stores a separate empty-stream representation for the baseline. The classifier-facing helper substitutes that representation or zeros for withheld inputs and returns explicit availability bits. Use the helper before passing masked features to a classifier.

The script reports total and extraction time, new-sample count, time per newly encoded sample, peak resident memory, dimensions and cache bytes, checking pooled values for finiteness. A fresh run also reports a linear duration projection. Dense cache sizing for 1,404 examples is approximately 1.80 GiB before SQLite overhead. Reserve roughly 4 GiB free disk for assets, cache and working space. The dataset pilot has not run, so duration and memory measurements remain unavailable.
