"""Requests to compare. Each is (name, body); every one runs buffered and streamed."""
FN = {"type": "function", "name": "get_weather", "description": "Weather.", "parameters": {"type": "object", "properties": {"city": {"type": "string"}, "days": {"type": "integer"}}, "required": ["city"]}}
FN2 = {"type": "function", "name": "get_time", "parameters": {"type": "object", "properties": {"tz": {"type": "string"}}}}
STRICT = dict(FN, strict=True)
BARE = {"type": "function", "name": "get_time"}
CUSTOM = {"type": "custom", "name": "apply_patch", "description": "Apply a patch."}
LARK = {"type": "custom", "name": "apply_patch", "description": "Apply.", "format": {"type": "grammar", "syntax": "lark", "definition": "start: /a+/"}}
REGEX = {"type": "custom", "name": "apply_patch", "format": {"type": "grammar", "syntax": "regex", "definition": "a+"}}
TEXTFMT = {"type": "custom", "name": "apply_patch", "format": {"type": "text"}}
NS = {"type": "namespace", "name": "crm", "description": "CRM", "tools": [dict(FN, name="lookup")]}
T = [FN, FN2, CUSTOM]


def u(script, text="Hi."):
    return f"{text} SCRIPT={script};"


def msg(role, content, **kw):
    return dict({"role": role, "content": content}, **kw)


C = []


def add(name, input=None, **body):
    C.append((name, dict({"input": u("hello") if input is None else input}, **body)))


# outputs
for s in ["hello", "think", "thinkonly", "thinkstop", "empty", "space", "cached", "cachedall", "cut", "abort", "abort400", "abort503", "unicode", "raise", "stopstr", "call", "json"]:
    add(f"out-{s}", u(s))
for s in ["think", "thinkonly", "thinkcall"]:
    add(f"out-{s}-summary", u(s), reasoning={"summary": "auto"}, tools=T)
    add(f"out-{s}-encrypted", u(s), include=["reasoning.encrypted_content"], store=False, tools=T)
    add(f"out-{s}-both", u(s), include=["reasoning.encrypted_content"], reasoning={"effort": "high", "summary": "detailed"}, tools=T)
for s in ["hello", "think", "thinkonly", "thinkstop", "empty", "space", "cut", "abort", "call", "thinkcall", "textcall", "thinktextcall", "twocalls", "calltext", "calltextcall", "noargs", "unknown", "cutcall", "cutname", "abortcall", "custom", "customraw", "customone", "customtwo", "cutcustom", "customempty", "customother", "customextra", "customnum", "customobj", "raise"]:
    add(f"tools-{s}", u(s), tools=T)
for s in ["hello", "call", "textcall", "calltext", "custom"]:
    add(f"none-{s}", u(s), tools=T, tool_choice="none")
    add(f"required-{s}", u(s), tools=T, tool_choice="required")
    add(f"fn-{s}", u(s), tools=T, tool_choice={"type": "function", "name": "get_weather"})
    add(f"customchoice-{s}", u(s), tools=T, tool_choice={"type": "custom", "name": "apply_patch"})
    add(f"serial-{s}", u(s), tools=T, parallel_tool_calls=False)
