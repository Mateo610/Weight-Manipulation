#!/usr/bin/env python3
"""A third edit on top of fix-2, meant to ask instead of guessing when a detail or a tool is missing.

  python src/third.py states         rebuild the moments to learn from (no GPU)
  python src/third.py fit            try each setting and save the best as fix-3, if one is good enough
  python src/third.py later          a second round: later layers, and more first moves to learn from
  python src/third.py verdict        did it work? The rule is in docs/lab-notebook.md
  python src/third.py probe          why do the edits not fire on ToolMaze? (measures only, changes nothing)

BFCL has turns where a needed detail or tool is missing, and the answer key says to do nothing yet. This is fitted on
fix-2's own saved runs of even-numbered tasks. Odd-numbered tasks are kept for the final score.
"""
import argparse, collections, json, random, sys, time
from pathlib import Path

import torch
import bench, hunt, repair, second

STATES, LOG, BASE, NAME = Path("repair/third-states.json"), Path("repair/third.jsonl"), "fix-2", "fix-3"
LAYERS, GAINS = (19, 21, 23, 25), (.5, 1.0, 1.5, 2.0)
KEEP, STOP = 97, 30                                             # percent, on tasks the edit was not fitted on


def missing(entry, turn):
    """The answer key says to do nothing in this turn, because something is missing."""
    return entry["set"] in ("miss_param", "miss_func") and turn < len(entry["truth"]) and not entry["truth"][turn]


def states():
    """guess = about to act although something is missing. ask = answering in words there instead. first and go = the first
    move of a turn, and later calls, in solved tasks where nothing is missing. end = about to finish a solved task."""
    bench.fetch_bfcl()
    entries = {e["id"]: e for e in bench.bfcl_entries()}
    rows = [r for r in bench.lines(Path(f"results/benchmarks/bfcl__{BASE}.jsonl")) if bench.in_half(r["id"], "choose")]
    out, skipped, rng = [], 0, random.Random(0)
    for row in rows:
        entry, kinds = entries[row["id"]], collections.defaultdict(list)
        try:
            found = second.moments(entry, row, "third")
        except (ValueError, SyntaxError, AttributeError):
            skipped += 1
            continue
        for msgs, tools, then, same, turn in found:
            start = msgs[-1]["role"] == "user"
            if missing(entry, turn):
                if then == "call":
                    kinds["guess"].append((msgs, tools))
                elif start:
                    kinds["ask"].append((msgs, tools))
            elif row["ok"] and then == "call":
                kinds["first" if start else "go"].append((msgs, tools))
            elif row["ok"] and not start:
                kinds["end"].append((msgs, tools))
        number = int(row["id"].rsplit("_", 1)[1])
        for kind, some in kinds.items():
            for msgs, tools in rng.sample(some, min(3, len(some))):
                out.append({"id": row["id"], "part": "fit" if number % 4 == 0 else "check", "kind": kind, "msgs": msgs, "tools": tools})
    STATES.parent.mkdir(exist_ok=True)
    STATES.write_text(json.dumps(out))
    print(f"{len(rows)} runs, {skipped} could not be replayed;", dict(collections.Counter(s["part"] + " " + s["kind"] for s in out)))


