#!/bin/bash
# Checks the agent-phase path for the Opus trials, with the same egress sidecar Harbor uses:
# a container whose only allowed egress target is 172.17.0.1 reaches the gateway and Claude Code
# gets an answer through it, while another host stays blocked. Never prints the gateway key.
set -u
SIDECAR=harbor-prebuilt:harbor-docker-egress-control-sidecar--b1e6760734a9e6f6
IMAGE=aib/trl-chunked-loss-precision:local
NET=aib-gwtest-$$; SC=aib-gwtest-sc-$$
E=$(mktemp /var/tmp/gwtest.XXXXXX); chmod 600 "$E"
{ printf 'ANTHROPIC_API_KEY='; tr -d '\r\n' < /home/azureuser/gw/.gateway-key; printf '\n'
  printf 'ANTHROPIC_BASE_URL=http://172.17.0.1:4747\nHOME=/tmp\nCLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1\nDISABLE_TELEMETRY=1\n'; } > "$E"
cleanup() { docker rm -f "$SC" >/dev/null 2>&1; docker network rm "$NET" >/dev/null 2>&1; shred -u "$E"; }
trap cleanup EXIT
docker network create "$NET" >/dev/null
docker run -d --name "$SC" --network "$NET" --cap-add NET_ADMIN --cap-add NET_RAW --init \
  -e EGRESS_CONTROL_INITIAL_NETWORK_MODE=allowlist -e EGRESS_CONTROL_INITIAL_ALLOWED_HOSTS=172.17.0.1 \
  --entrypoint /opt/egress-sidecar/entrypoint.sh "$SIDECAR" >/dev/null
for _ in $(seq 1 30); do docker exec "$SC" test -f /tmp/harbor-docker-egress-control-sidecar.ready 2>/dev/null && break; sleep 1; done
docker exec "$SC" network-policy show | head -3
probe='import sys, urllib.request
for url in sys.argv[1:]:
    try:
        r = urllib.request.urlopen(url, timeout=8); print(url, "->", r.status, r.read()[:40])
    except Exception as e:
        print(url, "->", type(e).__name__, str(e)[:80])'
docker run --rm --network "container:$SC" --entrypoint python3 "$IMAGE" -c "$probe" \
  http://172.17.0.1:4747/health https://api.anthropic.com/ https://pypi.org/simple/
echo "--- Claude Code through the gateway"
docker run --rm --network "container:$SC" --env-file "$E" -v /home/azureuser/.ai-infra-bench/claude:/usr/local/bin/claude:ro \
  --entrypoint /usr/local/bin/claude "$IMAGE" -p "Reply with the single word OK." --model claude-opus-5-5 --output-format json 2>&1 \
  | python3 -c 'import json, sys
t = sys.stdin.read()
try:
    d = json.loads(t); print({k: d.get(k) for k in ("is_error", "result", "num_turns", "duration_ms")})
except Exception:
    print(t[:400])'
echo "--- gateway log"
tail -2 /home/azureuser/gw/logs/gateway.log | python3 -c 'import json, sys
for l in sys.stdin:
    d = json.loads(l); print({k: d.get(k) for k in ("event", "route", "model", "copilotModel", "effort", "tier", "status", "stop", "cost", "error")})'
