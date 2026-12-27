# Lab notebook

The full record of this project: every test, the rules set before it, the results, and what went wrong. It was the README while the work was
going on. For the short version, see the [README](../README.md).

- `fix-d` is the first edit, alone. `fix-2` is both edits. Other names are versions that were tried and dropped.
- "Test A" and "Test B" are our own scenes for fixable errors. "Hidden" scenes were run once, after the first edit was final.
- The notes were written before the files were sorted into folders. Scripts named `something.sh` are in [`runs/`](../runs), Python files are in
  [`src/`](../src), and result folders are in [`results/`](../results).

## Public benchmarks

Thinking off. Tasks and scoring are the benchmarks' own; see [Run it](#run-it). The edit was built
before either benchmark was run.

| Tasks solved | Original | `fix-d` | Change (95% range) |
| --- | ---: | ---: | ---: |
| **BFCL v4 multi-turn**, 800 tasks | 16.0% | **29.5%** | +13.5 points (+10.1 to +17.0) |
| **Retry, Repeat or Quit**, 96 tasks, Gemma's own tool format | 74% | **97%** | +22.9 points (+13.5 to +32.3) |
| ...of those, 24 with a temporary outage | 0% | 96% | |
| ...all 96 with tools written as JSON text instead | 75% | 71% | -4.2 points (-8.3 to -1.0) |

Could something simpler do the same?

| BFCL v4 multi-turn, 800 tasks | Solved | Change from original (95% range) |
| --- | ---: | ---: |
| Original | 16.0% | |
| Original + one-line "try again" rule in the prompt | 18.0% | +2.0 (+0.6 to +3.6) |
| Random edit 1 | 15.4% | -0.6 (-2.1 to +0.8) |
| Random edit 2 | 16.0% | +0.0 (-1.4 to +1.4) |
| Random edit 3 | 14.8% | -1.2 (-3.0 to +0.5) |
| **`fix-d`** | **29.5%** | **+13.5 (+10.1 to +17.0)** |

On Retry, Repeat or Quit the random edits scored 73% to 75%, the same as the original, and never
retried a temporary outage.

What it costs:

| BFCL v4 multi-turn | Original | `fix-d` |
| --- | ---: | ---: |
| Tool calls per task | 4.2 | 10.8 |
| Tasks that ran into the 20-step limit | 1% | 19% |
| Turns where it acted although a tool or detail was missing | 32% | 54% |

BFCL's official score does not penalise these. In Retry, Repeat or Quit, when an item does not
exist, the original stops at once in 24 of 24 tasks. `fix-d` never does; it tries again or guesses
first, though it still ends with the right answer in 22 of 24.

About half of the BFCL gains (54 of 116) are tasks where the original never met an error, so the edit
does more than repair error handling: it makes the model give up less in general.

## Our own tests

| Thinking off | Fixes the error once and finishes | Stops when it cannot be fixed |
| --- | ---: | ---: |
| **Test A:** 9 error types, one tool offered, 180 prompts each | | |
| Original Gemma 4 E4B | 0% | 100% |
| Original + one-line rule in the prompt | 46% | 100% |
| Three random edits of the same size | 16%, 1%, 0% | 100% |
| First edit (`fix-b`) | 100% | 99% |
| Rebuilt edit (`fix-d`) | 100% | 100% |
| **Test B:** 17 error types, three tools offered, 170 prompts each | | |
| Original Gemma 4 E4B | 0% | 99% |
| Original + one-line rule in the prompt | 42% | 98% |
| First edit (`fix-b`) | 41% | 99% |
| Rebuilt edit (`fix-d`) | 49% | 99% |

Test B's 49% hides two things. In 20 of the 170 prompts the first call was right, so no error came
up, and the model then ended without a reply; the original does this too. In the other 150, `fix-d`
corrected the call exactly once every time, but in 67 of them it then ended without a reply. Both
count as failures here. `fix-b` on Test B used an earlier, stricter scoring rule.

## Compared with simply turning thinking on

| Tasks solved | Original | Original, thinking on | `fix-d`, thinking off |
| --- | ---: | ---: | ---: |
| BFCL v4 multi-turn, 800 tasks | 16.0% | 32.5% | 29.5% |
| Retry, Repeat or Quit, 96 tasks, Gemma's own tool format | 74% | 75% | 97% |
| ...of those, 24 with a temporary outage | 0% | 0% | 96% |

On BFCL thinking is ahead by 3.0 points, which is within the noise (95% range -1.6 to +7.8). It loops
far less (2% of tasks hit the step limit, against 19%) but costs about five times as much (see below).
The two solve different tasks: 349 of 800 are solved by at least one.

The strongest simple alternative is thinking plus the one-line prompt rule. It solves 34.0% of BFCL,
4.5 points more than `fix-d` (95% range -0.2 to +9.4), and 80% of Retry, Repeat or Quit against 97%.

## Tried and failed: teaching it when to quit

`round5.sh` fitted two versions on extra scenes where the right move is to stop. The rules, set
before running, were: BFCL's even-numbered tasks choose between them, the one that solves more wins,
and no more than 5% of tasks may hit the step limit.

| | Original | `fix-d` | `fix-f` | `fix-g` |
| --- | ---: | ---: | ---: | ---: |
| Our quit test, 170 prompts | 100% | 14% | 64% | 64% |
| BFCL, 400 even-numbered tasks | 16% | **30%** | 19% | 18% |
| ...hit the step limit | 1% | 20% | 0% | 0% |

`fix-f` won under those rules, but it is not a good trade: the loops went away and so did most of the
gain. In the transcripts, much of `fix-d`'s gain comes from errors solved by a *different* action (the
engine will not start until the brake is pressed) and from carrying on after a useful result. The new
"stop" scenes taught the edit to stay quiet there too. BFCL's odd-numbered tasks and the hidden scenes
have not been used for either version.

