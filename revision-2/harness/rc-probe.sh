#!/bin/bash
# Runs rc_probe.py on Base plus a candidate patch in an offline task container (as azureuser).
# Usage: rc-probe.sh <label> <patch-file|oracle>; output: /home/azureuser/records/rev2/diagnostics/rcprobe-<label>.json
set -u
IMG=sha256:22c619a4ab83a898e514f0059d2966901293773dfc4cee7b98ddb54bb2385932
T=/home/azureuser/aib/tasks/trl-chunked-loss-precision
L=$1; P=$2; D=/home/azureuser/records/rev2/diagnostics; mkdir -p "$D"; OUT=$D/rcprobe-$L.json
c=$(docker run -d --network none "$IMG" sleep infinity)
docker cp "$T/tests" "$c:/tests"
docker cp /home/azureuser/trialtools/rc_probe.py "$c:/tmp/rc_probe.py"
if [ "$P" = oracle ]; then docker cp "$T/solution/oracle.patch" "$c:/tmp/c.patch"; else docker cp "$P" "$c:/tmp/c.patch"; fi
docker exec "$c" bash -c 'chmod -R a+rX /tests /tmp/rc_probe.py /tmp/c.patch'
docker exec --user agent "$c" bash -c 'cd /workspace/trl && git apply /tmp/c.patch && PYTHONPATH=/workspace/trl timeout 900 python /tmp/rc_probe.py' > "$OUT" 2>&1
echo "rc=$? $(head -c 300 "$OUT")"
docker rm -f "$c" >/dev/null
