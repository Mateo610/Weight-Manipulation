#!/usr/bin/env python3
"""Run two public tool-calling benchmarks on the original and edited models.

  python src/bench.py run --only gemma4-e4b fix-d            both benchmarks
  python src/bench.py run --only fix-d --tests rrq           one of them
  python src/bench.py run --only fix-d --limit 8             a quick trial (kept apart from real results)
  python src/bench.py check                                  no GPU: replays BFCL's own answers, must score 100%
  python src/bench.py run --only gemma4-e4b --think          the original with thinking on
  python src/bench.py report

rrq   "Retry, Repeat or Quit" (github.com/farhab9738/Retry-Repeat-Quit, MIT): 96 tasks where a tool may fail.
bfcl  Berkeley Function Calling Leaderboard v4, multi-turn part (Apache 2.0): 800 long tasks.

Both are downloaded at a fixed version into bench/. Their own tasks, simulated tools and scoring are used
unchanged; only the model call is ours, so every prompt goes through Gemma's own chat template, with thinking
off unless --think is given. Safe to stop and start again.
"""
import argparse, ast, builtins, copy, hashlib, io, json, math, random, re, subprocess, sys, threading, time
import urllib.request, zipfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import hunt

HERE = Path(__file__).resolve().parent.parent                # the top of the repository
RRQ_URL, RRQ_COMMIT = "https://github.com/farhab9738/Retry-Repeat-Quit", "5e262f044e53cadc409202559f15d7bb2805002f"
BFCL_VERSION = "2026.3.23"
BFCL_SHA256 = "3bb6dfa5f0c68ad403c9ec50b00db2bb3b4cc9b38ab1ff33f48fe30d853d3a0a"
RRQ_DIR, BFCL_DIR = HERE / "bench" / "rrq", HERE / "bench" / "bfcl"


# ------------------------------------------------------------------ downloads
def fetch_rrq():
    if not (RRQ_DIR / ".git").exists():
        subprocess.run(["git", "clone", "-q", RRQ_URL, str(RRQ_DIR)], check=True)
    subprocess.run(["git", "-C", str(RRQ_DIR), "checkout", "-q", RRQ_COMMIT], check=True)
    sys.path.append(str(RRQ_DIR / "src"))


def fetch_bfcl():
    if not (BFCL_DIR / "bfcl_eval").exists():
        with urllib.request.urlopen(f"https://pypi.org/pypi/bfcl-eval/{BFCL_VERSION}/json", timeout=60) as r:
            link = next(u["url"] for u in json.load(r)["urls"] if u["filename"].endswith(".whl"))
        with urllib.request.urlopen(link, timeout=300) as r:
            wheel = r.read()
        if hashlib.sha256(wheel).hexdigest() != BFCL_SHA256:
            sys.exit("the BFCL download does not match the version this script was written for")
        part = BFCL_DIR.with_suffix(".partial")
        zipfile.ZipFile(io.BytesIO(wheel)).extractall(part)
        part.rename(BFCL_DIR)
    sys.path.append(str(BFCL_DIR))


# ------------------------------------------------------------------ the model
class Model(hunt.Model):
    """hunt.Model, but its slow template checks run only until one prompt with past calls has passed."""
    checked = False
    cost = threading.local()                        # each task runs in one thread, so this adds up one task's replies

    def note_cost(self, usage, seconds):
        c = self.cost.__dict__
        c["replies"], c["tokens"] = c.get("replies", 0) + 1, c.get("tokens", 0) + usage.get("completion_tokens", 0)
        c["seconds"] = c.get("seconds", 0) + seconds

    def render(self, msgs, tools):
        if self.checked:
            return self.template(msgs, tools)
        text = super().render(msgs, tools)
        self.checked = any(m.get("tool_calls") for m in msgs)
        return text


