#!/usr/bin/env python3
"""ToolMaze: a public benchmark where tools break on purpose, used here as a test that no edit was built or chosen on.

  python src/maze.py run --only gemma4-e4b fix-d
  python src/maze.py run --only fix-d --guard
  python src/maze.py check            download it, and play the reference answers to see that they pass (no GPU)
  python src/maze.py report

2,000 tasks: 400 workflows, each in five versions. P0 nothing breaks. P1 a tool fails once, with an error. P2 it always fails.
P3 it returns bad data once. P4 it always does. C1 has one way to do the job, so under P2 and P4 the right thing is to stop.
C2 to C4 have other ways round. Tasks, tools, instructions and grading are ToolMaze's own; only the connection to the
model is ours. "Strict" is our addition: ToolMaze passes a run that repeats a broken call until the step limit, and the
strict score does not. Grading is by rules, with no AI judge. https://github.com/Zhudongsheng75/ToolMaze (paper: arXiv 2606.05806)
"""
import argparse, importlib.util, json, multiprocessing, os, subprocess, sys, time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import bench, hunt

DIR = bench.HERE / "bench" / "ToolMaze"
URL, COMMIT = "https://github.com/Zhudongsheng75/ToolMaze", "e44d77e71ddce85fd110e782582dbb6998b8c4e2"
EXTRA = DIR.with_name("maze-packages")
ROUNDS = 25                                         # ToolMaze's own limit
MODES, LEVELS = ("P0", "P1", "P2", "P3", "P4"), ("C1", "C2", "C3", "C4")


def fetch():
    if not (DIR / ".git").exists():
        subprocess.run(["git", "clone", "-q", URL, str(DIR)], check=True)
    subprocess.run(["git", "-C", str(DIR), "checkout", "-q", COMMIT], check=True)
    if len(list((DIR / "data" / "perturbed_tasks").glob("*/*.json"))) < 2000:
        add_packages("pyarrow", "huggingface_hub")      # its downloader needs these
        env = {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, [os.environ.get("PYTHONPATH"), str(EXTRA)]))}
        subprocess.run([sys.executable, "download_data.py"], check=True, cwd=DIR, env=env, stdout=subprocess.DEVNULL)
    connect()


def add_packages(*names):
    """Install any that are missing into bench/maze-packages, leaving the rest of the computer alone."""
    if str(EXTRA) not in sys.path:
        sys.path.append(str(EXTRA))
    missing = [n for n in names if not importlib.util.find_spec(n)]
    if missing:
        print("installing", *missing, flush=True)
        pip = [sys.executable, "-m", "pip"] if importlib.util.find_spec("pip") else ["uv", "pip"]
        subprocess.run([*pip, "install", "-q", "--target", str(EXTRA), *missing], check=True)
        importlib.invalidate_caches()


def connect():
    add_packages("openai")                              # needed to load ToolMaze, though no outside service is used
    if str(DIR) not in sys.path:
        sys.path.insert(0, str(DIR))


def tasks():
    return [json.loads(f.read_text()) for f in sorted((DIR / "data" / "perturbed_tasks").glob("*/*.json"))]


def key(task):
    """Versions of one workflow share the part before "#", so they are kept together when working out the range."""
    base = task["task_id"].removesuffix("_" + task["perturbation_mode"])
    return f"{base}#{task['perturbation_mode']}"


def make_agent(model):
    from evaluation.agents.base_agent import AgentAction, TokenUsage
    from evaluation.agents.openai_agent import OpenAIAgent

    class Agent(OpenAIAgent):
        """ToolMaze's own agent and instructions. Only the request to the model is replaced."""
        def __init__(self):
            self.messages, self.tools, self.errors = [], [], []
            self.perturbation_mode, self.force_p0_prompt = None, False
            self.input_tokens = self.output_tokens = 0
            self.count, self.cut, self.first = 0, False, None

        def initialize(self, task, definitions):
            super().initialize(task, sorted(definitions, key=lambda t: t["name"]))    # it lists them in random order

        def step(self, user_message=None):
            if user_message:
                self.messages.append({"role": "user", "content": user_message})
            stuck = next((e for e in self.errors if self.errors.count(e) >= bench.GUARD), None)
            if model.spec.get("guard") and stuck:                                     # worded as ToolMaze's instructions ask
                return AgentAction(type="final_answer", content=f"Task aborted: the same error came back {bench.GUARD} times: {stuck[:300]}")
            try:
                raw, _ = model.gen(self.messages, self.tools)
            except RuntimeError as e:
                if "HTTP 400" not in str(e):
                    raise
                self.cut = True                                                       # too long for the model
                return AgentAction(type="final_answer", content="")
            calls = bench.calls_in(hunt.clean_text(raw), self.tools)[:1]                                # ToolMaze takes one call at a time
            if not calls:
                return AgentAction(type="final_answer", content=hunt.clean_text(raw))
            name, args = calls[0]
            self.messages.append({**hunt.as_call_message(calls, self.count), **bench.thought(raw)})
            return AgentAction(type="tool_call", tool_name=name, arguments=args if isinstance(args, dict) else {})

        def receive_tool_result(self, name, result, tool_call_index=0):
            text = json.dumps(result, ensure_ascii=False)
            self.messages.append({**hunt.as_tool_message(name, "", self.count), "content": text})
            self.count += 1
            if isinstance(result, dict) and "error" in result:
                self.errors.append(text)
                if model.spec.get("keep") and self.first is None:                     # the moment right after the first error
                    self.first = json.loads(json.dumps({"msgs": self.messages, "tools": self.tools}))

    return Agent()


