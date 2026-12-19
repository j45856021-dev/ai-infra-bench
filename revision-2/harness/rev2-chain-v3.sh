#!/bin/bash
# Revision-2 queue on the build VM (runs as azureuser, one step at a time so trials see an idle host).
#   1. (v3) wait for the GPT-6.1-sol x2 batch already running (pid 311969, started by chain v1)
#   3. Opus 5.5 x2 through Claude Code, served by Copilot through the local gateway (127.0.0.1:4747,
#      relayed on 172.17.0.1:4747, the only host the agent phase may reach); one run at a time, and a
#      blocked or errored first run holds the second until $REC/opus-continue exists
#   4. regrade of the four earlier submissions on this revision (labelled regraded, not counted)
#   5. verifier-output probe on Base (expect 0) and on the reference solution (expect 1)
set -u
TASK=trl-chunked-loss-precision
IMAGE_ID=sha256:22c619a4ab83a898e514f0059d2966901293773dfc4cee7b98ddb54bb2385932
IMAGE_TAG=aib/$TASK:local
REPO=/home/azureuser/aib
RG_REPO=/home/azureuser/aib-regrade
T=/home/azureuser/trialtools
REC=/home/azureuser/records/rev2
Q=$REC/queue.log
KEYF=/home/azureuser/.ai-infra-bench/claude.env
CLAUDE_TRIALS=/home/azureuser/records/$TASK/trials-claude/trials.jsonl
export CLAUDE_CODE_BINARY_SHA256=a2df1f41bb00250992926420d0063f89b127cb81abdd284dbefb80c50ff1d026
export COPILOT_AGENT_HOSTS="api.github.com api.enterprise.githubcopilot.com"
export CLAUDE_AGENT_HOSTS=172.17.0.1
mkdir -p "$REC"
log() { echo "$(date -u +%FT%TZ) $*" | tee -a "$Q"; }
idle_check() { log "docker containers before $1: $(docker ps -q | wc -l)"; }
quota() { python3 "$T/quota.py" "$1" >> "$REC/quota.log" 2>&1; }

log "chain v3 start (pid $$); waiting for the running GPT batch (pid 311969) to finish"
while kill -0 311969 2>/dev/null; do sleep 30; done
log "GPT-6.1-sol x2 end (batch pid 311969 exited)"
quota after-gpt
[ "$(docker image inspect --format '{{.Id}}' "$IMAGE_TAG")" = "$IMAGE_ID" ] || { log "image tag does not resolve to $IMAGE_ID; chain stops"; exit 1; }
[ "$(git -C "$REPO" rev-parse HEAD)" = f36fd3191f1da7dd2667b1d109bae9dcab0aa584 ] || { log "repo HEAD moved; chain stops"; exit 1; }

gateway_ok() { curl -sf -m 5 http://172.17.0.1:4747/health >/dev/null; }
has_key() { [ -f "$KEYF" ] && grep -q '^ANTHROPIC_API_KEY=' "$KEYF" && grep -qx 'ANTHROPIC_BASE_URL=http://172.17.0.1:4747' "$KEYF"; }
opus_one() {  # $1 = run number
  gateway_ok || { log "gateway not healthy before Opus run $1; holding Opus"; return 1; }
  idle_check "opus-$1"
  quota "before-opus-$1"
  log "Opus 5.5 run $1 start"
  bash "$T/claude-batch.sh" $TASK "$IMAGE_ID" "$REPO" 0.1 claude-opus-5-5:high >> "$Q" 2>&1
  log "Opus 5.5 run $1 end"
  quota "after-opus-$1"
  # An agent timeout is a normal outcome; a missing reward, another exception or a filter block is not.
  tail -1 "$CLAUDE_TRIALS" | python3 -c '
import json, sys
d = json.loads(sys.stdin.read())
hits = " ".join(d.get("infra_signal_hits") or {})
exc = d.get("exception")
bad = "content filter" in hits or "refusal" in hits or d.get("reward") is None or (exc and exc != "AgentTimeoutError")
sys.exit(1 if bad else 0)'
}
run_opus() {
  if opus_one 1; then
    opus_one 2
  else
    log "Opus run 1 errored or shows a block signal; waiting for $REC/opus-continue"
    until [ -f "$REC/opus-continue" ]; do sleep 60; done
    log "opus-continue found"; opus_one 2
  fi
}
opus_done=0
if has_key; then run_opus; opus_done=1; fi

idle_check regrade
log "regrade start"
mkdir -p "$REC/regrade"
git -C "$RG_REPO" rev-parse HEAD > "$REC/regrade/commit"
git -C "$RG_REPO" status --short > "$REC/regrade/local-changes.txt"
( cd "$RG_REPO" && AI_INFRA_SCRATCH=/home/azureuser/regrade-scratch AI_INFRA_MATRIX_JOBS=4 \
    python3 tools/local_task_validation.py --ci-parity --harbor-bin harbor $TASK "$IMAGE_TAG" \
    regrade-run1-gpt-3N2RMyh regrade-run2-gpt-bvx6K6w regrade-run5-opus-dwkfNLt regrade-run6-opus-xccUQkm \
    > "$REC/regrade/run.log" 2>&1 < /dev/null; echo "exit=$?" >> "$REC/regrade/run.log" )
python3 /var/tmp/junit-summary.py /home/azureuser/regrade-scratch/harbor-jobs/$TASK > "$REC/regrade/junit-summary.txt" 2>&1
log "regrade end ($(tail -1 "$REC/regrade/run.log"))"

idle_check probe
mkdir -p "$REC/probe"
( cd "$REPO" && bash tasks/$TASK/validation/tools/verifier_output_probe.sh tasks/$TASK "$IMAGE_TAG" \
    > "$REC/probe/base.log" 2>&1 < /dev/null; echo "exit=$?" >> "$REC/probe/base.log" )
log "probe base end ($(tail -1 "$REC/probe/base.log"))"
( cd "$REPO" && bash tasks/$TASK/validation/tools/verifier_output_probe.sh tasks/$TASK "$IMAGE_TAG" \
    tasks/$TASK/solution/oracle.patch 1 > "$REC/probe/oracle.log" 2>&1 < /dev/null; echo "exit=$?" >> "$REC/probe/oracle.log" )
log "probe oracle end ($(tail -1 "$REC/probe/oracle.log"))"

if [ "$opus_done" = 0 ]; then
  log "waiting for the Opus gateway env"
  until has_key; do sleep 60; done
  run_opus
fi
log "CHAIN DONE"
