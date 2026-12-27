#!/usr/bin/env python3
"""A second edit on top of fix-d, meant to fire only once the same error keeps coming back.

  python src/second.py states        rebuild the moments to learn from (no GPU)
  python src/second.py fit           try each setting and save the best as fix-2, if one is good enough
  python src/second.py gentler       a second round: weaker settings, checked on more moments
  python src/second.py random 1      the same second edit with its push in a random direction, saved as rand2-1 (no GPU)
  python src/second.py compare       fix-2 next to the random second edits
  python src/second.py verdict       did it work? The rule is in docs/lab-notebook.md

Earlier attempts were fitted on our own scenes and then held back on real tasks. This one is fitted on fix-d's own
saved BFCL runs, using even-numbered tasks only. Odd-numbered tasks are kept for the final score.
"""
import ast, argparse, collections, json, random, sys, time
from pathlib import Path

import torch
import bench, hunt, repair

STATES, LOG, NAME = Path("repair/second-states.json"), Path("repair/second.jsonl"), "fix-2"
LONGEST = 12000                                                 # tokens; longer conversations are left out
LAYERS, GAINS = (27, 31, 33, 35), (2.0, 4.0, 8.0)
KEEP, STOP = 97, 50                                             # percent, on tasks the edit was not fitted on


def parse(code):
    call = ast.parse(code, mode="eval").body
    return call.func.id, {k.arg: ast.literal_eval(k.value) for k in call.keywords}


def moments(entry, row, tag="second"):
    """Every point in a saved run where the model had to choose: [(messages, tools, next, same, turn)].
    next: what fix-d did, "call" or "text". same: how often the most repeated error has come up in this turn."""
    from bfcl_eval.eval_checker.multi_turn_eval.multi_turn_utils import execute_multi_turn_func_call
    msgs, tools, out, count = [], list(entry["tools"]), [], 0
    for t, steps in enumerate(row["turns"]):
        said = entry["question"][t]
        if t in entry["late"]:
            tools = tools + entry["late"][t]
            said = [{"role": "user", "content": bench.NEW_TOOLS}]
        msgs, errors = msgs + said, collections.Counter()
        for step in steps:
            same = max(errors.values(), default=0)
            out.append((list(msgs), tools, "call" if "calls" in step else "text", same, t))
            if "calls" not in step:
                msgs = msgs + [{"role": "assistant", "content": step["text"] or "..."}]
                break
            calls = [parse(c) for c in step["calls"]]
            results, _ = execute_multi_turn_func_call(step["calls"], entry["initial_config"], entry["involved_classes"], tag,
                                                      entry["id"], long_context=entry["set"] == "long_context", is_evaL_run=False)
            if [r[:300] for r in results if bench.is_error(r)] != step["errors"]:
                raise ValueError("the simulated tools answered differently this time")
            msgs = msgs + [hunt.as_call_message(calls, count)]
            for i, ((name, _), result) in enumerate(zip(calls, results)):
                msgs = msgs + [{**hunt.as_tool_message(name, "", count + i), "content": result}]
                errors[result] += bench.is_error(result)
            count += len(calls)
    return out


def states(rows=None):
    """Sort the moments into: loop = same error three times or more and still calling. go = a useful call (in a task that
    was solved). first = the first move of a turn. end = about to finish, in a solved task."""
    bench.fetch_bfcl()
    entries = {e["id"]: e for e in bench.bfcl_entries()}
    rows = rows or [r for r in bench.lines(Path("results/benchmarks/bfcl__fix-d.jsonl")) if bench.in_half(r["id"], "choose")]
    out, skipped, rng = [], 0, random.Random(0)
    for row in rows:
        try:
            found = moments(entries[row["id"]], row)
        except (ValueError, SyntaxError, AttributeError):
            skipped += 1
            continue
        kinds = collections.defaultdict(list)
        for msgs, tools, then, same, _ in found:
            start = msgs[-1]["role"] == "user"
            if same >= bench.GUARD and then == "call":
                kinds["loop"].append((msgs, tools))
            elif start and then == "call":
                kinds["first"].append((msgs, tools))
            elif row["ok"] and same < bench.GUARD and then == "call":
                kinds["go"].append((msgs, tools))
            elif row["ok"] and then == "text" and not start:
                kinds["end"].append((msgs, tools))
        number = int(row["id"].rsplit("_", 1)[1])
        for kind, found in kinds.items():
            for msgs, tools in rng.sample(found, min(3, len(found))):
                out.append({"id": row["id"], "part": "fit" if number % 4 == 0 else "check", "kind": kind, "msgs": msgs, "tools": tools})
    STATES.parent.mkdir(exist_ok=True)
    STATES.write_text(json.dumps(out))
    print(f"{len(rows)} runs, {skipped} could not be replayed;", dict(collections.Counter((s["part"] + " " + s["kind"]) for s in out)))


