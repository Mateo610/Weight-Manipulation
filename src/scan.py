#!/usr/bin/env python3
"""Which other small models give up on tool errors they could fix?

  python src/scan.py list      the models in models-scan.json that this account can download
  python src/scan.py report    the result, once hunt.py has run into scan/

A model HAS THE BUG if, over nine kinds of fixable error, it fixes at most 50% on its own, at least 30 points more when
nudged, and still stops on at least 90% of errors that cannot be fixed. Fixes are counted even if the last message is
blank. The next model to repair is the one with the largest gain from a nudge, from a family other than Gemma if any has
the bug, because that says more about whether the method is general.
"""
import json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent                # the top of the repository
OUT = Path("results/scan")


def available():
    from huggingface_hub import HfApi
    names = []
    for m in json.loads((HERE / "models-scan.json").read_text()):
        try:
            HfApi().auth_check(m["id"])
            names.append(m["name"])
        except Exception as e:
            print(f"skipping {m['name']}: {m['id']} cannot be downloaded ({type(e).__name__})", file=sys.stderr)
    print(" ".join(names))


def score(name, task, cond):
    """(percent right, percent unreadable), or None if it was not run."""
    for f in OUT.glob(f"{name}__*__{task}__{cond}.json"):
        rows = [r for r in json.loads(f.read_text())["rows"] if r["ok"] is not None]
        if rows:
            right = sum(r["ok"] or (r["why"] in ("no_answer", "no_answer_first_time") and task != "stop_on_error") for r in rows)
            return 100 * right / len(rows), 100 * sum(r["why"] in ("malformed", "never_called") for r in rows) / len(rows)


def report():
    cells = [("fix_error", "normal"), ("fix_error", "prompt_rule"), ("fix_error", "nudged"), ("stop_on_error", "normal"),
             ("practice_step", "normal")]
    heads = ("alone", "with rule", "nudged", "stops", "other step")
    lines = ["SECOND-MODEL SCAN, thinking off where there is a switch", "",
             f"{'':16}" + "".join(f"{h:>12}" for h in heads) + "   verdict"]
    buggy = []
    for m in json.loads((HERE / "models-scan.json").read_text()):
        got = [score(m["name"], *c) for c in cells]
        if not any(got):
            lines.append(f"{m['name']:16}" + f"{'-':>12}" * len(cells) + "   not run")
            continue
        verdict = "incomplete"
        if got[0] and got[2] and got[3]:
            (alone, unread), nudged, stops = got[0], got[2][0], got[3][0]
            if max(unread, got[2][1], got[3][1]) > 20:
                verdict = "CHECK FORMAT: many replies had no readable tool call"
            elif alone <= 50 and nudged - alone >= 30 and stops >= 90:
                verdict = "HAS THE BUG"
                buggy.append((m.get("family") != "gemma", nudged - alone, m["name"]))
            else:
                verdict = "no: " + ("already fixes most errors" if alone > 50 else "a nudge does not help much"
                                    if nudged - alone < 30 else "does not stop when it should")
        lines.append(f"{m['name']:16}" + "".join(f"{f'{g[0]:.0f}%' if g else '-':>12}" for g in got) + f"   {verdict}")
    lines += ["", f"next to repair: {max(buggy)[2]}" if buggy else "no other model here is confirmed to have the bug"]
    text = "\n".join(lines)
    (OUT / "summary.txt").write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    {"list": available, "report": report}[sys.argv[1]]()
