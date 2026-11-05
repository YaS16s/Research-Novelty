#!/usr/bin/env python3
"""Build the research novelty report (six boxes) from a JSON file.

Usage:
    python build_report.py report.json -o report.html
    python build_report.py report.json -o report.html --markdown report.md
    python build_report.py report.json --markdown report.md      # Markdown only

Only the Python standard library is needed.
The JSON format is described in ../references/report-schema.md.
"""
import argparse
import html
import json
import sys
from pathlib import Path

REQUIRED_TOP = ["meta", "papers", "user_model", "landscape", "novelty",
                "improvements", "toolkit", "next_actions"]
TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "report_template.html"


CLASSES = ("safe", "protocol", "method")
COVERAGE_STATUSES = ("implemented", "opt-in", "not-in-code", "declined", "pending")


def trace_report(d):
    """Box 3 -> Box 6 traceability.

    Returns (rows, gaps). `rows` has one entry per Box 3 change with its code disposition.
    `gaps` lists everything that breaks the link: a Box 3 change with no code disposition,
    a method change applied by default, a pending item, or a protocol/method code change
    that Box 3 never justified. Only checked when a code_review section exists.
    """
    changes = (d.get("improvements") or {}).get("changes") or []
    cr = d.get("code_review")
    cov, rows, gaps = {}, [], []
    if cr:
        for c in cr.get("coverage") or []:
            ref = c.get("ref")
            if ref in cov:
                gaps.append(f"code_review.coverage lists {ref} more than once")
            cov[ref] = c
    ids = [c.get("id") for c in changes]
    for c in changes:
        cid, title = c.get("id"), c.get("title")
        entry = cov.get(cid) or {}
        rows.append({"id": cid, "title": title, "class": c.get("class"), "status": entry.get("status"),
                     "where": entry.get("where"), "how": entry.get("how") or entry.get("reason")})
        if not cr:
            continue
        if not cid:
            gaps.append(f"Box 3 change {title!r} has no id (C1, C2, ...)")
            continue
        if c.get("class") not in CLASSES:
            gaps.append(f"Box 3 change {cid} needs a class: safe, protocol or method")
        if not entry:
            gaps.append(f"Box 3 change {cid} ({title}) has no code disposition in code_review.coverage")
            continue
        st = entry.get("status")
        if st not in COVERAGE_STATUSES:
            gaps.append(f"{cid}: coverage status {st!r} must be one of {', '.join(COVERAGE_STATUSES)}")
        elif st == "pending":
            gaps.append(f"{cid} ({title}) is still pending: no code was written for it")
        elif st == "implemented" and c.get("class") == "method":
            gaps.append(f"{cid} is a method change marked implemented; method changes must be opt-in (flag off by default or a separate variant file)")
        elif st in ("implemented", "opt-in") and not entry.get("where"):
            gaps.append(f"{cid} is {st} but 'where' (function, flag or file) is empty")
        elif st in ("not-in-code", "declined") and not entry.get("reason"):
            gaps.append(f"{cid} is {st} but gives no reason")
    if cr:
        for ref in cov:
            if ref not in ids:
                gaps.append(f"code_review.coverage refers to unknown Box 3 id {ref!r}")
        for f in cr.get("findings") or []:
            if f.get("class") in ("protocol", "method") and f.get("action") in ("fixed", "flagged"):
                ref = f.get("box3_ref")
                if not ref:
                    gaps.append(f"code finding {f.get('id')!r} changes the {f.get('class')} but has no box3_ref (Box 3 must justify it)")
                elif ref not in ids:
                    gaps.append(f"code finding {f.get('id')!r} cites unknown Box 3 id {ref!r}")
    return rows, gaps


