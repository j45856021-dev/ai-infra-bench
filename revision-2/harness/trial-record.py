#!/usr/bin/env python3
"""Rebuilds one run record from a Harbor trial directory, with the fields trial-batch.sh and claude-batch.sh
record, plus the failing tests. Usage: trial-record.py <trial-dir> [json-with-extra-fields]"""
import glob
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

t = sys.argv[1].rstrip("/")
out = {"job": os.path.basename(os.path.dirname(t)), "trial": os.path.basename(t)}
out.update(json.loads(sys.argv[2]) if len(sys.argv) > 2 else {})
res = json.load(open(os.path.join(t, "result.json")))
rewards = (res.get("verifier_result") or {}).get("rewards") or {}
out["reward"] = rewards.get("reward")
out["verifier"] = rewards
out["exception"] = (res.get("exception_info") or {}).get("exception_type")
for key in ("started_at", "finished_at"):
    out[key] = res.get(key)
info = res.get("agent_info") or {}
out["agent_name"] = info.get("name")
out["agent_version"] = info.get("version")
result = res.get("agent_result") or {}
for key in ("n_input_tokens", "n_cache_tokens", "n_output_tokens"):
    out[key] = result.get(key)
junit = os.path.join(t, "verifier", "junit.xml")
if os.path.isfile(junit):
    cases = list(ET.parse(junit).getroot().iter("testcase"))
    failed = [c.get("name") for c in cases if any(x.tag in ("failure", "error", "skipped") for x in c)]
    out["verifier_total"] = len(cases)
    out["verifier_passed"] = len(cases) - len(failed)
    out["failed_tests"] = failed
traj = os.path.join(t, "agent", "copilot-cli.jsonl")
if os.path.isfile(traj):
    for line in open(traj, errors="replace"):
        if line.startswith('{"type":"result"'):
            try:
                out["premium_requests"] = json.loads(line).get("usage", {}).get("premiumRequests")
            except ValueError:
                pass
# Infrastructure signals for attribution: auth, rate or usage limits, overload, refusals, content filters.
pattern = re.compile(r"rate_limit|usage limit|limit reached|\b429\b|overloaded|authentication_error|"
                     r"stop_reason\W+refusal|content filter|blocked by content filtering", re.I)
hits = {}
for path in glob.glob(os.path.join(t, "agent", "**", "*"), recursive=True):
    if os.path.isfile(path) and os.path.getsize(path) < 200_000_000:
        for match in pattern.finditer(open(path, errors="replace").read()):
            key = match.group(0).lower()
            hits[key] = hits.get(key, 0) + 1
out["infra_signal_hits"] = hits
print(json.dumps(out))
