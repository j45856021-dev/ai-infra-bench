#!/usr/bin/env bash
# One real-agent rollout of a task through Harbor with Claude Code, reusing a locally built task
# image. Adapted from tools/local_agent_rollout.sh (its direct mode): the same task copy
# (Dockerfile = FROM <image>; validation, lock and manifest removed), preflight and Harbor flags.
# Differences: the agent is tools.harbor_agents.claude_upload:ClaudeCodeUpload (native CLI binary
# uploaded from the host, no install-time network), and the agent phase may reach only
# $CLAUDE_AGENT_HOSTS. The environment baseline and the verifier stay no-network.
#
# Usage: tools/claude_rollout.sh <task> <image> <model> <effort> [agent-timeout-multiplier]
#   e.g. tools/claude_rollout.sh trl-chunked-loss-precision sha256:<id> claude-opus-5-5 high 0.1
# Env:
#   ROLLOUT_ENV                KEY=VALUE file holding CLAUDE_CODE_OAUTH_TOKEN and CLAUDE_FORCE_OAUTH=1,
#                              or ANTHROPIC_API_KEY (sourced, never printed)
#   CLAUDE_CODE_BINARY         host linux-x64 claude binary (default ~/.ai-infra-bench/claude)
#   CLAUDE_CODE_BINARY_SHA256  its expected sha256
#   CLAUDE_AGENT_HOSTS         space-separated hosts the agent phase may reach (default api.anthropic.com)
set -euo pipefail
TASK=${1:?task}; IMAGE=${2:?image}; MODEL=${3:?model}; EFFORT=${4:?effort}; MULT=${5:-0.05}
ROLLOUT_ENV=${ROLLOUT_ENV:-$HOME/.ai-infra-bench/rollout.env}
SCRATCH=${AI_INFRA_SCRATCH:-$HOME/ai-infra-scratch}
HARBOR_VERSION=${HARBOR_VERSION:-0.22.0}
REPO=$(cd "$(dirname "$0")/.." && pwd)
HOSTS=${CLAUDE_AGENT_HOSTS:-api.anthropic.com}
if [ -f "$ROLLOUT_ENV" ]; then set -a; . "$ROLLOUT_ENV"; set +a; fi
[ -n "${CLAUDE_CODE_OAUTH_TOKEN:-}${ANTHROPIC_API_KEY:-}" ] || { echo "no Claude credential in $ROLLOUT_ENV" >&2; exit 2; }
unset GH_TOKEN GITHUB_TOKEN COPILOT_GITHUB_TOKEN
export CLAUDE_CODE_BINARY=${CLAUDE_CODE_BINARY:-$HOME/.ai-infra-bench/claude}
[ -x "$CLAUDE_CODE_BINARY" ] || { echo "missing $CLAUDE_CODE_BINARY" >&2; exit 2; }
: "${CLAUDE_CODE_BINARY_SHA256:?set CLAUDE_CODE_BINARY_SHA256}"
export CLAUDE_CODE_BINARY_SHA256
AUTH_MODE=api-key; [ "${CLAUDE_FORCE_OAUTH:-0}" != 0 ] && AUTH_MODE=subscription-oauth

bash "$REPO/tools/local_preflight.sh" "$IMAGE" || { rc=$?; [ "$rc" = 3 ] && exit 3; }

# BuildKit cannot use a bare image ID in FROM (it tries docker.io/library/sha256:...), so an ID
# gets a local tag; the tag must resolve to the same image.
IMAGE_ID=$(docker image inspect --format '{{.Id}}' "$IMAGE") || { echo "image $IMAGE not found" >&2; exit 2; }
FROM_REF=$IMAGE
case "$IMAGE" in
  sha256:*) FROM_REF="aib-rollout/$TASK:${IMAGE_ID:7:16}"; docker tag "$IMAGE_ID" "$FROM_REF" ;;
esac
[ "$(docker image inspect --format '{{.Id}}' "$FROM_REF")" = "$IMAGE_ID" ] || { echo "tag $FROM_REF does not resolve to $IMAGE_ID" >&2; exit 2; }
HOST_ARGS=()
for h in $HOSTS; do HOST_ARGS+=(--allow-agent-host "$h"); done

ROLL="$SCRATCH/rollout-task/$$/$TASK"
rm -rf "$ROLL"; mkdir -p "$(dirname "$ROLL")"
cp -R "$REPO/tasks/$TASK" "$ROLL"
printf 'FROM %s\n' "$FROM_REF" > "$ROLL/environment/Dockerfile"
rm -rf "$ROLL/validation" "$ROLL/environment/lock" "$ROLL/environment/baseline_check.py" "$ROLL/environment/image-manifest.json"

# An installed harbor at the pinned version (CI build hosts) or uvx, as in tools/local_agent_rollout.sh.
if command -v harbor >/dev/null 2>&1 && [ "$(harbor --version 2>/dev/null)" = "$HARBOR_VERSION" ]; then
  HARBOR=(harbor)
else
  HARBOR=(uvx --from "harbor==$HARBOR_VERSION" harbor)
fi
STAMP=$(date -u +%Y%m%d-%H%M%S)
JOBS="$SCRATCH/harbor-jobs/rollouts"
JOB="$TASK--claude-code-upload--$MODEL--$EFFORT--x$MULT--$STAMP"
mkdir -p "$JOBS"
echo "job: $JOBS/$JOB"
echo "task_image=$IMAGE_ID from_ref=$FROM_REF"
echo "agent=claude-code-upload cli=$("$CLAUDE_CODE_BINARY" --version 2>/dev/null | head -1) sha256=$CLAUDE_CODE_BINARY_SHA256 auth=$AUTH_MODE model=$MODEL effort=$EFFORT agent_timeout_multiplier=$MULT agent_hosts=[$HOSTS] harbor=$HARBOR_VERSION via ${HARBOR[0]}"

PYTHONPATH="$REPO${PYTHONPATH:+:$PYTHONPATH}" "${HARBOR[@]}" run \
  --path "$ROLL" --agent tools.harbor_agents.claude_upload:ClaudeCodeUpload --model "$MODEL" \
  --ak "reasoning_effort=$EFFORT" --env docker \
  --jobs-dir "$JOBS" --job-name "$JOB" --n-concurrent 1 \
  --cpus ignore --memory ignore \
  --agent-timeout-multiplier "$MULT" \
  --agent-setup-timeout-multiplier "${SETUP_MULT:-1.0}" \
  "${HOST_ARGS[@]}" \
  --yes 2>&1 | tee "$JOBS/$JOB.harbor.log" | grep -vE "ANTHROPIC_API_KEY|AUTH_TOKEN|OAUTH_TOKEN|sk-ant-" || true

RESULT="$JOBS/$JOB/result.json"
if [ -f "$RESULT" ]; then
  python3 - "$RESULT" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
print("stats:", json.dumps(d.get("stats", {}), indent=1)[:800])
PY
else
  echo "no result.json at $RESULT" >&2; exit 1
fi
# The credential must never reach the job directory.
SECRET="${CLAUDE_CODE_OAUTH_TOKEN:-${ANTHROPIC_API_KEY:-}}"
if grep -rqsF -f <(printf '%s\n' "$SECRET") "$JOBS/$JOB" "$JOBS/$JOB.harbor.log" \
   || grep -rqsE 'sk-ant-[A-Za-z0-9]{3,8}-[A-Za-z0-9_-]{40,}' "$JOBS/$JOB" "$JOBS/$JOB.harbor.log"; then
  echo "TOKEN LEAK: credential text found under $JOBS/$JOB; do not publish" >&2; exit 4
fi
