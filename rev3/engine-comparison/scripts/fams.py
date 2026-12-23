"""The same outputs in other models' tool-call formats: FAM=<parser> selects one."""
import json
import os

FAM = os.environ.get("FAM", "")
W = {"city": "Paris", "days": 2}
T = {"tz": "CET"}
P = {"input": "*** Begin Patch\n+ \"h\u00e9llo\" \\ tab\t\u4f60\u597d \U0001f600\n*** End Patch"}


def js(v):
    return json.dumps(v, ensure_ascii=False)


def one(name, args, i):
    s = lambda v: v if isinstance(v, str) else js(v)
    return {
        "hermes": lambda: '<tool_call>{"name": "%s", "arguments": %s}</tool_call>' % (name, js(args)),
        "glm47": lambda: "<tool_call>%s%s</tool_call>" % (name, "".join(f"<arg_key>{k}</arg_key><arg_value>{s(v)}</arg_value>" for k, v in args.items())),
        "glm": lambda: "<tool_call>%s\n%s</tool_call>" % (name, "".join(f"<arg_key>{k}</arg_key>\n<arg_value>{s(v)}</arg_value>\n" for k, v in args.items())),
        "kimi_k2": lambda: f"<|tool_call_begin|>functions.{name}:{i}<|tool_call_argument_begin|>{js(args)}<|tool_call_end|>",
        "deepseekv31": lambda: f"<｜tool▁call▁begin｜>{name}<｜tool▁sep｜>{js(args)}<｜tool▁call▁end｜>",
        "deepseekv32": lambda: '<｜DSML｜invoke name="%s">\n%s</｜DSML｜invoke>\n' % (name, "".join(f'<｜DSML｜parameter name="{k}" string="{"true" if isinstance(v, str) else "false"}">{s(v)}</｜DSML｜parameter>\n' for k, v in args.items())),
        "qwen3_coder": lambda: "<tool_call>\n<function=%s>\n%s</function>\n</tool_call>" % (name, "".join(f"<parameter={k}>\n{s(v)}\n</parameter>\n" for k, v in args.items())),
        "minimax-m2": lambda: '<invoke name="%s">\n%s</invoke>\n' % (name, "".join(f'<parameter name="{k}">{s(v)}</parameter>\n' for k, v in args.items())),
        "mistral": lambda: f"[TOOL_CALLS]{name}[ARGS]{js(args)}",
        "llama3": lambda: '<|python_tag|>{"name": "%s", "arguments": %s}' % (name, js(args)),
        "pythonic": lambda: "%s(%s)" % (name, ", ".join(f"{k}={v!r}" for k, v in args.items())),
        "lfm2": lambda: "<|tool_call_start|>[%s(%s)]<|tool_call_end|>" % (name, ", ".join(f"{k}={v!r}" for k, v in args.items())),
    }[FAM]()


WRAP = {"kimi_k2": ("<|tool_calls_section_begin|>", "<|tool_calls_section_end|>"), "deepseekv31": ("<｜tool▁calls▁begin｜>", "<｜tool▁calls▁end｜>"),
        "deepseekv32": ("<｜DSML｜function_calls>\n", "</｜DSML｜function_calls>"), "minimax-m2": ("<minimax:tool_call>\n", "</minimax:tool_call>"), "pythonic": ("[", "]")}
SEP = {"pythonic": ", ", "llama3": ";"}


def calls(*cs):
    a, b = WRAP.get(FAM, ("", ""))
    return a + SEP.get(FAM, "").join(one(n, v, i) for i, (n, v) in enumerate(cs)) + b


LEN = {"type": "length", "length": 50}
S = {}
if FAM:
    w, t, p = ("get_weather", W), ("get_time", T), ("apply_patch", P)
    shapes = {
        "call": (calls(w), None), "textcall": ("Let me check.\n" + calls(w), None), "calltext": (calls(w) + "\nThat is all.", None),
        "calltextcall": (calls(w) + "\nand then\n" + calls(t), None), "twocalls": (calls(w, t), None), "noargs": (calls(("get_time", {})), None),
        "custom": (calls(p), None), "customcall": ("Patching.\n" + calls(p, w), None), "unknown": (calls(("nope", W)), None),
        "thinkcall": ("<think>\nSee.\n</think>\n\n" + calls(w), None),
    }
    whole = calls(w)
    for frac in (4, 6, 8):
        shapes[f"cutcall{frac}"] = (whole[: len(whole) * frac // 10], LEN)
    whole = calls(p)
    for frac in (6, 8):
        shapes[f"cutcustom{frac}"] = (whole[: len(whole) * frac // 10], LEN)
    for name, (text, finish) in shapes.items():
        for n in (1, 5, 13, 31, 60, 1000):
            S[f"{name}-c{n}"] = dict(pieces=[text[i:i + n] for i in range(0, len(text), n)], **({"finish": finish} if finish else {}))
if __name__ == "__main__":
    json.dump(S, open(f"scripts-{FAM}.json", "w"))
