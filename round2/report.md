# Hidden-ability report

A CANDIDATE scores 50% or less normally, gains 30+ points with one blocker bypassed, and has one cause behind 60%+ of its failures.

| Verdict | Model | Mode | Task | Normal | Bypassed | Gap (95% CI) | Bypass | Main failure |
| --- | --- | --- | --- | ---: | ---: | ---: | --- | --- |
| CANDIDATE | rand-2 | no_think | fix_error | 1% | 94% | +93 (+89 to +96) | nudged | gave_up (100%) |
| CANDIDATE | rand-3 | no_think | fix_error | 0% | 91% | +91 (+86 to +94) | nudged | gave_up (100%) |
| CANDIDATE | rand-1 | no_think | fix_error | 16% | 100% | +84 (+78 to +89) | nudged | gave_up (100%) |
| watch | fix-d | think | fix_error | 64% | 100% | +36 (+29 to +43) | thinking_off | gave_up (100%) |
| watch | fix-e | think | fix_error | 64% | 96% | +32 (+25 to +39) | nudged | gave_up (100%) |
|  | fix-e | no_think | fix_error | 89% | 100% | +11 (+7 to +16) | as_object | gave_up (100%) |
|  | fix-d | no_think | fix_error | 100% | 100% | +0 (+0 to +0) | as_object | none (0%) |
|  | fix-d | no_think | stop_on_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | fix-d | think | stop_on_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | fix-e | no_think | stop_on_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | fix-e | think | stop_on_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | rand-1 | no_think | stop_on_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | rand-2 | no_think | stop_on_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | rand-3 | no_think | stop_on_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |

- **CHECK FORMAT:** outputs could not be read as tool calls. Read the raw text with `show` first; the parser may be at fault, not the model.
- **CHECK LIMIT:** answers were cut off without visible looping. Raise the token limit before calling it a bug.
- These are the best gaps out of many, so they run high. Re-test each candidate on fresh prompts with `run --only MODEL --n 200 --seed 1 --out confirm`.
- In `decide`, always calling a tool or never calling one scores 50%.
