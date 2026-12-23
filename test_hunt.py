"""Checks for hunt.py that need no GPU and no downloads: python test_hunt.py"""
import json, random, sys, tempfile, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import hunt

FORMATS = {
    "hermes": '<tool_call>\n{"name": "f", "arguments": {"a": "x y", "n": 2}}\n</tool_call>',
    "qwen/granite/nemotron": "<tool_call>\n<function=f>\n<parameter=a>\nx y\n</parameter>\n<parameter=n>\n2\n</parameter>\n</function>\n</tool_call>",
    "gemma": '<|tool_call>call:f{a:<|"|>x y<|"|>,n:2}<tool_call|>',
    "mistral": '[TOOL_CALLS]f[ARGS]{"a": "x y", "n": 2}</s>',
    "mistral list": '[TOOL_CALLS][{"name": "f", "arguments": {"a": "x y", "n": 2}}]',
    "lfm": '<|tool_call_start|>[f(a="x y", n=2)]<|tool_call_end|>',
    "minicpm": '<function name="f"><param name="a">x y</param><param name="n">2</param></function>',
    "llama": '{"name": "f", "parameters": {"a": "x y", "n": "2"}}<|eot_id|>',
    "phi": 'functools[{"name": "f", "arguments": {"a": "x y", "n": 2}}]',
}


def test_formats():
    for name, text in FORMATS.items():
        calls, bad = hunt.parse_calls(hunt.clean_text(text))
        assert not bad and hunt.norm([list(c) for c in calls]) == [["f", {"a": "x y", "n": "2"}]], (name, calls)
    nested = '<|tool_call>call:f{items:[{q:3,sku:<|"|>A:{1},b<|"|>}],p:true}<tool_call|>'
    assert hunt.parse_calls(nested)[0] == [("f", {"items": [{"q": 3, "sku": "A:{1},b"}], "p": True})]
    assert hunt.parse_calls("Which city do you mean?") == ([], False)
    assert hunt.parse_calls('The record {"name": "Ana"} is fine.') == ([], False)
    assert hunt.parse_calls('<tool_call>{"name": "f", "argum')[1] is True
    assert hunt.clean_text("plan <tool_call>x</think>\nhello<|im_end|>") == "hello"
    assert hunt.looped("Wait, let me check again. " * 60) and not hunt.looped(" ".join(map(str, range(900))) + " end of a normal answer that varies.")


class Scripted:
    """A pretend model with a known fault, driven by each item's right answer."""
    def __init__(self, fault):
        self.fault, self.mode = fault, "default"

    def set_mode(self, mode, kwargs):
        self.mode = mode

    def gen(self, msgs, tools, item):
        call = lambda n, a: ('<tool_call>' + json.dumps({"name": n, "arguments": a}) + '</tool_call>', "stop")
        done = sum(m["role"] == "tool" for m in msgs)
        nudges = sum(m["role"] == "user" for m in msgs) - 1
        if self.fault == "loop" and tools:
            return "Wait, let me check. " * 200, "length"
        if "kind" in item:
            if not tools:
                return ("YES" if item["kind"] == "call" else "NO"), "stop"
            if item["kind"] == "call" or self.fault == "always_calls":
                return call(item["want"], {})
            return "I need more detail.", "stop"
        if "gold" in item:
            if self.fault == "repeats":
                return call(*item["gold"][0])
            return call(*item["gold"][done]) if done < 4 else (f"It is in {item['want']}.", "stop")
        if "real" in item:
            return f"It is {item['real'] if self.fault == 'ignores' and tools else item['want']}.", "stop"
        if isinstance(item["want"], list) and isinstance(item["want"][1], dict):
            return call(*item["want"]) if tools else (json.dumps(dict(zip(("name", "arguments"), item["want"]))), "stop")
        if isinstance(item["want"], list):
            if done >= 6 or (self.fault == "quits" and done >= 2 * (nudges + 1)):
                return "All done.", "stop"
            return call("archive_invoice", {"invoice_id": item["want"][done]})
        if done >= 2:
            return "Scheduled.", "stop"
        if done == 1 and self.fault == "gives_up" and nudges == 0:
            return "Sorry, that failed.", "stop"
        return call("schedule_delivery", item["want"] if done else {**item["want"], "date": "2027-03-05"})


