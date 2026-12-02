#!/bin/bash
# Claude Code model trials for one task, run sequentially (as azureuser).
# Usage: claude-batch.sh <task> <image> <repo> <multiplier> <model:effort> [...]
# Records: /home/azureuser/records/<task>/trials-claude/{batch.log,trials.jsonl,run-*.log}
set -u
TASK=$1; IMAGE=$2; REPO=$3; MULT=$4; shift 4
R=/home/azureuser/records/$TASK/trials-claude
JOBS=/home/azureuser/ai-infra-scratch/harbor-jobs/rollouts
ENVF=${ROLLOUT_ENV:-/home/azureuser/.ai-infra-bench/claude.env}
mkdir -p "$R"
leak() {  # the exact credential value, or any well-formed Anthropic key or OAuth token, under the given paths
  ( set -a; . "$ENVF"; set +a
    s="${CLAUDE_CODE_OAUTH_TOKEN:-${ANTHROPIC_API_KEY:-}}"
    [ -n "$s" ] && grep -rqsF -f <(printf '%s\n' "$s") "$@" && exit 0
    grep -rqsE 'sk-ant-[A-Za-z0-9]{3,8}-[A-Za-z0-9_-]{40,}' "$@" && exit 0
    exit 1 )
}
for spec in "$@"; do
  IFS=: read -r model effort <<< "$spec"
  start=$(date -u +%FT%TZ); log="$R/run-$(date -u +%H%M%S)-$model.log"
  echo "$start START $spec" >> "$R/batch.log"
  ROLLOUT_ENV=$ENVF AI_INFRA_SCRATCH=/home/azureuser/ai-infra-scratch \
    bash "$REPO/tools/claude_rollout.sh" "$TASK" "$IMAGE" "$model" "$effort" "$MULT" > "$log" 2>&1
  rc=$?
  job=$(ls -dt "$JOBS/$TASK--claude-code-upload--$model--$effort--x$MULT--"*/ 2>/dev/null | head -1)
  python3 - "$job" "$model" "$effort" "$MULT" "$start" "$rc" "$IMAGE" "$REPO" >> "$R/trials.jsonl" <<'PY'
import json, os, sys, glob, re, subprocess
job, model, effort, mult, start, rc, image, repo = sys.argv[1:9]
out = {"model": model, "effort": effort, "agent_timeout_multiplier": float(mult), "started": start, "runner_rc": int(rc),
       "job": os.path.basename(job.rstrip("/")) if job else None, "task_image": image,
       "task_commit": subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()}
trials = [d for d in glob.glob(os.path.join(job or "/nonexistent", "*/")) if os.path.isfile(os.path.join(d, "result.json"))]
if trials:
    t = trials[0]; out["trial"] = os.path.basename(t.rstrip("/"))
    res = json.load(open(os.path.join(t, "result.json")))
    vr = (res.get("verifier_result") or {}).get("rewards") or {}
    out["reward"] = vr.get("reward"); out["verifier"] = vr
    ex = res.get("exception_info") or {}
    out["exception"] = ex.get("exception_type")
    for k in ("started_at", "finished_at"):
        out[k] = res.get(k)
    ai = res.get("agent_info") or {}
    out["agent_version"] = ai.get("version") if isinstance(ai, dict) else None
    ar = res.get("agent_result") or {}
    for k in ("n_input_tokens", "n_cache_tokens", "n_output_tokens", "cost_usd"):
        out[k] = ar.get(k) if isinstance(ar, dict) else None
    j = os.path.join(t, "verifier", "junit.xml")
    if os.path.isfile(j):
        x = open(j).read()
        m = re.search(r'tests="(\d+)"', x); f = re.search(r'failures="(\d+)"', x); e = re.search(r'errors="(\d+)"', x); s = re.search(r'skipped="(\d+)"', x)
        if m:
            total = int(m.group(1)); bad = sum(int(g.group(1)) for g in (f, e, s) if g)
            out["verifier_passed"] = total - bad; out["verifier_total"] = total
    # Infrastructure signals for attribution: auth, rate or usage limits, overload, refusals.
    pat = re.compile(r"rate_limit|usage limit|limit reached|\b429\b|overloaded|authentication_error|invalid (x-api-key|api key|bearer)|oauth token|stop_reason\W+refusal|content filter", re.I)
    hits = {}
    for p in glob.glob(os.path.join(t, "agent", "**", "*"), recursive=True):
        if os.path.isfile(p) and os.path.getsize(p) < 200_000_000:
            try:
                for mm in pat.finditer(open(p, errors="replace").read()):
                    k = mm.group(0).lower(); hits[k] = hits.get(k, 0) + 1
            except OSError:
                pass
    out["infra_signal_hits"] = hits
print(json.dumps(out))
PY
  echo "$(date -u +%FT%TZ) END $spec rc=$rc" | tee -a "$R/batch.log"
  if leak "$job" "$log"; then echo "TOKEN LEAK in $job; stopping" | tee -a "$R/batch.log"; break; fi
done
echo BATCHDONE >> "$R/batch.log"
