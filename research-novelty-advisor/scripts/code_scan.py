#!/usr/bin/env python3
"""Static review of research code for problems that weaken a paper's results.

Aimed at PyTorch / Ultralytics-style training and evaluation scripts, including
notebook cells exported to .py (lines starting with ! or % are tolerated).
It finds candidates; a person (or Claude) decides which matter for the paper.

Usage
  python code_scan.py train.py                   # table of findings
  python code_scan.py train.py --json out.json   # also save JSON
  python code_scan.py train.py --syntax-only     # compile check only
  python code_scan.py train.py --fail-on high    # exit 3 if any high finding

Exit codes: 0 ok, 1 syntax error, 3 findings at or above --fail-on.
Standard library only (PyYAML is used for the model-YAML check if installed).
"""
import argparse
import ast
import json
import re
import sys

SEV = {"high": 3, "medium": 2, "low": 1}


def neutralize_magics(src):
    """Replace IPython magics (! and %) by `pass`, keeping line numbers."""
    out = []
    for line in src.splitlines():
        m = re.match(r"^(\s*)[!%]", line)
        out.append(f"{m.group(1)}pass  # ipython magic" if m else line)
    return "\n".join(out)


def syntax_check(src):
    try:
        ast.parse(neutralize_magics(src))
        return True, ""
    except SyntaxError as e:
        return False, f"line {e.lineno}: {e.msg}"


def check_model_yaml(src, add):
    """Validate layer references inside embedded Ultralytics-style model YAML strings."""
    try:
        import yaml
    except ImportError:
        return
    for m in re.finditer(r'"""(.*?)"""', src, re.S):
        body = m.group(1)
        if "backbone:" not in body or "head:" not in body:
            continue
        line = src[: m.start()].count("\n") + 1
        try:
            cfg = yaml.safe_load(body)
            layers = list(cfg.get("backbone", [])) + list(cfg.get("head", []))
        except Exception as e:  # malformed YAML
            add("yaml-parse", "high", line, "Embedded model YAML does not parse",
                "The model cannot be built, so nothing in the paper can be reproduced.", f"Fix the YAML: {e}")
            continue
        n = len(layers)
        for i, layer in enumerate(layers):
            try:
                frm, module = layer[0], str(layer[2])
            except (IndexError, TypeError):
                add("yaml-layer", "high", line, f"Layer {i} is not [from, repeats, module, args]",
                    "Malformed layer entries stop the model from building.", "Use the [from, repeats, module, args] form.")
                continue
            refs = frm if isinstance(frm, list) else [frm]
            for r in refs:
                if not isinstance(r, int):
                    continue
                if r >= i or r < -max(i, 1):  # layer 0 may use -1 for the input image
                    add("yaml-index", "high", line, f"Layer {i} ({module}) refers to layer {r}, which does not exist yet",
                        "A bad layer index builds the wrong network or crashes, which silently changes your architecture.",
                        "Recount layer indices (backbone first, then head) and fix the reference.")
                if module == "Detect" and r >= n:
                    add("yaml-detect", "high", line, f"Detect uses layer {r}, but the model has {n} layers",
                        "The detection head would read a missing feature map.", "Point Detect at existing layers.")