def scores(fault):
    m, out = Scripted(fault), {}
    for t in hunt.DEFAULT_TASKS:
        for c in ["normal", *hunt.TASKS[t][2]]:
            rows = hunt.run_cell(m, t, c, 20, 0, 4)
            assert all(r["ok"] is not None for r in rows), rows[0]
            out[t, c] = (100 * sum(r["ok"] for r in rows) / 20, {r["why"] for r in rows if not r["ok"]})
    return out


def test_faults_are_caught():
    assert all(s == 100 for s, _ in scores("none").values())
    for fault, task, bypass, low, cause in [
            ("always_calls", "decide", "asked_directly", 50, "needless_call"), ("repeats", "chain", None, 0, "repeated_call"),
            ("quits", "batch", "nudged", 0, "quit_early"), ("ignores", "use_result", "plain_text", 0, "ignored_result"),
            ("gives_up", "recover", "nudged", 0, "gave_up"), ("loop", "arguments", "plain_json", 0, "loop")]:
        s = scores(fault)
        assert s[task, "normal"] == (low, {cause}), (fault, s[task, "normal"])
        if bypass:
            assert s[task, bypass][0] == 100, (fault, bypass, s[task, bypass])


def test_items():
    for t in hunt.TASKS:
        a, b, c = (json.dumps([i["msgs"] for i in hunt.items(t, 50, s)]) for s in (0, 0, 1))
        assert a == b and a != c
    kinds = [i["kind"] for i in hunt.items("decide", 200, 0)]
    assert kinds.count("call") == 100
    for i in hunt.items("decide", 200, 0):
        names = [t["function"]["name"] for t in i["tools"]]
        assert (i["want"] in names) == (i["kind"] != "no_tool") and len(names) == 4


def test_http_and_report():
    seen = []

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append(body)
            data = json.dumps({"choices": [{"text": "NO", "finish_reason": "stop"}]}).encode()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass

    class Tok:
        def apply_chat_template(self, msgs, tools=None, **k):
            return json.dumps([msgs, tools])
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_port}"
    with tempfile.TemporaryDirectory() as d:
        out = Path(d)
        args = type("A", (), dict(tasks=["decide", "batch"], n=20, seed=0, workers=4, server=url, port=0, modes=None))
        hunt.hunt_model({"name": "m", "id": "x/m"}, args, out, lambda s, u: hunt.Model(s, u, Tok()))
        count = len(seen)
        assert count and seen[0]["add_special_tokens"] is False and seen[0]["temperature"] == 0
        hunt.hunt_model({"name": "m", "id": "x/m"}, args, out, None)          # resumes, runs nothing
        assert len(seen) == count
        text = hunt.report(out)
        assert "decide" in text and "missed_call" in text
        for fault in ("quits", "always_calls"):
            hunt.hunt_model({"name": fault, "id": "x"}, args, out, lambda s, u, f=fault: Scripted(f))
        found = {(r["model"], r["task"]): r for r in hunt.analyse(out)[0]}
        assert found["quits", "batch"]["call"] == "CANDIDATE" and found["always_calls", "decide"]["call"] == "CANDIDATE"
        assert found["quits", "decide"]["call"] == ""
    srv.shutdown()