# input forms
add("in-instructions", instructions="Be brief.")
add("in-instructions-empty", instructions="")
add("in-roles", [msg("system", "S."), msg("developer", "D."), msg("user", u("hello"))])
add("in-instr-system-dev", [msg("system", "S."), msg("developer", "D."), msg("user", u("hello"))], instructions="I.")
add("in-dev-parts", [msg("developer", [{"type": "input_text", "text": "D1"}, {"type": "input_text", "text": "D2"}]), msg("user", u("hello"))])
add("in-dev-late", [msg("user", "a"), msg("assistant", "b"), msg("developer", "D."), msg("user", u("hello"))], instructions="I.")
add("in-system-late", [msg("user", "a"), msg("assistant", "b"), msg("system", "S."), msg("user", u("hello"))])
add("in-dev-only", [msg("developer", u("hello"))])
add("in-typed", [msg("user", [{"type": "input_text", "text": "one"}, {"type": "input_text", "text": u("hello")}], type="message", id="msg_1", status="completed")])
add("in-assistant-parts", [msg("user", "q"), {"type": "message", "role": "assistant", "id": "msg_9", "status": "completed", "content": [{"type": "output_text", "text": "A", "annotations": []}, {"type": "output_text", "text": "B"}]}, msg("user", u("hello"))])
add("in-assistant-refusal", [msg("user", "q"), {"type": "message", "role": "assistant", "content": [{"type": "refusal", "refusal": "No."}]}, msg("user", u("hello"))])
add("in-assistant-two", [msg("user", "q"), msg("assistant", "A."), msg("assistant", "B."), msg("user", u("hello"))])
add("in-assistant-two-parts", [msg("user", "q"), msg("assistant", [{"type": "output_text", "text": "A."}]), msg("assistant", [{"type": "output_text", "text": "B."}]), msg("user", u("hello"))])
add("in-assistant-mixed", [msg("user", "q"), msg("assistant", "A."), msg("assistant", [{"type": "output_text", "text": "B."}]), msg("user", u("hello"))])
add("in-assistant-last", [msg("user", u("hello")), msg("assistant", "Sure,")])
add("in-users-two", [msg("user", "a"), msg("user", u("hello"))])
add("in-empty-list", [])
add("in-empty-string", "")
add("in-user-empty", [msg("user", "")])
add("in-null-content", [msg("user", None), msg("user", u("hello"))])
add("in-empty-parts", [msg("user", []), msg("user", u("hello"))])
add("in-phase", [msg("user", "q"), msg("assistant", "Look.", phase="commentary"), msg("assistant", "Done.", phase="final_answer"), msg("user", u("hello"))])
add("in-image", [msg("user", [{"type": "input_text", "text": u("hello")}, {"type": "input_image", "image_url": "data:image/png;base64,iVBORw0KGgo="}])])
add("in-file", [msg("user", [{"type": "input_text", "text": u("hello")}, {"type": "input_file", "filename": "a.txt", "file_data": "data:text/plain;base64,YQ=="}])])
add("in-part-unknown", [msg("user", [{"type": "input_thing", "text": u("hello")}])])
add("in-role-unknown", [msg("robot", u("hello"))])
add("in-item-unknown", [{"type": "mystery", "text": "x"}, msg("user", u("hello"))])
add("in-not-object", ["x", msg("user", u("hello"))])
CALL = {"type": "function_call", "id": "fc_1", "call_id": "call_1", "name": "get_weather", "arguments": '{"city": "Oslo"}', "status": "completed"}
OUT = {"type": "function_call_output", "call_id": "call_1", "output": "sunny"}
add("in-call", [msg("user", "q"), CALL, OUT, msg("user", u("hello"))], tools=T)
add("in-call-no-tools", [msg("user", "q"), CALL, OUT, msg("user", u("hello"))])
add("in-call-text", [msg("user", "q"), msg("assistant", "Looking."), CALL, OUT, msg("assistant", "It is sunny."), msg("user", u("hello"))], tools=T)
add("in-call-parallel", [msg("user", "q"), CALL, dict(CALL, call_id="call_2", name="get_time", arguments="{}"), OUT, dict(OUT, call_id="call_2", output="noon"), msg("user", u("hello"))], tools=T)
add("in-call-then-text", [msg("user", "q"), CALL, msg("assistant", "Text."), OUT, msg("user", u("hello"))], tools=T)
add("in-call-last", [msg("user", u("hello")), CALL, OUT], tools=T)
for i, a in enumerate(["", "{", "[1]", "null", "5", '"s"', '{"a": 1, "b": [1.50, 1e3], "c": "\\u00e9"}', None, {"city": "Oslo"}]):
    add(f"in-args-{i}", [msg("user", "q"), dict(CALL, arguments=a), OUT, msg("user", u("hello"))], tools=T)
for i, o in enumerate(["", None, [{"type": "input_text", "text": "a"}, {"type": "input_text", "text": "b"}], [], {"x": 1}, 5, [{"type": "input_image", "image_url": "data:image/png;base64,iVBORw0KGgo="}], ["a", "b"], [{"type": "output_text", "text": "z"}]]):
    add(f"in-output-{i}", [msg("user", "q"), CALL, dict(OUT, output=o), msg("user", u("hello"))], tools=T)
add("in-call-no-id", [msg("user", "q"), {k: v for k, v in CALL.items() if k != "call_id"}, msg("user", u("hello"))], tools=T)
add("in-output-no-id", [msg("user", "q"), CALL, {"type": "function_call_output", "output": "x"}, msg("user", u("hello"))], tools=T)
add("in-output-orphan", [msg("user", "q"), OUT, msg("user", u("hello"))], tools=T)
CC = {"type": "custom_tool_call", "id": "ctc_1", "call_id": "call_c", "name": "apply_patch", "input": 'a "q" \\ é\n', "status": "completed"}
CO = {"type": "custom_tool_call_output", "call_id": "call_c", "output": "done"}
add("in-custom", [msg("user", "q"), CC, CO, msg("user", u("hello"))], tools=T)
add("in-custom-list", [msg("user", "q"), CC, dict(CO, output=[{"type": "input_text", "text": "a"}, {"type": "input_text", "text": "b"}]), msg("user", u("hello"))], tools=T)
add("in-custom-null", [msg("user", "q"), dict(CC, input=None), CO, msg("user", u("hello"))], tools=T)
add("in-custom-and-call", [msg("user", "q"), msg("assistant", "Both."), CC, CALL, CO, OUT, msg("user", u("hello"))], tools=T)


