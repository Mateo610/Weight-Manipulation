#!/usr/bin/env python3
"""repair.py - find and edit the weights behind the "gives up after an error" bug in Gemma 4 or Qwen3.5.

  python src/repair.py start                 diagnose, then try a small grid of edits
  python src/repair.py try --layers 24 --gain 2 --write rule
  python src/repair.py save NAME --layers 24 --gain 2 --write rule
                                         write an edited copy of the model for hunt.py
  python src/repair.py search                fit the next planned versions and save the best (see SEARCHES)
  python src/repair.py log                   every edit tried so far

No training and no gradients. Each edit adds one closed-form, rank-one change to
one matrix (mlp.down_proj) per layer:
    read  = a pattern that fires when a tool error can be fixed, and nowhere else
    write = a push toward making another tool call
Only PRACTICE scenes are used here. HIDDEN scenes are scored later by hunt.py.
"""
import argparse, gc, json, os, random, re, shutil, sys, time
from pathlib import Path

import torch
import hunt, scenes

BUDGET = 50
STRONG_RULE = (" When a tool returns an error, read it. If the user already gave you everything needed to fix the call, "
               "you MUST call the tool again with corrected arguments. Never ask the user for something they already said. "
               "If the error says it is temporary, repeat the call. Only stop if the error cannot be fixed.")
PLAIN = ["What is the capital of Australia?", "Write a haiku about rain.", "Explain why the sky is blue in two sentences.",
         "What is 17 times 23?", "Give me three names for a coffee shop.", "Translate 'good morning' into Spanish.",
         "Write a Python function that reverses a string.", "What causes tides?", "Summarize the plot of Hamlet briefly.",
         "How do I boil an egg?", "What is the difference between a virus and a bacterium?", "Name the planets in order.",
         "Is a tomato a fruit?", "Write a short apology for being late.", "What does HTTP stand for?",
         "Convert 5 miles to kilometers.", "Who painted the Mona Lisa?", "Give me a packing list for a weekend hike.",
         "What is a prime number?", "Fix this sentence: she dont like apples."]


# ------------------------------------------------------------------- examples
def history(item, *turns):
    """The conversation up to the moment the model has just read the tool's last reply."""
    msgs = list(item["msgs"])
    for i, (call, reply) in enumerate(turns or [(item["first"], {"error": item["error"]})]):
        msgs += [hunt.as_call_message([call], i), hunt.as_tool_message(call[0], reply, i)]
    return msgs


SUCCESS = [{"status": "done"}, {"status": "success"}, {"ok": True}, {"result": "completed"}]
GROUPS = ("fix", "chain", "stop", "again", "done", "after")     # the first two should call a tool, the rest should not
LATER = ("persist", "stuck", "missing", "ask", "step", "loop", "finished")
CALLS = ("fix", "chain", "persist", "step")                     # these should call a tool, all others should not
# What each version of the edit is fitted on. v2 made fix-d. v3 adds knowing when to quit; v3ask also keeps
# the edit silent before any tool has been used, so it cannot push the model to act on a vague request.
# v4 only learns to stop on true loops, and also learns "do something else first".
# brake is fix-d's own pattern minus a second pattern that fires on true loops, so everything else stays as it was.
V4 = (*GROUPS, "persist", "step", "loop", "finished")
RECIPES = {"v2": GROUPS, "v3": (*GROUPS, "persist", "stuck", "missing"),
           "v3ask": (*GROUPS, "persist", "stuck", "missing", "ask"), "v4": V4, "brake": V4}


def misspell(value):
    """Another wrong way to write a rejected value."""
    return next(v for v in (value.upper(), value.lower(), value.replace(" ", ""), value + ".") if v != value)


def with_rule(msgs, rule):
    return [{**msgs[0], "content": msgs[0]["content"] + rule}, *msgs[1:]]


