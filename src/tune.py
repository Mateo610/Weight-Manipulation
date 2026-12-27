#!/usr/bin/env python3
"""The usual way to fix the same bug: a small fine-tune (LoRA), for comparison with the direct edit.

  python src/tune.py tune-1        the same practice scenes that fix-d was fitted on
  python src/tune.py tune-2        those, plus scenes about trying something else and knowing when to quit

Ordinary settings, chosen before running and not adjusted afterwards: rank 16 on every attention and MLP matrix of
the language model, AdamW, learning rate 2e-4, two passes, up to 100 examples of each group of scenes.
What it learns to write: the right call where one is needed, and otherwise the original model's own reply.
"""
import argparse, json, math, random, re, sys, time
from pathlib import Path

import torch
import hunt, repair

SCENES = {"tune-1": repair.GROUPS, "tune-2": (*repair.GROUPS, "persist", "step", "stuck", "missing", "finished", "loop")}
RANK, RATE, PASSES, EACH, MOST, GROUP, LONGEST = 16, 2e-4, 2, 16, 100, 8, 6000
PARTS = ("q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj")


def right_call(kind, msgs, item):
    """The call that the scene is asking for at this moment."""
    done = sum(m["role"] == "tool" for m in msgs)
    if kind == "chain":
        return item["gold"][done]
    if kind == "step":
        return item["step"] if done == 1 else item["first"]
    return item["want"]


def as_text(lab, call):
    """A call the way the model writes it, taken from its own chat template."""
    text = lab.render.template([{"role": "user", "content": "x"}, hunt.as_call_message([tuple(call)], 0)], None)
    text = text[text.index("<|tool_call>"):]
    text = text[:text.index("<tool_call|>") + len("<tool_call|>")]
    return text + "<|tool_response>"                            # the marker it stops on


@torch.no_grad()
def own_reply(lab, prompt, most=300):
    """What the untouched model says. None if it calls a tool, says nothing or does not finish."""
    ids = torch.tensor([lab.tok(prompt, add_special_tokens=False)["input_ids"]]).to(lab.device)
    stops = [lab.end_id, lab.tok.convert_tokens_to_ids("<|tool_response>")]
    out = lab.model.generate(input_ids=ids, attention_mask=torch.ones_like(ids), max_new_tokens=most, do_sample=False,
                             eos_token_id=stops, pad_token_id=lab.end_id)[0, ids.shape[1]:].tolist()
    if len(out) < 2 or out[-1] != lab.end_id or lab.call_id in out:
        return None
    return out


def lessons(lab, kinds, each=EACH):
    """[(prompt tokens, tokens to learn, kind)]"""
    scenes, out, skipped = repair.examples(each, "fit"), [], 0
    for kind in kinds:
        for msgs, tools, _, item in random.Random(kind).sample(scenes[kind], min(MOST, len(scenes[kind]))):
            prompt = lab.render.render(msgs, tools)
            want = (lab.tok(as_text(lab, right_call(kind, msgs, item)), add_special_tokens=False)["input_ids"]
                    if kind in repair.CALLS else own_reply(lab, prompt))
            if want is None:
                skipped += 1
                continue
            out.append((lab.tok(prompt, add_special_tokens=False)["input_ids"], want, kind))
    for q in repair.PLAIN:
        prompt = lab.render.render([{"role": "user", "content": q}], None)
        if (want := own_reply(lab, prompt)) is not None:
            out.append((lab.tok(prompt, add_special_tokens=False)["input_ids"], want, "plain"))
    print(f"{len(out)} examples; {skipped} left out because the original gave no usable reply", flush=True)
    return [x for x in out if len(x[0]) + len(x[1]) <= LONGEST]


