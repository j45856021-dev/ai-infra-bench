#!/bin/bash
# fuzz.sh <n> <router...>
cd ~/diff; . venv/bin/activate; N=$1; shift
FAMS="hermes glm47 glm kimi_k2 deepseekv31 deepseekv32 qwen3_coder minimax-m2 mistral llama3 pythonic lfm2"
i=0; for f in $FAMS; do i=$((i+1)); (python fuzz.py write $f $N; k=0; for n in "$@"; do k=$((k+1)); port=$((23000+i*20+k)); setsid ~/routers/$n/sgl-router --host 127.0.0.1 --port $port --model-id tiny --disable-circuit-breaker --worker-urls http://127.0.0.1:$((31000+i)) --tokenizer-path models/Qwen3-0.6B/tokenizer.json > router-$port.log 2>&1 < /dev/null & pid=$!; for t in $(seq 1 60); do [ "$(curl -s -m 2 -o /dev/null -w '%{http_code}' localhost:$port/health)" = 200 ] && break; sleep 0.5; done; python fuzz.py run $f $N http://127.0.0.1:$((31000+i)) http://127.0.0.1:$port > z-$f-$n.txt 2>&1; kill -9 $pid 2>/dev/null; done) & done; wait
for n in "$@"; do echo "######## $n"; for f in $FAMS; do head -1 z-$f-$n.txt; done; done
