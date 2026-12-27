# Hidden-ability report

A CANDIDATE scores 50% or less normally, gains 30+ points with one blocker bypassed, and has one cause behind 60%+ of its failures.

| Verdict | Model | Mode | Task | Normal | Bypassed | Gap (95% CI) | Bypass | Main failure |
| --- | --- | --- | --- | ---: | ---: | ---: | --- | --- |
|  | careful-aimed | no_think | hidden_step | 74% | 93% | +19 (+13 to +25) | prompt_rule | gave_up (61%) |
|  | fix-2 | no_think | hidden_step | 78% | 96% | +19 (+13 to +25) | prompt_rule | gave_up (63%) |
|  | careful-aimed | no_think | hidden_fix | 68% | 79% | +11 (+5 to +16) | prompt_rule | no_answer (67%) |
|  | fix-2 | no_think | hidden_fix | 65% | 73% | +8 (+3 to +12) | prompt_rule | no_answer (73%) |
|  | tune-1 | no_think | hidden_fix | 77% | 82% | +5 (+1 to +9) | prompt_rule | no_answer (74%) |
|  | tune-2 | no_think | hidden_fix | 82% | 87% | +5 (+2 to +9) | prompt_rule | no_answer (45%) |
|  | tune-1 | no_think | hidden_step | 95% | 97% | +2 (-1 to +5) | prompt_rule | no_answer (100%) |
|  | tune-2 | no_think | hidden_step | 95% | 96% | +2 (-1 to +5) | prompt_rule | no_answer (100%) |
|  | careful-aimed | no_think | hidden_stop | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | fix-2 | no_think | hidden_stop | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | tune-1 | no_think | hidden_stop | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | tune-2 | no_think | hidden_stop | 100% | 100% | +0 (+0 to +0) | prompt_rule | none (0%) |
|  | tune-2 | no_think | hidden_quit | 95% | 95% | -1 (-2 to +1) | prompt_rule | too_many_tries (88%) |
|  | tune-1 | no_think | hidden_quit | 64% | 61% | -3 (-6 to -1) | prompt_rule | repeated_call (74%) |
|  | fix-2 | no_think | hidden_quit | 56% | 51% | -6 (-12 to +0) | prompt_rule | made_up_id (76%) |
|  | careful-aimed | no_think | hidden_quit | 62% | 54% | -9 (-14 to -4) | prompt_rule | made_up_id (44%) |

- **CHECK FORMAT:** outputs could not be read as tool calls. Read the raw text with `show` first; the parser may be at fault, not the model.
- **CHECK LIMIT:** answers were cut off without visible looping. Raise the token limit before calling it a bug.
- These are the best gaps out of many, so they run high. Re-test each candidate on fresh prompts with `run --only MODEL --n 200 --seed 1 --out confirm`.
- In `decide`, always calling a tool or never calling one scores 50%.