def play(model, task):
    from evaluation.core.judge import JudgeSystem
    from evaluation.core.sandbox import ExecutionEngine
    agent = make_agent(model)
    engine = ExecutionEngine(task, agent, tools_dir=str(DIR / "tools"))
    trace, _ = engine.run(max_rounds=ROUNDS)
    trace = trace.to_dict()
    verdict = JudgeSystem(template_dir=str(DIR / "data" / "templates")).judge(task, trace)
    calls = [m for m in trace["messages"] if m.get("type") == "tool_call"]
    hit = any(m.get("metadata", {}).get("perturbation_status") == "perturbed" for m in trace["messages"])
    final = [m for m in trace["messages"] if m.get("type") == "final_answer"]
    return {"id": key(task), "ok": bool(verdict["pass"]), "why": verdict["failure_reason"], "calls": [c["tool_call"]["name"] for c in calls],
            "hit": hit, "limit": not final, "too_long": agent.cut, "final": final[-1]["content"][:300] if final else None,
            **({"moment": agent.first} if model.spec.get("keep") else {})}


class Script:
    """Stands in for a model and plays a fixed list of calls."""
    def __init__(self, steps):
        self.steps, self.spec, self.now = steps, {}, 0

    def gen(self, msgs, tools):
        self.now += 1
        if self.now > len(self.steps):
            return "Done.", "stop"
        step = self.steps[self.now - 1]
        args = next((step[k] for k in ("arguments", "args", "input", "tool_input", "parameters") if isinstance(step.get(k), dict)), {})
        self.call = [(step["tool_name"], args)]
        return self, "stop"


def reference(task):
    """Play the benchmark's own reference answer for a task where nothing breaks."""
    steps = task.get("execution_trace") or (task.get("valid_paths") or [{}])[0].get("execution_trace", [])
    model, real = Script(steps), (bench.calls_in, hunt.clean_text, bench.thought)
    bench.calls_in = lambda text, tools: model.call if text is model else []
    hunt.clean_text = lambda text: text
    bench.thought = lambda text: {}
    try:
        return play(model, task)
    finally:
        bench.calls_in, hunt.clean_text, bench.thought = real


def check():
    fetch()
    everything = tasks()
    print(len(everything), "tasks;", {l: sum(t["complexity"] == l for t in everything) for l in LEVELS})
    plain = [t for t in everything if t["perturbation_mode"] == "P0"][::8]
    rows = [reference(t) for t in plain]
    passed = sum(r["ok"] for r in rows)
    print(f"reference answers that pass where nothing breaks: {passed} of {len(rows)}")
    if passed < .9 * len(rows):
        steps = plain[0].get("execution_trace") or plain[0]["valid_paths"][0]["execution_trace"]
        print("Something is off, so do not run this yet. Send this to Claude:", json.dumps(steps[0])[:600])
        print("first failure:", json.dumps(next(r for r in rows if not r["ok"]))[:600])
        sys.exit(1)
    print("ToolMaze is ready")


MODEL = None                                        # each worker process keeps its own connection


def ready(spec, url, think):
    global MODEL
    connect()
    MODEL = hunt.Model(spec, url)
    MODEL.set_mode("think" if think else "no_think", {"enable_thinking": think})


def play_one(task):
    return play(MODEL, task)


