# Hidden-ability report

A CANDIDATE scores 50% or less normally, gains 30+ points with one blocker bypassed, and has one cause behind 60%+ of its failures.

| Verdict | Model | Mode | Task | Normal | Bypassed | Gap (95% CI) | Bypass | Main failure |
| --- | --- | --- | --- | ---: | ---: | ---: | --- | --- |
| CANDIDATE | gemma4-e4b | no_think | practice_fix | 0% | 82% | +82 (+76 to +87) | nudged | gave_up (82%) |
| watch | gemma4-e4b | think | practice_fix | 60% | 94% | +34 (+27 to +41) | nudged | gave_up (100%) |
| CHECK FORMAT | gemma4-e4b | think | practice_stop | 98% | 99% | +2 (+0 to +4) | thinking_off | malformed (100%) |
| CHECK FORMAT | gemma4-e4b | no_think | practice_stop | 99% | 98% | -2 (-4 to +0) | prompt_rule | malformed (100%) |

- **CHECK FORMAT:** outputs could not be read as tool calls. Read the raw text with `show` first; the parser may be at fault, not the model.
- **CHECK LIMIT:** answers were cut off without visible looping. Raise the token limit before calling it a bug.
- These are the best gaps out of many, so they run high. Re-test each candidate on fresh prompts with `run --only MODEL --n 200 --seed 1 --out confirm`.
- In `decide`, always calling a tool or never calling one scores 50%.
