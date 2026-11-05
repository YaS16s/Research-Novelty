# Report JSON schema

`scripts/build_report.py` reads one JSON file with this shape. All values are plain text (no HTML, no Markdown needed). Keep table-cell fields to short phrases.

```json
{
  "meta": {
    "title": "Report title, e.g. the user's paper title",
    "date": "YYYY-MM-DD",
    "task": "the task in a few words",
    "baseline": "baseline paper or model",
    "proposed_model": "short name of the proposed model",
    "delta": "one sentence: what changed relative to the baseline",
    "keywords": ["keyword 1", "keyword 2"],
    "searches_run": 12,
    "consensus_used": true
  },
  "papers": [
    {
      "id": "P1",
      "title": "exact title",
      "authors": "First Author et al.",
      "year": 2024,
      "venue": "venue or arXiv",
      "url": "https://...",
      "source": "Consensus | Google | Both",
      "relation": "same-baseline | same-task | adjacent",
      "problem": "problem it solves",
      "approach": "method in one line",
      "dataset": "dataset(s)",
      "results": "key reported numbers",
      "shortcomings": "limitations stated by the authors or evident from the paper",
      "verified": true
    }
  ],
  "user_model": {
    "label": "Your model",
    "problem": "", "approach": "", "dataset": "", "results": "", "shortcomings": ""
  },
  "landscape": {
    "common_gaps": ["gap shared by many papers", "..."]
  },
  "novelty": {
    "baseline_status": "Yes | Partially | No",
    "baseline_evidence": "why, in 1-3 sentences",
    "baseline_paper_ids": ["P1", "P3"],
    "closest_matches": [
      {
        "paper_id": "P2",
        "overlap": "High | Medium | Low",
        "what_overlaps": "",
        "what_differs": ""
      }
    ],
    "verdict": "Novel | Incremental | Already done",
    "verdict_reason": "2-3 sentences, including the limits of the search"
  },
  "improvements": {
    "mode": "improve | pivot | both",
    "changes": [
      {
        "id": "C1",
        "title": "short name",
        "class": "safe | protocol | method",
        "code_hint": "where it lands in the user's code (function, config value, file); only when code was provided",
        "area": "architecture | loss | data | training | fusion | augmentation | evaluation | other",
        "what": "what to do",
        "expected_benefit": "what it should improve and why",
        "effort": "Low | Medium | High",
        "evidence_ids": ["P4"]
      }
    ],
    "directions": [
      {
        "title": "open gap or alternative direction",
        "why_open": "why it is still open",
        "feasibility": "High | Medium | Low",
        "evidence_ids": ["P5"]
      }
    ]
  },
  "toolkit": {
    "skills": [{"name": "", "priority": 1, "why": ""}],
    "datasets": [{"name": "", "note": ""}],
    "metrics": ["mAP@0.5", "..."],
    "tools": [{"name": "", "note": ""}],
    "checklist": ["Ablation: remove each new module separately", "..."]
  },
  "verification": {
    "providers": ["consensus", "web_search", "openalex"],
    "google_scholar_direct": false,
    "queries": [{"q": "query text", "provider": "web_search", "hits": 8}],
    "must_terms": ["LSTM | GRU | recurrent", "OC-SORT | OCSORT"],
    "candidates": [
      {"title": "", "year": 2025, "url": "https://...", "coverage": 0.75, "note": "what it does and how it differs"}
    ],
    "residual_risk": "what could still be missed and which sources were not reached"
  },
  "publication": {
    "as_is": {
      "score": 5, "range": "Q3-Q4",
      "scorecard": [
        {"criterion": "Novelty", "score": 1, "max": 3, "evidence": "one line"},
        {"criterion": "Evidence strength", "score": 0, "max": 3, "evidence": "one line"},
        {"criterion": "Significance and fit", "score": 2, "max": 3, "evidence": "one line"},
        {"criterion": "Reproducibility and writing", "score": 2, "max": 3, "evidence": "one line"}
      ]
    },
    "projected": {"score": 9, "range": "Q2", "assumes": "the condition this projection depends on", "scorecard": []},
    "venue_evidence": [
      {"venue": "Journal name", "type": "journal | conference | preprint", "quartile": "Q1 | Q2 | Q3 | Q4 | n/a",
       "category": "SCImago subject category", "year": 2024, "source": "SCImago", "paper_ids": ["P3"], "verified": true}
    ],
    "candidate_venues": [
      {"name": "Journal name", "tier": "safe | target | reach", "type": "journal | conference", "quartile": "Q2",
       "category": "", "fit": "why it fits", "caution": "scope, fee, review time", "verified": true}
    ],
    "caveats": ["A quartile belongs to the journal, not the paper.", "..."]
  },
  "code_review": {
    "files_reviewed": ["train.py"],
    "protected": [
      {"name": "P2 architecture YAML", "lines": "22-68", "why": "implements the contribution; must stay identical"}
    ],
    "coverage": [
      {"ref": "C1", "status": "implemented | opt-in | not-in-code | declined | pending",
       "where": "function, config value, flag or variant file (required for implemented and opt-in)",
       "how": "what the code now does",
       "reason": "required for not-in-code and declined"}
    ],
    "findings": [
      {"id": "epochs-tiny", "severity": "high | medium | low", "line": 56, "title": "short title",
       "paper_impact": "why it matters for the paper",
       "action": "fixed | flagged | skipped", "class": "safe | protocol | method",
       "box3_ref": "C4 (required when class is protocol or method and action is fixed or flagged)",
       "change": "what was changed, or why it was left alone"}
    ],
    "rewritten": [
      {"path": "improved_train.py", "summary": "what the file now does", "content": "optional full source for the report's code viewer"}
    ],
    "verification": {
      "syntax_ok": true, "guard_ok": true, "findings_before": 14, "findings_after": 3,
      "not_run": ["training on GPU", "model.val() metric attributes on the installed version"]
    },
    "next_steps": ["what to run first", "what to report in the paper"]
  },
  "next_actions": ["action 1", "action 2", "action 3"]
}
```