def validate(d, min_papers):
    """Return (errors, warnings) as lists of strings."""
    errors, warnings = [], []
    for k in REQUIRED_TOP:
        if k not in d:
            errors.append(f"missing top-level key: {k}")
    if errors:
        return errors, warnings

    papers = d["papers"]
    ids = set()
    for i, p in enumerate(papers):
        pid = p.get("id")
        if not pid:
            warnings.append(f"papers[{i}] has no id")
        elif pid in ids:
            warnings.append(f"duplicate paper id: {pid}")
        ids.add(pid)
        url = p.get("url") or ""
        if not url.lower().startswith(("http://", "https://")):
            warnings.append(f"paper {pid or i} has no http(s) url")
    if len(papers) < min_papers:
        warnings.append(f"only {len(papers)} papers (expected at least {min_papers})")

    def check(ids_list, where):
        for x in ids_list or []:
            if x not in ids:
                warnings.append(f"{where} references unknown paper id: {x}")

    n = d["novelty"]
    check(n.get("baseline_paper_ids"), "novelty.baseline_paper_ids")
    for m in n.get("closest_matches") or []:
        check([m.get("paper_id")], "novelty.closest_matches")
    for c in d["improvements"].get("changes") or []:
        check(c.get("evidence_ids"), f"improvements.changes[{c.get('title', '?')}]")
    for c in d["improvements"].get("directions") or []:
        check(c.get("evidence_ids"), f"improvements.directions[{c.get('title', '?')}]")
    if len(d["next_actions"]) != 3:
        warnings.append(f"next_actions has {len(d['next_actions'])} items (expected exactly 3)")
    if n.get("verdict") not in ("Novel", "Incremental", "Already done"):
        warnings.append(f"novelty.verdict is {n.get('verdict')!r}, expected Novel / Incremental / Already done")
    if n.get("baseline_status") not in ("Yes", "Partially", "No"):
        warnings.append(f"novelty.baseline_status is {n.get('baseline_status')!r}, expected Yes / Partially / No")

    v = d.get("verification")
    if not v:
        warnings.append("no 'verification' section (novelty was not verified automatically, or it was not recorded)")
    else:
        if not v.get("residual_risk"):
            warnings.append("verification.residual_risk is empty (state what could still be missed)")
        if v.get("google_scholar_direct") and "serpapi" not in [x.lower() for x in v.get("providers", [])]:
            warnings.append("verification.google_scholar_direct is true but 'serpapi' is not in providers")
        if len(v.get("queries") or []) < 8:
            warnings.append(f"verification has {len(v.get('queries') or [])} queries (protocol asks for 8-12)")

    pub = d.get("publication")
    if not pub:
        warnings.append("no 'publication' section (Box 5, journal quartile outlook)")
    else:
        for key in ("as_is", "projected"):
            blk = pub.get(key)
            if not blk:
                warnings.append(f"publication.{key} is missing")
                continue
            if not str(blk.get("range", "")).startswith("Q"):
                warnings.append(f"publication.{key}.range {blk.get('range')!r} should start with Q1-Q4")
            card = blk.get("scorecard") or []
            if card and sum(c.get("score", 0) for c in card) != blk.get("score"):
                warnings.append(f"publication.{key}.score {blk.get('score')} does not equal the sum of its scorecard")
        for ve in pub.get("venue_evidence") or []:
            check(ve.get("paper_ids"), f"publication.venue_evidence[{ve.get('venue', '?')}]")
        for cv in pub.get("candidate_venues") or []:
            if cv.get("verified") is False and cv.get("quartile") not in (None, "n/a"):
                warnings.append(f"candidate venue {cv.get('name')!r} has quartile {cv.get('quartile')} but verified is false")

    cr = d.get("code_review")
    if cr:
        ver = cr.get("verification") or {}
        if ver.get("guard_ok") is not True:
            warnings.append("code_review.verification.guard_ok is not true (the protected, novelty-bearing code must be proven unchanged)")
        if "not_run" not in ver:
            warnings.append("code_review.verification.not_run is missing (state what was not executed, even if the list is empty)")
        if not cr.get("protected"):
            warnings.append("code_review.protected is empty (list the novelty-bearing blocks that were kept identical)")
        for f in cr.get("findings") or []:
            if f.get("action") not in ("fixed", "flagged", "skipped") or f.get("class") not in ("safe", "protocol", "method"):
                warnings.append(f"code_review finding {f.get('id', '?')!r} needs action (fixed/flagged/skipped) and class (safe/protocol/method)")
            if f.get("class") == "method" and f.get("action") == "fixed":
                warnings.append(f"code_review finding {f.get('id', '?')!r} is a method change marked fixed; method changes must be opt-in, not applied silently")
        for r in cr.get("rewritten") or []:
            if len(r.get("content") or "") > 60000:
                warnings.append(f"code_review.rewritten {r.get('path')!r} content is over 60 KB; drop 'content' and deliver the file separately")
    warnings += trace_report(d)[1]
    return errors, warnings


def build_html(d):
    template = TEMPLATE.read_text(encoding="utf-8")
    title = d.get("meta", {}).get("title") or "Research novelty report"
    # "</" is escaped so the JSON can never close the script tag early.
    payload = json.dumps(d, ensure_ascii=False).replace("</", "<\\/")
    payload = payload.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    return (template.replace("__REPORT_TITLE__", html.escape(title))
                    .replace("__REPORT_JSON__", payload))


