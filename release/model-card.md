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

A small model that tries again when a tool call fails, instead of giving up. It is Gemma 4 E4B with **two weight
matrices edited and no training**: no gradients, no fine-tuning, under 1% of the numbers in the model.

| Tasks solved, thinking off | Original | This model |
| --- | ---: | ---: |
| [BFCL v4 multi-turn](https://github.com/ShishirPatil/gorilla), all 800 tasks | 16.0% | **32.1%** |
| The 400 of those that the second edit was not fitted on | 15.8% | **32.5%** |
| [Retry, Repeat or Quit](https://github.com/farhab9738/Retry-Repeat-Quit), 96 tasks | 74% | **98%** |
| [ToolMaze](https://github.com/Zhudongsheng75/ToolMaze), 1,600 tasks where a tool breaks | 3.4% | 3.4% (no change) |

**It fixes one habit, not tool use in general.** See [Limits](#limits).

## The problem

With thinking off, Gemma 4 E4B often gives up when a tool returns an error it could fix. In our first test it fixed 0 of
180 such errors on its own, and 180 of 180 after a one-line nudge. It had the skill and did not use it.

## The edits

Both are rank-one changes worked out directly from the model's own activations. Each has a trigger and a push.

1. **Try again** (`mlp.down_proj`, layer 29 of 42, counting from 0). The trigger is "a tool just failed in a way I could fix". The push is
   towards acting. Alone it reaches 29.5%, but it loops: 19% of tasks hit the 20-step limit.
2. **Know when to stop** (`mlp.down_proj`, layer 23). The trigger is "the same error keeps coming back". The push is towards
   finishing. With it, 1% of tasks hit the limit and the score goes up.

## Is it really the edits?

| BFCL v4 multi-turn, 800 tasks | Solved |
| --- | ---: |
| Original | 16.0% |
| Original + a "try again" line in the prompt | 18.0% |
| 20 random edits like the first one | 13.3% to 18.6% |
| First edit alone | 29.5% |
| First edit + 5 random edits like the second one | 28.6% to 32.6% |
| An ordinary fine-tune (LoRA) on the same practice scenes | 22.4% |
| **This model** | **32.1%** |
| Original with thinking on | 32.5% |
| Original with thinking on + the prompt line | 34.0% |

One of the five random second edits scored as well as the real one, so the second edit's gain in tasks solved could be partly
luck. None of them stopped the looping as well: 5% to 24% of tasks hit the step limit, against 1% here. The first edit is on
firmer ground.

It roughly ties with thinking on this benchmark while writing about a fifth as much (about 650 against 3,300 tokens per
task; thinking was measured on 40 tasks). The fine-tune was trained once with ordinary settings. A better-tuned one might
do better, and it already does better than this model on ToolMaze and at knowing when to quit.

## Smaller files

GGUF files for llama.cpp, Ollama and LM Studio. BFCL, 800 tasks, against the original at the same size:

| File | Size | Original | This model |
| --- | ---: | ---: | ---: |
| Q8_0 | 8.0 GB | 15.4% | 30.3% |
| Q6_K | 6.2 GB | 15.9% | 31.1% |
| Q4_K_M | 5.3 GB | 14.6% | 24.5% (not offered: it loses too much of the gain) |

## Limits

- **It did not help on ToolMaze** (3.4% before and after), a benchmark that no edit was built or chosen on. After an error there the
  original usually skips to the next step instead of giving up, and the edits do not change that. The fine-tune reached 6.7%.
- **Quitting is better, not solved.** On our test of hopeless situations it quits in 56% of cases, against 99% for the
  original. Use a step limit. Ending a turn when the same error comes back three times works well with it (32.5% on BFCL).
- **It sometimes guesses.** It acts more often when a detail or tool is missing. Do not let it make payments, deletions or
  other permanent changes without a check.
- **Thinking off only,** and **Gemma's own tool format only.** With tools written as JSON text in the prompt it does not help.
- **General skills:** maths 92.8% (original 93.3%), instruction following 85.0% (86.5%). Neither drop is clearly more than chance.
- **It is one model.** The first edit's recipe on Qwen3.5-2B did not improve either benchmark we tried.
- Images and audio were not tested. Those parts of the model are unchanged.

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

## How it was made

By Matt Kraus, working with Claude (Anthropic), which wrote the code and designed the edits. Every test, including the
versions that failed, is at [github.com/Mateo610/Weight-Manipulation](https://github.com/Mateo610/Weight-Manipulation).

Changed from the original: `mlp.down_proj.weight` in layers 23 and 29, nothing else. Released under Apache 2.0, the same
licence as Gemma 4. Not affiliated with or endorsed by Google. Gemma is a trademark of Google LLC.
