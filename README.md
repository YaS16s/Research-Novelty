# Research Novelty Advisor

A skill that takes your proposed research paper, baseline and model, searches **Consensus** and Google Scholar-style sources for related work, verifies novelty itself, reviews and rewrites your code, and returns six boxes:

1. **Landscape**: what problems the related papers solve, and their shortcomings (your model included)
2. **Novelty check**: is the baseline's problem already solved, does a paper already do your idea, verdict: Novel / Incremental / Already done
3. **Improvement and direction**: what to change in your model, or which open gaps to pursue if the problem is already solved
4. **Toolkit**: skills, datasets, metrics, tools and an experiment checklist for a strong result
5. **Publication outlook**: which journal quartile (Q1 to Q4) the paper could realistically reach now and after the improvements, where similar papers were published, and safe / target / reach venues
6. **Code review and improved rewrite** (when you give code): finds what weakens the paper's evidence, rewrites the code to fix it, and proves the code that carries your novelty was not touched

It ends with the top 3 next actions. In Claude the result is an interactive HTML report (tabs, filterable paper table, checklist); in ChatGPT it is Markdown tables.

> Open `examples/sample_report.html` in a browser to see the report. It contains placeholder data only.

## Repository layout

```
research-novelty-advisor/      The Claude skill (SKILL.md + references, script, template)
chatgpt/
  custom-gpt-instructions.md   Paste into a Custom GPT "Instructions" box (under 8000 characters)
  paste-prompt.md              One-message prompt for any chat with web search
tests/                         Unit tests for the scripts (python tests/test_scripts.py, tests/test_code_tools.py, tests/test_build_report.py)
examples/
  sample_report.json           Input format example (placeholder papers, not real)
  sample_report.html / .md     What the builder produces from it
```

## Use it in Claude

**Claude.ai / Claude desktop:** zip the `research-novelty-advisor` folder (the folder itself must be at the top level of the zip), then upload it in Settings under the skills section. Turn on the **Consensus** connector (optional but recommended) and web search.

**Claude Code:** copy the folder to `~/.claude/skills/research-novelty-advisor` (or `.claude/skills/` inside a project).

Then say, for example:

> Check my idea for novelty. Paper: ... Baseline: ... My model: ...

The skill asks for any of the three inputs you left out.

## Use it in ChatGPT

- **Quickest:** open `chatgpt/paste-prompt.md`, fill the three brackets, paste into a chat with web search or Deep Research on.
- **Reusable:** create a Custom GPT, paste `chatgpt/custom-gpt-instructions.md` into Instructions, and turn on Web Search. If you have a Consensus app or connector, enable it. Optionally attach `report_template.html`, `build_report.py` and `report-schema.md` and enable Code Interpreter so it can build the HTML report.

The ChatGPT files were written to the same spec as the Claude skill, but only the Claude side has been tested.

## How the automatic novelty check works

The skill does not ask you to check Google Scholar yourself. It writes concept groups for your idea, runs 8-12 queries (Consensus, web search, OpenAlex), opens the abstracts of the top candidates, follows citations from the closest papers, and records the evidence and a "residual risk" note in the report.

**Google Scholar itself cannot be queried directly.** It has no official API and blocks automated access. The report therefore says "Scholar-style search" unless you give it a way to reach real Scholar results:

| Option | Cost | What you get |
|---|---|---|
| Default (Consensus + web search + OpenAlex) | Free | Broad coverage, abstracts, citation counts |
| SerpApi key (`SERPAPI_KEY` environment variable) | Free tier, then paid | Genuine Google Scholar results; the report then says "Google Scholar queried directly" |

The script `research-novelty-advisor/scripts/scholar_check.py` needs code execution and network access to `api.openalex.org` (and `serpapi.com`). In Claude.ai, allow those domains in the network settings; in Claude Code or on your own machine it works out of the box:

```bash
python research-novelty-advisor/scripts/scholar_check.py \
  --query "LSTM motion model OC-SORT UAV tracking" \
  --must "LSTM|recurrent" --must "OC-SORT|OCSORT" --must "UAV|drone" \
  --since 2022 --provider openalex --out hits.json
```

