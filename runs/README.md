# Runs

The scripts behind the results, in the order they were run. They are kept as a record: finished parts are skipped, and some wait for the
one before. To make and score the edits yourself, the commands in the main [README](../README.md) are simpler.

| Script | What it did |
| --- | --- |
| `round3.sh`, `benchmarks.sh` | Finished the first tests, then ran two public benchmarks on the first edit |
| `round4.sh` | Controls: a prompt rule and three random edits |
| `round5.sh`, `round6.sh` | Versions that should know when to quit (failed), and thinking mode |
| `final.sh` | The hidden scenes, once |
| `next.sh`, `more.sh` | General skills, and other models with the same bug |
| `qwen.sh` | The same recipe on Qwen3.5-2B (did not carry over) |
| `strong.sh` | 4-bit files, and 17 more random edits |
| `later.sh`, `extra.sh` | Loop guard, 8-bit files, ordinary fine-tuning, first try at a second edit |
| `tonight.sh` | **The second edit that worked**, and 6-bit and 5-bit files |
| `maze.sh` | ToolMaze (no gain) |
| `last.sh` | Both edits in smaller files, and five random second edits |
| `third.sh`, `fourth.sh` | A third edit against guessing (failed twice), and why ToolMaze did not move |
| `sharp.sh`, `careful.sh` | Making the first edit respond only after errors |
| `fresh.sh` | The last tests before a release, on questions nothing was fitted on |
| `overnight.sh` | Normal sampling settings, and checks on the exact files to publish |
