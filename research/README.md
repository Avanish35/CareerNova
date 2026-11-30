# Phase 9 · CareerNova evaluation

The offline runner reuses the production ranking engine. Only the optional capture and generation commands use live infrastructure. No command changes a student's saved recommendation.

## Run the synthetic pipeline on Windows

From the repository root:

```powershell
New-Item -ItemType Directory -Force research/results | Out-Null
.\apps\api\.venv\Scripts\python.exe -m research.synthetic_fixture research/results/fixture-v1
.\apps\api\.venv\Scripts\python.exe -m research.run prepare research/results/fixture-v1 --generations research/results/fixture-v1/generations.json --output research/results/review-packet-v1
.\apps\api\.venv\Scripts\python.exe -m research.run evaluate research/results/fixture-v1 --relevance research/results/fixture-v1/relevance.csv --generations research/results/fixture-v1/generations.json --claim-reviews research/results/fixture-v1/claim_reviews.csv --usefulness research/results/fixture-v1/usefulness.csv --output research/results/evaluation-v1
.\apps\api\.venv\Scripts\python.exe -m pytest research -q
```

Use fresh output directories for repeat runs. The fixture contains fictional test cases, predetermined CSV values and mock responses. No participants, experts, or live LLMs are involved. Each output table identifies synthetic data and the run omits confidence intervals. Open `ranking.svg` and `usefulness.svg` in a browser. The notebooks read the exported tables and plots. Use a Jupyter kernel with IPython installed and set `RUN` to the evaluation output directory.

## Run an approved study

1. Read the [evaluation protocol](protocols/evaluation.md). Use a fresh directory under `research/private/` or in approved external storage. The fixture writer provides examples of the input structures and `research/schemas.py` defines them. Set `data_kind` to `approved_study` and version the cohort, catalogue, weights and knowledge base before collecting outcome ratings.
2. Supply `protocol.json`, `cases.json`, `catalogue.json` and `retrieval.json`. Cases carry a pseudonymous ID, class and normalized features. Catalogue entries carry career keys, titles, descriptions and targets from the chosen release. Passages carry case and career keys, retrieval order, source ID, title, text and HTTPS URL.
3. To capture passages using the production pgvector retriever, run `python -m research.capture_evidence BUNDLE --minimum-similarity 0.25`. Use the preregistered threshold and a database with the matching published catalogue and indexed evidence. The command embeds public career titles and captures passages for the fixed Model D shortlist. It records the retrieval settings and source revisions. An empty passage file can test missing evidence but cannot establish the effect of using RAG.
4. Run `python -m research.run freeze BUNDLE` once and retain the lock. Changed inputs require a newly versioned bundle. Run `prepare BUNDLE --output PACKET` and give the relevance packet to independent counsellors before they see any rankings or explanations.
5. Run `generate BUNDLE --output GENERATIONS.json --approve-provider` once authorized to use the model provider. These subcommands use `python -m research.run`. Use a pinned structured-output model snapshot. E and F use the same prompt, profile and ranked career. F additionally receives the frozen passages. The command can incur API costs. Keep its saved responses and observed model IDs for replay, since cloud responses can vary across repeated requests.
6. Run `prepare` again with `--generations GENERATIONS.json` and a fresh output directory. Distribute the blinded review packet and the common reference packet. Keep the condition key and generation status with the study coordinator. Collect the independent claim and usefulness reviews before unblinding.
7. Run `evaluate` with `--relevance`, the frozen generation file, and optional `--claim-reviews` and `--usefulness`. Inspect the coverage and failure counts before interpreting the rankings, agreement, explanation metrics, or paired differences. The run manifest records the input hashes, protocol, resolved weights, Python version and code hashes.

Keep real cases, reviews, approval records and identity mappings out of Git. The experiments have no public research endpoint.
