# Weight-Manipulation

**A small AI model kept giving up on problems it knew how to solve. Editing two of its matrices doubled its score on a public
benchmark, with no training.**

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/score-dark.svg">
  <img src="docs/score-light.svg" width="760" alt="Tasks solved out of 800 on BFCL v4 multi-turn: original 16.0%, original told to try again 18.0%, best of 20 random edits 18.6%, ordinary fine-tune 22.4%, first edit only 29.5%, both edits 32.1%, original with thinking on 32.5%">
</picture>

> **Status, late December 2026:** the main results are in. A more careful version looks promising but still needs a last round of tests on fresh questions,
> and the model is not released yet. Unfinished parts are marked ⏳.

## The bug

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
| **1. Try again** | `mlp.down_proj`, layer 29 of 42 | a tool just failed in a way that can be fixed | make another call |
| **2. Know when to stop** | `mlp.down_proj`, layer 23 of 42 | the same error keeps coming back | finish |

Layers are counted from 0. Together they touch under 1% of the model's numbers. The first edit alone raised the score but got stuck in loops, which is why there is
a second.

## Results

Thinking off. [BFCL v4 multi-turn](https://github.com/ShishirPatil/gorilla) is Berkeley's public test of long tool-use tasks.

| | Original | First edit | **Both edits** | Careful version |
| --- | ---: | ---: | ---: | ---: |
| BFCL, all 800 tasks | 16.0% | 29.5% | **32.1%** | 29.1% |
| BFCL, the 400 tasks the second edit never saw | 15.8% | 29.0% | **32.5%** | 31.0% |
| Runs that hit the step limit | 1% | 19% | **1%** | 1% |
| Acts although something is missing (lower is better) | 32% | 54% | **51%** | **37%** |
| [Retry, Repeat or Quit](https://github.com/farhab9738/Retry-Repeat-Quit), 96 tasks | 74% | 97% | **98%** | ⏳ |
| [ToolMaze](https://github.com/Zhudongsheng75/ToolMaze), 1,600 tasks where a tool breaks | 3.4% | 3.4% | **3.4%** | |
| Maths (GSM8K) | 93.3% | 93.3% | **92.8%** | ⏳ |
| Following instructions (IFEval) | 86.5% | 84.7% | **85.0%** | ⏳ |

**Is it really the edits?**

- **First edit:** 20 random edits of the same size, in the same matrix, scored 13.3% to 18.6%. None came close to 29.5%.
- **Second edit:** it beat five random ones on the tasks it never saw, but one came within 2 tasks. So part of its extra score could be luck.
  No random edit stopped the looping as well.
- **Fine-tuning:** an ordinary LoRA on the same practice scenes reached 22.4%. A second one, also taught when to
  quit, fell to 8.9%. Each was trained once with standard settings, so a better one may exist.
- **Thinking mode** scores about the same as both edits, but the original writes about seven times as much with it on.

Where a test had a pass mark, it was written down before the run.

## What it does not do

- **It is not better at every kind of broken tool.** ToolMaze did not move at all. After an error there, the original usually makes another
  call, just the wrong one, and these edits decide *whether* to act, not *which* action to take.
- **It guesses more.** When a detail or tool is missing, it acts 51% of the time, against 32% for the original. The careful version cuts this
  to 37%, about the same as thinking mode (40%), but just missed the limit we had set for it. Whichever is released, ask the user before payments, deletions or anything else permanent.
- **It is worse at quitting.** On our own hopeless cases it gives up 56% of the time, against 99% for the original.
- **Thinking off, and Gemma's own tool format, only.**
- **One model.** The first edit's recipe did not improve either benchmark on Qwen3.5-2B, which has the same bug.

## Smaller files

GGUF files, run in llama.cpp and scored on all 800 BFCL tasks against the original at the same size:

| | Size | Original | Both edits | |
| --- | ---: | ---: | ---: | --- |
| 8-bit | 8.0 GB | 15.4% | 30.3% | keeps the gain |
| **6-bit** | 6.2 GB | 15.9% | **31.1%** | keeps the gain, the smallest that does |
| 4-bit | 5.3 GB | 14.6% | 24.5% | loses too much, so it will not be released |

## Get the model

⏳ Not published yet. The Hugging Face link will go here.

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

# score them
python src/bench.py check                                # the benchmark's own answers must all pass
python src/bench.py run --only gemma4-e4b fix-d fix-2
python src/bench.py report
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

By Matt Kraus, working with Claude (Anthropic), which wrote most of the code and proposed the edits.

[Sparks of Weight-Space Programming](https://rikiyat.github.io/blog/weight-space-programming/) inspired the method.
[Same Error, Different Recovery](https://arxiv.org/abs/2611.11581) and [Retry, Repeat or Quit](https://arxiv.org/abs/2612.08648) study how other
models react to tool errors, and an earlier [GitHub issue](https://github.com/DevelopSolutionsLLC/ailocal/issues/84) noted Gemma 4 E4B giving up after one.

⏳ Licence for this code: to be added. Gemma 4 is under Apache 2.0. Gemma is a trademark of Google LLC. This project is not affiliated with
or endorsed by Google.