`--provider both` adds Google Scholar when `SERPAPI_KEY` is set. Coverage is a screening score (share of your concept groups found in a paper's title and abstract); the skill reads the top hits and judges overlap itself.

## How the quartile estimate works

Box 5 scores the work 0-3 on novelty, evidence strength, significance and fit, and reproducibility, both as it stands and projected after the planned improvements, and maps the total to a range with caps (an "Already done" verdict cannot exceed Q4; "Incremental" cannot exceed Q2). Quartiles come from SCImago, never from memory.

For exact lookups, download the ranking table once (scimagojr.com, Journal Rankings, pick the year, "Download data") and run:

```bash
python research-novelty-advisor/scripts/quartile_lookup.py --csv scimagojr_2025.csv --year 2025 \
  --journal "Drones" --journal "IEEE Access" --category "Computer Vision"
```

A quartile belongs to the journal, differs by category and year, and differs between SCImago and Clarivate JCR. The estimate is conditional on results you have not produced yet; it is not a prediction of acceptance.

## How the code review works (Box 6)

Give the skill your training or evaluation script. It:

1. **Protects the contribution first.** It lists the code that carries your novelty (architecture, custom loss, new tracker or motion logic) and records it with `code_guard.py`. After rewriting, `code_guard.py check` must report that those blocks are identical, character for character.
2. **Scans for problems** with `code_scan.py`: tiny epoch counts, no evaluation or F1, no seed, no baseline trained under identical settings, scratch-vs-pretrained mismatch, fixed thresholds, timing mistakes (detector-only speed called pipeline FPS), unsaved results and versions, no MOT metrics, wrong layer indices in a model YAML.
3. **Classifies every change.** `safe` (seeds, logging, saving, timing) is applied. `protocol` (epochs, initialisation, thresholds) is applied as a named setting and listed as "report in the paper". `method` (architecture, loss, tracker logic) is written as an opt-in variant (a flag that is off by default, or a separate file), never as default behaviour and never inside the protected code.
4. **Closes Box 3.** Box 3 and Box 6 are one plan. Every Box 3 change has an id (C1, C2, ...) and a class, and Box 6 gives each one exactly one code disposition: `implemented`, `opt-in`, `not-in-code` (with a reason) or `declined` (with a reason). Any protocol or method change in the code must cite the Box 3 id that justifies it. `build_report.py report.json --check` prints the Box 3 to code table and exits 4 until no gap remains; in the HTML report the two boxes link to each other.
5. **Verifies honestly:** syntax check, guard check, before/after scan counts, and a plain list of what was not executed. Code that was only compiled and scanned is never called "working" or "tested".

```bash
python research-novelty-advisor/scripts/code_scan.py train.py --json scan.json
python research-novelty-advisor/scripts/code_guard.py protect train.py --out guard.json --block "P2 architecture=31-76"
python research-novelty-advisor/scripts/code_guard.py check improved_train.py --guard guard.json
python research-novelty-advisor/scripts/code_guard.py diff train.py improved_train.py --out changes.diff
python research-novelty-advisor/scripts/build_report.py novelty_report.json --check   # Box 3 -> Box 6 closure
```

The scanner finds candidates by pattern; the skill reads the code and judges what matters for your paper. Notebook exports (lines starting with `!` or `%`) are accepted.

## Build a report by hand

```bash
python research-novelty-advisor/scripts/build_report.py examples/sample_report.json \
    -o report.html --markdown report.md --min-papers 6
```

Python 3 standard library only. The script validates the JSON (unknown paper ids, too few papers, missing links) and prints warnings. Format: `research-novelty-advisor/references/report-schema.md`.

## Limits you should know

- A "no close match" result reflects the searches that were run, not a guarantee. Read the report's residual-risk note; add a SerpApi key if you want real Google Scholar results included.
- The quartile range is an estimate for planning, not a promise. Check each journal's scope, fees, indexing and current quartile on its SCImago page before you submit.
- `scholar_check.py` and `quartile_lookup.py` are tested against recorded sample data; live calls to OpenAlex and SerpApi depend on your network and have not been exercised from the build environment.
- Rewritten code is checked for syntax, for unchanged protected blocks and by a re-scan. It is not trained or run on your data by the skill, so run a smoke test (and your real experiment) yourself; the report lists what was not executed.
- Check every cited paper at its link. The skill is told never to invent sources and to mark snippet-only papers "unverified", but you remain responsible for your citations.
- Consensus covers academic literature; recent preprints and non-English work may be missing from it.

## Publish to GitHub

```bash
cd research-novelty-advisor-repo      # the folder containing this README
git init
git add .
git commit -m "Add research-novelty-advisor skill"
git branch -M main
# create an empty repo named research-novelty-advisor on github.com first, then:
git remote add origin https://github.com/<your-username>/research-novelty-advisor.git
git push -u origin main
```

With the GitHub CLI instead: `gh repo create research-novelty-advisor --public --source=. --push`

## License

MIT, see `LICENSE`. Set your name in the copyright line.