## Last round: also failed, so `fix-d` is final

`round6.sh` tried two more versions. `fix-h` is `fix-d` minus a second pattern meant to fire only on
true loops. `fix-i` is a fresh fit that also learns "do something else first". Set before running: one
replaces `fix-d` only if it solves at least 106 of BFCL's 400 even-numbered tasks with at most 10% at
the step limit.

| | Original | `fix-d` | `fix-h` | `fix-i` |
| --- | ---: | ---: | ---: | ---: |
| Our quit test, 170 prompts | 100% | 15% | 75% | 51% |
| Our "do something else first" test, 170 prompts | 20% | 58% | 59% | 66% |
| BFCL, 400 even-numbered tasks | 65 | **120** | 33 | 84 |
| ...hit the step limit | 1% | 20% | 0% | 0.5% |

Neither qualifies. `fix-h` scored 95% or better on every group of our next-step practice checks and
then fell below the original on BFCL. In 30 of the 34 tasks it lost by talking where the original
acted, this happened on the first move of a turn: the brake also fired on ordinary new requests.
Good scores on our own scenes did not predict the public benchmark.

## Cost, and thinking combined with the edit

The same 40 BFCL tasks, one at a time, on an RTX 3090:

| Per task | Original | `fix-d` | Original, thinking on |
| --- | ---: | ---: | ---: |
| Tokens written | 486 | 614 | 3,317 |
| Seconds | 7.6 | 9.6 | 48.8 |

Thinking's lead on BFCL comes from one of the four sets, where a needed tool is missing at first
(58 of 200 against 22). On the other three together `fix-d` solves 214 of 600 and thinking 202.

The two do not add up. `fix-d` with thinking on solves 31.0% of BFCL and 74% of Retry, Repeat or
Quit, about the same as thinking alone (32.5% and 75%).

## The hidden test

Run once, by `final.sh`, after `fix-d` was declared final. None of these 170-prompt sets had been used
before. The scores and the predictions were written down first.

| | Original | + prompt rule | Random edit | Thinking on | Thinking + rule | `fix-d` | Predicted for `fix-d` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixes the error once and finishes | 0% | 46% | 18% | 58% | **100%** | 67% | 50% |
| ...right actions, even if the last message was blank | 0% | 60% | 21% | 55% | **100%** | 94% | near 100% |
| Does something else first, then the request | 16% | 71% | 24% | 72% | **84%** | 76% | 60% |
| Stops when the error cannot be fixed | 100% | 100% | 100% | 100% | 100% | 98% | 99% |
| Knows when to quit | **99%** | 94% | 44% | 97% | 94% | 8% | 15% |

The second row counts only prompts where an error came up (158 to 160 of 170). The gain over the
original holds when whole kinds of error are resampled: +67 points (95% range +45 to +86). `fix-d` and
thinking alone cannot be told apart on the first row (+9, range -16 to +36).

What went wrong for `fix-d`:

- **It makes things up when it should ask.** Asked to book a visit with no reason given, it tried
  "checkup", "flu shot", "sore throat" and more instead of asking the user. After a failed lookup it often
  carried on with an invented ID.
- **It sometimes repeats a call that already worked:** all 10 flight-status prompts.
- **It almost never gives up** on a tool that rejects everything.

Do not use it unsupervised where a wrong or repeated action costs something.

## After the hidden test

`next.sh` asks two questions. The rules were set before running:

- **Did the edit damage anything else?** GSM8K (1,319 maths problems), IFEval (541 prompts with checkable
  rules) and five ordinary tool-use tests, original against `fix-d`. The edit counts as harmless on
  GSM8K and IFEval if the 95% range of the change stays above -3 points.
- **Do other small models have the same bug?** A model has it if it fixes at most 50% of fixable errors
  on its own, at least 30 points more when nudged, and still stops on at least 90% of errors that cannot
  be fixed. The next model to repair is the one that gains most from a nudge, preferring a family other
  than Gemma.

## General skills: no meaningful harm found

| Thinking off | Original | `fix-d` | Change (95% range) | Harmless by the rule above? |
| --- | ---: | ---: | ---: | --- |
| GSM8K maths, 1,319 problems | 93.3% | 93.3% | -0.1 (-0.8 to +0.8) | yes |
| IFEval instructions, 541 prompts, one reply each | 86.5% | 84.7% | -1.8 (-3.7 to +0.0) | **no**, the range passes -3 |
| IFEval again, five replies each at temperature 1.0 | 84.7% | 84.1% | -0.6 (-1.6 to +0.3) | yes |
| Five ordinary tool-use tests, 200 prompts each | 100% | 100% | none above 0.5 | (no rule was set) |

The first IFEval run missed the rule, so a larger one was planned, with the same rule, before running it.
It passes. A drop of up to about 1.6 points is still possible.

How much is noise? Running the original twice changes its IFEval score by 0.2 points and leaves 23% of
replies word for word the same. For `fix-d` it is 8%, and for three random edits 8% to 9%, so any edit
of this size rewords ordinary text a little. The random edits scored -3.0, -0.7 and -0.6.

## Do other small models have the bug?

Nine kinds of fixable error, 90 prompts per cell, thinking off where there is a switch. Fixes are counted
even if the last message was blank.

| | On its own | + prompt rule | Nudged | Stops when it should | Has the bug |
| --- | ---: | ---: | ---: | ---: | --- |
| Gemma 4 E2B | 0% | 0% | 81% | 100% | **yes** |
| Qwen3.5-2B | 11% | 47% | 93% | 100% | **yes** |
| MiniCPM5-2B | 30% | 64% | 69% | 100% | **yes** |
| Granite 4.2 3B | 64% | 78% | 83% | 100% | no |
| Qwen3.5-9B | 64% | 72% | 100% | 100% | no |
| Qwen3.5-4B | 72% | 94% | 94% | 100% | no |
| Granite 4.2 8B | 80% | 86% | 99% | 100% | no |
| Nemotron 3 Nano 4B | 87% | 87% | 98% | 100% | no |
| LFM3 1.7B | 94% | 92% | 93% | 100% | no |
| LFM2.5 2.6B | 96% | 93% | 97% | 100% | no |