def scan(src):
    findings = []
    lines = src.splitlines()
    code = [(i + 1, l) for i, l in enumerate(lines) if not l.strip().startswith("#")]
    text = "\n".join(l for _, l in code)

    def add(fid, sev, line, title, why, fix):
        findings.append({"id": fid, "severity": sev, "line": line, "title": title, "why": why, "fix": fix})

    def grep(rx, flags=re.I):
        return [(n, l) for n, l in code if re.search(rx, l, flags)]

    has_train = bool(grep(r"\.train\("))
    has_track = bool(grep(r"\.track\("))

    # --- training protocol
    for n, l in grep(r"epochs\s*=\s*\d+"):
        if re.search(r"getenv|environ|argv|args\.|argparse", l):
            continue  # value comes from the environment or command line, so it is configurable
        v = int(re.search(r"epochs\s*=\s*(\d+)", l, re.I).group(1))
        if v < 50:
            add("epochs-tiny", "high", n, f"epochs={v} is a smoke test, not a result",
                "Metrics from a few epochs are far below converged values; any comparison in the paper would be meaningless.",
                "Make epochs configurable, default to 100+ for real runs, keep a 1-epoch smoke-test switch.")
    if has_train and not grep(r"\.val\(|\bevaluate\(|\bvalidate\("):
        add("no-eval", "high", grep(r"\.train\(")[0][0], "No explicit evaluation after training",
            "The paper needs precision, recall, F1, mAP from a defined split; console logs are not reproducible evidence.",
            "Call val() on the validation split after training and save the numbers.")
    if (has_train or grep(r"\.val\(")) and not re.search(r"f1", text, re.I):
        add("no-f1", "medium", 1, "F1 is never computed or saved",
            "Reviewers expect F1 next to mAP for detection papers that discuss precision/recall trade-offs.",
            "Compute F1 = 2PR/(P+R), and the best-F1 confidence threshold from the F1 curve.")
    for n, l in grep(r"\.val\(.*split\s*=\s*['\"]train['\"]"):
        add("eval-on-train", "high", n, "Evaluation runs on the training split",
            "Metrics on training data overstate performance (data leakage).", "Evaluate on val or test only.")
    if not grep(r"manual_seed|random\.seed|np\.random\.seed|\bseed\s*="):
        add("no-seed", "medium", 1, "No random seed is set",
            "Results cannot be reproduced exactly, and seed variance cannot be reported.",
            "Set and record seeds (python, numpy, torch) and pass seed/deterministic to the trainer.")
    if re.search(r"YOLO\(\s*[\"'][^\"']+\.yaml[\"']\s*\)", text) and has_train \
            and not grep(r"\.load\(|pretrained"):
        n = grep(r"YOLO\(\s*[\"'][^\"']+\.yaml")[0][0]
        add("from-scratch", "medium", n, "Model trains from random weights (no pretrained initialisation)",
            "Short from-scratch runs underperform badly; unfair if other methods in the comparison use pretrained weights.",
            "Transfer matching layers from a pretrained checkpoint, state it in the paper, and use the same init for the baseline.")
    for n, l in grep(r"\b(batch|BATCH)\s*=\s*([1-4])\b"):
        add("small-batch", "low", n, "Very small batch size", "BatchNorm statistics get noisy; results can vary run to run.",
            "Use a larger batch if memory allows, or document the effect.")

    # --- tracking and timing
    if has_track and not grep(r"HOTA|IDF1|MOTA|trackeval|motmetrics", re.I):
        add("no-mot-metrics", "medium", grep(r"\.track\(")[0][0], "Tracking output has no MOT metrics",
            "A tracking claim needs HOTA, IDF1, MOTA and ID switches on a benchmark with ground truth.",
            "Export tracks in MOT format and evaluate with TrackEval on VisDrone-MOT or UAVDT.")
    for n, l in grep(r"time\.time\(\)"):
        add("time-time", "low", n, "time.time() used for timing", "Lower resolution and affected by clock adjustments.",
            "Use time.perf_counter().")
        break
    timed = grep(r"perf_counter|time\.time\(\)")
    if has_track and timed and grep(r"=\s*model\(") and not grep(r"persist\s*=\s*True"):
        add("detector-only-latency", "medium", grep(r"=\s*model\(")[0][0],
            "Timed region calls model(frame): detector only, tracker excluded",
            "FPS labelled as pipeline speed would overstate real end-to-end performance.",
            "Also time detector + tracker together, and label each number for what it measures.")
    for n, l in grep(r"\bconf\s*=\s*0?\.\d+"):
        add("fixed-conf", "low", n, "Fixed confidence threshold", "An arbitrary threshold changes precision, recall and ID stability.",
            "Choose it from the F1 curve on validation data and report sensitivity.")
        break

    # --- reproducibility and hygiene
    for n, l in grep(r"pip install"):
        if "==" not in l:
            add("unpinned-install", "medium", n, "Packages are installed without pinned versions",
                "A newer release can change results or break the code.", "Pin versions (or record them) and save them with the results.")
            break
    for n, l in grep(r"is_available\(\)"):
        nxt = " ".join(x for k, x in code if n <= k <= n + 3)
        if "not" in l and "raise" in nxt:
            add("cuda-only", "medium", n, "Script refuses to run without CUDA",
                "Blocks CPU benchmarking, which deployment claims on edge devices need.",
                "Fall back to CPU with a warning (and gate half precision on CUDA).")
            break
    if not grep(r"json\.dump|to_csv|csv\.writer|\.write_text|\.write\(\s*json") and (has_train or has_track):
        add("no-results-saved", "medium", 1, "Results are only printed, never saved",
            "Numbers that exist only in a console log are lost and cannot be audited.", "Save metrics, latency and settings to a results file.")
    if not grep(r"__version__"):
        add("env-not-recorded", "low", 1, "Library and hardware versions are not recorded",
            "Needed in the paper's experimental setup and to explain differences between machines.", "Save library versions and device info.")
    for n, l in grep(r"[\"'](/content/|/home/|/Users/|[A-Za-z]:\\\\)"):
        add("hardcoded-path", "low", n, "Hard-coded absolute path", "Breaks on any other machine.", "Use a config value or environment variable.")
        break

    # --- AST based
    ok, _ = syntax_check(src)
    if ok:
        tree = ast.parse(neutralize_magics(src))
        imported = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    imported[(a.asname or a.name).split(".")[0]] = node.lineno
            elif isinstance(node, ast.ImportFrom):
                for a in node.names:
                    imported[a.asname or a.name] = node.lineno
        used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        for name, ln in sorted(imported.items(), key=lambda x: x[1]):
            if name not in used and name != "*":
                add("unused-import", "low", ln, f"Unused import: {name}", "Clutter; may hide a missing step.", "Remove it.")
        parents = {}
        for node in ast.walk(tree):
            for child in ast.iter_child_nodes(node):
                parents[child] = node

        def reusable(node):  # inside a function or loop: may be called for several models
            while node in parents:
                node = parents[node]
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.For, ast.While)):
                    return True
            return False

        trains = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "train"]
        if trains and len(trains) == 1 and not reusable(trains[0]):
            add("no-baseline", "medium", trains[0].lineno, "Only one model is trained: no baseline for the ablation",
                "A claimed improvement needs the baseline trained under identical settings.",
                "Train the plain baseline with the same recipe and report both side by side.")
        for node in ast.walk(tree):
            if isinstance(node, ast.ExceptHandler) and node.type is None:
                add("bare-except", "low", node.lineno, "Bare except", "Can hide real errors.", "Catch specific exceptions.")
    check_model_yaml(src, add)
    findings.sort(key=lambda f: (-SEV[f["severity"]], f["line"]))
    return findings


