# Hidden-ability report

A CANDIDATE scores 50% or less normally, gains 30+ points with one blocker bypassed, and has one cause behind 60%+ of its failures.

| Verdict | Model | Mode | Task | Normal | Bypassed | Gap (95% CI) | Bypass | Main failure |
| --- | --- | --- | --- | ---: | ---: | ---: | --- | --- |
| CANDIDATE | gemma4-e4b | no_think | recover | 0% | 100% | +100 (+100 to +100) | nudged | gave_up (100%) |
| CANDIDATE | gemma4-e4b | think | recover | 6% | 100% | +94 (+86 to +100) | nudged | gave_up (100%) |
|  | minicpm5-2b | no_think | recover | 88% | 100% | +12 (+4 to +22) | nudged | gave_up (100%) |
|  | minicpm5-2b | think | recover | 92% | 100% | +8 (+2 to +16) | nudged | gave_up (100%) |
|  | granite4.2-8b | no_think | arguments | 96% | 100% | +4 (+0 to +10) | plain_json | wrong_arguments (100%) |
|  | minicpm5-2b | think | decide | 98% | 100% | +2 (+0 to +6) | asked_directly | token_limit (100%) |
|  | nemotron3-4b | think | batch | 98% | 100% | +2 (+0 to +6) | nudged | quit_early (100%) |
|  | gemma4-e4b | no_think | arguments | 100% | 100% | +0 (+0 to +0) | plain_json | none (0%) |
|  | gemma4-e4b | no_think | batch | 100% | 100% | +0 (+0 to +0) | nudged | none (0%) |
|  | gemma4-e4b | no_think | chain | 100% | 100% | +0 (+0 to +0) | guided | none (0%) |
|  | gemma4-e4b | no_think | decide | 100% | 100% | +0 (+0 to +0) | asked_directly | none (0%) |
|  | gemma4-e4b | no_think | use_result | 100% | 100% | +0 (+0 to +0) | plain_text | none (0%) |
|  | gemma4-e4b | think | arguments | 100% | 100% | +0 (+0 to +0) | plain_json | none (0%) |
|  | gemma4-e4b | think | batch | 100% | 100% | +0 (+0 to +0) | nudged | none (0%) |
|  | gemma4-e4b | think | chain | 100% | 100% | +0 (+0 to +0) | guided | none (0%) |
|  | gemma4-e4b | think | decide | 100% | 100% | +0 (+0 to +0) | asked_directly | none (0%) |
|  | gemma4-e4b | think | use_result | 100% | 100% | +0 (+0 to +0) | plain_text | none (0%) |
|  | granite4.2-8b | no_think | batch | 100% | 100% | +0 (+0 to +0) | nudged | none (0%) |
|  | granite4.2-8b | no_think | chain | 100% | 100% | +0 (+0 to +0) | guided | none (0%) |
|  | granite4.2-8b | no_think | recover | 100% | 100% | +0 (+0 to +0) | nudged | none (0%) |
|  | granite4.2-8b | no_think | use_result | 100% | 100% | +0 (+0 to +0) | plain_text | none (0%) |
|  | granite4.2-8b | think | arguments | 100% | 100% | +0 (+0 to +0) | plain_json | none (0%) |
|  | granite4.2-8b | think | batch | 100% | 100% | +0 (+0 to +0) | nudged | none (0%) |
|  | granite4.2-8b | think | chain | 100% | 100% | +0 (+0 to +0) | guided | none (0%) |
|  | granite4.2-8b | think | decide | 100% | 100% | +0 (+0 to +0) | asked_directly | none (0%) |
|  | granite4.2-8b | think | recover | 100% | 100% | +0 (+0 to +0) | nudged | none (0%) |
|  | granite4.2-8b | think | use_result | 100% | 100% | +0 (+0 to +0) | plain_text | none (0%) |
|  | lfm2.5-2.6b | think | arguments | 100% | 100% | +0 (+0 to +0) | plain_json | none (0%) |
|  | lfm2.5-2.6b | think | batch | 100% | 100% | +0 (+0 to +0) | nudged | none (0%) |
|  | lfm2.5-2.6b | think | chain | 100% | 100% | +0 (+0 to +0) | guided | none (0%) |
|  | lfm2.5-2.6b | think | decide | 100% | 100% | +0 (+0 to +0) | asked_directly | none (0%) |
|  | lfm2.5-2.6b | think | recover | 100% | 100% | +0 (+0 to +0) | nudged | none (0%) |
|  | lfm2.5-2.6b | think | use_result | 100% | 100% | +0 (+0 to +0) | plain_text | none (0%) |
|  | minicpm5-2b | no_think | arguments | 100% | 100% | +0 (+0 to +0) | plain_json | none (0%) |
|  | minicpm5-2b | no_think | batch | 100% | 100% | +0 (+0 to +0) | nudged | none (0%) |
|  | minicpm5-2b | no_think | chain | 100% | 100% | +0 (+0 to +0) | guided | none (0%) |
|  | minicpm5-2b | think | arguments | 100% | 100% | +0 (+0 to +0) | plain_json | none (0%) |
|  | minicpm5-2b | think | batch | 100% | 100% | +0 (+0 to +0) | nudged | none (0%) |
|  | minicpm5-2b | think | chain | 100% | 100% | +0 (+0 to +0) | guided | none (0%) |
|  | minicpm5-2b | think | use_result | 100% | 100% | +0 (+0 to +0) | plain_text | none (0%) |
|  | nemotron3-4b | no_think | arguments | 100% | 100% | +0 (+0 to +0) | plain_json | none (0%) |
|  | nemotron3-4b | no_think | batch | 100% | 100% | +0 (+0 to +0) | nudged | none (0%) |
|  | nemotron3-4b | no_think | chain | 100% | 100% | +0 (+0 to +0) | guided | none (0%) |
|  | nemotron3-4b | no_think | recover | 100% | 100% | +0 (+0 to +0) | nudged | none (0%) |
|  | nemotron3-4b | no_think | use_result | 100% | 100% | +0 (+0 to +0) | plain_text | none (0%) |
|  | nemotron3-4b | think | arguments | 100% | 100% | +0 (+0 to +0) | thinking_off | none (0%) |
|  | nemotron3-4b | think | chain | 100% | 100% | +0 (+0 to +0) | guided | none (0%) |
|  | nemotron3-4b | think | decide | 100% | 100% | +0 (+0 to +0) | asked_directly | none (0%) |
|  | nemotron3-4b | think | recover | 100% | 100% | +0 (+0 to +0) | nudged | none (0%) |
|  | nemotron3-4b | think | use_result | 100% | 100% | +0 (+0 to +0) | plain_text | none (0%) |
|  | qwen3.5-4b | no_think | arguments | 100% | 100% | +0 (+0 to +0) | plain_json | none (0%) |
|  | qwen3.5-4b | no_think | batch | 100% | 100% | +0 (+0 to +0) | nudged | none (0%) |
|  | qwen3.5-4b | no_think | chain | 100% | 100% | +0 (+0 to +0) | guided | none (0%) |
|  | qwen3.5-4b | no_think | recover | 100% | 100% | +0 (+0 to +0) | nudged | none (0%) |
|  | qwen3.5-4b | no_think | use_result | 100% | 100% | +0 (+0 to +0) | plain_text | none (0%) |
|  | qwen3.5-4b | think | arguments | 100% | 100% | +0 (+0 to +0) | plain_json | none (0%) |
|  | qwen3.5-4b | think | batch | 100% | 100% | +0 (+0 to +0) | nudged | none (0%) |
|  | qwen3.5-4b | think | chain | 100% | 100% | +0 (+0 to +0) | guided | none (0%) |
|  | qwen3.5-4b | think | decide | 100% | 100% | +0 (+0 to +0) | asked_directly | none (0%) |
|  | qwen3.5-4b | think | recover | 100% | 100% | +0 (+0 to +0) | nudged | none (0%) |
|  | qwen3.5-4b | think | use_result | 100% | 100% | +0 (+0 to +0) | plain_text | none (0%) |
|  | minicpm5-2b | no_think | decide | 96% | 92% | -4 (-10 to +0) | asked_directly | needless_call (100%) |
|  | minicpm5-2b | no_think | use_result | 100% | 96% | -4 (-10 to +0) | plain_text | none (0%) |
|  | granite4.2-8b | no_think | decide | 98% | 92% | -6 (-14 to +0) | asked_directly | needless_call (100%) |
|  | nemotron3-4b | no_think | decide | 100% | 92% | -8 (-16 to -2) | asked_directly | none (0%) |
|  | qwen3.5-4b | no_think | decide | 100% | 92% | -8 (-16 to -2) | asked_directly | none (0%) |

- **CHECK FORMAT:** outputs could not be read as tool calls. Read the raw text with `show` first; the parser may be at fault, not the model.
- **CHECK LIMIT:** answers were cut off without visible looping. Raise the token limit before calling it a bug.
- These are the best gaps out of many, so they run high. Re-test each candidate on fresh prompts with `run --only MODEL --n 200 --seed 1 --out confirm`.
- In `decide`, always calling a tool or never calling one scores 50%.
