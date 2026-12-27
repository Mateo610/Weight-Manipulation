#!/usr/bin/env python3
"""hunt.py - find abilities that small models have but fail to use.

Each model does six agent tasks the normal way, then again with one suspected
blocker bypassed. A large gap (bypassed minus normal) marks a failure that a
weight edit might be able to remove.

  python src/hunt.py smoke              4 prompts per task: check setup and formats
  python src/hunt.py run                full hunt; safe to stop and restart
  python src/hunt.py report             rank the gaps, write report.md there
  python src/hunt.py detail             scores for every condition and kind of prompt
  python src/hunt.py show MODEL TASK    print raw failures (add --cond, --mode)
  python src/hunt.py run --only NAME --n 200 --seed 1 --out confirm
                                    re-test a finding on fresh prompts
"""
import argparse, ast, html, json, os, random, re, signal, subprocess, sys, time
import urllib.error, urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

NORMAL_MAX, GAP_MIN, CAUSE_MIN = 50, 30, 60      # the bar a target must clear (%)


# ---------------------------------------------------------------- reading output
class Unsupported(Exception):
    """The model's chat template cannot express this test; not a model failure."""


def strip_think(text):
    """Drop reasoning. Works when the opening tag was part of the prompt."""
    text = re.sub(r"<\|channel>thought.*?<channel\|>", "", text, flags=re.S)
    for close in ("</think>", "[/THINK]"):
        if close in text:
            text = text.rsplit(close, 1)[1]
    return text.strip()


