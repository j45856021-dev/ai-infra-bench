"""malformed.py <engine url> <router url>: values of the wrong type or form in every field; compares the status, and the echo of accepted ones."""
import json, sys, urllib.error, urllib.request
FN = {"type": "function", "name": "f", "parameters": {"type": "object"}}
BAD = [None, True, 5, 0, 1.5, 8.0, "", "x", " 8 ", "8.0", "1e-1", [], ["x"], [1], {}, {"a": 1}, {"type": "x"}]
FIELDS = ["model", "instructions", "stream", "store", "background", "include", "max_output_tokens", "max_tool_calls", "metadata", "parallel_tool_calls",
          "previous_response_id", "reasoning", "service_tier", "temperature", "text", "tool_choice", "tools", "top_logprobs", "top_p", "truncation", "user",
          "chat_template_kwargs", "request_id", "session_id", "priority", "extra_key", "cache_salt", "frequency_penalty", "presence_penalty", "stop", "top_k",
          "min_p", "repetition_penalty", "input"]
CASES = [(f, v, {f: v}) for f in FIELDS for v in BAD]
for k in ["name", "description", "parameters", "strict", "defer_loading", "format"]:
    CASES += [("tools." + k, v, {"tools": [dict(FN, **{k: v})]}) for v in BAD]
for k in ["name", "description", "format"]:
    CASES += [("custom." + k, v, {"tools": [dict({"type": "custom", "name": "c"}, **{k: v})]}) for v in BAD]
for k in ["effort", "summary", "generate_summary", "foo"]:
    CASES += [("reasoning." + k, v, {"reasoning": {k: v}}) for v in BAD]
for k in ["format", "verbosity", "foo"]:
    CASES += [("text." + k, v, {"text": {k: v}}) for v in BAD]
for k in ["name", "schema", "strict", "description", "foo"]:
    CASES += [("json_schema." + k, v, {"text": {"format": dict({"type": "json_schema", "name": "n", "schema": {"type": "object"}}, **{k: v})}}) for v in BAD]
MSG = {"type": "message", "role": "user", "content": "x"}
for k in ["type", "role", "content", "id", "status", "phase", "name"]:
    CASES += [("message." + k, v, {"input": [dict(MSG, **{k: v})]}) for v in BAD]
for t in ["input_text", "input_image", "output_text"]:
    for k in ["text", "image_url", "detail", "annotations"]:
        CASES += [(f"part.{t}.{k}", v, {"input": [dict(MSG, content=[dict({"type": t, "text": "x"}, **{k: v})])]}) for v in BAD]
CALL = {"type": "function_call", "call_id": "c1", "name": "f", "arguments": "{}"}
OUT = {"type": "function_call_output", "call_id": "c1", "output": "o"}
for k in ["call_id", "name", "arguments", "id", "status"]:
    CASES += [("call." + k, v, {"input": [MSG, dict(CALL, **{k: v}), OUT]}) for v in BAD]
for k in ["call_id", "output", "id"]:
    CASES += [("output." + k, v, {"input": [MSG, CALL, dict(OUT, **{k: v})]}) for v in BAD]
for k in ["summary", "content", "encrypted_content", "id", "status"]:
    CASES += [("rs." + k, v, {"input": [MSG, dict({"type": "reasoning", "id": "rs_1", "summary": []}, **{k: v}), MSG]}) for v in BAD]
def post(base, body):
    q = urllib.request.Request(base + "/v1/responses", json.dumps(body).encode(), {"content-type": "application/json"})
    try: r = urllib.request.urlopen(q, timeout=20)
    except urllib.error.HTTPError as e: r = e
    t = r.read().decode("utf-8", "replace")
    try: t = json.loads(t)
    except ValueError: pass
    return r.status, t
SKIP = ("id", "created_at", "output", "usage")
if __name__ == "__main__":
    n = same = 0; out = {}
    for name, value, more in CASES:
        body = dict({"model": "tiny", "input": "x"}, **more)
        (es, e), (rs, r) = post(sys.argv[1], body), post(sys.argv[2], body); n += 1
        if es != rs:
            out.setdefault(f"{es}|{rs} {name}", []).append(json.dumps(value) + (" :: " + json.dumps(r if rs >= 400 else e)[:150] if "-v" in sys.argv else ""))
        elif es == 200 and isinstance(e, dict) and isinstance(r, dict) and {k: v for k, v in e.items() if k not in SKIP} != {k: v for k, v in r.items() if k not in SKIP}:
            d = [f"{k}: {json.dumps(e.get(k))[:60]} | {json.dumps(r.get(k))[:60]}" for k in e if k not in SKIP and e.get(k) != r.get(k)]
            out.setdefault(f"echo {name}", []).append(json.dumps(value) + " -> " + "; ".join(d))
        else: same += 1
    for k, v in out.items(): print(k, "::", "  ".join(v))
    print(f"{same}/{n} the same")
