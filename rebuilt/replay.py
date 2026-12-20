#!/usr/bin/env python3
"""Replay one trial's file-changing operations on a clean Base checkout.

Usage: replay.py OPS_JSON OUT_DIR
Stops at the first checkpoint mismatch. Writes OUT_DIR/replay.log and, on
success, the same artifacts the task's collect hook writes.
"""
import json
import os
import subprocess
import sys

REPO = "/workspace/sglang"
BASE = "a3fd615a9714a11f389ce9ca114dc15f27a07bb9"
LOG = None


def log(msg):
    print(msg, flush=True)
    LOG.write(msg + "\n")
    LOG.flush()


def fail(msg):
    log("REPLAY-FAIL " + msg)
    sys.exit(1)


def read(path):
    try:
        with open(path, encoding="utf-8", newline="") as f:
            return f.read()
    except FileNotFoundError:
        return None


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


# ---- V4A apply_patch, following codex-rs/apply-patch (parser.rs, lib.rs, seek_sequence.rs) ----

PUNCT = {}
for ch in "\u2010\u2011\u2012\u2013\u2014\u2015\u2212":
    PUNCT[ch] = "-"
for ch in "\u2018\u2019\u201a\u201b":
    PUNCT[ch] = "'"
for ch in "\u201c\u201d\u201e\u201f":
    PUNCT[ch] = '"'
for ch in "\u00a0\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u202f\u205f\u3000":
    PUNCT[ch] = " "


def normalise(s):
    return "".join(PUNCT.get(c, c) for c in s.strip())


FUZZ_USED = []


def seek_sequence(lines, pattern, start, eof):
    if not pattern:
        return start
    if len(pattern) > len(lines):
        return None
    search_start = len(lines) - len(pattern) if eof and len(lines) >= len(pattern) else start
    last = len(lines) - len(pattern)
    passes = [
        ("exact", lambda a, b: a == b),
        ("rstrip", lambda a, b: a.rstrip() == b.rstrip()),
        ("strip", lambda a, b: a.strip() == b.strip()),
        ("unicode", lambda a, b: normalise(a) == normalise(b)),
    ]
    for name, eq in passes:
        for i in range(search_start, last + 1):
            if all(eq(lines[i + k], p) for k, p in enumerate(pattern)):
                if name != "exact":
                    FUZZ_USED.append(name)
                return i
    return None


def parse_v4a(text):
    lines = text.strip().splitlines()
    if not lines or lines[0].strip() != "*** Begin Patch" or lines[-1].strip() != "*** End Patch":
        fail("bad V4A envelope")
    body = lines[1:-1]
    hunks = []
    i = 0
    while i < len(body):
        line = body[i]
        if line.startswith("*** Add File: "):
            path = line[len("*** Add File: "):]
            i += 1
            content = ""
            while i < len(body) and body[i].startswith("+"):
                content += body[i][1:] + "\n"
                i += 1
            hunks.append(("add", path, content))
        elif line.startswith("*** Delete File: "):
            hunks.append(("delete", line[len("*** Delete File: "):], None))
            i += 1
        elif line.startswith("*** Update File: "):
            path = line[len("*** Update File: "):]
            i += 1
            move = None
            if i < len(body) and body[i].startswith("*** Move to: "):
                move = body[i][len("*** Move to: "):]
                i += 1
            chunks = []
            while i < len(body):
                if body[i].strip() == "":
                    i += 1
                    continue
                if body[i].startswith("***"):
                    break
                first = body[i]
                if first == "@@":
                    ctx, j = None, i + 1
                elif first.startswith("@@ "):
                    ctx, j = first[3:], i + 1
                else:
                    if chunks:
                        fail(f"expected @@ in {path}: {first!r}")
                    ctx, j = None, i
                old, new, eof, n = [], [], False, 0
                while j < len(body):
                    ln = body[j]
                    if ln == "*** End of File":
                        eof = True
                        j += 1
                        break
                    if ln == "":
                        old.append("")
                        new.append("")
                    elif ln[0] == " ":
                        old.append(ln[1:])
                        new.append(ln[1:])
                    elif ln[0] == "+":
                        new.append(ln[1:])
                    elif ln[0] == "-":
                        old.append(ln[1:])
                    else:
                        if n == 0:
                            fail(f"unexpected line in {path}: {ln!r}")
                        break
                    n += 1
                    j += 1
                chunks.append((ctx, old, new, eof))
                i = j
            hunks.append(("update", path, (move, chunks)))
        else:
            fail(f"unexpected V4A line: {line!r}")
    return hunks