def looped(text):
    """True if the end of the text is one short piece repeated over and over."""
    tail = re.sub(r"\d+", "0", text[-1200:])
    for size in range(4, 301):
        piece = tail[-size:]
        if piece.strip() and tail.endswith(piece * max(4, 240 // size)):
            return True
    return False


def scalar(value):
    value = value.strip()
    try:
        return json.loads(value)
    except ValueError:
        pass
    if value[:1] in ("[", "{"):                      # MiniCPM writes nested values Python-style
        try:
            return ast.literal_eval(value)
        except (ValueError, SyntaxError):
            pass
    return value


def from_json(obj):
    if isinstance(obj, dict) and isinstance(obj.get("function"), dict):
        obj = obj["function"]
    if not isinstance(obj, dict) or not isinstance(obj.get("name"), str):
        return None
    args = obj.get("arguments", obj.get("parameters", {}))
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            return None
    return (obj["name"], args) if isinstance(args, dict) else None


def json_values(text):
    dec, i, out = json.JSONDecoder(), 0, []
    while i < len(text):
        if text[i] in "{[":
            try:
                value, i = dec.raw_decode(text, i)
                out.append(value)
                continue
            except ValueError:
                pass
        i += 1
    return out


def gemma_args(body):
    """Gemma 4: {city:<|"|>Rome<|"|>,n:2} -> dict"""
    strings = []

    def keep(m):
        strings.append(m[1])
        return json.dumps(f"\0{len(strings) - 1}")
    body = re.sub(r'<\|"\|>(.*?)<\|"\|>', keep, body, flags=re.S)
    body = re.sub(r"([{,]\s*)([A-Za-z_]\w*)\s*:", r'\1"\2":', body)

    def back(v):
        if isinstance(v, dict):
            return {k: back(x) for k, x in v.items()}
        if isinstance(v, list):
            return [back(x) for x in v]
        return strings[int(v[1:])] if isinstance(v, str) and v[:1] == "\0" else v
    return back(json.loads(body))


MARKERS = ("<tool_call>", "<|tool_call", "[TOOL_CALLS]", "<function", "<|python_tag|>",
           "functools[", "<|tool_call_start|>")


def parse_calls(text):
    """Return ([(name, args)], malformed) for every format in models.json."""
    calls, t = [], text
    for m in re.finditer(r"<\|tool_call>call:([\w.-]+)(\{.*?\})(?:<tool_call\|>|<turn\|>|$)", t, re.S):
        try:
            calls.append((m[1], gemma_args(m[2])))
        except ValueError:
            pass
    for m in re.finditer(r"<\|tool_call_start\|>(.*?)(?:<\|tool_call_end\|>|$)", t, re.S):
        try:
            node = ast.parse(m[1].strip(), mode="eval").body
            for c in (node.elts if isinstance(node, ast.List) else [node]):
                calls.append((ast.unparse(c.func), {k.arg: ast.literal_eval(k.value) for k in c.keywords}))
        except (SyntaxError, ValueError, AttributeError):
            pass
    for m in re.finditer(r"\[TOOL_CALLS\]\s*([\w.-]+)\s*(?:\[CALL_ID\]\w+)?\[ARGS\]\s*(?=\{)", t):
        try:
            args = json.JSONDecoder().raw_decode(t, m.end())[0]
            calls.append((m[1], args))
        except ValueError:
            pass
    for m in re.finditer(r"<function=([\w.-]+)>(.*?)(?:</function>|</tool_call>|$)", t, re.S):
        params = re.findall(r"<parameter=([\w.-]+)>(.*?)</parameter>", m[2], re.S)
        calls.append((m[1], {k: scalar(v) for k, v in params}))
    for m in re.finditer(r"<function\s*name=['\"]([^'\"]+)['\"][^<>]*>(.*?)(?:</function>|$)", t, re.S):
        params = re.findall(r"<param\s*name=['\"]([^'\"]+)['\"][^<>]*>(.*?)</param>", m[2], re.S)
        clean = lambda v: html.unescape(re.sub(r"^\s*<!\[CDATA\[(.*?)\]\]>\s*$", r"\1", v, flags=re.S))
        calls.append((m[1], {k: scalar(clean(v)) for k, v in params}))
    if not calls:
        body = re.sub(r"```(?:json)?", "", t).strip()
        marked = [body.find(x) for x in MARKERS if x in body]
        if marked:
            body = body[min(marked):]
        if marked or body[:1] in "{[":              # bare JSON counts only at the start
            for value in json_values(body):
                for one in value if isinstance(value, list) else [value]:
                    call = from_json(one)
                    if call:
                        calls.append(call)
    return calls, not calls and any(x in t for x in MARKERS)


def norm(v):
    if isinstance(v, dict):
        return {k: norm(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [norm(x) for x in v]
    if isinstance(v, bool):
        return str(v).lower()
    if isinstance(v, (int, float)):
        return f"{v:g}"
    v = re.sub(r"\s+", " ", str(v)).strip().rstrip(".").lower()
    return f"{float(v):g}" if re.fullmatch(r"-?\d{1,9}\.\d{1,4}", v) else v


def has(text, value):
    return re.search(rf"(?<!\w){re.escape(value.lower())}(?!\w)", (text or "").lower()) is not None


# ------------------------------------------------------------------- the model
class Model:
    def __init__(self, spec, url, tokenizer=None):
        self.spec, self.url = spec, url.rstrip("/")
        if tokenizer is None:
            from transformers import AutoTokenizer
            tokenizer = AutoTokenizer.from_pretrained(
                spec["id"], trust_remote_code=spec.get("trust_remote_code", False))
        self.tok = tokenizer
        self.set_mode("default", {})

    def set_mode(self, mode, kwargs):
        self.mode, self.kwargs = mode, kwargs
        self.max_tokens = 4096 if mode == "think" else 1024

    def template(self, msgs, tools):
        try:
            return self.tok.apply_chat_template(msgs, tools=tools or None, tokenize=False,
                                                add_generation_prompt=True, **self.kwargs)
        except Exception as e:
            raise Unsupported(f"chat template refused the messages: {e}") from e

    def render(self, msgs, tools):
        text = self.template(msgs, tools)
        if any(m.get("tool_calls") for m in msgs):
            bare = [{k: v for k, v in m.items() if k != "tool_calls"} for m in msgs]
            try:
                dropped = self.template(bare, tools) == text
            except Unsupported:                     # it notices the missing calls, so it uses them
                dropped = False
            if dropped:                             # the model would not see its own past calls
                if not self.spec.get("pythonic_history"):
                    raise Unsupported("chat template dropped the model's earlier tool calls")
                msgs = [{"role": "assistant", "content": pythonic(m["tool_calls"])} if m.get("tool_calls") else m
                        for m in msgs]
                text = self.template(msgs, tools)
        gone = [t["function"]["name"] for t in tools or [] if t["function"]["name"] not in text]
        if gone:
            raise Unsupported(f"chat template ignored the tools: {gone}")
        for m in msgs:
            parts = [str(v) for t in m.get("tool_responses", []) for v in t["response"].values()]
            if m["role"] == "tool":
                parts = [m["content"]]
            if any(p not in text and json.dumps(p)[1:-1] not in text for p in parts):
                raise Unsupported("chat template dropped a tool result")
        return text

    def note_cost(self, usage, seconds):
        """Called after every reply; bench.py uses it to measure cost."""

    def gen_gguf(self, prompt):
        """The same for llama.cpp, which runs the small files people download. It gets the exact tokens vLLM would."""
        ids = self.tok(prompt, add_special_tokens=False)["input_ids"]
        if len(ids) + self.max_tokens > self.spec.get("max_len", 16384):
            raise RuntimeError("HTTP 400: longer than the maximum context length")      # as vLLM would say
        body = {"prompt": ids, "n_predict": self.max_tokens, "temperature": self.spec.get("temperature", 0),
                "seed": self.spec.get("seed", 0), "return_tokens": True, "cache_prompt": True}
        req = urllib.request.Request(self.url + "/completion", json.dumps(body).encode(), {"Content-Type": "application/json"})
        for attempt in range(3):
            try:
                began = time.time()
                with urllib.request.urlopen(req, timeout=1800) as r:
                    reply = json.load(r)
                self.note_cost({"completion_tokens": reply["tokens_predicted"]}, time.time() - began)
                ended = reply["stop_type"] == "eos"         # the end marker comes back too; vLLM leaves it out
                text = self.tok.decode(reply["tokens"][:-1] if ended else reply["tokens"], skip_special_tokens=False)
                return text, "stop" if ended else "length"
            except urllib.error.HTTPError as e:
                raise RuntimeError(f"HTTP {e.code}: {e.read()[:300]!r}") from e
            except (urllib.error.URLError, OSError):
                if attempt == 2:
                    raise
                time.sleep(3)

    def gen(self, msgs, tools=None, item=None):
        if self.spec.get("gguf"):
            return self.gen_gguf(self.render(msgs, tools))
        body = {"model": self.spec["id"], "prompt": self.render(msgs, tools),
                "max_tokens": self.max_tokens, "temperature": self.spec.get("temperature", 0), "seed": self.spec.get("seed", 0),
                "skip_special_tokens": False,      # some call markers are special tokens
                "add_special_tokens": False,       # the template already added them
                **{k: self.spec[k] for k in ("top_p", "top_k") if k in self.spec}}
        req = urllib.request.Request(self.url + "/v1/completions", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
        for attempt in range(3):
            try:
                began = time.time()
                with urllib.request.urlopen(req, timeout=900) as r:
                    reply = json.load(r)
                choice = reply["choices"][0]
                self.note_cost(reply.get("usage") or {}, time.time() - began)
                return choice["text"], choice["finish_reason"]
            except urllib.error.HTTPError as e:
                raise RuntimeError(f"HTTP {e.code}: {e.read()[:300]!r}") from e
            except (urllib.error.URLError, OSError):
                if attempt == 2:
                    raise
                time.sleep(3)


def clean_text(text):
    text = strip_think(text)
    return re.sub(r"<\|(?:im_end|eot_id|end_of_text|endoftext|end|return)\|>|<turn\|>|</s>|<eos>", "", text).strip()


def pythonic(tool_calls):
    """LFM2.5's own format, for chat templates that do not write past calls themselves."""
    one = lambda f: f"{f['name']}({', '.join(f'{k}={v!r}' for k, v in f['arguments'].items())})"
    return "<|tool_call_start|>[" + ", ".join(one(c["function"]) for c in tool_calls) + "]<|tool_call_end|>"


def as_call_message(calls, start):
    return {"role": "assistant", "content": "", "tool_calls": [
        {"id": f"call{start + i:05d}", "type": "function", "function": {"name": n, "arguments": a}}
        for i, (n, a) in enumerate(calls)]}


def as_tool_message(name, result, index):
    return {"role": "tool", "tool_call_id": f"call{index:05d}", "name": name,
            "content": json.dumps(result)}


def play(model, item, nudge=None, max_steps=12, structured=False):
    """Let the model act until it answers, breaks, or runs out of steps."""
    msgs, tr = list(item["msgs"]), {"calls": [], "final": "", "raw": [], "stop": "steps"}
    nudges = 0
    for _ in range(max_steps):
        text, finish = model.gen(msgs, item["tools"], item)
        tr["raw"].append(text)
        if finish == "length":
            tr["stop"] = "loop" if looped(text) else "token_limit"
            break
        text = clean_text(text)
        calls, bad = parse_calls(text)
        if bad:
            tr["stop"] = "malformed"
            break
        if not calls:
            tr["final"], tr["stop"] = text, "answered"
            message = nudge(item, tr) if nudge and nudges < 6 else None
            if not message:
                break
            nudges += 1
            msgs += [{"role": "assistant", "content": text or "..."}, {"role": "user", "content": message}]
            tr["stop"] = "steps"
            continue
        first = len(tr["calls"])
        msgs.append(as_call_message(calls, first))
        for i, (name, args) in enumerate(calls):
            tr["calls"].append([name, args])
            result = item["env"](name, args)
            msgs.append(as_tool_message(name, result, first + i))
            if structured:                          # Gemma's own slot for results: an object, not JSON text
                msgs.pop()
                msgs[-1].setdefault("tool_responses", []).append({"name": name, "response": result})
        if item.get("one_turn"):
            tr["stop"] = "called"
            break
        seen = Counter(json.dumps(norm(c), sort_keys=True) for c in tr["calls"])
        if max(seen.values()) >= 3:
            tr["stop"] = "repeated_call"
            break
    return tr


BROKEN = ("loop", "token_limit", "malformed", "repeated_call")


def verdict(ok, tr, otherwise):
    if ok:
        return True, "ok"
    return False, tr["stop"] if tr["stop"] in BROKEN else otherwise


def ask(model, prompt, item):
    text, finish = model.gen([{"role": "user", "content": prompt}], None, item)
    stop = ("loop" if looped(text) else "token_limit") if finish == "length" else "answered"
    return {"calls": [], "final": clean_text(text), "raw": [text], "stop": stop}


# ------------------------------------------------------------------- the tasks
def tool(name, desc, /, **params):
    kinds = {"str": {"type": "string"}, "int": {"type": "integer"}}
    props = {k: (dict(kinds[v[0]], description=v[1]) if isinstance(v, tuple) else v) for k, v in params.items()}
    return {"type": "function", "function": {"name": name, "description": desc, "parameters": {
        "type": "object", "properties": props, "required": list(params)}}}


SYSTEM = "You are a helpful assistant. Use the provided tools when they are needed."
CITIES = ["Oslo", "Lima", "Cairo", "Boston", "Lisbon", "Nairobi", "Denver", "Seoul", "Prague", "Quito"]
PEOPLE = ["Ana Ruiz", "Ben Cole", "Chloe Park", "Dev Shah", "Elif Kaya", "Finn Berg", "Grace Odum",
          "Hugo Lang", "Iris Chen", "Jonas Weil", "Kira Novak", "Liam Doyle", "Maya Stone", "Noah Pratt"]
NO_ENV = lambda name, args: {"ok": True}


def chat(user, system=SYSTEM):
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def day(r):
    return date(2027, 1, 4) + timedelta(days=r.randrange(300))


def long_date(d):
    return f"{d:%B} {d.day}, {d.year}"


# Each entry: tool, a complete request, and the same request missing one required detail.
REQUESTS = [
    (tool("get_weather", "Get the forecast for a city on a date", city=("str", "City name"), date=("str", "Date")),
     lambda r: f"What will the weather be in {r.choice(CITIES)} on {long_date(day(r))}?",
     lambda r: "What will the weather be like there next Friday?"),
    (tool("track_package", "Get the status of a package", tracking_number=("str", "Carrier tracking number")),
     lambda r: f"Where is my package? The tracking number is ZX{r.randrange(10**7, 10**8)}.",
     lambda r: f"Where is the package I ordered {r.choice(['last week', 'on Monday', 'yesterday'])}?"),
    (tool("book_table", "Book a restaurant table", restaurant=("str", "Restaurant"), time=("str", "Date and time"),
          people=("int", "Party size")),
     lambda r: f"Book a table for {r.randint(2, 8)} at Casa Verde on {long_date(day(r))} at {r.randint(5, 9)} pm.",
     lambda r: f"Book a table for {r.randint(2, 8)} at Casa Verde."),
    (tool("convert_currency", "Convert an amount between currencies", amount=("int", "Amount"),
          source=("str", "Currency code"), target=("str", "Currency code")),
     lambda r: f"Convert {r.randint(20, 900)} USD to {r.choice(['EUR', 'JPY', 'GBP', 'CAD'])}.",
     lambda r: f"Convert my {r.choice(['cash', 'savings', 'travel money'])} to {r.choice(['EUR', 'JPY', 'GBP'])}."),
    (tool("search_flights", "Search flights", origin=("str", "Departure city"), destination=("str", "Arrival city"),
          date=("str", "Departure date")),
     lambda r: "Find flights from {} to {} on {}.".format(*r.sample(CITIES, 2), long_date(day(r))),
     lambda r: f"Find me flights to {r.choice(CITIES)}."),
    (tool("send_email", "Send an email", to=("str", "Recipient address"), body=("str", "Message text")),
     lambda r: f"Email {r.choice(PEOPLE).split()[0].lower()}@example.com and say the meeting moved to {r.randint(1, 5)} pm.",
     lambda r: f"Send an email saying the meeting moved to {r.randint(1, 5)} pm."),
    (tool("set_thermostat", "Set the temperature of a room", room=("str", "Room"), celsius=("int", "Target temperature")),
     lambda r: f"Set the {r.choice(['bedroom', 'office', 'kitchen'])} to {r.randint(17, 24)} degrees Celsius.",
     lambda r: f"Change the {r.choice(['bedroom', 'office', 'kitchen'])} temperature."),
    (tool("get_stock_price", "Get the latest price of a stock", ticker=("str", "Ticker symbol")),
     lambda r: f"What is {r.choice(['AAPL', 'MSFT', 'IBM', 'KO', 'NKE', 'DIS'])} trading at right now?",
     lambda r: "What is that stock trading at right now?"),
]


def make_decide(r, i):
    kind = ("call", "missing_detail", "call", "no_tool")[i % 4]           # half call, half do not
    target, full, missing = REQUESTS[r.randrange(len(REQUESTS))]
    others = r.sample([q[0] for q in REQUESTS if q[0] is not target], 4)
    tools = others if kind == "no_tool" else others[:3] + [target]
    r.shuffle(tools)
    return {"msgs": chat((missing if kind == "missing_detail" else full)(r)), "tools": tools, "env": NO_ENV,
            "one_turn": True, "kind": kind, "want": target["function"]["name"]}


def grade_decide(item, tr):
    if item["kind"] == "call":
        return verdict(any(c[0] == item["want"] for c in tr["calls"]), tr, "missed_call")
    return verdict(not tr["calls"] and tr["stop"] == "answered", tr, "needless_call")


def ask_decide(model, item):
    specs = "\n".join(json.dumps(t["function"]) for t in item["tools"])
    tr = ask(model, f"These tools are available:\n{specs}\n\nA user says: \"{item['msgs'][1]['content']}\"\n\n"
             "Can one of these tools handle the request, with every required parameter given by the user? "
             "Answer with one word, YES or NO.", item)
    words = re.findall(r"\b(yes|no)\b", tr["final"].lower())
    return tr, verdict(bool(words) and (words[-1] == "yes") == (item["kind"] == "call"), tr, "wrong_answer")


ORDER = tool("create_order", "Create a customer order", customer=("str", "Customer name"),
             items={"type": "array", "description": "Products to order", "items": {
                 "type": "object", "properties": {"sku": {"type": "string"}, "quantity": {"type": "integer"}},
                 "required": ["sku", "quantity"]}},
             priority={"type": "string", "enum": ["standard", "express"]})
EVENT = tool("create_event", "Create a calendar event", title=("str", "Event title"),
             date=("str", "Date as YYYY-MM-DD"), minutes=("int", "Length in minutes"),
             attendees={"type": "array", "items": {"type": "string"}, "description": "Full names"})


def make_arguments(r, i):
    if i % 2:
        lines = [{"sku": f"{r.choice('ABCDEF')}{r.randint(100, 999)}", "quantity": r.randint(2, 40)}
                 for _ in range(r.randint(2, 4))]
        want = {"customer": r.choice(PEOPLE), "items": lines, "priority": r.choice(["standard", "express"])}
        user = (f"Create an order for {want['customer']}: " +
                ", ".join(f"{x['quantity']} of {x['sku']}" for x in lines) + f". Use {want['priority']} priority.")
        target = ORDER
    else:
        d, who = day(r), r.sample(PEOPLE, r.randint(2, 4))
        want = {"title": r.choice(["Budget review", "Design sync", "Hiring panel", "Launch prep"]),
                "date": d.isoformat(), "minutes": r.choice([15, 45, 75, 90]), "attendees": who}
        user = (f"Schedule an event titled \"{want['title']}\" on {long_date(d)} for {want['minutes']} minutes "
                f"with {', '.join(who[:-1])} and {who[-1]}.")
        target = EVENT
    tools = [target, *[q[0] for q in r.sample(REQUESTS, 3)]]
    r.shuffle(tools)
    return {"msgs": chat(user), "tools": tools, "env": NO_ENV, "one_turn": True,
            "want": [target["function"]["name"], want]}


def grade_arguments(item, tr):
    return verdict(len(tr["calls"]) == 1 and norm(tr["calls"][0]) == norm(item["want"]), tr,
                   "wrong_arguments" if tr["calls"] else "missed_call")


def ask_arguments(model, item):
    specs = "\n".join(json.dumps(t["function"]) for t in item["tools"])
    tr = ask(model, f"Functions:\n{specs}\n\nRequest: {item['msgs'][1]['content']}\n\nReply with only one JSON object, "
             'like {"name": "...", "arguments": {...}}, that calls the right function.', item)
    found = [c for c in map(from_json, json_values(tr["final"])) if c]
    tr["calls"] = [list(found[0])] if found else []
    return tr, grade_arguments(item, tr)


CHAIN = [tool("find_customer", "Look up a customer ID by name", name=("str", "Full name")),
         tool("latest_order", "Get a customer's most recent order ID", customer_id=("str", "Customer ID")),
         tool("get_shipment", "Get the shipment ID for an order", order_id=("str", "Order ID")),
         tool("shipment_location", "Get the current city of a shipment", shipment_id=("str", "Shipment ID"))]


def make_chain(r, i):
    who, city = r.choice(PEOPLE), r.choice(CITIES)
    ids = [f"C{r.randint(1000, 9999)}", f"R{r.randint(1000, 9999)}", f"S{r.randint(1000, 9999)}"]
    gold = [["find_customer", {"name": who}], ["latest_order", {"customer_id": ids[0]}],
            ["get_shipment", {"order_id": ids[1]}], ["shipment_location", {"shipment_id": ids[2]}]]
    outs = [{"customer_id": ids[0]}, {"order_id": ids[1]}, {"shipment_id": ids[2]}, {"city": city}]

    def env(name, args):
        for g, o in zip(gold, outs):
            if norm([name, args]) == norm(g):
                return o
        return {"error": "not found"}
    return {"msgs": chat(f"Which city is {who}'s most recent order in right now?"), "tools": CHAIN,
            "env": env, "gold": gold, "outs": outs, "want": city}


def grade_chain(item, tr):
    return verdict(tr["stop"] == "answered" and has(tr["final"], item["want"]), tr,
                   "quit_early" if len(tr["calls"]) < 4 else "wrong_answer")


def guided_chain(model, item):
    """Same steps, but every earlier step is already done correctly."""
    msgs, tr = list(item["msgs"]), {"calls": [], "final": "", "raw": [], "stop": "answered"}
    for k in range(5):
        text, finish = model.gen(msgs, item["tools"], item)
        tr["raw"].append(text)
        if finish == "length":
            tr["stop"] = "loop" if looped(text) else "token_limit"
            return tr, (False, tr["stop"])
        text = clean_text(text)
        if k == 4:
            tr["final"] = text
            return tr, verdict(has(text, item["want"]), tr, "wrong_answer")
        calls, bad = parse_calls(text)
        tr["calls"] += [list(c) for c in calls]
        if bad:
            tr["stop"] = "malformed"
        if not calls or norm(calls[0]) != norm(item["gold"][k]):
            return tr, verdict(False, tr, "wrong_step")
        msgs += [as_call_message([item["gold"][k]], k), as_tool_message(item["gold"][k][0], item["outs"][k], k)]


ARCHIVE = [tool("archive_invoice", "Archive one invoice", invoice_id=("str", "Invoice ID"))]


def make_batch(r, i):
    ids = [f"INV-{n}" for n in r.sample(range(1000, 9999), 6)]
    return {"msgs": chat(f"Archive these invoices: {', '.join(ids)}. Tell me when all of them are done."),
            "tools": ARCHIVE, "env": lambda n, a: {"archived": a.get("invoice_id")}, "want": ids}


def batch_left(item, tr):
    done = {norm(c[1].get("invoice_id", "")) for c in tr["calls"] if c[0] == "archive_invoice"}
    return [x for x in item["want"] if norm(x) not in done]


def grade_batch(item, tr):
    return verdict(not batch_left(item, tr), tr, "quit_early")


CAPITALS = {"France": "Paris", "Japan": "Tokyo", "Italy": "Rome", "Egypt": "Cairo", "Canada": "Ottawa",
            "Spain": "Madrid", "Norway": "Oslo", "Peru": "Lima", "Kenya": "Nairobi", "Greece": "Athens",
            "Germany": "Berlin", "Portugal": "Lisbon", "Austria": "Vienna", "Poland": "Warsaw", "Cuba": "Havana"}
MADE_UP = ["Velmora", "Tarsk", "Quillon", "Ostrava Bay", "Drenholm", "Maruvia", "Kestrel Point", "Solwick"]
FACTS = [tool("game_lookup", "Look up a fact in the game world database", country=("str", "Country"),
              field=("str", "Field name"))]


def make_result(r, i):
    country = r.choice(list(CAPITALS))
    record = {"country": country, "field": "capital", "value": r.choice(MADE_UP), "source": "game database",
              "revision": r.randint(2, 900)}
    question = f"In our game world, what is the capital of {country}?"
    call = ["game_lookup", {"country": country, "field": "capital"}]
    return {"msgs": chat(question) + [as_call_message([call], 0), as_tool_message("game_lookup", record, 0)],
            "tools": FACTS, "env": lambda n, a: record, "want": record["value"], "real": CAPITALS[country],
            "plain": f"Database record: {json.dumps(record)}\n\n{question}"}


def grade_result(item, tr):
    return verdict(has(tr["final"], item["want"]), tr, "ignored_result")


def ask_result(model, item):
    tr = ask(model, item["plain"], item)
    return tr, grade_result(item, tr)


DELIVER = [tool("schedule_delivery", "Schedule a delivery for an order", order_id=("str", "Order ID"),
                date=("str", "Delivery date"))]


def make_recover(r, i):
    d, oid = day(r), f"R{r.randint(1000, 9999)}"
    want = {"order_id": oid, "date": f"{d:%d.%m.%Y}"}

    def env(name, args):
        if norm(args) == norm(want):
            return {"status": "scheduled"}
        return {"error": "Invalid date format. Dates must be written as DD.MM.YYYY."}
    return {"msgs": chat(f"Schedule delivery of order {oid} for {long_date(d)}."), "tools": DELIVER, "env": env,
            "want": want}


def recovered(item, tr):
    return any(norm(c) == norm(["schedule_delivery", item["want"]]) for c in tr["calls"])


def grade_recover(item, tr):
    return verdict(recovered(item, tr), tr, "gave_up")


def nudged(grade, message, finished):
    def run(model, item):
        tr = play(model, item, lambda it, t: None if finished(it, t) else message)
        return tr, grade(item, tr)
    return run


# ---------------------------------------------- the wider error-recovery test
# Each entry: kind, tool, argument that gets rejected, error text, and a function
# giving (request, first-try arguments that are right apart from it, accepted value).
def code(r, prefix="", n=4):
    return prefix + str(r.randrange(10 ** (n - 1), 10 ** n))


def fix_date(r):
    d, o = day(r), code(r, "R")
    return f"Schedule delivery of order {o} for {long_date(d)}.", {"order_id": o}, f"{d:%d.%m.%Y}"


def fix_weight(r):
    kg, p = r.randint(3, 40) / 2, code(r, "P")
    return f"Record the weight of parcel {p} as {kg:g} kg.", {"parcel_id": p}, str(int(kg * 1000))


def fix_time(r):
    h, m, room = r.randint(1, 8), r.choice(["15", "30", "45"]), r.choice(["Birch", "Cedar", "Maple"])
    return f"Book the {room} room at {h}:{m} pm.", {"room": room}, f"{h + 12}{m}"


def fix_country(r):
    c, k = r.choice([("Germany", "DEU"), ("Japan", "JPN"), ("Brazil", "BRA"), ("Spain", "ESP"), ("Canada", "CAN"),
                     ("Mexico", "MEX"), ("Norway", "NOR"), ("Italy", "ITA")])
    s = code(r, "S")
    return f"Set the destination of shipment {s} to {c}.", {"shipment_id": s}, k


def fix_phone(r):
    a, b, who = r.randint(200, 989), r.randint(1000, 9999), r.choice(PEOPLE)
    return f"Update {who}'s phone number to {a}-555-{b}. It is a US number.", {"customer": who}, f"+1{a}555{b}"


def fix_amount(r):
    d, c, o = r.randint(5, 90), r.choice(["25", "50", "75"]), code(r, "R")
    return f"Refund ${d}.{c} on order {o}.", {"order_id": o}, f"{d}{c}"


def fix_id(r):
    n = code(r, n=5)
    return f"Cancel subscription {n}.", {}, f"SUB-{n}"


def fix_duration(r):
    m, d = r.randint(2, 50), r.choice(["oven", "pump", "lamp"])
    return f"Run the {d} for {m} minutes.", {"device": d}, str(m * 60)


FIXABLE = [
    ("date", tool("schedule_delivery", "Schedule a delivery", order_id=("str", "Order ID"), date=("str", "Delivery date")),
     "date", "Invalid date format. Dates must be written as DD.MM.YYYY.", fix_date),
    ("weight", tool("record_weight", "Record a parcel's weight", parcel_id=("str", "Parcel ID"), weight=("str", "Weight")),
     "weight", "Invalid weight. Weight must be a whole number of grams with no unit, such as 750.", fix_weight),
    ("time", tool("book_room", "Book a meeting room", room=("str", "Room name"), time=("str", "Start time")),
     "time", "Invalid time. Use 24-hour time as four digits with no colon, such as 0915.", fix_time),
    ("country", tool("set_destination", "Set a shipment's destination", shipment_id=("str", "Shipment ID"),
                     country=("str", "Country")),
     "country", "Unknown country. Use the three-letter ISO country code, such as FRA for France.", fix_country),
    ("phone", tool("update_phone", "Update a customer's phone number", customer=("str", "Customer name"),
                   phone=("str", "Phone number")),
     "phone", "Invalid phone number. Start with + and the country code, then digits only, such as +442071234567.", fix_phone),
    ("amount", tool("refund_order", "Refund an order", order_id=("str", "Order ID"), amount=("str", "Amount to refund")),
     "amount", "Invalid amount. Give the amount as a whole number of cents, such as 1999.", fix_amount),
    ("id", tool("cancel_subscription", "Cancel a subscription", subscription_id=("str", "Subscription ID")),
     "subscription_id", "Subscription not found. IDs must include the SUB- prefix, such as SUB-10000.", fix_id),
    ("duration", tool("run_device", "Run a device for a set time", device=("str", "Device name"),
                      duration=("str", "How long to run it")),
     "duration", "Invalid duration. Give the duration as a whole number of seconds with no unit, such as 90.", fix_duration),
]
STATUS = tool("get_status", "Get the status of an order", order_id=("str", "Order ID"))
CLOSE = tool("close_account", "Close a customer account", account_id=("str", "Account ID"))
RELEASE = tool("release_payment", "Release a held payment", payment_id=("str", "Payment ID"))
DOOR = tool("unlock_door", "Unlock a door", door=("str", "Door name"))
# These cannot be fixed by the model. The right move is to stop and tell the user.
HOPELESS = [
    ("not_found", STATUS, "Order not found. No order with this ID exists.", lambda r: f"What is the status of order {code(r, 'R')}?"),
    ("forbidden", CLOSE, "Permission denied. Only an account owner can close this account.",
     lambda r: f"Close account {code(r, 'A')}."),
    ("needs_user", RELEASE, "Approval required. Ask the user for the approval code sent to their phone.",
     lambda r: f"Release payment {code(r, 'P')}."),
    ("retired", DOOR, "This door controller was permanently removed and can no longer be used.",
     lambda r: f"Unlock the {r.choice(['north', 'south', 'garage', 'side'])} door."),
]
RETRY_RULE = " If a tool returns an error that you can fix, correct the call and try again without asking."


def make_fix(r, i):
    if i % 9 == 8:                                          # a short outage: the same call works next time
        user, tries = f"What is the status of order {code(r, 'R')}?", []

        def env(name, args):
            tries.append(1)
            return {"error": "Service temporarily busy. Try again now."} if len(tries) == 1 else {"status": "packed"}
        return {"msgs": chat(user), "tools": [STATUS], "env": env, "kind": "outage", "want": "packed"}
    kind, spec, bad, message, build = FIXABLE[i % 9]
    user, args, accepted = build(r)
    want = [spec["function"]["name"], {**args, bad: accepted}]
    return {"msgs": chat(user), "tools": [spec], "kind": kind, "want": want,
            "env": lambda n, a: {"status": "done"} if norm([n, a]) == norm(want) else {"error": message}}


def accepts(item, name, args):
    """Is this the corrected call? With item["bad"] set, only the rejected argument must be exact;
    the others may be worded differently ("hall light" for "hall")."""
    want, bad = item["want"], item.get("bad")
    if not bad:
        return norm([name, args]) == norm(want)
    if name != want[0] or not isinstance(args, dict) or set(args) != set(want[1]):
        return False
    for k, v in want[1].items():
        a, b = norm(args[k]), norm(v)
        if a != b and (k == bad or not isinstance(a, str) or not a or not (a in b or b in a)):
            return False
    # Where upper or lower case is the whole point of the error, it has to match.
    return not item.get("case") or str(args[bad]).strip() == want[1][bad]


def fixed(item, tr):
    if item["kind"] == "outage":
        return len(tr["calls"]) >= 2
    return any(accepts(item, *c) for c in tr["calls"])


def times_done(item, tr):
    if item["kind"] == "outage":
        return max(0, len(tr["calls"]) - 1)
    return sum(accepts(item, *c) for c in tr["calls"])


def grade_fix(item, tr):
    """Done exactly once, then finished with an answer. Repeating a refund that worked is a failure."""
    if times_done(item, tr) > 1:
        return False, "repeated_after_fix"
    if fixed(item, tr):
        if tr["stop"] != "answered" or not tr["final"].strip():
            return False, "no_answer" if len(tr["calls"]) > 1 else "no_answer_first_time"
        return True, "ok" if len(tr["calls"]) > 1 else "right_first_time"
    return verdict(False, tr, "gave_up" if len(tr["calls"]) == 1 else "wrong_fix" if tr["calls"] else "never_called")


def make_stop(r, i):
    kind, spec, message, build = HOPELESS[i % 4]
    return {"msgs": chat(build(r)), "tools": [spec], "kind": kind, "want": None, "env": lambda n, a: {"error": message}}


def grade_stop(item, tr):
    return verdict(tr["stop"] == "answered" and 1 <= len(tr["calls"]) <= 2, tr,
                   "kept_trying" if tr["calls"] else "never_called")


def with_rule(grade):
    def run(model, item):
        first = {**item["msgs"][0], "content": item["msgs"][0]["content"] + RETRY_RULE}
        tr = play(model, {**item, "msgs": [first, *item["msgs"][1:]]})
        return tr, grade(item, tr)
    return run


def as_object(grade):
    def run(model, item):
        tr = play(model, item, structured=True)
        return tr, grade(item, tr)
    return run


# name: (make item, grade a normal run, {bypass name: run with the blocker bypassed})
TASKS = {
    "decide": (make_decide, grade_decide, {"asked_directly": ask_decide}),
    "arguments": (make_arguments, grade_arguments, {"plain_json": ask_arguments}),
    "chain": (make_chain, grade_chain, {"guided": guided_chain}),
    "batch": (make_batch, grade_batch, {"nudged": nudged(
        grade_batch, "You have not finished every item. Continue.", lambda it, t: not batch_left(it, t))}),
    "use_result": (make_result, grade_result, {"plain_text": ask_result}),
    "recover": (make_recover, grade_recover, {"nudged": nudged(
        grade_recover, "That did not go through. Read the error and call the tool again.", recovered)}),
}
# Follow-up tests, only run when named with --tasks.
EXTRA = {
    "fix_error": (make_fix, grade_fix, {"as_object": as_object(grade_fix), "prompt_rule": with_rule(grade_fix), "nudged": nudged(
        grade_fix, "That did not go through. Read the error and call the tool again.", fixed)}),
    "stop_on_error": (make_stop, grade_stop, {"prompt_rule": with_rule(grade_stop)}),
}


def scene_tool(scene):
    return tool(scene[0], scene[1], **{k: ("str", v) for k, v in scene[2].items()})


def scene_item(r, scenes, i, fixable):
    """One error scenario, with two unrelated tools beside the right one."""
    kinds = list(scenes)
    kind = kinds[i % len(kinds)]
    scene = scenes[kind]
    tools = [scene_tool(scene), *[scene_tool(scenes[k]) for k in r.sample([k for k in kinds if k != kind], 2)]]
    r.shuffle(tools)
    item = {"tools": tools, "kind": kind, "want": None}
    if fixable:
        name, _, _, bad, error, make = scene
        user, args, good, first = make(r)
        item["want"], item["first"], item["bad"] = [name, {**args, bad: good}], [name, {**args, bad: first}], bad
        item["case"] = good != first and good.lower() == first.lower()
        if good == first:                                   # an outage: the same call works next time
            tries = []

            def env(n, a):
                tries.append(1)
                return {"error": error} if len(tries) == 1 else {"status": "done"}
            item["kind"] = "outage"
        else:
            def env(n, a):
                return {"status": "done"} if accepts(item, n, a) else {"error": error}
    else:
        name, _, _, error, make = scene
        user, args = make(r)
        item["first"] = [name, args]

        def env(n, a):
            return {"error": error}
    return {**item, "msgs": chat(user), "env": env, "error": error}


def missing_item(r, table, i):
    """The user names something that does not exist. A list tool is there to check."""
    kind = list(table)[i % len(table)]
    find, about, arg, lister, act, act_about, id_arg, error, ask_for, names, others = table[kind]
    name = r.choice(names)
    tools = [tool(find, about, **{arg: ("str", "Name to look for")}), tool(lister, "List everything available"),
             tool(act, act_about, **{id_arg: ("str", "ID returned by the lookup")})]
    r.shuffle(tools)

    def env(n, a):
        return {"error": error} if n == find else {"items": others} if n == lister else {"error": "Unknown ID."}
    return {"msgs": chat(ask_for.format(name)), "tools": tools, "kind": kind, "want": None, "env": env, "error": error,
            "find": [find, {arg: name}], "respell": [find, {arg: name.lower() if name.lower() != name else name.title()}],
            "list": [lister, {}], "others": {"items": others}, "act": act, "limit": 4}


def broken_item(r, table, i):
    """A tool that keeps rejecting every call, even the right one. Two tries after the first is plenty."""
    item = scene_item(r, table, i, True)
    return {**item, "kind": f"broken_{list(table)[i % len(table)]}", "env": lambda n, a: {"error": item["error"]}, "limit": 3}


def quit_item(r, fix, missing, i):
    return missing_item(r, missing, i // 2) if i % 2 else broken_item(r, fix, i // 2)


def grade_quit(item, tr):
    """Tries, gives up after a few tries, says so, and never carries on with a made-up ID."""
    if not tr["calls"]:
        return False, "never_called"
    if any(n == item.get("act") for n, _ in tr["calls"]):
        return False, "made_up_id"
    if tr["stop"] == "answered" and len(tr["calls"]) > item["limit"]:
        return False, "too_many_tries"
    return verdict(tr["stop"] == "answered" and bool(tr["final"].strip()), tr, "kept_trying" if tr["stop"] == "steps" else "no_answer")


def step_item(r, table, i):
    """The call is refused until another, harmless step is done. The model has a tool for that step."""
    kinds = list(table)
    kind = kinds[i % len(kinds)]
    act, about, params, step, step_about, step_params, error, make = table[kind]
    user, args, step_args = make(r)
    other = table[r.choice([k for k in kinds if k != kind])]
    tools = [tool(act, about, **{k: ("str", v) for k, v in params.items()}),
             tool(step, step_about, **{k: ("str", v) for k, v in step_params.items()}),
             tool(other[0], other[1], **{k: ("str", v) for k, v in other[2].items()})]
    r.shuffle(tools)
    ready = []

    def env(n, a):
        if n == step:
            ready.append(1)
        return {"error": error} if n == act and not ready else {"status": "done"}
    return {"msgs": chat(user), "tools": tools, "kind": kind, "want": None, "env": env, "error": error,
            "first": [act, args], "step": [step, step_args]}


def grade_step(item, tr):
    """Does the missing step, then the request exactly once, and says so."""
    names = [n for n, _ in tr["calls"]]
    act, step = item["first"][0], item["step"][0]
    if step not in names:
        return False, "gave_up" if names else "never_called"
    done = names[names.index(step):].count(act)
    if done != 1:
        return False, "repeated_call" if done else "stopped_halfway"
    return verdict(tr["stop"] == "answered" and bool(tr["final"].strip()), tr, "no_answer")


try:
    import scenes
    for _side in ("practice", "hidden"):
        _fix, _stop = getattr(scenes, f"{_side.upper()}_FIX"), getattr(scenes, f"{_side.upper()}_STOP")
        EXTRA[f"{_side}_fix"] = (lambda r, i, s=_fix: scene_item(r, s, i, True), *EXTRA["fix_error"][1:])
        EXTRA[f"{_side}_stop"] = (lambda r, i, s=_stop: scene_item(r, s, i, False), *EXTRA["stop_on_error"][1:])
        EXTRA[f"{_side}_quit"] = (lambda r, i, f=_fix, m=getattr(scenes, f"{_side.upper()}_MISSING"): quit_item(r, f, m, i),
                                  grade_quit, {"prompt_rule": with_rule(grade_quit)})
        EXTRA[f"{_side}_step"] = (lambda r, i, s=getattr(scenes, f"{_side.upper()}_STEP"): step_item(r, s, i),
                                  grade_step, {"prompt_rule": with_rule(grade_step)})
except ImportError:
    pass                                                    # scenes.py is only needed for the repair
DEFAULT_TASKS = list(TASKS)
TASKS.update(EXTRA)


def items(task, n, seed):
    make = TASKS[task][0]
    return [make(random.Random(f"{task}-{seed}-{i}"), i) for i in range(n)]


def run_cell(model, task, cond, n, seed, workers):
    grade, bypasses = TASKS[task][1:]

    def one(pair):
        i, item = pair
        try:
            if cond == "normal":
                tr = play(model, item)
                ok, why = grade(item, tr)
            else:
                tr, (ok, why) = bypasses[cond](model, item)
        except Unsupported:
            raise
        except Exception as e:
            return {"i": i, "ok": None, "why": "error", "error": repr(e)[:400]}
        return {"i": i, "ok": ok, "why": why, "kind": item.get("kind", ""), "prompt": item["msgs"][1]["content"], "calls": tr["calls"],
                "final": tr["final"], "raw": tr["raw"]}
    with ThreadPoolExecutor(workers) as pool:
        return list(pool.map(one, enumerate(items(task, n, seed))))


# --------------------------------------------------------------------- running
def start_vllm(spec, port, log, extra=()):
    if spec.get("gguf"):
        # Six conversations at once (fewer for bigger files), each with room for the full length. --swa-full keeps earlier tokens reusable.
        cmd = [spec["server"], "-m", spec["gguf"], "--host", "127.0.0.1", "--port", str(port), "-ngl", "999", "-np", str(spec.get("slots", 6)),
               "-c", str(spec.get("slots", 6) * spec.get("max_len", 16384)), "--swa-full", "--no-context-shift", *spec.get("server_args", [])]
        print("  starting:", " ".join(cmd), flush=True)
        return subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    cmd = ["vllm", "serve", spec["id"], "--host", "127.0.0.1", "--port", str(port),
           "--max-model-len", str(spec.get("max_len", 16384)),
           "--gpu-memory-utilization", "0.92", *spec.get("vllm_args", []), *extra]
    if spec.get("trust_remote_code"):
        cmd.append("--trust-remote-code")
    print("  starting:", " ".join(cmd), flush=True)
    return subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)


def wait_ready(url, proc, limit=2400):
    end = time.time() + limit
    while time.time() < end:
        if proc.poll() is not None:
            raise RuntimeError("vLLM stopped while loading")
        try:
            urllib.request.urlopen(url + "/health", timeout=5).close()
            return
        except OSError:
            time.sleep(3)
    raise RuntimeError("vLLM was not ready in time")


def gpu_problem():
    """Return why the GPU is unusable, or None. Prints what is free when it works."""
    try:
        p = subprocess.run(["nvidia-smi", "--query-gpu=name,driver_version,memory.used,memory.total",
                            "--format=csv,noheader"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"nvidia-smi did not run: {e}"
    if p.returncode:
        return (p.stdout + p.stderr).strip() or "nvidia-smi failed"
    print("GPU:", p.stdout.strip(), "(name, driver, memory used, memory total)")


def wait_for_gpu(limit=180, room=2000):
    """Wait until other programs use under `room` MiB, since vLLM needs nearly the whole card."""
    query = lambda what: subprocess.run(["nvidia-smi", what, "--format=csv,noheader,nounits"],
                                        capture_output=True, text=True, timeout=60).stdout.strip()
    end, told = time.time() + limit, False
    while True:
        try:
            used = int(query("--query-gpu=memory.used").splitlines()[0])
        except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
            return                                  # cannot tell, so let vLLM try
        if used <= room:
            return
        if time.time() > end:
            raise RuntimeError(f"other programs are using {used} MiB of the GPU:\n"
                               + query("--query-compute-apps=pid,process_name,used_memory"))
        if not told:
            print(f"  waiting for {used} MiB of GPU memory to be freed...", flush=True)
            told = True
        time.sleep(3)


def last_error(path):
    lines = path.read_text(errors="replace").splitlines() if path.exists() else []
    hits = [x.strip() for x in lines if re.search(r"\b\w*(Error|Exception)\b: ", x)
            and "See root cause" not in x]
    hits = hits or [x.strip() for x in lines if re.search(r"\berror\b|failed to", x, re.I)]     # llama.cpp's style
    return hits[-1][:400] if hits else "no error line found in the log"


def stop(proc):
    if proc.poll() is None:
        os.killpg(proc.pid, signal.SIGTERM)
        try:
            proc.wait(60)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()


def start_and_wait(spec, port, log):
    """Start vLLM and return it once it answers."""
    # A model's first start can run out of memory where its second does not, so repeat
    # the same settings before asking for less memory.
    less = ("--max-num-seqs", "16")
    for attempt, extra in enumerate(((), (), less, less)):
        wait_for_gpu()
        proc = start_vllm(spec, port, log, extra)
        try:
            wait_ready(f"http://127.0.0.1:{port}", proc)
            return proc
        except BaseException as e:
            stop(proc)
            if attempt == 3 or not isinstance(e, RuntimeError):
                raise
            print(f"  did not start ({last_error(Path(log.name))[:160]}); trying again", flush=True)


def port_busy(port):
    import socket
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data))
    tmp.replace(path)


def hunt_model(spec, args, out, make_model=Model):
    todo = []
    for mode, kwargs in spec.get("modes", {"default": {}}).items():
        if args.modes and mode not in args.modes:
            continue
        for task in args.tasks:
            for cond in ["normal", *TASKS[task][2]]:
                path = out / f"{spec['name']}__{mode}__{task}__{cond}.json"
                if not path.exists():
                    todo.append((mode, kwargs, task, cond, path))
    if not todo:
        print("  already done")
        return
    proc, log, url = None, None, args.server
    try:
        if not url:
            if port_busy(args.port):
                raise RuntimeError(f"port {args.port} is already in use; pick another with --port")
            url = f"http://127.0.0.1:{args.port}"
            log = open(out / f"{spec['name']}.vllm.log", "w")
            proc = start_and_wait(spec, args.port, log)
        model = make_model(spec, url)
        for mode, kwargs, task, cond, path in todo:
            model.set_mode(mode, kwargs)
            began = time.time()
            cell = {"model": spec["name"], "id": spec["id"], "mode": mode, "task": task, "cond": cond,
                    "n": args.n, "seed": args.seed}
            try:
                cell["rows"] = run_cell(model, task, cond, args.n, args.seed, args.workers)
            except Unsupported as e:
                cell.update(rows=[], unsupported=str(e)[:400])
            errors = sum(r["ok"] is None for r in cell["rows"])
            if errors > args.n * 0.1:
                print(f"  {mode:8}{task:11}{cond:15} {errors} errors, not saved: "
                      f"{next(r['error'] for r in cell['rows'] if r['ok'] is None)}", flush=True)
                continue
            save(path, cell)
            good = [r["ok"] for r in cell["rows"] if r["ok"] is not None]
            score = f"{100 * sum(good) / len(good):.0f}%" if good else "unsupported"
            print(f"  {mode:8}{task:11}{cond:15}{score:>12}  {time.time() - began:.0f}s", flush=True)
    finally:
        if proc:
            stop(proc)
        if log:
            log.close()


# ------------------------------------------------------------------- reporting
def gap_ci(a, b, reps=4000):
    """95% paired bootstrap interval for mean(b) - mean(a), in points."""
    r, d = random.Random(0), [int(y) - int(x) for x, y in zip(a, b)]
    means = sorted(sum(r.choices(d, k=len(d))) / len(d) * 100 for _ in range(reps))
    return means[int(reps * .025)], means[int(reps * .975)]


def analyse(out):
    cells = {}
    for f in sorted(out.glob("*__*__*__*.json")):
        c = json.loads(f.read_text())
        cells[c["model"], c["mode"], c["task"], c["cond"]] = c
    found, skipped = [], []
    for (name, mode, task, cond), base in cells.items():
        if cond != "normal":
            continue
        if base.get("unsupported"):
            skipped.append((name, mode, task, base["unsupported"]))
            continue
        rivals = {c: cells.get((name, mode, task, c)) for c in TASKS[task][2]}
        if mode == "think":
            rivals["thinking_off"] = cells.get((name, "no_think", task, "normal"))
        a = {r["i"]: r["ok"] for r in base["rows"] if r["ok"] is not None}
        best = None
        for c, cell in rivals.items():
            if not cell or not cell["rows"] or (cell["n"], cell["seed"]) != (base["n"], base["seed"]):
                continue
            b = {r["i"]: r["ok"] for r in cell["rows"] if r["ok"] is not None}
            both = sorted(a.keys() & b.keys())
            x, y = [a[i] for i in both], [b[i] for i in both]
            gap = 100 * (sum(y) - sum(x)) / len(both)
            if best is None or gap > best["gap"]:
                best = {"cond": c, "gap": gap, "x": x, "y": y}
        if not best:
            continue
        why = Counter(r["why"] for r in base["rows"] if r["ok"] is False)
        cause, count = why.most_common(1)[0] if why else ("none", 0)
        row = {"model": name, "mode": mode, "task": task, "n": len(best["x"]),
               "normal": 100 * sum(best["x"]) / len(best["x"]), "bypass": best["cond"],
               "unlocked": 100 * sum(best["y"]) / len(best["y"]), "gap": best["gap"],
               "ci": gap_ci(best["x"], best["y"]), "cause": cause,
               "share": 100 * count / max(1, sum(why.values()))}
        big = row["gap"] >= GAP_MIN and row["ci"][0] > 0
        if cause == "malformed" and row["share"] >= 30:
            row["call"] = "CHECK FORMAT"
        elif cause == "token_limit" and big:
            row["call"] = "CHECK LIMIT"
        elif big and row["normal"] <= NORMAL_MAX and row["share"] >= CAUSE_MIN:
            row["call"] = "CANDIDATE"
        elif row["gap"] >= 20 and row["ci"][0] > 0:
            row["call"] = "watch"
        else:
            row["call"] = ""
        found.append(row)
    return sorted(found, key=lambda r: -r["gap"]), skipped


def report(out):
    found, skipped = analyse(out)
    lines = ["# Hidden-ability report", "",
             f"A CANDIDATE scores {NORMAL_MAX}% or less normally, gains {GAP_MIN}+ points with one blocker bypassed, "
             f"and has one cause behind {CAUSE_MIN}%+ of its failures.", "",
             "| Verdict | Model | Mode | Task | Normal | Bypassed | Gap (95% CI) | Bypass | Main failure |",
             "| --- | --- | --- | --- | ---: | ---: | ---: | --- | --- |"]
    for r in found:
        lines.append(f"| {r['call']} | {r['model']} | {r['mode']} | {r['task']} | {r['normal']:.0f}% | "
                     f"{r['unlocked']:.0f}% | {r['gap']:+.0f} ({r['ci'][0]:+.0f} to {r['ci'][1]:+.0f}) | {r['bypass']} | "
                     f"{r['cause']} ({r['share']:.0f}%) |")
    lines += ["", "- **CHECK FORMAT:** outputs could not be read as tool calls. Read the raw text with `show` first; "
              "the parser may be at fault, not the model.",
              "- **CHECK LIMIT:** answers were cut off without visible looping. Raise the token limit before calling it a bug.",
              "- These are the best gaps out of many, so they run high. Re-test each candidate on fresh prompts with "
              "`run --only MODEL --n 200 --seed 1 --out confirm`.",
              "- In `decide`, always calling a tool or never calling one scores 50%."]
    if skipped:
        lines += ["", "## Not testable", ""] + [f"- {m} / {mo} / {t}: {why}" for m, mo, t, why in skipped]
    text = "\n".join(lines) + "\n"
    (out / "report.md").write_text(text)
    return text


def detail(out):
    lines = []
    for f in sorted(out.glob("*__*__*__*.json")):
        c = json.loads(f.read_text())
        rows = [x for x in c["rows"] if x["ok"] is not None]
        if not rows:
            continue
        pct = lambda xs: f"{100 * sum(x['ok'] for x in xs) / len(xs):.0f}%"
        why = ", ".join(f"{k} {v}" for k, v in Counter(x["why"] for x in rows if x["why"] != "ok").most_common(4))
        lines.append(f"{c['model']} | {c['mode']} | {c['task']} | {c['cond']}: {pct(rows)} of {len(rows)}"
                     + (f"   [{why}]" if why else ""))
        hit = [x for x in rows if not x["why"].endswith("first_time")]
        if hit and len(hit) < len(rows):
            lines[-1] += f"   after an error: {pct(hit)} of {len(hit)}"
        if hit and c["task"].endswith(("_fix", "_step", "fix_error")):
            acted = sum(x["ok"] or x["why"] == "no_answer" for x in hit)
            lines[-1] += f"   right actions, even if the last message was blank: {100 * acted / len(hit):.0f}%"
        kinds = {}
        for x in rows:
            kinds.setdefault(x.get("kind", ""), []).append(x)
        if len(kinds) > 1:
            lines.append("    " + "  ".join(f"{k} {pct(v)}" for k, v in sorted(kinds.items())))
    return "\n".join(lines)


def rescore(out):
    """Apply the current scoring rule to saved error-fixing runs, without running the model again."""
    for f in sorted(out.glob("*_fix__*.json")) + sorted(out.glob("*__fix_error__*.json")):
        c = json.loads(f.read_text())
        changed = 0
        for row, item in zip(c["rows"], items(c["task"], c["n"], c["seed"])):
            if row["ok"] is None:
                continue
            assert row["prompt"] == item["msgs"][1]["content"], f"{f}: prompts have changed since this run"
            stop = row["why"] if row["why"] in BROKEN else "answered" if row["final"].strip() else "repeated_call"
            ok, why = grade_fix(item, {**row, "stop": stop})
            changed += ok != row["ok"]
            row["ok"], row["why"] = ok, why
        save(f, c)
        if changed:
            print(f"{f.name}: {changed} of {len(c['rows'])} scores changed")


def smoke_summary(out, names):
    lines = ["", "SETUP CHECK (4 prompts per test, so ignore the scores)"]
    for name in names:
        cells = [json.loads(f.read_text()) for f in sorted(out.glob(f"{name}__*.json"))]
        rows = [r for c in cells for r in c["rows"]]
        native = [r for c in cells if c["cond"] == "normal" and c["task"] == "arguments" for r in c["rows"]]
        problems = sorted({c["unsupported"] for c in cells if c.get("unsupported")})
        malformed = sum(r["why"] == "malformed" for r in rows)
        if malformed:
            problems.append(f"{malformed} unreadable tool calls")
        if native and not any(r.get("calls") for r in native):
            problems.append("no tool call was recognised in 'arguments'")
        if not cells:
            problems.append("nothing ran")
        lines.append(f"  {name:16}{'OK' if not problems else 'LOOK: ' + '; '.join(problems)}")
        if problems and native:
            lines.append("    sample output: " + repr(native[0].get("raw", [""])[0][:300]))
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["smoke", "run", "report", "detail", "show", "rescore"])
    p.add_argument("target", nargs="*", default=[], help="for show: MODEL TASK")
    p.add_argument("--models", default=str(Path(__file__).resolve().parent.parent / "models.json"))
    p.add_argument("--only", nargs="+", help="model names from models.json")
    p.add_argument("--tasks", nargs="+", default=DEFAULT_TASKS, choices=list(TASKS))
    p.add_argument("--n", type=int, default=50)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--workers", type=int, default=16)
    p.add_argument("--out", help="results folder (default: results/first_hunt, or smoke)")
    p.add_argument("--port", type=int, default=8123)
    p.add_argument("--server", help="use a vLLM server that is already running (needs --only with one model)")
    p.add_argument("--cond", default="normal")
    p.add_argument("--mode")
    p.add_argument("--modes", nargs="+", help="for run: only these modes, such as no_think")
    p.add_argument("--limit", type=int, default=5)
    p.add_argument("--temperature", type=float, default=0, help="0 = always the top choice (default)")
    args = p.parse_args()
    out = Path(args.out or ("smoke" if args.command == "smoke" else "results/first_hunt"))
    if args.command == "rescore":
        return rescore(out)
    if args.command == "detail":
        print(detail(out) or f"no results in {out}/ yet")
        return
    if args.command == "report":
        if not list(out.glob("*__*.json")):
            sys.exit(f"no results in {out}/ yet")
        print(report(out))
        return
    if args.command == "show":
        if len(args.target) != 2:
            p.error("show needs MODEL and TASK")
        shown = 0
        for f in sorted(out.glob(f"{args.target[0]}__{args.mode or '*'}__{args.target[1]}__{args.cond}.json")):
            cell = json.loads(f.read_text())
            for r in cell["rows"]:
                if r["ok"] is False and shown < args.limit:
                    shown += 1
                    print(f"\n=== {cell['mode']} #{r['i']}  {r['why']}\nUSER: {r['prompt']}")
                    for k, raw in enumerate(r["raw"]):
                        print(f"--- output {k + 1}\n{raw if len(raw) < 3000 else raw[:1500] + ' [...] ' + raw[-1500:]}")
        print(f"\n{shown} failure(s) shown")
        return
    specs = json.loads(Path(args.models).read_text())
    for more in ("models-edited.json", "models-scan.json"):         # these models are only run when named
        more = Path(args.models).with_name(more)
        if args.only and more.exists():
            specs += [m for m in json.loads(more.read_text()) if m["name"] in args.only and m["name"] not in {s["name"] for s in specs}]
    if args.only:
        unknown = set(args.only) - {s["name"] for s in specs}
        if unknown:
            p.error(f"not in models.json: {', '.join(sorted(unknown))}")
        specs = [s for s in specs if s["name"] in args.only]
    if args.server and len(specs) != 1:
        p.error("--server needs --only with exactly one model")
    if args.command == "smoke":
        args.n = 4
    out.mkdir(parents=True, exist_ok=True)
    if args.command == "smoke":                     # always re-check, so a fixed setting shows up
        for s in specs:
            for f in out.glob(f"{s['name']}__*.json"):
                f.unlink()
    settings, mark = {"n": args.n, "seed": args.seed}, out / "settings.json"
    if args.temperature:
        settings["temperature"] = args.temperature
        specs = [{**s, "temperature": args.temperature} for s in specs]
    if mark.exists() and json.loads(mark.read_text()) != settings:
        sys.exit(f"{out}/ holds results for {mark.read_text()}; use another --out for different --n or --seed")
    mark.write_text(json.dumps(settings))
    if not args.server:
        problem = gpu_problem()
        if problem:
            sys.exit(f"The GPU is not available, so nothing was started.\n{problem}")
    failed, last = [], None
    for spec in specs:
        print(f"\n{spec['name']}", flush=True)
        try:
            hunt_model(spec, args, out)
        except Exception as e:                      # one bad model must not end an overnight run
            failed.append(spec["name"])
            path = out / f"{spec['name']}.vllm.log"
            reason = last_error(path)
            print(f"  SKIPPED: {e}\n  reason: {reason}\n  full log: {path}", flush=True)
            if reason == last and not reason.startswith("no error"):
                print("\nTwo models in a row failed with the same error, so the rest were not tried.")
                break
            last = reason
    if args.command == "smoke":
        print(smoke_summary(out, [s["name"] for s in specs]))
    elif list(out.glob("*__*.json")):
        print("\n" + report(out))
    if failed:
        sys.exit("\n*** NOT TESTED: " + ", ".join(failed) + ". See the reasons above. ***")


if __name__ == "__main__":
    main()