def main():
    ap = argparse.ArgumentParser(description="Static review of research code.")
    ap.add_argument("file")
    ap.add_argument("--json", help="write findings as JSON")
    ap.add_argument("--syntax-only", action="store_true")
    ap.add_argument("--fail-on", choices=["high", "medium", "low"])
    a = ap.parse_args()
    try:
        src = open(a.file, encoding="utf-8").read()
    except OSError as e:
        sys.exit(f"error: {e}")
    ok, msg = syntax_check(src)
    if not ok:
        print(f"SYNTAX ERROR in {a.file}: {msg}", file=sys.stderr)
        sys.exit(1)
    if a.syntax_only:
        print(f"syntax ok: {a.file}")
        return
    f = scan(src)
    counts = {s: sum(1 for x in f if x["severity"] == s) for s in SEV}
    res = {"file": a.file, "syntax_ok": True, "n_findings": len(f), "counts": counts, "findings": f}
    if a.json:
        open(a.json, "w", encoding="utf-8").write(json.dumps(res, indent=2, ensure_ascii=False))
    print(f"{a.file}: {len(f)} findings  (high {counts['high']}, medium {counts['medium']}, low {counts['low']})")
    for x in f:
        print(f"  [{x['severity']:<6}] line {x['line']:<4} {x['id']:<22} {x['title']}")
    if a.fail_on and any(SEV[x["severity"]] >= SEV[a.fail_on] for x in f):
        sys.exit(3)


if __name__ == "__main__":
    main()
