"""Model outputs, by name. Pieces arrive one per engine step."""
import json

THINK = ["<think>\n", "Let me ", "see", ".\n", "</think>", "\n\n"]


def call(name, args, cut=6):
    text = '<tool_call>\n{"name": "%s", "arguments": %s}\n</tool_call>' % (name, args)
    return [text[i:i + cut] for i in range(0, len(text), cut)]


W = '{"city": "Paris", "days": 2}'
PATCH = json.dumps({"input": "*** Begin Patch\n+ \"héllo\" \\ tab\t\u4f60\u597d \U0001f600\n*** End Patch"}, ensure_ascii=True)
PATCH_RAW = json.dumps({"input": "*** Begin Patch\n+ \"héllo\" \\ tab\t\u4f60\u597d \U0001f600\n*** End Patch"}, ensure_ascii=False)
LEN = {"type": "length", "length": 50}
S = {
    "hello": dict(pieces=["Hel", "lo", " there", "."]),
    "think": dict(pieces=THINK + ["Hel", "lo", "."], reasoning_tokens=5, cached_tokens=64, cached_tokens_details={"device": 64, "host": 0}),
    "thinkonly": dict(pieces=["<think>\n", "Still ", "going"], finish=LEN, reasoning_tokens=3),
    "thinkstop": dict(pieces=["<think>\n", "Done ", "thinking", "\n</think>"]),
    "empty": dict(pieces=[""]),
    "space": dict(pieces=["<think>\n\n</think>\n\n", " ", "\n"]),
    "cached": dict(pieces=["ok"], prompt_tokens=20, cached_tokens=12, cached_tokens_details={"device": 8, "host": 4}),
    "cachedall": dict(pieces=["ok"], prompt_tokens=20, cached_tokens=15, cached_tokens_details={"device": 8, "host": 4, "storage": 3, "storage_backend": "file"}),
    "cut": dict(pieces=["This is ", "cut"], finish=LEN),
    "abort": dict(pieces=["Part", "ial"], finish={"type": "abort", "message": "Aborted"}),
    "abort400": dict(pieces=[""], finish={"type": "abort", "message": "prompt too long", "status_code": 400, "err_type": "BadRequestError"}),
    "abort503": dict(pieces=[""], finish={"type": "abort", "message": "queue full at 10.0.0.1", "status_code": 503, "err_type": "ServiceUnavailable"}),
    "call": dict(pieces=call("get_weather", W)),
    "thinkcall": dict(pieces=THINK + call("get_weather", W), reasoning_tokens=5),
    "textcall": dict(pieces=["Let me ", "check.\n"] + call("get_weather", W)),
    "thinktextcall": dict(pieces=THINK + ["Let me ", "check.\n"] + call("get_weather", W)),
    "twocalls": dict(pieces=call("get_weather", W) + ["\n"] + call("get_time", '{"tz": "CET"}')),
    "calltext": dict(pieces=call("get_weather", W) + ["\nThat ", "is all."]),
    "calltextcall": dict(pieces=call("get_weather", W) + ["\nand ", "then\n"] + call("get_time", '{"tz": "CET"}')),
    "noargs": dict(pieces=call("get_time", "{}")),
    "unknown": dict(pieces=call("no_such_tool", W)),
    "cutcall": dict(pieces=call("get_weather", W)[:9], finish=LEN),
    "cutname": dict(pieces=["<tool_call>\n", '{"name": "get_'], finish=LEN),
    "abortcall": dict(pieces=call("get_weather", W)[:9], finish={"type": "abort", "message": "Aborted"}),
    "custom": dict(pieces=call("apply_patch", PATCH)),
    "customraw": dict(pieces=call("apply_patch", PATCH_RAW, 5)),
    "customone": dict(pieces=call("apply_patch", PATCH, 1)),
    "customtwo": dict(pieces=THINK + ["Patching.\n"] + call("apply_patch", PATCH) + ["\n"] + call("get_weather", W)),
    "cutcustom": dict(pieces=call("apply_patch", PATCH)[:11], finish=LEN),
    "customempty": dict(pieces=call("apply_patch", '{"input": ""}')),
    "customother": dict(pieces=call("apply_patch", '{"patch": "x"}')),
    "customextra": dict(pieces=call("apply_patch", '{"note": "n", "input": "abc", "more": 1}')),
    "customnum": dict(pieces=call("apply_patch", '{"input": 5}')),
    "customobj": dict(pieces=call("apply_patch", '{"input": {"a": "b"}}')),
    "json": dict(pieces=['{"a"', ": 1}"]),
    "unicode": dict(pieces=["你", "好", " \U0001f600", "!"]),
    "raise": dict(pieces=["Par"], **{"raise": "worker exploded at 10.0.0.1"}),
    "stopstr": dict(pieces=["abc"], finish={"type": "stop", "matched": "END"}),
}
# One engine step can carry several tokens, so its text can cross any boundary.
CUTS = (2, 13, 29, 47, 1000)
for name in list(S):
    text = "".join(S[name]["pieces"])
    for n in CUTS:
        S[f"{name}-c{n}"] = dict(S[name], pieces=[text[i:i + n] for i in range(0, len(text), n)] or [""])
if __name__ == "__main__":
    json.dump(S, open("scripts.json", "w"))