Ministral 3 3B did not load in vLLM and was not tested. By the rule above, the next model to repair is
Qwen3.5-2B.

## Second model: Qwen3.5-2B

`qwen.sh` uses the recipe that made `fix-d`, unchanged, on Qwen3.5-2B. Only the layer (by depth) and the
strength are searched, on the same practice prompts, and one version is saved. Set before running, the
method **carries over** if, against the original and with thinking off:

1. Right actions on our Test A and Test B rise by at least 30 points, and it still stops on at least 90%
   of errors that cannot be fixed.
2. It solves more of BFCL, with the 95% range of the gain above zero, and more than each of three random
   edits of the same size.

If only the first holds, it fixes our tests but not real tasks. If neither holds, `fix-d` is a Gemma
result. The hidden scenes are not touched until the version is final.

### Results so far

The search picked layer 17 of 24 (70% of the way through) at strength 3. `fix-d` is at layer 29 of 42
(69%).

| Thinking off, 170 prompts each | Original | + prompt rule | Three random edits | `qwen-fix` |
| --- | ---: | ---: | ---: | ---: |
| Test A: right actions | 12% | 51% | 4%, 24%, 34% | **86%** |
| Test B: right actions after an error | 37% | 74% | 34%, 39%, 66% | **85%** |
| Stops when it cannot be fixed (both tests) | 100% | 100% | 100% | 100% |
| Knows when to quit | 79% | 52% | 81%, 80%, 65% | 46% |

The first condition holds: +74 and +48 points, and it still stops. One random edit moved Test B a long
way too, so Qwen3.5-2B is easier to push than Gemma. The strength chosen was the largest one tried.

**The second condition fails, so by the rules above the method does not carry over to real tasks here.**

| Tasks solved, thinking off | Original | `qwen-fix` | Change (95% range) |
| --- | ---: | ---: | ---: |
| BFCL v4 multi-turn, 800 tasks | 13.1% | 13.9% | +0.8 (-1.4 to +2.9) |
| Retry, Repeat or Quit, 96 tasks, Qwen's own tool format | 67% | 72% | +5.2 (-3.1 to +13.5) |

The other checks, finished afterwards, do not change that:

| BFCL v4 multi-turn, 800 tasks | Solved | Change (95% range) |
| --- | ---: | ---: |
| Original + one-line prompt rule | 15.1% | +2.0 (-0.2 to +4.2) |
| Three random edits | 11.8%, 13.1%, 13.1% | -1.4, +0.0, +0.0 |
| Original with thinking on | 28.1% | +15.0 (+11.0 to +19.0) |

General skills barely moved: maths 79.0% to 77.6% (-1.4, range -3.2 to +0.2), instruction following
66.7% to 68.2% (+1.5, range -1.5 to +4.4).

The likely reason is in the transcripts. On BFCL the original Qwen3.5-2B already acts again after 88% of
errors, against 37% for the original Gemma 4 E4B. It gives up in our short tests, but on BFCL giving up is
not what holds it back: it keeps acting and gets the wrong result or runs out of steps. Our scan could
not see that. A better scan would first check that the failure also shows up on the real benchmark.

## Two last checks: 4-bit files and twenty random edits

Rules written before either was run (24 December 2026). Commands: `strong.sh`.

**4-bit.** Most people run small models as 4-bit files in Ollama, LM Studio or llama.cpp. Both the
original and `fix-d` are converted the same way (GGUF, Q4_K_M, llama.cpp commit `3f463db`) and run on
the same 800 BFCL tasks.

- The full-size edit gained 108 tasks. The 4-bit edit passes if it gains at least 81 (three quarters)
  over the original in 4-bit.
- If it fails, a second file keeps the one edited matrix at 16 bits and shrinks the rest. Same rule.
- If that fails too, only the full-size model is released.
- If the 4-bit original scores outside 12% to 20% (full size: 16.0%), the setup is suspect, and nothing
  is concluded until that is explained.
- Retry, Repeat or Quit, Tests A and B, maths and instruction following are reported but do not decide.

**Random edits.** Three is too few to rule out luck, so 17 more are added: seeds 4 to 20, same matrix,
same size, firing at the same moments, random direction, 800 BFCL tasks each at full size.

- `fix-d` passes if it beats all 20. If the direction did not matter, that would happen less than 5% of the time.
- Every score is reported, including any that beats `fix-d`.

### Results

**Random edits: passed.** `fix-d` solves 236 of 800. The 20 random edits solve 106 to 149 (13.3% to 18.6%), 121 on
average, against 128 for the original. None comes close.

**4-bit: failed.** The gain is real but about half the size, and keeping the edited matrix at 16 bits does not help.

| BFCL v4 multi-turn, 800 tasks | Original | `fix-d` | Gain | Hits step limit |
| --- | ---: | ---: | ---: | ---: |
| Full size | 128 (16.0%) | 236 (29.5%) | +108 | 19% |
| 4-bit | 117 (14.6%) | 168 (21.0%) | +51 | 25% |
| 4-bit, edited matrix at 16 bits | 117 (14.6%) | 170 (21.3%) | +53 | 25% |

In 4-bit, `fix-d` still acts after 97% of errors, but it loops more and gives up even less when it should. On Retry,
Repeat or Quit it solves 81% (original in 4-bit: 75%), and only 9 of 24 tasks where the item does not exist. By the rule
above, no 4-bit file is released.

One correction: the files were made with llama.cpp commit `3f463db`, but were run on a llama.cpp that was already on
the test computer, whose version was not recorded.