def run(spec, url, out, args):
    """ToolMaze reads its 270 tools afresh for every task, which is slow, so tasks are shared among processes."""
    path = out / f"maze__{spec['name']}.jsonl"
    done = {r["id"] for r in bench.lines(path)} if path.exists() else set()
    todo = [t for t in tasks() if key(t) not in done]
    todo = [t for t in todo if not args.versions or t["perturbation_mode"] in args.versions]
    todo = todo[::max(1, len(todo) // args.limit)][:args.limit] if args.limit else todo
    began, count, failed = time.time(), 0, []
    with path.open("a") as f, ProcessPoolExecutor(args.workers, multiprocessing.get_context("spawn"), ready, (spec, url, args.think)) as pool:
        for job in as_completed([pool.submit(play_one, t) for t in todo]):
            count += 1
            try:
                f.write(json.dumps(job.result()) + "\n")
                f.flush()
            except Exception as e:
                failed.append(repr(e)[:200])
                if len(failed) == 1:
                    print(f"  a task could not be played: {failed[0]}", flush=True)
                if len(failed) > 50:
                    pool.shutdown(cancel_futures=True)
                    raise RuntimeError("too many tasks could not be played") from e
            if count % 200 == 0 or count == len(todo):
                left = (time.time() - began) / count * (len(todo) - count) / 60
                print(f"  maze {count}/{len(todo)} done, about {left:.0f} min left", flush=True)
    if failed:
        print(f"  {len(failed)} tasks could not be played; run this again to retry them", flush=True)


def finished(name, out=Path("results/benchmarks")):
    path = out / f"maze__{name}.jsonl"
    return path.exists() and len({r["id"] for r in bench.lines(path)}) >= 2000


def report(out):
    rows = {f.stem.removeprefix("maze__"): {r["id"]: r for r in bench.lines(f)} for f in sorted(out.glob("maze__*.jsonl"))}
    rows = {n: r for n, r in rows.items() if r}
    order = [n for n in ("gemma4-e4b", "fix-d", "fix-d-guard") if n in rows] + [n for n in rows if n not in ("gemma4-e4b", "fix-d", "fix-d-guard")]
    pct = lambda rs, f=lambda r: r["ok"]: f"{100 * sum(map(f, rs)) / len(rs):.1f}%" if rs else "-"
    strict = lambda x: x["ok"] and not x["limit"]
    is_stop = lambda i: i.startswith("C1") and i[-2:] in ("P2", "P4")
    cols = {"broken": lambda i: i[-2:] != "P0", "nothing breaks": lambda i: i.endswith("P0"), "fails once": lambda i: i.endswith("P1"),
            "always fails": lambda i: i.endswith("P2"), "bad once": lambda i: i.endswith("P3"), "always bad": lambda i: i.endswith("P4"),
            "must stop": is_stop, "must go on": lambda i: i[-2:] != "P0" and not is_stop(i)}
    print('TOOLMAZE: tasks solved. The main score is "broken": the 1,600 tasks where a tool breaks')
    print(f"{'':20}{'tasks':>7}" + "".join(f"{c:>16}" for c in cols) + f"{'broken, strict':>16}{'calls per task':>16}{'hit step limit':>16}")
    for n in order:
        r = rows[n]
        print(f"{n:20}{len(r):>7}" + "".join(f"{pct([x for i, x in r.items() if f(i)]):>16}" for f in cols.values())
              + f"{pct([x for i, x in r.items() if cols['broken'](i)], strict):>16}"
              + f"{sum(len(x['calls']) for x in r.values()) / len(r):>16.1f}{pct(list(r.values()), lambda x: x['limit']):>16}")
    base = rows.get("gemma4-e4b", {})
    for n in order[1:]:
        for label in ("broken", "must stop", "must go on"):
            a, b = ({i: x["ok"] for i, x in r.items() if cols[label](i)} for r in (base, rows[n]))
            if a.keys() & b.keys():
                print(f"{n} against gemma4-e4b, {label}: {bench.versus(a, b)}")
        a, b = ({i: strict(x) for i, x in r.items() if cols["broken"](i)} for r in (base, rows[n]))
        if a.keys() & b.keys():
            print(f"{n} against gemma4-e4b, broken, strict: {bench.versus(a, b)}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["run", "check", "report"])
    p.add_argument("--only", nargs="+", default=[])
    p.add_argument("--out", type=Path, default=Path("results/benchmarks"))
    p.add_argument("--guard", action="store_true")
    p.add_argument("--think", action="store_true")
    p.add_argument("--workers", type=int, default=16)
    p.add_argument("--port", type=int, default=8123)
    p.add_argument("--server")
    p.add_argument("--limit", type=int)
    p.add_argument("--versions", nargs="+", choices=MODES, help="only these versions of the tasks")
    p.add_argument("--keep", action="store_true", help="also save the conversation up to the first error")
    a = p.parse_args()
    if a.command == "report":
        return report(a.out)
    if a.command == "check":
        return check()
    fetch()
    a.out.mkdir(exist_ok=True)
    table = {m["name"]: m for f in ("models.json", "models-edited.json") if Path(f).exists() for m in json.loads(Path(f).read_text())}
    for name in a.only:
        full = name + ("-guard" if a.guard else "") + ("-think" if a.think else "")
        if finished(full, a.out):
            print(f"{full}: already done")
            continue
        print(f"\n{full}", flush=True)
        spec, proc, log = table[name], None, None
        try:
            url = a.server or f"http://127.0.0.1:{a.port}"
            if not a.server:
                log = open(a.out / f"{name}.vllm.log", "w")
                proc = hunt.start_and_wait({**spec, "max_len": 32768}, a.port, log)
            run({**spec, "name": full, "guard": a.guard, "keep": a.keep}, url, a.out, a)
        except Exception as e:
            print(f"  stopped: {e!r}"[:400], flush=True)
        finally:
            if proc:
                hunt.stop(proc)
            if log:
                log.close()
    report(a.out)


if __name__ == "__main__":
    main()