def apply_v4a(text):
    touched = []
    for kind, path, data in parse_v4a(text):
        if kind == "add":
            write(path, data)
        elif kind == "delete":
            os.remove(path)
        else:
            move, chunks = data
            original = read(path)
            if original is None:
                fail(f"update of missing file {path}")
            lines = original.split("\n")
            if lines and lines[-1] == "":
                lines.pop()
            reps = []
            idx = 0
            for ctx, old, new, eof in chunks:
                if ctx is not None:
                    at = seek_sequence(lines, [ctx], idx, False)
                    if at is None:
                        fail(f"context {ctx!r} not found in {path}")
                    idx = at + 1
                if not old:
                    at = len(lines) - 1 if lines and lines[-1] == "" else len(lines)
                    reps.append((at, 0, new))
                    continue
                pat, seg = old, new
                at = seek_sequence(lines, pat, idx, eof)
                if at is None and pat and pat[-1] == "":
                    pat = pat[:-1]
                    if seg and seg[-1] == "":
                        seg = seg[:-1]
                    at = seek_sequence(lines, pat, idx, eof)
                if at is None:
                    fail(f"chunk not found in {path}: {old[:3]!r}")
                reps.append((at, len(pat), seg))
                idx = at + len(pat)
            reps.sort(key=lambda r: r[0])
            for at, n, seg in reversed(reps):
                del lines[at:at + n]
                lines[at:at] = seg
            if not lines or lines[-1] != "":
                lines.append("")
            dest = move or path
            write(dest, "\n".join(lines))
            if move:
                os.remove(path)
        touched.append(path)
    return touched


# ---- Claude Code structured hunks ----

def apply_hunks(text, hunks):
    ends_nl = text.endswith("\n")
    lines = text.split("\n")
    if ends_nl:
        lines.pop()
    out, pos = [], 0
    new_ends_nl = ends_nl
    for h in hunks:
        candidates = [h["oldStart"] - 1]
        if h["oldLines"] == 0:
            candidates = [h["oldStart"], h["oldStart"] - 1]
        start = None
        for c in candidates:
            if c < pos:
                continue
            olds = [l[1:] for l in h["lines"] if l[:1] in (" ", "-")]
            if lines[c:c + len(olds)] == olds:
                start = c
                break
        if start is None:
            return None
        out.extend(lines[pos:start])
        pos = start
        prev = None
        for l in h["lines"]:
            if l.startswith("\\"):
                if prev in ("+", " "):
                    new_ends_nl = False
                elif prev == "-":
                    new_ends_nl = True
                continue
            tag, body = l[:1], l[1:]
            if tag in (" ", "-"):
                pos += 1
            if tag in (" ", "+"):
                out.append(body)
            prev = tag
    out.extend(lines[pos:])
    return "\n".join(out) + ("\n" if new_ends_nl and out else "")