def rs(**kw):
    return dict({"type": "reasoning", "id": "rs_1", "summary": []}, **kw)


add("in-rs-summary", [msg("user", "q"), rs(summary=[{"type": "summary_text", "text": "R1"}, {"type": "summary_text", "text": "R2"}]), msg("assistant", "A."), msg("user", u("hello"))])
add("in-rs-content", [msg("user", "q"), rs(content=[{"type": "reasoning_text", "text": "C1"}, {"type": "reasoning_text", "text": "C2"}]), msg("assistant", "A."), msg("user", u("hello"))])
add("in-rs-both", [msg("user", "q"), rs(summary=[{"type": "summary_text", "text": "R"}], content=[{"type": "reasoning_text", "text": "C"}]), msg("assistant", "A."), msg("user", u("hello"))])
add("in-rs-empty", [msg("user", "q"), rs(), msg("assistant", "A."), msg("user", u("hello"))])
add("in-rs-foreign", [msg("user", "q"), rs(encrypted_content="gAAAAABfoo"), msg("assistant", "A."), msg("user", u("hello"))])
add("in-rs-call", [msg("user", "q"), rs(content=[{"type": "reasoning_text", "text": "C"}]), CALL, OUT, msg("user", u("hello"))], tools=T)
add("in-rs-call-last", [msg("user", u("hello")), rs(content=[{"type": "reasoning_text", "text": "C"}]), CALL, OUT], tools=T)
add("in-rs-text-call", [msg("user", u("hello")), rs(content=[{"type": "reasoning_text", "text": "C"}]), msg("assistant", "T."), CALL, OUT], tools=T)
add("in-rs-two", [msg("user", u("hello")), rs(content=[{"type": "reasoning_text", "text": "C1"}]), CALL, OUT, rs(content=[{"type": "reasoning_text", "text": "C2"}]), dict(CALL, call_id="call_2"), dict(OUT, call_id="call_2")], tools=T)
add("in-rs-orphan", [msg("user", "q"), rs(content=[{"type": "reasoning_text", "text": "C"}]), msg("user", u("hello"))])
add("in-rs-after", [msg("user", "q"), msg("assistant", "A."), rs(content=[{"type": "reasoning_text", "text": "C"}]), msg("user", u("hello"))])
for t in ["web_search_call", "file_search_call", "computer_call", "code_interpreter_call", "image_generation_call", "local_shell_call", "mcp_call", "mcp_list_tools", "compaction", "item_reference", "shell_call", "apply_patch_call"]:
    add(f"in-item-{t}", [msg("user", "q"), {"type": t, "id": "x_1"}, msg("user", u("hello"))])
