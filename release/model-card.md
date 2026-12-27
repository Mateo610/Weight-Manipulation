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
| The same, with normal sampling settings | ⏳ | ⏳ |
| [Retry, Repeat or Quit](https://github.com/farhab9738/Retry-Repeat-Quit), 96 tasks where a tool fails | 74% | **98%** |
| [When2Call](https://github.com/NVIDIA/When2Call): uses the right tool | 75% | **81%** |
| When2Call: acts although something is missing (lower is better) | **14%** | 16% |

## When to use it

Use it when you want better tool use without the wait of thinking mode. **If you do not mind the wait, turn thinking on in the original instead:**
it scores a little higher (32.5% on BFCL). This model writes about a fifth as much (around 610 tokens per task against 3,300).

It is still a small model. It fails about 7 in 10 of these long tasks.

## The bug

> **User:** Schedule delivery of order R2996 for October 6, 2027.<br>
> **Tool:** Invalid date format. Dates must be written as DD.MM.YYYY.<br>
> **Gemma 4 E4B:** The date format provided is incorrect. Please provide the date in DD.MM.YYYY format.

With thinking off, the original fixed 0 of 180 such errors on its own, and 180 of 180 after a one-line nudge. It had the skill and did not use it.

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

The usual settings for Gemma 4 apply: temperature 1.0, top_p 0.95, top_k 64. The example uses the likeliest words so that it gives the same answer every time.

## The edits

Both are rank-one changes worked out directly from the model's own activations. Each has a trigger and a push.

1. **Try again** (`mlp.down_proj`, layer 29 of 42, counting from 0). The push is towards using a tool. The trigger is a tool that just failed in a
   way that can be fixed. It was then corrected to stay quiet when a tool or a detail is missing.
2. **Know when to stop** (`mlp.down_proj`, layer 23). The trigger is the same error coming back. The push is towards finishing. It cut runs
   that hit the step limit from 19% to about 1%.

## Is it really the edits?

| BFCL v4 multi-turn, 800 tasks | Solved |
| --- | ---: |
| Original | 16.0% |
| Original, with a "try again" line in the prompt | 18.0% |
| 20 random edits like the first one | 13.3% to 18.6% |
| An ordinary fine-tune (LoRA) on the same practice scenes | 22.4% |
| **This model** | **29.1%** |
| Original, thinking on | 32.5% |

- Parts of the edits were fitted on the even-numbered BFCL tasks. On the odd-numbered ones the score goes from 15.8% to 31.0%.
- When2Call was the last check and nothing was fitted on it. We scored the model's first move, not the benchmark's multiple-choice version.
- The fine-tune was trained once with ordinary settings. A better one may exist.

## Limits

- **It does not help with every kind of broken tool.** An earlier version with the same two edits did not improve at all on
  [ToolMaze](https://github.com/Zhudongsheng75/ToolMaze) (3.4% before and after).
- **It gives up less often when it should.** On our hopeless cases it quits 62% of the time, against 99% for the original. Use a step limit.
- **It guesses slightly more** when something is missing: 2 points on When2Call, 5 on BFCL. Ask the user before payments, deletions or
  anything else permanent.
- **It follows detailed instructions slightly worse:** 83.3% on IFEval, against 84.7%. Maths is unchanged (93.2% and 93.3% on GSM8K).
- **Gemma's own tool format only.** With tools written as JSON text in the prompt there is no gain.
- **Made for thinking off.** ⏳ Results with thinking on.
- Images and audio were not tested. Those parts of the model are unchanged.

## Smaller files

⏳ GGUF files for llama.cpp and apps built on it. 4-bit is not offered, because an earlier version lost too much of the gain there.

## How it was made

By Matt Kraus, working with Claude (Anthropic), which wrote most of the code and proposed the edits. Every test, including the versions that
failed, is at [github.com/Mateo610/Weight-Manipulation](https://github.com/Mateo610/Weight-Manipulation).

Changed from the original: `mlp.down_proj.weight` in layers 23 and 29, nothing else. Released under Apache 2.0, the same licence as Gemma 4.
Not affiliated with or endorsed by Google. Gemma is a trademark of Google LLC.
