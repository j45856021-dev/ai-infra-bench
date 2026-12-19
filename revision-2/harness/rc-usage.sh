#!/bin/bash
# Usage: rc-usage.sh <patch-file|oracle>
IMG=sha256:22c619a4ab83a898e514f0059d2966901293773dfc4cee7b98ddb54bb2385932
T=/home/azureuser/aib/tasks/trl-chunked-loss-precision
c=$(docker run -d --network none "$IMG" sleep infinity)
docker cp "$T/tests" "$c:/tests"
docker cp /home/azureuser/trialtools/rc_usage.py "$c:/tmp/rc_usage.py"
if [ "$1" = oracle ]; then docker cp "$T/solution/oracle.patch" "$c:/tmp/c.patch"; else docker cp "$1" "$c:/tmp/c.patch"; fi
docker exec "$c" bash -c 'chmod -R a+rX /tests /tmp/rc_usage.py /tmp/c.patch'
docker exec --user agent "$c" bash -c 'cd /workspace/trl && git apply /tmp/c.patch && PYTHONPATH=/workspace/trl timeout 900 python /tmp/rc_usage.py'
docker rm -f "$c" >/dev/null