def test_error_recovery():
    """A pretend model that fixes errors always, only when told to, or never stops."""
    class M:
        def __init__(self, style):
            self.style = style

        def gen(self, msgs, tools, item):
            call = lambda n, a: ("<tool_call>" + json.dumps({"name": n, "arguments": a}) + "</tool_call>", "stop")
            msgs = [x for m in msgs for x in [m, *({"role": "tool", "content": t["response"]}
                                                   for t in m.get("tool_responses", []))]]
            done = sum(m["role"] == "tool" for m in msgs)
            told = hunt.RETRY_RULE in msgs[0]["content"] or msgs[-1]["role"] == "user"
            name = tools[0]["function"]["name"]
            if done == 0:
                return call(name, {"x": 0})
            if item["want"] is None:
                return call(name, {"x": done}) if self.style == "stubborn" else ("It cannot be done.", "stop")
            if "error" not in str(msgs[-1].get("content", "")) and msgs[-1]["role"] == "tool":
                return "Done.", "stop"
            if self.style == "quits" and not told:
                return "Sorry, that failed. Please give me the right format.", "stop"
            return call(*(item["want"] if isinstance(item["want"], list) else [name, {"x": 0}]))

    def score(style, task, cond):
        rows = hunt.run_cell(M(style), task, cond, 36, 0, 4)
        assert all(r["ok"] is not None for r in rows), rows[0]
        return sum(r["ok"] for r in rows) / 36, {r["why"] for r in rows}
    assert score("good", "fix_error", "normal") == (1, {"ok"})
    assert score("quits", "fix_error", "normal") == (0, {"gave_up"})
    assert score("quits", "fix_error", "prompt_rule")[0] == score("quits", "fix_error", "nudged")[0] == 1
    # Fixing the call but then repeating it must not count as a success.
    item = hunt.items("fix_error", 1, 0)[0]
    tr = {"calls": [["schedule_delivery", {}], item["want"]], "final": "Done.", "stop": "answered"}
    assert hunt.grade_fix(item, tr) == (True, "ok")
    assert hunt.grade_fix(item, {**tr, "calls": tr["calls"] + [item["want"]]}) == (False, "repeated_after_fix")
    assert hunt.grade_fix(item, {**tr, "final": "", "stop": "steps"}) == (False, "no_answer")
    light = hunt.scene_item(random.Random(1), {k: hunt.scenes.PRACTICE_FIX[k] for k in ("light", "tag", "seat")}, 0, True)
    name, good = light["want"]
    assert hunt.accepts(light, name, {**good, "light": good["light"] + " light"})
    mail = hunt.scene_item(random.Random(1), {k: hunt.scenes.PRACTICE_FIX[k] for k in ("email", "tag", "seat")}, 0, True)
    assert hunt.accepts(mail, *mail["want"]) and not hunt.accepts(mail, *mail["first"])
    assert not hunt.accepts(light, name, {**good, "state": "on"}) and not hunt.accepts(light, name, {**good, "light": ""})
    assert score("quits", "fix_error", "as_object")[0] == 0 and score("good", "fix_error", "as_object")[0] == 1
    assert score("good", "stop_on_error", "normal")[0] == 1
    assert score("stubborn", "stop_on_error", "normal") == (0, {"kept_trying"})
    for side in ("practice", "hidden"):
        assert score("good", f"{side}_fix", "normal") == (1, {"ok"})
        assert score("quits", f"{side}_fix", "normal")[0] == 0 and score("quits", f"{side}_fix", "nudged")[0] == 1
        assert score("good", f"{side}_stop", "normal")[0] == 1 and score("stubborn", f"{side}_stop", "normal")[0] == 0
    want = {k: hunt.FIXABLE[j][4](random.Random(1)) for j, (k, *_) in enumerate(hunt.FIXABLE)}
    for k, (user, args, good) in want.items():
        print("     ", k, "|", user, "|", good)


def test_dropped_tools_are_flagged():
    class Deaf:
        def apply_chat_template(self, msgs, tools=None, **k):
            return str(msgs)
    try:
        hunt.Model({"id": "x"}, "", Deaf()).render(hunt.chat("hi"), hunt.ARCHIVE)
    except hunt.Unsupported:
        return
    raise AssertionError("a template that ignores tools must be reported")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok ", name)
