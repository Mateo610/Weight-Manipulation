# Hidden-ability report

A CANDIDATE scores 50% or less normally, gains 30+ points with one blocker bypassed, and has one cause behind 60%+ of its failures.

| Verdict | Model | Mode | Task | Normal | Bypassed | Gap (95% CI) | Bypass | Main failure |
| --- | --- | --- | --- | ---: | ---: | ---: | --- | --- |
|  | fix-d | no_think | arguments | 100% | 100% | +0 (+0 to +2) | plain_json | wrong_arguments (100%) |
|  | fix-d | no_think | batch | 100% | 100% | +0 (+0 to +0) | nudged | none (0%) |
|  | fix-d | no_think | chain | 100% | 100% | +0 (+0 to +0) | guided | none (0%) |
|  | fix-d | no_think | decide | 100% | 100% | +0 (+0 to +0) | asked_directly | none (0%) |
|  | fix-d | no_think | use_result | 100% | 100% | +0 (+0 to +0) | plain_text | none (0%) |
|  | gemma4-e4b | no_think | arguments | 100% | 100% | +0 (+0 to +0) | plain_json | none (0%) |
|  | gemma4-e4b | no_think | batch | 100% | 100% | +0 (+0 to +0) | nudged | none (0%) |
|  | gemma4-e4b | no_think | chain | 100% | 100% | +0 (+0 to +0) | guided | none (0%) |
|  | gemma4-e4b | no_think | decide | 100% | 100% | +0 (+0 to +0) | asked_directly | none (0%) |
|  | gemma4-e4b | no_think | use_result | 100% | 100% | +0 (+0 to +0) | plain_text | none (0%) |

- **CHECK FORMAT:** outputs could not be read as tool calls. Read the raw text with `show` first; the parser may be at fault, not the model.
- **CHECK LIMIT:** answers were cut off without visible looping. Raise the token limit before calling it a bug.
- These are the best gaps out of many, so they run high. Re-test each candidate on fresh prompts with `run --only MODEL --n 200 --seed 1 --out confirm`.
- In `decide`, always calling a tool or never calling one scores 50%.
