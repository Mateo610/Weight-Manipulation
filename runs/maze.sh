#!/usr/bin/env bash
# ToolMaze: a public benchmark that no edit was built or chosen on. The rules are in docs/lab-notebook.md.
# Waits for any other run to finish. Safe to stop and start again: finished parts are skipped.
cd "$(dirname "$0")/.." || exit 1
mkdir -p logs
exec 6> logs/maze.lock
flock -n 6 || { echo "maze.sh is already running. Watch it with: tail -f logs/maze.txt"; exit 1; }
exec > >(tee -a logs/maze.txt 6>&-) 2>&1
# The right Python, whichever terminal this was started from.
[ -f "$HOME/venv/bin/activate" ] && . "$HOME/venv/bin/activate"
if ! command -v vllm > /dev/null || ! python -c "from transformers import Gemma4ForConditionalGeneration" 2> /dev/null; then
  echo "This Python has no vLLM or cannot open Gemma 4: $(command -v python). Nothing was run. Send this to Claude."
  exit 1
fi
echo "=== waiting for its turn since $(date)"
exec 7> logs/extra.lock
flock 7
echo "=== started $(date)"
systemctl --user stop pablo-swap pablo-tts 2>/dev/null
share() { git add -A && git commit -qm "$1"; git pull -q --rebase origin main && git push -q && echo "pushed: $1"; }
maze() { python src/maze.py run "$@" | sed -u '/^TOOLMAZE/,$d'; share "Add ToolMaze: $*"; }
python src/maze.py check || { echo "Nothing was run."; exit 1; }
maze --only gemma4-e4b
maze --only fix-d
maze --only fix-d --guard
maze --only rand-1 rand-2 rand-3
maze --only tune-1 tune-2
grep -qs passes logs/second-verdict.txt && maze --only fix-2
maze --only gemma4-e4b --think
echo "=== summary"
python src/maze.py report | tee results/benchmarks/maze-report.txt
share "Finish ToolMaze"
echo "=== finished $(date)"
echo "To bring Pablo back: systemctl --user start pablo-swap pablo-tts"
