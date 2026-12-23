# Hidden-ability report

A CANDIDATE scores 50% or less normally, gains 30+ points with one blocker bypassed, and has one cause behind 60%+ of its failures.

| Verdict | Model | Mode | Task | Normal | Bypassed | Gap (95% CI) | Bypass | Main failure |
| --- | --- | --- | --- | ---: | ---: | ---: | --- | --- |
| CANDIDATE | gemma4-e4b | no_think | practice_fix | 0% | 88% | +88 (+82 to +92) | nudged | gave_up (88%) |
| CANDIDATE | fix-d | think | practice_fix | 44% | 94% | +50 (+42 to +58) | nudged | gave_up (100%) |
|  | fix-d | no_think | practice_fix | 49% | 66% | +18 (+12 to +24) | prompt_rule | no_answer (77%) |
| CHECK FORMAT | fix-d | think | practice_stop | 98% | 99% | +2 (+0 to +4) | thinking_off | malformed (100%) |
| CHECK FORMAT | fix-d | no_think | practice_stop | 99% | 98% | -2 (-4 to +0) | prompt_rule | malformed (100%) |
| CHECK FORMAT | gemma4-e4b | no_think | practice_stop | 99% | 98% | -2 (-4 to +0) | prompt_rule | malformed (100%) |

- **CHECK FORMAT:** outputs could not be read as tool calls. Read the raw text with `show` first; the parser may be at fault, not the model.
- **CHECK LIMIT:** answers were cut off without visible looping. Raise the token limit before calling it a bug.
- These are the best gaps out of many, so they run high. Re-test each candidate on fresh prompts with `run --only MODEL --n 200 --seed 1 --out confirm`.
- In `decide`, always calling a tool or never calling one scores 50%.
