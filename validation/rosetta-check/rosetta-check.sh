#!/bin/bash
# Reproduce on native Linux the process shapes that Docker Desktop's Rosetta shows (#151): PID 1 and
# the startup keepalive both list /run/rosetta/rosetta first. Check which agent processes each
# cleanup kills: test.sh's first cleanup before (74c8649) and after (a670f72) the change, and the
# template's terminate_agent_processes. 12 s after start, PID 1 also leaves a wrapped look-alike,
# re-parented to PID 1, which no cleanup may spare. When the keepalive dies, PID 1 exits and the
# container stops, as with Harbor's `sh -c "sleep infinity"`.
set -u
IMG=aib/sglang-router-responses-api:local
W=/home/azureuser/rosetta-check
OLD=/home/azureuser/aib/tasks/sglang-router-responses-api/tests/test.sh
NEW=/home/azureuser/rev4/tasks/sglang-router-responses-api/tests/test.sh
rm -rf $W && mkdir -p $W/bin $W/lib
printf '#include <unistd.h>\nint main(void) { for (;;) pause(); }\n' > $W/bin/pause.c
docker run --rm --network none -v $W/bin:/b --entrypoint gcc $IMG -O2 -o /b/pause /b/pause.c
extract() { awk "/<<'CLEANUP'/{f=1;next} /^CLEANUP\$/{f=0} f" "$1"; }
extract $OLD > $W/cleanup-old.py
extract $NEW > $W/cleanup-new.py
cp /home/azureuser/rev4/templates/python-harbor-nonroot/verifier_lib.py $W/lib/
sha256sum $OLD $NEW $W/cleanup-old.py $W/cleanup-new.py $W/lib/verifier_lib.py

start() {  # <container> <PID 1 wrapped: yes|no> <keepalive wrapped: yes|no>
  local kcmd inner
  if [ "$3" = yes ]; then kcmd='exec -a /run/rosetta/rosetta /b/pause /usr/bin/sleep sleep infinity'
  else kcmd='exec /usr/bin/sleep infinity'; fi
  inner="($kcmd) & sleep 12; ( (exec -a /run/rosetta/rosetta /b/pause /usr/bin/sleep sleep infinity) & ); wait"
  if [ "$2" = yes ]; then inner="exec -a /run/rosetta/rosetta /bin/bash -c '$inner'"; fi
  docker rm -f "$1" > /dev/null 2>&1
  docker run -d --name "$1" --network none --user agent -v $W/bin:/b:ro -v $W/lib:/lib2:ro \
    --entrypoint /bin/bash $IMG -c "$inner" > /dev/null
}
procs() {
  docker exec -u root "$1" /usr/local/bin/python -I -c '
import os
for p in sorted(int(x) for x in os.listdir("/proc") if x.isdigit()):
    try:
        argv = open(f"/proc/{p}/cmdline", "rb").read().split(b"\0")
        st = open(f"/proc/{p}/stat").read()
        uid = [l for l in open(f"/proc/{p}/status") if l.startswith("Uid:")][0].split()[1]
    except OSError:
        continue
    if b"-c" in argv and argv[0].endswith(b"python"):
        continue
    print("   ", p, "ppid", st[st.rfind(")") + 2 :].split()[1], "uid", uid, argv[:-1])
' 2>/dev/null
}
clean() {  # <container> <old|new|lib>
  case $2 in
    old|new) docker exec -i -u root "$1" /usr/local/bin/python -I - < $W/cleanup-$2.py ;;
    lib) docker exec -u root "$1" /usr/local/bin/python -I -c 'import pwd, sys; sys.path.insert(0, "/lib2"); import verifier_lib; verifier_lib.terminate_agent_processes(pwd.getpwnam("agent").pw_uid, max_rounds=100)' ;;
  esac
}

CASES="1:yes:yes:old 2:yes:yes:new 3:yes:yes:lib 4:no:yes:new 5:no:no:new 6:no:no:old 7:no:no:lib"
for c in $CASES; do IFS=: read -r n p1 ka how <<< "$c"; start rc$n $p1 $ka; done
sleep 15
for c in $CASES; do
  IFS=: read -r n p1 ka how <<< "$c"
  echo "== case $n: PID 1 wrapped=$p1, keepalive wrapped=$ka, cleanup=$how"
  echo "  before:"; procs rc$n
  clean rc$n $how > $W/out-$n.txt 2>&1; rc=$?
  sleep 2
  echo "  cleanup exit $rc; container running: $(docker inspect -f '{{.State.Running}}' rc$n)"
  echo "  after:"; procs rc$n
done
for c in $CASES; do docker rm -f rc${c%%:*} > /dev/null; done
echo ROSETTA-CHECK-DONE
