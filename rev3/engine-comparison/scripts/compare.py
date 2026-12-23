"""compare.py <engine url> <router url> <seen.jsonl> [name filter] [-v]: sends every case to both,
compares what the model got and what the client got."""
import json
import os
import re
import sys
import urllib.error
import urllib.request

import cases

ENGINE, ROUTER, SEEN = sys.argv[1:4]
FILTER = next((a for a in sys.argv[4:] if not a.startswith("-")), "")
VERBOSE = "-v" in sys.argv
ID = re.compile(r"^(resp|msg|rs|fc|ctc|call|cmpl|chatcmpl)_[0-9A-Za-z_-]{8,}$")


def post(base, body):
    req = urllib.request.Request(base + "/v1/responses", json.dumps(body).encode(), {"content-type": "application/json"})
    try:
        r = urllib.request.urlopen(req, timeout=20)
    except urllib.error.HTTPError as e:
        r = e
    except Exception as e:
        return 0, "", repr(e).encode()
    try:
        data = r.read()
    except Exception as e:
        data = b"READ FAILED " + repr(e).encode()
    return r.status if hasattr(r, "status") else r.code, (r.headers.get("content-type") or "").split(";")[0], data


def clean(v, ids):
    if isinstance(v, dict):
        return {k: 0 if k in ("created_at", "completed_at") and isinstance(x, (int, float)) else clean(x, ids) for k, x in v.items()}
    if isinstance(v, list):
        return [clean(x, ids) for x in v]
    if isinstance(v, str) and ID.match(v):
        return ids.setdefault(v, f"<{v.split('_')[0]}-{sum(1 for k in ids if k.split('_')[0] == v.split('_')[0])}>")
    return v


def parse(ct, data):
    ids = {}
    text = data.decode("utf-8", "replace")
    if ct == "text/event-stream":
        out = []
        for block in text.split("\n\n"):
            if block.strip():
                lines = block.split("\n")
                ev = next((l[7:] for l in lines if l.startswith("event: ")), None)
                d = next((l[6:] for l in lines if l.startswith("data: ")), None)
                try:
                    d = clean(json.loads(d), ids)
                    if os.environ.get("USAGE0") and ev in ("response.created", "response.in_progress") and (d["response"].get("usage") or {}).get("total_tokens") == 0:
                        d["response"]["usage"] = None
                    out.append([ev, d])
                except (TypeError, ValueError):
                    out.append([ev, block])
        return out
    try:
        return clean(json.loads(text), ids)
    except ValueError:
        return text


def paths(a, b, at=""):
    if type(a) is not type(b) and not (isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool)):
        return [f"{at}: {short(a)} | {short(b)}"]
    if isinstance(a, dict):
        out = []
        for k in list(a) + [k for k in b if k not in a]:
            if k not in a:
                out.append(f"{at}.{k}: ABSENT | {short(b[k])}")
            elif k not in b:
                out.append(f"{at}.{k}: {short(a[k])} | ABSENT")
            else:
                out += paths(a[k], b[k], f"{at}.{k}")
        return out
    if isinstance(a, list):
        out = [] if len(a) == len(b) else [f"{at}.len: {len(a)} | {len(b)}"]
        for i, (x, y) in enumerate(zip(a, b)):
            out += paths(x, y, f"{at}[{i}]")
        return out
    return [] if a == b else [f"{at}: {short(a)} | {short(b)}"]


def short(v):
    s = json.dumps(v, ensure_ascii=False)
    return s if len(s) < 260 else s[:200] + f"...({len(s)})"


IGNORE = {"rid", "bootstrap_pair_key"}
seen = open(SEEN)
seen.read()


def run(base, body):
    st, ct, data = post(base, body)
    got = [{k: v for k, v in json.loads(l).items() if k not in IGNORE} for l in seen.read().splitlines()]
    return st, ct, parse(ct, data), got


n = same = 0
CASES = cases.C
if os.environ.get("FAM"):
    import fams
    CASES = [(k, {"input": cases.u(k), "tools": cases.T}) for k in fams.S]
for name, body in CASES:
    for stream in (False, True):
        label = name + ("/s" if stream else "/b")
        if FILTER and not re.search(FILTER, label):
            continue
        body2 = dict({"model": "tiny"}, **body, **({"stream": True} if stream else {}))
        n += 1
        e, r = run(ENGINE, body2), run(ROUTER, body2)
        diffs = []
        if e[0] >= 400 and r[0] >= 400:
            if e[0] != r[0]:
                diffs.append(f"status {e[0]} | {r[0]}")
            for f in ("type", "param", "code"):
                x, y = (d[2].get("error", {}).get(f) if isinstance(d[2], dict) else d[2] for d in (e, r))
                if x != y:
                    diffs.append(f"error.{f}: {x} | {y}")
        elif e[0] != r[0]:
            diffs.append(f"status {e[0]} | {r[0]}: {short(e[2] if e[0] >= 400 else 'ok')} | {short(r[2] if r[0] >= 400 else 'ok')}")
        else:
            if e[1] != r[1]:
                diffs.append(f"content-type {e[1]} | {r[1]}")
            if stream and isinstance(e[2], list) and isinstance(r[2], list) and [x[0] for x in e[2]] != [x[0] for x in r[2]]:
                diffs.append("events: " + " ".join(str(x[0]).replace("response.", "") for x in e[2]) + "\n      |  " + " ".join(str(x[0]).replace("response.", "") for x in r[2]))
            diffs += paths(e[2], r[2])
        if len(e[3]) != len(r[3]):
            diffs.append(f"model calls {len(e[3])} | {len(r[3])}")
        for x, y in zip(e[3], r[3]):
            diffs += ["MODEL" + p for p in paths(x, y)]
        if diffs:
            print(f"--- {label} [{e[0]} | {r[0]}]")
            for d in diffs[: 60 if VERBOSE else 7]:
                print("   ", d)
            if len(diffs) > 7 and not VERBOSE:
                print(f"    ... {len(diffs) - 7} more")
        else:
            same += 1
print(f"{same}/{n} the same")
