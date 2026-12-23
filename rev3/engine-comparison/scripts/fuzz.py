"""fuzz.py write|run <parser> <n> [engine router]: random outputs, cut at random places."""
import json, os, random, re, sys
MODE, FAM_, N = sys.argv[1], sys.argv[2], int(sys.argv[3])
os.environ["FAM"] = "hermes" if FAM_ == "qwen" else FAM_
import fams
import cases
rnd = random.Random(f"{FAM_}-7")
TEXTS = ["Let me check.", "\n", "  ", "\nand then\n", "That is all.\n", "Done", " 你好 \U0001f600 ", "a < b", "{x}", "\n\nOk: "]
ARGS = [("get_weather", {"city": "Paris", "days": 2}), ("get_weather", {"city": "São Paulo \"x\" \\ \n"}), ("get_time", {}), ("get_time", {"tz": "CET"}), ("apply_patch", fams.P), ("apply_patch", {"input": "a"}), ("apply_patch", {"input": ""}), ("get_weather", {"city": ""})]
def calls(*c):
    t = fams.calls(*c)
    return t.replace("<tool_call>{", "<tool_call>\n{").replace("}</tool_call>", "}\n</tool_call>") if FAM_ == "qwen" else t
def make(k):
    out, think = "", rnd.random() < 0.5
    if think:
        out += "<think>\n" + rnd.choice(["Hmm. ", "See <b>.", ""]) + rnd.choice(["\n", ""]) + "</think>" + rnd.choice(["\n\n", "", "\n"])
    for _ in range(rnd.randint(0, 3)):
        r = rnd.random()
        if r < 0.4: out += rnd.choice(TEXTS)
        elif r < 0.8: out += calls(rnd.choice(ARGS))
        else: out += calls(rnd.choice(ARGS), rnd.choice(ARGS))
    if rnd.random() < 0.4: out += rnd.choice(TEXTS)
    n = len(out)
    cuts = sorted(rnd.sample(range(1, n), min(n - 1, rnd.choice([0, 1, 1, 2, 3, 5, 9, 20])))) if n > 1 else []
    pieces = [out[a:b] for a, b in zip([0] + cuts, cuts + [n])] or [""]
    body = {"input": cases.u(f"fz-{k}"), "tools": cases.T}
    if not think: body["chat_template_kwargs"] = {"enable_thinking": False}
    if rnd.random() < 0.2: body["reasoning"] = {"summary": "auto"}
    if rnd.random() < 0.1: body["parallel_tool_calls"] = False
    return {"pieces": pieces}, body
made = [make(k) for k in range(N)]
path = f"scripts-{FAM_}.json"
if MODE == "write":
    d = json.load(open(path)) if os.path.exists(path) else {}
    d.update({f"fz-{k}": m[0] for k, m in enumerate(made)})
    json.dump(d, open(path, "w"))
    sys.exit()
engine, router = sys.argv[4:6]
sys.argv = ["compare.py", engine, router, "/dev/null", "^$"]
import contextlib, io
with contextlib.redirect_stdout(io.StringIO()):
    import compare
bad = {}
same = 0
for k, (script, body) in enumerate(made):
    for stream in (False, True):
        b = dict({"model": "tiny"}, **body, stream=stream)
        res = [compare.post(x, b) for x in (engine, router)]
        e, r = (compare.parse(x[1], x[2]) for x in res)
        d = [f"status {res[0][0]} | {res[1][0]}"] if res[0][0] != res[1][0] else compare.paths(e, r)
        d = [x for x in d if ".call_id:" not in x]
        if d:
            key = re.sub(r"\[\d+\]", "[]", d[0])[:110]
            bad.setdefault(key, []).append((k, stream, script["pieces"], d[:6]))
        else:
            same += 1
print(f"{FAM_}: {same}/{2 * N} the same")
for key, v in sorted(bad.items(), key=lambda x: -len(x[1])):
    print("  ", len(v), key)
    k, s, pieces, d = min(v, key=lambda x: len(x[2]))
    print("      e.g.", k, "stream" if s else "buffered", pieces)
    for x in d[:4]: print("         ", x[:300])
