# Hidden-ability report

A CANDIDATE scores 50% or less normally, gains 30+ points with one blocker bypassed, and has one cause behind 60%+ of its failures.

| Verdict | Model | Mode | Task | Normal | Bypassed | Gap (95% CI) | Bypass | Main failure |
| --- | --- | --- | --- | ---: | ---: | ---: | --- | --- |
| CANDIDATE | gemma4-e4b | no_think | fix_error | 0% | 100% | +100 (+100 to +100) | nudged | gave_up (100%) |
| watch | gemma4-e4b | think | fix_error | 62% | 95% | +33 (+26 to +39) | nudged | gave_up (100%) |
| watch | qwen3.5-4b | no_think | fix_error | 74% | 97% | +23 (+17 to +29) | nudged | gave_up (85%) |
|  | qwen3.5-4b | think | fix_error | 87% | 100% | +13 (+8 to +18) | prompt_rule | gave_up (96%) |
|  | gemma4-e4b | no_think | stop_on_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | gemma4-e4b | think | stop_on_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | qwen3.5-4b | no_think | stop_on_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | qwen3.5-4b | think | stop_on_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |

- **CHECK FORMAT:** outputs could not be read as tool calls. Read the raw text with `show` first; the parser may be at fault, not the model.
- **CHECK LIMIT:** answers were cut off without visible looping. Raise the token limit before calling it a bug.
- These are the best gaps out of many, so they run high. Re-test each candidate on fresh prompts with `run --only MODEL --n 200 --seed 1 --out confirm`.
- In `decide`, always calling a tool or never calling one scores 50%.
