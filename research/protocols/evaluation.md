# Evaluation protocol

Freeze the cohort, eligibility and missing-data criteria, catalogue, cutoffs, feature mappings, and weights before collecting outcomes. Keep the evaluation cohort separate from examples used for tuning. Use one case per participant for the case-level bootstrap.

| Arm | Ranking inputs | Explanation |
| --- | --- | --- |
| A | Academics | Ranking baseline |
| B | RIASEC | Ranking baseline |
| C | RIASEC, personality, aptitude, emotional intelligence | Ranking baseline |
| D | All five dimensions | Deterministic match summary |
| E | The exact Model D ranking | LLM without retrieved context |
| F | The exact Model D ranking | Same LLM with frozen retrieved context |

The five ablations each zero one weight and renormalize the remaining weights. All arms share the catalogue, case cohort, deterministic tie-breaking and missing-data rules. Careers with no observed overlap are unranked. MRR uses the entire eligible ranking.

## Independent relevance and agreement

Counsellors rate every case–career pair in the relevance packet without seeing model ranks, weights, or explanations. Collect one row per rater and pair using 0 unsuitable, 1 weak, 2 plausible, and 3 strong. Ratings measure exploration relevance. Use the median for consensus, with the frozen threshold for binary relevance. Each pair requires the configured minimum of distinct raters. Report exact agreement and pairwise quadratic-weighted Cohen's kappa over shared items. Kappa is undefined when expected disagreement is zero.

Precision divides hits by K even for short rankings. Recall divides by all relevant candidates in the common catalogue. MRR uses the first relevant result's reciprocal rank, or zero for a miss. Recall and MRR are undefined for cases without binary-relevant candidates. NDCG uses exponential graded gains and logarithmic discount against the catalogue ideal, and is undefined when the ideal gain is zero. Empty metrics are blank and summaries include denominators.

## Explanation evaluation

Use the same cases, careers and rank positions in D, E and F. Give reviewers the same reference material. Hide condition labels and counterbalance presentation order. Citation markers can reveal which response had evidence, so document this limitation. Have the study coordinator check whether the claim list covers all factual statements including the summary. Record any omissions as protocol deviations and resolve them before interpreting claim metrics. Keep tuning and evaluation roles separate.

- **Groundedness:** mark 1 if the frozen reference passages support the claim, 0 if they do not, or blank if unreviewed.
- **Factual accuracy:** mark 1 if independently verified, 0 if independently shown incorrect, or blank if unknown. Keep verification references and reasons in the approved study records.
- **Citation accuracy:** on a cited claim mark 1 when every source resolves to an allowed passage and the references support the claim. Mark 0 for an incorrect reference or lack of support. Unknown or repeated citation IDs automatically score 0. Leave it blank for uncited claims. Read accuracy alongside citation coverage.
- **Usefulness:** collect student ratings from 1 (not useful) to 5 (very useful). Optionally record clarity and confidence before and after the stimulus on the same 1–5 scale. Report exposure order, incomplete assignments and dropout. A before/after change is descriptive.

One claim review row represents one rater's judgement of one claim. Claim scores average binary votes after the minimum number of raters, except for deterministic citation failures. Usefulness averages the available response ratings. Review generation status, empty retrieval, missing reviews, and annotated versus eligible claim counts.

## Analysis and privacy

Summaries average within cases and then across cases. Paired explanation comparisons use only case–career items with scores in both conditions and average within each case before resampling. The seeded paired case bootstrap reports descriptive percentile 95% intervals for approved data with at least two complete cases. Intervals are unadjusted for multiple comparisons. The runner does not produce p-values or claim significance. Synthetic runs omit intervals.

Confirm study authorization, assent, guardian consent where applicable, and permitted provider data handling. Remove names, contact details, school identifiers, raw marks, and free-text personal information. Use approved storage, assign limited access, and document retention, withdrawal and deletion procedures. Keep identity mapping and model condition keys separate from review packets. Review source reuse rights and any sensitive contents before ingesting sources. Synthetic artifacts are software checks only.
