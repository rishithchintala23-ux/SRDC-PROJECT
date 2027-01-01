# Bounded checkpoint validation

## What the source establishes

The [compatibility matrix](MODEL_COMPATIBILITY_MATRIX.md) records the checkpoint inventory, save sites, feature orders, and class IDs. The two `srdc_*_BEST.pth` basenames occur in the reference max-pool training path. The same name can be reused for different training runs. The team's ownership and Google Drive transfer history establish the reported origin of the files. Each artifact still needs a digest tied to its training run.

| Source path | Model contract |
| --- | --- |
| Reference `srdc_maxpooling_training.py` | RDC-GPT small, hidden width 768. Transpose the hidden states before adaptive max pooling across token positions. Concatenate 64 positions per stream across seven streams into 344,064 features. The zero-day head has two outputs and the family head has twelve. |
| Official LSTM launchers | GPT-2 small, one LSTM layer with input width 768 and hidden widths 128 (binary) and 1,024 (family). Concatenate the final LSTM output from each stream and apply the linear classifier. |
| Official pooler alternatives | Pool the final hidden dimension. A hidden-axis configuration can produce the same flatten width as the reference token-axis configuration. Weight shapes alone cannot distinguish those implementations or max from average pooling. |
| Development `scripts/final_detector.py` and head trainers | Concatenate seven 768-wide final-token vectors. Binary head widths are 5,376 → 1,024 → 512 → 2. Family head widths are 5,376 → 2,048 → 1,024 → 512 → 256 → 12, with normalization statistics required by the detector. |

The official and reference paths use API, drop, registry, file, extension, directory, and string streams, GPT-2 tokenization, right EOS padding to 1,024 positions, and attention masks. The development path uses API, file, extension, registry, directory, drop, and string streams. The released loaders establish seven streams. The paper's eleven feature types have no verified mapping to those seven slots. Missing behavioral evidence must stay distinguishable from a stream observed to be inactive.

For each new checkpoint, obtain the exact training revision and invocation, full backbone config and tokenizer files with hashes, input serialization and masks, pooling kind and axis, classifier labels by numeric ID, normalization statistics if used, and benign fixture inputs with expected logits. Ask for an artifact SHA-256 independently from the copy under inspection. The code narrows the architecture candidates. It cannot recover these run-specific facts by itself.

## Worker and next validation gate

`scripts/bounded_checkpoint_worker.py` gates the trusted Python process on stdin until the supervisor assigns it to a Windows Job Object. The job limits committed memory, allows one process and kills the process on job close. The supervisor terminates overlong work and caps stdout. The selected environment supplies the existing packages. The validator uses CPU-only, restricted weights-only loading and checks archive, tensor, and output budgets. The SHA-256 pin, load approval and isolation attestation are required inputs. Job Objects, Python audit hooks and offline library flags provide resource controls and defense in depth. Use a separately approved offline Windows VM with a standard user, read-only input copies, no host shares or credentials, and a disposable snapshot for real artifacts.

Rehearse the worker with synthetic fixtures in that VM, then inspect one digest-pinned checkpoint at a time. A candidate signature is the start of verification. Compare the entire state dictionary against a pinned constructor, strictly load it in isolation, and compare logits against the producer's benign fixtures before considering any real inference path. Only then evaluate safetensors conversion with tensor parity and golden-logit parity. The companion's actual model remains unavailable.

## Learning guide

A state dictionary maps names to tensors. A PyTorch checkpoint can also contain training metadata or optimizer state. The architecture defines the operations, tensor shapes and execution order. The learned weights give those operations their trained behavior. GPT-2 contextualizes token sequences within streams. The LSTM or pooler compresses each sequence, and the classification head maps the concatenated representation to logits. Inference preprocesses the report, applies the pinned architecture in evaluation mode, and interprets logits using the numeric label map.

Start with `run_bounded` in `scripts/bounded_checkpoint_worker.py`, `inspect_checkpoint` and `head_shapes` in `scripts/validate_checkpoints.py`, and the reference and development feature adapters described in [Inference foundation](INFERENCE_FOUNDATION.md).

1. **Why can two checkpoints with the same head dimensions need different code?** Pooling axis, activation, padding and feature order can change the function while preserving every tensor shape.
2. **Why does stream order matter?** Concatenation assigns each stream to specific classifier columns. Reordering streams supplies different inputs to those learned weights.
3. **What does an attention mask do?** It marks valid token positions for the encoder. A later pooler or LSTM still needs its own padding treatment if padded positions must be excluded there.
4. **What does weights-only loading protect?** It restricts the objects PyTorch can reconstruct. File budgets, kernel process limits and an offline environment still matter for malformed or resource-intensive inputs.
5. **What does a deterministic synthetic smoke test establish?** It exercises the loading and inference path with repeatable inputs. Accuracy needs independent labeled data and the exact trained model contract.