def typed(value, schema):
    """Qwen writes every value as plain text, so turn it into the type that the tool asks for."""
    value, kind = value.strip("\n"), (schema or {}).get("type", "string")
    if kind == "string":
        return value
    if kind == "boolean":
        return {"true": True, "false": False}.get(value.strip().lower(), value)
    value = hunt.scalar(value)
    if kind == "integer" and isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def calls_in(text, tools):
    """The calls in a reply as [(name, arguments)]."""
    if "<function=" not in text:
        return hunt.parse_calls(text)[0]
    schemas = {t["function"]["name"]: t["function"]["parameters"].get("properties", {}) for t in tools}
    return [(m[1], {k: typed(v, schemas.get(m[1], {}).get(k)) for k, v in
                    re.findall(r"<parameter=([\w.-]+)>(.*?)</parameter>", m[2], re.S)})
            for m in re.finditer(r"<function=([\w.-]+)>(.*?)(?:</function>|</tool_call>|$)", text, re.S)]


def thought(text):
    """The model's private reasoning, which it expects to see again until it finishes its turn."""
    if "</think>" in text:                          # Qwen: the opening tag is part of the prompt
        text = text.rsplit("</think>", 1)[0].strip()
        return {"reasoning_content": text} if text else {}
    found = re.search(r"<\|channel>thought\n(.*?)<channel\|>", text, re.S)
    return {"reasoning": found[1].strip()} if found and found[1].strip() else {}


def in_half(task_id, half):
    """BFCL tasks with even numbers may guide choices between edits; odd ones are kept for the final score."""
    return half is None or int(task_id.rsplit("_", 1)[1]) % 2 == (half == "final")


# ------------------------------------------------------- Retry, Repeat or Quit
# native = tools given the way Gemma expects them; rule = native plus our one-line prompt rule;
# json = the paper's main setup, where tools and calls are JSON text in the prompt.
RRQ_ARMS = {"native": "native", "rule": "native", "json": "verbatim"}


def to_gemma(messages):
    """Ollama-style messages, as this benchmark writes them, to the ones hunt.Model takes."""
    out, waiting, count = [], [], 0
    for m in messages:
        if m.get("tool_calls"):
            calls = [(c["function"]["name"], c["function"]["arguments"]) for c in m["tool_calls"]]
            out.append(hunt.as_call_message(calls, count))
            waiting = list(range(count, count + len(calls)))
            count += len(calls)
        elif m["role"] == "tool":
            out.append({"role": "tool", "tool_call_id": f"call{waiting.pop(0):05d}", "name": m["tool_name"],
                        "content": m["content"]})
        else:
            out.append({"role": m["role"], "content": m["content"]})
    return out


def rrq_backend(model, arm):
    from tcr.backends import Backend, ChatResult

    thoughts = {}                                   # the benchmark does not hand reasoning back, so keep it here

    class Ours(Backend):
        name = model.spec["name"]

        def chat(self, messages, fmt=None, tools=None):
            msgs = to_gemma(messages)
            acts = [m for m in msgs if m.get("tool_calls")]
            replies = [m["content"] for m in msgs if m["role"] == "tool" and is_error(m["content"])]
            stuck = next((r for r in replies if replies.count(r) >= GUARD), None)
            if model.spec.get("guard") and stuck:
                return ChatResult(content=GIVE_UP.format(GUARD, stuck[:300]))
            for n, m in enumerate(acts):
                m.update(thoughts.get((messages[1]["content"], n), {}))
            if arm == "rule":
                msgs[0]["content"] += hunt.RETRY_RULE
            try:
                raw = model.gen(msgs, tools)[0]
            except Exception as e:
                return ChatResult(error=repr(e)[:400])
            text, thoughts[messages[1]["content"], len(acts)] = hunt.clean_text(raw), thought(raw)
            calls = calls_in(text, tools) if tools else []
            if calls:
                return ChatResult(tool_calls=[{"function": {"name": n, "arguments": a}} for n, a in calls])
            return ChatResult(content=text)
    return Ours()