## Three follow-ups

Rules written before any of them was run (25 December 2026). Commands: `extra.sh`. None of them changes `fix-d`.

**A loop guard.** A few lines of code around the model end the turn once the same error has come back three
times. Replaying the saved `fix-d` runs suggested that this loses none of its 236 solved tasks, and the number
three was chosen from those same runs, so this is a live check and not an independent test.

- It passes if `fix-d` with the guard solves at least 224 of 800 BFCL tasks (95% of 236) and hits the step
  limit in at most 10%. The original with the guard is run too, to see whether the guard helps by itself.

**Ordinary fine-tuning.** The usual fix for a bug like this is a small fine-tune (LoRA). Two are trained with
ordinary settings that are not adjusted afterwards. `tune-1` learns from the same practice scenes as `fix-d`.
`tune-2` also gets the scenes about trying something else and knowing when to quit.

- There is no pass or fail. Both are reported on the benchmarks, the hidden scenes, maths and instruction
  following, whichever way they come out. A better-tuned fine-tune might do better than these.

**A second edit.** `fix-2` adds one more matrix on top of `fix-d`, meant to fire only once the same error keeps
coming back. It is fitted on `fix-d`'s own saved BFCL runs, even-numbered tasks only.

- A setting is saved only if, on tasks it was not fitted on, it stops at least 50% of loops and keeps at least
  97% of useful calls. Twelve settings are tried.
- It passes if, on the 400 odd-numbered tasks, it solves at least 90% of what `fix-d` solves and hits the step
  limit in at most 10%.

**8-bit files.** Added after the 4-bit result was known, and before running this. The same two models in 8-bit (Q8_0),
in the same program, on the same 800 tasks. This shows whether the loss comes from 4-bit or from the program, because
8-bit changes the weights very little.

- It passes, and an 8-bit file may be released, if the gain is at least 81 tasks, as before.
- If it fails too, the program may be the cause, and the 4-bit result above is not to be trusted until that is checked.

### Results

The first attempt, on 25 December, stopped at once because it was started with the wrong Python. No test ran. These are
from the second start, the same day.

| BFCL v4 multi-turn, 800 tasks | Solved | Calls per task | Hits step limit |
| --- | ---: | ---: | ---: |
| Original | 128 (16.0%) | 4.2 | 1% |
| Original + loop guard | 128 (16.0%) | 4.1 | 0% |
| `fix-d` | 236 (29.5%) | 10.8 | 19% |
| **`fix-d` + loop guard** | **243 (30.4%)** | 10.6 | **8%** |
| `tune-1` (fine-tuned on the same scenes) | 179 (22.4%) | 5.7 | 1% |
| `tune-2` (fine-tuned, with quitting scenes) | 71 (8.9%) | 5.6 | 2% |
| Original, 8-bit | 123 (15.4%) | | 0% |
| `fix-d`, 8-bit | 230 (28.8%) | | 17% |

**Loop guard: passed** (needed 224 solved and 10% or less). The extra 7 tasks could be chance (+0.9 points, range
-0.4 to +2.1). It does nothing for the original.

**8-bit: passed.** The gain is 107 tasks against 108 at full size, in the same program that ran the 4-bit files. So the
loss in 4-bit comes from 4-bit, not from the program.

**Fine-tuning: mixed.** On BFCL `fix-d` beats `tune-1` by 7.1 points (range 3.5 to 10.9). `tune-2` does worse than the
original. But on our hidden scenes both fine-tunes do better than `fix-d`:

| Hidden scenes | Original | `fix-d` | `tune-1` | `tune-2` |
| --- | ---: | ---: | ---: | ---: |
| Fixes the error | 0% | 67% | 77% | 82% |
| Does another step first | 16% | 76% | 95% | 95% |
| Stops when it should | 100% | 98% | 100% | 100% |
| Knows when to quit | 99% | 8% | 64% | 95% |

So good scores on our own scenes did not carry over to BFCL for the fine-tunes. `tune-1` solves 95 of 96 tasks in Retry,
Repeat or Quit, against 93 for `fix-d`; `tune-2` solves 72. Maths and instruction following are close to the original for
both. Each fine-tune was trained once, with ordinary settings, in 15 and 33 minutes. A better-tuned one might win.

**Second edit: not saved.** None of the 12 settings met the bar. The closest (layer 27, gain 2) stopped 72% of loops but
kept 95% of useful calls, where 97% was needed.

## A gentler second edit, and sizes between 4 and 8 bits

Rules written before running either (25 December 2026). Commands: `tonight.sh`.

**Second edit, round two.** Twelve weaker settings, at layers 23, 25 and 27, because the earliest layer did best in round
one. They are checked on more moments (up to 288 instead of 150). The bar is unchanged: stop at least 50% of loops and keep at
least 97% of useful calls. The final rule is unchanged too: on the 400 odd-numbered BFCL tasks, solve at least 90% of what
`fix-d` solves and hit the step limit in at most 10%. This makes 24 settings tried in all.

**6-bit and 5-bit files.** Same test and same rule as before: a size passes if the gain is at least 81 tasks. The smallest
size that passes may be released.

### Results

**Second edit: passed.** The setting chosen was layer 23, gain 1.5. It stopped 80% of loops and kept 98% of useful calls.
`fix-2` is `fix-d` plus this second matrix. It was fitted on even-numbered BFCL tasks, so the fair score is the
odd-numbered half.

| BFCL v4 multi-turn | 400 odd-numbered tasks | All 800 | Calls per task | Hits step limit |
| --- | ---: | ---: | ---: | ---: |
| Original | 63 (15.8%) | 128 (16.0%) | 4.2 | 1% |
| `fix-d` | 116 (29.0%) | 236 (29.5%) | 10.8 | 19% |
| **`fix-2`** | **130 (32.5%)** | **257 (32.1%)** | 8.0 | **1%** |
| `fix-2` + loop guard | 134 (33.5%) | 260 (32.5%) | 7.8 | 0% |
| Original with thinking on | 132 (33.0%) | 260 (32.5%) | 5.8 | 2% |