# options
for k, vs in {
    "temperature": [0, 0.3, 2, None, 3, -1, "0.5", "x"], "top_p": [0.5, 0, 1, None, 2], "top_k": [5, -1, 0, None, 1.5], "min_p": [0.1, None], "frequency_penalty": [0.5, None, 3], "presence_penalty": [0.5],
    "repetition_penalty": [1.1, None], "stop": ["END", ["a", "b"], [], None, "", 5], "max_output_tokens": [16, 1, 0, -1, None, "8", 1.5], "max_tool_calls": [1, None],
    "chat_template_kwargs": [{"enable_thinking": False}, {"enable_thinking": True}, {"x": 1}, None, {}], "truncation": ["auto", "disabled", None, "bad"], "store": [True, False, None, "no"],
    "metadata": [{"a": "b"}, None, {}, "x"], "user": ["me", None, 5], "service_tier": ["auto", "flex", "priority", None, "bad"], "parallel_tool_calls": [True, False, None, "off"],
    "top_logprobs": [0, 3, None], "session_id": ["s1", None], "extra_key": ["k"], "cache_salt": ["c", ["c"]], "priority": [3, None, "x"], "request_id": ["resp_mine", "plain"], "background": [False, None, True],
    "previous_response_id": [None, "resp_1", ""], "conversation": ["c", None, {"id": "c"}], "prompt": [{"id": "p"}, None], "prompt_cache_key": ["k"], "safety_identifier": ["k"], "prompt_cache_retention": ["24h"],
    "include": [[], None, ["reasoning.encrypted_content"], ["message.output_text.logprobs"], ["web_search_call.results"], ["bad"], ["file_search_call.results"]],
    "reasoning": [None, {}] + [{"effort": e} for e in ["none", "minimal", "low", "medium", "high", "xhigh", "max", None, "bad", 3]] + [{"summary": s} for s in ["auto", "concise", "detailed", None, "bad"]] + [{"generate_summary": "auto"}, "high"],
    "text": [None, {}, {"format": {"type": "text"}}, {"format": {"type": "json_object"}}, {"format": None}, {"verbosity": "low"}, {"format": {"type": "json_schema", "name": "n", "schema": {"type": "object"}}}, {"format": {"type": "json_schema", "name": "n", "schema": {"type": "object"}, "strict": True, "description": "d"}}, {"format": {"type": "json_schema", "schema": {"type": "object"}}}, {"format": {"type": "json_schema", "name": "n"}}, {"format": {"type": "bad"}}, "x"],
    "tools": [None, [], [FN], [STRICT], [BARE], [CUSTOM], [LARK], [REGEX], [TEXTFMT], [NS], [NS, FN], [FN, FN], [{"type": "function"}], [{"type": "custom"}], ["x"], "x", [{"type": "bogus"}]] + [[{"type": t}] for t in ["web_search", "web_search_preview", "file_search", "code_interpreter", "mcp", "image_generation", "local_shell", "shell", "apply_patch", "computer_use_preview", "tool_search"]],
    "tool_choice": ["auto", "none", "required", None, "bad", {"type": "function", "name": "get_weather"}, {"type": "web_search"}, {"type": "function"}],
    "model": ["tiny", None, "other", "tiny:adapter"], "stream_options": [{"include_obfuscation": True}], "foo": [1], "logprobs": [True], "n": [2], "seed": [1], "min_tokens": [4], "ignore_eos": [True], "skip_special_tokens": [False], "input_ids": [[1]], "rid": ["r"], "return_hidden_states": [True], "logit_bias": [{"5": 1}],
}.items():
    for i, v in enumerate(vs):
        add(f"opt-{k}-{i}", **{k: v})
for i, c in enumerate(["auto", "none", "required", None, {"type": "function", "name": "get_weather"}, {"type": "function", "name": "nope"}, {"type": "custom", "name": "apply_patch"}, {"type": "custom", "name": "nope"}, {"type": "function", "name": "apply_patch"}, {"type": "allowed_tools", "mode": "auto", "tools": [{"type": "function", "name": "get_weather"}]}, {"type": "allowed_tools", "mode": "required", "tools": [{"type": "function", "name": "get_weather"}, {"type": "custom", "name": "apply_patch"}]}, {"type": "allowed_tools", "mode": "auto", "tools": []}, {"type": "allowed_tools", "mode": "auto", "tools": [{"type": "function", "name": "nope"}]}, {"type": "web_search"}, {"type": "auto"}, {}]):
    add(f"choice-{i}", tools=T, tool_choice=c)
    add(f"choice-hosted-{i}", tools=[{"type": "web_search"}], tool_choice=c)
add("mix-hosted", tools=[FN, {"type": "web_search"}, NS, CUSTOM])
add("mix-strict-required", u("call"), tools=[STRICT, FN2], tool_choice="required")
add("mix-schema-tools", u("json"), tools=T, text={"format": {"type": "json_schema", "name": "n", "schema": {"type": "object"}}})
add("mix-effort-none-kwargs", reasoning={"effort": "none"}, chat_template_kwargs={"enable_thinking": True})
add("mix-effort-kwargs", reasoning={"effort": "high"}, chat_template_kwargs={"x": 1})
add("bad-missing-input", None)
C[-1][1].pop("input")
add("bad-input-number", 5)
add("bad-input-object", {"role": "user", "content": "x"})

# outputs again, cut at other places
import scripts
for s_ in list(scripts.S):
    if "-c" in s_ and not s_.startswith(("raise", "abort4", "abort5")):
        add(f"cut-{s_}", u(s_), tools=T)
        if s_.startswith(("think", "hello", "call", "textcall", "calltext")):
            add(f"cutplain-{s_}", u(s_))
            add(f"cutsummary-{s_}", u(s_), tools=T, reasoning={"summary": "auto"})