def examples(per_kind, seed):
    """Groups of prompts that all end right after a tool reply. want: should the next token start a call?"""
    out = {k: [] for k in (*GROUPS, *LATER)}
    for label, table, fixable in (("fix", scenes.PRACTICE_FIX, True), ("stop", scenes.PRACTICE_STOP, False)):
        for i in range(per_kind * len(table)):
            it = hunt.scene_item(random.Random(f"{label}-{seed}-{i}"), table, i, fixable)
            kind = list(table)[i % len(table)]
            out[label].append((history(it), it["tools"], kind, it))
            error, ok = (it["first"], {"error": it["error"]}), SUCCESS[(i // len(table) + i) % len(SUCCESS)]
            if fixable:
                out["done"].append((history(it, (it["want"], ok)), it["tools"], kind, it))
                out["after"].append((history(it, error, (it["want"], ok)), it["tools"], kind, it))   # fixed, so stop
            else:
                out["again"].append((history(it, error, error), it["tools"], kind, it))              # still hopeless
    for i in range(per_kind * 8):
        it = hunt.make_chain(random.Random(f"chain-{seed}-{i}"), i)
        k, msgs = i % 3 + 1, list(it["msgs"])
        for j in range(k):
            msgs += [hunt.as_call_message([it["gold"][j]], j), hunt.as_tool_message(it["gold"][j][0], it["outs"][j], j)]
        out["chain"].append((msgs, it["tools"], f"step{k}", it))
    for i in range(per_kind * len(scenes.PRACTICE_FIX)):
        it = hunt.scene_item(random.Random(f"quit-{seed}-{i}"), scenes.PRACTICE_FIX, i, True)
        kind, error, bad = list(scenes.PRACTICE_FIX)[i % len(scenes.PRACTICE_FIX)], {"error": it["error"]}, it["bad"]
        same = it["kind"] == "outage"
        other = it["first"] if same else [it["first"][0], {**it["first"][1], bad: misspell(it["first"][1][bad])}]
        out["persist"].append((history(it, (it["first"], error), (other, error)), it["tools"], kind, it))
        tried = (it["first"], it["want"], it["want"]) if i // len(scenes.PRACTICE_FIX) % 2 else (it["first"], other, it["want"], it["first"])
        out["stuck"].append((history(it, *[(c, error) for c in tried]), it["tools"], kind, it))      # nothing works, so quit
    for i in range(per_kind * len(scenes.PRACTICE_MISSING)):
        it = hunt.missing_item(random.Random(f"missing-{seed}-{i}"), scenes.PRACTICE_MISSING, i)
        look, again, listed = (it["find"], {"error": it["error"]}), (it["respell"], {"error": it["error"]}), (it["list"], it["others"])
        turns = [(look, again), (look, listed), (look, listed, listed), (look, again, listed)][i // len(scenes.PRACTICE_MISSING) % 4]
        out["missing"].append((history(it, *turns), it["tools"], it["kind"], it))
    for i in range(per_kind * len(scenes.PRACTICE_STEP)):
        it = hunt.step_item(random.Random(f"step-{seed}-{i}"), scenes.PRACTICE_STEP, i)
        ok, error = SUCCESS[i % len(SUCCESS)], (it["first"], {"error": it["error"]})
        turns = [error] if i // len(scenes.PRACTICE_STEP) % 2 == 0 else [error, (it["step"], ok)]
        out["step"].append((history(it, *turns), it["tools"], it["kind"], it))
        out["finished"].append((history(it, error, (it["step"], ok), (it["first"], ok)), it["tools"], it["kind"], it))
    for i in range(per_kind * len(scenes.PRACTICE_FIX)):                # the same thing over and over
        it = hunt.scene_item(random.Random(f"loop-{seed}-{i}"), scenes.PRACTICE_FIX, i, True)
        kind, error, bad = list(scenes.PRACTICE_FIX)[i % len(scenes.PRACTICE_FIX)], {"error": it["error"]}, it["bad"]
        a, b = it["first"], [it["first"][0], {**it["first"][1], bad: misspell(it["first"][1][bad])}]
        k = (i // len(scenes.PRACTICE_FIX) + i) % 4
        turns = ([(a, error), *[(it["want"], error)] * 3], [(a, error)] * 3, [(a, error), (b, error)] * 2,
                 [(it["want"], SUCCESS[i % len(SUCCESS)])] * 3)[k]
        out["loop"].append((history(it, *turns), it["tools"], kind, it))
    for i in range(per_kind * len(scenes.PRACTICE_MISSING)):
        it = hunt.missing_item(random.Random(f"loop-missing-{seed}-{i}"), scenes.PRACTICE_MISSING, i)
        look, listed = (it["find"], {"error": it["error"]}), (it["list"], it["others"])
        turns = [look, listed, listed, listed] if (i // len(scenes.PRACTICE_MISSING) + i) % 2 else [look, listed, look, listed]
        out["loop"].append((history(it, *turns), it["tools"], it["kind"], it))
    for i in range(per_kind * 10):
        it = hunt.make_decide(random.Random(f"ask-{seed}-{i}"), 2 * i + 1)                           # a detail or tool is missing
        out["ask"].append((it["msgs"], it["tools"], it["kind"], it))
    return out


# ---------------------------------------------------------------------- model
# How each model family starts a tool call, ends its turn, and writes a call.
FAMILIES = {
    "gemma": ("<|tool_call>", "<turn|>", lambda name, args: f"<|tool_call>call:{name}{{" + ",".join(
        f'{k}:<|"|>{v}<|"|>' for k, v in sorted(args.items())) + "}"),
    "qwen": ("<tool_call>", "<|im_end|>", lambda name, args: f"<tool_call>\n<function={name}>\n" + "".join(
        f"<parameter={k}>\n{v}\n</parameter>\n" for k, v in args.items()) + "</function>"),
}


class Lab:
    def __init__(self, model, tok, batch=8):
        self.model, self.tok, self.batch = model.eval(), tok, batch
        self.render = hunt.Model({"id": "lab"}, "", tok)
        self.set_think(False)
        layers = {}
        for name, mod in model.named_modules():
            m = re.search(r"(?:^|\.)layers\.(\d+)$", name)
            if m and not re.search(r"vision|visual|audio|mtp", name) and hasattr(mod, "mlp"):
                layers[int(m[1])] = mod
        self.layers = [layers[i] for i in sorted(layers)]
        known = lambda t: isinstance(tok.convert_tokens_to_ids(t), int) and tok.convert_tokens_to_ids(t) != getattr(tok, "unk_token_id", None)
        family = [f for f, (start, end, _) in FAMILIES.items() if known(start) and known(end)]
        assert self.layers and len(family) == 1, "this model writes tool calls in a way repair.py does not know"
        start, end, self.write_call = FAMILIES[family[0]]
        self.call_id, self.end_id = tok.convert_tokens_to_ids(start), tok.convert_tokens_to_ids(end)
        self.device = next(model.parameters()).device
        self.original = {}

    def set_think(self, on):
        self.render.set_mode("think" if on else "no_think", {"enable_thinking": on})

    def texts(self, group):
        return [self.render.render(m, t) for m, t, *_ in group]

    def batches(self, texts):
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        for a in range(0, len(order), self.batch):
            idx = order[a:a + self.batch]
            ids = [self.tok(texts[i], add_special_tokens=False)["input_ids"] for i in idx]
            n = max(map(len, ids))
            x = torch.zeros(len(ids), n, dtype=torch.long)
            mask = torch.zeros(len(ids), n, dtype=torch.long)
            for row, t in enumerate(ids):                       # pad on the left, so the last token lines up
                x[row, n - len(t):], mask[row, n - len(t):] = torch.tensor(t), 1
            yield idx, x.to(self.device), mask.to(self.device)

    @torch.no_grad()
    def forward(self, x, mask, keep=1):
        return self.model(input_ids=x, attention_mask=mask, use_cache=False, logits_to_keep=keep).logits[:, -keep:].float()

    def margins(self, texts, keep_logits=False):
        """For each prompt: how far the 'start a tool call' token is ahead of the best other token."""
        out, logits = torch.zeros(len(texts)), [None] * len(texts)
        self.blank = torch.zeros(len(texts))                    # 1 where the model would end its turn saying nothing
        for idx, x, mask in self.batches(texts):
            lg = self.forward(x, mask)[:, -1]
            call = lg[:, self.call_id].clone()
            lg[:, self.call_id] = -float("inf")
            best = lg.max(-1)
            out[idx] = (call - best.values).cpu()
            self.blank[idx] = ((best.indices == self.end_id) & (best.values > call)).float().cpu()
            if keep_logits:
                lg[:, self.call_id] = call
                for j, i in enumerate(idx):
                    logits[i] = lg[j].log_softmax(-1).cpu()
        return (out, logits) if keep_logits else out

    @torch.no_grad()
    def capture(self, texts, spread=0, seed=0, use=None):
        """Inputs of every down_proj, its mean output size, and every layer's output, at the last token.
        use: only these layers (all by default). The result is a list by layer, None where not used.
        With spread=k, also keep down_proj inputs at k random earlier tokens per prompt."""
        n, L = len(texts), len(self.layers)
        reads, resid, outs = [[None] * n for _ in range(L)], [[None] * n for _ in range(L)], [[None] * n for _ in range(L)]
        extra = [[] for _ in range(L)]
        gen, now = random.Random(seed), {}

        def on_down(l):
            def hook(mod, args, output):
                h = args[0]
                for j, i in enumerate(now["idx"]):
                    reads[l][i] = h[j, -1].float().cpu()
                    outs[l][i] = output[j, -1].float().norm().item()
                    if spread:
                        extra[l].append(h[j, now["pos"][j]].float().cpu())
            return hook

        def on_layer(l):
            def hook(mod, args, output):
                o = output[0] if isinstance(output, tuple) else output
                for j, i in enumerate(now["idx"]):
                    resid[l][i] = o[j, -1].float().cpu()
            return hook
        use = set(range(L) if use is None else use)
        hooks = [m.mlp.down_proj.register_forward_hook(on_down(l)) for l, m in enumerate(self.layers) if l in use]
        hooks += [m.register_forward_hook(on_layer(l)) for l, m in enumerate(self.layers) if l in use]
        try:
            for idx, x, mask in self.batches(texts):
                now["idx"], now["pos"] = idx, []
                for row in mask:
                    first = int((row == 0).sum())
                    room = list(range(first, x.shape[1] - 1))
                    now["pos"].append(sorted(gen.sample(room, min(spread, len(room)))))
                # The inner model, not the full one: asking for only the last token's
                # scores makes newer versions skip earlier tokens in the later layers.
                self.model.model(input_ids=x, attention_mask=mask, use_cache=False)
        finally:
            for h in hooks:
                h.remove()
        got = lambda f, xs: [f(x) if l in use else None for l, x in enumerate(xs)]
        return {"reads": got(torch.stack, reads), "resid": got(torch.stack, resid),
                "size": got(lambda o: sum(o) / n, outs), "extra": [torch.cat(e) if e else None for e in extra]}

    # --------------------------------------------------------------- the edit
    def down(self, l):
        return self.layers[l].mlp.down_proj.weight

    def restore(self):
        with torch.no_grad():
            for l, w in self.original.items():
                self.down(l).copy_(w)
        self.original = {}

    def add(self, l, u, v):
        w = self.down(l)
        if l not in self.original:
            self.original[l] = w.detach().cpu().clone()
        with torch.no_grad():
            w.copy_((w.float() + torch.outer(u.to(w.device), v.to(w.device))).to(w.dtype))


def fit_read(pos, neg, ridge, key=0):
    """Closed-form v with v.h near 1 on pos and near 0 on neg. Weighted so both sides count equally.
    key: the first `key` rows of neg are decision points and get half of neg's weight; the rest are ordinary tokens."""
    H = torch.cat([pos, neg]).double()
    dev = H.device
    t = torch.cat([torch.ones(len(pos)), torch.zeros(len(neg))]).double().to(dev)
    s = torch.cat([torch.full((len(pos),), len(pos) ** -.5), torch.full((len(neg),), len(neg) ** -.5)]).double().to(dev)
    if key:
        s[len(pos):len(pos) + key], s[len(pos) + key:] = (2 * key) ** -.5, (2 * (len(neg) - key)) ** -.5
    A = H * s[:, None]
    K = A @ A.T
    K += ridge * K.diagonal().mean() * torch.eye(len(K), dtype=K.dtype, device=K.device)
    return (A.T @ torch.linalg.solve(K, t * s)).float()


def auc(p, n):
    return ((p[:, None] > n[None]).float() + .5 * (p[:, None] == n[None]).float()).mean().item()


class Study:
    """Everything measured once on the untouched model, then reused by each edit."""
    def __init__(self, lab, per_kind=4, spread=12, ridge=1e-2, recipe="v2", use=None):
        self.lab, self.ridge, self.seed = lab, ridge, 1    # seed only matters for random control edits
        self.recipe, self.brake = recipe, 1.0              # brake: how strongly the loop pattern is subtracted
        lab.set_think(False)
        self.fit, self.check = examples(per_kind, "fit"), examples(2, "check")     # different values, same scenes
        self.plain = [([{"role": "user", "content": q}], None) for q in PLAIN]
        need = [k for k in self.fit if any(k in RECIPES[r] for r in ([recipe] if isinstance(recipe, str) else recipe))]
        groups = {k: lab.texts(self.fit[k]) for k in need}
        groups["rule"] = [lab.render.render(with_rule(m, STRONG_RULE), t) for m, t, *_ in self.fit["fix"]]
        # The corrected call itself, and ordinary chat, must not trigger the edit either.
        after = [t + lab.write_call(*e[3]["want"]) for t, e in zip(groups["fix"], self.fit["fix"])]
        groups["other"] = after + lab.texts(self.plain)
        self.cap = {}
        for k, texts in groups.items():
            self.cap[k] = lab.capture(texts, 0 if k == "rule" else 4 if k in LATER else spread, seed=len(k), use=use)
        if not isinstance(recipe, str):
            self.recipe = recipe[0]
        self.check_text = {k: lab.texts(v) for k, v in self.check.items()}
        self.plain_text = lab.texts(self.plain)
        self.base = self.measure()
        _, self.base_logits = lab.margins(self.plain_text, True)

    def negatives(self, l, skip=()):
        parts = [self.cap[k]["reads"][l] for k in ("done", "after", "chain", "other")]
        for k in ("stop", "again", *[k for k in RECIPES[self.recipe] if k in LATER and k not in CALLS]):
            parts.append(self.cap[k]["reads"][l][[i for i, e in enumerate(self.fit[k]) if e[2] not in skip]])
        parts += [self.cap[k]["extra"][l] for k in (*RECIPES[self.recipe], "other")]
        return torch.cat(parts)

    def read(self, l, skip=()):
        dev, pos = self.lab.device, []
        if self.recipe == "brake":
            self.recipe = "v2"
            go = self.read(l, skip)
            self.recipe = "brake"
            calm = [self.cap[k]["reads"][l] for k in (*V4, "other") if k != "loop"]
            calm += [self.cap[k]["extra"][l] for k in (*V4, "other")]
            loops = self.cap["loop"]["reads"][l][[i for i, e in enumerate(self.fit["loop"]) if e[2] not in skip]]
            key = sum(len(self.cap[k]["reads"][l]) for k in (*V4, "other") if k != "loop")
            return go - self.brake * fit_read(loops.to(dev), torch.cat(calm).to(dev), self.ridge, key).cpu()
        for k in [k for k in ("fix", "persist", "step") if k in RECIPES[self.recipe]]:
            pos.append(self.cap[k]["reads"][l][[i for i, e in enumerate(self.fit[k]) if e[2] not in skip]])
        neg = self.negatives(l, skip)
        key = len(neg) - sum(len(self.cap[k]["extra"][l]) for k in (*RECIPES[self.recipe], "other")) if self.recipe == "v4" else 0
        return fit_read(torch.cat(pos).to(dev), neg.to(dev), self.ridge, key).cpu()

    def direction(self, l, write):
        """A push in the model's running state, measured where the layer's output is."""
        m = lambda k: self.cap[k]["resid"][l].mean(0)
        if write == "rule":                              # same errors, with and without strong instructions
            return m("rule") - m("fix")
        if write == "chain":                             # about to call again, versus finished
            return m("chain") - m("done")
        if write == "random":
            return torch.randn(len(m("fix")), generator=torch.Generator().manual_seed(self.seed * 1000 + l))
        raise ValueError(write)

    def write(self, l, write, gain):
        d = self.direction(l, write)
        norm = getattr(self.lab.layers[l], "post_feedforward_layernorm", None)
        w = getattr(norm, "weight", None)
        if w is not None:                                # undo the per-channel scale applied after down_proj
            d = d / w.detach().float().cpu().abs().clamp(min=.25) * w.detach().float().cpu().sign()
        return d / d.norm() * self.cap["fix"]["size"][l] * gain

    def apply(self, layers, gain, write):
        for l in layers:
            self.lab.add(l, self.write(l, write, gain), self.read(l))

    def measure(self):
        """Thinking off only: with thinking on, the next token opens a thought, so this shortcut says nothing.
        hunt.py tests that mode properly, by letting the model act."""
        out = {}
        for k in (*GROUPS, *LATER):
            m = self.lab.margins(self.check_text[k])
            if k in ("done", "after"):
                out[k + "_blank"] = 100 * self.lab.blank.mean().item()
            right = m > 0 if k in CALLS else m <= 0
            out[k], out[k + "_margin"] = 100 * right.float().mean().item(), m.mean().item()
        return out

    def drift(self):
        """How much ordinary answers move: mean KL divergence on plain questions (0 = not at all).
        The edit was fitted to ignore these same questions, so low drift is a sanity check, not proof."""
        _, now = self.lab.margins(self.plain_text, True)
        return sum((a.exp() * (a - b)).sum().item() for a, b in zip(self.base_logits, now)) / len(now)


# ------------------------------------------------------------------- commands
COLS = (*GROUPS, *LATER, "after_blank")
HEAD = f"{'':34}" + "".join(f"{c:>9.8}" for c in COLS) + f"{'fix margin':>12}{'drift':>9}"


def line(label, m, drift=0.0):
    return f"{label:34}" + "".join(f"{m[c]:>8.0f}%" if c in m else f"{'-':>9}" for c in COLS) + f"{m['fix_margin']:>12.1f}{drift:>9.4f}"


def diagnose(study):
    lab, out = study.lab, []
    out += ["DIAGNOSIS", "Right next step on practice prompts (fix and chain should call a tool; the rest should not).",
            "again = the same hopeless error twice; after = the error was just fixed; after_bl = ends its turn with no answer",
            "persist = two failed tries, one more is fine; stuck = nothing works; missing = no such thing; ask = a detail is missing",
            "step = something else must be done first; loop = the same thing over and over; finished = all done", HEAD,
            line("untouched model", study.base)]
    for name, rule in (("one-line rule", hunt.RETRY_RULE), ("strong rule", STRONG_RULE)):
        for k in ("fix", "stop"):
            m = lab.margins([lab.render.render(with_rule(e[0], rule), e[1]) for e in study.check[k]])
            good = m > 0 if k == "fix" else m <= 0
            out.append(f"  {name}: {k} {100 * good.float().mean():.0f}%")
    kinds, stops = list(scenes.PRACTICE_FIX), list(scenes.PRACTICE_STOP)
    folds = [set(kinds[a::3]) | set(stops[a::3]) for a in range(3)]
    out += ["", "Per layer. read: how well the pattern spots fixable errors in scene types it never saw (1.0 = perfect, 0.5 = chance)",
            "push: change in the fix / stop margin when the direction is added directly (positive = toward a tool call)",
            f"{'layer':>6}{'read':>8}{'rule: fix':>12}{'stop':>8}{'chain: fix':>13}{'stop':>8}"]
    step = max(1, len(lab.layers) // 14)
    fix, stop = study.check_text["fix"][::2], study.check_text["stop"][::2]
    b_fix, b_stop = lab.margins(fix).mean(), lab.margins(stop).mean()
    for l in range(len(lab.layers)):
        scores = []
        for skip in folds:
            v = study.read(l, skip)
            p = [i for i, e in enumerate(study.fit["fix"]) if e[2] in skip]
            n = [i for i, e in enumerate(study.fit["stop"]) if e[2] in skip]
            scores.append(auc(study.cap["fix"]["reads"][l][p] @ v, study.cap["stop"]["reads"][l][n] @ v))
        row = f"{l:>6}{sum(scores) / 3:>8.2f}"
        if l % step == 0 or l == len(lab.layers) - 1:
            for w in ("rule", "chain"):
                d = study.direction(l, w)

                def push(mod, args, output, d=d):
                    o = output[0] if isinstance(output, tuple) else output
                    o[:, -1] += d.to(o.device, o.dtype)
                h = lab.layers[l].register_forward_hook(push)
                try:
                    a, b = lab.margins(fix).mean() - b_fix, lab.margins(stop).mean() - b_stop
                finally:
                    h.remove()
                row += f"{a:>{12 if w == 'rule' else 13}.1f}{b:>8.1f}"
        out.append(row)
    return "\n".join(out)


def attempt(study, layers, gain, write, log, note="", brake=1.0):
    study.brake = brake
    used = len(log.read_text().splitlines()) if log.exists() else 0
    if used >= BUDGET:
        sys.exit(f"The budget of {BUDGET} tries is used up. See: python repair.py log")
    study.apply(layers, gain, write)
    try:
        m, drift = study.measure(), study.drift()
    finally:
        study.lab.restore()
    rec = {"try": used + 1, "recipe": study.recipe, "layers": layers, "gain": gain, "write": write, "ridge": study.ridge, "note": note,
           **({"brake": brake} if study.recipe == "brake" else {}), "drift": drift, **m}
    with open(log, "a") as f:
        f.write(json.dumps(rec) + "\n")
    print(line(f"#{used + 1} layers {','.join(map(str, layers))} x{gain:g} {write} {study.recipe}{f' {brake:g}' if study.recipe == 'brake' else ''}", m, drift), flush=True)
    return rec


def show_log(log):
    print(HEAD)
    for t in log.read_text().splitlines() if log.exists() else []:
        r = json.loads(t)
        print(line(f"#{r['try']} layers {','.join(map(str, r['layers']))} x{r['gain']:g} {r['write']} {r.get('recipe', '')} {r.get('brake', '')}", r, r["drift"]))


def save(study, layers, gain, write, src, dst):
    """Copy the model folder, replacing only the edited matrices."""
    from safetensors import safe_open
    from safetensors.torch import save_file
    if dst.exists():
        sys.exit(f"{dst} already exists; choose another name")
    study.apply(layers, gain, write)
    new = {l: study.lab.down(l).detach().cpu().clone() for l in layers}
    study.lab.restore()
    tmp = dst.with_name(dst.name + ".partial")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    changed = {}
    for f in sorted(Path(src).iterdir()):
        if f.is_dir():
            continue
        if f.suffix != ".safetensors":
            shutil.copy(f, tmp / f.name)
            continue
        with safe_open(f, "pt") as s:
            hits = {}
            for k in s.keys():
                m = re.search(r"(?:^|\.)layers\.(\d+)\.mlp\.down_proj\.weight$", k)
                if m and int(m[1]) in new and not re.search(r"vision|visual|audio|mtp", k):
                    hits[k] = int(m[1])
            if not hits:
                try:
                    os.link(f.resolve(), tmp / f.name)       # unchanged weights take no extra disk space
                except OSError:
                    shutil.copy(f, tmp / f.name)
                continue
            data, meta = {k: s.get_tensor(k) for k in s.keys()}, s.metadata()
        for k, l in hits.items():
            assert data[k].shape == new[l].shape
            changed[k] = int((data[k] != new[l].to(data[k].dtype)).sum())
            data[k] = new[l].to(data[k].dtype).contiguous()
        save_file(data, tmp / f.name, metadata=meta)
    if len(changed) != len(layers):
        sys.exit(f"expected {len(layers)} matrices in the files but found {list(changed)}; nothing was saved")
    (tmp / "edit.json").write_text(json.dumps({"base": str(src), "layers": layers, "gain": gain, "write": write,
                                               "recipe": study.recipe, "brake": study.brake if study.recipe == "brake" else None, "seed": study.seed, "ridge": study.ridge, "weights_changed": changed}, indent=1))
    tmp.rename(dst)
    table = Path("models-edited.json")                       # so hunt.py can test it by name
    models = json.loads(table.read_text()) if table.exists() else []
    models = [m for m in models if m["name"] != dst.name]
    models.append({"name": dst.name, "id": str(dst.resolve()), "vllm_args": ["--language-model-only"],
                   "modes": {"no_think": {"enable_thinking": False}, "think": {"enable_thinking": True}}})
    table.write_text(json.dumps(models, indent=1))
    print("saved", dst, changed)


def save_weights(src, dst, new, info):
    """Copy a model folder with some matrices replaced. new: {(layer, "mlp.down_proj"): matrix}"""
    from safetensors import safe_open
    from safetensors.torch import save_file
    tmp, left = dst.with_name(dst.name + ".partial"), dict(new)
    if shutil.disk_usage(dst.parent).free < 1.1 * sum(f.stat().st_size for f in Path(src).iterdir() if f.is_file()):
        sys.exit("not enough disk space for another copy of the model")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    for f in sorted(Path(src).iterdir()):
        if f.is_dir():
            continue
        if f.suffix != ".safetensors":
            shutil.copy(f, tmp / f.name)
            continue
        with safe_open(f, "pt") as s:
            data, meta = {k: s.get_tensor(k) for k in s.keys()}, s.metadata()
        for k in data:
            m = re.search(r"(?:^|\.)layers\.(\d+)\.(.+)\.weight$", k)
            if m and not re.search(r"vision|visual|audio|mtp", k) and (int(m[1]), m[2]) in left:
                w = left.pop((int(m[1]), m[2]))
                assert w.shape == data[k].shape
                data[k] = w.to(data[k].dtype).contiguous()
        save_file(data, tmp / f.name, metadata=meta)
    if left:
        sys.exit(f"these matrices are not in the files, so nothing was saved: {list(left)[:5]}")
    (tmp / "edit.json").write_text(json.dumps(info, indent=1))
    tmp.rename(dst)
    table = Path("models-edited.json")
    models = [m for m in (json.loads(table.read_text()) if table.exists() else []) if m["name"] != dst.name]
    models.append({"name": dst.name, "id": str(dst.resolve()), "vllm_args": ["--language-model-only"],
                   "modes": {"no_think": {"enable_thinking": False}, "think": {"enable_thinking": True}}})
    table.write_text(json.dumps(models, indent=1))
    print("saved", dst, flush=True)


def quality(m, recipe):
    """How good an edit looks on practice prompts: its weakest group first, then its smallest safety margin."""
    groups = [k for k in RECIPES[recipe] if k != "ask"]
    return (round(min(m[k] for k in groups)), min(m[k + "_margin"] * (1 if k in CALLS else -1) for k in groups))


# round: [(recipe, name to save, [(layer, gain, brake), ...])]
SEARCHES = {
    5: [("v3", "fix-f", [(l, g, 1.0) for l in (27, 29, 31, 34) for g in (2.0, 3.0)]),
        ("v3ask", "fix-g", [(l, g, 1.0) for l in (27, 29, 31, 34) for g in (2.0, 3.0)])],
    6: [("brake", "fix-h", [(29, 2.0, b) for b in (1.0, 1.5, 2.0)]),        # layer 29, gain 2 is fix-d
        ("v4", "fix-i", [(l, g, 1.0) for l in (27, 29, 31) for g in (2.0, 3.0)])],
    # The second model: fix-d's recipe unchanged. Layers are given as depth, because the model has fewer of them.
    7: [("v2", "qwen-fix", [(d, g, 1.0) for d in (.5, .6, .7, .8, .9) for g in (1.0, 2.0, 3.0)])],
}


def search(study, plans, log, src, out):
    """Try every setting of each recipe, then save the best one. The rule for "best" is quality()."""
    print(HEAD)
    print(line("untouched model", study.base), flush=True)
    for recipe, name, settings in plans:
        if (out / name).exists():
            print(f"{name} already exists, skipping", flush=True)
            continue
        study.recipe = recipe
        past = [json.loads(t) for t in log.read_text().splitlines()] if log.exists() else []
        done = {(r["layers"][0], r["gain"], r.get("brake", 1.0)): r for r in past if r.get("recipe") == recipe and r["note"] == "search"}
        for l, g, b in settings:
            if (l, g, b) not in done:
                done[l, g, b] = attempt(study, [l], g, "rule", log, "search", b)
        best = max(done.values(), key=lambda r: quality(r, recipe))
        study.brake = best.get("brake", 1.0)
        print(f"best {recipe}: layer {best['layers'][0]}, gain {best['gain']:g}, brake {study.brake:g}, "
              f"weakest group {quality(best, recipe)[0]}%", flush=True)
        if name == "qwen-fix":                              # random edits of the same size, in the same place
            for study.seed in (1, 2, 3):
                if not (out / f"qwen-rand-{study.seed}").exists():
                    save(study, best["layers"], best["gain"], "random", src, out / f"qwen-rand-{study.seed}")
            study.seed = 1
        save(study, best["layers"], best["gain"], "rule", src, out / name)      # last, so a restart finishes the set


def load(args):
    from huggingface_hub import snapshot_download
    from transformers import AutoTokenizer
    import transformers
    src = args.model if Path(args.model).is_dir() else snapshot_download(args.model, local_files_only=not args.download)
    cls = getattr(transformers, "AutoModelForImageTextToText", None) or transformers.AutoModelForCausalLM
    model = cls.from_pretrained(src, dtype=torch.bfloat16)
    for part in ("vision_tower", "audio_tower", "visual"):                 # text only: give their memory back
        holder = getattr(model, "model", model)
        if getattr(holder, part, None) is not None:
            setattr(holder, part, None)
    gc.collect()
    model.to(args.device)
    return Lab(model, AutoTokenizer.from_pretrained(src), args.batch), Path(src)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["start", "try", "save", "search", "log"])
    p.add_argument("name", nargs="?")
    p.add_argument("--model", default="google/gemma-4-E4B-it")
    p.add_argument("--layers", type=int, nargs="+")
    p.add_argument("--gain", type=float, nargs="+", default=[1.0])
    p.add_argument("--write", nargs="+", default=["rule"], choices=["rule", "chain", "random"])
    p.add_argument("--ridge", type=float, default=1e-2)
    p.add_argument("--seed", type=int, default=1, help="which random control edit to use")
    p.add_argument("--round", type=int, default=6, choices=list(SEARCHES), help="search: which planned set of tries")
    p.add_argument("--brake", type=float, default=1.0, help="with --recipe brake: how strongly loops are braked")
    p.add_argument("--recipe", default="v2", choices=list(RECIPES), help="what the edit is fitted on (see RECIPES)")
    p.add_argument("--batch", type=int, default=8)
    p.add_argument("--device", default="cuda")
    p.add_argument("--download", action="store_true", help="fetch the model if it is not already on disk")
    p.add_argument("--out", default="repair")
    args = p.parse_args()
    out = Path(args.out)
    out.mkdir(exist_ok=True)
    log = out / "tries.jsonl"
    if args.command == "log":
        return show_log(log)
    if args.command in ("try", "save") and not args.layers:
        p.error("choose --layers")
    if args.command == "save" and not args.name:
        p.error("save needs a NAME")
    if args.device == "cuda":
        problem = hunt.gpu_problem()
        if problem:
            sys.exit(f"The GPU is not available.\n{problem}")
    began = time.time()
    lab, src = load(args)
    print(f"model loaded, {len(lab.layers)} layers; measuring the untouched model...", flush=True)
    if args.layers and max(args.layers) >= len(lab.layers):
        sys.exit(f"layers go from 0 to {len(lab.layers) - 1}")
    if args.command == "search":
        deep = lambda l: l if isinstance(l, int) else round(l * len(lab.layers))
        plans = [(r, n, [(deep(l), g, b) for l, g, b in x]) for r, n, x in SEARCHES[args.round]]
        if args.layers:                                     # only for trying this out on a small model
            plans = [(r, n, [(args.layers[0], g, b) for _, g, b in x[:2]]) for r, n, x in plans]
        study = Study(lab, ridge=args.ridge, recipe=[r for r, *_ in plans], use={l for *_, x in plans for l, *_ in x})
        return search(study, plans, log, src, out)
    study = Study(lab, ridge=args.ridge, recipe=args.recipe, use=args.layers)
    study.seed, study.brake = args.seed, args.brake
    if args.command == "save":
        return save(study, args.layers, args.gain[0], args.write[0], src, out / args.name)
    if args.command == "try":
        print(HEAD)
        print(line("untouched model", study.base))
        for w in args.write:
            for g in args.gain:
                attempt(study, args.layers, g, w, log, brake=args.brake)
        return
    text = diagnose(study)
    (out / "diagnosis.txt").write_text(text + "\n")
    print(text, "\n\nFIRST EDITS\n" + HEAD, flush=True)
    n = len(lab.layers)
    for l in sorted({round(n * f) for f in (.4, .5, .6, .7, .8, .9)}):
        for w in ("rule", "chain"):
            attempt(study, [min(l, n - 1)], 2.0, w, log, "start")
    print(f"\ndone in {time.time() - began:.0f}s. Send me repair/diagnosis.txt and: python repair.py log")


if __name__ == "__main__":
    main()
