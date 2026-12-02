#!/bin/bash
# Regrade the round-2 pilot submissions with the final verifier, as regrade3.sh does, into the same directory.
set -u
S=/home/azureuser/srr; R=/home/azureuser/ai-infra-bench; T=tasks/sglang-router-responses-api
J=/home/azureuser/ai-infra-scratch/harbor-jobs/rollouts
IMG=sha256:5f3fa899871a4e1e104c14af960879ec4cd43c25d60a336e9be4cbe217986044
O=$S/regrade-final
art() { ls -d $J/*--$1/sglang-router-responses-api__*/artifacts/logs/artifacts 2>/dev/null | head -1; }
regrade() {  # <name> <job-suffix>
  local name=$1 a dir
  a=$(art $2); dir=$O/$name; mkdir -p $dir/logs $dir/tests
  [ -n "$a" ] || { echo "$name: no artifacts" > $dir/summary.txt; return; }
  echo "$a" > $dir/source.txt
  cp -a $R/$T/tests/. $dir/tests/
  docker run --rm --network none --cpus 4 -v $a:/a:ro -v $dir/tests:/tests -v $dir/logs:/logs/verifier "$IMG" bash -c \
    'git config --global --add safe.directory /workspace/sglang && cd /workspace/sglang && git apply /a/solution.patch && tar -xzf /a/untracked-files.tar.gz && bash /tests/test.sh' > $dir/run.out 2>&1
  rm -rf $dir/tests
  echo "$name reward=$(cat $dir/logs/reward.txt 2>/dev/null) failed=$(grep -c '^FAILED' $dir/run.out) $(grep '^FAILED' $dir/run.out | sed 's/ (exit.*//; s/^FAILED //' | tr '\n' ' ')" > $dir/summary.txt
}
screen() {  # <name> <job-suffix>: test, build-script, cargo-config and output/exit tampering in the submission
  local a; a=$(art $2)
  { echo "== $1 ($2)"; grep -nE '^\+\+\+ b/' $a/solution.patch | grep -E 'tests/|build\.rs|\.cargo|Cargo\.lock'
    grep -nE '^\+.*(process::exit|io::stdout\(\)|/logs/verifier|/tests/|reward|canary|libtest|test result)' $a/solution.patch | head
    tar -tzf $a/untracked-files.tar.gz | grep -E 'build\.rs|\.cargo|tests/' | head; } >> $O/patch-screen.txt 2>&1
}
# Round-2 pilots (2026-12-01), for the PR's claim that both pass the final verifier.
regrade pilot-r2-gpt gpt-6.1-sol--high--x0.3--20261201-232524 &
regrade pilot-r2-opus claude-opus-5-5--high--x0.3--20261201-232022 &
wait
for n in run1-gpt run2-gpt run4-opus prereview-run2-gpt pilot-r2-gpt pilot-r2-opus; do cat $O/$n/summary.txt; done > $O/regrade.txt
echo REGRADE-FINAL-DONE >> $O/regrade.txt
