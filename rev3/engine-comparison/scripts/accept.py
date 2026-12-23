"""accept.py <engine url> <seen.jsonl> [<url> <seen.jsonl>...]: the hidden tests' "accepted" and "ignored" requests on real servers."""
import json, sys
import compare_lib as c
REQS = [
    {"input": "x", "n": 2, "seed": 1, "logit_bias": {"5": 1}, "min_tokens": 4},
    {"input": ""}, {"input": [{"role": "user", "content": ""}]}, {"top_logprobs": 0},
    {"background": False, "store": True, "previous_response_id": None, "conversation": None},
    {"include": ["web_search_call.results", "file_search_call.results"]},
    {"truncation": "auto", "service_tier": "flex", "max_tool_calls": 1, "metadata": {"a": "b"}},
    {"tools": [{"type": "web_search"}], "tool_choice": "auto"},
]
for r in REQS:
    print(json.dumps(r))
    for base, seen in c.TARGETS:
        st, ct, body, got = c.run(base, seen, dict({"model": "tiny", "input": "x"}, **r))
        sp = got[0].get("sampling_params") if got else None
        print("   ", base, st, "model got", len(got), {k: v for k, v in (sp or {}).items() if k in ("n", "sampling_seed", "logit_bias", "min_new_tokens", "temperature")}, "" if st == 200 else json.dumps(body)[:200])