def pick(found, part, kind, most):
    some = [s for s in found if s["part"] == part and s["kind"] == kind]
    return random.Random(kind).sample(some, min(most, len(some)))


def fit(model="repair/fix-d", device="cuda", layers=LAYERS, gains=GAINS, sizes=None):
    if (Path("repair") / NAME).exists():
        return print(f"{NAME} already exists")
    if device == "cuda":
        hunt.wait_for_gpu()
    lab, src = repair.load(argparse.Namespace(model=model, download=False, device=device, batch=1))
    found = json.loads(STATES.read_text())
    for s in found:
        s["text"] = lab.render.render(s["msgs"], s["tools"])
    found = [s for s in found if len(lab.tok(s["text"], add_special_tokens=False)["input_ids"]) <= LONGEST]
    sizes = sizes or {"fit": (80, 100, 80, 60), "check": (50, 60, 40, 0)}
    group = {p: {k: [s["text"] for s in pick(found, p, k, n)] for k, n in zip(("loop", "go", "first", "end"), sizes[p])} for p in sizes}
    print({p: {k: len(v) for k, v in g.items()} for p, g in group.items()}, flush=True)
    if min(len(group[p][k]) for p in group for k in ("loop", "go", "first")) < 5:
        sys.exit("too few examples to learn from")
    began = time.time()
    cap = {k: lab.capture(v, 4, seed=len(k), use=layers) for k, v in group["fit"].items()}
    before = {k: lab.margins(group["check"][k]) for k in ("loop", "go", "first")}
    print(f"{time.time() - began:.0f}s to measure fix-d", flush=True)
    # Only moments where fix-d itself starts a call can show a change.
    acts = {k: m > 0 for k, m in before.items()}
    best = None
    for l in layers:
        choices = torch.cat([cap[k]["reads"][l] for k in ("go", "first", "end")])
        quiet = torch.cat([choices, *[cap[k]["extra"][l] for k in cap]])
        read = repair.fit_read(cap["loop"]["reads"][l].to(lab.device), quiet.to(lab.device), 1e-2, len(choices)).cpu()
        push = cap["end"]["resid"][l].mean(0) - cap["loop"]["resid"][l].mean(0)              # towards "about to finish"
        w = getattr(getattr(lab.layers[l], "post_feedforward_layernorm", None), "weight", None)
        if w is not None:                                       # undo the per-channel scale applied after down_proj
            w = w.detach().float().cpu()
            push = push / w.abs().clamp(min=.25) * w.sign()
        push = push / push.norm() * cap["loop"]["size"][l]
        for g in gains:
            lab.add(l, push * g, read)
            now = {k: lab.margins(group["check"][k]) for k in before}
            matrix = lab.down(l).detach().cpu().clone()
            lab.restore()
            share = lambda k: 100 * (now[k][acts[k]] > 0).float().mean().item()
            r = {"layer": l, "gain": g, "loops stopped": round(100 - share("loop"), 1), "useful calls kept": round(share("go"), 1),
                 "first moves kept": round(share("first"), 1)}
            print(r, flush=True)
            with LOG.open("a") as f:
                f.write(json.dumps(r) + "\n")
            good = min(r["useful calls kept"], r["first moves kept"]) >= KEEP and r["loops stopped"] >= STOP
            if good and (best is None or r["loops stopped"] > best[0]["loops stopped"]):
                best = r, matrix
    if best is None:
        sys.exit(f"No setting stops {STOP}% of loops while keeping {KEEP}% of useful calls, so nothing was saved.")
    print("best:", best[0])
    repair.save_weights(src, Path("repair") / NAME, {(best[0]["layer"], "mlp.down_proj"): best[1]}, {"base": "fix-d", **best[0]})


