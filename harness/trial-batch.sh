#!/bin/bash
# Model trials for one task, run sequentially under a premium-request budget (as azureuser).
# Usage: trial-batch.sh <task> <image> <repo> <cap> <multiplier> <model:effort:runcap> [...]
#   cap:    premium requests this batch may spend in total.
#   runcap: per-run ceiling. A run starts only when spent + runcap <= cap. A watchdog reads the live
#           session.usage_checkpoint total and stops the agent when it reaches runcap; such a run is
#           recorded as truncated and is not a valid trial.
set -u
TASK=$1; IMAGE=$2; REPO=$3; CAP=$4; MULT=$5; shift 5
R=/home/azureuser/records/$TASK/trials
JOBS=/home/azureuser/ai-infra-scratch/harbor-jobs/rollouts
ENVF=/home/azureuser/.ai-infra-bench/rollout.env
: "${COPILOT_AGENT_HOSTS:?set COPILOT_AGENT_HOSTS to api.github.com plus the plan API host}"
mkdir -p "$R"
SPENT=$(cat "$R/spent" 2>/dev/null || echo 0)
leak() {  # the exact token value, or any well-formed fine-grained PAT, under the given paths
  ( set -a; . "$ENVF"; set +a
    grep -rqsF -f <(printf '%s\n' "$COPILOT_GITHUB_TOKEN") "$@" && exit 0
    grep -rqsE 'github_pat_[A-Za-z0-9]{22}_[A-Za-z0-9]{59}' "$@" && exit 0
    exit 1 )
}
checkpoint() {  # last cumulative premium-request count in a (live) trajectory, -1 if none yet
  python3 - "$1" <<'PY'
import json, sys
last = None
try:
    for line in open(sys.argv[1], errors="replace"):
        if "usage_checkpoint" not in line and '"type":"result"' not in line:
            continue
        try:
            e = json.loads(line)
        except Exception:
            continue
        if e.get("type") == "result":
            v = (e.get("usage") or {}).get("premiumRequests")
        else:
            v = (e.get("data") or {}).get("totalPremiumRequests")
        if isinstance(v, (int, float)):
            last = v
except OSError:
    pass
print(-1 if last is None else last)
PY
}
for spec in "$@"; do
  IFS=: read -r model effort runcap <<< "$spec"
  if [ $((SPENT + runcap)) -gt "$CAP" ]; then
    echo "$(date -u +%FT%TZ) STOP budget: spent=$SPENT runcap=$runcap cap=$CAP before $spec" | tee -a "$R/batch.log"; break
  fi
  start=$(date -u +%FT%TZ); marker=$(mktemp); log="$R/run-$(date -u +%H%M%S)-$model.log"
  echo "$start START $spec spent=$SPENT" >> "$R/batch.log"
  ROLLOUT_ENV=$ENVF AI_INFRA_SCRATCH=/home/azureuser/ai-infra-scratch \
  COPILOT_AGENT_HOSTS="$COPILOT_AGENT_HOSTS" \
    bash "$REPO/tools/copilot_rollout.sh" "$TASK" "$IMAGE" "$model" "$effort" "$MULT" > "$log" 2>&1 &
  pid=$!; killed=0; peak=-1; checks=0
  while kill -0 "$pid" 2>/dev/null; do
    sleep 20
    traj=$(find "$JOBS" -path "*/$TASK--copilot-cli-upload--$model--$effort--x$MULT--*" -name copilot-cli.jsonl -newer "$marker" 2>/dev/null | head -n1)
    [ -n "$traj" ] || continue
    v=$(checkpoint "$traj"); checks=$((checks + 1))
    [ "$v" != -1 ] && peak=$v
    if [ "$killed" = 0 ] && python3 -c "import sys; sys.exit(0 if float(sys.argv[1]) >= float(sys.argv[2]) else 1)" "$v" "$runcap"; then
      echo "$(date -u +%FT%TZ) WATCHDOG $spec at $v >= $runcap: stopping the agent" | tee -a "$R/batch.log"
      sudo -n pkill -KILL -f 'copilot --prompt=' || pkill -KILL -f 'copilot --prompt='
      killed=1
    fi
    [ $((checks % 15)) = 0 ] && echo "$(date -u +%FT%TZ) live $spec premium=$v" >> "$R/batch.log"
  done
  wait "$pid"; rc=$?; rm -f "$marker"
  job=$(ls -dt "$JOBS/$TASK--copilot-cli-upload--$model--$effort--x$MULT--"*/ 2>/dev/null | head -1)
  python3 - "$job" "$model" "$effort" "$MULT" "$start" "$rc" "$IMAGE" "$REPO" "$killed" "$peak" "$runcap" >> "$R/trials.jsonl" <<'PY'
import json, os, sys, glob, re, subprocess
job, model, effort, mult, start, rc, image, repo, killed, peak, runcap = sys.argv[1:12]
out = {"model": model, "effort": effort, "agent_timeout_multiplier": float(mult), "started": start, "runner_rc": int(rc),
       "job": os.path.basename(job.rstrip("/")) if job else None, "task_image": image,
       "task_commit": subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip(),
       "watchdog_killed": killed == "1", "watchdog_peak": float(peak), "runcap": float(runcap)}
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
    out["agent_version"] = (ai.get("version") if isinstance(ai, dict) else None)
    j = os.path.join(t, "verifier", "junit.xml")
    if os.path.isfile(j):
        x = open(j).read()
        m = re.search(r'tests="(\d+)"', x); f = re.search(r'failures="(\d+)"', x); e = re.search(r'errors="(\d+)"', x); s = re.search(r'skipped="(\d+)"', x)
        if m:
            total = int(m.group(1)); bad = sum(int(g.group(1)) for g in (f, e, s) if g)
            out["verifier_passed"] = total - bad; out["verifier_total"] = total
    pr = None
    traj = os.path.join(t, "agent", "copilot-cli.jsonl")
    for line in (open(traj, errors="replace") if os.path.isfile(traj) else []):
        if line.startswith('{"type":"result"'):
            try: pr = json.loads(line).get("usage", {}).get("premiumRequests")
            except Exception: pass
    out["premium_requests"] = pr
print(json.dumps(out))
PY
  cost=$(tail -1 "$R/trials.jsonl" | python3 -c '
import json, math, sys
d = json.loads(sys.stdin.read()); v = d.get("premium_requests")
if not isinstance(v, (int, float)):
    v = d["watchdog_peak"] if d["watchdog_peak"] >= 0 else d["runcap"]
print(int(math.ceil(v)))')
  SPENT=$((SPENT + cost)); echo "$SPENT" > "$R/spent"
  echo "$(date -u +%FT%TZ) END $spec rc=$rc cost=$cost spent=$SPENT killed=$killed" | tee -a "$R/batch.log"
  if leak "$job" "$log"; then echo "TOKEN LEAK in $job; stopping" | tee -a "$R/batch.log"; break; fi
done
echo BATCHDONE >> "$R/batch.log"
