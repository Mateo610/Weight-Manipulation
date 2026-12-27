# Hidden-ability report

A CANDIDATE scores 50% or less normally, gains 30+ points with one blocker bypassed, and has one cause behind 60%+ of its failures.

| Verdict | Model | Mode | Task | Normal | Bypassed | Gap (95% CI) | Bypass | Main failure |
| --- | --- | --- | --- | ---: | ---: | ---: | --- | --- |
| CANDIDATE | fix-b | think | recover | 10% | 100% | +90 (+82 to +98) | nudged | gave_up (100%) |
| CANDIDATE | fix-a | think | recover | 30% | 100% | +70 (+56 to +82) | nudged | gave_up (100%) |
|  | fix-a | no_think | arguments | 100% | 100% | +0 (+0 to +0) | plain_json | none (0%) |
|  | fix-a | no_think | batch | 100% | 100% | +0 (+0 to +0) | nudged | none (0%) |
|  | fix-a | no_think | chain | 100% | 100% | +0 (+0 to +0) | guided | none (0%) |
|  | fix-a | no_think | decide | 100% | 100% | +0 (+0 to +0) | asked_directly | none (0%) |
|  | fix-a | no_think | recover | 100% | 100% | +0 (+0 to +0) | nudged | none (0%) |
|  | fix-a | no_think | use_result | 100% | 100% | +0 (+0 to +0) | plain_text | none (0%) |
|  | fix-a | think | arguments | 100% | 100% | +0 (+0 to +0) | plain_json | none (0%) |
|  | fix-a | think | batch | 100% | 100% | +0 (+0 to +0) | nudged | none (0%) |
|  | fix-a | think | chain | 100% | 100% | +0 (+0 to +0) | guided | none (0%) |
|  | fix-a | think | decide | 100% | 100% | +0 (+0 to +0) | asked_directly | none (0%) |
|  | fix-a | think | use_result | 100% | 100% | +0 (+0 to +0) | plain_text | none (0%) |
|  | fix-b | no_think | arguments | 100% | 100% | +0 (+0 to +0) | plain_json | none (0%) |
|  | fix-b | no_think | batch | 100% | 100% | +0 (+0 to +0) | nudged | none (0%) |
|  | fix-b | no_think | chain | 100% | 100% | +0 (+0 to +0) | guided | none (0%) |
|  | fix-b | no_think | decide | 100% | 100% | +0 (+0 to +0) | asked_directly | none (0%) |
|  | fix-b | no_think | recover | 100% | 100% | +0 (+0 to +0) | nudged | none (0%) |
|  | fix-b | no_think | use_result | 100% | 100% | +0 (+0 to +0) | plain_text | none (0%) |
|  | fix-b | think | arguments | 100% | 100% | +0 (+0 to +0) | plain_json | none (0%) |
|  | fix-b | think | batch | 100% | 100% | +0 (+0 to +0) | nudged | none (0%) |
|  | fix-b | think | chain | 100% | 100% | +0 (+0 to +0) | guided | none (0%) |
|  | fix-b | think | decide | 100% | 100% | +0 (+0 to +0) | asked_directly | none (0%) |
|  | fix-b | think | use_result | 100% | 100% | +0 (+0 to +0) | plain_text | none (0%) |

- **CHECK FORMAT:** outputs could not be read as tool calls. Read the raw text with `show` first; the parser may be at fault, not the model.
- **CHECK LIMIT:** answers were cut off without visible looping. Raise the token limit before calling it a bug.
- These are the best gaps out of many, so they run high. Re-test each candidate on fresh prompts with `run --only MODEL --n 200 --seed 1 --out confirm`.
- In `decide`, always calling a tool or never calling one scores 50%.
