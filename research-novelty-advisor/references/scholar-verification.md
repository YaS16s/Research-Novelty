# Automated novelty verification

Purpose: replace "please check Google Scholar yourself" with a check Claude runs during the analysis, and report honestly what was and was not covered.

## What can and cannot be done

- **Google Scholar has no official API and blocks automated access.** Never scrape scholar.google.com, and never invent a Scholar result. Fetching a Scholar URL you built yourself is also refused by the web tools.
- **Genuine Google Scholar results** are available only through the SerpApi service (`engine=google_scholar`), which needs the user's `SERPAPI_KEY`. `scripts/scholar_check.py --provider serpapi` uses it.
- **Free substitutes** that cover most of the same papers: Consensus (academic search), OpenAlex (free API, abstracts and citation counts), web search with quoted phrases, arXiv and publisher pages.

So the honest label is "Scholar-style search across X, Y, Z", and "Google Scholar queried directly" only when the SerpApi provider actually returned results. The report has a field for this (`verification.google_scholar_direct`); set it truthfully.

## Protocol

### 1. Turn the delta into concept groups
Write 3-6 groups. Each group is a concept with its synonyms and spellings, joined by `|`.
Example for "LSTM replacing Kalman in OC-SORT for UAV video":
`LSTM|GRU|recurrent`, `Kalman|motion model`, `OC-SORT|OCSORT`, `UAV|drone|aerial`.
These become `must_terms`. Include the baseline name when the claim is about modifying that baseline.

### 2. Build 8-12 queries
- the full delta in 2 different wordings
- baseline + each part of the delta
- the delta without the baseline name
- the delta in adjacent domains (pedestrian, vehicle, sports, satellite)
- "survey" or "benchmark" + task (to find related-work lists)
- 2 quoted-phrase queries with the most distinctive terms
Prefer the last 3-5 years but add one query without a date limit for the foundational version of the idea.

### 3. Run the sources (all that are available)
1. **Consensus**: already run in Step 2. Ask a follow-up that targets the delta directly, and ask it to trace which later papers cite the 2-3 closest papers.
2. **Web search**: run the quoted-phrase and delta queries; open the abstract page of anything promising.
3. **Script, if code execution and network are available**:
   `python scripts/scholar_check.py --queries-file queries.json --must "..." --must "..." --delta "<one sentence>" --since <year> --provider openalex --out hits.json`
   If the environment has `SERPAPI_KEY`, use `--provider both` so real Google Scholar results are included.
   If the script exits with code 2, the network blocks the provider. Say in one line which domain was unreachable and that the user can allow it in the network settings, then continue with 1 and 2.

### 4. Judge the candidates yourself
The script's coverage score (share of concept groups found in title and abstract) is only a screening aid. For every candidate with coverage >= 0.5, and for the top 5 either way, open the abstract and decide the overlap level with `novelty-rubric.md`. Update `closest_matches` and the verdict.

### 5. Citation chase on the closest papers
For the 2-3 closest papers, look at what cites them (a forward search) and at their related-work sections. The paper that already did the idea often appears there.

### 6. Record it
Fill the `verification` object in the report JSON: providers used, `google_scholar_direct`, queries (with hit counts), `must_terms`, the top candidates with coverage and a one-line note, and `residual_risk`.

## Writing `residual_risk`

State, in 1-3 sentences, what could still be missed: sources not reached (name them), preprints newer than the index, non-English venues, different terminology for the same idea. If Google Scholar was not queried directly, say so, and say the user can add a SerpApi key to include it. Do not tell the user the check is "complete".

## Verdict impact

- A candidate with coverage 1.0 whose abstract matches the delta: raise overlap to High and set the verdict to "Already done" unless the user's setting differs in an important way (task, constraint, data, claim).
- No candidate above 0.5 after 8+ queries over at least two sources: "no close match found" is a fair statement, with the residual risk attached.
- Fewer than 8 queries or only one source: the verdict is provisional; say so.
