#!/bin/bash
# Quick verifier probes for #130 (not a Harbor run).
# Usage: probe.sh <base|oracle|<case-name>> pytest <-k expr>   run selected tests as test.sh does
#        probe.sh <variant> calibrate                          print peak-memory growth of the chunking cases
#        probe.sh <variant> guards                             check what the float guards catch
set -euo pipefail
T=/home/azureuser/aib/tasks/trl-chunked-loss-precision
IMG=${IMG:-aib/trl-chunked-loss-precision:local}
V=$1; MODE=$2; K=${3:-}
AFTER=$(python3 -c "import json,sys; c=[c for c in json.load(open('$T/validation/ci-cases.json'))['cases'] if c['name']==sys.argv[1]]; print(c[0].get('apply_after','base') if c else '')" "$V")
docker run --rm --network none --cpus "${CPUS:-4}" --memory 16g -v "$T:/task:ro" -v /var/tmp/probe-extra:/extra:ro \
  -e V="$V" -e AFTER="$AFTER" -e MODE="$MODE" -e K="$K" --entrypoint /bin/bash "$IMG" -ec '
cp -r /task/tests /tests; chown -R root:root /tests; chmod -R go-rwx /tests
mkdir -p /logs/verifier
cd /workspace/trl
if [ "$V" = oracle ] || [ "$AFTER" = oracle ]; then git apply /task/solution/oracle.patch; fi
if [ "$V" != base ] && [ "$V" != oracle ]; then git apply "/task/validation/patches/$V.patch"; fi
echo "variant=$V after=${AFTER:-n/a} changed=$(git -c safe.directory=* diff --stat | tail -1)"
install -d -o root -g root -m 755 /opt/trl-verifier
install -o root -g root -m 644 /tests/trl_harness.py /opt/trl-verifier/
cd /
case "$MODE" in
  pytest)
    PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 /usr/local/bin/python -I -m pytest --noconftest -c /dev/null --rootdir=/tests \
      -p no:cacheprovider -q -rfE -k "$K" /tests/test_head_loss_precision.py 2>&1 | tail -40 ;;
  calibrate)
    /usr/local/bin/python -I /extra/calibrate.py ;;
  guards)
    runuser -u agent -- env PYTHONPATH=/workspace/trl /usr/local/bin/python -I /extra/guards.py ;;
esac
'
