# Publication outlook (Box 5): likely journal quartile

Goal: tell the user which quartile of journal (Q1 to Q4) the work could realistically reach, now and after the improvements in Box 3, and which venues to target. This is an evidence-based estimate, never a promise.

## Ground rules

- A quartile belongs to the **journal** (per subject category, per year), not to the paper. What you estimate is the strongest tier of venue the paper could plausibly be competitive for.
- Quartiles differ by source (SCImago SJR vs Clarivate JCR) and by category. Always name the source, the category and the year. Default source: SCImago SJR, because it is free and downloadable.
- **Never state a journal's quartile from memory.** Get it from the user's SCImago CSV via `scripts/quartile_lookup.py`, or from the journal's SCImago page found by web search and opened. If you cannot verify it, write `n/a` and `verified: false`.
- Conferences have no SJR quartile in the usual sense. Label them `conference`, give a CORE rank only if you verified it, otherwise `n/a`.
- Say plainly that acceptance depends on the results the user has not produced yet, on reviewers, and on fit with the journal's scope.

## Scorecard (0-3 per criterion, total 0-12)

| Criterion | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| **Novelty** (from the Box 2 verdict) | Already done | Incremental, no distinct angle | Incremental with a clear, defensible angle | Novel |
| **Evidence strength** | No results yet | One dataset, compared with the baseline only | Plus ablations and 3 or more recent strong methods | Plus 2 or more datasets, several seeds, cost and error analysis |
| **Significance and fit** | Niche, no clear need | Narrow application | Clear practical or scientific need | Closes a gap named in Box 1 with broad relevance |
| **Reproducibility and writing** | Nothing shared | Partial details | Full setup and configs described | Code released, exact setup, honest limitations |

Score from what exists now for "as is", and from the plan with the Box 3 changes done and the checklist completed for "projected". For the projection, score evidence and reproducibility as high as the plan makes plausible, never higher, and state the assumption ("assumes the ablation shows the motion model helps").

## Mapping score to range

| Total | Range |
|---|---|
| 0-3 | Q4 or not ready for a journal (preprint, workshop, student venue) |
| 4-6 | Q3-Q4 |
| 7-8 | Q2-Q3 |
| 9-10 | Q2 (Q1 is a reach) |
| 11-12 | Q1-Q2 |

Caps that override the table:
- Verdict **Already done**: cap at Q4 for the current idea, and say what a pivot (Box 3 directions) would change.
- Verdict **Incremental**: cap at Q2; call Q1 "a reach, needs a strong new angle".
- Novelty score 1 or less: cap at Q3.
- No experimental results yet: evidence is 0, so the "as is" range cannot exceed Q3-Q4.

## Venue evidence (where similar work was published)

1. Take the venue of each paper collected for Box 1. Group by venue.
2. Look up each journal's quartile and category (CSV script or the SCImago page). Record source, category and year.
3. Papers close to the user's idea published in Q1/Q2 venues are evidence that those venues accept this kind of work; the same idea only in Q3/Q4 venues or workshops points lower. State this as an inference.
4. If Consensus is connected, one extra probe is useful: ask it for papers on the topic restricted to the top quartile (its SJR filter), and see whether work at the user's level of novelty appears there.

## Candidate venues

List 5-8 venues in three tiers, each with name, type, quartile and category (verified or not), why it fits, and a caution:
- **safe**: the user's score meets the venue's typical level
- **target**: the realistic goal after the Box 3 work
- **reach**: needs a stronger result or angle than planned

Only list venues you found in the evidence or verified by lookup. Cautions to check on the journal's own page: scope fit, article processing charge, review time, whether it is indexed (Scopus or Web of Science), and any special-issue deadlines. Avoid journals whose indexing you cannot confirm.

## Output

Fill the `publication` object (see `report-schema.md`): `as_is` and `projected` (score, range, scorecard with one-line evidence per criterion), `venue_evidence`, `candidate_venues`, `caveats`. Keep the caveats short: quartile belongs to the journal, estimate not a promise, source and year of the rankings, anything unverified.
