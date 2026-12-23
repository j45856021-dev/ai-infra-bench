#!/bin/bash
# start_router.sh <router name> <port> <engine port> [flags...]
cd ~/diff; n=$1 p=$2 e=$3; shift 3
[ -f router-$p.pid ] && kill $(cat router-$p.pid) 2>/dev/null; sleep 0.3
setsid -f ~/routers/$n/sgl-router --host 127.0.0.1 --port $p --model-id tiny --disable-circuit-breaker --worker-urls http://127.0.0.1:$e "$@" > router-$p.log 2>&1 < /dev/null
for i in $(seq 1 40); do curl -s -m 2 -o /dev/null -w "%{http_code}" localhost:$p/health | grep -q 200 && break; sleep 0.5; done
ps -eo pid,args | awk -v p="--port $p " "index(\$0,p) && /sgl-router/ && !/awk/ {print \$1}" | head -1 > router-$p.pid
echo "router $n $p pid $(cat router-$p.pid): $(curl -s -m 3 localhost:$p/health | head -c 200)"
