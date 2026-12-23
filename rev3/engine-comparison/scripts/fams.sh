#!/bin/bash
# fams.sh <out prefix> <router...>: compares routers with every parser's engine.
cd ~/diff; . venv/bin/activate; out=$1; shift
FAMS="hermes glm47 glm kimi_k2 deepseekv31 deepseekv32 qwen3_coder minimax-m2 mistral llama3 pythonic lfm2"
one() { # fam index router k
  local f=$1 i=$2 n=$3 port=$((21000 + $2 * 20 + $4)) pid
  setsid ~/routers/$n/sgl-router --host 127.0.0.1 --port $port --model-id tiny --disable-circuit-breaker --worker-urls http://127.0.0.1:$((31000+i)) --tokenizer-path models/Qwen3-0.6B/tokenizer.json > router-$port.log 2>&1 < /dev/null &
  pid=$!
  for t in $(seq 1 60); do [ "$(curl -s -m 2 -o /dev/null -w '%{http_code}' localhost:$port/health)" = 200 ] && break; sleep 0.5; done
  FAM=$f python compare.py http://127.0.0.1:$((31000+i)) http://127.0.0.1:$port seen-$((31000+i)).jsonl -v > $out-$f-$n.txt 2>&1
  kill -9 $pid 2>/dev/null
}
i=0; for f in $FAMS; do i=$((i+1)); (k=0; for n in "$@"; do k=$((k+1)); one $f $i $n $k; done) & done; wait
for f in $FAMS; do for n in "$@"; do echo -n "$n $(tail -1 $out-$f-$n.txt | cut -d' ' -f1)  "; done; echo "[$f]"; done