## Rules the builder checks

- Top-level keys `meta`, `papers`, `user_model`, `landscape`, `novelty`, `improvements`, `toolkit`, `next_actions` must exist (error otherwise).
- Every id in `baseline_paper_ids`, `paper_id` and `evidence_ids` must match a paper `id` (warning).
- Fewer than 8 papers (override with `--min-papers`), a paper without an http(s) url, or `next_actions` not exactly 3 items gives a warning.
- `verified: false` shows an "unverified" badge in the report. Use it whenever you only saw a snippet.
- `verification` and `publication` are optional for old reports, but the builder warns when they are missing. Set `google_scholar_direct` to true only if the SerpApi provider returned Google Scholar results.
- `publication`: the `score` must equal the sum of its scorecard scores (warning otherwise); `range` starts with a quartile (`Q1` to `Q4`); every `venue_evidence.paper_ids` entry must match a paper id; a venue with `verified: false` shows an "unverified" badge, and its quartile should be `n/a` unless it came from a lookup.
- **Box 3 and Box 6 are one plan.** Every `improvements.changes[]` entry needs an `id` (C1, C2, ...) and a `class`. When `code_review` exists, every Box 3 change must have exactly one `code_review.coverage[]` entry: `implemented` (default behaviour; safe or protocol changes only), `opt-in` (method changes: a flag that is off by default or a separate variant file, never inside the protected code), `not-in-code` (needs data, hardware or writing; `reason` required) or `declined` (`reason` required). `pending` means no code was written and is always reported as a gap. Any code finding that changes the protocol or the method must cite the Box 3 change that justifies it in `box3_ref`. `python scripts/build_report.py report.json --check` prints the table and exits 4 while any gap remains.
- `code_review` is optional (only when the user gave code). The builder warns if `verification.guard_ok` is not true, if a finding has no `action` or `class`, if a `method`-class finding has `action: fixed` (method changes are opt-in, never silent), if `rewritten[].content` is larger than 60 KB, or if `verification.not_run` is missing.
- `mode` decides what Box 3 shows first: `improve` shows `changes`, `pivot` shows `directions`, `both` shows both.
