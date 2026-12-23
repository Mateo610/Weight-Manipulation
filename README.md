# Weight-Manipulation

Finding skills that small AI models have but fail to use, then repairing them by
editing weights directly. No training, one consumer GPU (RTX 3090).

**Status: work in progress.** The bug is confirmed, and one weight edit fixes it on every
error type tested so far. Still to do: the hidden test set, public benchmarks and general skills.

| Thinking off, 180 prompts each | Fixes the error once and finishes | Stops when it cannot be fixed |
| --- | ---: | ---: |
| Original Gemma 4 E4B | 0% | 100% |
| Original + one-line rule in the prompt | 46% | 100% |
| **Edited (`fix-b`), no prompt change** | **100%** | **99%** |

`fix-b` changes one matrix out of the whole model (layer 29, `mlp.down_proj`) with no training.
None of the tools in this test were used to build the edit.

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

- The edit does not fix thinking mode: 62% before, 67% after.
- Adding the one-line "try again" rule on top of the edit makes it too persistent. Correct
  stopping falls to 75%.
- A random edit of the same size also moved the practice check, from 0% to 26%. More random
  controls are planned (`overnight.sh`).
- An earlier edit, `fix-a`, fixed the call but then often repeated it. The scoring now
  requires the action to happen exactly once.
- The 180 prompts cover nine kinds of error, all written for this project.
- Thinking mode already recovers much of the loss, so any repair must be compared with it.
- Gemma stopped correctly on 100% of errors that cannot be fixed, but with thinking off
  it stops on nearly every error, so that score only means something for the edited model.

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
