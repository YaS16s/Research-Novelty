#!/usr/bin/env python3
"""Novelty guard: prove the code that carries your contribution was not changed.

Before rewriting a script, record the blocks that implement your contribution
(the architecture, a custom loss, the new tracker logic). After rewriting, check
that every recorded block still appears, line for line, in the new file.

Usage
  # 1. record protected blocks (line ranges, 1-based, inclusive) or use markers
  python code_guard.py protect original.py --out guard.json \
      --block "P2 architecture YAML=22-68" --block "Tracker call=140-148"
  python code_guard.py protect original.py --out guard.json --markers
      (markers:  # >>> NOVELTY-PROTECTED name   ...   # <<< NOVELTY-PROTECTED)

  # 2. after rewriting
  python code_guard.py check rewritten.py --guard guard.json

  # 3. summary of everything that did change
  python code_guard.py diff original.py rewritten.py [--out changes.diff]

Comparison ignores trailing whitespace only; indentation and every other
character must match (use --ignore-indent only for code you moved into a
function and know is not indentation-sensitive). `check` exits 1 if any block
is changed or missing.

Standard library only.
"""
import argparse
import difflib
import hashlib
import json
import re
import sys


def read_lines(path):
    return open(path, encoding="utf-8").read().replace("\r\n", "\n").split("\n")


def norm(lines, ignore_indent=False):
    out = [l.strip() if ignore_indent else l.rstrip() for l in lines]
    while out and not out[0].strip():
        out.pop(0)
    while out and not out[-1].strip():
        out.pop()
    return out


def sha(lines):
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def find_markers(lines):
    blocks, start, name = [], None, None
    for i, l in enumerate(lines, 1):
        m = re.search(r"#\s*>>>\s*NOVELTY-PROTECTED\s*(.*)", l)
        if m and start is None:
            start, name = i, m.group(1).strip() or f"block at line {i}"
        elif re.search(r"#\s*<<<\s*NOVELTY-PROTECTED", l) and start is not None:
            blocks.append((name, start, i))
            start = None
    if start is not None:
        sys.exit(f"error: marker opened at line {start} is never closed")
    return blocks


def cmd_protect(a):
    lines = read_lines(a.file)
    spec = []
    for b in a.block:
        m = re.match(r"^(.*)=(\d+)-(\d+)$", b)
        if not m:
            sys.exit(f"error: --block must look like NAME=START-END, got {b!r}")
        spec.append((m.group(1).strip(), int(m.group(2)), int(m.group(3))))
    if a.markers:
        spec += find_markers(lines)
    if not spec:
        sys.exit("error: give at least one --block or use --markers")
    blocks = []
    for name, s, e in spec:
        if not (1 <= s <= e <= len(lines)):
            sys.exit(f"error: range {s}-{e} is outside the file ({len(lines)} lines)")
        body = norm(lines[s - 1:e])
        blocks.append({"name": name, "start": s, "end": e, "lines": len(body), "sha256": sha(body), "text": body})
    guard = {"source": a.file, "source_sha256": sha(norm(lines)), "blocks": blocks}
    open(a.out, "w", encoding="utf-8").write(json.dumps(guard, indent=2, ensure_ascii=False))
    for b in blocks:
        print(f"protected: {b['name']}  (lines {b['start']}-{b['end']}, {b['lines']} lines)")
    print(f"wrote {a.out}")


def locate(block, new, ignore_indent):
    target = norm(block, ignore_indent)
    hay = [l.strip() if ignore_indent else l.rstrip() for l in new]
    k = len(target)
    for i in range(0, len(hay) - k + 1):
        if hay[i:i + k] == target:
            return i + 1, None
    best, best_i = 0.0, None
    for i in range(0, max(1, len(hay) - k + 1)):
        window = hay[i:i + k]
        r = difflib.SequenceMatcher(None, target, window, autojunk=False).ratio()
        if r > best:
            best, best_i = r, i
    if best_i is not None and best >= 0.5:
        diff = "\n".join(difflib.unified_diff(target, hay[best_i:best_i + k], "protected (original)", "rewritten", lineterm="", n=1))
        return None, (best_i + 1, round(best, 2), diff)
    return None, None


def cmd_check(a):
    guard = json.load(open(a.guard, encoding="utf-8"))
    new = read_lines(a.file)
    bad, report = 0, []
    for b in guard["blocks"]:
        line, near = locate(b["text"], new, a.ignore_indent)
        if line:
            print(f"OK       {b['name']}  (now at line {line})")
            report.append({"name": b["name"], "status": "ok", "line": line})
        elif near:
            bad += 1
            print(f"CHANGED  {b['name']}  (closest match at line {near[0]}, similarity {near[1]})")
            print("\n".join("    " + d for d in near[2].splitlines()[:40]))
            report.append({"name": b["name"], "status": "changed", "line": near[0], "similarity": near[1]})
        else:
            bad += 1
            print(f"MISSING  {b['name']}")
            report.append({"name": b["name"], "status": "missing"})
    if a.json:
        open(a.json, "w", encoding="utf-8").write(json.dumps({"ok": bad == 0, "blocks": report}, indent=2))
    print("GUARD PASSED: protected code is identical" if bad == 0 else f"GUARD FAILED: {bad} protected block(s) differ")
    sys.exit(1 if bad else 0)


def cmd_diff(a):
    o, n = read_lines(a.original), read_lines(a.rewritten)
    d = list(difflib.unified_diff(o, n, a.original, a.rewritten, lineterm="", n=2))
    added = sum(1 for l in d if l.startswith("+") and not l.startswith("+++"))
    removed = sum(1 for l in d if l.startswith("-") and not l.startswith("---"))
    print(f"{a.original} -> {a.rewritten}: +{added} / -{removed} lines")
    if a.out:
        open(a.out, "w", encoding="utf-8").write("\n".join(d) + "\n")
        print(f"wrote {a.out}")


def main():
    ap = argparse.ArgumentParser(description="Keep contribution code identical while rewriting the rest.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("protect")
    p.add_argument("file")
    p.add_argument("--out", required=True)
    p.add_argument("--block", action="append", default=[], help='"NAME=START-END" (repeatable)')
    p.add_argument("--markers", action="store_true")
    p.set_defaults(fn=cmd_protect)
    c = sub.add_parser("check")
    c.add_argument("file")
    c.add_argument("--guard", required=True)
    c.add_argument("--ignore-indent", action="store_true")
    c.add_argument("--json")
    c.set_defaults(fn=cmd_check)
    d = sub.add_parser("diff")
    d.add_argument("original")
    d.add_argument("rewritten")
    d.add_argument("--out")
    d.set_defaults(fn=cmd_diff)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
