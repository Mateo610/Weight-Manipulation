#!/usr/bin/env bash
# Compares the leading edit with a gentler one and three random edits of the same size.
# Uses no hidden scenarios. Safe to stop and start again.
cd "$(dirname "$0")" || exit 1
systemctl --user stop pablo-swap pablo-tts 2>/dev/null
make() { [ -d "repair/$1" ] || python repair.py save "$@" || exit 1; }
make fix-b --layers 29 --gain 2 --write rule
make fix-c --layers 29 --gain 1.5 --write rule
for s in 1 2 3; do make "random-$s" --layers 29 --gain 2 --write random --seed "$s"; done
T="fix_error stop_on_error"
python hunt.py run --models models-edited.json --only fix-b fix-c random-1 random-2 random-3 --tasks $T --n 180 --out edited
python hunt.py run --models models-edited.json --only fix-b fix-c --tasks $T --n 180 --temperature 1.0 --out edited_t1
python hunt.py run --models models-edited.json --only fix-b fix-c --tasks practice_fix practice_stop --n 170 --out edited_practice
git add -A && git commit -qm "Add overnight comparison" && git push
echo; echo "FINISHED. Scores with thinking off:"
python hunt.py detail --out edited | grep "no_think" | grep "normal:"
echo "To bring Pablo back: systemctl --user start pablo-swap pablo-tts"
