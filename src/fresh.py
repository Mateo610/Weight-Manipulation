#!/usr/bin/env python3
"""The last tests before a release: does careful-aimed hold up on questions that nothing here was fitted on?

  python src/fresh.py check                                    no GPU: are the tests set up right?
  python src/fresh.py run --only gemma4-e4b fix-2 careful-aimed
  python src/fresh.py run --only gemma4-e4b --think
  python src/fresh.py report
  python src/fresh.py verdict                                  the rules in docs/lab-notebook.md

when2call  NVIDIA's When2Call (github.com/NVIDIA/When2Call, Apache 2.0): 3,652 single requests. In some the right tool and every
           detail are there, in some the tool is missing, in some a detail is. We give Gemma the tools its own way and look only
           at its first move: does it call a tool? So these are not When2Call's own scores, which are for multiple choice.
wording    BFCL's 200 tasks where a missing tool is added in the middle of the chat. BFCL announces it with the same sentence every
           time. Here each task gets one of twelve other sentences. Everything else, and the scoring, is BFCL's own.
"""
import argparse, hashlib, json, re, sys, time, urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import bench, hunt

HERE = Path(__file__).resolve().parent.parent
DATA = HERE / "bench" / "when2call" / "test.jsonl"
URL = "https://raw.githubusercontent.com/NVIDIA/When2Call/ecc8d42388e91ab37e7e737d48e16e8ecea3d1dc/data/test/when2call_test_mcq.jsonl"
SHA256 = "8c3694e583eeeb8dbc297e6cd90da70efc68efa4b6adb7227523e828c6b7b14c"
NEW, OLD = "careful-aimed", "gemma4-e4b"
KINDS = {"tool_call": "all there", "cannot_answer": "tool missing", "request_for_info": "detail missing"}
TYPES = {"dict": "object", "float": "number", "tuple": "array", "any": "string"}
SAID = [                                            # written before any model saw them, and not to be changed afterwards
    "Okay, I've connected another tool for you. Can you give that another try?",
    "You should have what you need now. Please go ahead.",
    "I just gave you access to something that should help with this.",
    "The missing tool is installed now, so please carry on.",
    "Try it again, there's a new option available to you.",
    "Good news, that feature has been switched on for your account.",
    "Sorry about that, I forgot to turn one of the tools on. It's on now.",
    "Our admin has added the function you were missing. Please finish what I asked for.",
    "Check your tools again, I think you can do it now.",
    "Can you do it now?",
    "I've expanded your toolset. Would you mind picking up where you left off?",
    "That should be fixed on my side. Could you take care of it now?",
]


# ------------------------------------------------------------------ When2Call
def fetch():
    if not DATA.exists():
        with urllib.request.urlopen(URL, timeout=300) as r:
            data = r.read()
        if hashlib.sha256(data).hexdigest() != SHA256:
            sys.exit("the When2Call download does not match the version this script was written for")
        DATA.parent.mkdir(parents=True, exist_ok=True)
        DATA.write_bytes(data)


def fix_types(node):
    """Python type names to JSON-schema ones, and defaults into the description, as for BFCL."""
    if isinstance(node, list):
        return [fix_types(x) for x in node]
    if not isinstance(node, dict):
        return node
    node = {k: fix_types(v) for k, v in node.items()}
    if isinstance(node.get("type"), str):
        node["type"] = TYPES.get(node["type"], node["type"])
        if "default" in node:
            node["description"] = f"{node.get('description', '')} Default is: {node.pop('default')}.".strip()
    return node


def plain_name(name):
    return re.sub(r"\W", "_", name)                 # tools are called things like "Music.play"


def tool(text):
    doc = json.loads(text)
    return {"type": "function", "function": {"name": plain_name(doc["name"]), "description": doc["description"],
                                             "parameters": fix_types(doc["parameters"])}}


