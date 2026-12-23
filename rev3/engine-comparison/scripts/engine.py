"""The checkout's real HTTP server, tokenizer manager, templates and parsers on CPU. Only the
scheduler is replaced: each tokenized request is logged, and its output is played from the script
that the prompt names with `SCRIPT=<name>;`.

engine.py <port> <seen.jsonl> <scripts.json> [server args...]"""
import stubs  # noqa: F401
import asyncio
import dataclasses
import json
import re
import sys
import time

import uvicorn

import sglang.srt.entrypoints.http_server as hs
from sglang.srt.entrypoints.engine import init_tokenizer_manager
from sglang.srt.managers.tokenizer_manager import ServerStatus, TokenizerManager
from sglang.srt.runtime_context import publish
from sglang.srt.server_args import PortArgs, prepare_server_args

port, seen_path, scripts_path = int(sys.argv[1]), sys.argv[2], sys.argv[3]
SEEN = open(seen_path, "a", buffering=1)


def plain(v, depth=0):
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    if depth > 5:
        return "..."
    if isinstance(v, dict):
        return {str(k): plain(x, depth + 1) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [plain(x, depth + 1) for x in v]
    if isinstance(v, (set, frozenset)):
        return sorted(plain(x, depth + 1) for x in v)
    names = getattr(v, "__struct_fields__", None) or list(getattr(v, "__dict__", {}))
    return {n: plain(getattr(v, n, None), depth + 1) for n in names} if names else repr(v)


SKIP = {"time_stats", "mm_inputs", "http_worker_ipc", "received_time", "input_text"}


class ScriptedTokenizerManager(TokenizerManager):
    def auto_create_handle_loop(self):
        pass

    async def _send_one_request(self, tok):
        prompt = self.tokenizer.decode(list(tok.input_ids))
        names = getattr(tok, "__struct_fields__", None) or [f.name for f in dataclasses.fields(tok)]
        rec = {n: plain(getattr(tok, n)) for n in names if n not in SKIP}
        rec["input_ids"] = list(tok.input_ids)
        rec["prompt"] = prompt
        if not str(tok.rid).startswith("HEALTH"):
            SEEN.write(json.dumps(rec) + "\n")
        names = re.findall(r"SCRIPT=([\w-]+);", prompt)
        self.rid_to_state[tok.rid].script = names[-1] if names else "hello"

    def _wait_one_response(self, obj, request=None):
        return self._play(obj, len(self.rid_to_state[obj.rid].obj.input_ids or []))

    async def _play(self, obj, n_prompt):
        state = self.rid_to_state.pop(obj.rid)
        self.last_receive_tstamp = time.time() + 1
        script = json.load(open(scripts_path))[state.script]
        n_prompt = script.get("prompt_tokens", 100)
        pieces = script["pieces"]
        text = ""
        for i, piece in enumerate(pieces):
            text += piece
            last = i == len(pieces) - 1
            if not last and not obj.stream:
                continue
            ids = self.tokenizer.encode(text, add_special_tokens=False)
            finish = script.get("finish", {"type": "stop", "matched": self.tokenizer.eos_token_id}) if last else None
            yield {
                "text": text,
                "output_ids": ids,
                "meta_info": {
                    "id": obj.rid,
                    "finish_reason": finish,
                    "prompt_tokens": n_prompt,
                    "weight_version": "default",
                    "num_retractions": 0,
                    "reasoning_tokens": script.get("reasoning_tokens", 0),
                    "completion_tokens": len(ids),
                    "cached_tokens": script.get("cached_tokens", 0),
                    "cached_tokens_details": script.get("cached_tokens_details", {"device": script.get("cached_tokens", 0), "host": 0}),
                    "e2e_latency": 0.1,
                    "response_sent_to_client_ts": 1.0,
                },
            }
            await asyncio.sleep(script.get("gap", 0))
        if script.get("raise"):
            raise ValueError(script["raise"])

    async def get_internal_state(self):
        return [{"avg_spec_accept_length": None}]


args = prepare_server_args(sys.argv[4:])
publish(args, role="tokenizer")
tm, templates = init_tokenizer_manager(args, PortArgs.init_new(args), ScriptedTokenizerManager)
tm.server_status = ServerStatus.Up
tm.max_req_input_len = None
hs.set_global_state(hs._GlobalState(tokenizer_manager=tm, template_manager=templates, scheduler_info={"max_req_input_len": None}))
hs.app.is_single_tokenizer_mode = True
hs.app.server_args = args
hs._wait_and_warmup = lambda **kw: None
hs.app.warmup_thread_kwargs = {}
uvicorn.run(hs.app, host="127.0.0.1", port=port, log_level="warning", timeout_keep_alive=60)
