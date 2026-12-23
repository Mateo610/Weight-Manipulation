# Hidden-ability report

A CANDIDATE scores 50% or less normally, gains 30+ points with one blocker bypassed, and has one cause behind 60%+ of its failures.

| Verdict | Model | Mode | Task | Normal | Bypassed | Gap (95% CI) | Bypass | Main failure |
| --- | --- | --- | --- | ---: | ---: | ---: | --- | --- |
| CANDIDATE | fix-b | think | practice_fix | 46% | 82% | +35 (+28 to +43) | nudged | gave_up (84%) |
| CANDIDATE | fix-c | think | practice_fix | 46% | 81% | +35 (+26 to +43) | prompt_rule | gave_up (82%) |
|  | fix-c | no_think | practice_fix | 51% | 63% | +12 (+6 to +18) | prompt_rule | no_answer (59%) |
|  | fix-b | no_think | practice_fix | 41% | 51% | +11 (+6 to +16) | prompt_rule | repeated_after_fix (47%) |
| CHECK FORMAT | fix-b | think | practice_stop | 98% | 99% | +2 (+0 to +4) | thinking_off | malformed (100%) |
| CHECK FORMAT | fix-c | think | practice_stop | 98% | 99% | +2 (+0 to +4) | thinking_off | malformed (100%) |
| CHECK FORMAT | fix-c | no_think | practice_stop | 99% | 97% | -2 (-5 to -1) | prompt_rule | malformed (100%) |
| CHECK FORMAT | fix-b | no_think | practice_stop | 99% | 76% | -23 (-29 to -17) | prompt_rule | malformed (100%) |

- **CHECK FORMAT:** outputs could not be read as tool calls. Read the raw text with `show` first; the parser may be at fault, not the model.
- **CHECK LIMIT:** answers were cut off without visible looping. Raise the token limit before calling it a bug.
- These are the best gaps out of many, so they run high. Re-test each candidate on fresh prompts with `run --only MODEL --n 200 --seed 1 --out confirm`.
- In `decide`, always calling a tool or never calling one scores 50%.
