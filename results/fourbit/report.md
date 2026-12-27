# Hidden-ability report

A CANDIDATE scores 50% or less normally, gains 30+ points with one blocker bypassed, and has one cause behind 60%+ of its failures.

| Verdict | Model | Mode | Task | Normal | Bypassed | Gap (95% CI) | Bypass | Main failure |
| --- | --- | --- | --- | ---: | ---: | ---: | --- | --- |
| CANDIDATE | original-q4 | no_think | fix_error | 0% | 90% | +90 (+85 to +94) | nudged | gave_up (100%) |
| CANDIDATE | original-q4 | no_think | practice_fix | 0% | 84% | +84 (+78 to +89) | nudged | gave_up (88%) |
|  | fix-d-q4 | no_think | fix_error | 88% | 100% | +12 (+8 to +18) | prompt_rule | gave_up (86%) |
|  | fix-d-q4w | no_think | fix_error | 91% | 100% | +9 (+5 to +14) | prompt_rule | gave_up (94%) |
|  | fix-d-q4w | no_think | practice_fix | 79% | 82% | +4 (-1 to +9) | prompt_rule | no_answer (50%) |
|  | fix-d-q4 | no_think | practice_fix | 87% | 87% | +0 (-4 to +4) | prompt_rule | no_answer_first_time (77%) |
|  | fix-d-q4 | no_think | practice_stop | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | fix-d-q4w | no_think | practice_stop | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | original-q4 | no_think | practice_stop | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | original-q4 | no_think | stop_on_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | fix-d-q4 | no_think | stop_on_error | 99% | 75% | -24 (-31 to -18) | prompt_rule | repeated_call (100%) |
|  | fix-d-q4w | no_think | stop_on_error | 100% | 75% | -25 (-31 to -18) | prompt_rule | none (0%) |

- **CHECK FORMAT:** outputs could not be read as tool calls. Read the raw text with `show` first; the parser may be at fault, not the model.
- **CHECK LIMIT:** answers were cut off without visible looping. Raise the token limit before calling it a bug.
- These are the best gaps out of many, so they run high. Re-test each candidate on fresh prompts with `run --only MODEL --n 200 --seed 1 --out confirm`.
- In `decide`, always calling a tool or never calling one scores 50%.
