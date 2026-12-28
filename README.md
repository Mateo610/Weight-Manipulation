# Weight-Manipulation

**A small AI model kept giving up on problems it knew how to solve. Editing two of its matrices, with no training, nearly doubled its
score on a public benchmark.**

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/score-dark.svg">
  <img src="docs/score-light.svg" width="760" alt="Tasks solved out of 800 on BFCL v4 multi-turn: original 16.0%, original told to try again 18.0%, best of 20 random edits 18.6%, ordinary fine-tune 22.4%, two edits, final version 29.1%, original with thinking on 32.5%">
</picture>

> **The model is called Rebound.** Get it on Hugging Face: [full model](https://huggingface.co/Wasabipapi223/Rebound-gemma-4-E4B) or
> [smaller GGUF files](https://huggingface.co/Wasabipapi223/Rebound-gemma-4-E4B-GGUF).

## The original bug

When a tool rejects a call and says what to fix, Google's Gemma 4 E4B often stops, even when it has everything it needs:

> **User:** Schedule delivery of order R2996 for October 6, 2027.<br>
> **Tool:** Invalid date format. Dates must be written as DD.MM.YYYY.<br>
> **Gemma:** The date format provided is incorrect. Please provide the date in DD.MM.YYYY format.

With thinking off, it fixed **0 of 180** such errors by itself, and **180 of 180** when told to read the error and try again. The skill is
there. The model does not use it.

## The fix

Two small edits, worked out directly from the model's own activations. No gradients, no fine-tuning, one RTX 3090. Each one adds a
*trigger* (when to act) and a *push* (what to do) to a single matrix:

| | Where | Trigger | Push |
| --- | --- | --- | --- |
| **1. Try again** | `mlp.down_proj`, layer 29 of 42 | a tool just failed in a way that can be fixed, or a request is ready to start. Quiet when something is missing | make another call |
| **2. Know when to stop** | `mlp.down_proj`, layer 23 of 42 | the same error keeps coming back | finish |

Layers are counted from 0. Together they touch under 1% of the model's numbers. The first edit alone raised the score but got stuck in loops, which is why there is
a second. Both together then guessed too much, so the first edit's trigger was corrected to stay quiet when something is missing.

## Results

Thinking off, except in the last column. *Before the correction* is the same two edits without the quieter trigger: a higher score, but far
more guessing, so it was not chosen.

| | Original | **Final version** | Before the correction | Original, thinking on |
| --- | ---: | ---: | ---: | ---: |
| [BFCL v4 multi-turn](https://github.com/ShishirPatil/gorilla), 800 long tool-use tasks | 16.0% | **29.1%** | 32.1% | 32.5% |
| BFCL with normal sampling settings, average of two runs | 12.6% | **25.3%** | | |
| [Retry, Repeat or Quit](https://github.com/farhab9738/Retry-Repeat-Quit), 96 tasks where a tool fails | 74% | **98%** | 98% | |
| [When2Call](https://github.com/NVIDIA/When2Call): uses the right tool | 75% | **81%** | 85% | 80% |
| When2Call: acts although something is missing (lower is better) | 14% | **16%** | 28% | 12% |
| BFCL: acts although something is missing (lower is better) | 32% | **37%** | 51% | 40% |
| Maths (GSM8K) | 93.3% | **93.2%** | 92.8% | |
| Following instructions (IFEval), five replies per prompt | 84.7% | **83.3%** | | |

When2Call was the last check: 3,394 requests that nothing here was fitted on, scored on the model's first move. That is our own scoring, not the
benchmark's multiple-choice one.

**Is it really the edits?**

- **Random edits:** 20 random versions of the first edit, same size and same matrix, scored 13.3% to 18.6%.
- **What the second edit does:** it stops loops. Runs that hit the step limit fell from 19% to 1%, and five random versions left 5% to 24%. It is
  not clear that it adds points of its own: one random version scored as high.
- **Benchmark wording:** BFCL always announces a new tool with the same sentence. With twelve other sentences, the final version still
  solved 53 of those 200 tasks, against 20 for the original.
- **Fine-tuning:** an ordinary LoRA on the same practice scenes reached 22.4%. A second one, also taught when to
  quit, fell to 8.9%. Each was trained once with standard settings, so a better one may exist.
- **Thinking mode** scores a little higher, but the original writes about seven times as much with it on.

The pass marks were written down before each test. The final version passed all of the last ones. It had missed an earlier one: on BFCL's held-out half
it acted with something missing in 40.1% of cases, and the limit was 37.7%.

## What it does not do

- **It is not better at every kind of broken tool.** [ToolMaze](https://github.com/Zhudongsheng75/ToolMaze) did not move at all with the version
  before the correction (3.4% before and after). The original usually makes another call there, just the wrong one, and these edits decide
  *whether* to act, not *which* action to take.
- **It guesses slightly more**, by 2 to 5 points. As with any small model, ask the user before payments, deletions or anything else permanent.
- **It follows detailed instructions slightly worse**, by 1.4 points on IFEval. The drop is small but real.
- **It is worse at quitting.** On our own hopeless cases it gives up 62% of the time, against 99% for the original.
- **Thinking off, and Gemma's own tool format, only.** With thinking on it solves 30.9%, against 32.5% for the original. With tools written as JSON in the prompt there is no gain.
- **One model.** The first edit's recipe did not improve either benchmark on Qwen3.5-2B, which has the same bug.

## Smaller files

GGUF files, run in llama.cpp and scored on all 800 BFCL tasks against the original at the same size:

| | Size | Original | Before the correction | **Final version** |
| --- | ---: | ---: | ---: | ---: |
| 8-bit | 8.0 GB | 15.4% | 30.3% | **26.9%** |
| 6-bit | 6.2 GB | 15.9% | 31.1% | **27.3%** |
| 4-bit | 5.3 GB | 14.6% | 24.5% | 22.8%, loses too much, so not offered |

## Get the model

- [Rebound-gemma-4-E4B](https://huggingface.co/Wasabipapi223/Rebound-gemma-4-E4B), the full model
- [Rebound-gemma-4-E4B-GGUF](https://huggingface.co/Wasabipapi223/Rebound-gemma-4-E4B-GGUF), 8-bit and 6-bit files for llama.cpp

## Reproduce it

Linux and an NVIDIA GPU with 24 GB. Run everything from the top folder.

```bash
python3 -m venv ~/venv && source ~/venv/bin/activate
pip install vllm transformers mistral-common
python src/test_hunt.py                                  # quick checks, no GPU

# make the edits
python src/repair.py save fix-d --layers 29 --gain 2 --download   # first edit, saved in repair/fix-d
python src/second.py states                              # moments the second edit learns from
python src/second.py gentler                             # second edit, saved in repair/fix-2
python src/sharpen.py states && python src/sharpen.py build   # the correction: the final version is repair/careful-aimed

# score them
python src/bench.py check                                # the benchmark's own answers must all pass
python src/bench.py run --only gemma4-e4b careful-aimed
python src/bench.py report
python src/fresh.py run --only gemma4-e4b careful-aimed   # When2Call and the other wordings
```

Finished results are kept in this repository and skipped, so to score again from scratch add `--out` with a new folder.

## What is where

| | |
| --- | --- |
| [`docs/lab-notebook.md`](docs/lab-notebook.md) | The full story: every test, rule, failure and correction, in the order it happened |
| [`src/`](src) | The code |
| [`runs/`](runs) | The exact commands behind each set of results |
| [`results/`](results) | Raw results |
| [`logs/`](logs) | What each run printed |
| [`repair/`](repair) | Every edit that was tried, with its scores |

## Credits

By Matt Kraus, working with Claude (Anthropic).

[Sparks of Weight-Space Programming](https://rikiyat.github.io/blog/weight-space-programming/) inspired the method.
[Same Error, Different Recovery](https://arxiv.org/abs/2611.11581) and [Retry, Repeat or Quit](https://arxiv.org/abs/2612.08648) study how other
models react to tool errors, and an earlier [GitHub issue](https://github.com/DevelopSolutionsLLC/ailocal/issues/84) noted Gemma 4 E4B giving up after one.

Copyright 2026 Matt Kraus. The code is under the [Apache 2.0 licence](LICENSE), and so is Gemma 4. Gemma is a trademark of Google LLC. This project is not affiliated with
or endorsed by Google.
