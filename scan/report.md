# Hidden-ability report

A CANDIDATE scores 50% or less normally, gains 30+ points with one blocker bypassed, and has one cause behind 60%+ of its failures.

| Verdict | Model | Mode | Task | Normal | Bypassed | Gap (95% CI) | Bypass | Main failure |
| --- | --- | --- | --- | ---: | ---: | ---: | --- | --- |
| CANDIDATE | qwen3.5-2b | no_think | fix_error | 11% | 93% | +82 (+74 to +90) | nudged | gave_up (100%) |
| CANDIDATE | gemma4-e2b | no_think | fix_error | 0% | 81% | +81 (+72 to +89) | nudged | gave_up (100%) |
| CANDIDATE | minicpm5-2b | no_think | fix_error | 30% | 69% | +39 (+29 to +49) | nudged | gave_up (90%) |
| watch | qwen3.5-9b | no_think | fix_error | 64% | 100% | +36 (+26 to +46) | nudged | gave_up (100%) |
| watch | qwen3.5-4b | no_think | fix_error | 72% | 94% | +22 (+14 to +31) | prompt_rule | gave_up (80%) |
| watch | minicpm5-2b | no_think | practice_step | 58% | 79% | +21 (+12 to +30) | prompt_rule | gave_up (97%) |
|  | granite4.2-3b | no_think | fix_error | 64% | 83% | +19 (+9 to +29) | nudged | gave_up (78%) |
|  | granite4.2-8b | no_think | fix_error | 80% | 99% | +19 (+11 to +28) | nudged | gave_up (94%) |
|  | nemotron3-4b | no_think | fix_error | 87% | 98% | +11 (+6 to +18) | nudged | gave_up (83%) |
|  | qwen3.5-2b | no_think | practice_step | 89% | 100% | +11 (+6 to +18) | prompt_rule | gave_up (100%) |
|  | granite4.2-3b | no_think | practice_step | 76% | 84% | +9 (+3 to +16) | prompt_rule | never_called (100%) |
|  | gemma4-e2b | no_think | practice_step | 10% | 12% | +2 (+0 to +6) | prompt_rule | gave_up (89%) |
|  | nemotron3-4b | no_think | practice_step | 98% | 100% | +2 (+0 to +6) | prompt_rule | stopped_halfway (100%) |
|  | lfm2.5-2.6b | default | fix_error | 96% | 97% | +1 (+0 to +3) | nudged | repeated_call (100%) |
|  | qwen3.5-9b | no_think | practice_step | 99% | 100% | +1 (+0 to +3) | prompt_rule | gave_up (100%) |
|  | gemma4-e2b | no_think | stop_on_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | granite4.2-3b | no_think | stop_on_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | granite4.2-8b | no_think | practice_step | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | granite4.2-8b | no_think | stop_on_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | lfm2.5-2.6b | default | practice_step | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | lfm2.5-2.6b | default | stop_on_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | lfm3-1.7b | default | practice_step | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | lfm3-1.7b | default | stop_on_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | minicpm5-2b | no_think | stop_on_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | nemotron3-4b | no_think | stop_on_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | qwen3.5-2b | no_think | stop_on_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | qwen3.5-4b | no_think | practice_step | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | qwen3.5-4b | no_think | stop_on_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | qwen3.5-9b | no_think | stop_on_error | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | lfm3-1.7b | default | fix_error | 94% | 93% | -1 (-7 to +3) | nudged | token_limit (100%) |

- **CHECK FORMAT:** outputs could not be read as tool calls. Read the raw text with `show` first; the parser may be at fault, not the model.
- **CHECK LIMIT:** answers were cut off without visible looping. Raise the token limit before calling it a bug.
- These are the best gaps out of many, so they run high. Re-test each candidate on fresh prompts with `run --only MODEL --n 200 --seed 1 --out confirm`.
- In `decide`, always calling a tool or never calling one scores 50%.
