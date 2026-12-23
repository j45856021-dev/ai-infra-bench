import json, sys, urllib.error, urllib.request
A = sys.argv[1:]
TARGETS = [(A[i], open(A[i + 1])) for i in range(0, len(A) - 1, 2)]
for _, f in TARGETS: f.read()
def run(base, seen, body):
    q = urllib.request.Request(base + "/v1/responses", json.dumps(body).encode(), {"content-type": "application/json"})
    try: r = urllib.request.urlopen(q, timeout=20)
    except urllib.error.HTTPError as e: r = e
    data = r.read()
    return r.status, "", json.loads(data), [json.loads(l) for l in seen.read().splitlines()]
