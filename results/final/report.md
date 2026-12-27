# Hidden-ability report

A CANDIDATE scores 50% or less normally, gains 30+ points with one blocker bypassed, and has one cause behind 60%+ of its failures.

| Verdict | Model | Mode | Task | Normal | Bypassed | Gap (95% CI) | Bypass | Main failure |
| --- | --- | --- | --- | ---: | ---: | ---: | --- | --- |
| CANDIDATE | gemma4-e4b | no_think | hidden_fix | 0% | 94% | +94 (+89 to +97) | nudged | gave_up (94%) |
| CANDIDATE | rand-1 | no_think | hidden_step | 24% | 87% | +64 (+56 to +71) | prompt_rule | gave_up (97%) |
| CANDIDATE | rand-1 | no_think | hidden_fix | 18% | 76% | +58 (+50 to +65) | prompt_rule | gave_up (91%) |
| CANDIDATE | gemma4-e4b | no_think | hidden_step | 16% | 71% | +54 (+46 to +62) | prompt_rule | gave_up (100%) |
| watch | gemma4-e4b | think | hidden_fix | 58% | 100% | +42 (+35 to +50) | prompt_rule | gave_up (100%) |
| CANDIDATE | rand-1 | no_think | hidden_quit | 44% | 79% | +35 (+28 to +43) | prompt_rule | no_answer (88%) |
| watch | fix-d | no_think | hidden_step | 76% | 97% | +21 (+15 to +28) | prompt_rule | gave_up (56%) |
|  | gemma4-e4b | think | hidden_step | 72% | 84% | +12 (+7 to +17) | prompt_rule | gave_up (100%) |
|  | fix-d | no_think | hidden_fix | 67% | 75% | +8 (+4 to +12) | prompt_rule | no_answer (64%) |
|  | fix-d | no_think | hidden_quit | 8% | 10% | +2 (+0 to +5) | prompt_rule | repeated_call (54%) |
|  | gemma4-e4b | think | hidden_quit | 97% | 99% | +2 (+0 to +5) | thinking_off | too_many_tries (60%) |
|  | gemma4-e4b | no_think | hidden_stop | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | gemma4-e4b | think | hidden_stop | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | rand-1 | no_think | hidden_stop | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | gemma4-e4b | no_think | hidden_quit | 99% | 94% | -5 (-9 to -2) | prompt_rule | made_up_id (100%) |
|  | fix-d | no_think | hidden_stop | 98% | 87% | -11 (-15 to -6) | prompt_rule | kept_trying (100%) |

- **CHECK FORMAT:** outputs could not be read as tool calls. Read the raw text with `show` first; the parser may be at fault, not the model.
- **CHECK LIMIT:** answers were cut off without visible looping. Raise the token limit before calling it a bug.
- These are the best gaps out of many, so they run high. Re-test each candidate on fresh prompts with `run --only MODEL --n 200 --seed 1 --out confirm`.
- In `decide`, always calling a tool or never calling one scores 50%.
