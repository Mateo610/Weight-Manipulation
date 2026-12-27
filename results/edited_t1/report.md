# Hidden-ability report

A CANDIDATE scores 50% or less normally, gains 30+ points with one blocker bypassed, and has one cause behind 60%+ of its failures.

| Verdict | Model | Mode | Task | Normal | Bypassed | Gap (95% CI) | Bypass | Main failure |
| --- | --- | --- | --- | ---: | ---: | ---: | --- | --- |
| watch | fix-b | think | fix_error | 64% | 100% | +36 (+29 to +43) | thinking_off | gave_up (98%) |
| watch | fix-c | think | fix_error | 64% | 96% | +32 (+26 to +39) | thinking_off | gave_up (100%) |
|  | fix-c | no_think | fix_error | 96% | 100% | +4 (+1 to +7) | prompt_rule | gave_up (100%) |
|  | fix-b | no_think | fix_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | fix-b | think | stop_on_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | fix-c | think | stop_on_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | fix-b | no_think | stop_on_error | 86% | 75% | -11 (-15 to -6) | prompt_rule | repeated_call (100%) |
|  | fix-c | no_think | stop_on_error | 100% | 75% | -25 (-32 to -19) | prompt_rule | none (0%) |

- **CHECK FORMAT:** outputs could not be read as tool calls. Read the raw text with `show` first; the parser may be at fault, not the model.
- **CHECK LIMIT:** answers were cut off without visible looping. Raise the token limit before calling it a bug.
- These are the best gaps out of many, so they run high. Re-test each candidate on fresh prompts with `run --only MODEL --n 200 --seed 1 --out confirm`.
- In `decide`, always calling a tool or never calling one scores 50%.
