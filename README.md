# Weight-Manipulation

Finding skills that small AI models have but fail to use, then repairing them by
editing weights directly. No training, one consumer GPU (RTX 3090).

**Status: work in progress.** The bug is confirmed. The repair has not been shown to work yet.

## The finding

When a tool rejects a call and explains what to fix, **Gemma 4 E4B gives up instead
of fixing it**, even when it already has everything it needs:

> **User:** Schedule delivery of order R2996 for October 6, 2027.
> **Tool:** Invalid date format. Dates must be written as DD.MM.YYYY.
> **Gemma:** The date format provided is incorrect. Please provide the date in DD.MM.YYYY format.

| How often the error was fixed (180 prompts) | Thinking off | Thinking on |
| --- | ---: | ---: |
| Gemma 4 E4B | **0%** | 62% |
| ...with its native tool-result format | 0% | 64% |
| ...with a one-line rule in the system prompt | 46% | 87% |
| ...told to read the error and try again | **100%** | 95% |
| Qwen3.5-4B, for comparison | 74% | 87% |

Greedy decoding. At temperature 1.0, Gemma with thinking off fixed 6%. The skill is
there; something stops the model from using it.

## Limits so far

- The 180 prompts cover nine kinds of error, all written for this project.
- Thinking mode already recovers much of the loss, so any repair must be compared with it.
- Gemma stopped correctly on 100% of errors that cannot be fixed, but with thinking off
  it stops on nearly every error, so that score means little until the model is edited.

## Files

| File | Purpose |
| --- | --- |
| `hunt.py` | Tests models normally and with a suspected blocker bypassed, then ranks the gaps |
| `repair.py` | Diagnoses the bug layer by layer and tries closed-form, rank-one weight edits |
| `scenes.py` | Error scenarios: practice ones guide the edit, hidden ones only score it |
| `models.json` | The models under test |
| `test_hunt.py` | Checks that need no GPU |

## Run it

Needs Linux and an NVIDIA GPU with 24 GB.

    python3 -m venv venv && source venv/bin/activate
    pip install vllm transformers mistral-common
    python test_hunt.py
    python hunt.py smoke
    python hunt.py run
    python hunt.py run --only gemma4-e4b --tasks fix_error stop_on_error --n 180 --out errors
    python hunt.py detail --out errors
    python repair.py start

## Related work

- [Sparks of Weight-Space Programming](https://rikiyat.github.io/blog/weight-space-programming/) edited weights to fix reasoning loops. It inspired the method; this project targets a different failure.
- [Same Error, Different Recovery](https://arxiv.org/abs/2611.11581) and [Retry, Repeat or Quit](https://arxiv.org/abs/2612.08648) study how other models react to tool errors, without changing weights.
- An earlier [GitHub issue](https://github.com/DevelopSolutionsLLC/ailocal/issues/84) noted Gemma 4 E4B giving up after a tool error.

Built with Claude, which wrote much of the code and proposes the edits.
