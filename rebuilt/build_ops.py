#!/usr/bin/env python3
"""Turn a saved trial log into an ordered list of file-changing operations.

copilot-cli: apply_patch inputs (V4A) and the `cargo fmt` prefix of shell commands.
claude-code: Write, Edit, and shell commands that Claude Code saw change a file
(bashEditDiff), with the recorded originalFile/hunks kept as checkpoints.
"""
import glob
import json
import re
import sys

ROOT = "/workspace/sglang"


def copilot_ops(trial_dir):
    t = json.load(open(f"{trial_dir}/trajectory.json"))
    ops = []
    for s in t["steps"]:
        for c in s.get("tool_calls") or []:
            fn = c["function_name"]
            a = c.get("arguments") or {}
            if fn == "apply_patch":
                ops.append({"op": "v4a", "step": s["step_id"], "patch": a["value"]})
            elif fn == "bash":
                cmd = a["command"]
                if "cargo fmt" not in cmd:
                    continue
                parts = [p.strip() for p in cmd.split("&&")]
                prefix = []
                for p in parts:
                    if p.startswith("cd "):
                        prefix.append(p)
                        continue
                    if p.startswith("cargo fmt") and "--check" not in p:
                        prefix.append(p)
                        ops.append({"op": "sh", "step": s["step_id"], "cwd": ROOT,
                                    "cmd": " && ".join(prefix), "from": cmd[:200]})
                    break
            elif fn in ("view", "glob", "rg", "skill", "sql", "web_fetch"):
                continue
            else:
                raise SystemExit(f"unhandled copilot tool {fn} at step {s['step_id']}")
    return ops


def claude_ops(raw_jsonl):
    rows = [json.loads(line) for line in open(raw_jsonl)]
    uses = {}
    order = []
    for o in rows:
        if o.get("type") != "assistant":
            continue
        for b in (o.get("message") or {}).get("content") or []:
            if isinstance(b, dict) and b.get("type") == "tool_use":
                uses[b["id"]] = (b, o.get("cwd"))
                order.append(b["id"])
    results = {}
    for o in rows:
        if o.get("type") != "user":
            continue
        content = (o.get("message") or {}).get("content")
        if not isinstance(content, list):
            continue
        for b in content:
            if isinstance(b, dict) and b.get("type") == "tool_result":
                results[b["tool_use_id"]] = (b, o.get("toolUseResult"))
    ops = []
    for i, uid in enumerate(order):
        use, cwd = uses[uid]
        name, inp = use["name"], use.get("input") or {}
        res, tr = results.get(uid, (None, None))
        if name == "Write":
            if not isinstance(tr, dict):
                raise SystemExit(f"Write without result: {inp.get('file_path')}")
            ops.append({"op": "write", "idx": i, "path": inp["file_path"], "content": inp["content"],
                        "kind": tr.get("type"), "original": tr.get("originalFile")})
        elif name == "Edit":
            if not isinstance(tr, dict):
                raise SystemExit(f"Edit without result: {inp.get('file_path')}")
            ops.append({"op": "edit", "idx": i, "path": inp["file_path"], "old": inp["old_string"],
                        "new": inp["new_string"], "replace_all": bool(inp.get("replace_all")),
                        "original": tr.get("originalFile")})
        elif name == "Bash":
            if isinstance(tr, dict) and "bashEditDiff" in tr:
                d = tr["bashEditDiff"]
                ops.append({"op": "bash", "idx": i, "cwd": cwd, "cmd": inp["command"],
                            "files": d.get("files") or [], "changed": d.get("changedFiles") or [],
                            "more": d.get("moreFiles", 0)})
        elif name in ("Read", "Agent", "ScheduleWakeup", "Glob", "Grep", "TodoWrite", "BashOutput",
                      "TaskOutput", "KillShell", "SendMessage"):
            continue
        else:
            raise SystemExit(f"unhandled claude tool {name}")
    return ops


def main():
    trial, out = sys.argv[1], sys.argv[2]
    meta = json.load(open(f"{trial}/result.json"))
    agent = meta["agent_info"]["name"]
    name = meta["trial_name"]
    if agent.startswith("copilot"):
        ops = copilot_ops(trial)
    else:
        raw = glob.glob(f"raw/*/{name}/agent/sessions/projects/-workspace-sglang/*.jsonl")
        if len(raw) != 1:
            raise SystemExit(f"expected one raw session log for {name}, got {raw}")
        ops = claude_ops(raw[0])
    json.dump({"trial": name, "agent": agent, "ops": ops}, open(out, "w"))
    kinds = {}
    for o in ops:
        kinds[o["op"]] = kinds.get(o["op"], 0) + 1
    print(name, agent, kinds)


if __name__ == "__main__":
    main()
