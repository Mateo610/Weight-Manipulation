---
license: apache-2.0
license_link: https://ai.google.dev/gemma/docs/gemma_4_license
base_model: Wasabipapi223/Rebound-gemma-4-E4B
base_model_relation: quantized
pipeline_tag: text-generation
tags: [gguf, llama.cpp, tool-use, function-calling]
---

# Rebound (Gemma 4 E4B), GGUF

Smaller files of [Rebound](https://huggingface.co/Wasabipapi223/Rebound-gemma-4-E4B), a small model that tries again when a tool call fails, instead of
giving up. It is Gemma 4 E4B with two weight matrices edited and no training.

[BFCL v4 multi-turn](https://github.com/ShishirPatil/gorilla), 800 long tool-use tasks, thinking off, in llama.cpp:

| File | Size | Original at the same size | This model |
| --- | ---: | ---: | ---: |
| Q8_0 | 8.0 GB | 15.4% | **26.9%** |
| Q6_K | 6.2 GB | 15.9% | **27.3%** |

- Turn thinking off, and use Gemma's own tool format. That is what the edits were made for.
- Text only. The image and audio parts are not included.
- 4-bit is not offered: it scores 22.8% (original 14.6%), which keeps too little of the gain.
- Limits and all other results are on the [main page](https://huggingface.co/Wasabipapi223/Rebound-gemma-4-E4B).

Made with llama.cpp. Changed from the original: `mlp.down_proj.weight` in layers 23 and 29, then made smaller. Apache 2.0, the same licence as
Gemma 4. Not affiliated with or endorsed by Google. Gemma is a trademark of Google LLC.