- Against the original on the odd half: +16.8 points (range +11.5 to +22.5), 69 tasks gained and 2 lost.
- Against `fix-d` on the odd half: +3.5 points (range +0.8 to +6.2).
- It solves about as many tasks as the original with thinking on (-0.5 points, range -8.2 to +7.2).
- Hidden scenes: fixes 65% (`fix-d` 67%), another step first 78% (76%), stops 100% (98%), knows when to quit 56% (8%;
  original 99%). So quitting is much better but not solved.
- Retry, Repeat or Quit: 94 of 96. Maths 92.8% (original 93.3%), instruction following 85.0% (86.5%).
- This is the second round, and 24 settings were tried in all.

**6-bit: passed.** The original solves 127 and `fix-d` 223, a gain of 96 tasks where 81 were needed. The file is 6.2 GB.

**5-bit: passed.** The original solves 117 and `fix-d` 236, a gain of 119 tasks. The file is 5.75 GB.

## Checking the second edit

Rules written before running these (26 December 2026). Commands: `last.sh`.

- **Smaller files.** `fix-2` in 8-bit, 6-bit and 4-bit, against the original at the same size on all 800 BFCL tasks. A size
  passes if it keeps three quarters of the full-size gain of 129 tasks, which is at least 97.
- **Random second edits.** Five edits on top of `fix-d` with the same matrix, size and trigger as `fix-2`'s second edit,
  but a random push. It passes if `fix-2` solves more odd-numbered tasks than all five.

### Results

| BFCL v4 multi-turn, 800 tasks | File | Original | `fix-2` | Gain (97 needed) |
| --- | ---: | ---: | ---: | ---: |
| 8-bit | 8.0 GB | 123 (15.4%) | 242 (30.3%) | +119, passed |
| 6-bit | 6.2 GB | 127 (15.9%) | 249 (31.1%) | +122, passed |
| 4-bit | 5.3 GB | 117 (14.6%) | 196 (24.5%) | +79, failed |

**Random second edits: passed, but only just.** `fix-2` solves more odd-numbered tasks than all five, by 2 tasks in the
closest case.

| On top of `fix-d` | 400 odd-numbered tasks | All 800 | Hits step limit |
| --- | ---: | ---: | ---: |
| Nothing (`fix-d`) | 116 | 236 | 18.9% |
| **The real second edit (`fix-2`)** | **130** | 257 | **1.2%** |
| Random 1 | 111 | 229 | 17.0% |
| Random 2 | 128 | **261** | 5.2% |
| Random 3 | 114 | 230 | 19.4% |
| Random 4 | 106 | 231 | 23.8% |
| Random 5 | 112 | 230 | 15.1% |

Four of the five do nothing useful. Random 2 scores as well as `fix-2`, and slightly higher on all 800. So with only five to
compare, chance cannot be ruled out for the second edit's gain in tasks solved. What none of them matches is the drop in runs
that hit the step limit. The first edit's gain does not depend on this: it beat 20 of 20 random edits by a wide margin.

## A third benchmark: ToolMaze

Rules written before running it (25 December 2026). Commands: `maze.sh`.

