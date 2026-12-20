#!/bin/bash
# Regrade the five counted submissions with the verifier of the validated commit a670f72 (71 tests).
# The submissions are the rebuilds from the trial logs (see ../../rebuilt/).
set -u
W=/home/azureuser/regrade8
A=/home/azureuser/replay/out
IMG=aib/sglang-router-responses-api:local
docker image inspect --format '{{.Id}}' $IMG > $W/image-id.txt
(cd $W/task && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum) > $W/task-tree.sha256
(cd $W/task/tests && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum) > $W/tests.sha256
grade() {  # <name> <trial>
  local name=$1 t=$2 dir=$W/$1
  rm -rf $dir; mkdir -p $dir/logs $dir/tests
  echo "rebuilt from trial $t" > $dir/source.txt
  sha256sum $A/$t/solution.patch $A/$t/untracked-files.tar.gz | sed "s#$A/##" >> $dir/source.txt
  cp -a $W/task/tests/. $dir/tests/
  docker run --rm --network none --cpus 4 -v $A/$t:/a:ro -v $dir/tests:/tests -v $dir/logs:/logs/verifier "$IMG" bash -c \
    'git config --global --add safe.directory /workspace/sglang && cd /workspace/sglang && git apply /a/solution.patch && tar -xzf /a/untracked-files.tar.gz && bash /tests/test.sh' > $dir/run.out 2>&1
  # The verifier leaves the uploaded tests root-only; remove them from inside the image.
  docker run --rm -v $dir:/d --entrypoint rm "$IMG" -rf /d/tests
  echo "$name reward=$(cat $dir/logs/reward.txt 2>/dev/null) failed=$(grep -c '^FAILED' $dir/run.out) $(grep '^FAILED' $dir/run.out | sed 's/ (exit.*//; s/^FAILED //' | tr '\n' ' ')" > $dir/summary.txt
}
date -u +%FT%TZ > $W/start
grade run1-gpt 4izRGJa &
grade run2-gpt LZpMbkC &
grade run3-gpt NrZQd9K &
grade run4-opus dojdMun &
grade run5-opus vPjbYo8 &
wait
for n in run1-gpt run2-gpt run3-gpt run4-opus run5-opus; do cat $W/$n/summary.txt; done > $W/regrade.txt
date -u +%FT%TZ > $W/end
echo REGRADE8-DONE >> $W/regrade.txt
