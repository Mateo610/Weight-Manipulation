# Weight-Manipulation

Finding skills that small AI models have but fail to use, then repairing them by
editing weights directly. No training, one consumer GPU (RTX 3090).

**Status: work in progress.** The bug is confirmed. The first edit fixes it on one test set
but not on a second. A rebuilt edit (`fix-d`) is being tested.

| Thinking off | Fixes the error once and finishes | Stops when it cannot be fixed |
| --- | ---: | ---: |
| **Test A:** 9 error types, one tool offered, 180 prompts each | | |
| Original Gemma 4 E4B | 0% | 100% |
| Original + one-line rule in the prompt | 46% | 100% |
| First edit (`fix-b`) | 100% | 99% |
| Rebuilt edit (`fix-d`) | 100% | 100% |
| **Test B:** 17 error types, three tools offered, 170 prompts each | | |
| Original Gemma 4 E4B | 0% | 99% |
| Original + one-line rule in the prompt | 42% | 98% |
| First edit (`fix-b`) | 41% | 99% |
| Rebuilt edit (`fix-d`) | not run yet | not run yet |

`fix-b` changes one matrix (layer 29, `mlp.down_proj`) with no training. In Test B it usually
corrects the call, then often repeats it after the tool has already said it worked. The edit
had never been fitted on that situation; `fix-d` has. The `fix-b` score on Test B used an
earlier, stricter scoring rule that rejected some reasonable calls. In 30 of the 170 prompts Gemma
got the call right first time, so no error came up, and then ended its turn without a reply. The
original model does this too. Those count as failures here.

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

- The edit does not fix thinking mode: 62% before, 64% after with `fix-d`.
- With random sampling on, `fix-b` still fixes 100% of Test A, but correct stopping falls to 86%.
- Adding the one-line "try again" rule on top of `fix-b` makes it too persistent: correct
  stopping falls to 75%. With `fix-d` it stays at 100%.
- A random edit of the same size also moved the practice check, from 0% to 26%. More random
  controls are planned (`round3.sh`).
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
| `bench.py` | Runs two public benchmarks on the original and edited models |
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
    python bench.py check
    python bench.py run --only gemma4-e4b fix-d

`bench.py` downloads both benchmarks at a fixed version and uses their own tasks and scoring unchanged:

- [Retry, Repeat or Quit](https://github.com/farhab9738/Retry-Repeat-Quit) (MIT): 96 tasks where a tool may fail. Its paper used Ollama's compressed models; this uses full precision through vLLM, so compare our rows with each other, not with the paper's.
- [BFCL v4 multi-turn](https://github.com/ShishirPatil/gorilla) (Apache 2.0): 800 long tasks. This mainly checks that the edit does no harm.

`bench.py check` sends BFCL's own answers through this setup and requires all 800 to pass before any model runs.

## Related work

- [Sparks of Weight-Space Programming](https://rikiyat.github.io/blog/weight-space-programming/) edited weights to fix reasoning loops. It inspired the method; this project targets a different failure.
- [Same Error, Different Recovery](https://arxiv.org/abs/2611.11581) and [Retry, Repeat or Quit](https://arxiv.org/abs/2612.08648) study how other models react to tool errors, without changing weights.
- An earlier [GitHub issue](https://github.com/DevelopSolutionsLLC/ailocal/issues/84) noted Gemma 4 E4B giving up after a tool error.

Built with Claude, which wrote much of the code and proposes the edits.
