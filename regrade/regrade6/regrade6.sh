#!/bin/bash
# Regrade the five counted submissions with the new out-of-process verifier. The submissions are
# rebuilt from the trial logs (see replay.py); the previous verifier runs on the same rebuilds as a
# check that they behave like the originals did in regrade5 (all five reward 1).
set -u
W=/home/azureuser/regrade6
A=/home/azureuser/replay/out
IMG=aib/sglang-router-responses-api:local
docker image inspect --format '{{.Id}}' $IMG > $W/image-id.txt
(cd $W/task && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum) > $W/task-tree.sha256
(cd $W/task/tests && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum) > $W/new-tests.sha256
(cd $W/oldtests && sha256sum *) > $W/old-tests.sha256
grade() {  # <new|old> <name> <trial>
  local v=$1 name=$2 t=$3 tests dir
  if [ "$v" = new ]; then tests=$W/task/tests; else tests=$W/oldtests; fi
  dir=$W/$v/$name; rm -rf $dir; mkdir -p $dir/logs $dir/tests
  echo "rebuilt from trial $t" > $dir/source.txt
  sha256sum $A/$t/solution.patch $A/$t/untracked-files.tar.gz | sed "s#$A/##" >> $dir/source.txt
  cp -a $tests/. $dir/tests/
  docker run --rm --network none --cpus 4 -v $A/$t:/a:ro -v $dir/tests:/tests -v $dir/logs:/logs/verifier "$IMG" bash -c \
    'git config --global --add safe.directory /workspace/sglang && cd /workspace/sglang && git apply /a/solution.patch && tar -xzf /a/untracked-files.tar.gz && bash /tests/test.sh' > $dir/run.out 2>&1
  rm -rf $dir/tests
  echo "$v $name reward=$(cat $dir/logs/reward.txt 2>/dev/null) failed=$(grep -c '^FAILED' $dir/run.out) $(grep '^FAILED' $dir/run.out | sed 's/ (exit.*//; s/^FAILED //' | tr '\n' ' ')" > $dir/summary.txt
  cat $dir/summary.txt >> $W/progress.txt
}
date -u +%FT%TZ > $W/start
for v in new old; do
  grade $v run1-gpt 4izRGJa &
  grade $v run2-gpt LZpMbkC &
  grade $v run3-gpt NrZQd9K &
  grade $v run4-opus dojdMun &
  grade $v run5-opus vPjbYo8 &
  wait
done
for v in new old; do for n in run1-gpt run2-gpt run3-gpt run4-opus run5-opus; do cat $W/$v/$n/summary.txt; done; done > $W/regrade.txt
date -u +%FT%TZ > $W/end
echo REGRADE6-DONE >> $W/regrade.txt
