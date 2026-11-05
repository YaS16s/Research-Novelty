# Code review and rewrite (Box 6)

Goal: take the user's code, find what weakens it as evidence for the paper, and rewrite it so that **every change planned in Box 3 exists in the code** (or is explicitly accounted for), without silently changing the contribution. Box 3 is the plan and Box 6 is its implementation: the two are one list, joined by the Box 3 ids (C1, C2, ...).

Run this step only when the user provided code (attached, pasted, or a repo). If there is none, skip Box 6 and say so in one line.

## 0. Box 3 comes first, and it is code-aware

When code was provided, read it **before** writing Box 3. Then write Box 3 so that it:
- never proposes something the code already does,
- gives every change an `id` (C1, C2, ...), a `class` (safe, protocol or method, defined in section 3) and a `code_hint`: the function, config value or file where the change would land,
- includes the protocol changes the code needs for credible results (training length, initialisation, thresholds, evaluation, timing), not only model ideas. Box 3 is the single list of everything that may change in the experiment; a protocol or method change that appears in the code but not in Box 3 is a defect.

## 1. Protect the contribution first

The contribution is the delta from Step 1. Protected code is whatever implements it: the architecture (model YAML, new `nn.Module` classes), a custom loss, new tracker or motion-model logic, and anything else the report names as the novelty.

1. List the protected blocks with line ranges and a one-line reason each.
2. Record them before editing:
   `python scripts/code_guard.py protect original.py --out guard.json --block "P2 architecture=22-68" --block "Tracker call=140-148"`
3. Show the list to the user in the report. Everything outside these blocks may be improved; the protected blocks must stay identical.

## 2. Find problems

- Run `python scripts/code_scan.py original.py --json scan.json`. It flags patterns (tiny epoch count, no evaluation, no F1, no seed, no baseline, unpinned installs, CUDA-only, timing mistakes, bad model-YAML layer references, and more). It finds candidates only.
- Then read the code yourself. Compare it with Box 3 (what should change) and Box 4 (the experiment checklist): which checklist items can the code not do yet? Look for results that would be invalid (leakage, wrong split, inconsistent image sizes), numbers that cannot be reproduced, and claims the code cannot support (for example "pipeline FPS" measured on the detector alone).
- For each finding write why it matters **for the paper**, not just for code quality.

## 3. Classify every change

| Class | What it is | Rule |
|---|---|---|
| **safe** | Does not change the method or the experimental protocol: seeds, logging, saving results, recording versions, CPU fallback, config handling, correct timing, error handling, structure | Apply. |
| **protocol** | Changes how results are produced and must be stated in the paper: epochs, pretrained initialisation, batch size, image size, confidence threshold, augmentation, data split | Apply as a named config value with the default set by the Box 4 checklist, list it in the changelog as "report in the paper", and make sure a baseline run can share the same value. |
| **method** | Touches the contribution: architecture, loss, tracker or motion-model logic, new modules suggested in Box 3 | **Write it as an opt-in variant, never as default behaviour.** Put it in a separate variant file or behind a flag that defaults to off, leave the protected blocks untouched, and document the Box 3 id, what it changes, how to switch it on and the expected benefit. The user decides which variants to adopt. |

## 3b. Close Box 3 (nothing is left as advice only)

Go through every Box 3 change and give it exactly one disposition in `code_review.coverage`:

| Status | When | Needs |
|---|---|---|
| `implemented` | A safe or protocol change, now default behaviour in the rewritten file | `where` (function, setting or file) |
| `opt-in` | A method change, or an expensive protocol change (for example training a baseline), written but off by default | `where` (flag or variant file) |
| `not-in-code` | It cannot be done in code: it needs data, ground truth, hardware or writing | `reason` |
| `declined` | The user said no, or it would alter the protected code | `reason` |
| `pending` | You did not write it. This is a gap, not an answer: write the code, or move it to `not-in-code` or `declined` with a reason | none |

Method changes are the ones most easily skipped, because they are the hard ones. Write them. A Box 3 change that says "add a shallow head" or "use an LSTM motion model" must end as a variant file or a flag that exists, not as a sentence in the report.

## 4. Rewrite

- Keep it runnable in the user's environment (for example a Colab script stays a single script). Add no heavy dependencies.
- Put a configuration block at the top, overridable by environment variables. Add a smoke-test switch (tiny epochs) so quick checks do not edit the real settings.
- Save results (metrics, latency, settings, library and hardware versions) to a results folder as JSON or CSV.
- Make comparisons fair by construction: the baseline and the proposed model go through the same function with the same recipe.
- Label every measured number for what it measures (detector only vs detector + tracker, CPU vs GPU, precision used).
- Comment the why, briefly. Do not reformat protected blocks.
- Every change gets a changelog entry: what, why it matters for the paper, class (safe / protocol / method), and the Box 3 id it implements (`box3_ref`). A protocol or method change without a Box 3 id needs a new Box 3 entry first.
- Variant files import or extend the protected code; they do not copy-edit it. For an architecture variant, write a new model YAML next to the protected one.
- If you are not certain an API attribute exists in the installed version, read it defensively (`getattr` with a fallback) and say so in the changelog. Do not invent APIs.

Useful patterns (verify against the installed version before relying on them):
- Ultralytics: pass `seed` and `deterministic` to `train()`; `val()` returns a metrics object with `box.mp`, `box.mr`, `box.map50`, `box.map`, and per-class arrays such as `box.f1`; the F1 curve lives in `box.f1_curve` with confidences in `box.px`. Compute F1 = 2PR/(P+R) from the same P and R, and take the best-F1 confidence from the curve.
- Tracking: iterate `track(..., stream=True)` and write MOTChallenge lines (`frame, id, x, y, w, h, conf, -1, -1, -1`) so TrackEval can score them against ground truth. A video without ground truth gives only track statistics, not HOTA or IDF1.
- Latency: warm up, synchronise the GPU before and after the timed call, use `time.perf_counter()`, report mean, median and p95, and measure detector-only and end-to-end separately.

## 5. Verify, honestly

1. `python scripts/code_scan.py rewritten.py --syntax-only` must pass.
2. `python scripts/code_guard.py check rewritten.py --guard guard.json` must pass. If it fails, fix the rewrite, never the guard.
3. Re-run `code_scan.py` and report findings before and after, and what remains and why.
3b. Run `python scripts/build_report.py novelty_report.json --check`. It prints the Box 3 to code table and exits 4 while any Box 3 change lacks a code disposition, a method change is default behaviour, or a protocol or method code change cites no Box 3 id. Fix every gap before delivering.
4. Run a smoke test only if the environment has the dependencies (a tiny CPU run). Otherwise say plainly that the code was **not executed**. Never write "works" or "tested" for code that was only compiled and scanned; write "compiles, guard passed, not executed".
5. Put anything you could not run in `verification.not_run`.

## 6. Deliver

- The rewritten file as `improved_<original name>.py` in the outputs folder, plus the changelog (a table in the report and, if the user wants it, a unified diff from `code_guard.py diff`).
- Fill the `code_review` object (see `report-schema.md`): files reviewed, protected blocks, the `coverage` table for every Box 3 change, findings with action, class and `box3_ref`, rewritten files (the main file plus any variant files), verification results, and the user's next steps (what to run, in what order, what to report in the paper).
- In chat, say in two or three sentences what was fixed, what was left alone on purpose, and what was not executed.
