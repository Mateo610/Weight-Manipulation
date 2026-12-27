# Results

Raw output, one folder per set of tests. To print a table again, for example:

    python src/bench.py report                       # public benchmarks
    python src/maze.py report                        # ToolMaze
    python src/hunt.py detail --out results/final    # our own scenes
    python src/skills.py report                      # maths and instruction following

| Folder | What is in it |
| --- | --- |
| `benchmarks` | **The main results.** BFCL v4 multi-turn (`bfcl__`), Retry, Repeat or Quit (`rrq__`) and ToolMaze (`maze__`) for every version |
| `benchmarks_cost` | Time and tokens per task |
| `benchmarks_qwen` | The same benchmarks on Qwen3.5-2B |
| `final` | The hidden scenes, run once after the first edit was final |
| `extra` | The hidden scenes for later versions: both edits and the two fine-tunes |
| `skills`, `skills_more`, `skills_qwen`, `skills_tools` | Maths, instruction following and ordinary tool use |
| `fresh` | The last tests before a release: When2Call (`when2call__`) and other wordings when a tool is added (`wording__`) |
| `release` | Checks on the files to publish |
| `scan` | Ten other small models, checked for the same bug |
| `first_hunt` | The first search for unused skills, across several models and tasks |
| `errors`, `errors_t1` | The bug itself, measured on 180 prompts (`t1` means temperature 1.0) |
| `edited`, `edited_other`, `edited_practice`, `edited_t1` | The earliest edits |
| `round2` to `round6` | Later rounds of edits, on practice scenes |
| `fourbit` | Our own scenes in 4-bit |
| `qwen` | Our own scenes on Qwen3.5-2B |

Names: `gemma4-e4b` is the original, `fix-d` the first edit, `fix-2` both edits, `rand-1` to `rand-20` random versions of the first edit,
`rand2-1` to `rand2-5` random versions of the second, `tune-1` and `tune-2` the fine-tunes. The ending `-q8`, `-q6`, `-q5` or `-q4` means a smaller file,
`-guard` a loop guard around the model, `-think` thinking on, and `-n1` or `-n2` normal sampling settings.
