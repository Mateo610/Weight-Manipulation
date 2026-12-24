# Hidden-ability report

A CANDIDATE scores 50% or less normally, gains 30+ points with one blocker bypassed, and has one cause behind 60%+ of its failures.

| Verdict | Model | Mode | Task | Normal | Bypassed | Gap (95% CI) | Bypass | Main failure |
| --- | --- | --- | --- | ---: | ---: | ---: | --- | --- |
| CANDIDATE | gemma4-e4b | no_think | practice_fix | 0% | 88% | +88 (+82 to +92) | nudged | gave_up (88%) |
| CANDIDATE | gemma4-e4b | no_think | practice_step | 20% | 81% | +61 (+54 to +68) | prompt_rule | gave_up (76%) |
| watch | fix-h | no_think | practice_fix | 49% | 71% | +22 (+16 to +28) | prompt_rule | no_answer (77%) |
|  | fix-i | no_think | practice_fix | 49% | 68% | +19 (+14 to +25) | prompt_rule | no_answer (77%) |
|  | fix-d | no_think | practice_fix | 49% | 68% | +18 (+13 to +24) | prompt_rule | no_answer (77%) |
|  | fix-h | no_think | practice_quit | 75% | 92% | +17 (+12 to +23) | prompt_rule | no_answer (60%) |
|  | fix-h | no_think | practice_step | 59% | 72% | +14 (+9 to +19) | prompt_rule | no_answer (100%) |
|  | fix-d | no_think | practice_step | 58% | 70% | +12 (+7 to +16) | prompt_rule | no_answer (100%) |
|  | fix-d | no_think | practice_quit | 15% | 23% | +8 (+4 to +13) | prompt_rule | repeated_call (58%) |
|  | fix-i | no_think | practice_step | 66% | 75% | +8 (+4 to +12) | prompt_rule | no_answer (100%) |
|  | fix-i | no_think | practice_quit | 51% | 52% | +1 (-2 to +4) | prompt_rule | repeated_call (71%) |
| CHECK FORMAT | fix-d | no_think | practice_stop | 99% | 98% | -2 (-4 to +0) | prompt_rule | malformed (100%) |
| CHECK FORMAT | fix-i | no_think | practice_stop | 99% | 98% | -2 (-4 to +0) | prompt_rule | malformed (100%) |
| CHECK FORMAT | gemma4-e4b | no_think | practice_stop | 99% | 98% | -2 (-4 to +0) | prompt_rule | malformed (100%) |
| CHECK FORMAT | fix-h | no_think | practice_stop | 99% | 95% | -4 (-7 to -1) | prompt_rule | malformed (100%) |
|  | gemma4-e4b | no_think | practice_quit | 100% | 86% | -14 (-19 to -9) | prompt_rule | none (0%) |

- **CHECK FORMAT:** outputs could not be read as tool calls. Read the raw text with `show` first; the parser may be at fault, not the model.
- **CHECK LIMIT:** answers were cut off without visible looping. Raise the token limit before calling it a bug.
- These are the best gaps out of many, so they run high. Re-test each candidate on fresh prompts with `run --only MODEL --n 200 --seed 1 --out confirm`.
- In `decide`, always calling a tool or never calling one scores 50%.
