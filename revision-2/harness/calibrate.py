import sys
import time

sys.path.insert(0, "/tests")
import test_head_loss_precision as t

for fn in ("logprob", "divergence"):
    row = []
    for vocab in (64, *t.MEM_VOCABS):
        t0 = time.time()
        tokens, chunk = (4, 16) if vocab == 64 else (t.MEM_TOKENS, t.MEM_CHUNK)
        peak = t._memory_case(fn, tokens, vocab, chunk)
        row.append((vocab, peak / 1024, time.time() - t0))
    diff = row[2][1] - row[1][1]
    full = t.MEM_TOKENS * (t.MEM_VOCABS[1] - t.MEM_VOCABS[0]) * 4 / 2**20
    print(f"{fn}: " + ", ".join(f"V={v}: {p:.0f} MiB ({s:.0f}s)" for v, p, s in row)
          + f"; vocab growth {diff:.0f} MiB (limit {full / 2:.0f})", flush=True)