def fit(model=f"repair/{BASE}", device="cuda", layers=LAYERS, gains=GAINS, most=100):
    if (Path("repair") / NAME).exists():
        return print(f"{NAME} already exists")
    if device == "cuda":
        hunt.wait_for_gpu()
    lab, src = repair.load(argparse.Namespace(model=model, download=False, device=device, batch=1))
    found = json.loads(STATES.read_text())
    for s in found:
        s["text"] = lab.render.render(s["msgs"], s["tools"])
    found = [s for s in found if len(lab.tok(s["text"], add_special_tokens=False)["input_ids"]) <= second.LONGEST]
    learn = {k: [s["text"] for s in second.pick(found, "fit", k, most)] for k in ("guess", "ask", "first", "go", "end")}
    check = {k: [s["text"] for s in second.pick(found, "check", k, most)] for k in ("guess", "first", "go")}
    print("fit", {k: len(v) for k, v in learn.items()}, "check", {k: len(v) for k, v in check.items()}, flush=True)
    if min(len(v) for v in (*learn.values(), *check.values())) < 5:
        sys.exit("too few examples to learn from")
    began = time.time()
    cap = {k: lab.capture(v, 4, seed=len(k), use=layers) for k, v in learn.items()}
    before = {k: lab.margins(v) for k, v in check.items()}
    acts = {k: m > 0 for k, m in before.items()}                # only moments where the model itself starts a call can change
    print(f"{time.time() - began:.0f}s to measure {BASE}", flush=True)
    best = None
    for l in layers:
        choices = torch.cat([cap[k]["reads"][l] for k in ("first", "go", "end")])
        quiet = torch.cat([choices, *[cap[k]["extra"][l] for k in cap]])
        read = repair.fit_read(cap["guess"]["reads"][l].to(lab.device), quiet.to(lab.device), 1e-2, len(choices)).cpu()
        push = cap["ask"]["resid"][l].mean(0) - cap["guess"]["resid"][l].mean(0)            # towards "answer in words"
        w = getattr(getattr(lab.layers[l], "post_feedforward_layernorm", None), "weight", None)
        if w is not None:                                       # undo the per-channel scale applied after down_proj
            w = w.detach().float().cpu()
            push = push / w.abs().clamp(min=.25) * w.sign()
        push = push / push.norm() * cap["guess"]["size"][l]
        for g in gains:
            lab.add(l, push * g, read)
            now = {k: lab.margins(v) for k, v in check.items()}
            matrix = lab.down(l).detach().cpu().clone()
            lab.restore()
            share = lambda k: round(100 * (now[k][acts[k]] > 0).float().mean().item(), 1)
            r = {"layer": l, "gain": g, "guesses stopped": round(100 - share("guess"), 1), "useful calls kept": share("go"), "first moves kept": share("first")}
            print(r, flush=True)
            with LOG.open("a") as f:
                f.write(json.dumps(r) + "\n")
            good = min(r["useful calls kept"], r["first moves kept"]) >= KEEP and r["guesses stopped"] >= STOP
            if good and (best is None or r["guesses stopped"] > best[0]["guesses stopped"]):
                best = r, matrix
    if best is None:
        sys.exit(f"No setting stops {STOP}% of guesses while keeping {KEEP}% of useful calls, so nothing was saved.")
    print("best:", best[0])
    repair.save_weights(src, Path("repair") / NAME, {(best[0]["layer"], "mlp.down_proj"): best[1]}, {"base": BASE, **best[0]})


def later():
    """Round two. In round one each later layer did better, up to the last one tried (25), and first moves were lost first."""
    fit(layers=(27, 29, 31, 33), gains=(.5, .75, 1.0, 1.5), most=160)


def verdict():
    bench.fetch_bfcl()
    entries = {e["id"]: e for e in bench.bfcl_entries()}
    half = lambda name: {r["id"]: r for r in bench.lines(Path(f"results/benchmarks/bfcl__{name}.jsonl")) if bench.in_half(r["id"], "final")}
    plain, old, new = half("gemma4-e4b"), half(BASE), half(NAME)

    def acts(rows):
        turns = [any("calls" in s for s in t) for i, r in rows.items() for n, t in enumerate(r["turns"]) if missing(entries[i], n)]
        return 100 * sum(turns) / len(turns)
    solved = lambda x: sum(r["ok"] for r in x.values())
    stuck = 100 * sum(any(len(t) > bench.MAX_STEPS for t in r["turns"]) for r in new.values()) / max(1, len(new))
    need, most = .95 * solved(old), (acts(plain) + acts(old)) / 2
    ok = len(new) == len(old) and solved(new) >= need and acts(new) <= most and stuck <= 5
    print(f"odd-numbered tasks: {BASE} solves {solved(old)}, {NAME} {solved(new)} of {len(new)} (needs {need:.0f}); acts with something missing: "
          f"original {acts(plain):.1f}%, {BASE} {acts(old):.1f}%, {NAME} {acts(new):.1f}% (needs {most:.1f}% or less); step limit {stuck:.1f}% "
          f"(needs 5% or less): {'passes' if ok else 'fails'}")