def cell(s):
    return str(s if s is not None else "").replace("|", "\\|").replace("\n", " ").strip()


def link(p):
    t = cell(p.get("title"))
    return f"[{t}]({p['url']})" if p.get("url") else t


def build_markdown(d):
    m, n, imp, tk = d["meta"], d["novelty"], d["improvements"], d["toolkit"]
    papers = {p.get("id"): p for p in d["papers"]}
    out = [f"# {m.get('title', 'Research novelty report')}", ""]
    meta_line = []
    if m.get("baseline"):
        meta_line.append(f"**Baseline:** {m['baseline']}")
    if m.get("proposed_model"):
        meta_line.append(f"**Proposed:** {m['proposed_model']}")
    if m.get("date"):
        meta_line.append(f"**Date:** {m['date']}")
    if meta_line:
        out += ["  \n".join(meta_line), ""]
    if m.get("delta"):
        out += [f"**Delta vs baseline:** {m['delta']}", ""]

    out += ["## Box 1: Landscape, problems solved and shortcomings", "",
            "| Paper | Year | Source | Problem it solves | Approach and results | Shortcomings |",
            "|---|---|---|---|---|---|"]
    u = d["user_model"]
    out.append(f"| **{cell(u.get('label', 'Your model'))}** |  |  | {cell(u.get('problem'))} | "
               f"{cell(u.get('approach'))}; {cell(u.get('results'))} | {cell(u.get('shortcomings'))} |")
    for p in d["papers"]:
        flag = "" if p.get("verified", True) else " (unverified)"
        res = "; ".join(x for x in [cell(p.get("approach")), cell(p.get("dataset")), cell(p.get("results"))] if x)
        out.append(f"| {p.get('id', '')} {link(p)}{flag} | {cell(p.get('year'))} | {cell(p.get('source'))} | "
                   f"{cell(p.get('problem'))} | {res} | {cell(p.get('shortcomings'))} |")
    gaps = d["landscape"].get("common_gaps") or []
    if gaps:
        out += ["", "**Gaps common across these papers**", ""] + [f"- {g}" for g in gaps]

    out += ["", "## Box 2: Novelty check", "",
            f"**Verdict: {n.get('verdict', 'n/a')}**. {n.get('verdict_reason', '')}", "",
            f"**Baseline problem already solved?** {n.get('baseline_status', 'n/a')}. {n.get('baseline_evidence', '')}"]
    ids = n.get("baseline_paper_ids") or []
    if ids:
        out.append("Evidence: " + ", ".join(ids))
    out += ["", "**Closest existing work**", ""]
    matches = n.get("closest_matches") or []
    if not matches:
        out.append("No close match found in the searches run (not proof that none exists).")
    else:
        out += ["| Paper | Overlap | What overlaps | What differs |", "|---|---|---|---|"]
        for mt in matches:
            p = papers.get(mt.get("paper_id"), {})
            out.append(f"| {mt.get('paper_id', '')} {link(p) if p else ''} | {cell(mt.get('overlap'))} | "
                       f"{cell(mt.get('what_overlaps'))} | {cell(mt.get('what_differs'))} |")

    v = d.get("verification")
    if v:
        scholar = ("Google Scholar queried directly (via SerpApi)" if v.get("google_scholar_direct")
                   else "Scholar-style search, not Google Scholar directly")
        out += ["", "**Automated novelty verification**", "",
                f"{scholar}. Sources: {', '.join(v.get('providers') or [])}. Queries run: {len(v.get('queries') or [])}."]
        if v.get("must_terms"):
            out.append("Idea terms checked: " + "  +  ".join(v["must_terms"]))
        cands = v.get("candidates") or []
        if cands:
            out += ["", "| Candidate | Year | Concept coverage | Note |", "|---|---|---|---|"]
            for c in cands:
                t = cell(c.get("title"))
                t = f"[{t}]({c['url']})" if c.get("url") else t
                out.append(f"| {t} | {cell(c.get('year'))} | {cell(c.get('coverage'))} | {cell(c.get('note'))} |")
        out += ["", f"**Residual risk:** {v.get('residual_risk', '')}"]

    out += ["", "## Box 3: Improvement and direction", ""]
    ch = imp.get("changes") or []
    if ch:
        trace = {r["id"]: r for r in trace_report(d)[0] if r["id"]}
        has_code = bool(d.get("code_review"))
        head = "| ID | Change | Class | Area | What | Expected benefit | Effort | Evidence |" + (" Code status |" if has_code else "")
        out += ["**Changes to try**", "", head, "|---|---|---|---|---|---|---|---|" + ("---|" if has_code else "")]
        for c in ch:
            status = ""
            if has_code:
                t = trace.get(c.get("id")) or {}
                status = f" {cell(t.get('status') or 'no code disposition')}" + (f": {cell(t.get('where'))}" if t.get("where") else "") + " |"
            out.append(f"| {cell(c.get('id'))} | {cell(c.get('title'))} | {cell(c.get('class'))} | {cell(c.get('area'))} | {cell(c.get('what'))} | "
                       f"{cell(c.get('expected_benefit'))} | {cell(c.get('effort'))} | "
                       f"{', '.join(c.get('evidence_ids') or []) or 'untested idea'} |" + status)
        out.append("")
    order = {"High": 0, "Medium": 1, "Low": 2}
    dirs = sorted(imp.get("directions") or [], key=lambda x: order.get(x.get("feasibility"), 9))
    if dirs:
        out += ["**Open gaps and alternative directions (most feasible first)**", "",
                "| # | Direction | Why it is open | Feasibility | Evidence |", "|---|---|---|---|---|"]
        for i, c in enumerate(dirs, 1):
            out.append(f"| {i} | {cell(c.get('title'))} | {cell(c.get('why_open'))} | {cell(c.get('feasibility'))} | "
                       f"{', '.join(c.get('evidence_ids') or [])} |")

    out += ["", "## Box 4: Toolkit for a strong result", "", "**Skills to learn (priority order)**", ""]
    for s in sorted(tk.get("skills") or [], key=lambda x: x.get("priority", 99)):
        out.append(f"{s.get('priority', '-')}. **{s.get('name', '')}**" + (f": {s['why']}" if s.get("why") else ""))
    out += ["", "**Datasets and benchmarks**", ""]
    out += [f"- **{x.get('name', '')}**" + (f": {x['note']}" if x.get("note") else "") for x in tk.get("datasets") or []]
    out += ["", "**Metrics:** " + ", ".join(tk.get("metrics") or []), "", "**Libraries, models and compute**", ""]
    out += [f"- **{x.get('name', '')}**" + (f": {x['note']}" if x.get("note") else "") for x in tk.get("tools") or []]
    out += ["", "**Experiment checklist**", ""] + [f"- [ ] {x}" for x in tk.get("checklist") or []]

    pub = d.get("publication")
    if pub:
        out += ["", "## Box 5: Publication outlook (likely journal quartile)", ""]
        for key, title in (("as_is", "As it stands today"), ("projected", "After the Box 3 improvements (projection)")):
            blk = pub.get(key)
            if not blk:
                continue
            out.append(f"**{title}: {blk.get('range', 'n/a')}** (score {blk.get('score', '?')} of 12)")
            if blk.get("assumes"):
                out.append(f"_Assumes: {blk['assumes']}_")
            card = blk.get("scorecard") or []
            if card:
                out += ["", "| Criterion | Score | Evidence |", "|---|---|---|"]
                out += [f"| {cell(c.get('criterion'))} | {c.get('score')}/{c.get('max', 3)} | {cell(c.get('evidence'))} |" for c in card]
            out.append("")
        ve = pub.get("venue_evidence") or []
        if ve:
            out += ["**Where similar work was published**", "",
                    "| Venue | Type | Quartile | Category | Year | Papers | Verified |", "|---|---|---|---|---|---|---|"]
            for x in ve:
                out.append(f"| {cell(x.get('venue'))} | {cell(x.get('type'))} | {cell(x.get('quartile'))} | {cell(x.get('category'))} | "
                           f"{cell(x.get('year'))} | {', '.join(x.get('paper_ids') or [])} | {'yes' if x.get('verified') else 'no'} |")
            out.append("")
        cv = pub.get("candidate_venues") or []
        if cv:
            out += ["**Candidate venues**", "", "| Tier | Venue | Type | Quartile | Fit | Caution | Verified |", "|---|---|---|---|---|---|---|"]
            for x in cv:
                out.append(f"| {cell(x.get('tier'))} | {cell(x.get('name'))} | {cell(x.get('type'))} | {cell(x.get('quartile'))} | "
                           f"{cell(x.get('fit'))} | {cell(x.get('caution'))} | {'yes' if x.get('verified') else 'no'} |")
            out.append("")
        out += [f"- {c}" for c in pub.get("caveats") or []]

    cr = d.get("code_review")
    if cr:
        ver = cr.get("verification") or {}
        out += ["", "## Box 6: Code review and improved rewrite", "",
                f"Files reviewed: {', '.join(cr.get('files_reviewed') or [])}. "
                f"Syntax ok: {'yes' if ver.get('syntax_ok') else 'no'}. "
                f"Protected code unchanged: {'yes' if ver.get('guard_ok') else 'NO'}. "
                f"Findings: {ver.get('findings_before', '?')} before, {ver.get('findings_after', '?')} after."]
        prot = cr.get("protected") or []
        if prot:
            out += ["", "**Kept identical (carries the contribution)**", "", "| Block | Lines | Why |", "|---|---|---|"]
            out += [f"| {cell(x.get('name'))} | {cell(x.get('lines'))} | {cell(x.get('why'))} |" for x in prot]
        rows, gaps = trace_report(d)
        if rows:
            out += ["", "**Box 3 to code (every Box 3 change and what the code does about it)**", "",
                    "| Box 3 | Change | Class | Code status | Where | How or reason |", "|---|---|---|---|---|---|"]
            out += [f"| {cell(r['id'])} | {cell(r['title'])} | {cell(r['class'])} | {cell(r['status'] or 'NO DISPOSITION')} | "
                    f"{cell(r['where'])} | {cell(r['how'])} |" for r in rows]
            if gaps:
                out += ["", "Open gaps: " + "; ".join(gaps)]
        fs = cr.get("findings") or []
        if fs:
            out += ["", "**Findings and changes**", "", "| Severity | Line | Finding | Impact on the paper | Action | Class | Box 3 | Change |", "|---|---|---|---|---|---|---|---|"]
            out += [f"| {cell(x.get('severity'))} | {cell(x.get('line'))} | {cell(x.get('title'))} | {cell(x.get('paper_impact'))} | "
                    f"{cell(x.get('action'))} | {cell(x.get('class'))} | {cell(x.get('box3_ref'))} | {cell(x.get('change'))} |" for x in fs]
        rw = cr.get("rewritten") or []
        if rw:
            out += ["", "**Rewritten files**", ""] + [f"- `{x.get('path')}`: {x.get('summary', '')}" for x in rw]
        nr = ver.get("not_run") or []
        out += ["", "**Not executed or not verified:** " + ("; ".join(nr) if nr else "nothing listed")]
        out += [f"- {x}" for x in cr.get("next_steps") or []]

    out += ["", "## Top 3 next actions", ""]
    out += [f"{i}. {a}" for i, a in enumerate(d["next_actions"], 1)]
    out += ["", "_Verify every cited paper at its link before using it. A 'no close match' result reflects the searches run, not a guarantee._", ""]
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description="Build the novelty report from JSON.")
    ap.add_argument("json_file", help="report JSON (see references/report-schema.md)")
    ap.add_argument("-o", "--output", help="HTML output path")
    ap.add_argument("--markdown", help="Markdown output path")
    ap.add_argument("--min-papers", type=int, default=8, help="warn if fewer papers than this (default 8)")
    ap.add_argument("--check", action="store_true",
                    help="only validate and print the Box 3 -> Box 6 traceability table; exit 4 if any gap remains")
    a = ap.parse_args()

    if not a.output and not a.markdown and not a.check:
        a.output = str(Path(a.json_file).with_suffix(".html"))

    try:
        d = json.loads(Path(a.json_file).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        sys.exit(f"error: cannot read {a.json_file}: {e}")

    errors, warnings = validate(d, a.min_papers)
    for w in warnings:
        print(f"warning: {w}", file=sys.stderr)
    if errors:
        for e in errors:
            print(f"error: {e}", file=sys.stderr)
        sys.exit(1)

    if a.check:
        rows, gaps = trace_report(d)
        print(f"{'Box 3':<6} {'class':<9} {'code status':<12} {'where':<34} change")
        for r in rows:
            print(f"{str(r['id']):<6} {str(r['class']):<9} {str(r['status'] or 'MISSING'):<12} {str(r['where'] or '')[:34]:<34} {str(r['title'])[:60]}")
        if not d.get("code_review"):
            print("no code_review section: nothing to trace (Box 6 was not run)")
        elif gaps:
            print(f"\nTRACEABILITY GAPS ({len(gaps)}):")
            print("\n".join("  - " + g for g in gaps))
        else:
            print("\nBox 3 and Box 6 are fully connected: every change has a code disposition.")
        sys.exit(4 if gaps else 0)

    if a.output:
        Path(a.output).write_text(build_html(d), encoding="utf-8")
        print(f"wrote {a.output}")
    if a.markdown:
        Path(a.markdown).write_text(build_markdown(d), encoding="utf-8")
        print(f"wrote {a.markdown}")


if __name__ == "__main__":
    main()