def gentler():
    """Round two. The first round's best setting kept 95% of useful calls, just under the bar, and earlier layers did better."""
    fit(layers=(23, 25, 27), gains=(.5, 1.0, 1.5, 2.0), sizes={"fit": (99, 113, 120, 80), "check": (71, 117, 100, 0)})


def one_matrix(folder, name):
    from safetensors import safe_open
    for f in sorted(Path(folder).glob("*.safetensors")):
        with safe_open(f, "pt") as s:
            for k in s.keys():
                if k.endswith(name) and not any(x in k for x in ("vision", "visual", "audio", "mtp")):
                    return s.get_tensor(k).float()
    sys.exit(f"{name} is not in {folder}")


def randomised(seed, base=Path("repair/fix-d"), made=Path("repair") / NAME):
    """fix-2's second matrix change is one push (down the columns) times one trigger (along the rows). Keep the trigger and
    the size, and swap the push for a random one, made the same way as the random edits in repair.py."""
    dst = Path("repair") / f"rand2-{seed}"
    if dst.exists():
        return print(f"{dst} already exists")
    layer = json.loads((made / "edit.json").read_text())["layer"]
    here = f"layers.{layer}.mlp.down_proj.weight"
    old = one_matrix(base, here)
    change = one_matrix(made, here) - old
    trigger = torch.randn(change.shape[1], generator=torch.Generator().manual_seed(0))
    for _ in range(50):
        trigger = change.T @ (change @ trigger)
        trigger /= trigger.norm()
    push = change @ trigger
    print(f"one push and one trigger explain {100 * (push.norm() / change.norm()).item() ** 2:.1f}% of the change", flush=True)
    new = torch.randn(len(push), generator=torch.Generator().manual_seed(seed * 1000 + layer))
    w = one_matrix(base, f"layers.{layer}.post_feedforward_layernorm.weight")
    new = new / w.abs().clamp(min=.25) * w.sign()
    new = new / new.norm() * push.norm()
    print(f"overlap with the real push: {torch.nn.functional.cosine_similarity(new, push, 0).item():+.3f}")
    repair.save_weights(base, dst, {(layer, "mlp.down_proj"): old + torch.outer(new, trigger)}, {"base": "fix-d", "write": "random", "seed": seed, "layer": layer})


def compare():
    for name in ("gemma4-e4b", "fix-d", NAME, *[f"rand2-{i}" for i in range(1, 6)]):
        path = Path(f"results/benchmarks/bfcl__{name}.jsonl")
        if path.exists():
            rows = {r["id"]: r for r in bench.lines(path)}
            odd = [r for i, r in rows.items() if bench.in_half(i, "final")]
            stuck = lambda x: 100 * sum(any(len(t) > bench.MAX_STEPS for t in r["turns"]) for r in x) / len(x)
            print(f"{name:12} all {sum(r['ok'] for r in rows.values())}/{len(rows)}, odd-numbered {sum(r['ok'] for r in odd)}/{len(odd)}, "
                  f"step limit {stuck(rows.values()):.1f}%")


def verdict():
    half = lambda name: {r["id"]: r for r in bench.lines(Path(f"results/benchmarks/bfcl__{name}.jsonl")) if bench.in_half(r["id"], "final")}
    old, new = half("fix-d"), half(NAME)
    solved = lambda x: sum(r["ok"] for r in x.values())
    stuck = lambda x: 100 * sum(any(len(t) > bench.MAX_STEPS for t in r["turns"]) for r in x.values()) / len(x)
    need = .9 * solved(old)
    ok = len(new) == len(old) and solved(new) >= need and stuck(new) <= 10
    print(f"odd-numbered tasks: fix-d solves {solved(old)}, {NAME} {solved(new)} of {len(new)} (needs {need:.0f}); "
          f"step limit {stuck(old):.1f}% -> {stuck(new):.1f}% (needs 10% or less): {'passes' if ok else 'fails'}")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "random":
        sys.exit(randomised(int(sys.argv[2])))
    commands = {"compare": compare, "states": states, "fit": fit, "gentler": gentler, "verdict": verdict}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    commands[sys.argv[1]]()
