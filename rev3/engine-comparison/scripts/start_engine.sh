#!/bin/bash
# start_engine.sh <port> <server args...>
cd ~/diff; . venv/bin/activate; p=$1; shift
[ -f engine-$p.pid ] && kill $(cat engine-$p.pid) 2>/dev/null; sleep 0.5
: > seen-$p.jsonl
PYTHONPATH=$HOME/src/oracle/python:$HOME/diff setsid -f python engine.py $p seen-$p.jsonl ${SCRIPTS:-scripts.json} "$@" > engine-$p.log 2>&1 < /dev/null
for i in $(seq 1 90); do curl -s -m 2 localhost:$p/health >/dev/null && break; sleep 1; done
ps -eo pid,args | awk -v p="engine.py $p " "index(\$0,p) && !/awk/ {print \$1}" | head -1 > engine-$p.pid
echo "engine $p pid $(cat engine-$p.pid): $(curl -s -o /dev/null -w "%{http_code}" -m 3 localhost:$p/health)"