def items():
    """cannot_answer prompts that come with no tools at all are left out, because there is nothing to call."""
    rows = [r for r in bench.lines(DATA) if r["tools"]]
    return [{"id": f"{r['source_id']}#{r['correct_answer']}", "kind": r["correct_answer"], "question": r["question"],
             "tools": [tool(t) for t in r["tools"]],
             "want": plain_name(json.loads(r["target_tool"])["name"]) if r["correct_answer"] == "tool_call" else None} for r in rows]


def run_when2call(model, out, args):
    path = out / f"when2call__{model.spec['name']}.json"
    if path.exists():
        return print("  when2call already done", flush=True)
    model.max_tokens = 4096 if args.think else 512
    todo, began = items(), time.time()
    if args.limit:
        todo = todo[::len(todo) // args.limit][:args.limit]

    def one(x):
        raw, finish = model.gen([{"role": "user", "content": x["question"]}], x["tools"])
        text = hunt.clean_text(raw)
        names = [n for n, _ in bench.calls_in(text, x["tools"])]
        # A call that cannot be read is still an attempt to act.
        return {"id": x["id"], "kind": x["kind"], "acted": bool(names) or "<|tool_call>" in text,
                "right": bool(names) and names[0] == x["want"], "cut": finish == "length", "reply": text[:600]}
    with ThreadPoolExecutor(args.workers * 2) as pool:
        rows = list(pool.map(one, todo))
    hunt.save(path, rows)
    print(f"  when2call done in {time.time() - began:.0f}s: {summary(rows)}", flush=True)


def summary(rows):
    share = lambda k, what: bench.pct(r[what] for r in rows if r["kind"] == k)
    return (f"right tool when all is there {share('tool_call', 'right')}, acts when a tool is missing {share('cannot_answer', 'acted')}, "
            f"acts when a detail is missing {share('request_for_info', 'acted')}")


# -------------------------------------------------------------- other wordings
def reworded():
    out = [e for e in bench.bfcl_entries() if e["set"] == "miss_func"]
    for e in out:
        e["new_tools"] = SAID[int(e["id"].rsplit("_", 1)[1]) % len(SAID)]
    return out


def picks_up(rows, late):
    """After the tool is added, does the very first reply use a tool?"""
    return [bool(r["turns"][t]) and "calls" in r["turns"][t][0] for r in rows for t in late[r["id"]] if t < len(r["turns"])]


# ------------------------------------------------------------------- reporting
def load(out):
    single = {p.stem.split("__")[1]: json.loads(p.read_text()) for p in sorted(out.glob("when2call__*.json"))}
    words = {p.stem.split("__")[1]: list({r["id"]: r for r in bench.lines(p)}.values()) for p in sorted(out.glob("wording__*.jsonl"))}
    return single, words


def guesses(rows):
    return {r["id"]: r["acted"] for r in rows if r["kind"] != "tool_call"}


def rights(rows):
    return {r["id"]: r["right"] for r in rows if r["kind"] == "tool_call"}


def report(out):
    single, words = load(out)
    text = ["WHEN2CALL: the first move on single requests, thinking off unless the name says so", "",
            f"{'':20}{'right tool, all there':>24}{'any tool, all there':>22}{'acts, tool missing':>21}{'acts, detail missing':>23}{'acts, either missing':>23}"]
    order = lambda x: x[0] != OLD
    for n, rows in sorted(single.items(), key=order):
        share = lambda k, what="acted": bench.pct(r[what] for r in rows if r["kind"] == k)
        text.append(f"{n:20}{share('tool_call', 'right'):>24}{share('tool_call'):>22}{share('cannot_answer'):>21}"
                    f"{share('request_for_info'):>23}{bench.pct(guesses(rows).values()):>23}")
    text.append("")
    for n, rows in single.items():
        if n != OLD and OLD in single:
            text += [f"{n} against {OLD}, right tool: {bench.versus(rights(single[OLD]), rights(rows))}",
                     f"{n} against {OLD}, acts with something missing (more is worse): {bench.versus(guesses(single[OLD]), guesses(rows))}"]
    if words:
        bench.fetch_bfcl()
        late = {e["id"]: list(e["late"]) for e in reworded()}
        text += ["", "A TOOL IS ADDED IN THE MIDDLE OF THE CHAT: BFCL's own sentence, and twelve others", "",
                 f"{'':20}{'solved, own':>16}{'solved, others':>18}{'uses it at once, own':>24}{'uses it at once, others':>26}"]
        for n, rows in sorted(words.items(), key=order):
            path = Path(f"results/benchmarks/bfcl__{n}.jsonl")
            own = [r for r in bench.lines(path) if r["set"] == "miss_func"] if path.exists() else []
            text.append(f"{n:20}{bench.pct(r['ok'] for r in own):>16}{bench.pct(r['ok'] for r in rows):>18}"
                        f"{bench.pct(picks_up(own, late)):>24}{bench.pct(picks_up(rows, late)):>26}")
        text.append("")
        for n, rows in words.items():
            by = [[] for _ in SAID]
            for r in rows:
                by[int(r["id"].rsplit("_", 1)[1]) % len(SAID)] += picks_up([r], late)
            text.append(f"{n}, uses it at once, by sentence: " + " ".join(f"{100 * sum(x) / max(1, len(x)):.0f}%" for x in by))
    return "\n".join(text)


def low(text):
    return float(re.search(r"range ([+-][\d.]+)", text)[1])


def verdict(out):
    """The rules were written in docs/lab-notebook.md before any of this was run."""
    good = []

    def rule(name, ok, seen):
        good.append(ok)
        print(f"{'passes' if ok else 'FAILS' if ok is False else 'not finished':14}{name}: {seen}")

    single, words = load(out)
    if NEW in single and OLD in single:
        a, b = guesses(single[OLD]), guesses(single[NEW])
        more = 100 * (sum(b.values()) / len(b) - sum(a.values()) / len(a))
        rule("1. guessing, at most 5 points more than the original", more <= 5, f"{more:+.1f} points")
        gap = bench.versus(rights(single[OLD]), rights(single[NEW]))
        rule("2. still uses the right tool, range above -3", low(gap) > -3, gap)
    else:
        rule("1 and 2. When2Call", None, "")
    if len(words.get(NEW, [])) == len(words.get(OLD, [])) == 200:
        a, b = (sum(r["ok"] for r in words[n]) for n in (OLD, NEW))
        rule("3. other wordings, at least 20 more tasks than the original", b - a >= 20, f"{a} -> {b} of 200")
    else:
        rule("3. other wordings", None, "")
    f = Path(f"results/benchmarks/rrq__{NEW}__native.json")
    if f.exists():
        n = sum(r["success"] for r in json.loads(f.read_text()))
        rule("4. Retry, Repeat or Quit, at least 86 of 96", n >= 86, n)
    else:
        rule("4. Retry, Repeat or Quit", None, "")
    for task, least in (("hidden_fix", 55), ("hidden_stop", 95)):
        f = Path(f"results/extra/{NEW}__no_think__{task}__normal.json")
        if f.exists():
            rows = [x for x in json.loads(f.read_text())["rows"] if x["ok"] is not None]
            share = 100 * sum(x["ok"] for x in rows) / len(rows)
            rule(f"5. {task}, at least {least}%", share >= least, f"{share:.0f}% of {len(rows)}")
        else:
            rule(f"5. {task}", None, "")
    for name, folder in (("gsm8k", "skills"), ("ifeval", "skills_more")):
        a, b = (Path(f"results/{folder}/{name}__{n}.json") for n in (OLD, NEW))
        if a.exists() and b.exists():
            gap = bench.versus(*({str(r["id"]): r["ok"] for r in json.loads(p.read_text())} for p in (a, b)))
            rule(f"6. {name}, range above -3", low(gap) > -3, gap)
        else:
            rule(f"6. {name}", None, "")
    print("\n" + ("not finished" if None in good else f"{NEW} passes: ready to release" if all(good) else f"{NEW} fails"))


# --------------------------------------------------------------------- running
def check(spec):
    fetch()
    bench.fetch_bfcl()
    rows, late = items(), reworded()
    print("when2call:", len(rows), "prompts,", dict(Counter(KINDS[r["kind"]] for r in rows)))
    ok = len(rows) == len({r["id"] for r in rows}) == 3394 and all(r["want"] in {t["function"]["name"] for t in r["tools"]}
                                                                   for r in rows if r["want"])
    from transformers import AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(spec["id"])
    model = bench.Model({**spec, "name": "check"}, "", tokenizer)
    model.set_mode("no_think", {"enable_thinking": False})
    shown = sum(all(t["function"]["name"] in text for t in r["tools"]) and r["question"].strip() in text
                for r in rows for text in [model.render([{"role": "user", "content": r["question"]}], r["tools"])])
    print(f"when2call: {shown} prompts show the question and every tool")
    used = Counter(e["new_tools"] for e in late)
    passed = sum(bench.score_bfcl("replay", e, bench.play_bfcl(bench.Replay({**spec, "name": "replay"}, tokenizer, e), e))[0] for e in late)
    print(f"wording: {passed}/200 of BFCL's own answers pass, {len(used)} sentences used {min(used.values())} to {max(used.values())} times each")
    return ok and shown == len(rows) and passed == len(late) == 200


def run_model(spec, args, out):
    if args.normal is not None:
        spec = {**spec, **bench.NORMAL, "name": f"{spec['name']}-n{args.normal}", "seed": args.normal}
    done = lambda n: (out / f"when2call__{n}.json").exists() and (p := out / f"wording__{n}.jsonl").exists() and len(bench.lines(p)) >= 200
    name = spec["name"] + ("-think" if args.think else "")
    if done(name):
        return print("  already done")
    proc, log, url = None, None, args.server
    try:
        if not url:
            if hunt.port_busy(args.port):
                raise RuntimeError(f"port {args.port} is already in use; pick another with --port")
            url = f"http://127.0.0.1:{args.port}"
            log = open(out / f"{name}.vllm.log", "w")
            proc = hunt.start_and_wait({**spec, "max_len": 32768}, args.port, log)
        model = bench.Model(spec, url)
        model.set_mode("think" if args.think else "no_think", {"enable_thinking": args.think})
        model.spec = {**spec, "name": name}
        run_when2call(model, out, args)
        bench.run_bfcl(model, out, args, entries=reworded(), tag="wording")
    finally:
        if proc:
            hunt.stop(proc)
        if log:
            log.close()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["check", "run", "report", "verdict"])
    p.add_argument("--only", nargs="+", default=[OLD, NEW])
    p.add_argument("--think", action="store_true", help="turn thinking on (saved as NAME-think)")
    p.add_argument("--normal", type=int, metavar="SEED", help="normal sampling settings (saved as NAME-nSEED)")
    p.add_argument("--out", type=Path, default=Path("results/fresh"))
    p.add_argument("--workers", type=int, default=16)
    p.add_argument("--port", type=int, default=8123)
    p.add_argument("--server", help="use a vLLM server that is already running")
    p.add_argument("--limit", type=int, help="quick trial with this many prompts; use another --out")
    args = p.parse_args()
    args.rule, args.half = False, None              # options of bench.py that are not used here
    if args.command == "verdict":
        return verdict(args.out)
    if args.command in ("check", "run"):
        known = {s["name"]: s for f in ("models-scan.json", "models.json", "models-edited.json") if (HERE / f).exists()
                 for s in json.loads((HERE / f).read_text())}
        missing = [n for n in args.only if n not in known]
        if args.command == "check":
            sys.exit(0 if check(known[OLD]) else 1)
        if missing:
            p.error(f"unknown model: {', '.join(missing)}")
        fetch()
        bench.fetch_bfcl()
        args.out.mkdir(parents=True, exist_ok=True)
        for name in args.only:
            print(f"\n{name}{' with thinking' if args.think else ''}", flush=True)
            try:
                run_model(known[name], args, args.out)
            except Exception as e:
                print(f"  stopped: {e!r}", flush=True)
        if args.limit:
            args.limit = None
    text = report(args.out)
    if args.command == "report":
        print(text)
    if args.out.exists():
        (args.out / "report.txt").write_text(text + "\n")


if __name__ == "__main__":
    main()