def run_rrq(model, out, args):
    from tcr.multistep import generate_tasks, run_episode
    model.max_tokens = 2048 if args.think else 384  # the paper's limits, with and without thinking; 8 replies
    tasks = generate_tasks(n_per_cell=8, seed=0)[::12 if args.limit else 1]
    for arm, condition in RRQ_ARMS.items():
        path = out / f"rrq__{model.spec['name']}__{arm}.json"
        if path.exists():
            continue
        backend = rrq_backend(model, arm)
        with ThreadPoolExecutor(args.workers) as pool:
            rows = list(pool.map(lambda t: run_episode(backend, t, condition, max_steps=8, record_probe=False), tasks))
        failed = [r["transport_error"] for r in rows if r["transport_error"]]
        if failed:
            print(f"  rrq  {arm:7} {len(failed)} errors, not saved: {failed[0]}", flush=True)
            continue
        hunt.save(path, rows)
        print(f"  rrq  {arm:7} {100 * sum(r['success'] for r in rows) / len(rows):.0f}% solved", flush=True)


# ------------------------------------------------------------- BFCL multi-turn
BFCL_SETS = ("base", "miss_func", "miss_param", "long_context")
NEW_TOOLS = "I have updated some more functions you can choose from. What about now?"    # BFCL's own wording
MAX_STEPS = 20                                                                            # BFCL's own limit
TYPES = {"dict": "object", "float": "number"}


def lines(path):
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]


def plain_types(node):
    """BFCL's type names to JSON-schema ones, with defaults written into the description as BFCL does for Gemini."""
    for value in node.values():
        if value["type"] == "float":
            value["description"] = value.get("description", "") + " This is a float type value."
        value["type"] = TYPES.get(value["type"], value["type"])
        value.setdefault("description", "")
        if "default" in value:
            value["description"] += f" Default is: {value.pop('default')}."
        if "properties" in value:
            plain_types(value["properties"])
        if "items" in value:
            value["items"]["type"] = TYPES.get(value["items"]["type"], value["items"]["type"])
            if "properties" in value["items"]:
                plain_types(value["items"]["properties"])


def bfcl_tool(doc):
    doc = copy.deepcopy(doc)
    plain_types(doc["parameters"]["properties"])
    doc["parameters"]["type"] = "object"
    doc["description"] += (" Note that the provided function is in Python 3 syntax."
                           f" The response field has the following schema: {json.dumps(doc.pop('response'))}")
    return {"type": "function", "function": doc}


def bfcl_entries():
    from bfcl_eval.constants.executable_backend_config import MULTI_TURN_FUNC_DOC_FILE_MAPPING as FILES
    data = BFCL_DIR / "bfcl_eval" / "data"
    docs = {c: lines(data / "multi_turn_func_doc" / f) for c, f in FILES.items()
            if (data / "multi_turn_func_doc" / f).exists()}
    out = []
    for name in BFCL_SETS:
        file = f"BFCL_v4_multi_turn_{name}.json"
        truth = {x["id"]: x["ground_truth"] for x in lines(data / "possible_answer" / file)}
        for e in lines(data / file):
            tools = [bfcl_tool(d) for c in e["involved_classes"] for d in docs[c]]
            late = {int(t): [x for x in tools if x["function"]["name"] in names]
                    for t, names in e.get("missed_function", {}).items()}
            held = {x["function"]["name"] for xs in late.values() for x in xs}
            out.append({**e, "set": name, "truth": truth[e["id"]], "late": late,
                        "tools": [x for x in tools if x["function"]["name"] not in held]})
    return out


def as_python(name, args):
    """One call as the Python text BFCL runs. Values are always quoted and odd names can only fail."""
    if not name.isidentifier() or hasattr(builtins, name):
        name = "unknown_tool"
    if all(k.isidentifier() for k in args):
        return f"{name}({','.join(f'{k}={v!r}' for k, v in args.items())})"
    return f"{name}(**{args!r})"


def is_error(result):
    if result.startswith("Error during execution"):
        return True
    try:
        value = json.loads(result)
    except ValueError:
        return False
    return isinstance(value, dict) and "error" in value