class Lora:
    """Adds rank-16 changes to the frozen matrices. They are merged into the weights at the end."""
    def __init__(self, lab, rank=RANK):
        self.rank, self.parts, self.hooks = rank, {}, []
        torch.manual_seed(0)
        for p in lab.model.parameters():
            p.requires_grad_(False)
        for l, layer in enumerate(lab.layers):
            for name, mod in layer.named_modules():
                if name.split(".")[-1] in PARTS and isinstance(mod, torch.nn.Linear):
                    down = torch.nn.Parameter(torch.randn(rank, mod.in_features, device=lab.device) / math.sqrt(mod.in_features))
                    up = torch.nn.Parameter(torch.zeros(mod.out_features, rank, device=lab.device))
                    self.parts[l, name] = (mod, up, down)
                    self.hooks.append(mod.register_forward_hook(self.hook(up, down)))

    @staticmethod
    def hook(up, down):
        return lambda mod, args, output: output + (args[0].float() @ down.T @ up.T).to(output.dtype)

    def learn(self, on):
        return [p.requires_grad_(on) for _, up, down in self.parts.values() for p in (up, down)]

    @torch.no_grad()
    def merged(self):
        for h in self.hooks:
            h.remove()
        return {(l, name): (mod.weight.float() + up @ down).to(mod.weight.dtype).cpu() for (l, name), (mod, up, down) in self.parts.items()}


def loss_of(lab, prompt, want):
    ids = torch.tensor([prompt + want], device=lab.device)
    scores = lab.model(input_ids=ids, attention_mask=torch.ones_like(ids), use_cache=False,
                       logits_to_keep=len(want) + 1).logits[0, -len(want) - 1:-1].float()
    return torch.nn.functional.cross_entropy(scores, torch.tensor(want, device=lab.device))


def train(lab, data):
    lora = Lora(lab)
    params = lora.learn(True)
    for layer in lab.layers:                                    # saves memory; only the layers need to know it is training
        layer.train()
    lab.model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    lab.model.eval()
    for layer in lab.layers:
        layer.training = True
    steps, began, seen, recent = PASSES * math.ceil(len(data) / GROUP), time.time(), 0, []
    opt = torch.optim.AdamW(params, lr=RATE, weight_decay=0)
    rate = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1, (s + 1) / 10) * max(.05, 1 - s / steps))
    for epoch in range(PASSES):
        order = random.Random(epoch).sample(data, len(data))
        for a in range(0, len(order), GROUP):
            batch = order[a:a + GROUP]
            for prompt, want, _ in batch:
                loss = loss_of(lab, prompt, want) / len(batch)
                loss.backward()
                recent.append(loss.item() * len(batch))
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            opt.step(), rate.step(), opt.zero_grad()
            seen += 1
            if seen % 20 == 0 or seen == steps:
                left = (time.time() - began) / seen * (steps - seen) / 60
                print(f"  step {seen}/{steps}, loss {sum(recent) / len(recent):.4f}, about {left:.0f} min left", flush=True)
                recent = []
    if not all(torch.isfinite(p).all() for p in params):
        sys.exit("training broke down (not a number), so nothing was saved")
    lab.model.gradient_checkpointing_disable()
    lab.model.eval()
    lora.learn(False)
    return lora


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("name", choices=list(SCENES))
    p.add_argument("--model", default="google/gemma-4-E4B-it")
    p.add_argument("--device", default="cuda")
    p.add_argument("--each", type=int, default=EACH)
    a = p.parse_args(argv)
    dst = Path("repair") / a.name
    if dst.exists():
        return print(f"{dst} already exists")
    if a.device == "cuda":
        hunt.wait_for_gpu()
    began = time.time()
    lab, src = repair.load(argparse.Namespace(model=a.model, download=False, device=a.device, batch=4))
    data = lessons(lab, SCENES[a.name], a.each)
    print(f"{time.time() - began:.0f}s to prepare", flush=True)
    lora = train(lab, data)
    print(f"{sum(up.numel() + down.numel() for _, up, down in lora.parts.values()) / 1e6:.1f} million numbers trained, in "
          f"{len(lora.parts)} matrices, {(time.time() - began) / 60:.0f} minutes in all", flush=True)
    repair.save_weights(src, dst, lora.merged(), {"base": str(src), "how": "LoRA", "rank": RANK, "rate": RATE, "passes": PASSES,
                                                  "examples": len(data), "minutes": round((time.time() - began) / 60)})


if __name__ == "__main__":
    main()
