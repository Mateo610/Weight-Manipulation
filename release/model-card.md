---
license: apache-2.0
license_link: https://ai.google.dev/gemma/docs/gemma_4_license
base_model: google/gemma-4-E4B-it
base_model_relation: finetune
library_name: transformers
pipeline_tag: image-text-to-text
tags: [tool-use, function-calling, agents, model-editing, no-training]
---

# TryAgain (Gemma 4 E4B)

A small model that tries again when a tool call fails, instead of giving up. It is Gemma 4 E4B with **two weight matrices edited and no
training**: no gradients, no fine-tuning, under 1% of the numbers in the model.

| Thinking off | Original | This model |
| --- | ---: | ---: |
| [BFCL v4 multi-turn](https://github.com/ShishirPatil/gorilla), 800 long tool-use tasks | 16.0% | **29.1%** |
| The same, with normal sampling settings (average of two runs) | 12.6% | **25.3%** |
| [Retry, Repeat or Quit](https://github.com/farhab9738/Retry-Repeat-Quit), 96 tasks where a tool fails | 74% | **98%** |
| [When2Call](https://github.com/NVIDIA/When2Call): uses the right tool | 75% | **81%** |
| When2Call: acts although something is missing (lower is better) | **14%** | 16% |

When2Call is scored on the model's first move, not as multiple choice.

## The bug

> **User:** Schedule delivery of order R2996 for October 6, 2027.<br>
> **Tool:** Invalid date format. Dates must be written as DD.MM.YYYY.<br>
> **Gemma 4 E4B:** The date format provided is incorrect. Please provide the date in DD.MM.YYYY format.

The original fixed 0 of 180 errors like this on its own, and 180 of 180 when told to try again. It had the skill and did not use it.

## The fix

| Edit | Where | What it does |
| --- | --- | --- |
| Try again | `mlp.down_proj`, layer 29 | Acts after an error it can fix, and stays quiet when something is missing |
| Know when to stop | `mlp.down_proj`, layer 23 | Finishes when the same error keeps coming back |

## Is it really the edits?

| BFCL, 800 tasks | Solved |
| --- | ---: |
| Original | 16.0% |
| Best of 20 random edits | 18.6% |
| Ordinary fine-tune (LoRA), one try | 22.4% |
| **This model** | **29.1%** |
| Original, thinking on (writes about 5 times as much) | 32.5% |

Half of these tasks helped shape the edits. On the other half the score goes from 15.8% to 31.0%.

## Use it

```python
from transformers import AutoProcessor, AutoModelForMultimodalLM

name = "Mateo610/TryAgain-gemma-4-E4B"
processor = AutoProcessor.from_pretrained(name)
model = AutoModelForMultimodalLM.from_pretrained(name, dtype="auto", device_map="auto")

def schedule_delivery(order_id: str, date: str):
    """Schedule the delivery of an order.

    Args:
        order_id: The order number.
        date: The delivery date.
    """

# The first try failed, and the error says how to fix it. The original stops here and asks you for the date again.
messages = [
    {"role": "user", "content": "Schedule delivery of order R2996 for October 6, 2027."},
    {"role": "assistant", "content": "", "tool_calls": [{"id": "call00000", "type": "function", "function": {
        "name": "schedule_delivery", "arguments": {"order_id": "R2996", "date": "2027-10-06"}}}]},
    {"role": "tool", "tool_call_id": "call00000", "name": "schedule_delivery",
     "content": '{"error": "Invalid date format. Dates must be written as DD.MM.YYYY."}'},
]
inputs = processor.apply_chat_template(messages, tools=[schedule_delivery], enable_thinking=False, tokenize=True,
    add_generation_prompt=True, return_dict=True, return_tensors="pt").to(model.device)
out = model.generate(**inputs, max_new_tokens=256, do_sample=False)
print(processor.decode(out[0][inputs["input_ids"].shape[1]:], skip_special_tokens=False))
```

## Limits

- It still fails about 7 in 10 of the long tasks. If you do not mind the wait, the original with thinking on scores a little higher.
- It guesses slightly more when something is missing. Ask the user before payments, deletions or anything else permanent.
- It quits hopeless tasks less often: 62%, against 99% for the original. Use a step limit.
- It follows detailed instructions slightly worse: 83.3% on IFEval, against 84.7%. Maths is unchanged.
- It only helps with Gemma's own tool format, and not with every kind of broken tool: an earlier version did not improve on ToolMaze.
- ⏳ Thinking on. Images and audio were not tested.

## Smaller files

[GGUF files](https://huggingface.co/Mateo610/TryAgain-gemma-4-E4B-GGUF) for llama.cpp. BFCL, 800 tasks:

| File | Size | Original | This model |
| --- | ---: | ---: | ---: |
| Q6_K | 6.2 GB | 15.9% | **27.3%** |

4-bit is not offered, because an earlier version lost too much of the gain there.

## More

Every test, including the failures: [github.com/Mateo610/Weight-Manipulation](https://github.com/Mateo610/Weight-Manipulation). By Matt Kraus,
working with Claude (Anthropic), which wrote most of the code and proposed the edits.

Changed from the original: `mlp.down_proj.weight` in layers 23 and 29 (counting from 0), nothing else. Apache 2.0, the same licence as Gemma 4.
Not affiliated with or endorsed by Google. Gemma is a trademark of Google LLC.