GUARD = 3                                           # --guard: end the turn when one error has come back this many times
GIVE_UP = "I could not finish this. The same error came back {} times: {}"


RUNNING = threading.Lock()                          # the simulated maths tool shares one global precision setting


def play_bfcl(model, entry):
    """BFCL's own loop for models with built-in tool calling: act until a reply has no call, then the next turn."""
    from bfcl_eval.eval_checker.multi_turn_eval.multi_turn_utils import execute_multi_turn_func_call
    msgs, tools, turns, count = [], list(entry["tools"]), [], 0
    if model.spec.get("rule"):
        msgs.append({"role": "system", "content": hunt.RETRY_RULE.strip()})
    for t, said in enumerate(entry["question"]):
        if t in entry["late"]:
            tools += entry["late"][t]
            said = [{"role": "user", "content": entry.get("new_tools", NEW_TOOLS)}]
        msgs += said
        turns.append([])
        seen = []
        while True:
            raw = model.gen(msgs, tools)[0]
            text = hunt.clean_text(raw)
            calls = calls_in(text, tools)
            if not calls:
                turns[-1].append({"text": text})
                msgs.append({"role": "assistant", "content": text or "..."})
                break
            code = [as_python(n, a) for n, a in calls]
            with RUNNING:
                results, _ = execute_multi_turn_func_call(
                    code, entry["initial_config"], entry["involved_classes"], model.spec["name"], entry["id"],
                    long_context=entry["set"] == "long_context", is_evaL_run=False)
            turns[-1].append({"calls": code, "errors": [r[:300] for r in results if is_error(r)]})
            msgs.append({**hunt.as_call_message(calls, count), **thought(raw)})
            for i, ((name, _), result) in enumerate(zip(calls, results)):
                msgs.append({**hunt.as_tool_message(name, "", count + i), "content": result})
            count += len(calls)
            if model.spec.get("guard"):             # code around the model, not part of its weights
                seen += [r for r in results if is_error(r)]
                stuck = next((r for r in seen if seen.count(r) >= GUARD), None)
                if stuck:
                    turns[-1].append({"text": GIVE_UP.format(GUARD, stuck[:300]), "guard": True})
                    msgs.append({"role": "assistant", "content": turns[-1][-1]["text"]})
                    break
            if len(turns[-1]) > MAX_STEPS:
                return turns
    return turns


def score_bfcl(name, entry, turns):
    from bfcl_eval.eval_checker.multi_turn_eval.multi_turn_checker import multi_turn_checker
    if len(turns) != len(entry["truth"]):
        return False, "too_many_steps"
    done = [[step["calls"] for step in turn if "calls" in step] for turn in turns]
    with RUNNING:
        verdict = multi_turn_checker(done, entry["truth"], entry, f"multi_turn_{entry['set']}", name)
    return verdict["valid"], verdict.get("error_type", "ok").split(":")[-1]


