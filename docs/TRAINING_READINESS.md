# GPT-2 training readiness

Phase 7D exercised the real frozen encoder and both classifiers on independently authored synthetic inputs. See [classifier training](CLASSIFIER_TRAINING.md) for measurements, the similarity-grouped manifest and the remaining historical dataset permission gate.

## Backbone and tokenizer

The four downstream `.pth` files are outside the feature extraction workflow. The local LATAP text corpus supplies neither adapted weights nor the exact LATAP training recipe. Phase 7C verified release metadata and implemented the [offline feature extractor](FEATURE_EXTRACTION.md), which records the acquisition status and dataset-use gates.

| Candidate | Revision, format and acquisition status |
| --- | --- |
| Research backbone `zhouce/RDC-GPT` | Preferred model at revision `e0fae3ae629c0f8a383a740de2e9258c806baca2`. The release lists a 497,774,208-byte FP32 Safetensors file and identifies the license as Apache-2.0. [Research model card](https://huggingface.co/zhouce/RDC-GPT) |
| Base `openai-community/gpt2` | Verified revision `607a30d783dfa663caf39e06633721c8d4cfcd7e`, `model.safetensors` (548,105,171 bytes), plus configuration and tokenizer assets. MIT per model listing. Use only as an explicitly labeled base-GPT-2 sensitivity or fallback experiment. It has no LATAP adaptation. [Publisher metadata](https://huggingface.co/api/models/openai-community/gpt2) |

The reference initializes `GPT2Tokenizer` from base GPT-2. The required offline bundle combines the pinned reference `vocab.json`, `merges.txt` and `tokenizer_config.json` with the research model configuration and Safetensors. Verify vocabulary size 50,257, EOS padding on the right, 1,024-token cap, and token IDs and masks on offline fixtures.

## Sizing and caching

Retain the reference token-axis adaptive max pool to 64 positions per stream. GPT-2 emits `[B,L,768]` per stream. The reference transposes to `[B,768,L]` before pooling, producing 49,152 values per stream and 344,064 per sample. Preserve flatten order and original encoder attention behavior. The enhanced head adds seven bits, for 344,071 inputs.

The FP32 dense cache is about **1.80 GiB** for 1,404 samples, plus metadata and one reusable empty-stream vector. Backbone bytes are roughly 0.5 GB, with additional inference buffers and runtime overhead. Reserve at least 4 GiB disk workspace for cache, model and temporary output as an initial estimate. Keep one sample/stream in flight, disable gradients and autoregressive KV caching, and stream head batches from a disk-backed cache. Avoid keeping token hidden states for the full dataset. CPU time and peak RAM are unmeasured. A small approved extraction pilot should measure both before committing to a full run on the 16 GB laptop. The CPU-only runtime will use no GPU acceleration.

Cache fixed per-stream representations under a fingerprint covering the source bytes, split and record identity, encoder revision and weight digest, tokenizer hashes and settings, feature order, compressor, dtype and software versions. Fit any data-dependent transform using train only. Use a private cache outside Git. For withheld baseline slots read a separately encoded empty stream. For withheld enhanced slots use zeros and availability 0 without copying the original vector into the classifier input. The controlled experiment treats retained historical blanks as supplied slots for simulating withholding, with their real acquisition coverage still unknown. Real availability bits require explicit collection evidence.

The [paired configuration](../configs/missing_feature_experiment.json) pins model revisions, structural choices and seeds. Before training, resolve dataset permission and near-duplicate disposition, complete local asset verification, benchmark the 10-sample extraction pilot, and freeze shared optimizer, learning rate, batch size, training budget and validation-based checkpoint selection. Baseline training has not begun.
