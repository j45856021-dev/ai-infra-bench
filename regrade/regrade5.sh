#!/bin/bash
# Regrade every saved submission with the corrected verifier (truncated-call status accepts
# `completed` or `incomplete`), into regrade-final4. Low CPU shares so a concurrent trial keeps priority.
set -u
S=/home/azureuser/srr; R=/home/azureuser/ai-infra-bench; T=tasks/sglang-router-responses-api
J=/home/azureuser/ai-infra-scratch/harbor-jobs/rollouts
IMG=sha256:5f3fa899871a4e1e104c14af960879ec4cd43c25d60a336e9be4cbe217986044
O=$S/regrade-final4
mkdir -p $O
(cd $R/$T && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum) > $O/task-tree.sha256
sha256sum $R/$T/tests/* > $O/tests.sha256
art() { ls -d $J/*--$1/sglang-router-responses-api__*/artifacts/logs/artifacts 2>/dev/null | head -1; }
regrade() {  # <name> <job-suffix>
  local name=$1 a dir
  a=$(art $2); dir=$O/$name; rm -rf $dir; mkdir -p $dir/logs $dir/tests
  [ -n "$a" ] || { echo "$name: no artifacts" > $dir/summary.txt; return; }
  echo "$a" > $dir/source.txt
  cp -a $R/$T/tests/. $dir/tests/
  docker run --rm --network none --cpus 4 --cpu-shares 256 -v $a:/a:ro -v $dir/tests:/tests -v $dir/logs:/logs/verifier "$IMG" bash -c \
    'git config --global --add safe.directory /workspace/sglang && cd /workspace/sglang && git apply /a/solution.patch && tar -xzf /a/untracked-files.tar.gz && bash /tests/test.sh' > $dir/run.out 2>&1
  rm -rf $dir/tests
  echo "$name reward=$(cat $dir/logs/reward.txt 2>/dev/null) failed=$(grep -c '^FAILED' $dir/run.out) $(grep '^FAILED' $dir/run.out | sed 's/ (exit.*//; s/^FAILED //' | tr '\n' ' ')" > $dir/summary.txt
  cat $dir/summary.txt >> $O/progress.txt
}
date -u +%FT%TZ > $O/start
# The two Opus runs first: they are the only PR runs whose reward can change.
regrade run4-opus claude-opus-5-5--high--x0.3--20261202-051739 &
regrade run5-opus claude-opus-5-5--high--x0.3--20261202-101501 &
wait
regrade run1-gpt gpt-6.1-sol--high--x0.3--20261202-051739 &
regrade run2-gpt gpt-6.1-sol--high--x0.3--20261202-060700 &
wait
regrade run3-gpt gpt-6.1-sol--high--x0.3--20261202-063533 &
regrade prereview-run2-gpt gpt-6.1-sol--high--x0.3--20261202-020925 &
wait
regrade pilot-r2-gpt gpt-6.1-sol--high--x0.3--20261201-232524 &
regrade pilot-r2-opus claude-opus-5-5--high--x0.3--20261201-232022 &
wait
for n in run1-gpt run2-gpt run3-gpt run4-opus run5-opus prereview-run2-gpt pilot-r2-gpt pilot-r2-opus; do cat $O/$n/summary.txt; done > $O/regrade.txt
date -u +%FT%TZ > $O/end
echo REGRADE-FINAL4-DONE >> $O/regrade.txt
