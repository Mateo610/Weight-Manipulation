#!/usr/bin/env bash
# Two public benchmarks, original Gemma against fix-d. Uses no hidden scenarios. Safe to stop and start again.
cd "$(dirname "$0")/.." || exit 1
mkdir -p logs
exec > >(tee -a logs/benchmarks.txt) 2>&1
echo "=== started $(date)"
share() { git add -A && git commit -qm "$1"; git pull -q --rebase origin main && git push -q && echo "pushed: $1"; }
python src/bench.py check || { echo "The check failed, so nothing was run. Send this to Claude."; exit 1; }
systemctl --user stop pablo-swap pablo-tts 2>/dev/null
python src/bench.py run --tests rrq
share "Add Retry, Repeat or Quit results"
python src/bench.py run --tests bfcl
share "Add BFCL multi-turn results"
echo "=== finished $(date)"
echo "To bring Pablo back: systemctl --user start pablo-swap pablo-tts"