def run(cmd, cwd, timeout=3600):
    p = subprocess.run(["bash", "-c", cmd], cwd=cwd, stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
    return p.returncode, p.stdout.decode("utf-8", "replace")


def main():
    global LOG
    ops_path, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    LOG = open(os.path.join(out, "replay.log"), "w")
    spec = json.load(open(ops_path))
    log(f"trial {spec['trial']} ({spec['agent']}): {len(spec['ops'])} ops")
    for n, op in enumerate(spec["ops"]):
        tag = f"[{n}] {op['op']}"
        if op["op"] == "v4a":
            FUZZ_USED.clear()
            touched = apply_v4a(op["patch"])
            log(f"{tag} step {op['step']}: {len(touched)} file(s)" + (f" fuzz={FUZZ_USED}" if FUZZ_USED else ""))
        elif op["op"] == "sh":
            rc, text = run(op["cmd"], op["cwd"])
            log(f"{tag} step {op['step']}: `{op['cmd']}` rc={rc}" + ("" if rc == 0 else " :: " + text[-300:].replace("\n", " | ")))
        elif op["op"] == "write":
            cur = read(op["path"])
            if op["kind"] == "update" and cur != op["original"]:
                fail(f"{tag} {op['path']}: current content differs from the logged originalFile")
            if op["kind"] == "create" and cur is not None:
                fail(f"{tag} {op['path']}: logged as create but the file exists")
            write(op["path"], op["content"])
            log(f"{tag} {op['kind']} {op['path']} ok")
        elif op["op"] == "edit":
            cur = read(op["path"])
            if cur != op["original"]:
                fail(f"{tag} {op['path']}: current content differs from the logged originalFile")
            count = cur.count(op["old"])
            if op["replace_all"]:
                new = cur.replace(op["old"], op["new"])
            elif count == 1:
                new = cur.replace(op["old"], op["new"], 1)
            else:
                fail(f"{tag} {op['path']}: old_string found {count} times")
            write(op["path"], new)
            log(f"{tag} {op['path']} ok")
        elif op["op"] == "bash":
            paths = sorted(set(op["changed"]) | {f["filePath"] for f in op["files"]})
            pre = {p: read(p) for p in paths}
            rc, text = run(op["cmd"], op["cwd"] or REPO)
            post = {p: read(p) for p in paths}
            notes = []
            for f in op["files"]:
                p = f["filePath"]
                expect = apply_hunks(pre[p] or "", f["hunks"])
                if expect is None:
                    fail(f"{tag} {p}: logged hunks do not apply to the pre-command state")
                if expect != post[p]:
                    fail(f"{tag} {p}: result differs from the logged hunks (rc={rc}) :: {text[-400:]}")
                notes.append(os.path.basename(p) + "=hunks")
            for p in set(op["changed"]) - {f["filePath"] for f in op["files"]}:
                if pre[p] == post[p]:
                    fail(f"{tag} {p}: logged as changed but unchanged (rc={rc})")
                notes.append(os.path.basename(p) + "=changed(no hunks logged)")
            log(f"{tag} rc={rc} {' '.join(notes)} :: {op['cmd'][:120]!r}")
        else:
            fail(f"unknown op {op['op']}")
    git = ["git", "-C", REPO, "-c", f"safe.directory={REPO}", "-c", "core.fileMode=true", "--no-pager"]
    with open(os.path.join(out, "solution.patch"), "wb") as f:
        subprocess.run(git + ["diff", "--binary", "--full-index", "--no-color", "--no-ext-diff",
                              "--no-textconv", "--no-renames", "--src-prefix=a/", "--dst-prefix=b/",
                              BASE, "--"], stdout=f, check=True)
    with open(os.path.join(out, "git-status.txt"), "wb") as f:
        subprocess.run(git + ["status", "--short", "--untracked-files=all"], stdout=f, check=True)
    paths = subprocess.run(git + ["ls-files", "--others", "--exclude-standard", "-z"],
                           stdout=subprocess.PIPE, check=True).stdout
    with open(os.path.join(out, "untracked-paths.bin"), "wb") as f:
        f.write(paths)
    subprocess.run(["tar", "-C", REPO, "--null", "--verbatim-files-from", "-czf",
                    os.path.join(out, "untracked-files.tar.gz"), "-T",
                    os.path.join(out, "untracked-paths.bin")], check=True)
    log("REPLAY-DONE")


if __name__ == "__main__":
    main()
