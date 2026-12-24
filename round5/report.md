# Hidden-ability report

A CANDIDATE scores 50% or less normally, gains 30+ points with one blocker bypassed, and has one cause behind 60%+ of its failures.

| Verdict | Model | Mode | Task | Normal | Bypassed | Gap (95% CI) | Bypass | Main failure |
| --- | --- | --- | --- | ---: | ---: | ---: | --- | --- |
| CANDIDATE | gemma4-e4b | no_think | practice_fix | 0% | 88% | +88 (+83 to +93) | nudged | gave_up (88%) |
|  | fix-d | no_think | practice_fix | 49% | 68% | +19 (+13 to +25) | prompt_rule | no_answer (77%) |
|  | fix-f | no_think | practice_fix | 50% | 69% | +19 (+13 to +25) | prompt_rule | no_answer (76%) |
|  | fix-g | no_think | practice_fix | 49% | 68% | +19 (+13 to +25) | prompt_rule | no_answer (77%) |
|  | fix-d | no_think | practice_quit | 14% | 22% | +8 (+4 to +14) | prompt_rule | repeated_call (58%) |
| CHECK FORMAT | fix-d | no_think | practice_stop | 99% | 98% | -2 (-4 to +0) | prompt_rule | malformed (100%) |
|  | fix-f | no_think | practice_quit | 64% | 62% | -2 (-5 to +1) | prompt_rule | repeated_call (59%) |
| CHECK FORMAT | fix-f | no_think | practice_stop | 99% | 98% | -2 (-4 to +0) | prompt_rule | malformed (100%) |
| CHECK FORMAT | fix-g | no_think | practice_stop | 99% | 98% | -2 (-4 to +0) | prompt_rule | malformed (100%) |
| CHECK FORMAT | gemma4-e4b | no_think | practice_stop | 99% | 98% | -2 (-4 to +0) | prompt_rule | malformed (100%) |
|  | fix-g | no_think | practice_quit | 64% | 61% | -3 (-6 to -1) | prompt_rule | repeated_call (59%) |
|  | gemma4-e4b | no_think | practice_quit | 100% | 86% | -14 (-19 to -9) | prompt_rule | none (0%) |

- **CHECK FORMAT:** outputs could not be read as tool calls. Read the raw text with `show` first; the parser may be at fault, not the model.
- **CHECK LIMIT:** answers were cut off without visible looping. Raise the token limit before calling it a bug.
- These are the best gaps out of many, so they run high. Re-test each candidate on fresh prompts with `run --only MODEL --n 200 --seed 1 --out confirm`.
- In `decide`, always calling a tool or never calling one scores 50%.