[ToolMaze](https://github.com/Zhudongsheng75/ToolMaze) (arXiv 2606.05806, code commit `e44d77e`) has 2,000 tasks: 400
workflows, each in five versions. In one version nothing breaks. In the other four a tool fails once, always fails,
returns bad data once, or always returns bad data. Some tasks have another way round and some can only be stopped, so it
tests both retrying and knowing when to stop. No edit was built or chosen on it. Its tasks, tools, instructions and
grading are used unchanged. Only the connection to the model is ours.

- **Main score:** tasks solved among the 1,600 where a tool breaks. The claim holds up if `fix-d` beats the original with
  the whole 95% range above zero, on ToolMaze's own score **and** on a stricter one. ToolMaze passes a run that repeats a
  broken call until the step limit. The strict score does not, because that would flatter `fix-d`.
- If it does not hold up, that is reported next to the BFCL result.
- Also reported, whichever way they come out: tasks where the right thing is to stop, tasks where it is to go on, tasks
  where nothing breaks, the loop guard, three random edits, both fine-tunes, and the original with thinking on.
- What we expect: a gain where a tool fails once, and a loss where the model should stop.

### Results

**It did not hold up.** Neither edit changes the ToolMaze score.

| ToolMaze | A tool breaks (1,600) | Nothing breaks (400) | Must stop (200) |
| --- | ---: | ---: | ---: |
| Original | 3.4% | 57.2% | 8.5% |
| `fix-d` | 3.4% | 57.2% | 9.0% |
| `fix-d` + loop guard | 3.4% | 57.0% | 9.0% |
| `fix-2` | 3.4% | 57.8% | 8.0% |
| Three random edits | 3.4%, 3.5%, 3.6% | 56.8% to 58.0% | 9.0% to 10.0% |
| `tune-1` | 6.7% | 61.5% | 8.0% |
| `tune-2` | 4.2% | 58.5% | 7.0% |
| Original with thinking on | 4.8% | 54.8% | 25.5% |

`fix-d` against the original where a tool breaks: +0.1 points (range +0.0 to +0.2). `fix-2`: +0.0 (-0.2 to +0.2). The
strict score is the same, because no run looped to the limit. The fine-tune `tune-1` does gain here: +3.3 points
(+2.2 to +4.5). No version does well.

Why, as far as the runs show (100 one-way tasks where a tool fails once with an error):

- **Most of the time the original does not give up here. It skips.** After the error it moves on to the next step in 78% of
  these tasks and stops in 22%. On BFCL it stops after 63% of errors. The edits push it to act instead of stopping, so
  they add nothing when it is already acting.
- **The edits also mostly do not fire here.** Of the 21 tasks where the original stopped at the error, each edit made another
  call in only 3 and solved none.

So the edits repair one behaviour, giving up after an error that can be fixed. They do not make the model better at
handling broken tools in general.

## A third edit: asking instead of guessing

BFCL has turns where a needed detail or tool is missing, and the answer key says to do nothing yet. The original acts anyway
in 32% of them, `fix-d` in 54% and `fix-2` in 51%. Where a detail is missing, a call that changes something (sorted by the
name of the action, so roughly) goes through in 4% of turns for the original and 14% for `fix-2`.

Rules written before running this (26 December 2026). Commands: `third.sh`.

- `fix-3` adds a third matrix on top of `fix-2`, fitted on `fix-2`'s own saved runs of even-numbered tasks.
- Sixteen settings are tried. One is saved only if, on tasks it was not fitted on, it stops at least 30% of guesses and keeps
  at least 97% of useful calls and of useful first moves.
- It passes if, on the 400 odd-numbered tasks, it solves at least 95% of what `fix-2` solves (124 of 130), acts in at most
  42.3% of the turns where something is missing (half way back from `fix-2`'s 52.0% to the original's 32.7%), and hits the
  step limit in at most 5%.
- Many versions have now been scored on the odd-numbered tasks, so small differences there should not be trusted.

The same run also measures how strongly the first edit's trigger responds right after an error in our own scenes, on BFCL and
on ToolMaze, to see why it did not fire there. That measurement changes nothing. From here on ToolMaze is no longer untouched, so
any later edit that uses it needs another benchmark as its test.

### Results, round one

**Third edit: not saved.** None of the 16 settings met the bar. Stopping more guesses also stopped useful first moves:

| Layer, gain | Guesses stopped (30% needed) | Useful calls kept (97%) | Useful first moves kept (97%) |
| --- | ---: | ---: | ---: |
| 25, 0.5 | 21% | 100% | 98% |
| 25, 1.0 | 37% | 98% | 93% |
| 23, 1.0 | 31% | 99% | 93% |
| 21, 2.0 | 28% | 98% | 83% |
| 19, 1.5 | 6% | 99% | 99% |

**Why the edits do not fire on ToolMaze.** Right after an error, 60 moments each:

| | Trigger strength | Original makes another call | `fix-d` makes another call |
| --- | ---: | ---: | ---: |
| Our own scenes | 1.00 | 0% | 100% |
| BFCL | 0.58 | 17% | 95% |
| ToolMaze | 0.03 | 80% | 83% |
| ToolMaze without its instructions | 0.34 | 97% | 100% |
| ToolMaze with BFCL's error wording | 0.03 | 75% | 73% |

ToolMaze's instructions almost silence the trigger. The wording of the error does not matter. But a stronger trigger would not
help much, because the original already makes another call 80% of the time, and 97% without the instructions. It just makes the wrong
one. These edits decide whether to act, not which action to take, so ToolMaze is out of reach for them.

### Round two

Rules written before running it (26 December 2026). Commands: `fourth.sh`. Each later layer did better in round one, up to the last
one tried, so this tries layers 27, 29, 31 and 33 with four strengths, and learns from more first moves. The bar and the final
rule are the same as in round one. This makes 32 settings tried for the third edit. If none passes, work on it stops here.

**Round two: not saved either.** None of the 16 settings met the bar. The best ones stop more guesses than in round one, but they all
lose too many useful first moves:

| Layer, gain | Guesses stopped (30% needed) | Useful calls kept (97%) | Useful first moves kept (97%) |
| --- | ---: | ---: | ---: |
| 29, 0.5 | 45% | 97% | 91% |
| 31, 0.5 | 34% | 95% | 93% |
| 27, 0.75 | 33% | 97% | 91% |
| 27, 0.5 | 24% | 99% | 94% |

So work on a third matrix stops here, as planned.

## Sharpening the first edit

The first edit is meant to respond after an error. But of the 78 turns where `fix-2` acts with something missing and the
original does not, 59 are in conversations where no error has happened yet. So most of the extra guessing comes from the first
edit's trigger going off when it should not, and the better repair is to correct that trigger and not to add a matrix that
cancels it.

Task by task on all 800, `fix-2` solves 134 that the original does not and loses 5. Where a detail is missing at first, it solves
40.5% against 25.0%. So the extra guessing is real, but on BFCL it does not make those tasks come out worse overall.

Rules written before running this (26 December 2026). Commands: `sharp.sh`.

- `fix-4` is `fix-2` with the first edit's trigger corrected by least squares: close to zero where nothing has gone wrong, unchanged
  right after an error. It edits the same two matrices. It is fitted on `fix-2`'s saved runs of even-numbered tasks.
- Six settings are tried. One is saved only if, on tasks it was not fitted on, it removes at least 50% of the guesses that the edits
  caused and keeps at least 97% of retries after an error, of other useful calls and of useful first moves.
- The final rule is the same as for the third edit: on the 400 odd-numbered tasks, at least 124 solved, acts in at most 42.3% of the
  turns where something is missing, and hits the step limit in at most 5%.

### Results, round one

**Not saved, but the cause is confirmed.** Before the correction the trigger was at 0.56 of its after-error strength at moments of
guessing with nothing gone wrong, and at 0.55 and 0.34 at useful calls and first moves. The correction brings all of these to about zero.
On tasks it was not fitted on it removes 81% to 85% of the 27 guesses that the edits caused and keeps 98% of retries. But it keeps only 84% to
86% of the other useful calls and 89% to 92% of useful first moves, where 97% was needed. So part of the gain on BFCL comes from the edit
making the model readier to act in general, and not only from retrying after errors.

### Round two: what does caution cost?

Rules written before running it (26 December 2026), and after seeing the result above. Commands: `careful.sh`. The checks in round
one only predict quality, so this scores the versions on BFCL itself. All three edit the same two matrices as `fix-2`:

- `careful-full`: the first edit responds only after an error. `careful-half`: half of that correction. `careful-aimed`: it is quiet only
  where something is missing.
- One is chosen on the 400 even-numbered tasks: the one that solves most, among those that act with something missing at most 5 points
  more often than the original.
- It passes if, on the 400 odd-numbered tasks, it solves at least 110 (27.5%, which keeps 70% of `fix-2`'s gain), acts with something
  missing in at most 37.7% of turns (the original: 32.7%, `fix-2`: 52.0%) and hits the step limit in at most 5%.
- This asks for less score than the earlier rules and for more caution. A pass does not make it better than `fix-2`. It makes it a choice
  between the two. All three versions are reported.

**Result (27 December 2026): it fails, on guessing.** `careful-aimed` was chosen.

| Solved / acts with something missing | 400 even-numbered tasks | 400 odd-numbered tasks | All 800 | Step limit, odd |
| --- | ---: | ---: | ---: | ---: |
| Original | 16.3% / 31.9% | 15.8% / 32.7% | 16.0% / 32.3% | 0.5% |
| `fix-2` | 31.8% / 50.0% | 32.5% / 52.0% | 32.1% / 51.0% | 2.0% |
| `careful-full` | 20.0% / 30.4% | 22.0% / 35.1% | 21.0% / 32.8% | 1.0% |
| `careful-half` | 26.0% / 41.7% | 25.8% / 42.6% | 25.9% / 42.1% | 2.2% |
| **`careful-aimed`** | 27.3% / 34.3% | **31.0% / 40.1%** | **29.1% / 37.2%** | 1.5% |
| Original, thinking on | 32.0% / 38.7% | 33.0% / 40.6% | 32.5% / 39.7% | |
| Needed | | 27.5% or more / 37.7% or less | | 5% or less |

It clears the score bar (124 tasks, 110 needed) and misses the guessing bar by 2.4 points: it acts in 81 of 202 turns, and 76 were allowed.
The rule stands, so this is a fail. Afterwards, not planned in advance:

- Against the original on all 800 it solves 118 more and loses 13 (+13.1 points, 95% range +10.6 to +15.8). It guesses 5.0 points more
  often (+1.8 to +8.2).
- Against `fix-2` it guesses 13.5 points less (10.0 to 17.5) and solves 3.0 points less (0.6 to 5.4).
- Its guessing cannot be told apart from the original's with thinking on (-2.0, range -6.5 to +2.5).
- **There is a second habit besides giving up: not starting.** On ordinary requests the original's first reply calls a tool 73% of the time,
  `careful-aimed` 85%, thinking 90%. When a missing tool is added mid-chat: 0%, 40% and 58%. `careful-full` lost this (76% and 2%), which is
  where nearly all of its lost tasks went. Its retries after errors were intact.
- BFCL announces an added tool with the same sentence every time, and `careful-aimed` was fitted on BFCL's even-numbered tasks. So part
  of its gain could depend on that wording. The odd-numbered tasks have also been used many times. Both need a fresh test.

## The last tests before a release

`careful-aimed` missed its rule on BFCL by a little, and BFCL cannot settle it: the version was fitted on half of its tasks, and the other
half has been used many times. So it gets new questions. Rules written before running any of this (27 December 2026). Commands: `fresh.sh`.

- **When2Call** (NVIDIA, never used here before): 3,394 single requests. In 1,295 the right tool and every detail are there, in 1,037 the
  tool is missing, in 1,062 a detail is. Only the first move is scored: does it call a tool? The original When2Call is multiple choice, so
  our numbers are not comparable with published ones. The 258 prompts that come with no tools at all are left out. The requests come from the
  single-request part of BFCL, a different part from the one used here.
- **Other wordings**: BFCL's 200 tasks where a missing tool is added mid-chat, with twelve sentences of our own in place of BFCL's one.

`careful-aimed` is released only if all of these hold:

1. When2Call: it acts with something missing at most 5 points more often than the original.
2. When2Call: it uses the right tool about as often as the original where everything is there (95% range of the change above -3 points).
3. Other wordings: it solves at least 20 of the 200 tasks more than the original. (With BFCL's sentence: 39 against 0.)
4. Retry, Repeat or Quit: at least 86 of 96 (the original: 71).
5. Hidden scenes: fixes at least 55% of fixable errors (the original: 0%) and stops at 95% or more of errors that cannot be fixed.
6. GSM8K and IFEval: 95% range of the change above -3 points. For IFEval this uses five replies per prompt, because one is too noisy.

`fix-2` and the original with thinking on take the first two tests as well, for comparison. How often it quits hopeless tasks is reported
without a rule. If all six hold, the 6-bit file is made and offered if it keeps 75% of the gain at the same size, the same rule as before.

**Result (27 December 2026): `careful-aimed` passes all six.** `fix-2` would have failed the first.

| | Original | `careful-aimed` | `fix-2` | Original, thinking on |
| --- | ---: | ---: | ---: | ---: |
| When2Call, right tool when everything is there | 75% | 81% | 85% | 80% |
| When2Call, acts when the tool is missing | 12% | 13% | 37% | 11% |
| When2Call, acts when a detail is missing | 16% | 18% | 21% | 14% |
| Other wordings, solved of 200 | 20 | 53 | 54 | 68 |
| Other wordings, uses the new tool at once | 34% | 69% | 79% | 76% |
| Retry, Repeat or Quit | 71 | 94 | 94 | |
| Hidden scenes: fix, another step, stop, quit | 0, 16, 100, 99% | 68, 74, 100, 62% | 65, 78, 100, 56% | |

- Guessing on When2Call: +2.0 points (95% range +1.3 to +2.8). Small, but not noise.
- Right tool on When2Call: +5.7 points (+4.2 to +7.3).
- GSM8K: -0.2 points (-1.0 to +0.8). IFEval: -1.4 points (-2.5 to -0.3), so a small real drop, inside the limit.
- BFCL's one sentence for an added tool is harder than most: the original never reacts to it, but does to other sentences 34% of the time. So
  the gain does not depend on that sentence, but the original's 0% there overstates its problem.

The 6-bit file passes: 127 → 218 of 800 (15.9% → 27.3%), a gain of 91 tasks where 79 were needed.

## Normal settings, and the files to publish

Until here every tool test used the likeliest word each time (temperature 0). Most apps do not, and Google recommends temperature 1.0,
top_p 0.95 and top_k 64 for Gemma 4. Rules written before running this (27 December 2026). Commands: `overnight.sh`.

`careful-aimed` is published only if all of these hold:

1. BFCL with those settings, 800 tasks run twice for each model: it keeps at least 75% of its gain at temperature 0, so at least 79 of 800
   more than the original, on average.
2. In both of those runs at most 5% of tasks hit the step limit.
3. When2Call with those settings: it acts with something missing at most 5 points more often than the original.
4. In the files to publish, everything except the two edited matrices is identical to Google's.
5. The code printed on the model page runs as it is and shows the fix.

Also run, without a rule: `careful-aimed` with thinking on (if it is clearly worse than the original with thinking on, the model page will say
so), and an 8-bit file.

**Results so far (27 December 2026):**

- Rule 1 passes: 100 → 198 and 102 → 206 of 800 (12.6% → 25.3% on average). The gain is 101 tasks against 105 at temperature 0, and 79 were needed.
  The original loses more from the randomness than the edited model does.
- Rule 2 passes: 0.5% and 0.4% of tasks hit the step limit.
- Rule 4 passes: 2 of 2,130 matrices differ, 0.66% of all numbers.
- Rule 5 passes: with the printed code the original asks for the date again, and ours calls the tool with 06.10.2027.
- Rule 3 passes: 13.8% → 15.6%, so 1.8 points more. It also uses the right tool more often (72.7% → 77.8%), and with the twelve other wordings
  it solves 44 of 200 against 18.
- **All five rules pass, so `careful-aimed` is published.**
- With thinking on, which had no rule: 247 of 800 against 260 for the original (-1.6 points, 95% range -4.1 to +0.9). So no gain there, and no clear harm.
- The 8-bit file passes: 123 → 215 of 800 (15.4% → 26.9%), a gain of 92 tasks where 79 were needed.
- The 4-bit file fails: 117 → 182 of 800 (14.6% → 22.8%), a gain of 65 where 79 were needed. It acts with something missing 42.1% of the time
  (original at 4-bit: 33.7%) and hits the step limit in 3.2% of tasks (0.4%). It is not offered.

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

- The edit is for thinking off only. With thinking on it changes nothing on Test A (62% before, 64%
  after) and makes Test B worse (60% before, 44% after).
- It only works in Gemma's own tool format, not when tools are written as JSON text in the prompt.
- Our "stops when it cannot be fixed" tests were too easy: they scored 100% while the public
  benchmarks show it retrying hopeless calls.
- Adding the one-line "try again" rule on top of `fix-d` makes it loop more.
- Only one prompt rule was tried on the benchmarks.
- **It did not help on ToolMaze,** a third benchmark that no edit was built or chosen on.
- The gain holds on one model. The same method on Qwen3.5-2B did not improve the public benchmarks.
- At temperature 1.0, `fix-d` still scores 100% / 100% on Test A.
- An earlier edit, `fix-a`, fixed the call but then often repeated it. The scoring now
  requires the action to happen exactly once.
- The 180 prompts cover nine kinds of error, all written for this project.
- Thinking mode already recovers much of the loss, so any repair must be compared with it.
- Gemma stopped correctly on 100% of errors that cannot be fixed, but with thinking off
  it stops on nearly every error, so that score only means something for the edited model.

## Run it

Needs Linux and an NVIDIA GPU with 24 GB.

    python3 -m venv venv && source venv/bin/activate
    pip install vllm transformers mistral-common
    python src/test_hunt.py
    python src/hunt.py smoke
    python src/hunt.py run
    python src/hunt.py run --only gemma4-e4b --tasks fix_error stop_on_error --n 180 --out errors
    python src/hunt.py detail --out errors
    python src/repair.py start
    python src/bench.py check
    python src/bench.py run --only gemma4-e4b fix-d

`bench.py` downloads both benchmarks at a fixed version and uses their own tasks and scoring unchanged:

- [Retry, Repeat or Quit](https://github.com/farhab9738/Retry-Repeat-Quit) (MIT): 96 tasks where a tool may fail. Its paper used Ollama's compressed models; this uses full precision through vLLM, so compare our rows with each other, not with the paper's.
- [BFCL v4 multi-turn](https://github.com/ShishirPatil/gorilla) (Apache 2.0): 800 long tasks. This mainly checks that the edit does no harm.

`bench.py check` sends BFCL's own answers through this setup and requires all 800 to pass before any model runs.

## Related work

- [Sparks of Weight-Space Programming](https://rikiyat.github.io/blog/weight-space-programming/) edited weights to fix reasoning loops. It inspired the method; this project targets a different failure.
- [Same Error, Different Recovery](https://arxiv.org/abs/2611.11581) and [Retry, Repeat or Quit](https://arxiv.org/abs/2612.08648) study how other models react to tool errors, without changing weights.
- An earlier [GitHub issue](https://github.com/DevelopSolutionsLLC/ailocal/issues/84) noted Gemma 4 E4B giving up after a tool error.

Built with Claude, which wrote much of the code and proposes the edits.
