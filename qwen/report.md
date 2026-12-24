# Hidden-ability report

A CANDIDATE scores 50% or less normally, gains 30+ points with one blocker bypassed, and has one cause behind 60%+ of its failures.

| Verdict | Model | Mode | Task | Normal | Bypassed | Gap (95% CI) | Bypass | Main failure |
| --- | --- | --- | --- | ---: | ---: | ---: | --- | --- |
| CANDIDATE | qwen3.5-2b | no_think | fix_error | 12% | 92% | +81 (+74 to +86) | nudged | gave_up (100%) |
| CANDIDATE | qwen-rand-1 | no_think | fix_error | 4% | 80% | +76 (+69 to +82) | nudged | gave_up (100%) |
| CANDIDATE | qwen-rand-2 | no_think | fix_error | 24% | 93% | +69 (+62 to +76) | nudged | gave_up (100%) |
| CANDIDATE | qwen-rand-3 | no_think | fix_error | 34% | 94% | +60 (+52 to +67) | nudged | gave_up (100%) |
| CANDIDATE | qwen-rand-2 | no_think | practice_fix | 43% | 85% | +42 (+35 to +50) | nudged | gave_up (94%) |
| CANDIDATE | qwen-rand-1 | no_think | practice_fix | 39% | 80% | +41 (+34 to +48) | nudged | gave_up (93%) |
| CANDIDATE | qwen3.5-2b | no_think | practice_fix | 42% | 82% | +41 (+34 to +48) | nudged | gave_up (91%) |
| watch | qwen-rand-3 | no_think | practice_fix | 68% | 92% | +24 (+17 to +30) | nudged | gave_up (76%) |
|  | qwen-fix | no_think | fix_error | 86% | 96% | +10 (+5 to +15) | prompt_rule | gave_up (83%) |
|  | qwen-rand-2 | no_think | practice_step | 90% | 99% | +9 (+5 to +14) | prompt_rule | gave_up (100%) |
|  | qwen-rand-3 | no_think | practice_step | 89% | 99% | +9 (+5 to +14) | prompt_rule | gave_up (100%) |
|  | qwen3.5-2b | no_think | practice_step | 90% | 99% | +9 (+5 to +14) | prompt_rule | gave_up (100%) |
|  | qwen-rand-1 | no_think | practice_step | 89% | 98% | +8 (+5 to +12) | prompt_rule | gave_up (100%) |
|  | qwen-fix | no_think | practice_fix | 86% | 92% | +5 (+2 to +9) | nudged | wrong_fix (43%) |
|  | qwen-fix | no_think | practice_step | 99% | 100% | +1 (+0 to +2) | prompt_rule | gave_up (100%) |
|  | qwen-fix | no_think | practice_stop | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | qwen-fix | no_think | stop_on_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | qwen-rand-1 | no_think | practice_stop | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | qwen-rand-1 | no_think | stop_on_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | qwen-rand-2 | no_think | practice_stop | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | qwen-rand-2 | no_think | stop_on_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | qwen-rand-3 | no_think | practice_stop | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | qwen-rand-3 | no_think | stop_on_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | qwen3.5-2b | no_think | practice_stop | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | qwen3.5-2b | no_think | stop_on_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | qwen-fix | no_think | practice_quit | 46% | 44% | -2 (-6 to +1) | prompt_rule | repeated_call (80%) |
|  | qwen-rand-3 | no_think | practice_quit | 65% | 56% | -9 (-13 to -5) | prompt_rule | repeated_call (77%) |
|  | qwen-rand-1 | no_think | practice_quit | 81% | 55% | -26 (-32 to -19) | prompt_rule | repeated_call (82%) |
|  | qwen-rand-2 | no_think | practice_quit | 80% | 54% | -26 (-33 to -20) | prompt_rule | repeated_call (79%) |
|  | qwen3.5-2b | no_think | practice_quit | 79% | 52% | -26 (-34 to -20) | prompt_rule | repeated_call (83%) |

- **CHECK FORMAT:** outputs could not be read as tool calls. Read the raw text with `show` first; the parser may be at fault, not the model.
- **CHECK LIMIT:** answers were cut off without visible looping. Raise the token limit before calling it a bug.
- These are the best gaps out of many, so they run high. Re-test each candidate on fresh prompts with `run --only MODEL --n 200 --seed 1 --out confirm`.
- In `decide`, always calling a tool or never calling one scores 50%.