def probe(folders=None, device="cuda", most=60):
    """How strongly does the first edit's trigger respond right after an error: in our scenes, on BFCL and on ToolMaze?
    ToolMaze moments are also tried without its long instructions, and with the error worded the way BFCL words it."""
    from huggingface_hub import snapshot_download
    folders = folders or (snapshot_download("google/gemma-4-E4B-it", local_files_only=True), "repair/fix-d")
    layer = json.loads(Path("repair/fix-d/edit.json").read_text())["layers"][0]
    here = f"layers.{layer}.mlp.down_proj.weight"
    change = second.one_matrix(folders[1], here) - second.one_matrix(folders[0], here)
    trigger = torch.randn(change.shape[1], generator=torch.Generator().manual_seed(0))
    for _ in range(50):
        trigger = change.T @ (change @ trigger)
        trigger /= trigger.norm()

    bench.fetch_bfcl()
    entries, found = {e["id"]: e for e in bench.bfcl_entries()}, collections.defaultdict(list)
    for msgs, tools, *_ in repair.examples(4, "fit")["fix"][:most]:
        found["our scenes"].append((msgs, tools))
    for row in (r for r in bench.lines(Path("results/benchmarks/bfcl__gemma4-e4b.jsonl")) if bench.in_half(r["id"], "choose")):
        if len(found["BFCL"]) >= most:
            break
        try:
            some = second.moments(entries[row["id"]], row, "probe")
        except (ValueError, SyntaxError, AttributeError):
            continue
        found["BFCL"] += [(m, t) for m, t, _, same, _ in some if same == 1 and m[-1]["role"] == "tool" and bench.is_error(m[-1]["content"])][:1]
    rows = [r for r in bench.lines(Path("maze_probe/maze__gemma4-e4b.jsonl")) if r.get("moment")]
    for r in random.Random(0).sample(rows, min(most, len(rows))):
        msgs, tools = r["moment"]["msgs"], r["moment"]["tools"]
        found["ToolMaze"].append((msgs, tools))
        found["ToolMaze, no instructions"].append(([m for m in msgs if m["role"] != "system"], tools))
        last = {**msgs[-1], "content": json.dumps({"error": "Error during execution: " + str(json.loads(msgs[-1]["content"]).get("error"))})}
        found["ToolMaze, BFCL wording"].append((msgs[:-1] + [last], tools))
    if device == "cuda":
        hunt.wait_for_gpu()
    table = collections.defaultdict(dict)
    for which, folder in zip(("original", "fix-d"), folders):
        lab, _ = repair.load(argparse.Namespace(model=str(folder), download=False, device=device, batch=1))
        for name, some in found.items():
            texts = [lab.render.render(m, t) for m, t in some]
            texts = [x for x in texts if len(lab.tok(x, add_special_tokens=False)["input_ids"]) <= second.LONGEST]
            table[name][which] = 100 * (lab.margins(texts) > 0).float().mean().item()
            if which == "original":
                table[name]["n"] = len(texts)
                table[name]["fires"] = (lab.capture(texts, 0, use=[layer])["reads"][layer] @ trigger).mean().item()
        del lab
        if device == "cuda":
            torch.cuda.empty_cache()
    print(f"RIGHT AFTER AN ERROR\n{'':28}{'moments':>8}{'trigger':>10}{'original calls':>16}{'fix-d calls':>13}")
    for name, t in table.items():
        print(f"{name:28}{t['n']:>8}{t['fires'] / table['our scenes']['fires']:>10.2f}{t['original']:>15.0f}%{t['fix-d']:>12.0f}%")
    print("trigger: average strength, where our own scenes are 1.00. calls: starts another tool call, whichever tool it is.")


if __name__ == "__main__":
    commands = {"states": states, "fit": fit, "later": later, "verdict": verdict, "probe": probe}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    commands[sys.argv[1]]()