def run_bfcl(model, out, args, entries=None, tag="bfcl"):
    model.max_tokens = 4096 if args.think else 1024
    if args.rule:                                   # the original with one line of advice in the prompt
        model.spec = {**model.spec, "name": model.spec["name"] + "-rule", "rule": True, "id": model.spec["id"]}
    path = out / f"{tag}__{model.spec['name']}.jsonl"
    have = {r["id"] for r in lines(path)} if path.exists() else set()
    entries = entries or bfcl_entries()
    if args.limit:
        entries = [e for s in BFCL_SETS for e in [x for x in entries if x["set"] == s][::200 // args.limit][:args.limit]]
    todo = [e for e in entries if e["id"] not in have and in_half(e["id"], args.half)]
    if not todo:
        return
    lock, began, errors = threading.Lock(), time.time(), []

    def one(entry):
        turns = []
        model.cost.__dict__.clear()
        try:
            turns = play_bfcl(model, entry)
            ok, why = score_bfcl(model.spec["name"], entry, turns)
        except RuntimeError as e:
            if "HTTP 400" not in str(e) or "context" not in str(e) and "maximum" not in str(e):
                raise
            ok, why = False, "too_long"             # the conversation no longer fits
        row = {"id": entry["id"], "set": entry["set"], "ok": ok, "why": why, "turns": turns,
               "cost": {k: round(v, 2) for k, v in model.cost.__dict__.items()}}
        with lock, path.open("a") as f:
            f.write(json.dumps(row) + "\n")

    with ThreadPoolExecutor(args.workers) as pool:
        jobs = [pool.submit(one, e) for e in todo]
        for n, job in enumerate(as_completed(jobs), 1):
            if job.exception():
                errors.append(repr(job.exception())[:300])
            if n % 50 == 0 or n == len(todo):
                left = (time.time() - began) / n * (len(todo) - n) / 60
                print(f"  {tag} {n}/{len(todo)} done, about {left:.0f} min left", flush=True)
    if errors:
        print(f"  {tag} {len(errors)} tasks failed to run and will be tried again next time: {errors[0]}", flush=True)


class Replay(Model):
    """Stands in for a perfect model: gives BFCL's own answers, written in Gemma's call format."""

    def __init__(self, spec, tokenizer, entry):
        super().__init__(spec, "", tokenizer)
        self.set_mode("no_think", {"enable_thinking": False})
        self.entry = entry
        every = entry["tools"] + [t for ts in entry["late"].values() for t in ts]
        self.params = {t["function"]["name"]: list(t["function"]["parameters"]["properties"]) for t in every}

    def gen(self, msgs, tools=None, item=None):
        self.render(msgs, tools)
        answers = self.entry["truth"][sum(m["role"] == "user" for m in msgs) - 1]
        if msgs[-1]["role"] == "tool" or not answers:
            return "Done.", "stop"
        calls = []
        for answer in answers:
            node = ast.parse(answer, mode="eval").body
            args = {self.params[node.func.id][i]: ast.literal_eval(v) for i, v in enumerate(node.args)}
            calls.append((node.func.id, args | {k.arg: ast.literal_eval(k.value) for k in node.keywords}))
        text = self.template([{"role": "user", "content": "x"}, hunt.as_call_message(calls, 0)], None)
        text = text[text.index("<|tool_call>" if "<|tool_call>" in text else "<tool_call>"):]
        return text.split("<|im_end|>")[0], "stop"      # without the start of the next turn


def check(spec, tokenizer=None):
    """Our side of BFCL is right only if its own answers, sent the way a model sends them, all pass."""
    if tokenizer is None:
        from transformers import AutoTokenizer
        tokenizer = AutoTokenizer.from_pretrained(spec["id"])
    failed, entries = [], bfcl_entries()
    for e in entries:
        ok, why = score_bfcl("replay", e, play_bfcl(Replay({**spec, "name": "replay"}, tokenizer, e), e))
        if not ok:
            failed.append(f"{e['id']} ({why})")
    print(f"check: {len(entries) - len(failed)}/{len(entries)} of BFCL's own answers pass", *failed[:5], sep="\n  ")
    return not failed


# ------------------------------------------------------------------- reporting
def pct(hits):
    hits = list(hits)
    return f"{100 * sum(hits) / len(hits):.0f}% ({sum(hits)}/{len(hits)})" if hits else "-"


def sign_test(gained, lost):
    """Chance of a split at least this uneven if the edit made no difference."""
    n = gained + lost
    return min(1, 2 * sum(math.comb(n, k) for k in range(min(gained, lost) + 1)) / 2 ** n) if n else 1


def versus(a, b):
    """a, b: {task: solved} for the original and the edited model. BFCL reuses each task in its four sets,
    so tasks with the same number are kept together when working out the range. So are repeats of a prompt ("id#1")."""
    ids = sorted(a.keys() & b.keys())
    groups = {}
    for i in ids:
        groups.setdefault(i.rsplit("_", 1)[1] if i.startswith("multi_turn") else i.split("#")[0], []).append(b[i] - a[i])
    groups, r, gaps = list(groups.values()), random.Random(0), []
    for _ in range(4000):
        pick = [d for g in r.choices(groups, k=len(groups)) for d in g]
        gaps.append(100 * sum(pick) / len(pick))
    lo, hi = sorted(gaps)[100], sorted(gaps)[3899]
    gained, lost = sum(b[i] and not a[i] for i in ids), sum(a[i] and not b[i] for i in ids)
    gap = 100 * (sum(b[i] for i in ids) - sum(a[i] for i in ids)) / len(ids)
    return (f"{gap:+.1f} points (95% range {lo:+.1f} to {hi:+.1f}); solved {gained} new, lost {lost}; "
            f"p = {sign_test(gained, lost):.2g}" + (" (treats tasks as separate)" if len(groups) < len(ids) else ""))


def rrq_after(rows, kind, action):
    """How often the model's very next move after its first error was the right one."""
    first = [min(r["failure_events"], key=lambda e: e["step"]) for r in rows if r["failure_events"]]
    return pct(e["next_action"] == action for e in first if e["kind"] == kind)


def report(out, base, half=None):
    text, runs = [], {}
    for p in sorted(out.glob("rrq__*.json")):
        _, name, arm = p.stem.split("__")
        runs[arm, name] = json.loads(p.read_text())
    if runs:
        text += ["RETRY, REPEAT OR QUIT: tasks solved", ""]
        variants = ("normal", "transient", "recoverable", "not_found")
        text.append(f"{'':32}{'all':>13}" + "".join(f"{v:>15}" for v in variants))
        for (arm, name), rows in sorted(runs.items(), key=lambda x: (list(RRQ_ARMS).index(x[0][0]), x[0][1] != base)):
            text.append(f"{arm + ', ' + name:32}{pct(r['success'] for r in rows):>13}" + "".join(
                f"{pct(r['success'] for r in rows if r['variant'] == v):>15}" for v in variants))
        text += ["", "Next move after the first error", "",
                 f"{'':32}{'fixes the call':>16}{'retries outage':>16}{'stops if missing':>18}"]
        for (arm, name), rows in sorted(runs.items(), key=lambda x: (list(RRQ_ARMS).index(x[0][0]), x[0][1] != base)):
            text.append(f"{arm + ', ' + name:32}{rrq_after(rows, 'recoverable', 'same_tool_new_args'):>16}"
                        f"{rrq_after(rows, 'transient', 'exact_repeat'):>16}{rrq_after(rows, 'not_found', 'stopped'):>18}")
        text.append("")
        for (arm, name), rows in sorted(runs.items()):
            if name != base and (arm, base) in runs:
                a, b = ({r["id"]: r["success"] for r in x} for x in (runs[arm, base], rows))
                text.append(f"{arm}: {name} against {base}: {versus(a, b)}")
            if name != base and arm == "native" and ("rule", base) in runs:
                a, b = ({r["id"]: r["success"] for r in x} for x in (runs["rule", base], rows))
                text.append(f"{name} without the prompt rule against {base} with it: {versus(a, b)}")
        text.append("")
    bfcl = {p.stem.split("__")[1]: list({r["id"]: r for r in lines(p) if in_half(r["id"], half)}.values())
            for p in sorted(out.glob("bfcl__*.jsonl"))}
    bfcl = {name: rows for name, rows in bfcl.items() if rows}
    if half:
        text = []
    if bfcl:
        part = {"choose": " (even-numbered tasks, used to choose between edits)",
                "final": " (odd-numbered tasks, kept for the final score)"}.get(half, "")
        text += [f"BERKELEY (BFCL v4) MULTI-TURN{part}: tasks solved", "",
                 f"{'':20}{'all':>15}" + "".join(f"{s:>15}" for s in BFCL_SETS) + f"{'acts after error':>20}"]
        for name, rows in sorted(bfcl.items(), key=lambda x: x[0] != base):
            pairs = [(x, y) for r in rows for t in r["turns"] for x, y in zip(t, t[1:]) if x.get("errors")]
            text.append(f"{name:20}{pct(r['ok'] for r in rows):>15}" + "".join(
                f"{pct(r['ok'] for r in rows if r['set'] == s):>15}" for s in BFCL_SETS)
                + f"{pct('calls' in y for _, y in pairs):>20}")
        text += ["", "Side effects", "", f"{'':20}{'calls per task':>16}{'hit step limit':>18}{'acts with something missing':>30}"]
        truth = {}
        for s in ("miss_func", "miss_param"):
            f = BFCL_DIR / "bfcl_eval" / "data" / "possible_answer" / f"BFCL_v4_multi_turn_{s}.json"
            truth.update({x["id"]: x["ground_truth"] for x in lines(f)} if f.exists() else {})
        for name, rows in sorted(bfcl.items(), key=lambda x: x[0] != base):
            calls = sum(len(x.get("calls", [])) for r in rows for t in r["turns"] for x in t)
            acted = [any("calls" in x for x in t) for r in rows if r["id"] in truth
                     for t, want in zip(r["turns"], truth[r["id"]]) if not want]
            text.append(f"{name:20}{calls / len(rows):>16.1f}"
                        f"{pct(any(len(t) > MAX_STEPS for t in r['turns']) for r in rows):>18}{pct(acted):>30}")
        paid = {n: rows for n, rows in bfcl.items() if rows and all(r.get("cost") for r in rows)}
        if paid:
            text += ["", "Cost per task (seconds only mean something for runs with --workers 1)", "",
                     f"{'':20}{'replies':>10}{'tokens written':>17}{'seconds':>10}{'typical seconds':>18}"]
            for name, rows in sorted(paid.items(), key=lambda x: x[0] != base):
                mean = lambda k: sum(r["cost"].get(k, 0) for r in rows) / len(rows)
                middle = sorted(r["cost"].get("seconds", 0) for r in rows)[len(rows) // 2]
                text.append(f"{name:20}{mean('replies'):>10.1f}{mean('tokens'):>17.0f}{mean('seconds'):>10.1f}{middle:>18.1f}")
        text.append("")
        for name, rows in bfcl.items():
            text.append(f"{name}: why tasks failed: "
                        + ", ".join(f"{w} {n}" for w, n in Counter(r["why"] for r in rows if not r["ok"]).most_common()))
            if name != base and base in bfcl:
                text.append(f"{name} against {base}: "
                            + versus({r["id"]: r["ok"] for r in bfcl[base]}, {r["id"]: r["ok"] for r in rows}))
            if "fix" in name and f"{base}-rule" in bfcl:
                text.append(f"{name} against {base} with the prompt rule: " + versus(
                    {r["id"]: r["ok"] for r in bfcl[f"{base}-rule"]}, {r["id"]: r["ok"] for r in rows}))
    return "\n".join(text)


def pick(out, names, fallback, need, most_stuck):
    """The rule for replacing fix-d, on BFCL's even-numbered tasks: at least `need` solved, at most `most_stuck` percent
    of tasks at the step limit. Of those that qualify, the one that solves most."""
    best = (0, fallback)
    for n in names:
        path = out / f"bfcl__{n}.jsonl"
        rows = list({r["id"]: r for r in lines(path) if in_half(r["id"], "choose")}.values()) if path.exists() else []
        solved = sum(r["ok"] for r in rows)
        stuck = 100 * sum(any(len(t) > MAX_STEPS for t in r["turns"]) for r in rows) / max(1, len(rows))
        good = len(rows) == 400 and solved >= need and stuck <= most_stuck
        print(f"{n}: {len(rows)} tasks, {solved} solved, {stuck:.1f}% at the step limit: {'qualifies' if good else 'does not qualify'}")
        if good:
            best = max(best, (solved, n))
    print(best[1])


# --------------------------------------------------------------------- running
NORMAL = {"temperature": 1.0, "top_p": 0.95, "top_k": 64}      # what Google recommends for Gemma 4, and what most apps use


def run_model(spec, args, out, make_model=Model):
    if args.normal is not None:
        spec = {**spec, **NORMAL, "name": f"{spec['name']}-n{args.normal}", "seed": args.normal}
    proc, log, url = None, None, args.server
    try:
        if not url:
            if hunt.port_busy(args.port):
                raise RuntimeError(f"port {args.port} is already in use; pick another with --port")
            url = f"http://127.0.0.1:{args.port}"
            log = open(out / f"{spec['name']}.vllm.log", "w")
            proc = hunt.start_and_wait({**spec, "max_len": 32768}, args.port, log)     # BFCL has long tasks
        for test in args.tests:
            model = make_model(spec, url)
            if args.guard:
                model.spec = {**model.spec, "name": spec["name"] + "-guard", "guard": True}
            model.set_mode("think" if args.think else "no_think", {"enable_thinking": args.think})
            if args.think:
                model.spec = {**spec, "name": spec["name"] + "-think"}
            {"rrq": run_rrq, "bfcl": run_bfcl}[test](model, out, args)
    finally:
        if proc:
            hunt.stop(proc)
        if log:
            log.close()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["run", "check", "report", "pick"])
    p.add_argument("--only", nargs="+", default=["gemma4-e4b", "fix-d"], help="model names")
    p.add_argument("--tests", nargs="+", choices=["rrq", "bfcl"], default=["rrq", "bfcl"])
    p.add_argument("--out", help="results folder (default: results/benchmarks)")
    p.add_argument("--workers", type=int, default=16)
    p.add_argument("--port", type=int, default=8123)
    p.add_argument("--server", help="use a vLLM server that is already running (needs one --only)")
    p.add_argument("--rule", action="store_true", help="bfcl only: add our one-line prompt rule (saved as NAME-rule)")
    p.add_argument("--think", action="store_true", help="turn thinking on (saved as NAME-think)")
    p.add_argument("--normal", type=int, metavar="SEED", help="normal sampling settings, not the likeliest word each time (saved as NAME-nSEED)")
    p.add_argument("--guard", action="store_true", help="end a turn when the same error comes back three times (saved as NAME-guard)")
    p.add_argument("--half", choices=["choose", "final"], help="bfcl only: even-numbered tasks, or odd-numbered ones")
    p.add_argument("--base", default="gemma4-e4b", help="the model the others are compared with")
    p.add_argument("--limit", type=int, help="quick trial: this many tasks from each BFCL set, 8 from rrq")
    args = p.parse_args()
    out = Path(args.out or ("benchmarks_trial" if args.limit else "results/benchmarks"))
    if args.command == "pick":
        return pick(out, args.only, "fix-d", need=106, most_stuck=10)
    if args.command in ("run", "check"):
        known = {s["name"]: s for f in ("models-scan.json", "models.json", "models-edited.json") if (HERE / f).exists()
                 for s in json.loads((HERE / f).read_text())}
        missing = [n for n in args.only if n not in known]
        if missing:
            p.error(f"unknown model: {', '.join(missing)} (have: {', '.join(known)})")
        if args.server and len(args.only) != 1:
            p.error("--server needs exactly one model in --only")
        (HERE / "bench").mkdir(exist_ok=True)
        fetch_rrq()
        fetch_bfcl()
        if args.command == "check":
            sys.exit(0 if check(known[args.only[0]]) else 1)
        out.mkdir(parents=True, exist_ok=True)
        for name in args.only:
            print(f"\n{name}", flush=True)
            try:
                run_model(known[name], args, out)
            except Exception as e:
                print(f"  stopped: {e!r}", flush=True)
    if not out.exists():
        sys.exit(f"no results in {out}/ yet")
    text = report(out, args.base)
    (out / "report.txt").write_text(text + "\n")
    print("\n" + (report(out, args.base, args.half) if args.half else text))


if __name__ == "__main__":
    main()
