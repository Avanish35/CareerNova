"""Create explicit pipeline test vectors. No participant or expert records."""
from pathlib import Path
import sys

from .evaluation import CLAIM_REVIEW, RELEVANCE, USEFULNESS, stimuli
from .experiment import (
    ALGORITHM_VERSION, DEFAULT_WEIGHTS, PROMPT_VERSION, SUPPORTED_FEATURE_VERSION, freeze,
    generation_inputs, load_bundle, rank_bundle, request_hash, write_csv, write_json,
)


def create(directory):
    directory.mkdir(parents=True, exist_ok=False)
    protocol = {
        "configuration_version": "fixture-v1", "dataset_version": "synthetic-fixture-v1",
        "catalogue_version": "fixture-catalogue-v1", "knowledge_base_version": "fixture-passages-v1",
        "feature_version": SUPPORTED_FEATURE_VERSION, "algorithm_version": ALGORITHM_VERSION,
        "weights_version": "fixture-defaults-v1", "weights": DEFAULT_WEIGHTS, "seed": 42, "cutoffs": [1, 3],
        "relevance_threshold": 2, "min_raters": 2, "bootstrap_replicates": 2000, "explanation_top_k": 1,
        "evidence_limit": 3, "retrieval_version": "fixture-replay-v1", "embedding_model": "fixture-no-embeddings",
        "explanation_model": "fixture-no-llm", "prompt_version": PROMPT_VERSION, "data_kind": "synthetic_fixture",
    }
    cases, careers = [], []
    for index, interest in enumerate(("R", "I", "A"), 1):
        features = {"riasec": {key: float(key == interest) for key in ("R", "I", "A")},
                    "personality": {"thinking": index / 3}, "aptitude": {"logical": index / 3},
                    "emotional_intelligence": {"empathy": index / 3}, "academics": {"mathematics": index / 3}}
        cases.append({"case_id": f"fixture-{index}", "school_class": 10, "features": features})
        careers.append({"career_id": f"fixture-career-{index}", "title": f"Fixture Career {index}",
                        "description": "Fictional pipeline test candidate.", "targets": features})
    evidence = [{"case_id": case["case_id"], "career_id": career["career_id"], "source_id": "fixture-source",
                 "position": 1, "title": "Fictional pipeline test passage",
                 "text": "Test statement about the imaginary career.", "url": "https://example.invalid/fixture"}
                for case in cases for career in careers]
    for name, data in (("protocol", protocol), ("cases", cases), ("catalogue", careers), ("retrieval", evidence)):
        write_json(directory / f"{name}.json", data)
    freeze(directory)
    config, case_index, career_index, passages, _ = load_bundle(directory)
    ranks, normalized, _ = rank_bundle(config, case_index, career_index)
    records = [{"case_id": case, "career_id": career, "condition": arm, "input_sha256": request_hash(config, context),
                "output": {"summary": "Mock response for pipeline verification.", "claims": [
                    {"text": "Test statement about the imaginary career.",
                     "citation_ids": ["fixture-source"] if arm == "F" else []}]}, "error": None}
               for (case, career, arm), context in generation_inputs(config, case_index, ranks, normalized, passages)]
    generations = directory / "generations.json"
    write_json(generations, {"model": config.explanation_model, "prompt_version": config.prompt_version, "records": records})
    public, _, _ = stimuli(config, case_index, ranks, normalized, passages, generations)
    write_csv(directory / "relevance.csv", RELEVANCE, [
        {"case_id": case, "career_id": career, "rater_id": f"fixture-label-{rater}",
         "relevance": 3 if case[-1] == career[-1] else rater}
        for case in case_index for career in career_index for rater in (0, 1)
    ])
    write_csv(directory / "claim_reviews.csv", CLAIM_REVIEW, [
        {"review_id": review, "claim_id": claim["claim_id"], "rater_id": f"fixture-label-{rater}",
         "grounded": 1, "factual": 1, "citations_correct": 1 if claim["citation_ids"] else ""}
        for review, item in public.items() for claim in item["claims"] for rater in (0, 1)
    ])
    write_csv(directory / "usefulness.csv", USEFULNESS, [
        {"review_id": review, "rater_id": "fixture-response", "usefulness": 3,
         "clarity_before": 2, "clarity_after": 3, "confidence_before": 2, "confidence_after": 3}
        for review in public
    ])


if __name__ == "__main__":
    create(Path(sys.argv[1]))
